import json
import logging
import re
import time
import uuid
from collections.abc import AsyncGenerator
from typing import Optional

import httpx
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.core.config import app_config, logger
from app.storage.conversation_service import ConversationService
from app.agents.config.permissions import should_redact_conversation_messages_for
from app.utils.conversation_utils import process_private_message

# Create dedicated router for Data Agent
chat_data_agent_router = APIRouter(tags=["Data Agent"])


# Minimal request model for Data Agent endpoint
class DataAgentChatRequest(BaseModel):
    """Request model for Data Agent chat endpoint."""
    user_input: str = Field(..., description="User query text")
    session_id: str = Field(default="", description="Session ID for conversation continuity")
    user_id: str = Field(default="user_1", description="User identifier")


@chat_data_agent_router.post(
    "/agent/adk/chat-data-agent", summary="Chat with Data Agent"
)
async def chat_adk_agent_data_agent(
    request: DataAgentChatRequest,
    http_request: Request,
    background_tasks: BackgroundTasks,
) -> StreamingResponse:
    """
    Chat with Data Agent via the /generate_analytics API.

    This endpoint proxies requests to Data Agent's external API and converts
    the response to streaming NDJSON format for frontend compatibility.
    """
    try:
        # Extract auth session ID for JWT token
        auth_session_id = http_request.cookies.get("auth-session")

        # Check if auth-session cookie is present
        if not auth_session_id:
            logger.warning("Data Agent Auth: Missing auth-session cookie - OIDC login required")
            raise HTTPException(
                status_code=401,
                detail="OIDC session required - please login through /auth/oidc/login"
            )

        # Get JWT token for Data Agent API authentication
        logger.info("Data Agent Auth: Attempting token exchange with session ID: %s...", auth_session_id[:8])
        data_agent_token = await _get_data_agent_auth_token(auth_session_id)

        if not data_agent_token:
            logger.warning("Data Agent Auth: Token exchange failed for session %s...", auth_session_id[:8])
            raise HTTPException(
                status_code=401,
                detail="Session expired or invalid - please login again"
            )

        logger.info("Data Agent Auth: Token exchange successful")

        # Create/get session for frontend compatibility
        thread_id = request.session_id if request.session_id else f"brick_{uuid.uuid4()}"

        # Initialize session in database for message persistence
        from app.storage.connection import get_session
        session_generator = get_session()
        db = next(session_generator)
        try:
            ConversationService.ensure_session_exists(
                session_id=thread_id,
                user_id=request.user_id,
                app_name="Insights powered by Data Agent",
                agent_type="insights_data_agent",
                db=db
            )
            db.commit()
        except Exception as e:
            logger.error(f"Failed to initialize session: {e}", exc_info=True)
            db.rollback()
        finally:
            try:
                next(session_generator)
            except StopIteration:
                pass

        # Parse user input to handle multimodal content (images, files)
        # Data Agent only accepts text, so we convert everything to text
        query_text = request.user_input
        try:
            parts = json.loads(request.user_input)
            if isinstance(parts, list):
                # Extract text parts only, skip images/files
                text_parts = []
                for part in parts:
                    if isinstance(part, dict):
                        if part.get("type") == "text":
                            text_parts.append(part.get("data", ""))
                        elif part.get("type") in ["image", "file"]:
                            # Add reference instead of actual data
                            filename = part.get("name", "unknown")
                            text_parts.append(f"[{part['type'].title()} uploaded: {filename}]")
                query_text = "\n".join(text_parts) if text_parts else request.user_input
        except (json.JSONDecodeError, Exception):
            # Not JSON or parsing failed, use as-is
            pass

        # Save user message immediately before streaming starts
        # This ensures user message is always saved even if stream fails
        user_message_timestamp = time.time()
        try:
            ConversationService.add_message(
                session_id=thread_id,
                role="user",
                content=query_text,
                timestamp=user_message_timestamp,
                user_id=request.user_id,
                encryption_enabled=should_redact_conversation_messages_for(getattr(request, "agent_type", None))
            )
        except Exception as save_error:
            logger.error(f"Failed to save user message: {save_error}", exc_info=True)

        # Shared state for conversation messages (will be populated during streaming)
        conversation_state = {"messages": [], "user_timestamp": user_message_timestamp}

        # Create event stream that calls Data Agent API and converts response
        async def data_agent_event_stream() -> AsyncGenerator[str, None]:
            try:
                # Yield session init event
                init_event = {
                    "type": "session_init",
                    "session_id": thread_id,
                    "content": {"parts": []},
                }
                yield f"{json.dumps(init_event, default=str)}\n"

                # Stream events from Data Agent API
                async for data_agent_event in _stream_data_agent_api(
                    query=query_text,  # Use parsed text query
                    thread_id=thread_id,
                    token=data_agent_token,
                ):
                    event_type = data_agent_event.get("type", "unknown")
                    event_data = data_agent_event.get("data", {})

                    # Handle different Data Agent event types
                    if event_type == "start":
                        # Processing started
                        logger.info("Data Agent processing started")

                    elif event_type == "heartbeat":
                        # Heartbeat - skip
                        continue

                    elif event_type == "status":
                        # Status update with agent messages, tool results, or interrupts
                        raw_token = event_data.get("raw_token", [])

                        if len(raw_token) > 1 and isinstance(raw_token[1], dict):
                            # Delegate to appropriate handler based on event type
                            if "__interrupt__" in raw_token[1]:
                                async for event_json in DataAgentStatusEventHandler.handle_interrupt_event(
                                    raw_token, thread_id, conversation_state["messages"]
                                ):
                                    yield event_json

                            elif "agent" in raw_token[1]:
                                async for event_json in DataAgentStatusEventHandler.handle_agent_event(
                                    raw_token, thread_id, conversation_state["messages"]
                                ):
                                    yield event_json

                            elif "tools" in raw_token[1]:
                                async for event_json in DataAgentStatusEventHandler.handle_tools_event(
                                    raw_token, thread_id, conversation_state["messages"]
                                ):
                                    yield event_json

                    elif event_type == "complete":
                        # Processing complete
                        logger.info("Data Agent processing completed")
                        break

                # Yield final completion event
                final_event = {
                    "type": "final_response",
                    "session_id": thread_id,
                    "content": {"role": "assistant", "parts": []},
                    "final": True,
                }
                yield f"{json.dumps(final_event, default=str)}\n"

                logger.info("Data Agent chat session completed successfully for %s", thread_id)

            except httpx.HTTPStatusError as http_err:
                logger.exception("Data Agent API HTTP error")
                error_event = {
                    "type": "error",
                    "session_id": thread_id,
                    "message": f"Data Agent API error: {http_err.response.status_code}",
                }
                yield f"{json.dumps(error_event, default=str)}\n"
            except Exception as err:
                logger.exception("Error in Data Agent stream")
                error_event = {
                    "type": "error",
                    "session_id": thread_id,
                    "message": f"Error processing request: {err!s}",
                }
                yield f"{json.dumps(error_event, default=str)}\n"

        # Schedule background task to save assistant messages
        # This runs after streaming completes or client disconnects
        async def save_assistant_messages_bg():
            """Background task to save assistant messages."""
            try:
                messages = conversation_state["messages"]
                await _save_data_agent_messages(
                    thread_id=thread_id,
                    conversation_messages=messages,
                    user_id=request.user_id,
                    agent_type=getattr(request, "agent_type", None),
                    base_timestamp=conversation_state["user_timestamp"],
                )
            except Exception as save_error:
                logger.exception(f"Failed to save assistant messages: {save_error}")

        background_tasks.add_task(save_assistant_messages_bg)

        return StreamingResponse(
            data_agent_event_stream(), media_type="application/x-ndjson"
        )

    except Exception as err:
        logger.exception("ERROR in chat_adk_agent_data_agent")
        raise HTTPException(status_code=500, detail=str(err)) from err


# Helper classes and functions for Data Agent integration


class DataAgentEventConverter:
    """Convert Data Agent API events to standard tool event format."""

    @staticmethod
    def create_tool_call_events(agent_messages: list[dict], session_id: str) -> list[dict]:
        """
        Convert Data Agent agent messages with tool_calls to standard tool_call events.

        Format matches ToolEventHandlers.handle_tool_start() from app/streaming/tool_management.py
        """
        events = []
        for message in agent_messages:
            tool_calls = message.get("tool_calls", [])
            for tool_call in tool_calls:
                event = {
                    "type": "tool_call",
                    "content": {
                        "role": "assistant",
                        "parts": [{
                            "function_call": {
                                "name": tool_call.get("name", "unknown"),
                                "args": tool_call.get("args", {})
                            }
                        }]
                    },
                    "session_id": session_id
                }
                events.append(event)
                logger.info("Tool call: %s", tool_call.get("name", "unknown"))
        return events

    @staticmethod
    def create_tool_response_events(tool_messages: list[dict], session_id: str) -> list[dict]:
        """
        Convert Data Agent tool messages to standard tool_response events.

        Format matches ToolEventHandlers.handle_tool_end() from app/streaming/tool_management.py
        """
        events = []
        for message in tool_messages:
            tool_name = message.get("name", "unknown")
            content = message.get("content", "")

            event = {
                "type": "tool_response",
                "content": {
                    "role": "assistant",
                    "parts": [{
                        "function_response": {
                            "name": tool_name,
                            "response": {
                                "result": content,
                                "metadata": {}
                            }
                        }
                    }]
                },
                "session_id": session_id
            }
            events.append(event)
            logger.info("Tool response: %s (%d chars)", tool_name, len(content))
        return events

    @staticmethod
    def extract_interrupt_message(interrupt_data: list) -> Optional[str]:
        """
        Extract user-facing message from Data Agent interrupt event.

        Returns the message content if found, None otherwise.
        """
        for interrupt_str in interrupt_data:
            try:
                if "message" in str(interrupt_str):
                    match = re.search(r"['\"]message['\"]:\s*['\"](.+?)['\"](?:,|\})", str(interrupt_str))
                    if match:
                        message_content = match.group(1)
                        logger.info("Extracted message from interrupt: %s", message_content[:100])
                        return message_content
            except Exception:
                logger.exception("Error processing interrupt")
        return None

    @staticmethod
    def create_agent_response_event(content: str, session_id: str) -> dict:
        """Create a standard agent_response event."""
        return {
            "type": "agent_response",
            "content": {
                "role": "assistant",
                "parts": [{"text": content}],
            },
            "session_id": session_id,
        }


class DataAgentStatusEventHandler:
    """Handle different types of Data Agent status events."""

    @staticmethod
    async def handle_interrupt_event(
        raw_token: list,
        thread_id: str,
        conversation_messages: list
    ) -> AsyncGenerator[str, None]:
        """Process interrupt events and yield agent response."""
        interrupt_data = raw_token[1].get("__interrupt__", [])

        message_content = DataAgentEventConverter.extract_interrupt_message(interrupt_data)
        if message_content:
            # Yield to frontend
            event = DataAgentEventConverter.create_agent_response_event(message_content, thread_id)
            yield f"{json.dumps(event, default=str)}\n"

            # Save for database
            conversation_messages.append({
                "content": message_content,
                "type": "ai"
            })

    @staticmethod
    async def handle_agent_event(
        raw_token: list,
        thread_id: str,
        conversation_messages: list
    ) -> AsyncGenerator[str, None]:
        """Process agent messages with tool calls."""
        agent_data = raw_token[1].get("agent", {})
        messages = agent_data.get("messages", [])

        # Generate tool_call events
        tool_call_events = DataAgentEventConverter.create_tool_call_events(messages, thread_id)

        # Save tool_call events to database in frontend format (not raw Data Agent format)
        for tool_event in tool_call_events:
            # Save as JSON string so it can be parsed correctly when retrieved
            conversation_messages.append({
                "content": json.dumps(tool_event),
                "type": "assistant"  # Save as assistant message
            })
            yield f"{json.dumps(tool_event, default=str)}\n"

        # Yield text content if exists
        if messages:
            latest_message = messages[-1]
            content = latest_message.get("content", "")
            if content:
                event = DataAgentEventConverter.create_agent_response_event(content, thread_id)
                # Also save text content normally
                conversation_messages.append({
                    "content": content,
                    "type": "ai"
                })
                yield f"{json.dumps(event, default=str)}\n"

    @staticmethod
    async def handle_tools_event(
        raw_token: list,
        thread_id: str,
        conversation_messages: list
    ) -> AsyncGenerator[str, None]:
        """Process tool execution results."""
        tools_data = raw_token[1].get("tools", {})
        messages = tools_data.get("messages", [])

        # Generate tool_response events
        tool_response_events = DataAgentEventConverter.create_tool_response_events(messages, thread_id)

        # Save tool_response events to database in frontend format (not raw Data Agent format)
        for tool_event in tool_response_events:
            # Save as JSON string so it can be parsed correctly when retrieved
            conversation_messages.append({
                "content": json.dumps(tool_event),
                "type": "assistant"  # Save as assistant message
            })
            yield f"{json.dumps(tool_event, default=str)}\n"


async def _save_data_agent_messages(
    thread_id: str,
    conversation_messages: list,
    user_id: str,
    agent_type: str | None,
    base_timestamp: float,
) -> None:
    """
    Save Data Agent assistant messages to database.

    Note: User message is already saved immediately before streaming starts.

    Args:
        thread_id: Session/thread identifier
        conversation_messages: List of assistant messages from Data Agent
        user_id: User identifier
        base_timestamp: Base timestamp for message ordering
    """
    if conversation_messages:
        await _save_data_agent_conversation(
            thread_id=thread_id,
            conversation_history=conversation_messages,
            user_id=user_id,
            agent_type=agent_type,
            base_timestamp=base_timestamp,
        )


async def _get_data_agent_auth_token(auth_session_id: Optional[str]) -> Optional[str]:
    """
    Get Data Agent authentication token via OAuth token exchange.

    Exchanges the user's analytics-portal session token for a Data Agent-specific token.
    """
    from app.services.data_agent_auth_service import DataAgentAuthService

    return await DataAgentAuthService.get_data_agent_token(auth_session_id)


async def _stream_data_agent_api(
    query: str, thread_id: str, token: str
) -> AsyncGenerator[dict, None]:
    """
    Stream events from Data Agent /generate_analytics API.

    Data Agent returns Server-Sent Events (SSE) format where each line starts
    with "data: " followed by JSON.

    Args:
        query: User query text
        thread_id: Thread/session ID for the Data Agent API
        token: JWT authentication token

    Yields:
        Parsed event dictionaries from the Data Agent API
    """
    data_agent_url = app_config.datagpt_api_url

    async with httpx.AsyncClient(timeout=300.0) as client:
        logger.info(
            "Calling Data Agent API (streaming): query=%s, thread_id=%s",
            query[:100],
            thread_id,
        )

        async with client.stream(
            "POST",
            data_agent_url,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            json={"query": query, "thread_id": thread_id},
        ) as response:
            logger.info("Data Agent API response status: %d", response.status_code)
            # Response headers may echo Authorization/Set-Cookie - log only content-type for debugging.
            logger.info(
                "Data Agent API response content-type: %s",
                response.headers.get("content-type", "<unknown>"),
            )

            response.raise_for_status()

            # Process SSE stream line by line
            buffer = ""
            async for chunk in response.aiter_text():
                buffer += chunk

                # Process complete lines
                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    line = line.strip()

                    # Skip empty lines
                    if not line:
                        continue

                    # Parse SSE format: "data: {...}"
                    if line.startswith("data: "):
                        json_str = line[6:]  # Remove "data: " prefix
                        try:
                            event_data = json.loads(json_str)
                            yield event_data
                        except json.JSONDecodeError as e:
                            logger.warning("Failed to parse Data Agent SSE event: %s", e)
                            continue

            logger.info("Data Agent API streaming completed")


async def _save_data_agent_conversation(
    thread_id: str,
    conversation_history: list[dict],
    user_id: str,
    agent_type: str | None,
    base_timestamp: float,
) -> None:
    """
    Save Data Agent conversation history to the database.

    Args:
        thread_id: Session/thread identifier
        conversation_history: List of message dictionaries from Data Agent
        user_id: User identifier
        base_timestamp: Base timestamp for message ordering (used as minimum threshold)
    """
    # Role mapping for Data Agent message types
    ROLE_MAP = {"human": "user", "ai": "assistant"}

    try:
        # Track last timestamp to ensure monotonic ordering
        last_timestamp = base_timestamp

        # Process each message from the conversation history
        for message in conversation_history:
            # Capture actual timestamp when saving each message
            current_timestamp = time.time()

            # Ensure timestamps are monotonically increasing
            # If current time is earlier than expected (clock skew), use incremental fallback
            if current_timestamp <= last_timestamp:
                timestamp = last_timestamp + 0.001  # 1ms increment as fallback
            else:
                timestamp = current_timestamp

            last_timestamp = timestamp

            # Extract message content and role
            content = message.get("content", "")
            message_type = message.get("type", "")

            # Map Data Agent message types to our roles
            role = ROLE_MAP.get(message_type, "assistant")

            # Save message to database
            if content and content.strip():
                try:
                    ConversationService.add_message(
                        session_id=thread_id,
                        role=role,
                        content=content,
                        timestamp=timestamp,
                        user_id=user_id,
                        encryption_enabled=should_redact_conversation_messages_for(agent_type)
                    )
                except Exception as msg_error:
                    logger.error(f"Failed to save message: {msg_error}", exc_info=True)

    except Exception as e:
        logger.exception(f"Failed to save Data Agent conversation: {e}")

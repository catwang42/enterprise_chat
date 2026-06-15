import json
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.agents.config.permissions import (
    should_redact_conversation_messages_for,
)
from app.core.config import app_config, logger
from app.services.agent_service import agent_service
from app.storage.connection import get_session
from app.storage.models import ADKSession
from app.utils.chat_encryption_utils import decrypt_for_user

session_router = APIRouter()


class MessageCreate(BaseModel):
    sender: str
    content: str


class SessionCreate(BaseModel):
    title: str
    user_id: str
    session_id: str | None = None  # Optional session_id for resuming


class MessageOut(BaseModel):
    id: int
    sender: str
    content: str
    timestamp: str

    class Config:
        orm_mode = True


class SessionOut(BaseModel):
    id: int
    session_id: str
    title: str
    app_name: str | None = None
    created_at: str | None
    metadata_json: dict | None = None

    class Config:
        orm_mode = True


@session_router.get("/sessions", response_model=list[SessionOut])
def list_sessions(  # noqa: ANN201
    db: Annotated[Session, Depends(get_session)],
    user_id: Annotated[
        str, Query(description="User ID for session lookup (required)")
    ] = ...,
    app: Annotated[
        str | None, Query(description="Agent name to filter sessions (optional)")
    ] = None,
):
    if not user_id:
        raise HTTPException(status_code=400, detail="user_id is required")
    agent_name = app if app else None
    logger.info(f"list_sessions called with user_id='{user_id}', agent_name='{agent_name}'")

    # Redaction policy: If this agent is configured to redact conversation messages,
    # do not provide any conversation history.
    
    logger.debug(f"/sessions agent_name: {agent_name}")
    is_private_agent = should_redact_conversation_messages_for(agent_name)
    logger.debug(f"agent {agent_name} is_private_agent: {is_private_agent}")
    try:
        if is_private_agent and not app_config.feature_use_message_encryption:
            logger.info(f"Redaction enabled for agent: {agent_name}")
            return []
    except Exception as e:
        # If agent lookup fails, proceed with normal behavior
        logger.warning(f"Error checking redaction policy: {e}")

    try:
        # Import here to avoid circular imports
        from sqlalchemy import func, text

        from app.storage.models import ADKSession, ConversationMessage

        # Get unique sessions from conversation_messages table with optional app filtering
        # Use window function to get the content of the chronologically first message

        if agent_name:
            # When app filtering is requested, join with adk_sessions table
            # Use window function to get first message content properly
            subquery = db.query(
                ConversationMessage.session_id,
                ConversationMessage.timestamp,
                ConversationMessage.content,
                ADKSession.conversation_title,
                ADKSession.created_at,
                ADKSession.metadata_json,
                ADKSession.app_name,
                func.row_number().over(
                    partition_by=ConversationMessage.session_id,
                    order_by=ConversationMessage.timestamp
                ).label("rn")
            ).join(
                ADKSession, ConversationMessage.session_id == ADKSession.session_id
            ).filter(
                ConversationMessage.user_id == user_id,
                ADKSession.app == agent_name
            ).subquery()

            query = db.query(
                subquery.c.session_id,
                subquery.c.timestamp.label("first_timestamp"),
                subquery.c.content.label("first_content"),
                subquery.c.conversation_title,
                subquery.c.created_at,
                subquery.c.metadata_json,
                subquery.c.app_name,
            ).filter(subquery.c.rn == 1)
        else:
            # When no app filtering, still need to join with adk_sessions to get conversation_title
            # Use window function to get first message content properly
            subquery = db.query(
                ConversationMessage.session_id,
                ConversationMessage.timestamp,
                ConversationMessage.content,
                ADKSession.conversation_title,
                ADKSession.created_at,
                ADKSession.metadata_json,
                ADKSession.app_name,
                func.row_number().over(
                    partition_by=ConversationMessage.session_id,
                    order_by=ConversationMessage.timestamp
                ).label("rn")
            ).join(
                ADKSession, ConversationMessage.session_id == ADKSession.session_id
            ).filter(
                ConversationMessage.user_id == user_id
            ).subquery()

            query = db.query(
                subquery.c.session_id,
                subquery.c.timestamp.label("first_timestamp"),
                subquery.c.content.label("first_content"),
                subquery.c.conversation_title,
                subquery.c.created_at,
                subquery.c.metadata_json,
                subquery.c.app_name,
            ).filter(subquery.c.rn == 1)

        sessions_data = query.order_by(text("created_at DESC")).all()

        logger.info(f"Found {len(sessions_data)} raw sessions from database for user_id='{user_id}', agent_name='{agent_name}'")

        # Convert to SessionOut format
        sessions = []
        for i, (session_id, first_timestamp, first_content, conversation_title, created_at, metadata_json, app_name) in enumerate(sessions_data):
            # Use conversation_title if available, otherwise fall back to first message (truncated)
            if conversation_title:
                title = conversation_title
            else:
                if is_private_agent and app_config.feature_use_message_encryption:
                    # Decrypt first_content if it's encrypted
                    try:
                        parsed_content = json.loads(first_content)
                        if isinstance(parsed_content, dict) and "nonce" in parsed_content and "ciphertext" in parsed_content:
                            # This is encrypted content, decrypt it
                            nonce_b64 = parsed_content["nonce"]
                            ciphertext_b64 = parsed_content["ciphertext"]
                            first_content = decrypt_for_user(user_id, nonce_b64, ciphertext_b64)
                            logger.debug(f"Decrypted first message for session {session_id} title")
                    except (json.JSONDecodeError, KeyError, ValueError):
                        # Not encrypted, use as-is
                        pass
                    except Exception as decrypt_error:
                        logger.warning(f"Failed to decrypt first message for session {session_id}: {decrypt_error}")
                        # Use original content if decryption fails

                title = first_content[:50] + "..." if len(first_content) > 50 else first_content

            sessions.append(SessionOut(
                id=i + 1,  # Generate sequential IDs
                session_id=session_id,
                title=title,
                app_name=app_name,
                created_at=created_at.isoformat(),
                metadata_json=metadata_json,
            ))

        agent_filter_msg = f" for agent '{agent_name}'" if agent_name else ""
        logger.info(f"Retrieved {len(sessions)} conversation sessions for user {user_id}{agent_filter_msg}")
        return sessions

    except OperationalError as e:
        # Database connection issue - log and return empty list for now
        logger.warning(f"Database connection issue in list_sessions: {e}")
        logger.info("Returning empty session list due to database connectivity issues")
        return []
    except Exception as e:
        # Other database errors
        logger.error(f"Unexpected error in list_sessions: {e}")
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve sessions. Please try again later."
        ) from e


@session_router.get("/session/{session_id}/events")
async def get_session_events(  # noqa: ANN201
    session_id: str,
    user_id: Annotated[
        str, Query(description="User ID for session lookup (required)")
    ] = ...,
    app_name: Annotated[
        str, Query(description="App name for session lookup (required)")
    ] = ...,
):
    """
    Get session events (converted to use ConversationService instead of ADK)
    """
    if not user_id or not app_name:
        raise HTTPException(status_code=400, detail="user_id and app_name are required")

    # Redaction policy: If this agent is configured to redact conversation messages,
    # do not provide any conversation history.
    try:
        agent_name = agent_service.get_agent_name_by_app_name(app_name)
        if should_redact_conversation_messages_for(agent_name):
            logger.info(f"Redaction enabled for agent: {agent_name}")
            return []
    except Exception as e:
        # If agent lookup fails, proceed with normal behavior
        logger.warning(f"Error checking redaction policy: {e}")

    try:
        # Import here to avoid circular imports
        from app.storage.conversation_service import ConversationService

        # Get conversation messages from the conversation service
        messages = ConversationService.get_conversation_messages(session_id)

        if not messages:
            raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

        # Convert to events format
        events = []
        for message in messages:
            if message.role == "user":
                events.append({
                    "type": "user_message",
                    "content": {"role": "user", "parts": [{"text": message.content}]},
                    "timestamp": message.timestamp,
                    "session_id": session_id
                })
            elif message.role == "assistant":
                content = message.content.strip()

                # Check if content is a tool call/response in [TOOL:name] format
                if content.startswith("[TOOL:") and "]" in content:
                    # Parse tool format: [TOOL:tool_name] description using string operations
                    end_bracket = content.find("]")
                    if end_bracket != -1:
                        tool_name = content[6:end_bracket]  # Skip "[TOOL:" prefix
                        tool_description = content[end_bracket + 1:].strip()

                        logger.info(f"🔧 Converting stored tool format to frontend format: {tool_name}")

                        # Check if this is a tool call or tool response
                        if tool_description.startswith("Called with args:"):
                            # This is a tool call - extract args
                            args_text = tool_description.replace("Called with args:", "").strip()
                            try:
                                # Try to parse the args (handle both dict and string representations)
                                import ast
                                args = ast.literal_eval(args_text) if args_text else {}
                            except (ValueError, SyntaxError):
                                # If parsing fails, store as string
                                args = {"raw_args": args_text}

                            # Convert to frontend tool call format with function_call structure
                            events.append({
                                "type": "tool_call",
                                "content": {
                                    "role": "assistant",
                                    "parts": [{
                                        "function_call": {
                                            "name": tool_name,
                                            "args": args
                                        }
                                    }]
                                },
                                "timestamp": message.timestamp,
                                "session_id": session_id
                            })
                        else:
                            # This is a tool response - the description is the result
                            events.append({
                                "type": "tool_response",
                                "content": {
                                    "role": "assistant",
                                    "parts": [{
                                        "function_response": {
                                            "name": tool_name,
                                            "response": {
                                                "result": tool_description,
                                                "metadata": {}  # Historical messages don't have metadata
                                            }
                                        }
                                    }]
                                },
                                "timestamp": message.timestamp,
                                "session_id": session_id
                            })
                    else:
                        # Malformed tool format, treat as regular text
                        events.append({
                            "type": "assistant_message",
                            "content": {"role": "assistant", "parts": [{"text": message.content}]},
                            "timestamp": message.timestamp,
                            "session_id": session_id
                        })
                # Check if content is a thinking message with [THINKING] prefix
                elif content.startswith("[THINKING]"):
                    # Extract thinking content
                    thinking_content = content.replace("[THINKING]", "").strip()
                    events.append({
                        "type": "thinking_block",
                        "content": thinking_content,
                        "timestamp": message.timestamp,
                        "session_id": session_id
                    })
                else:
                    # Regular assistant message
                    events.append({
                        "type": "assistant_message",
                        "content": {"role": "assistant", "parts": [{"text": message.content}]},
                        "timestamp": message.timestamp,
                        "session_id": session_id
                    })

        return events

    except HTTPException:
        # Re-raise HTTPExceptions (like 404) without wrapping
        raise
    except Exception as err:
        msg = f"Error fetching session events for session {session_id}: {err}"
        logger.exception(msg)
        raise HTTPException(status_code=500, detail=msg) from err


@session_router.get("/session/{session_id}/state", response_model=dict)
async def get_session_state(  # noqa: ANN201
    session_id: str,
    user_id: Annotated[
        str, Query(description="User ID for session lookup (required)")
    ] = ...,  # required
    app_name: Annotated[
        str, Query(description="App name for session lookup (required)")
    ] = ...,  # required
):
    """
    Retrieve the current session state and event history for a given session.
    This endpoint is for frontend to restore chat state/history.

    Uses ConversationService with PostgreSQL persistence.
    """
    if not user_id or not app_name:
        raise HTTPException(status_code=400, detail="user_id and app_name are required")

    # Redaction policy: If this agent is configured to redact conversation messages,
    # do not provide any conversation history.
    try:
        agent_name = agent_service.get_agent_name_by_app_name(app_name)
        if should_redact_conversation_messages_for(agent_name):
            if not app_config.feature_use_message_encryption:
                logger.info(f"Redaction enabled for agent: {agent_name}")
                return {"session_id": session_id, "state": {}, "events": []}
    except Exception as e:
        # If agent lookup fails, proceed with normal behavior
        logger.warning(f"Error checking redaction policy: {e}")

    try:
        # Import here to avoid circular imports
        # Get conversation messages from the conversation service
        import time

        from app.storage.conversation_service import ConversationService
        start_time = time.time()
        messages = ConversationService.get_conversation_messages(session_id)
        load_time = time.time() - start_time
        logger.info(f"⏱️ PERFORMANCE: Loaded {len(messages)} messages in {load_time:.2f}s for session {session_id}")

        if messages:
            # Convert ConversationMessage objects to frontend-compatible events
            events = []

            # CRITICAL FIX: Deduplicate messages before processing to prevent infinite loops
            seen_messages = set()
            deduplicated_messages = []

            for message in messages:
                # Create a deduplication key based on content and timestamp
                message_key = f"{message.content[:100]}_{message.timestamp}"
                if message_key not in seen_messages:
                    seen_messages.add(message_key)
                    deduplicated_messages.append(message)
                else:
                    logger.debug(f"🔄 DEDUP: Skipping duplicate message at timestamp {message.timestamp}")

            logger.info(f"📊 DEDUP RESULTS: {len(messages)} original messages → {len(deduplicated_messages)} after deduplication")

            # EMERGENCY BRAKE: If still too many messages, take only the most recent ones
            if len(deduplicated_messages) > 1000:  # Emergency limit
                logger.warning(f"🚨 EMERGENCY: Too many messages ({len(deduplicated_messages)}), keeping only most recent 1000")
                deduplicated_messages = sorted(deduplicated_messages, key=lambda m: m.timestamp)[-1000:]

            for message in deduplicated_messages:
                if message.role == "user":
                    # Check for summarization events stored as user messages
                    actual_message_type = getattr(message, "message_type", None)
                    if actual_message_type == "summarization_start":
                        meta = getattr(message, "metadata_json", None) or {}
                        events.append({
                            "type": "summarization_start",
                            "session_id": session_id,
                            "metadata": meta,
                            "timestamp": message.timestamp
                        })
                        # Extract summary content from combined XML message
                        summary_content = ""
                        try:
                            import re
                            match = re.search(r"<summarization-result>(.*?)</summarization-result>", message.content, re.DOTALL)
                            if match:
                                result_data = json.loads(match.group(1))
                                summary_content = result_data.get("content", "")
                        except Exception:
                            pass
                        events.append({
                            "type": "summarization_result",
                            "session_id": session_id,
                            "content": summary_content,
                            "metadata": meta,
                            "timestamp": message.timestamp
                        })
                        logger.info("✅ Reconstructed summarization events from database")
                        continue

                    # Check if user message content is multimodal (JSON array)
                    logger.info(f"Processing user message: {message.content[:100]}...")
                    try:
                        # Try to parse as JSON first to detect multimodal content
                        parsed_content = json.loads(message.content)
                        logger.info(f"User message parsed as JSON successfully: {type(parsed_content)}")
                        if isinstance(parsed_content, list):
                            logger.info(f"User message is multimodal list with {len(parsed_content)} items")
                            # This is multimodal content, pass the original JSON string as-is
                            # The frontend extractFileAttachments function expects the raw JSON string
                            events.append({
                                "type": "user_message",
                                "content": {"role": "user", "parts": [{"text": message.content}]},
                                "timestamp": message.timestamp,
                                "session_id": session_id
                            })
                        else:
                            logger.info(f"User message is JSON but not array: {type(parsed_content)}")
                            # JSON but not array, treat as text
                            events.append({
                                "type": "user_message",
                                "content": {"role": "user", "parts": [{"text": message.content}]},
                                "timestamp": message.timestamp,
                                "session_id": session_id
                            })
                    except (json.JSONDecodeError, ValueError) as e:
                        logger.info(f"User message not JSON, treating as text: {e}")
                        # Not JSON, treat as regular text
                        events.append({
                            "type": "user_message",
                            "content": {"role": "user", "parts": [{"text": message.content}]},
                            "timestamp": message.timestamp,
                            "session_id": session_id
                        })
                elif message.role == "assistant":
                    # Check if content is structured JSON (tool call event)
                    logger.info(f"Processing assistant message: {message.content[:100]}...")

                    # Check message_type for structured events (summarization, etc.)
                    # Handle NULL message_type (existing messages before migration) by using role
                    actual_message_type = getattr(message, "message_type", None) or message.role

                    if actual_message_type and actual_message_type not in ("user", "assistant"):
                        # This is a special structured event
                        if actual_message_type == "summarization_start":
                            # Reconstruct summarization_start event with metadata
                            events.append({
                                "type": "summarization_start",
                                "session_id": session_id,
                                "metadata": getattr(message, "metadata_json", None) or {},
                                "timestamp": message.timestamp
                            })
                            logger.info("✅ Reconstructed summarization_start event from database")
                            continue
                        if actual_message_type == "summarization_result":
                            # Reconstruct summarization_result event with metadata
                            events.append({
                                "type": "summarization_result",
                                "session_id": session_id,
                                "content": message.content,
                                "metadata": getattr(message, "metadata_json", None) or {},
                                "timestamp": message.timestamp
                            })
                            logger.info(f"✅ Reconstructed summarization_result event from database: {len(message.content)} chars")
                            continue
                        # Add more message types here as needed (tool_call, tool_response, etc.)

                    # CRITICAL FIX: Check if this is a thinking block message first
                    if message.content.startswith("[THINKING_BLOCK]") and message.content.endswith("[/THINKING_BLOCK]"):
                        # Extract thinking content from the block using shared utilities
                        from app.utils.text_processing_utils import TagExtractor
                        thinking_content = TagExtractor.extract_thinking_block(message.content)

                        if thinking_content and thinking_content != message.content:
                            thinking_event = {
                                "type": "thinking_block",
                                "content": thinking_content,
                                "timestamp": message.timestamp,
                                "session_id": session_id
                            }
                            events.append(thinking_event)
                            logger.info(f"✅ Extracted thinking block ({len(thinking_content)} chars) from separate message")
                            continue  # Skip further processing for this message

                    # CRITICAL FIX: Check for markdown-wrapped JSON first
                    content_to_parse = message.content.strip()
                    is_markdown_json = False

                    if content_to_parse.startswith("```json") and content_to_parse.endswith("```"):
                        # Extract JSON from markdown wrapper
                        lines = content_to_parse.split("\n")
                        if len(lines) >= 3:
                            content_to_parse = "\n".join(lines[1:-1])
                            is_markdown_json = True
                            logger.info("🎯 MARKDOWN JSON DETECTED: Extracted JSON from markdown wrapper during session restoration")

                    try:
                        # Try to parse as JSON first
                        parsed = json.loads(content_to_parse)

                        # PRIORITY 1: Check if it's a structured event (tool call/response) first
                        if isinstance(parsed, dict) and "content" in parsed and "type" in parsed:
                            logger.info(f"Detected structured event with type: {parsed.get('type')}")
                            # Add missing metadata fields from database message
                            parsed["timestamp"] = message.timestamp
                            parsed["session_id"] = session_id
                            events.append(parsed)
                            logger.info(f"Added structured event to events list: {parsed}")

                        # PRIORITY 2: Check if it has thinking/response structure
                        elif isinstance(parsed, dict) and "thinking" in parsed and "response" in parsed:
                            logger.info("🎯 JSON THINKING/RESPONSE DETECTED: Processing structured content during session restoration")

                            # Process through the same logic as real-time
                            from app.agents.conversation_flow import (
                                process_final_response,
                            )
                            mock_request = type("MockRequest", (), {"enable_extended_thinking": False})()

                            final_response, extracted_thinking = await process_final_response(
                                content_to_parse, mock_request, thinking_streamed_in_realtime=False
                            )

                            # Add thinking event if thinking content exists
                            if extracted_thinking:
                                thinking_event = {
                                    "type": "thinking_block",
                                    "content": extracted_thinking,
                                    "timestamp": message.timestamp,
                                    "session_id": session_id
                                }
                                events.append(thinking_event)
                                logger.info(f"✅ Added thinking event during session restoration ({len(extracted_thinking)} chars)")

                            # Add clean response event
                            if final_response.strip():
                                # Process S3 URLs in the response for visualization display
                                from app.utils.s3_utils import process_s3_urls_in_text
                                processed_response = process_s3_urls_in_text(final_response)

                                events.append({
                                    "type": "assistant_message",
                                    "content": {"role": "assistant", "parts": [{"text": processed_response}]},
                                    "timestamp": message.timestamp,
                                    "session_id": session_id
                                })
                                logger.info("✅ Added clean assistant response during session restoration")

                        # PRIORITY 3: Other JSON structures without expected fields
                        else:
                            logger.info(f"JSON object missing expected fields. Keys: {list(parsed.keys()) if isinstance(parsed, dict) else 'not dict'}")
                            # Treat as regular text - process S3 URLs for visualization display
                            from app.utils.s3_utils import process_s3_urls_in_text
                            processed_content = process_s3_urls_in_text(message.content)

                            events.append({
                                "type": "assistant_message",
                                "content": {"role": "assistant", "parts": [{"text": processed_content}]},
                                "timestamp": message.timestamp,
                                "session_id": session_id
                            })
                    except (json.JSONDecodeError, ValueError) as e:
                        # CRITICAL FIX: Handle "extra data" errors by extracting only the JSON part
                        if "Extra data" in str(e):
                            logger.info("🔧 EXTRA DATA ERROR: Attempting to extract valid JSON from content with extra data")
                            try:
                                # Find the JSON object boundaries
                                content_lines = content_to_parse.split("\n")
                                json_start = -1
                                json_end = -1
                                brace_count = 0

                                for i, line in enumerate(content_lines):
                                    if json_start == -1 and line.strip().startswith("{"):
                                        json_start = i
                                        brace_count = line.count("{") - line.count("}")
                                    elif json_start != -1:
                                        brace_count += line.count("{") - line.count("}")
                                        if brace_count == 0:
                                            json_end = i
                                            break

                                if json_start != -1 and json_end != -1:
                                    json_only = "\n".join(content_lines[json_start:json_end+1])
                                    logger.info(f"🔧 EXTRACTED: JSON from lines {json_start} to {json_end}")

                                    # Try parsing the extracted JSON
                                    parsed = json.loads(json_only)
                                    if isinstance(parsed, dict) and "thinking" in parsed and "response" in parsed:
                                        logger.info("✅ EXTRA DATA FIX: Successfully parsed thinking/response structure")

                                        # Process the extracted JSON
                                        from app.agents.conversation_flow import (
                                            process_final_response,
                                        )
                                        mock_request = type("MockRequest", (), {"enable_extended_thinking": False})()

                                        final_response, extracted_thinking = await process_final_response(
                                            json_only, mock_request, thinking_streamed_in_realtime=False
                                        )

                                        # Add thinking event
                                        if extracted_thinking:
                                            thinking_event = {
                                                "type": "thinking_block",
                                                "content": extracted_thinking,
                                                "timestamp": message.timestamp,
                                                "session_id": session_id
                                            }
                                            events.append(thinking_event)
                                            logger.info(f"✅ Added thinking event from extra data fix ({len(extracted_thinking)} chars)")

                                        # Add clean response
                                        if final_response.strip():
                                            # Process S3 URLs in the response for visualization display
                                            from app.utils.s3_utils import (
                                                process_s3_urls_in_text,
                                            )
                                            processed_response = process_s3_urls_in_text(final_response)

                                            events.append({
                                                "type": "assistant_message",
                                                "content": {"role": "assistant", "parts": [{"text": processed_response}]},
                                                "timestamp": message.timestamp,
                                                "session_id": session_id
                                            })
                                    else:
                                        raise ValueError("Not a thinking/response structure")
                                else:
                                    raise ValueError("Could not find JSON boundaries")

                            except (json.JSONDecodeError, ValueError) as e2:
                                logger.info(f"Extra data fix failed: {e2}, treating as regular text")
                                # Fall back to regular text processing
                                content = message.content
                                thinking_extracted = False

                                # Extract thinking blocks if present using shared utilities
                                from app.utils.text_processing_utils import TagExtractor
                                content, thinking_content = TagExtractor.extract_thinking_block(
                                    content,
                                    remove_from_original=True
                                )

                                if thinking_content:
                                    thinking_extracted = True

                                    # Add thinking event
                                    thinking_event = {
                                        "type": "thinking_block",
                                        "content": thinking_content,
                                        "timestamp": message.timestamp,
                                        "session_id": session_id
                                    }
                                    events.append(thinking_event)
                                    logger.info(f"✅ Extracted thinking block ({len(thinking_content)} chars) from stored message")

                                # Add assistant message only if there's remaining content after thinking extraction
                                if content.strip():
                                    # Process S3 URLs in the content for visualization display
                                    from app.utils.s3_utils import (
                                        process_s3_urls_in_text,
                                    )
                                    processed_content = process_s3_urls_in_text(content)

                                    events.append({
                                        "type": "assistant_message",
                                        "content": {"role": "assistant", "parts": [{"text": processed_content}]},
                                        "timestamp": message.timestamp,
                                        "session_id": session_id
                                    })
                                elif thinking_extracted:
                                    logger.info("✅ Thinking-only message processed, no assistant message content remaining")
                        else:
                            logger.info(f"Not JSON, treating as text: {e}")

                            # Check for thinking block markers before treating as regular text
                            content = message.content
                            thinking_extracted = False

                            # Extract thinking blocks if present using shared utilities
                            from app.utils.text_processing_utils import TagExtractor
                            content, thinking_content = TagExtractor.extract_thinking_block(
                                content,
                                remove_from_original=True
                            )

                            if thinking_content:
                                thinking_extracted = True

                                # Add thinking event
                                thinking_event = {
                                    "type": "thinking_block",
                                    "content": thinking_content,
                                    "timestamp": message.timestamp,
                                    "session_id": session_id
                                }
                                events.append(thinking_event)
                                logger.info(f"✅ Extracted thinking block ({len(thinking_content)} chars) from stored message")

                            # Check if content is a tool call/response in [TOOL:name] format
                            if content.strip().startswith("[TOOL:") and "]" in content:
                                # Parse tool format: [TOOL:tool_name] description using string operations
                                content_stripped = content.strip()
                                if content_stripped.startswith("[TOOL:") and "]" in content_stripped:
                                    end_bracket = content_stripped.find("]")
                                    tool_name = content_stripped[6:end_bracket]  # Skip "[TOOL:" prefix
                                    tool_description = content_stripped[end_bracket + 1:].strip()

                                    logger.info(f"🔧 Converting stored tool format to frontend format: {tool_name}")

                                    # Check if this is a tool call or tool response
                                    if tool_description.startswith("Called with args:"):
                                        # This is a tool call - extract args
                                        args_text = tool_description.replace("Called with args:", "").strip()
                                        try:
                                            # Try to parse the args (handle both dict and string representations)
                                            import ast
                                            args = ast.literal_eval(args_text) if args_text else {}
                                        except (ValueError, SyntaxError):
                                            # If parsing fails, store as string
                                            args = {"raw_args": args_text}

                                        # Convert to frontend tool call format with function_call structure
                                        events.append({
                                            "type": "tool_call",
                                            "content": {
                                                "role": "assistant",
                                                "parts": [{
                                                    "function_call": {
                                                        "name": tool_name,
                                                        "args": args
                                                    }
                                                }]
                                            },
                                            "timestamp": message.timestamp,
                                            "session_id": session_id
                                        })
                                        logger.info(f"✅ Converted tool call: {tool_name} with args")
                                    else:
                                        # This is a tool response - the description is the result
                                        # Process S3 URLs in tool responses for visualization display
                                        from app.utils.s3_utils import (
                                            process_s3_urls_in_text,
                                        )
                                        processed_description = process_s3_urls_in_text(tool_description)

                                        events.append({
                                            "type": "tool_response",
                                            "content": {
                                                "role": "assistant",
                                                "parts": [{
                                                    "function_response": {
                                                        "name": tool_name,
                                                        "response": {
                                                            "result": processed_description,
                                                            "metadata": {}  # Historical messages don't have metadata
                                                        }
                                                    }
                                                }]
                                            },
                                            "timestamp": message.timestamp,
                                            "session_id": session_id
                                        })
                                        logger.info(f"✅ Converted tool response: {tool_name}")
                                else:
                                    # Malformed tool format, treat as regular text
                                    # Process S3 URLs in the content for visualization display
                                    from app.utils.s3_utils import (
                                        process_s3_urls_in_text,
                                    )
                                    processed_content = process_s3_urls_in_text(content)

                                    events.append({
                                        "type": "assistant_message",
                                        "content": {"role": "assistant", "parts": [{"text": processed_content}]},
                                        "timestamp": message.timestamp,
                                        "session_id": session_id
                                    })
                            # Check if content is a thinking message with [THINKING] prefix
                            elif content.strip().startswith("[THINKING]"):
                                # Extract thinking content
                                thinking_content = content.replace("[THINKING]", "").strip()
                                thinking_event = {
                                    "type": "thinking_block",
                                    "content": thinking_content,
                                    "timestamp": message.timestamp,
                                    "session_id": session_id
                                }
                                events.append(thinking_event)
                                logger.info(f"✅ Converted thinking message ({len(thinking_content)} chars)")
                            # Add regular assistant message if there's remaining content after thinking extraction
                            elif content.strip():
                                # Process S3 URLs in the content for visualization display
                                from app.utils.s3_utils import process_s3_urls_in_text
                                processed_content = process_s3_urls_in_text(content)

                                events.append({
                                    "type": "assistant_message",
                                    "content": {"role": "assistant", "parts": [{"text": processed_content}]},
                                    "timestamp": message.timestamp,
                                    "session_id": session_id
                                })
                            elif thinking_extracted:
                                logger.info("✅ Thinking-only message processed, no assistant message content remaining")

            # CRITICAL FIX: Sort events chronologically to ensure proper ordering
            # This ensures thinking blocks appear before their corresponding tool calls
            events.sort(key=lambda e: e.get("timestamp", 0))

            processing_time = time.time() - start_time
            logger.info(f"⏱️ PERFORMANCE: Converted to {len(events)} events in {processing_time:.2f}s total for session {session_id}")

            # Count and log tool call events for debugging
            tool_call_events = [e for e in events if e.get("type") in ["tool_call", "tool_response"]]
            thinking_events = [e for e in events if e.get("type") == "thinking_block"]
            logger.info(f"Found {len(tool_call_events)} tool call/response events and {len(thinking_events)} thinking events in session {session_id}")

            # Log the chronological order for debugging
            logger.info("📋 CHRONOLOGICAL EVENT ORDER:")
            for i, event in enumerate(events):
                event_type = event.get("type", "unknown")
                timestamp = event.get("timestamp", 0)
                logger.info(f"  {i}: {event_type} at {timestamp}")

            for i, tool_event in enumerate(tool_call_events):
                logger.info(f"Tool event {i}: type={tool_event.get('type')}, content_parts={len(tool_event.get('content', {}).get('parts', []))}")

            return {
                "session_id": session_id,
                "state": {"messages": events},
                "events": events
            }
        logger.info(f"No messages found in conversation service for session {session_id}")
        return {"session_id": session_id, "state": {}, "events": []}

    except Exception as err:
        msg = f"Error fetching session state for session {session_id}: {err}"
        logger.exception(msg)
        raise HTTPException(status_code=500, detail=msg) from err


@session_router.post("/session/{session_id}/event", status_code=201)
async def append_event_to_session(  # noqa: ANN201
    session_id: str,
    event: dict,
    user_id: Annotated[
        str, Query(description="User ID for session lookup (required)")
    ] = ...,  # required
    app_name: Annotated[
        str, Query(description="App name for session lookup (required)")
    ] = ...,  # required
):
    """
    Append an event to the session - now using ConversationService instead of ADK.
    Events are stored as conversation messages in PostgreSQL.
    """
    if not user_id or not app_name:
        raise HTTPException(status_code=400, detail="user_id and app_name are required")

    try:
        # Import here to avoid circular imports
        from app.storage.conversation_service import ConversationService

        # Extract content from event and determine role
        event_type = event.get("type", "")
        content_data = event.get("content", {})

        if event_type == "user_message":
            role = "user"
            # Extract text from parts array
            parts = content_data.get("parts", [])
            content = ""
            for part in parts:
                if isinstance(part, dict) and "text" in part:
                    content += part["text"]

        elif event_type == "assistant_message":
            role = "assistant"
            # Extract text from parts array
            parts = content_data.get("parts", [])
            content = ""
            for part in parts:
                if isinstance(part, dict) and "text" in part:
                    content += part["text"]
        else:
            logger.warning(f"Unknown event type: {event_type}")
            return {"status": "skipped", "reason": "unknown_event_type"}

        if content:
            # Store the message
            agent_name_for_redact = agent_service.get_agent_name_by_app_name(app_name)
            ConversationService.add_message(
                session_id=session_id,
                role=role,
                content=content,
                timestamp=event.get("timestamp"),
                user_id=user_id,
                encryption_enabled=should_redact_conversation_messages_for(agent_name_for_redact)
            )
            logger.info(f"Added {role} message to session {session_id}")

        return {"status": "ok"}

    except Exception as err:
        msg = f"Error appending event to session {session_id}: {err}"
        logger.exception(msg)
        raise HTTPException(status_code=400, detail=msg) from err


@session_router.put("/session/{session_id}/rename")
async def rename_session(
    session_id: str,
    new_title: str,
    db: Annotated[Session, Depends(get_session)]
) -> dict:
    """
    Rename a session by updating its conversation_title.
    Note: This sets the custom user-editable title, NOT the app_name (agent type).
    """
    # Get the session
    adk_session = (
        db.query(ADKSession).filter(ADKSession.session_id == session_id).first()
    )
    if not adk_session:
        raise HTTPException(status_code=404, detail="Session not found")

    try:
        # Update the conversation_title (NOT app_name!)
        adk_session.conversation_title = new_title.strip() if new_title.strip() else None
        adk_session.updated_at = datetime.utcnow()
        db.commit()

        logger.info(f"Renamed session {session_id} to '{new_title}'")
        return {
            "session_id": session_id,
            "conversation_title": adk_session.conversation_title,
            "app_name": adk_session.app_name,  # Return both so frontend knows the fallback
            "success": True
        }

    except Exception as e:
        db.rollback()
        logger.error(f"Failed to rename session {session_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to rename session")


@session_router.post(
    "/session/{session_id}/delete", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_session(
    session_id: str, db: Annotated[Session, Depends(get_session)]
) -> None:
    """
    Delete a session from PostgreSQL database (both ADK session records, conversation messages, and AsyncPostgresSaver checkpoints).
    """
    # Import here to avoid circular imports
    from app.storage.conversation_service import ConversationService

    # First, get the session record from our local database
    adk_session = (
        db.query(ADKSession).filter(ADKSession.session_id == session_id).first()
    )
    if not adk_session:
        raise HTTPException(status_code=404, detail="Session not found")

    try:
        # 1. Delete conversation messages from ConversationService
        ConversationService.clear_conversation_messages(session_id)
        logger.info(f"Cleared conversation messages for session {session_id}")

        # 2. Delete AsyncPostgresSaver checkpoints (agent memory)
        try:
            from sqlalchemy import text
            # Clear checkpoints more carefully to avoid transaction issues
            # We know the tables exist: checkpoints, checkpoint_writes, checkpoint_blobs

            checkpoint_tables = ["checkpoints", "checkpoint_writes", "checkpoint_blobs"]

            for table_name in checkpoint_tables:
                try:
                    # Check if table exists first
                    table_check = db.execute(text("""
                        SELECT COUNT(*) FROM information_schema.tables
                        WHERE table_name = :table_name AND table_schema = 'public'
                    """), {"table_name": table_name}).scalar()

                    if table_check > 0:
                        # Table exists, delete records for this session
                        result = db.execute(text(f"""
                            DELETE FROM {table_name} WHERE thread_id = :thread_id
                        """), {"thread_id": session_id})
                        deleted_count = result.rowcount
                        logger.info(f"Cleared {deleted_count} records from {table_name} for session {session_id}")
                    else:
                        logger.info(f"Table {table_name} does not exist, skipping")

                except Exception as table_error:
                    logger.warning(f"Could not clear {table_name} for session {session_id}: {table_error}")
                    # Don't re-raise, continue with other tables

        except Exception as e:
            logger.warning(f"Failed to clear AsyncPostgresSaver checkpoints for {session_id}: {e}")
            # Don't re-raise, continue with main deletion

        # 3. Delete the ADK session record
        db.delete(adk_session)
        db.commit()
        logger.info(f"Successfully deleted session {session_id} from adk_sessions table")

    except Exception as e:
        db.rollback()
        msg = f"Error deleting session {session_id} from database: {e}"
        logger.exception(msg)
        raise HTTPException(status_code=500, detail=msg) from e

        logger.info(f"Successfully deleted session {session_id} from adk_sessions table")

    except Exception as e:
        db.rollback()
        msg = f"Error deleting session {session_id} from database: {e}"
        logger.exception(msg)
        raise HTTPException(status_code=500, detail=msg) from e

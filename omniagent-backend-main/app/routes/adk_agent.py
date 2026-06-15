import asyncio
import base64
import json
import logging
from collections.abc import AsyncGenerator
from datetime import datetime
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from langsmith import tracing_context
from pydantic import BaseModel, Field

from app.core.config import logger
from app.agents.agent_utils import ToolsetManager
from app.agents.config import LLMProvider
from app.services.agent_service import agent_service
from app.agents.config.permissions import (
    can_view_agent,
    should_redact_conversation_messages_for,
)
from app.routes.system_prompts import get_current_user_info
from app.storage.conversation_service import ConversationService
from app.storage.file_attachment_service import FileAttachmentService
from app.streaming import (
    DEFAULT_MAX_TOKENS,
    DEFAULT_REQUEST_TIMEOUT,
    DEFAULT_THINKING_BUDGET_TOKENS,
    SessionLogger,
    StreamingManager,
    VisualizationService,
)
from app.streaming import chat_registry
from app.streaming.agent_config import AgentConfig, MCPRankingItem, SessionConfig
from app.streaming.chat_runner import run_chat_turn
from app.streaming.stream_manager import run_langgraph_agent
from app.utils.auth_utils import (
    authenticate_user,
    extract_auth_session_id,
    suppress_otel_instrumentation,
)
from app.utils.slack_ui import update_tool_items_from_event_dict
# from app.utils.conversation_utils import initialize_conversation_session, process_private_message
from app.utils.input_parser_utils import parse_user_input
from app.utils.s3_utils import (
    proxy_s3_content,
    validate_s3_url,
)

# Global state
logger = logging.getLogger(__name__)
# Note: Log level is configured globally in app/core/config.py - don't override here

adk_agent_router = APIRouter()
visualization_router = APIRouter()


class ADKAgentChatRequest(BaseModel):
    user_input: str = Field(..., description="User's chat input for the agent")
    session_id: str = Field(
        "", description="Session ID to restore state (leave blank for new session)"
    )
    user_id: str = Field("user_1", description="User ID for session management")
    title: str = Field(
        "grab_data_agent",
        description="Chat or session title (used as app_name for new sessions)",
    )
    username: str | None = Field(
        None, description="Username for retrieving user-specific credentials from vault"
    )
    agent_type: str = Field(
        "insights_generation", description="Agent name identifier (e.g., 'insights_generation')"
    )
    llm_provider: LLMProvider | None = Field(
        LLMProvider.ANTHROPIC,
        description="LLM provider to use (OpenAI, Anthropic, Google, or Azure AI)",
    )
    openai_model: str | None = Field(
        None, description="OpenAI model name (used when provider is OpenAI)"
    )
    anthropic_model: str | None = Field(
        None, description="Anthropic model name (used when provider is Anthropic)"
    )
    google_model: str | None = Field(
        None, description="Google model name (used when provider is Google)"
    )
    azure_ai_model: str | None = Field(
        None, description="Azure AI model name (used when provider is Azure AI)"
    )
    # Essential model configuration parameters
    temperature: float | None = Field(
        0.0,
        description="Temperature for the model (0.0 = deterministic, 1.0 = creative)",
    )
    # MCP selection from sidebar
    enabled_mcps: list[str] | None = Field(
        None,
        description="List of enabled MCP IDs from the sidebar (e.g., ['grab_data', 'midas', 'hubble'])",
    )
    mcp_ranking: list[MCPRankingItem] | None = Field(
        None, description="Ranking information for enabled MCPs with id and rank fields"
    )
    timeout: int | None = Field(
        DEFAULT_REQUEST_TIMEOUT, description="Request timeout in seconds"
    )
    max_tokens: int | None = Field(
        DEFAULT_MAX_TOKENS, description="Maximum tokens for response"
    )
    enable_extended_thinking: bool | None = Field(
        default=False,
        description="Enable extended thinking for supported models (Claude 4, Claude 3.7) - TEMPORARILY DISABLED FOR MAINTENANCE",
    )
    thinking_budget_tokens: int | None = Field(
        DEFAULT_THINKING_BUDGET_TOKENS,
        description="Token budget for extended thinking (minimum 1024)",
    )
    tool_selections: dict[str, list[str] | None] | None = Field(
        None,
        description=(
            "Dictionary mapping server names to lists of selected tool names. "
            "Null semantics: "
            "(1) null/omitted = all tools from all servers (backward compatibility); "
            "(2) {} = same as null (all tools); "
            "(3) {'server': null} = all tools from that server (couldn't authenticate to fetch list); "
            "(4) {'server': []} = server enabled but all tools explicitly disabled; "
            "(5) {'server': ['tool1']} = only specified tools from that server. "
            "Example: {'midas': ['search_metric'], 'grab-data': null}"
        ),
    )
    selected_skills: list[str] | None = Field(
        None,
        description="List of skill IDs to inject into agent instructions (e.g., ['113', '114']). Skills are modular instruction enhancements loaded from the MCP Registry.",
    )
    stream: bool = Field(
        True,
        description="If True, return StreamingResponse with SSE events. If False, return complete response as JSON.",
    )
    is_sub_agent: bool = Field(
        False,
        description="If True, the agent is a sub-agent of another agent. This is used to determine if the agent should be able to call tile tools.",
    )
    parent_session_id: str | None = Field(
        None,
        description="Session ID of the parent agent that spawned this sub-agent. "
                    "Set automatically by call_tile_chat.",
    )
    system_prompt_override: str | None = Field(
        None,
        description="Optional system prompt override for eval runs. Replaces the agent's default system prompt.",
    )


class ADKAgentChatResponse(BaseModel):
    message: str
    events: list[dict[str, Any]]
    session_id: str


async def _post_web_turn_to_slack_task(
    session_id: str, user_input: str, tool_items: list[dict] | None = None
) -> None:
    """Background task: mirror web chat turns back to Slack for Slack-originated sessions.

    ``session_id`` is the LangGraph thread id returned by ``run_langgraph_agent`` (from
    ``get_or_create_thread_id(request.session_id)``). It matches ``ADKSession.session_id``
    and the continued-session id from the client when that id is non-empty and non-whitespace.
    """
    try:
        from app.routes.slack import post_web_turn_to_slack

        await post_web_turn_to_slack(session_id, user_input, tool_items or [])
    except Exception:
        logger.warning(
            "Failed to mirror web turn to Slack for session %s",
            session_id,
            exc_info=True,
        )


def _collect_tool_item_from_event(event_str: str, tool_items: list[dict]) -> None:
    """Parse one NDJSON buffer (may contain multiple newline-separated JSON lines).

    A single yield from create_event_stream can contain tool_event_json + token_count_event
    separated by newlines. Split and process each non-empty line.
    """
    for line in event_str.split("\n"):
        if not line.strip():
            continue
        try:
            update_tool_items_from_event_dict(json.loads(line), tool_items)
        except (json.JSONDecodeError, ValueError):
            logger.debug("_collect_tool_item_from_event: could not parse line: %.120s", line)


@adk_agent_router.post("/agent/adk/chat", summary="Chat with LangGraph Agent", response_model=None)
async def chat_adk_agent(
    request: ADKAgentChatRequest,
    http_request: Request,
    background_tasks: BackgroundTasks,
    # user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
) -> StreamingResponse | JSONResponse:
    """Chat with the LangGraph agent using built-in persistence and stream events as they are generated.

    Tool Selection Behavior:
    - tool_selections=null/omitted: All tools from all enabled MCP servers (backward compatibility)
    - tool_selections={}: Same as null - all tools enabled
    - tool_selections={"server": null}: All tools from "server" (used when auth failed to fetch tool list)
    - tool_selections={"server": []}: Server enabled but all tools explicitly disabled
    - tool_selections={"server": ["t1", "t2"]}: Only specified tools from that server
    - Servers not present in tool_selections dict are disabled (no tools from them)
    """
    SessionLogger.log_session_start(request)

    # Redaction policy: If this agent is configured to redact conversation messages,
    # use the private EnterpriseGPT endpoint.
    redact_conversation_messages = False
    try:
        if should_redact_conversation_messages_for(request.agent_type):
            logger.info(f"Chat with ADK Agent: Redaction enabled for agent type: {request.agent_type}")
            redact_conversation_messages = True
    except Exception as e:
        # If agent lookup fails, proceed with normal behavior
        logger.warning(f"Chat with ADK Agent: Error checking redaction policy: {e}")

    try:
        auth_session_id = extract_auth_session_id(http_request)
        logger.debug(f"/agent/adk/chat Auth session ID: {auth_session_id}")

        authed = await authenticate_user(http_request)
        if authed is None:
            logger.warning(f"Auth failed for /agent/adk/chat (session {auth_session_id})")
            # CRITICAL: Clear the invalid session cookie to prevent "false login" state.
            response = JSONResponse(
                status_code=401,
                content={"error": "Session expired or not found", "authenticated": False},
            )
            response.delete_cookie(key="auth-session", path="/", domain=None)
            return response
        username, groups = authed

        logger.debug(f"/agent/adk/chat Username: {username}, Groups: {groups}")
        logger.debug(f"/agent/adk/chat agent_type: {request.agent_type}")
        agent_name = request.agent_type

        if not agent_service.exists(agent_name):
            raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")

        # Check if agent is restricted and user has permission
        if agent_service.is_restricted(agent_name):
            if not can_view_agent(username, groups, agent_name):
                logger.warning(
                    f"Access denied: User '{username}' attempted to access restricted agent '{agent_name}'"
                )
                display_name = agent_service.get_display_name(agent_name) or agent_name
                raise HTTPException(
                    status_code=403,
                    detail=f"Access denied. You do not have permission to use '{display_name}'. "
                           f"Contact your administrator if you need access."
                )

        mcp_ranking_dicts = (
            [item.dict() for item in request.mcp_ranking]
            if request.mcp_ranking
            else None
        )

        # TEMPORARILY DISABLE EXTENDED THINKING FOR MAINTENANCE
        if request.enable_extended_thinking:
            logger.info("Extended thinking temporarily disabled for maintenance")
        request.enable_extended_thinking = False

        # Fetch user's saved skills from database if not provided in request
        logger.debug("🔍 DEBUG: request.selected_skills = %s", request.selected_skills)
        logger.info(f"🔍 DEBUG: Starting skills loading for user '{username}' and agent '{agent_name}'")

        user_selected_skills = request.selected_skills
        if not user_selected_skills:
            logger.debug("🔍 DEBUG: No skills in request, loading from database...")
            logger.info(f"🔍 DEBUG: No skills in request, querying database...")
            try:
                from app.storage.connection import get_session
                from app.storage.user_skills_repository import UserSkillsRepository

                logger.debug("🔍 DEBUG: Imports successful, getting DB session...")
                db = next(get_session())
                logger.debug("🔍 DEBUG: DB session obtained, calling repository...")

                user_selected_skills = UserSkillsRepository.get_user_skills(db, username, agent_name)
                logger.debug("🔍 DEBUG: Repository returned: %s", user_selected_skills)

                if user_selected_skills:
                    msg = f"💾 Loaded {len(user_selected_skills)} saved skills for user '{username}' and agent '{agent_name}': {user_selected_skills}"
                    logger.info(msg)
                else:
                    msg = f"ℹ️ No saved skills found for user '{username}' and agent '{agent_name}' - agent will use base capabilities"
                    logger.info(msg)
                    print(msg)  # FORCE VISIBILITY
            except Exception as e:
                msg = f"⚠️ Could not load saved skills from database: {e}"
                logger.warning(msg)
                print(msg)  # FORCE VISIBILITY
                import traceback
                print(traceback.format_exc())  # FORCE VISIBILITY
                user_selected_skills = []

        # Use skills from database or request (empty list is safe)
        effective_skills = user_selected_skills or []

        # Enforce runtime skill visibility policy:
        # - Non-restricted agents: public skills only
        # - Restricted agents / insights agents: public + accessible private skills
        if effective_skills:
            PORTAL_SKILL_PREFIX = "portal:"
            is_insights_agent = agent_name in {"insights_generation", "insights-lab"}
            allow_private_skills = is_insights_agent or agent_service.is_restricted(agent_name)

            public_skill_ids: list[str] = []
            portal_numeric_ids: list[int] = []

            for raw_id in effective_skills:
                skill_id = str(raw_id).strip()
                if not skill_id:
                    continue
                if not skill_id.startswith(PORTAL_SKILL_PREFIX):
                    public_skill_ids.append(skill_id)
                    continue

                raw_portal_id = skill_id[len(PORTAL_SKILL_PREFIX):]
                try:
                    portal_numeric_ids.append(int(raw_portal_id))
                except ValueError:
                    logger.warning("Ignoring invalid portal skill id format: %s", skill_id)

            filtered_portal_skill_ids: list[str] = []
            if allow_private_skills and portal_numeric_ids:
                from app.agents.config.permissions import get_user_accessible_tiles
                from app.storage.connection import SessionLocal
                from app.storage.portal_skills_repository import get_portal_skills_by_ids

                accessible_tiles = set(get_user_accessible_tiles(groups))
                if accessible_tiles:
                    with SessionLocal() as session:
                        portal_skills = get_portal_skills_by_ids(
                            session=session,
                            skill_ids=portal_numeric_ids,
                        )

                    filtered_portal_skill_ids = [
                        f"{PORTAL_SKILL_PREFIX}{skill.id}"
                        for skill in portal_skills
                        if skill.tile_name and skill.tile_name in accessible_tiles
                    ]

            effective_skills = public_skill_ids + filtered_portal_skill_ids

        if effective_skills:
            msg = f"✨ Agent will use {len(effective_skills)} skill(s) with progressive disclosure"
            logger.info(msg)
            print(msg)  # FORCE VISIBILITY
        else:
            msg = f"📚 Agent will use base system prompt only (no skills selected)"
            logger.info(msg)
            print(msg)  # FORCE VISIBILITY

        # Create configurations
        # Use username from JWT (extracted above) instead of request.username
        # This ensures user rules and system context are loaded for the authenticated user
        agent_config = AgentConfig(
            agent_name=agent_name,
            agent_type=agent_name,
            use_non_tracking_gpt_key=redact_conversation_messages,
            llm_provider=request.llm_provider,
            openai_model=request.openai_model,
            anthropic_model=request.anthropic_model,
            google_model=request.google_model,
            azure_ai_model=request.azure_ai_model,
            temperature=request.temperature,
            timeout=request.timeout,
            max_tokens=request.max_tokens,
            enable_extended_thinking=request.enable_extended_thinking,
            thinking_budget_tokens=request.thinking_budget_tokens,
            enabled_mcps=request.enabled_mcps,
            mcp_ranking=mcp_ranking_dicts,
            tool_selections=request.tool_selections,
            selected_skills=effective_skills if effective_skills else None,
            username=username,  # Use JWT-extracted username, not request.username
            groups=groups,
            auth_session_id=auth_session_id,
            is_sub_agent=request.is_sub_agent,
            system_prompt_override=request.system_prompt_override,
        )

        session_config = SessionConfig(
            session_id=request.session_id,
            user_id=request.user_id,
            app_name=request.title,
            user_input=request.user_input,
        )

        # Create agent factory
        if redact_conversation_messages:
            # Disable LangSmith tracing for private endpoint requests
            with tracing_context(enabled=False), suppress_otel_instrumentation():
                agent_factory, mcp_client, thread_id = await run_langgraph_agent(
                    agent_config, session_config
                )
        else:
            agent_factory, mcp_client, thread_id = await run_langgraph_agent(
                agent_config, session_config
            )

        # 🔧 FIX: Removed duplicate session initialization call (handled in stream_manager.py)
        # This was causing race conditions and initialization errors

        # Parse user input for multimodal content
        user_content = await parse_user_input(
            request.user_input, thread_id, request.user_id
        )

        # Collect tool items during streaming for Slack web-mirror Plan block
        collected_tool_items: list[dict] = []

        # Create event stream
        async def event_stream() -> AsyncGenerator[str, None]:
            if redact_conversation_messages:
                # Ensure tracing stays disabled during streaming execution
                with tracing_context(enabled=False), suppress_otel_instrumentation():
                    async for event in StreamingManager.create_event_stream(
                        request, thread_id, agent_factory, user_content, agent_config
                    ):
                        _collect_tool_item_from_event(event, collected_tool_items)
                        yield event
            else:
                async for event in StreamingManager.create_event_stream(
                    request, thread_id, agent_factory, user_content, agent_config
                ):
                    _collect_tool_item_from_event(event, collected_tool_items)
                    yield event

        # Clean up MCP client in background
        background_tasks.add_task(ToolsetManager.safe_close_toolset, mcp_client)
        if request.session_id:
            # post_web_turn_to_slack looks up ADKSession.session_id. That is always the LangGraph
            # thread_id from get_or_create_thread_id(request.session_id) (same string as
            # request.session_id when the client sends a normal continued-session id).
            background_tasks.add_task(
                _post_web_turn_to_slack_task, thread_id, request.user_input, collected_tool_items
            )

        if request.stream:
            # Collision guard: reject if there is already an active run for this session.
            if chat_registry.get_chat(thread_id) is not None:
                # MCP client was created for this call; close it since we won't use it.
                background_tasks.add_task(ToolsetManager.safe_close_toolset, mcp_client)
                raise HTTPException(
                    status_code=409,
                    detail=f"Session {thread_id} already has an active run.",
                )

            # Spawn the runner task. It owns the agent loop and the MCP client.
            task = asyncio.create_task(
                run_chat_turn(
                    session_id=thread_id,
                    request=request,
                    thread_id=thread_id,
                    agent_factory=agent_factory,
                    user_content=user_content,
                    agent_config=agent_config,
                    mcp_client=mcp_client,
                    redact_conversation_messages=redact_conversation_messages,
                )
            )
            chat_registry.register_chat(thread_id, task)
            listener = chat_registry.attach_listener(thread_id)

            async def sse_drain() -> AsyncGenerator[str, None]:
                try:
                    while True:
                        event = await listener.get()
                        if event is chat_registry.CHAT_DONE_SENTINEL:
                            return
                        yield event
                finally:
                    chat_registry.detach_listener(thread_id, listener)

            logger.debug(f"Streaming response spawned for {thread_id}")
            return StreamingResponse(sse_drain(), media_type="application/x-ndjson")

        # Non-streaming path keeps the original in-request execution.
        # MCP cleanup fires after the response since the agent finishes inline.
        background_tasks.add_task(ToolsetManager.safe_close_toolset, mcp_client)
        logger.info("Non-streaming response enabled for %s", request.session_id)
        response = await StreamingManager.collect_stream_response(
            request, thread_id, agent_factory, user_content, agent_config
        )

        # Process visualization content in non-streaming responses (same as streaming)
        from app.streaming.tool_management import ToolEventHandlers
        from app.utils.s3_utils import process_s3_urls_in_text

        processed_events = []
        for event in response.events:
            # Use raw_event which contains the original event structure
            raw_event = event.raw_event if hasattr(event, 'raw_event') else {}

            processed_event = {
                "type": event.type,
                "content": event.content if isinstance(event.content, dict) else raw_event.get("content", {}),
                "timestamp": event.timestamp if hasattr(event, 'timestamp') else raw_event.get("timestamp"),
            }

            # For tool_response events, process S3 URLs in the result
            if event.type == "tool_response" and raw_event:
                try:
                    parts = raw_event.get("content", {}).get("parts", [])
                    for part in parts:
                        if "function_response" in part:
                            func_response = part["function_response"]
                            response_data = func_response.get("response", {})
                            if "result" in response_data:
                                original_result = response_data["result"]
                                processed_result = process_s3_urls_in_text(str(original_result))
                                response_data["result"] = processed_result
                                logger.info("🎨 Processed S3 URLs in tool_response result")
                    # Update processed_event with modified content
                    processed_event["content"] = raw_event.get("content", {})
                except Exception as e:
                    logger.warning("Error processing S3 URLs in tool_response: %s", e)

            # For agent_response events, process S3 URLs in the text
            if event.type == "agent_response" and raw_event:
                try:
                    parts = raw_event.get("content", {}).get("parts", [])
                    for part in parts:
                        if "text" in part:
                            original_text = part["text"]
                            processed_text = process_s3_urls_in_text(original_text)
                            part["text"] = processed_text
                            # Update the processed_event content as well
                            processed_event["content"] = raw_event.get("content", {})
                            logger.info("🎨 Processed S3 URLs in agent_response text")
                except Exception as e:
                    logger.warning("Error processing S3 URLs in agent_response: %s", e)

            processed_events.append(processed_event)

        for stream_event in response.events:
            update_tool_items_from_event_dict(
                stream_event.raw_event if hasattr(stream_event, "raw_event") and stream_event.raw_event else {},
                collected_tool_items,
            )

        # Process the final agent response to convert S3 URLs to proxy URLs
        from app.utils.input_parser_utils import process_plot_text
        processed_final_message = process_plot_text(response.final_message)

        return JSONResponse({
            "message": processed_final_message,
            "events": processed_events,
            "session_id": response.session_id,
            "raw_events": response.raw_events,
        })

    except HTTPException:
        # Let FastAPI surface the intended status code (e.g. 404 agent-not-found,
        # 403 restricted agent, 409 session-busy). Without this, the catch-all
        # below would rewrap them as 500.
        raise
    except Exception as err:
        logger.exception("ERROR in chat_adk_agent")
        raise HTTPException(status_code=500, detail=str(err)) from err


# Legacy sessions were created with client-supplied user_ids including the
# "user_1" default from ADKAgentChatRequest. Those values aren't authenticated
# identities, so we treat them as "unknown owner" for ownership checks rather
# than false-403 the legitimate user. New sessions write the JWT username via
# chat_runner._ensure_session_row, so this only affects pre-existing rows.
_LEGACY_OWNER_PLACEHOLDERS = {"user_1", "anonymous", "", None}


async def _require_session_owner(http_request: Request, session_id: str):
    """Resolve the authenticated username and enforce session ownership.

    Returns (username, row). Raises 401 if not authenticated, 403 if the
    session exists and belongs to another user. A missing session row is
    allowed — the caller decides how to respond.
    """
    from app.storage.connection import db_session
    from app.storage.models import ADKSession

    authed = await authenticate_user(http_request)
    if authed is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    username, _ = authed

    with db_session() as db:
        row = db.query(ADKSession).filter(ADKSession.session_id == session_id).first()
        if (
            row is not None
            and row.user_id not in _LEGACY_OWNER_PLACEHOLDERS
            and row.user_id != username
        ):
            raise HTTPException(status_code=403, detail="Not your session")
        if row is not None:
            db.expunge(row)
        return username, row


def _request_remote_cancel(session_id: str) -> bool:
    """Set chat_cancel_requested=true so the owning replica sees it on its
    next heartbeat tick. Returns True if a row exists and a running state
    was observed. Best-effort — a missing row is not an error."""
    from app.storage.connection import db_session
    from app.storage.models import ADKSession

    try:
        with db_session() as db:
            row = db.query(ADKSession).filter(ADKSession.session_id == session_id).first()
            if row is None:
                return False
            row.chat_cancel_requested = True
            db.commit()
            return row.chat_status == "running"
    except Exception:
        return False


@adk_agent_router.post("/agent/adk/chat/{session_id}/cancel")
async def cancel_chat(session_id: str, http_request: Request) -> dict[str, Any]:
    """Signal a cancel to the detached runner for `session_id`.

    If the runner is on this pod, cancel it directly (fast path). Otherwise
    flip `chat_cancel_requested` in the DB and let the owning replica pick
    it up on its next heartbeat tick (~30s worst case).
    """
    await _require_session_owner(http_request, session_id)
    found = await chat_registry.cancel_chat(session_id)
    remote_pending = False
    if not found:
        remote_pending = _request_remote_cancel(session_id)
    return {
        "session_id": session_id,
        "found": found,
        "remote_pending": remote_pending,
    }


@adk_agent_router.get("/agent/adk/chat/{session_id}/stream")
async def attach_chat_stream(
    session_id: str, http_request: Request
) -> StreamingResponse:
    """Attach a new SSE listener to an already-running chat turn.

    Used when the user reopens a session that was left running (e.g. they
    navigated away and came back). The client loads persisted history
    separately and uses this endpoint to pick up live events for the
    in-flight portion. Returns 404 if no run is active on this pod — the
    client should fall back to polling /status and reloading state.
    """
    await _require_session_owner(http_request, session_id)
    listener = chat_registry.attach_listener(session_id)
    if listener is None:
        raise HTTPException(
            status_code=404,
            detail="No active run on this pod; poll /status and reload state when it ends.",
        )

    async def sse_drain() -> AsyncGenerator[str, None]:
        try:
            while True:
                event = await listener.get()
                if event is chat_registry.CHAT_DONE_SENTINEL:
                    return
                yield event
        finally:
            chat_registry.detach_listener(session_id, listener)

    return StreamingResponse(sse_drain(), media_type="application/x-ndjson")


@adk_agent_router.get("/agent/adk/chat/{session_id}/status")
async def get_chat_status(session_id: str, http_request: Request) -> dict[str, Any]:
    """Lightweight status probe for the frontend to poll after reconnecting."""
    _, row = await _require_session_owner(http_request, session_id)
    in_registry = chat_registry.get_chat(session_id) is not None
    if row is None:
        return {
            "session_id": session_id,
            "chat_status": None,
            "chat_started_at": None,
            "chat_ended_at": None,
            "in_registry": in_registry,
        }
    return {
        "session_id": session_id,
        "chat_status": row.chat_status,
        "chat_started_at": row.chat_started_at.isoformat() if row.chat_started_at else None,
        "chat_ended_at": row.chat_ended_at.isoformat() if row.chat_ended_at else None,
        "in_registry": in_registry,
    }


@adk_agent_router.post("/agent/adk/clear-state/{session_id}")
async def clear_conversation_state(
    session_id: str, _: BackgroundTasks
) -> dict[str, str]:
    """Clear the conversation state for a given session from both storage systems."""
    try:
        # Clear from conversation_messages table
        try:
            ConversationService.clear_conversation_messages(session_id)
            logger.info("Cleared conversation messages for session: %s", session_id)
        except Exception as e:
            logger.warning("Failed to clear conversation messages: %s", e)

        # Note about PostgresSaver checkpoint data
        try:
            from app.storage.connection import DATABASE_URL
            from app.storage.langgraph_connection import CustomAsyncPostgresSaver

            postgres_url = DATABASE_URL.replace(
                "postgresql+psycopg://", "postgresql://"
            )
            async with CustomAsyncPostgresSaver.from_conn_string(postgres_url):
                logger.info(
                    "PostgresSaver checkpoint data remains for %s (agent memory will reset)",
                    session_id,
                )
        except Exception:
            logger.warning("PostgresSaver checkpoint data not cleared")

        logger.info("Conversation state cleared for session: %s", session_id)
        return {
            "message": f"Conversation state cleared for session: {session_id}",
            "session_id": session_id,
        }

    except Exception as e:
        logger.exception("Error clearing conversation state")
        raise HTTPException(status_code=500, detail=f"Failed to clear state: {e!s}")


@visualization_router.get("/plots/{filename}", response_model=None)
async def get_remote_visualization(
    filename: str,
    http_request: Request,
    s3_url: str | None = None,
    tile: str | None = None,
):
    """Serve visualization files from static plots directory, or proxy S3 URLs with authentication.
    Enforces tile-based access control for plots from restricted tiles,
    following the same pattern as shared conversation access checks."""
    try:
        access_denied_response = await _check_plot_tile_access(tile, http_request)
        if access_denied_response:
            return access_denied_response

        return await VisualizationService.get_visualization(filename, s3_url)

    except httpx.HTTPStatusError as e:
        logger.error("HTTP error fetching plot %s: %s", filename, e)
        raise HTTPException(
            status_code=e.response.status_code, detail=f"Plot not found: {filename}"
        )
    except Exception as e:
        logger.exception("Error serving plot %s", filename)
        raise HTTPException(status_code=500, detail=f"Error serving plot: {e!s}")


async def _check_plot_tile_access(tile_id: str | None, request: Request) -> HTMLResponse | None:
    """
    Check if the requesting user has permission to view a plot from a restricted tile.

    The tile_id is embedded in the proxy URL at generation time (during streaming),
    mirroring how ConversationShare carries session_id for shared chat access checks.

    Flow (same as _validate_tile_access_permissions in conversation.py):
      tile_id → is_restricted() → can_view_agent(username, groups, tile_id)

    Returns an HTMLResponse with an error page if access is denied, None otherwise.
    """
    if not tile_id:
        return None

    from app.apps.registry import portal_registry

    try:
        tile_id_lower = tile_id.lower()

        app = portal_registry.get_app(tile_id_lower)
        if not app:
            logger.info("Plot access check: tile '%s' not found in registry, allowing", tile_id_lower)
            return None
        if not app.is_restricted():
            logger.info("Plot access check: tile '%s' is not restricted, allowing", tile_id_lower)
            return None

        username, groups = await _get_optional_user_info(request)
        logger.info("Plot access check: user='%s', tile='%s'", username, tile_id_lower)

        if can_view_agent(username, groups, tile_id_lower):
            logger.info("Plot access check: user '%s' has permission for tile '%s'", username, tile_id_lower)
            return None

        logger.warning("User '%s' denied access to plot from restricted tile '%s'", username, tile_id_lower)
        return _build_plot_access_denied_html(
            "This visualization is not publicly accessible. "
            "You do not have permission to view content from this tile. "
            "Please contact the tile administrator for access."
        )
    except Exception as e:
        logger.warning("Error checking plot tile access for tile '%s': %s", tile_id, e)
        return None


async def _get_optional_user_info(request: Request) -> tuple[str, list[str]]:
    """Extract user info from request. Returns ('anonymous', []) if unauthenticated."""
    try:
        from app.utils.jwt_utils import get_username_from_request as jwt_get_username
        from app.routes.system_prompts import extract_groups_from_request

        username = jwt_get_username(request)
        groups = await extract_groups_from_request(request)
        return username, groups
    except Exception:
        return "anonymous", []


def _build_plot_access_denied_html(message: str) -> HTMLResponse:
    """Build an HTML error page for restricted plot access, matching the shared chat error UI."""
    from app.core.config import app_config
    frontend_url = app_config.frontend_url or "/"
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Access Denied</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, sans-serif;
            background-color: #f9fafb;
            display: flex;
            align-items: center;
            justify-content: center;
            min-height: 100vh;
            color: #111827;
        }}
        .container {{
            text-align: center;
            max-width: 28rem;
            padding: 1.5rem;
        }}
        .icon-wrapper {{
            display: inline-flex;
            align-items: center;
            justify-content: center;
            width: 4rem;
            height: 4rem;
            border-radius: 50%;
            background-color: #fee2e2;
            margin-bottom: 1.5rem;
        }}
        .icon-wrapper svg {{
            width: 1.75rem;
            height: 1.75rem;
            color: #ef4444;
        }}
        h1 {{
            font-size: 1.5rem;
            font-weight: 600;
            margin-bottom: 0.75rem;
        }}
        p {{
            color: #4b5563;
            margin-bottom: 1.5rem;
            line-height: 1.5;
        }}
        a {{
            display: inline-block;
            padding: 0.625rem 1.5rem;
            background-color: #3b82f6;
            color: white;
            border-radius: 0.5rem;
            text-decoration: none;
            font-weight: 500;
            font-size: 0.875rem;
            transition: background-color 0.15s;
        }}
        a:hover {{ background-color: #2563eb; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="icon-wrapper">
            <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="1.5" stroke="currentColor">
                <path stroke-linecap="round" stroke-linejoin="round"
                    d="M7.217 10.907a2.25 2.25 0 1 0 0 2.186m0-2.186c.18.324.283.696.283
                    1.093s-.103.77-.283 1.093m0-2.186 9.566-5.314m-9.566 7.5 9.566
                    5.314m0-12.814a2.25 2.25 0 1 0 0 2.186m0-2.186c.18.324.283.696.283
                    1.093s-.103.77-.283 1.093m0-2.186-9.566 5.314M16.783 13.093a2.25
                    2.25 0 1 0 0 2.186m0-2.186-9.566-5.314"/>
            </svg>
        </div>
        <h1>Unable to Load Visualization</h1>
        <p>{message}</p>
        <a href="{frontend_url}">Go to OmniAgent Home</a>
    </div>
</body>
</html>"""
    return HTMLResponse(content=html, status_code=403)


@visualization_router.get("/s3-proxy")
async def proxy_s3_url(url: str) -> StreamingResponse:
    """
    Direct endpoint to proxy any S3 URL through authenticated backend.
    Usage: GET /s3-proxy?url=https://bucket.s3.region.amazonaws.com/path/file.png
    """
    if not validate_s3_url(url):
        raise HTTPException(status_code=400, detail="Invalid S3 URL provided")

    logger.info("Direct S3 proxy request for: %s...", url[:100])
    return await proxy_s3_content(url)


@adk_agent_router.get("/files/{file_id}")
async def get_file_attachment(file_id: str) -> dict[str, Any]:
    """
    Retrieve a file attachment by its ID.
    This endpoint is used by the frontend to display image previews and download files.
    """
    try:
        file_data = FileAttachmentService.get_file(file_id)
        if not file_data:
            raise HTTPException(
                status_code=404, detail=f"File with ID '{file_id}' not found"
            )

        # Base response structure
        response = {
            "file_id": file_id,
            "filename": file_data.filename,
            "mime_type": file_data.mime_type,
            "size": file_data.file_size,
        }

        # For images, include base64 content for direct display
        if file_data.mime_type.startswith("image/"):
            base64_data = base64.b64encode(file_data.content).decode("utf-8")
            response.update(
                {
                    "content": f"data:{file_data.mime_type};base64,{base64_data}",
                    "type": "image",
                }
            )
        else:
            response["type"] = "file"

        return response

    except Exception as e:
        logger.exception("Error retrieving file %s", file_id)
        raise HTTPException(status_code=500, detail=f"Error retrieving file: {e!s}")

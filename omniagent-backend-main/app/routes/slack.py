import asyncio
import json
import logging
from collections.abc import Callable, Coroutine
from types import SimpleNamespace
from typing import Any

from fastapi import APIRouter, Request, Response
from slack_sdk.errors import SlackApiError

from app.agents.agent_utils import ToolsetManager
from app.agents.config import LLMProvider
from app.agents.config.permissions import should_redact_conversation_messages_for
from app.core.config import app_config
from app.llm.router import ModelRouter
from app.routes.adk_agent import ADKAgentChatRequest
from app.routes.slack_auth import (
    generate_slack_link_token,
    get_oidc_session_for_slack_user,
    save_pending_question,
)
from app.services.agent_service import agent_service
from app.storage.agent_mcp_repository import AgentMCPRepository
from app.storage.connection import SessionLocal
from app.storage.conversation_service import ConversationService
from app.storage.models import ADKSession
from app.streaming import StreamingManager
from app.streaming.agent_config import AgentConfig, SessionConfig
from app.streaming.stream_manager import run_langgraph_agent
from app.utils.input_parser_utils import (
    parse_user_input,
    plain_text_preview_from_user_input,
)
from app.utils.slack_omniagent_link import (
    _omniagent_context_block,
    _omniagent_frontend_slug,
    _post_omniagent_link,
    build_omniagent_session_url,
    resolve_omniagent_tile_name,
)
from app.utils.slack_oidc_resolver import _resolve_oidc_groups, _resolve_oidc_username
from app.utils.slack_redis_session import (
    _get_cached_session_owner,
    _get_slack_redis,
    _get_thread_agent_type,
    _get_thread_session,
    _reset_slack_redis_client,
    _set_cached_session_owner,
    _set_thread_agent_type,
    _set_thread_session,
)
from app.utils.slack_thread_context import (
    _fetch_thread_context,
    _format_thread_context_for_agent,
    _restructure_thread_context_in_db,
    _should_inject_slack_thread_preamble,
)
from app.utils.slack_ui import (
    build_examples_view,
    build_home_view,
    build_progress_blocks,
    build_slack_mention_response_blocks,
    build_thinking_blocks,
    build_web_mirror_response_blocks,
    chunk_blocks_for_slack_messages,
    extract_tool_calls,
    md_to_slack_mrkdwn,
    truncate_for_slack,
)

logger = logging.getLogger(__name__)

slack_router = APIRouter()

# Per-assistant-message dedup when mirroring web turns back to Slack (retries / double delivery)
_WEB_MIRROR_DEDUP_TTL_S = 24 * 3600  # 24 hours
# Slack documents chat.update text ≤ 4,000 chars; use a margin below that
# limit to account for edge cases in how Slack counts characters.
_SLACK_CHAT_UPDATE_TEXT_LIMIT = 3000
_slack_background_tasks: set[asyncio.Task] = set()


def _schedule_slack_background(coro: Coroutine[Any, Any, Any]) -> None:
    """Keep a strong reference to fire-and-forget Slack work; log unexpected failures."""
    task = asyncio.create_task(coro)
    _slack_background_tasks.add(task)
    task.add_done_callback(_slack_background_tasks.discard)
    task.add_done_callback(_log_slack_background_task_done)


def _log_slack_background_task_done(t: asyncio.Task) -> None:
    try:
        if t.cancelled():
            return
        exc = t.exception()
        if exc is not None:
            logger.warning(
                "Slack background task finished with error: %s", exc, exc_info=exc
            )
    except asyncio.CancelledError:
        pass


def _create_bolt_app():
    try:
        from slack_bolt.async_app import AsyncApp
    except ImportError:
        logger.warning("slack-bolt not installed – Slack integration disabled")
        return None

    if not app_config.slack_bot_token:
        logger.info("slack_bot_token not configured – Slack integration disabled")
        return None

    # signing_secret is required for HTTP Events API but optional for Socket Mode
    signing_secret = app_config.slack_signing_secret or None
    if not signing_secret:
        if not app_config.slack_app_token:
            logger.info(
                "Neither slack_signing_secret nor slack_app_token configured – Slack integration disabled"
            )
            return None
        logger.info(
            "No slack_signing_secret – running in Socket Mode only (HTTP /slack/events will be unavailable)"
        )

    return AsyncApp(
        token=app_config.slack_bot_token,
        signing_secret=signing_secret,
    )


_bolt_app = _create_bolt_app()

_request_handler = None
if _bolt_app:
    try:
        from slack_bolt.adapter.fastapi.async_handler import AsyncSlackRequestHandler

        _request_handler = AsyncSlackRequestHandler(_bolt_app)
    except ImportError:
        logger.warning("AsyncSlackRequestHandler not available")


def _load_slack_mcp_config(username: str, agent_name: str = "insights_generation"):
    """Load per-user MCP row from DB, or fall back to the tile's YAML ``mcp_servers`` from the portal registry."""
    from app.apps.registry import portal_registry

    db_session = SessionLocal()
    try:
        cfg = AgentMCPRepository(db_session).get_configuration(
            agent_name, username=username
        )
        if cfg and cfg.mcp_servers:
            return cfg
    except Exception:
        logger.debug(
            "Slack: could not load DB MCP config for %s/%s",
            username,
            agent_name,
            exc_info=True,
        )
    finally:
        db_session.close()
    app = portal_registry.get_app(agent_name)
    if not app:
        return None
    enabled = list(app.get_enabled_mcp_servers())
    if not enabled:
        return None
    return SimpleNamespace(mcp_servers=enabled, mcp_ranking=None, tool_selections=None)


# Slack error codes that indicate payload/block content is too large;
# both are recoverable by stripping blocks and resending text only.
_SAFE_CHAT_UPDATE_RETRY_ERRORS = frozenset({"msg_too_long", "invalid_blocks"})


async def _safe_chat_update(
    client, *, channel: str, ts: str, text: str, blocks: list
) -> None:
    """Call chat_update, falling back to text-only (blocks=[]) when the payload is too large.

    Slack returns 'msg_too_long' when the text field or overall payload is too
    large, and 'invalid_blocks' when a block's text exceeds the per-block limit
    (3,000 chars for markdown blocks, which can be exceeded since chunks are cut
    at 4,000 chars).  Both share the same recovery: strip blocks and resend the
    pre-truncated text unchanged.  This is a safe trade-off because blocks are
    always constructed by our own code (build_slack_mention_response_blocks), so
    'invalid_blocks' here only ever means content too large, not a structural bug.
    """
    try:
        await client.chat_update(channel=channel, ts=ts, text=text, blocks=blocks)
    except Exception as exc:
        if not (isinstance(exc, SlackApiError) and exc.response.get("error") in _SAFE_CHAT_UPDATE_RETRY_ERRORS):
            raise
        logger.warning(
            "chat_update %s – retrying without blocks (channel=%s)",
            exc.response.get("error"), channel,
        )
        # text is pre-truncated to _SLACK_CHAT_UPDATE_TEXT_LIMIT chars at the call site;
        # blocks=[] explicitly clears any existing blocks on the message.
        await client.chat_update(channel=channel, ts=ts, text=text, blocks=[])


async def _replace_thinking_or_post_fallback(
    client,
    *,
    channel_id: str,
    thread_ts: str,
    thinking_ts: str,
    formatted_text: str,
    blocks: list,
    say=None,
) -> None:
    """Replace the thinking placeholder with the real answer via chat.update.

    If chat.update fails for any reason (payload size, transient API error, etc.),
    deliver the response as a new thread message instead — "deliver at all costs".
    The thinking placeholder may remain visible above the new message; removing it
    would require chat.delete permission which we do not assume.

    Pass ``say`` (Bolt say callable) when in the Socket Mode handler; omit it
    (or pass None) when in the async background path that has a raw AsyncWebClient.
    """
    try:
        await _safe_chat_update(
            client,
            channel=channel_id,
            ts=thinking_ts,
            text=formatted_text,
            blocks=blocks,
        )
    except Exception:
        logger.warning(
            "chat_update failed – posting response as new thread message "
            "(channel=%s thinking_ts=%s)", channel_id, thinking_ts, exc_info=True
        )
        if say is not None:
            await say(text=formatted_text, thread_ts=thread_ts)
        else:
            await client.chat_postMessage(
                channel=channel_id, thread_ts=thread_ts, text=formatted_text
            )


def _make_progress_callback(
    client, channel_id: str, thinking_ts: str | None
) -> Callable:
    """Return an on_tool_call callback that pushes live progress updates to Slack."""

    async def _on_tool_call(tool_calls: list[dict], planning_text: str = "") -> None:
        if thinking_ts:
            try:
                await client.chat_update(
                    channel=channel_id,
                    ts=thinking_ts,
                    text="Thinking...",
                    blocks=build_progress_blocks(tool_calls, planning_text),
                )
            except Exception:
                logger.debug("Could not push progress update to Slack", exc_info=True)

    return _on_tool_call


async def _call_agent(
    user_input: str,
    session_id: str,
    slack_user_id: str,
    auth_session_id: str | None = None,
    on_tool_call: Callable | None = None,
    *,
    agent_type: str = "insights_generation",
    groups: list[str] | None = None,
) -> tuple[str, str, list, str]:
    """Run the ADK chat agent for *agent_type* and return (reply_text, new_session_id, tool_items, planning_text).

    *auth_session_id* – OIDC session linked to this Slack user.  When present
    the agent can retrieve the user's credentials from Redis and use them for
    authenticated MCP calls (Presto, Midas, Hubble, …).

    *groups* – OIDC JWT groups for the same session (web parity for MCP authorization).
    ``AgentConfigurationManager.configure_agent`` is applied inside ``run_langgraph_agent``
    so model defaults and locked config match the web ADK route for this tile.
    """
    if groups is None:
        groups = []

    # Derive a display username: prefer the OIDC identity, fall back to Slack ID
    username = f"slack:{slack_user_id}"
    if auth_session_id:
        try:
            from app.routes.oidc import oidc_auth_manager

            oidc_username = oidc_auth_manager.session_store.get_session_token(
                auth_session_id, "username"
            )
            if oidc_username:
                username = oidc_username
        except Exception:
            logger.debug(
                "Could not resolve OIDC username for session %s", auth_session_id
            )

    _DEFAULT_SLACK_MCPS: list[str] = []
    enabled_mcps = _DEFAULT_SLACK_MCPS
    try:
        mcp_config = await asyncio.to_thread(
            _load_slack_mcp_config, username, agent_type
        )
        if mcp_config and mcp_config.mcp_servers:
            enabled_mcps = mcp_config.mcp_servers
            logger.debug(
                "Slack: using MCP config for %s tile=%s: %s",
                username,
                agent_type,
                enabled_mcps,
            )
    except Exception:
        logger.debug(
            "Slack: could not load MCP config for %s, using defaults", username
        )

    redact = should_redact_conversation_messages_for(agent_type)

    last_model_id = await asyncio.to_thread(
        ConversationService.get_last_user_model_for_agent, username, agent_type
    )
    if last_model_id:
        resolved_provider = ModelRouter.detect_provider_from_model_name(last_model_id)
        openai_m, anthropic_m, google_m, azure_m = (
            ModelRouter.create_provider_model_config(resolved_provider, last_model_id)
        )
    else:
        resolved_provider = LLMProvider.ANTHROPIC
        openai_m = anthropic_m = google_m = azure_m = None

    chat_request = ADKAgentChatRequest(
        user_input=user_input,
        session_id=session_id,
        user_id=username,
        agent_type=agent_type,
        stream=False,
    )
    agent_config = AgentConfig(
        agent_name=agent_type,
        agent_type=agent_type,
        use_non_tracking_gpt_key=redact,
        llm_provider=resolved_provider,
        openai_model=openai_m,
        anthropic_model=anthropic_m,
        google_model=google_m,
        azure_ai_model=azure_m,
        temperature=0.0,
        enabled_mcps=enabled_mcps,
        username=username,
        groups=groups,
        auth_session_id=auth_session_id,
    )
    session_config = SessionConfig(
        session_id=session_id,
        user_id=username,
        app_name=agent_type,
        user_input=user_input,
    )

    agent_factory, mcp_client, thread_id = await run_langgraph_agent(
        agent_config, session_config
    )
    try:
        user_content = await parse_user_input(user_input, thread_id, username)
        if on_tool_call is None:
            response = await StreamingManager.collect_stream_response(
                chat_request, thread_id, agent_factory, user_content, agent_config
            )
            return response.final_message, response.session_id, response.events, ""

        # Streaming path: fire on_tool_call after each tool event so callers
        # can push live progress updates (e.g. Slack chat_update).
        # Each item: {"name": str, "args": dict, "result": str | None}
        tool_items: list[dict] = []
        agent_response_chunks: list[str] = []
        planning_text = ""
        final_message = ""
        current_session_id = thread_id

        def _extract_text(event_data: dict) -> str:
            content = event_data.get("content", "")
            if isinstance(content, str):
                return content
            if isinstance(content, dict):
                parts = content.get("parts", [])
                return "".join(
                    p.get("text", "") if isinstance(p, dict) else str(p) for p in parts
                )
            return str(content) if content else ""

        async for event_str in StreamingManager.create_event_stream(
            chat_request, thread_id, agent_factory, user_content, agent_config
        ):
            # A single yielded chunk can contain multiple JSON objects separated
            # by newlines (e.g. tool_call + token_count_update concatenated).
            for line in event_str.split("\n"):
                line = line.strip()
                if not line:
                    continue
                try:
                    event_data = json.loads(line)
                except (json.JSONDecodeError, ValueError):
                    continue

                if event_data.get("session_id"):
                    current_session_id = event_data["session_id"]

                event_type = event_data.get("type")

                if event_data.get("final"):
                    final_message = _extract_text(event_data)

                elif event_type == "agent_response":
                    chunk = _extract_text(event_data)
                    if chunk:
                        agent_response_chunks.append(chunk)

                elif event_type == "tool_call":
                    # Pre-tool narration ("I'll search for X") should go to the
                    # plan block, not the final response — save and clear it.
                    if agent_response_chunks:
                        new_text = "".join(agent_response_chunks).strip()
                        planning_text = (
                            f"{planning_text}\n{new_text}".strip()
                            if planning_text
                            else new_text
                        )
                        agent_response_chunks.clear()
                    parts = event_data.get("content", {}).get("parts", [])
                    if parts:
                        fc = parts[0].get("function_call", {})
                        tool_items.append(
                            {
                                "name": fc.get("name", "unknown"),
                                "args": fc.get("args", {}),
                                "result": None,
                            }
                        )
                        try:
                            await on_tool_call(list(tool_items), planning_text)
                        except Exception:
                            logger.debug("on_tool_call callback raised", exc_info=True)

                elif event_type == "tool_response":
                    parts = event_data.get("content", {}).get("parts", [])
                    if parts:
                        fr = parts[0].get("function_response", {})
                        name = fr.get("name", "")
                        response_obj = fr.get("response", {})
                        if isinstance(response_obj, dict):
                            result = str(response_obj.get("result", "")).strip()
                        else:
                            result = str(response_obj).strip()
                        # Attach result to the most recent matching pending call
                        for item in reversed(tool_items):
                            if item["name"] == name and item["result"] is None:
                                item["result"] = result
                                break
                        try:
                            await on_tool_call(list(tool_items), planning_text)
                        except Exception:
                            logger.debug("on_tool_call callback raised", exc_info=True)

        # When the final event carries empty content, the answer was already
        # emitted incrementally as agent_response chunks — concatenate them.
        if not final_message and agent_response_chunks:
            final_message = "".join(agent_response_chunks)

        return final_message, current_session_id, tool_items, planning_text
    finally:
        await ToolsetManager.safe_close_toolset(mcp_client)


async def _sync_slack_session(
    session_id: str,
    username: str,
    clean_question: str,
    reply_len: int,
    channel_id: str,
    thread_ts: str,
    client,
    *,
    agent_type: str = "insights_generation",
    context_items: list[tuple[str, str, str]] | None = None,
    invoker_slack_user_id: str = "",
) -> None:
    """Update ADK session metadata for Slack-origin threads so they appear under /insights.

    Messages are already persisted by the agent stream; this only aligns session row
    and summary with the web UI (app filter + sidebar).
    """
    try:
        logger.debug(
            "Slack session sync: session_id=%s reply_len=%s",
            session_id,
            reply_len,
        )
        # Resolve channel name via Slack API
        channel_display = channel_id
        try:
            info = await client.conversations_info(channel=channel_id)
            ch_name = info.get("channel", {}).get("name", "")
            if ch_name:
                channel_display = f"#{ch_name}"
        except Exception:
            logger.debug("Could not fetch channel info for %s", channel_id)

        # Build Slack deep-link permalink
        permalink = (
            f"https://slack.com/archives/{channel_id}/p{thread_ts.replace('.', '')}"
        )
        metadata = {
            "source": "slack",
            "channel_id": channel_id,
            "channel_name": channel_display,
            "thread_ts": thread_ts,
            "permalink": permalink,
        }

        # Upsert ADKSession — create if new, or update Slack metadata if pre-existing
        session_upsert_ok = False
        db = SessionLocal()
        try:
            ConversationService.ensure_session_exists(
                session_id=session_id,
                user_id=username,
                app_name="Slack",
                agent_type=agent_type,
                db=db,
                metadata_json=metadata,
                refresh_listing_fields=True,
            )
            db.commit()
            session_upsert_ok = True
        except Exception:
            logger.warning(
                "Failed to upsert Slack session %s", session_id, exc_info=True
            )
            db.rollback()
        finally:
            db.close()

        if session_upsert_ok:
            await _set_cached_session_owner(session_id, username)

        if context_items:
            await asyncio.to_thread(
                _restructure_thread_context_in_db,
                session_id,
                clean_question,
                context_items,
                invoker_slack_user_id,
                agent_type,
            )

        stored_messages = ConversationService.get_conversation_messages(session_id)
        message_count = sum(
            1
            for m in stored_messages
            if getattr(m, "message_type", None) != "slack_thread_context"
        )

        # Summary for sidebar (messages already stored by streaming pipeline)
        ConversationService.create_or_update_summary(
            session_id=session_id,
            user_id=username,
            summary=clean_question[:300],
            key_insights=[],
            tools_used=[],
            message_count=message_count,
        )

    except Exception:
        logger.warning(
            "Unexpected error in _sync_slack_session for %s", session_id, exc_info=True
        )


async def _answer_pending_slack_question(
    slack_user_id: str,
    auth_session_id: str,
    channel_id: str,
    thread_ts: str,
    user_input: str,
    event_ts: str = "",
) -> None:
    """Post the pending question's answer to Slack after account linking completes.

    Called as a background task from the auth callback so the HTTP response
    to the browser is not blocked by agent execution.

    Uses a direct AsyncWebClient rather than _bolt_app.client so that this
    function works on any pod (including HTTP-only pods that may not have the
    Bolt Socket Mode leader initialized).
    """
    if not app_config.slack_bot_token:
        logger.warning(
            "Cannot answer pending question – slack_bot_token not configured"
        )
        return

    from slack_sdk.web.async_client import AsyncWebClient

    slack_client = AsyncWebClient(token=app_config.slack_bot_token)

    thinking_ts = None
    try:
        thinking_resp = await slack_client.chat_postMessage(
            channel=channel_id,
            thread_ts=thread_ts,
            text="Thinking...",
            blocks=build_thinking_blocks(),
        )
        thinking_ts = thinking_resp.get("ts")
        logger.info(
            "Posted thinking placeholder for pending question (user=%s, ts=%s)",
            slack_user_id,
            thinking_ts,
        )
    except Exception:
        logger.warning(
            "Could not post thinking placeholder for pending question (user=%s)",
            slack_user_id,
        )

    question_for_summary = user_input
    routed = await _slack_resolve_routed_agent_turn(
        thread_ts=thread_ts,
        question_for_summary=question_for_summary,
        slack_user_id=slack_user_id,
        auth_session_id=auth_session_id,
        client=slack_client,
        channel_id=channel_id,
        thinking_ts=thinking_ts,
        say=None,
    )
    if routed is None:
        return
    agent_type, groups, session_id = routed

    context_items: list[tuple[str, str, str]] = []
    if _should_inject_slack_thread_preamble(thread_ts, event_ts, session_id):
        context_items = await _fetch_thread_context(
            slack_client, channel_id, thread_ts, event_ts
        )
        if context_items:
            user_input = (
                "[Thread context — conversation before you were mentioned:]\n"
                f"{_format_thread_context_for_agent(context_items)}\n\n"
                f"User's question: {question_for_summary}"
            )

    try:
        reply, new_session_id, tool_events, planning_text = await _call_agent(
            user_input,
            session_id or "",
            slack_user_id,
            auth_session_id=auth_session_id,
            on_tool_call=_make_progress_callback(slack_client, channel_id, thinking_ts),
            agent_type=agent_type,
            groups=groups,
        )
        await _set_thread_session(thread_ts, new_session_id)
        await _set_thread_agent_type(thread_ts, agent_type)
        username = _resolve_oidc_username(slack_user_id, auth_session_id)
        _schedule_slack_background(
            _sync_slack_session(
                new_session_id,
                username,
                question_for_summary,
                len(reply),
                channel_id,
                thread_ts,
                slack_client,
                agent_type=agent_type,
                context_items=context_items,
                invoker_slack_user_id=slack_user_id,
            )
        )
        omniagent_url = build_omniagent_session_url(new_session_id, agent_type)
        omniagent_tile_name = resolve_omniagent_tile_name(agent_type)
        formatted_text = truncate_for_slack(md_to_slack_mrkdwn(reply), limit=_SLACK_CHAT_UPDATE_TEXT_LIMIT)
        tool_calls = extract_tool_calls(tool_events)

        if thinking_ts:
            await _replace_thinking_or_post_fallback(
                slack_client,
                channel_id=channel_id,
                thread_ts=thread_ts,
                thinking_ts=thinking_ts,
                formatted_text=formatted_text,
                blocks=build_slack_mention_response_blocks(
                    reply, tool_calls, planning_text, omniagent_url=omniagent_url, omniagent_tile_name=omniagent_tile_name
                ),
            )
        else:
            await slack_client.chat_postMessage(
                channel=channel_id,
                thread_ts=thread_ts,
                text=formatted_text,
                blocks=build_slack_mention_response_blocks(
                    reply, tool_calls, planning_text, omniagent_url=omniagent_url, omniagent_tile_name=omniagent_tile_name
                ),
            )
        await _post_omniagent_link(
            slack_client,
            channel_id,
            slack_user_id,
            thread_ts,
            new_session_id,
            agent_type=agent_type,
        )
    except Exception:
        logger.exception(
            "Error answering pending Slack question for user %s", slack_user_id
        )
        error_text = "Sorry, something went wrong while generating your answer. Please try again."
        if thinking_ts:
            try:
                await slack_client.chat_update(
                    channel=channel_id,
                    ts=thinking_ts,
                    text=error_text,
                )
            except Exception:
                logger.warning(
                    "Could not update error message for pending question (user=%s)",
                    slack_user_id,
                )
        else:
            try:
                await slack_client.chat_postMessage(
                    channel=channel_id,
                    thread_ts=thread_ts,
                    text=error_text,
                )
            except Exception:
                logger.warning(
                    "Could not post error message for pending question (user=%s)",
                    slack_user_id,
                )


async def _slack_resolve_routed_agent_turn(
    *,
    thread_ts: str,
    question_for_summary: str,
    slack_user_id: str,
    auth_session_id: str | None,
    client,
    channel_id: str,
    thinking_ts: str | None,
    say: Callable | None = None,
) -> tuple[str, list[str], str | None] | None:
    """Resolve ``agent_type``, OIDC ``groups``, and Redis ``session_id`` for one Slack turn.

    Returns ``None`` when the user has zero accessible tiles (message already sent).
    Otherwise returns ``(agent_type, groups, session_id)`` with the same ``session_id``
    semantics as :func:`_get_thread_session`.
    """
    from app.apps.registry import portal_registry
    from app.utils.slack_tile_router import (
        classify_message_to_tile,
        emit_slack_tile_routing_metric,
        get_accessible_chat_tiles,
    )

    thread_agent_type, session_id = await asyncio.gather(
        _get_thread_agent_type(thread_ts),
        _get_thread_session(thread_ts),
    )
    groups = await _resolve_oidc_groups(auth_session_id)
    username = _resolve_oidc_username(slack_user_id, auth_session_id)

    if session_id and thread_agent_type:
        agent_type = thread_agent_type
    elif session_id:
        db_agent_type = await asyncio.to_thread(
            ConversationService.get_session_app, session_id
        )
        agent_type = db_agent_type or "insights_generation"
        await _set_thread_agent_type(thread_ts, agent_type)
    elif session_id is None:
        agent_type = "insights_generation"
        logger.warning(
            "slack_routing degraded: _get_thread_session Redis error thread=%s",
            thread_ts,
        )
    else:
        accessible_tiles = get_accessible_chat_tiles(username, groups)
        if not accessible_tiles:
            emit_slack_tile_routing_metric("short_circuit_zero_tiles")
            no_tiles_text = (
                "No analytics tiles are currently available for your account. "
                "Please contact your administrator."
            )
            if thinking_ts:
                try:
                    await client.chat_update(
                        channel=channel_id,
                        ts=thinking_ts,
                        text=no_tiles_text,
                        blocks=[],
                    )
                except Exception:
                    if say is not None:
                        try:
                            await say(text=no_tiles_text, thread_ts=thread_ts)
                        except Exception:
                            logger.warning(
                                "slack zero-tiles fallback say failed thread=%s",
                                thread_ts,
                                exc_info=True,
                            )
                    else:
                        try:
                            await client.chat_postMessage(
                                channel=channel_id,
                                thread_ts=thread_ts,
                                text=no_tiles_text,
                            )
                        except Exception:
                            logger.warning(
                                "slack zero-tiles fallback post failed thread=%s",
                                thread_ts,
                                exc_info=True,
                            )
            elif say is not None:
                try:
                    await say(text=no_tiles_text, thread_ts=thread_ts)
                except Exception:
                    logger.warning(
                        "slack zero-tiles say failed thread=%s",
                        thread_ts,
                        exc_info=True,
                    )
            else:
                try:
                    await client.chat_postMessage(
                        channel=channel_id,
                        thread_ts=thread_ts,
                        text=no_tiles_text,
                    )
                except Exception:
                    logger.warning(
                        "slack zero-tiles post failed thread=%s",
                        thread_ts,
                        exc_info=True,
                    )
            return None

        # classify_message_to_tile never raises (contract); errors return fallback and emit metrics.
        agent_type = await classify_message_to_tile(
            user_message=question_for_summary,
            accessible_tiles=accessible_tiles,
            fallback="insights_generation",
            primary_model=app_config.slack_tile_routing_primary_model,
            fallback_model=app_config.slack_tile_routing_fallback_model,
            routing_enabled=bool(app_config.feature_slack_tile_llm_routing),
        )
        if agent_type != "insights_generation" and thinking_ts:
            app_obj = portal_registry.get_app(agent_type)
            tile_display_name = app_obj.get_app_name() if app_obj else agent_type
            try:
                await client.chat_update(
                    channel=channel_id,
                    ts=thinking_ts,
                    text=f"_Routing to {tile_display_name}..._\n\n_Thinking…_",
                    blocks=build_thinking_blocks(),
                )
            except Exception as exc:
                emit_slack_tile_routing_metric("routing_chat_update_failed")
                logger.warning(
                    "slack_routing_chat_update_failed channel=%s thread_ts=%s agent_type=%s error=%s",
                    channel_id,
                    thread_ts,
                    agent_type,
                    exc,
                )
        if thread_agent_type is None:
            logger.warning(
                "slack_routing degraded: thread_agent_type Redis error in new-thread branch thread=%s",
                thread_ts,
            )
        logger.info(
            "slack_tile_routing user=%s thread=%s → %s",
            slack_user_id,
            thread_ts,
            agent_type,
        )

    return agent_type, groups, session_id


if _bolt_app:

    @_bolt_app.event("app_home_opened")
    async def handle_app_home_opened(client, event):
        """Publish the Home tab when a user opens the app."""
        user_id = event["user"]
        recent: list[str] = []
        try:
            await client.views_publish(
                user_id=user_id, view=build_home_view(recent or None)
            )
        except Exception:
            logger.exception("Failed to publish App Home for user %s", user_id)

    @_bolt_app.action("home_refresh")
    async def handle_home_refresh(ack, client, body):
        """Refresh the Home tab back to the main view."""
        await ack()
        user_id = body["user"]["id"]
        try:
            await client.views_publish(user_id=user_id, view=build_home_view())
        except Exception:
            logger.exception("Failed to refresh App Home for user %s", user_id)

    @_bolt_app.action("home_examples")
    async def handle_home_examples(ack, client, body):
        """Show example prompts on the Home tab."""
        await ack()
        user_id = body["user"]["id"]
        try:
            await client.views_publish(user_id=user_id, view=build_examples_view())
        except Exception:
            logger.exception("Failed to publish examples view for user %s", user_id)

    @_bolt_app.event("message")
    async def handle_message(event, client):
        """Sync non-bot thread replies to the web conversation history."""
        # Skip bot messages and change/delete subtypes
        subtype = event.get("subtype")
        if subtype in (
            "bot_message",
            "message_changed",
            "message_deleted",
            "message_replied",
        ):
            return
        if event.get("bot_id"):
            return

        # Only process thread replies (not top-level channel messages)
        thread_ts = event.get("thread_ts")
        if not thread_ts or thread_ts == event.get("ts"):
            return

        text = event.get("text", "").strip()
        if not text:
            return

        # Skip messages containing @mentions — those fire app_mention too (handled separately)
        if "<@" in text:
            return

        # Only sync threads that have an active bot session
        session_id = await _get_thread_session(thread_ts)
        if session_id is None:
            logger.warning(
                "slack handle_message: Redis error on session lookup thread=%s",
                thread_ts,
            )
            return
        if not session_id:
            return

        slack_user_id = event.get("user", "unknown")
        channel_id = event.get("channel", "")

        # Store under session owner's user_id for web history consistency
        cached_owner = await _get_cached_session_owner(session_id)
        if cached_owner is not None:
            user_id = cached_owner
        else:
            db = SessionLocal()
            try:
                from app.storage.models import ADKSession as ADKSessionModel

                session_row = (
                    db.query(ADKSessionModel).filter_by(session_id=session_id).first()
                )
                user_id = session_row.user_id if session_row else slack_user_id
                if session_row and session_row.user_id:
                    await _set_cached_session_owner(session_id, session_row.user_id)
            except Exception:
                user_id = slack_user_id
            finally:
                db.close()

        try:
            ConversationService.add_message(
                session_id=session_id,
                role="user",
                content=text,
                user_id=user_id,
                message_type="user",
                metadata_json={
                    "source": "slack",
                    "slack_user_id": slack_user_id,
                    "channel_id": channel_id,
                    "thread_ts": thread_ts,
                    "event_type": "slack_thread_reply",
                },
            )
            logger.info(
                "Stored Slack thread reply: session=%s slack_user=%s",
                session_id,
                slack_user_id,
            )
        except Exception:
            logger.exception(
                "Failed to store Slack thread reply for session=%s", session_id
            )

    @_bolt_app.event("app_mention")
    async def handle_app_mention(event, client, say):
        thread_ts = event.get("thread_ts") or event["ts"]
        channel_id = event["channel"]
        slack_user_id = event.get("user", "unknown")

        logger.info(
            "app_mention received: user=%s channel=%s", slack_user_id, channel_id
        )


        # Strip the @mention prefix (first token is the mention itself)
        text = event.get("text", "")
        user_input = " ".join(text.split()[1:]).strip()

        if not user_input:
            await say(text="Hi! Ask me anything about insights.", thread_ts=thread_ts)
            return

        # ------------------------------------------------------------------
        # OIDC account linking check
        # ------------------------------------------------------------------
        try:
            auth_session_id: str | None = get_oidc_session_for_slack_user(slack_user_id)
        except Exception:
            logger.exception("Error looking up OIDC session for user=%s", slack_user_id)
            auth_session_id = None

        logger.info(
            "OIDC session for user=%s: %s",
            slack_user_id,
            "found" if auth_session_id else "not found",
        )

        if auth_session_id is None:
            link_token = generate_slack_link_token(slack_user_id)
            link_url = f"{app_config.backend_url}/auth/slack/link?token={link_token}"
            # Persist the question so it can be answered automatically after linking
            save_pending_question(
                slack_user_id, channel_id, thread_ts, user_input, event_ts=event["ts"]
            )
            link_message = (
                ":wave: Before I can answer using your credentials, please link your "
                f"OmniAgent account:\n\n{link_url}\n\n"
                "Once linked, your question will be answered automatically. You may need to re-authenticate your MCPs if you have not logged in for a while."
            )
            try:
                await client.chat_postEphemeral(
                    channel=channel_id,
                    user=slack_user_id,
                    text=link_message,
                )
                logger.info("Sent ephemeral link prompt to user=%s", slack_user_id)
            except Exception:
                logger.warning(
                    "chat_postEphemeral failed for user=%s – falling back to say()",
                    slack_user_id,
                    exc_info=True,
                )
                await say(text=link_message, thread_ts=thread_ts)
            return

        # Post an immediate placeholder so the user knows we're working on it
        thinking_ts = None
        try:
            thinking_resp = await client.chat_postMessage(
                channel=channel_id,
                thread_ts=thread_ts,
                text="Thinking...",
                blocks=build_thinking_blocks(),
            )
            thinking_ts = thinking_resp.get("ts")
        except Exception:
            logger.warning(
                "Could not post thinking placeholder for user %s", slack_user_id
            )

        # Inject prior thread context on first bot invocation in a thread.
        question_for_summary = user_input

        routed = await _slack_resolve_routed_agent_turn(
            thread_ts=thread_ts,
            question_for_summary=question_for_summary,
            slack_user_id=slack_user_id,
            auth_session_id=auth_session_id,
            client=client,
            channel_id=channel_id,
            thinking_ts=thinking_ts,
            say=say,
        )
        if routed is None:
            return
        agent_type, groups, session_id = routed

        context_items: list[tuple[str, str, str]] = []
        if _should_inject_slack_thread_preamble(thread_ts, event["ts"], session_id):
            context_items = await _fetch_thread_context(
                client, channel_id, thread_ts, event["ts"]
            )
            if context_items:
                user_input = (
                    "[Thread context — conversation before you were mentioned:]\n"
                    f"{_format_thread_context_for_agent(context_items)}\n\n"
                    f"User's question: {question_for_summary}"
                )

        try:
            reply, new_session_id, tool_events, planning_text = await _call_agent(
                user_input,
                session_id or "",
                slack_user_id,
                auth_session_id=auth_session_id,
                on_tool_call=_make_progress_callback(client, channel_id, thinking_ts),
                agent_type=agent_type,
                groups=groups,
            )
            await _set_thread_session(thread_ts, new_session_id)
            await _set_thread_agent_type(thread_ts, agent_type)
            username = _resolve_oidc_username(slack_user_id, auth_session_id)
            _schedule_slack_background(
                _sync_slack_session(
                    new_session_id,
                    username,
                    question_for_summary,
                    len(reply),
                    channel_id,
                    thread_ts,
                    client,
                    agent_type=agent_type,
                    context_items=context_items,
                    invoker_slack_user_id=slack_user_id,
                )
            )
            omniagent_url = build_omniagent_session_url(new_session_id, agent_type)
            omniagent_tile_name = resolve_omniagent_tile_name(agent_type)
            formatted_text = truncate_for_slack(md_to_slack_mrkdwn(reply), limit=_SLACK_CHAT_UPDATE_TEXT_LIMIT)
            tool_calls = extract_tool_calls(tool_events)

            if thinking_ts:
                # Replace the placeholder with the real answer
                await _replace_thinking_or_post_fallback(
                    client,
                    channel_id=channel_id,
                    thread_ts=thread_ts,
                    thinking_ts=thinking_ts,
                    formatted_text=formatted_text,
                    blocks=build_slack_mention_response_blocks(
                        reply, tool_calls, planning_text, omniagent_url=omniagent_url, omniagent_tile_name=omniagent_tile_name
                    ),
                    say=say,
                )
            else:
                await say(
                    text=formatted_text,
                    blocks=build_slack_mention_response_blocks(
                        reply, tool_calls, planning_text, omniagent_url=omniagent_url, omniagent_tile_name=omniagent_tile_name
                    ),
                    thread_ts=thread_ts,
                )
            await _post_omniagent_link(
                client,
                channel_id,
                slack_user_id,
                thread_ts,
                new_session_id,
                agent_type=agent_type,
            )
        except Exception:
            logger.exception(
                "Error handling Slack app_mention for user %s", slack_user_id
            )
            error_text = "Sorry, something went wrong while generating your answer. Please try again."
            if thinking_ts:
                try:
                    await client.chat_update(
                        channel=channel_id,
                        ts=thinking_ts,
                        text=error_text,
                    )
                except Exception:
                    await say(text=error_text, thread_ts=thread_ts)
            else:
                await say(text=error_text, thread_ts=thread_ts)


def _mirror_post_fallback_text(
    batch_blocks: list[dict],
    *,
    is_first: bool,
    formatted_fallback_full: str,
) -> str:
    """Plain-text fallback for ``chat.postMessage`` (notifications / search)."""
    if is_first:
        return truncate_for_slack(formatted_fallback_full, limit=4000)
    parts: list[str] = []
    for b in batch_blocks:
        if b.get("type") == "markdown" and isinstance(b.get("text"), str):
            parts.append(b["text"])
        elif b.get("type") == "section":
            inner = b.get("text") or {}
            if isinstance(inner.get("text"), str):
                parts.append(inner["text"])
    body = "\n\n".join(parts) if parts else ""
    preview = (
        md_to_slack_mrkdwn("_(continued)_\n\n" + body) if body else "_(continued)_"
    )
    return truncate_for_slack(preview, limit=4000)


def _fetch_latest_assistant_message_for_mirror(
    session_id: str,
) -> tuple[int, str, str] | None:
    """Return (message_id, content, user_id) for the latest assistant row, or None."""
    from app.storage.connection import SessionLocal
    from app.storage.models import ConversationMessage as CM

    db = SessionLocal()
    try:
        row = (
            db.query(CM)
            .filter(
                CM.session_id == session_id,
                CM.role == "assistant",
                CM.message_type != "thinking_block",
            )
            .order_by(CM.timestamp.desc(), CM.id.desc())
            .first()
        )
        if row is None:
            return None
        if row.content and (
            row.content.startswith("[TOOL:") or row.content.startswith("[THINKING]")
        ):
            return None
        return (row.id, row.content, row.user_id)
    finally:
        db.close()


async def post_web_turn_to_slack(
    session_id: str, user_input: str, tool_items: list[dict] | None = None
) -> None:
    """Mirror a completed web chat turn into the Slack thread for Slack-originated sessions.

    Runs as a FastAPI BackgroundTask after the web response finishes (streaming or not),
    so the latest assistant row in ``conversation_messages`` is already persisted.

    Each mirrored message includes the user question, assistant reply blocks, and a
    compact ``View on OmniAgent`` context link when ``frontend_url`` is configured.
    Duplicate deliveries for the same assistant DB row are skipped via Redis SETNX.
    Pass ``tool_items=[]`` or omit to suppress the details section on the Plan block —
    an empty list is treated as no tools.
    """
    if not app_config.slack_bot_token or not session_id:
        return
    try:
        # Import SessionLocal here so unit tests can patch ``app.storage.connection.SessionLocal``.
        from app.storage.connection import SessionLocal
        from app.utils.conversation_utils import try_decrypt_content

        db = SessionLocal()
        try:
            row = (
                db.query(ADKSession).filter(ADKSession.session_id == session_id).first()
            )
            meta = row.metadata_json if row else None
            raw_app = getattr(row, "app", None) if row else None
            if isinstance(raw_app, str) and raw_app.strip():
                omniagent_agent = raw_app.strip()
            else:
                omniagent_agent = "insights_generation"
        finally:
            db.close()

        if not meta or meta.get("source") != "slack":
            return
        channel_id = meta.get("channel_id", "")
        thread_ts = meta.get("thread_ts", "")
        if not channel_id or not thread_ts:
            return

        assistant_payload = _fetch_latest_assistant_message_for_mirror(session_id)
        if not assistant_payload:
            logger.debug(
                "No assistant message to mirror to Slack for session %s", session_id
            )
            return

        msg_id, enc_content, msg_user_id = assistant_payload
        reply = try_decrypt_content(
            enc_content,
            msg_user_id,
            context=f"session {session_id}",
        )
        if not (reply or "").strip():
            return

        mirror_key = f"analytics_portal:slack:web_mirrored:{session_id}:{msg_id}"
        mirror_new: bool | None = None
        try:
            redis_client = _get_slack_redis()
            mirror_new = await redis_client.set(
                mirror_key, "1", ex=_WEB_MIRROR_DEDUP_TTL_S, nx=True
            )
        except Exception:
            _reset_slack_redis_client()
            try:
                redis_client = _get_slack_redis()
                mirror_new = await redis_client.set(
                    mirror_key, "1", ex=_WEB_MIRROR_DEDUP_TTL_S, nx=True
                )
            except Exception:
                logger.warning(
                    "Redis dedup failed for web mirror session %s",
                    session_id,
                    exc_info=True,
                )
                return
        if not mirror_new:
            return

        from slack_sdk.web.async_client import AsyncWebClient

        slack_client = AsyncWebClient(token=app_config.slack_bot_token)
        question_plain = plain_text_preview_from_user_input(user_input or "")
        q_mrkdwn = truncate_for_slack(
            md_to_slack_mrkdwn(question_plain),
            limit=4000,
        )
        reply_truncated = truncate_for_slack(reply)
        formatted_fallback = truncate_for_slack(md_to_slack_mrkdwn(reply))

        blocks: list[dict] = [
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Question (from OmniAgent):*\n{q_mrkdwn}",
                },
            },
        ]
        blocks.extend(
            build_web_mirror_response_blocks(reply_truncated, tool_items or None)
        )

        frontend_url = app_config.frontend_url
        if frontend_url:
            from app.apps.registry import portal_registry

            slug = _omniagent_frontend_slug(omniagent_agent)
            url = f"{frontend_url.rstrip('/')}/{slug}?load_session={session_id}"
            app_obj = portal_registry.get_app(omniagent_agent)
            if app_obj:
                tile_name = app_obj.get_app_name()
            else:
                tile_name = agent_service.get_display_name(omniagent_agent) or (
                    "Insights Lab"
                    if omniagent_agent == "insights_generation"
                    else omniagent_agent
                )
            blocks.append(_omniagent_context_block(url, tile_name))

        batches = chunk_blocks_for_slack_messages(blocks)
        for batch_idx, batch in enumerate(batches):
            post_text = _mirror_post_fallback_text(
                batch,
                is_first=(batch_idx == 0),
                formatted_fallback_full=formatted_fallback,
            )
            try:
                if batch_idx == 0:
                    await slack_client.chat_postMessage(
                        channel=channel_id,
                        thread_ts=thread_ts,
                        text=post_text,
                        blocks=batch,
                        metadata={"event_type": "omniagent_web_mirror", "event_payload": {}},
                    )
                else:
                    await slack_client.chat_postMessage(
                        channel=channel_id,
                        thread_ts=thread_ts,
                        text=post_text,
                        blocks=batch,
                    )
            except Exception:
                if batch_idx == 0:
                    logger.debug(
                        "Mirror post with metadata failed for session %s, retrying without metadata",
                        session_id,
                        exc_info=True,
                    )
                    try:
                        await slack_client.chat_postMessage(
                            channel=channel_id,
                            thread_ts=thread_ts,
                            text=post_text,
                            blocks=batch,
                        )
                    except Exception:
                        logger.warning(
                            "Mirror retry also failed for session %s",
                            session_id,
                            exc_info=True,
                        )
                else:
                    logger.warning(
                        "Mirror post failed for batch %d session %s",
                        batch_idx,
                        session_id,
                        exc_info=True,
                    )
    except Exception:
        logger.warning(
            "Failed to mirror web turn to Slack for session %s",
            session_id,
            exc_info=True,
        )


_SOCKET_MODE_RESTART_BACKOFF_S = 5


async def start_socket_mode() -> None:
    """Start Slack Socket Mode handler (runs as a background task).

    Every pod opens its own WebSocket connection independently.
    Slack load-balances events across all active connections.
    """
    if not _bolt_app or not app_config.slack_app_token:
        logger.info(
            "Slack Socket Mode not started (bolt app or slack_app_token not configured)"
        )
        return

    while True:
        try:
            from slack_bolt.adapter.socket_mode.async_handler import (
                AsyncSocketModeHandler,
            )

            handler = AsyncSocketModeHandler(_bolt_app, app_config.slack_app_token)
            logger.info("Slack Socket Mode WebSocket handler starting")
            await handler.start_async()
        except asyncio.CancelledError:
            logger.info("Slack Socket Mode handler cancelled (shutdown)")
            raise
        except ImportError:
            logger.warning(
                "AsyncSocketModeHandler not available – install slack-bolt[async]"
            )
            return
        except Exception:
            logger.exception(
                "Socket Mode handler crashed – restarting in %ss",
                _SOCKET_MODE_RESTART_BACKOFF_S,
            )
            await asyncio.sleep(_SOCKET_MODE_RESTART_BACKOFF_S)


@slack_router.post("/slack/events", include_in_schema=False)
async def slack_events_endpoint(req: Request) -> Response:
    """HTTP endpoint for Slack Events API (alternative to Socket Mode)."""
    if not _request_handler:
        return Response(content="Slack integration not configured", status_code=503)
    return await _request_handler.handle(req)

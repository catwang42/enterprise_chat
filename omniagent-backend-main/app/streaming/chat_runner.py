"""Drives one chat turn to completion independent of the HTTP request.

This is spawned as an asyncio.Task by the chat route. It owns the LangGraph
loop; SSE consumers attach listener queues via `chat_registry` and drain the
fan-out. If every consumer disconnects, the task keeps running and the
existing persistence paths inside `StreamingManager.create_event_stream`
still write the final assistant message to Postgres.

Cross-replica exclusivity is enforced by an atomic compare-and-swap on
`adk_sessions.chat_status`: only one replica can transition a row into
`'running'` at a time. Release is the existing `chat_status -> terminal`
update in `_mark_chat_ended`. A zombie owner that never releases is cleaned
up by the chat_reaper on heartbeat staleness.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections.abc import AsyncGenerator
from datetime import datetime
from typing import Any

from langsmith import tracing_context
from sqlalchemy import text

from app.storage.connection import db_session
from app.storage.models import ADKSession
from app.streaming import StreamingManager
from app.streaming import chat_registry
from app.utils.auth_utils import suppress_otel_instrumentation

logger = logging.getLogger(__name__)

HEARTBEAT_INTERVAL_SECONDS = 30


def _try_acquire_chat_slot(session_id: str) -> bool:
    """Atomically mark the row as owned by this runner.

    Uses a conditional UPDATE: transition chat_status from any non-running
    state (NULL, complete, error, cancelled) to 'running'. Rowcount tells
    us whether we won the race. Also resets started/heartbeat timestamps,
    clears any stale cancel signal, and wipes ended_at so the row reads
    cleanly as active.

    Returns True if this runner now owns the slot, False if another
    replica (same- or cross-pod) already owns it.
    """
    now = datetime.utcnow()
    try:
        with db_session() as db:
            result = db.execute(
                text(
                    """
                    UPDATE adk_sessions
                    SET chat_status = 'running',
                        chat_started_at = :now,
                        chat_heartbeat_at = :now,
                        chat_ended_at = NULL,
                        chat_cancel_requested = FALSE
                    WHERE session_id = :sid
                      AND (chat_status IS NULL
                           OR chat_status IN ('complete', 'error', 'cancelled'))
                    """
                ),
                {"sid": session_id, "now": now},
            )
            acquired = result.rowcount > 0
            db.commit()
            return acquired
    except Exception as e:
        logger.warning("chat_runner: acquire_slot failed for %s: %s", session_id, e)
        return False


def _mark_chat_ended(session_id: str, status: str) -> None:
    """Set terminal chat_status + ended_at. Gated on chat_status='running' so the
    reaper's earlier 'cancelled' verdict isn't overwritten by a late finish.
    Also releases the row-mutex acquired by `_try_acquire_chat_slot`."""
    try:
        with db_session() as db:
            row = (
                db.query(ADKSession)
                .filter(
                    ADKSession.session_id == session_id,
                    ADKSession.chat_status == "running",
                )
                .first()
            )
            if not row:
                return
            row.chat_status = status
            row.chat_ended_at = datetime.utcnow()
            db.commit()
    except Exception as e:
        logger.warning("chat_runner: mark_chat_ended(%s) failed for %s: %s", status, session_id, e)


def _heartbeat_and_check_cancel(session_id: str) -> bool:
    """Bump heartbeat and return True if a cross-replica cancel was requested."""
    try:
        with db_session() as db:
            row = db.query(ADKSession).filter(ADKSession.session_id == session_id).first()
            if not row:
                return False
            row.chat_heartbeat_at = datetime.utcnow()
            cancel_requested = bool(row.chat_cancel_requested)
            db.commit()
            return cancel_requested
    except Exception as e:
        logger.debug("chat_runner: heartbeat/cancel probe failed for %s: %s", session_id, e)
        return False


def _ensure_session_row(
    session_id: str,
    user_id: Any,
    app_name: Any,
    agent_type: Any,
    parent_session_id: Any = None,
) -> None:
    """Make sure an adk_sessions row exists so the CAS acquire has something to
    target. Idempotent — `create_event_stream` will call ensure_session_exists
    again later and that call is a no-op because the row already exists.
    """
    from app.storage.conversation_service import ConversationService

    try:
        with db_session() as db:
            ConversationService.ensure_session_exists(
                session_id=session_id,
                user_id=user_id,
                app_name=app_name,
                agent_type=agent_type,
                db=db,
                parent_session_id=parent_session_id,
            )
            db.commit()
    except Exception as e:
        logger.debug("chat_runner: ensure_session_row race/failure for %s: %s", session_id, e)


async def _heartbeat_loop(session_id: str) -> None:
    """Runs alongside the chat task. Bumps heartbeat and polls for a
    cross-replica cancel signal. Cancels the parent runner task if the
    cancel flag flips to true.
    """
    try:
        while True:
            await asyncio.sleep(HEARTBEAT_INTERVAL_SECONDS)
            cancel_requested = await asyncio.to_thread(
                _heartbeat_and_check_cancel, session_id
            )
            if cancel_requested:
                logger.info(
                    "chat_runner: cancel_requested observed for %s — cancelling",
                    session_id,
                )
                chat = chat_registry.get_chat(session_id)
                if chat:
                    chat.task.cancel()
                return
    except asyncio.CancelledError:
        return


async def _drive_event_stream(
    request: Any,
    thread_id: str,
    agent_factory: Any,
    user_content: Any,
    agent_config: Any,
    redact_conversation_messages: bool,
) -> AsyncGenerator[str, None]:
    with contextlib.ExitStack() as stack:
        if redact_conversation_messages:
            stack.enter_context(tracing_context(enabled=False))
            stack.enter_context(suppress_otel_instrumentation())
        async for event in StreamingManager.create_event_stream(
            request, thread_id, agent_factory, user_content, agent_config
        ):
            yield event


async def run_chat_turn(
    *,
    session_id: str,
    request: Any,
    thread_id: str,
    agent_factory: Any,
    user_content: Any,
    agent_config: Any,
    mcp_client: Any,
    redact_conversation_messages: bool,
) -> None:
    """Run one chat turn to completion, fanning events out to listeners.

    `session_id` and `thread_id` are the same value in the OmniAgent model — we pass
    both so the registry lookup is explicit. `mcp_client` is closed here (not
    via BackgroundTasks) because the agent may outlive the HTTP response.
    """
    # Ensure the adk_sessions row exists so the acquire-CAS has a target.
    # Prefer the JWT-derived username on agent_config over the client-supplied
    # request.user_id, so the stored owner matches what auth checks compare.
    row_user_id = (
        getattr(agent_config, "username", None)
        or getattr(request, "user_id", None)
    )
    await asyncio.to_thread(
        _ensure_session_row,
        session_id,
        row_user_id,
        getattr(request, "agent_type", None),
        getattr(request, "agent_type", None),
        getattr(request, "parent_session_id", None),
    )

    # Atomic slot acquire — cross-replica exclusivity without holding a PG
    # connection for the run's entire lifetime.
    acquired = await asyncio.to_thread(_try_acquire_chat_slot, session_id)
    if not acquired:
        logger.warning(
            "chat_runner: slot busy for %s — another replica owns the chat",
            session_id,
        )
        err_event = json.dumps(
            {
                "type": "error",
                "session_id": session_id,
                "content": {
                    "message": "Session is already running on another replica.",
                },
            },
            default=str,
        ) + "\n"
        chat_registry.publish(session_id, err_event)
        # Do NOT touch chat_status here — the row belongs to whichever replica
        # holds the slot. Writing 'error' here would clobber its 'running'
        # state and block its final update.
        chat_registry.unregister_chat(session_id)
        if mcp_client is not None:
            try:
                from app.agents.agent_utils import ToolsetManager
                await ToolsetManager.safe_close_toolset(mcp_client)
            except Exception:
                logger.exception("chat_runner: mcp_client close failed for %s", session_id)
        return

    heartbeat_task = asyncio.create_task(_heartbeat_loop(session_id))
    final_status = "complete"
    try:
        async for event in _drive_event_stream(
            request, thread_id, agent_factory, user_content, agent_config, redact_conversation_messages
        ):
            chat_registry.publish(session_id, event)
    except asyncio.CancelledError:
        final_status = "cancelled"
        logger.info("chat_runner: cancelled for session %s", session_id)
        raise
    except Exception:
        final_status = "error"
        logger.exception("chat_runner: error for session %s", session_id)
    finally:
        heartbeat_task.cancel()
        try:
            await heartbeat_task
        except (asyncio.CancelledError, Exception):
            pass
        _mark_chat_ended(session_id, final_status)
        chat_registry.unregister_chat(session_id)
        if mcp_client is not None:
            try:
                from app.agents.agent_utils import ToolsetManager
                await ToolsetManager.safe_close_toolset(mcp_client)
            except Exception:
                logger.exception("chat_runner: mcp_client close failed for %s", session_id)

"""In-process registry of detached chat turns keyed by session_id.

The agent loop runs as an `asyncio.create_task` independent of the HTTP
request that started it. SSE consumers attach an `asyncio.Queue` as a
listener; the runner publishes each event to every attached queue (best
effort — a full queue drops events for that listener but does not block
the chat). When a client disconnects, it detaches its queue; the task
keeps running and continues persisting to the database.

Single replica only. Multi-replica fan-out would need Redis pub/sub.
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

# Sentinel published on the queue when the runner exits (any terminal state).
# SSE generators break on receipt.
CHAT_DONE_SENTINEL = object()

# Bounded queue per listener. If an SSE consumer is slow / wedged we drop
# events for that listener rather than back-pressure the chat.
LISTENER_QUEUE_MAX = 256


@dataclass
class ActiveChat:
    session_id: str
    task: asyncio.Task
    started_at: float = field(default_factory=time.time)
    listeners: set[asyncio.Queue] = field(default_factory=set)


_chats: dict[str, ActiveChat] = {}


def register_chat(session_id: str, task: asyncio.Task) -> ActiveChat:
    if session_id in _chats:
        raise RuntimeError(f"chat already registered for session {session_id}")
    chat = ActiveChat(session_id=session_id, task=task)
    _chats[session_id] = chat
    logger.info("chat_registry: registered chat for session %s", session_id)
    return chat


def unregister_chat(session_id: str) -> None:
    chat = _chats.pop(session_id, None)
    if not chat:
        return
    # Wake up any remaining listeners so their SSE generators exit cleanly.
    for q in chat.listeners:
        try:
            q.put_nowait(CHAT_DONE_SENTINEL)
        except asyncio.QueueFull:
            pass
    chat.listeners.clear()
    logger.info("chat_registry: unregistered chat for session %s", session_id)


def get_chat(session_id: str) -> ActiveChat | None:
    return _chats.get(session_id)


def attach_listener(session_id: str) -> asyncio.Queue | None:
    chat = _chats.get(session_id)
    if not chat:
        return None
    q: asyncio.Queue = asyncio.Queue(maxsize=LISTENER_QUEUE_MAX)
    chat.listeners.add(q)
    return q


def detach_listener(session_id: str, queue: asyncio.Queue) -> None:
    chat = _chats.get(session_id)
    if not chat:
        return
    chat.listeners.discard(queue)


def publish(session_id: str, event: object) -> None:
    """Fan event out to all attached listeners. Best effort — drops on full queue."""
    chat = _chats.get(session_id)
    if not chat or not chat.listeners:
        return
    for q in chat.listeners:
        try:
            q.put_nowait(event)
        except asyncio.QueueFull:
            logger.warning("chat_registry: listener queue full for %s; dropping event", session_id)


async def cancel_chat(session_id: str) -> bool:
    """Signal a cancel. Returns True if a chat was found."""
    chat = _chats.get(session_id)
    if not chat:
        return False
    chat.task.cancel()
    return True


def all_chats() -> list[ActiveChat]:
    return list(_chats.values())

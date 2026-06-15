import asyncio
import logging

from app.agents.config.permissions import should_redact_conversation_messages_for
from app.storage.conversation_service import ConversationService

logger = logging.getLogger(__name__)

SLACK_THREAD_CONTEXT_MAX_MESSAGES = 10
SLACK_THREAD_CONTEXT_MAX_CHARS = 100000


def _should_inject_slack_thread_preamble(
    canonical_thread_ts: str,
    trigger_message_ts: str,
    session_id: str | None,
) -> bool:
    """True when this is the first bot turn in a thread *reply* (not a top-level channel mention).

    ``session_id`` is the Redis lookup: inject only when ``""`` (key absent). ``None`` means Redis
    error — do not inject. Empty ``trigger_message_ts`` skips injection (e.g. old pending payloads).
    """
    if session_id != "":
        return False
    if not (trigger_message_ts or "").strip():
        return False
    return canonical_thread_ts != trigger_message_ts


def _restructure_thread_context_in_db(
    session_id: str,
    clean_question: str,
    context_items: list[tuple[str, str, str]],
    invoker_slack_user_id: str = "",
    agent_type: str = "insights_generation",
) -> None:
    """Persist Slack thread context as separate rows and shrink the user turn to the bare question.

    ``context_items`` must be ``(slack_user_id, display_name, text)`` triples.
    ``invoker_slack_user_id`` is the Slack UID of the user who triggered this bot turn (the
    @-mention author); it is forwarded to :meth:`ConversationService.restructure_slack_thread_context`
    so that each row's ``metadata_json["is_invoker"]`` can be set correctly.

    Uses :class:`ConversationService` (single DB transaction). Call this only after any
    caller-held ``SessionLocal`` for ``ADKSession`` work is closed, so lifetimes are not nested.
    """
    try:
        ConversationService.restructure_slack_thread_context(
            session_id=session_id,
            clean_question=clean_question,
            context_items=context_items,
            encryption_enabled=should_redact_conversation_messages_for(agent_type),
            invoker_slack_user_id=invoker_slack_user_id,
        )
    except Exception:
        logger.warning(
            "Thread-context restructuring failed for session %s", session_id, exc_info=True
        )


def _format_thread_context_for_agent(items: list[tuple[str, str, str]]) -> str:
    """Join structured thread context for the agent prompt (name: text per line)."""
    return "\n".join(f"{name}: {text}" for uid, name, text in items)


def _cap_thread_context_rows(rows: list[tuple[str, str, str]]) -> list[tuple[str, str, str]]:
    """Keep the most recent context: last N messages, then trim by character budget."""
    if not rows:
        return rows
    capped = rows[-SLACK_THREAD_CONTEXT_MAX_MESSAGES:]
    while capped:
        body = _format_thread_context_for_agent(capped)
        if len(body) <= SLACK_THREAD_CONTEXT_MAX_CHARS:
            return capped
        if len(capped) > 1:
            capped = capped[1:]
            continue
        uid, name, text = capped[0]
        prefix = f"{name}: "
        max_text = SLACK_THREAD_CONTEXT_MAX_CHARS - len(prefix)
        if max_text < 1:
            return [(uid, name, "…")]
        ellipsis = "..."
        return [(uid, name, text[: max_text - len(ellipsis)] + ellipsis)]
    return []


async def _slack_user_display_name(client, uid: str) -> tuple[str, str]:
    """Resolve Slack user id to display name; return (uid, uid) on API failure."""
    try:
        info = await client.users_info(user=uid)
        name = (
            info["user"]["profile"].get("display_name")
            or info["user"]["profile"].get("display_name_normalized")
            or info["user"].get("real_name")
            or info["user"].get("name")  # workspace username e.g. "wenzhong.tan"
            or uid
        )
        return uid, name
    except Exception:
        return uid, uid


async def _fetch_thread_context(
    client,
    channel_id: str,
    thread_ts: str,
    current_msg_ts: str,
) -> list[tuple[str, str, str]]:
    """Fetch prior human messages from a Slack thread for first-invocation context.

    Returns (slack_user_id, display_name, text) triples in thread order, or [] if there are
    none or on any API failure.
    """
    try:
        resp = await client.conversations_replies(channel=channel_id, ts=thread_ts, limit=50)
        messages = resp.get("messages", [])
    except Exception:
        logger.warning("Failed to fetch thread replies for context: channel=%s thread=%s", channel_id, thread_ts)
        return []

    # Collect qualifying messages (human + bot, not the current mention)
    qualifying = [
        msg for msg in messages
        if msg.get("ts") != current_msg_ts
        and msg.get("text", "").strip()
    ]
    if not qualifying:
        return []

    # Resolve display names for unique human user IDs (parallel — independent API calls)
    user_ids = {msg["user"] for msg in qualifying if msg.get("user") and not msg.get("bot_id")}
    if user_ids:
        pairs = await asyncio.gather(
            *(_slack_user_display_name(client, uid) for uid in user_ids)
        )
        display_names = dict(pairs)
    else:
        display_names = {}

    rows: list[tuple[str, str, str]] = []
    for msg in qualifying:
        if msg.get("bot_id"):
            uid = msg.get("bot_id", "bot")
            name = msg.get("username") or (msg.get("bot_profile") or {}).get("name") or uid
        else:
            uid = msg.get("user", "unknown")
            inline_profile = msg.get("user_profile") or {}
            name = (
                display_names.get(uid)
                or inline_profile.get("display_name")
                or inline_profile.get("display_name_normalized")
                or inline_profile.get("real_name")
                or uid
            )
        rows.append((uid, name, msg["text"].strip()))

    return _cap_thread_context_rows(rows)

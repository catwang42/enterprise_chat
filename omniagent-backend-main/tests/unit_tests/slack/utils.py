import re
import uuid
from datetime import datetime

from slack_sdk.web.async_client import AsyncWebClient

from app.core.config import app_config
from app.routes.conversation import ConversationHistoryResponse, ConversationMessage
from app.routes.slack import _get_thread_session
from app.storage.conversation_service import ConversationService

_BOT_SUBTYPE = {"bot_message", "slackbot_response"}


def _parse_slack_url(url: str) -> tuple[str, str]:
    """Parse a Slack message URL into (channel_id, thread_ts).

    Accepts the standard archive link format:
      https://<workspace>.slack.com/archives/CHANNEL/pTIMESTAMP
    where the timestamp has the dot stripped and is prefixed with 'p'.
    """
    m = re.search(r"/archives/([A-Z0-9]+)/p(\d+)", url)
    if not m:
        raise ValueError(f"Cannot parse Slack URL: {url!r}")
    channel_id = m.group(1)
    raw_ts = m.group(2)
    # Re-insert the decimal point before the last 6 digits
    thread_ts = f"{raw_ts[:-6]}.{raw_ts[-6:]}"
    return channel_id, thread_ts


async def fetch_slack_thread_as_sample(
    url: str,
    bot_user_id: str | None = None,
    session_id: str | None = None,
) -> ConversationHistoryResponse:
    """Fetch a real Slack thread and return it as a ConversationHistoryResponse.

    Uses the configured slack_bot_token so no extra credentials are needed.

    Args:
        url: Full Slack archive URL, e.g.
             https://example.slack.com/archives/C0968GP1N5B/p1775797066403219
        bot_user_id: Slack user-id of the bot (e.g. "UBOT123"). When supplied,
                     messages from the bot become role="assistant"/message_type="assistant";
                     otherwise every message is treated as a human turn.
        session_id: Session ID to embed in the response. Defaults to a random UUID.
    """
    channel_id, thread_ts = _parse_slack_url(url)
    client = AsyncWebClient(token=app_config.slack_bot_token)

    resp = await client.conversations_replies(channel=channel_id, ts=thread_ts, limit=200)
    raw_messages = resp.get("messages", [])

    # Resolve all human user IDs → display names in one batch
    human_ids = {
        msg["user"]
        for msg in raw_messages
        if msg.get("user") and msg.get("subtype") not in _BOT_SUBTYPE
        and msg.get("user") != bot_user_id
    }
    display_names: dict[str, str] = {}
    for uid in human_ids:
        try:
            info = await client.users_info(user=uid)
            profile = info["user"]["profile"]
            display_names[uid] = (
                profile.get("display_name")
                or profile.get("display_name_normalized")
                or info["user"].get("real_name")
                or info["user"].get("name")
                or uid
            )
        except Exception:
            display_names[uid] = uid

    messages: list[ConversationMessage] = []
    for msg in raw_messages:
        ts = float(msg.get("ts", 0))
        text = (msg.get("text") or "").strip()
        uid = msg.get("user", "")
        is_bot = (
            msg.get("subtype") in _BOT_SUBTYPE
            or (bot_user_id and uid == bot_user_id)
        )

        if is_bot:
            role = "assistant"
            message_type = "assistant"
            sender = msg.get("username") or (msg.get("bot_profile") or {}).get("name")
            is_invoker = None
        else:
            role = "user"
            message_type = "slack_thread_context"
            inline_profile = msg.get("user_profile") or {}
            sender = (
                display_names.get(uid)
                or inline_profile.get("display_name")
                or inline_profile.get("display_name_normalized")
                or inline_profile.get("real_name")
                or uid
            )
            is_invoker = False  # can be updated manually after inspection

        messages.append(ConversationMessage(
            role=role,
            content=text,
            timestamp=ts,
            formatted_time=datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S"),
            token_count=None,
            message_type=message_type,
            sender=sender,
            is_invoker=is_invoker,
        ))

    return ConversationHistoryResponse(
        session_id=session_id or str(uuid.uuid4()),
        messages=messages,
        total_messages=len(messages),
        total_tokens=None,
        summarization_count=None,
    )


def build_sample_conversation(session_id: str = "sample-session-001") -> ConversationHistoryResponse:
    """Return a hardcoded ConversationHistoryResponse that mirrors real DB output.

    Covers every message_type that appears in production:
      - slack_thread_context  (is_invoker=True/False)
      - user
      - assistant
      - summarization_start

    Useful for frontend UI development without needing a live database.
    """
    base_ts = 1_745_000_000.0  # 2025-04-18 ~10:13 UTC

    messages: list[ConversationMessage] = [
        # ── Thread context injected at session start ────────────────────────────
        ConversationMessage(
            role="user",
            content="Hey team, anyone know why ServiceFood orders dropped 12% last Tuesday in Jakarta?",
            timestamp=base_ts,
            formatted_time=datetime.fromtimestamp(base_ts).strftime("%Y-%m-%d %H:%M:%S"),
            token_count=22,
            message_type="slack_thread_context",
            sender="alice.chen",
            is_invoker=False,
        ),
        ConversationMessage(
            role="user",
            content="I noticed it too — could be the promo expiry. Let me ask the bot. "
                    "@Analytics Portal can you check ServiceFood order volume in Jakarta for Apr 15?",
            timestamp=base_ts + 45.0,
            formatted_time=datetime.fromtimestamp(base_ts + 45.0).strftime("%Y-%m-%d %H:%M:%S"),
            token_count=38,
            message_type="slack_thread_context",
            sender="bob.tan",
            is_invoker=True,
        ),
        # ── Actual user turn sent to the agent ─────────────────────────────────
        ConversationMessage(
            role="user",
            content="Can you check ServiceFood order volume in Jakarta for Apr 15 and compare it "
                    "to the previous 7-day average? Highlight any anomalies.",
            timestamp=base_ts + 46.0,
            formatted_time=datetime.fromtimestamp(base_ts + 46.0).strftime("%Y-%m-%d %H:%M:%S"),
            token_count=41,
            message_type="user",
            sender="bob.tan",
            is_invoker=None,
        ),
        # ── Assistant response ──────────────────────────────────────────────────
        ConversationMessage(
            role="assistant",
            content=(
                "Here's what I found for ServiceFood orders in Jakarta on **Apr 15, 2025**:\n\n"
                "| Metric | Apr 15 | 7-day avg (Apr 8–14) | Δ |\n"
                "|---|---|---|---|\n"
                "| Total orders | 84,210 | 96,450 | **−12.7%** |\n"
                "| GMV (USD) | 1,021,340 | 1,168,900 | **−12.6%** |\n"
                "| Avg basket size | 12.13 | 12.12 | +0.1% |\n\n"
                "**Key findings:**\n"
                "- The drop is concentrated in the lunch window (11 AM – 1 PM), "
                "which fell **−22%** vs the prior-week average.\n"
                "- Evening orders (6–9 PM) were broadly flat (−1.8%).\n"
                "- The \"Promo Cashback 20%\" campaign expired on Apr 14 at midnight, "
                "which aligns with the timing of the decline.\n\n"
                "I'd recommend checking whether a replacement promo was scheduled — "
                "if not, the drop is consistent with promo-expiry behaviour seen in "
                "historical data (typically −10 to −15% in the following 24 h)."
            ),
            timestamp=base_ts + 62.0,
            formatted_time=datetime.fromtimestamp(base_ts + 62.0).strftime("%Y-%m-%d %H:%M:%S"),
            token_count=218,
            message_type="assistant",
            sender=None,
            is_invoker=None,
        ),
        # ── Second user turn ────────────────────────────────────────────────────
        ConversationMessage(
            role="user",
            content="Thanks! Can you also break that down by merchant category?",
            timestamp=base_ts + 120.0,
            formatted_time=datetime.fromtimestamp(base_ts + 120.0).strftime("%Y-%m-%d %H:%M:%S"),
            token_count=15,
            message_type="user",
            sender="bob.tan",
            is_invoker=None,
        ),
        # ── Summarization marker (appears when conversation was condensed) ──────
        ConversationMessage(
            role="assistant",
            content="[Conversation history summarized to reduce context length]",
            timestamp=base_ts + 121.0,
            formatted_time=datetime.fromtimestamp(base_ts + 121.0).strftime("%Y-%m-%d %H:%M:%S"),
            token_count=12,
            message_type="summarization_start",
            sender=None,
            is_invoker=None,
        ),
        # ── Assistant response after summarization ──────────────────────────────
        ConversationMessage(
            role="assistant",
            content=(
                "Breaking down the Apr 15 shortfall by merchant category:\n\n"
                "| Category | Apr 15 orders | 7-day avg | Δ |\n"
                "|---|---|---|---|\n"
                "| Fast food | 28,410 | 31,200 | −8.9% |\n"
                "| Local cuisine | 22,100 | 27,800 | **−20.5%** |\n"
                "| Beverages & cafes | 18,300 | 20,100 | −9.0% |\n"
                "| Healthy / salads | 9,200 | 10,950 | −16.0% |\n"
                "| Other | 6,200 | 6,400 | −3.1% |\n\n"
                "Local cuisine took the biggest hit — this segment had the highest "
                "promo participation rate under the expired campaign (≈ 68% of orders "
                "used the cashback), which explains the outsized decline."
            ),
            timestamp=base_ts + 145.0,
            formatted_time=datetime.fromtimestamp(base_ts + 145.0).strftime("%Y-%m-%d %H:%M:%S"),
            token_count=174,
            message_type="assistant",
            sender=None,
            is_invoker=None,
        ),
    ]

    return ConversationHistoryResponse(
        session_id=session_id,
        messages=messages,
        total_messages=len(messages),
        total_tokens=2840,
        summarization_count=1,
    )


def store_conversation_to_rds(
    conversation: ConversationHistoryResponse,
    user_id: str,
    app_name: str = "Insights Lab",
    agent_type: str = "insights_generation",
) -> str:
    """Persist a ConversationHistoryResponse to the RDS conversation_messages table.

    Creates the adk_sessions row if it doesn't exist, then inserts each message.
    Returns the session_id that was stored.
    """
    from app.storage.connection import SessionLocal
    from app.storage.conversation_service import ConversationService

    db = SessionLocal()
    try:
        ConversationService.ensure_session_exists(
            session_id=conversation.session_id,
            user_id=user_id,
            app_name=app_name,
            agent_type=agent_type,
            db=db,
        )
        db.commit()

        for msg in conversation.messages:
            metadata = None
            if msg.message_type == "slack_thread_context" and msg.is_invoker is not None:
                metadata = {"source": "slack_thread_context", "is_invoker": msg.is_invoker}

            ConversationService.add_message(
                session_id=conversation.session_id,
                role=msg.role,
                content=msg.content,
                timestamp=msg.timestamp,
                user_id=msg.sender or user_id,
                token_count=msg.token_count,
                message_type=msg.message_type,
                metadata_json=metadata,
                update_cumulative_count=False,
                db=db,
            )

        db.commit()
        return conversation.session_id
    finally:
        db.close()


def insert_message_into_conversation(
    slack_url: str,
    content: str,
    position_from_last: int,
    sender: str = "wenzhong.tan",
    role: str = "user",
    message_type: str = "user",
) -> None:
    """Insert a message into an existing stored conversation at a position relative to the end.

    Finds the session by matching the channel ID from the Slack URL against session IDs
    stored with the ``slack-sample-<channel_id>-*`` naming convention.

    Args:
        slack_url: Any Slack URL in the target channel, used to derive the channel ID.
        content: Text content of the new message.
        position_from_last: 1 = last, 2 = second-to-last, etc.
                            The new message is slotted just before that position.
        sender: user_id written to the DB row (defaults to wenzhong.tan).
        role: "user" or "assistant".
        message_type: message_type column value (defaults to "user").
    """
    from app.storage.connection import SessionLocal
    from app.storage.conversation_service import ConversationService
    from app.storage.models import ADKSession
    from app.storage.models import ConversationMessage as ConversationMessageModel

    channel_id, _ = _parse_slack_url(slack_url)

    db = SessionLocal()
    try:
        # Find the session that belongs to this channel
        session = db.query(ADKSession).filter(
            ADKSession.session_id.like(f"%{channel_id}%")
        ).first()
        if not session:
            raise ValueError(f"No stored session found for channel {channel_id}")

        session_id = session.session_id

        # Fetch messages ordered by timestamp
        msgs = (
            db.query(ConversationMessageModel)
            .filter(ConversationMessageModel.session_id == session_id)
            .order_by(ConversationMessageModel.timestamp)
            .all()
        )
        if not msgs:
            raise ValueError(f"Session {session_id} has no messages")

        n = len(msgs)
        # position_from_last=1 → insert before last message (index n-1)
        # position_from_last=2 → insert before second-to-last (index n-2)
        insert_before_idx = n - position_from_last
        if insert_before_idx < 0:
            insert_before_idx = 0

        anchor = msgs[insert_before_idx].timestamp
        # Slot timestamp halfway between the preceding message and the anchor
        if insert_before_idx > 0:
            prev_ts = msgs[insert_before_idx - 1].timestamp
            new_ts = (prev_ts + anchor) / 2
        else:
            new_ts = anchor - 1.0

        ConversationService.add_message(
            session_id=session_id,
            role=role,
            content=content,
            timestamp=new_ts,
            user_id=sender,
            message_type=message_type,
            update_cumulative_count=False,
            db=db,
        )
        db.commit()
        print(f"Inserted message into {session_id} at timestamp {new_ts:.6f} (before index {insert_before_idx})")
    finally:
        db.close()


async def fetch_slack_thread_history(thread_ts: str) -> ConversationHistoryResponse | None:
    """Retrieve conversation history for a Slack thread by thread_ts.

    Returns None if the thread has no associated session or no messages.
    """
    session_id = await _get_thread_session(thread_ts)
    if not session_id:
        return None

    messages = ConversationService.get_conversation_messages(session_id)
    if not messages:
        return None

    formatted_messages = [
        ConversationMessage(
            role=msg.role,
            content=msg.content,
            timestamp=msg.timestamp,
            formatted_time=datetime.fromtimestamp(msg.timestamp).strftime("%Y-%m-%d %H:%M:%S"),
            token_count=msg.token_count,
            message_type=msg.message_type,
            sender=msg.user_id,
            is_invoker=(
                bool(v) if (v := (msg.metadata_json or {}).get("is_invoker")) is not None else None
            ) if msg.message_type == "slack_thread_context" else None,
        )
        for msg in messages
    ]

    return ConversationHistoryResponse(
        session_id=session_id,
        messages=formatted_messages,
        total_messages=len(formatted_messages),
    )

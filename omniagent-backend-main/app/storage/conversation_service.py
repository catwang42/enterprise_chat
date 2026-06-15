"""
Conversation Service

Handles storing conversation messages and summaries in PostgreSQL database.
Database-only persistence for LangGraph compatibility.
"""
import asyncio
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Union

from sqlalchemy.orm import Session

from app.agents.config.permissions import should_redact_conversation_messages_for
from app.core.config import app_config, logger
from app.storage.connection import SessionLocal, get_session
from app.storage.models import ADKSession, ConversationSummary
from app.storage.models import ConversationMessage as ConversationMessageModel
from app.utils.chat_encryption_utils import encrypt_for_user

# Legacy file-based storage directory (for migration purposes only)
CONVERSATION_STORAGE_DIR = Path("./conversation_storage")


class ConversationMessage:
    """Simple message structure for conversation history"""
    def __init__(self, role: str, content: str, timestamp: float, token_count: int = None,
                 message_type: str = None, metadata_json: dict = None, model_id: str = None,
                 user_id: str | None = None):
        self.role = role  # "user" or "assistant"
        self.content = content
        self.timestamp = timestamp
        self.token_count = token_count  # Token count for this message
        self.message_type = message_type  # Special message types (summarization_start, etc.)
        self.metadata_json = metadata_json  # Structured metadata for special messages
        self.model_id = model_id  # Model endpoint used to generate this message
        self.user_id = user_id  # Speaker / account id when stored (e.g. Slack display name)


class ConversationService:
    """Service for managing conversation summaries and session metadata"""

    @staticmethod
    def add_message(
        session_id: str,
        role: str,
        content: Union[str, list, dict],
        timestamp: float = None,
        user_id: str = "unknown",
        token_count: int = None,
        db: Session = None,
        model_name: str = None,
        system_prompt: str = None,
        tools: list = None,
        message_type: str = None,
        metadata_json: dict = None,
        update_cumulative_count: bool = True,
        encryption_enabled: bool = False,
        model_id: str = None,
        api_token_usage: dict = None,
        system_tokens: int = None,
        tools_tokens: int = None,
    ) -> int:
        """
        Add a message to the conversation history in PostgreSQL database.

        Args:
            session_id: Session identifier
            role: Message role (user/assistant/system)
            content: Message content (str, list, or dict)
            timestamp: Message timestamp (Unix time)
            user_id: User identifier
            token_count: Pre-calculated token count (optional, will calculate if None)
            db: Database session (optional, will create if None)
            model_name: Model name for accurate token counting (optional, defaults to gpt-4o)
            system_prompt: System prompt sent with this request (optional, for accurate counting)
            tools: Tool definitions sent with this request (optional, for accurate counting)
            message_type: Message type for special events (optional, defaults to role)
            metadata_json: Structured metadata for special message types (optional)
            update_cumulative_count: Whether to update session cumulative token count (default True)
            encryption_enabled: Whether to encrypt the message (default False)
            model_id: Model endpoint identifier used to generate this message (optional)
            api_token_usage: API-reported usage dict (keys include 'output_tokens'). When
                provided and token_count is None, output_tokens is used as token_count so
                the cumulative count reflects actual billed output instead of an estimate.

        Returns:
            int: Token count for the stored message (including system_prompt and tools)
        """
        if timestamp is None:
            import time
            timestamp = time.time()

        # Default message_type to role if not specified (backward compatibility)
        if message_type is None:
            message_type = role

        # Convert multimodal content to JSON string for storage
        if isinstance(content, (list, dict)):
            content_str = json.dumps(content)
        else:
            content_str = content

        # When the API reports usage, use actual output_tokens as the per-row token_count
        # so the cumulative count reflects real billing rather than an estimated content length.
        # Ignore 0/None — falsy values aren't meaningful data and should fall through to estimation
        # (e.g. tool-call-only turns, or providers that strip usage from the response).
        if api_token_usage and token_count is None:
            output_tokens = api_token_usage.get("output_tokens")
            if output_tokens:
                token_count = output_tokens

        if token_count is None:
            try:
                from langchain_core.messages import (
                    AIMessage,
                    HumanMessage,
                    SystemMessage,
                )

                from app.utils.token_counter import TokenCounter

                # Create appropriate message type for token counting
                if role == "user":
                    msg = HumanMessage(content=content_str)
                elif role == "assistant":
                    msg = AIMessage(content=content_str)
                else:
                    msg = SystemMessage(content=content_str)

                # Use provided model name or default
                counting_model = model_name or "gpt-4o"

                # Count tokens for JUST the message content (not system_prompt/tools)
                # System prompt and tools are counted once per API request, not per message
                token_count = TokenCounter.count_tokens_for_model(
                    messages=[msg],
                    model_name=counting_model,
                    tools=None,  # Don't include in per-message count
                    system_prompt=None  # Don't include in per-message count
                )
                logger.debug(f"Calculated token count for {role} message: {token_count} (content only)")
            except Exception as e:
                logger.warning(f"Failed to calculate token count: {e}, storing None")
                token_count = None

        # Store in PostgreSQL database only
        manage_db_lifecycle = db is None
        try:
            if manage_db_lifecycle:
                session_generator = get_session()
                db = next(session_generator)

            if encryption_enabled:
                from app.utils.conversation_utils import process_private_message
                content_str = process_private_message(user_id, content_str)

            try:
                db_message = ConversationMessageModel(
                    session_id=session_id,
                    user_id=user_id,
                    role=role,
                    content=content_str,
                    timestamp=timestamp,
                    token_count=token_count,
                    message_type=message_type,
                    metadata_json=metadata_json,
                    model_id=model_id,
                )
                db.add(db_message)

                # Update session fields BEFORE commit (atomic transaction). One ADKSession
                # lookup covers both cumulative_token_count and the latest API-reported
                # input/output tokens used by the context panel on page reload.
                if update_cumulative_count:
                    try:
                        from app.storage.models import ADKSession
                        session = db.query(ADKSession).filter(ADKSession.session_id == session_id).first()
                        if session:
                            if token_count and token_count > 0:
                                if session.cumulative_token_count is None:
                                    session.cumulative_token_count = 0
                                session.cumulative_token_count += token_count
                                logger.debug(f"Updated cumulative token count for session {session_id}: +{token_count} -> {session.cumulative_token_count}")
                            if api_token_usage:
                                input_t = api_token_usage.get("input_tokens")
                                output_t = api_token_usage.get("output_tokens")
                                if input_t:
                                    session.latest_actual_input_tokens = input_t
                                if output_t:
                                    session.latest_actual_output_tokens = output_t
                            if system_tokens is not None:
                                session.latest_system_tokens = system_tokens
                            if tools_tokens is not None:
                                session.latest_tools_tokens = tools_tokens
                    except Exception as e:
                        logger.warning(f"Failed to update session token fields for {session_id}: {e}")
                        # Non-fatal - message will still be stored

                # Single commit for both message and cumulative count update
                db.commit()
                logger.debug(f"Added {role} message to PostgreSQL for session {session_id} (tokens: {token_count})")

                # Return just the token count
                return token_count if token_count is not None else 0
            except Exception:
                db.rollback()
                raise
            finally:
                if manage_db_lifecycle:
                    try:
                        next(session_generator)
                    except StopIteration:
                        pass
        except asyncio.CancelledError:
            # 🔍 LOGGING: Track cancellations during database operations
            import traceback
            logger.error("=" * 80)
            logger.error(f"🚨 DATABASE OPERATION CANCELLATION: Message storage was cancelled for session {session_id}")
            logger.error("🚨 This could indicate client disconnect during database write")
            logger.error("🚨 Stack trace at cancellation:")
            logger.error(traceback.format_exc())
            logger.error("=" * 80)
            raise  # Re-raise to maintain cancellation behavior
        except Exception as e:
            logger.error(f"Failed to store message in PostgreSQL: {e}")
            raise

    @staticmethod
    def update_latest_user_message(
        session_id: str,
        new_content: str,
        *,
        encryption_enabled: bool = False,
        model_name: str | None = None,
    ) -> float | None:
        """Replace content of the most recent role='user' message; return its timestamp.

        Recomputes ``token_count`` for ``new_content`` so the row stays consistent with
        stored text (Slack thread-context cleanup replaces an injected prompt with the
        bare question). Does not change ``cumulative_token_count`` (still reflects the
        original turn charged to the session).

        When ``encryption_enabled`` is true, ``new_content`` is passed through the same
        ``process_private_message`` path as :meth:`add_message`.
        """
        try:
            session_generator = get_session()
            db = next(session_generator)
            try:
                msg = (
                    db.query(ConversationMessageModel)
                    .filter(
                        ConversationMessageModel.session_id == session_id,
                        ConversationMessageModel.role == "user",
                    )
                    .order_by(
                        ConversationMessageModel.timestamp.desc(),
                        ConversationMessageModel.id.desc(),
                    )
                    .first()
                )
                if msg is None:
                    return None
                counting_model = model_name or msg.model_id or "gpt-4o"
                new_token_count: int | None = None
                try:
                    from langchain_core.messages import HumanMessage

                    from app.utils.token_counter import TokenCounter

                    new_token_count = TokenCounter.count_tokens_for_model(
                        messages=[HumanMessage(content=new_content)],
                        model_name=counting_model,
                        tools=None,
                        system_prompt=None,
                    )
                except Exception as e:
                    logger.warning(
                        "Failed to recount tokens when updating user message for %s: %s",
                        session_id,
                        e,
                    )

                content_to_store = new_content
                if encryption_enabled:
                    from app.utils.conversation_utils import process_private_message

                    content_to_store = process_private_message(msg.user_id, new_content)

                msg.content = content_to_store
                if new_token_count is not None:
                    msg.token_count = new_token_count
                db.commit()
                return msg.timestamp
            except Exception:
                db.rollback()
                raise
            finally:
                try:
                    next(session_generator)
                except StopIteration:
                    pass
        except Exception as e:
            logger.warning("Failed to update latest user message for %s: %s", session_id, e)
            return None

    @staticmethod
    def restructure_slack_thread_context(
        session_id: str,
        clean_question: str,
        context_items: list[tuple[str, str, str]],
        *,
        encryption_enabled: bool = False,
        model_name: str | None = None,
        invoker_slack_user_id: str = "",
    ) -> None:
        """Replace the latest user turn with ``clean_question`` and append thread-context rows.

        ``context_items`` is a list of ``(slack_user_id, display_name, text)`` triples in thread
        order. Each row is stored with ``message_type="slack_thread_context"`` and
        ``metadata_json={"source": "slack_thread_context", "is_invoker": bool}``.
        ``is_invoker`` is ``True`` when the row's ``slack_user_id`` matches
        ``invoker_slack_user_id`` (the user who @-mentioned the bot); all other rows get ``False``.
        When ``invoker_slack_user_id`` is empty every row gets ``False``.

        Single transaction: avoids a committed user-message rewrite without the context rows
        if a later insert fails. Does not bump ``cumulative_token_count`` for context rows
        (tokens were charged on the original injected user message).
        """
        if not context_items:
            return
        if not invoker_slack_user_id:
            logger.warning(
                "restructure_slack_thread_context called with non-empty context_items "
                "but empty invoker_slack_user_id for session %s — all rows will have is_invoker=False",
                session_id,
            )
        session_generator = get_session()
        db = next(session_generator)
        try:
            msg = (
                db.query(ConversationMessageModel)
                .filter(
                    ConversationMessageModel.session_id == session_id,
                    ConversationMessageModel.role == "user",
                )
                .order_by(
                    ConversationMessageModel.timestamp.desc(),
                    ConversationMessageModel.id.desc(),
                )
                .first()
            )
            if msg is None:
                return
            counting_model = model_name or msg.model_id or "gpt-4o"
            from langchain_core.messages import HumanMessage

            from app.utils.token_counter import TokenCounter

            new_token_count: int | None = None
            try:
                new_token_count = TokenCounter.count_tokens_for_model(
                    messages=[HumanMessage(content=clean_question)],
                    model_name=counting_model,
                    tools=None,
                    system_prompt=None,
                )
            except Exception as e:
                logger.warning(
                    "Failed to recount tokens when restructuring user message for %s: %s",
                    session_id,
                    e,
                )

            content_to_store = clean_question
            if encryption_enabled:
                from app.utils.conversation_utils import process_private_message

                content_to_store = process_private_message(msg.user_id, clean_question)

            msg.content = content_to_store
            if new_token_count is not None:
                msg.token_count = new_token_count

            user_msg_ts = msg.timestamp
            n = len(context_items)
            for i, (uid, speaker, text) in enumerate(context_items):
                content_str = f"{speaker}: {text}"
                token_count: int | None = None
                try:
                    token_count = TokenCounter.count_tokens_for_model(
                        messages=[HumanMessage(content=content_str)],
                        model_name=counting_model,
                        tools=None,
                        system_prompt=None,
                    )
                except Exception as e:
                    logger.warning(
                        "Failed to calculate token count for slack thread context row: %s",
                        e,
                    )
                is_invoker = bool(invoker_slack_user_id) and uid == invoker_slack_user_id
                db.add(
                    ConversationMessageModel(
                        session_id=session_id,
                        user_id=speaker,
                        role="user",
                        content=content_str,
                        timestamp=user_msg_ts - (n - i) * 0.01,
                        token_count=token_count,
                        message_type="slack_thread_context",
                        metadata_json={"source": "slack_thread_context", "is_invoker": is_invoker},
                        model_id=None,
                    )
                )
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            try:
                next(session_generator)
            except StopIteration:
                pass

    @staticmethod
    def adjust_cumulative_token_count(session_id: str, adjustment: int) -> None:
        """Adjust cumulative_token_count by a delta (positive or negative).

        Ensures count never goes below 0.
        """
        try:
            session_generator = get_session()
            db = next(session_generator)
            try:
                session = db.query(ADKSession).filter(ADKSession.session_id == session_id).first()
                if session:
                    if session.cumulative_token_count is None:
                        session.cumulative_token_count = 0
                    session.cumulative_token_count = max(0, session.cumulative_token_count + adjustment)
                    db.commit()
                    logger.debug(f"Adjusted cumulative token count for session {session_id}: {adjustment:+d} -> {session.cumulative_token_count}")
            except Exception:
                db.rollback()
                raise
            finally:
                try:
                    next(session_generator)
                except StopIteration:
                    pass
        except Exception as e:
            logger.warning(f"Failed to adjust cumulative token count for session {session_id}: {e}")

    @staticmethod
    def get_conversation_messages(session_id: str) -> list[ConversationMessage]:
        """Get all messages for a session from PostgreSQL database"""
        try:
            from app.utils.conversation_utils import try_decrypt_content

            session_generator = get_session()
            db = next(session_generator)
            try:
                db_messages = db.query(ConversationMessageModel).filter(
                    ConversationMessageModel.session_id == session_id
                ).order_by(ConversationMessageModel.timestamp).all()

                messages = []
                for db_msg in db_messages:
                    content = try_decrypt_content(
                        db_msg.content,
                        db_msg.user_id,
                        context=f"session {session_id}"
                    )

                    messages.append(ConversationMessage(
                        role=db_msg.role,
                        content=content,
                        timestamp=db_msg.timestamp,
                        token_count=db_msg.token_count,
                        message_type=getattr(db_msg, "message_type", None),
                        metadata_json=getattr(db_msg, "metadata_json", None),
                        model_id=getattr(db_msg, "model_id", None),
                        user_id=getattr(db_msg, "user_id", None),
                    ))
                logger.debug(f"Retrieved {len(messages)} messages from PostgreSQL for session {session_id}")
                return messages
            except Exception:
                db.rollback()
                raise
            finally:
                try:
                    next(session_generator)
                except StopIteration:
                    pass
        except Exception as e:
            logger.error(f"Failed to retrieve messages from PostgreSQL: {e}")
            raise

    @staticmethod
    def get_message_count(session_id: str) -> int:
        """Get the count of messages for a session"""
        try:
            session_generator = get_session()
            db = next(session_generator)
            try:
                count = db.query(ConversationMessageModel).filter(
                    ConversationMessageModel.session_id == session_id
                ).count()
                return count
            finally:
                try:
                    next(session_generator)
                except StopIteration:
                    pass
        except Exception as e:
            logger.error(f"Failed to get message count from PostgreSQL: {e}")
            return 0

    @staticmethod
    def get_cumulative_token_count(session_id: str) -> int:
        """Get cumulative token count for a session (message content only, no system overhead)"""
        try:
            session_generator = get_session()
            db = next(session_generator)
            try:
                from app.storage.models import ADKSession
                session = db.query(ADKSession).filter(ADKSession.session_id == session_id).first()
                if session and session.cumulative_token_count is not None:
                    return session.cumulative_token_count
                return 0
            finally:
                try:
                    next(session_generator)
                except StopIteration:
                    pass
        except Exception as e:
            logger.warning(f"Failed to retrieve cumulative token count for session {session_id}: {e}")
            return 0

    @staticmethod
    def increment_summarization_count(session_id: str, db: Session = None) -> int:
        """
        Increment the summarization count for a session.

        This tracks how many times a conversation has been auto-summarized
        due to approaching context limits.

        Args:
            session_id: The session to increment
            db: Optional database session (will create if not provided)

        Returns:
            The new summarization count, or 0 if increment failed
        """
        manage_db_lifecycle = db is None
        try:
            if manage_db_lifecycle:
                session_generator = get_session()
                db = next(session_generator)

            try:
                from app.storage.models import ADKSession
                session = db.query(ADKSession).filter(ADKSession.session_id == session_id).first()

                if session:
                    if session.summarization_count is None:
                        session.summarization_count = 0
                    session.summarization_count += 1
                    session.updated_at = datetime.utcnow()
                    db.commit()

                    logger.info(f"Incremented summarization count for session {session_id}: {session.summarization_count}")
                    return session.summarization_count
                logger.warning(f"Session {session_id} not found, cannot increment summarization count")
                return 0

            except Exception:
                db.rollback()
                raise
            finally:
                if manage_db_lifecycle:
                    try:
                        next(session_generator)
                    except StopIteration:
                        pass

        except Exception as e:
            logger.error(f"Failed to increment summarization count for session {session_id}: {e}")
            return 0

    @staticmethod
    def get_summarization_count(session_id: str) -> int:
        """
        Get the number of times a conversation has been summarized.

        Args:
            session_id: The session to query

        Returns:
            Number of summarizations, or 0 if not found
        """
        try:
            session_generator = get_session()
            db = next(session_generator)
            try:
                from app.storage.models import ADKSession
                session = db.query(ADKSession).filter(ADKSession.session_id == session_id).first()

                if session and session.summarization_count is not None:
                    return session.summarization_count
                return 0
            finally:
                try:
                    next(session_generator)
                except StopIteration:
                    pass
        except Exception as e:
            logger.warning(f"Failed to retrieve summarization count for session {session_id}: {e}")
            return 0


    @staticmethod
    def calculate_total_context_tokens(
        session_id: str,
        model_name: str = None,
        system_prompt: str = None,
        tools: list = None
    ) -> int:
        """
        Calculate total context tokens including message content + system overhead.

        This gives the accurate token count for an API request:
        - Cumulative message tokens (all conversation messages)
        - System prompt (sent once per request)
        - Tool definitions (sent once per request)

        Args:
            session_id: Session to calculate for
            model_name: Model name for accurate counting
            system_prompt: System prompt sent with requests
            tools: Tool definitions sent with requests

        Returns:
            Total context tokens
        """
        try:
            # Get cumulative message tokens (content only)
            message_tokens = ConversationService.get_cumulative_token_count(session_id)

            # Calculate system overhead tokens (once per request)
            overhead_tokens = 0
            if system_prompt or tools:
                from app.utils.token_counter import TokenCounter
                counting_model = model_name or "gpt-4o"

                # Count system prompt + tools once
                overhead_tokens = TokenCounter.count_tokens_for_model(
                    messages=[],  # No messages, just overhead
                    model_name=counting_model,
                    tools=tools,
                    system_prompt=system_prompt
                )
                logger.debug(f"Calculated overhead tokens for session {session_id}: {overhead_tokens} "
                           f"(system_prompt: {len(system_prompt) if system_prompt else 0} chars, "
                           f"tools: {len(tools) if tools else 0})")

            total = message_tokens + overhead_tokens
            logger.debug(f"Total context tokens for session {session_id}: {total} "
                        f"(messages: {message_tokens}, overhead: {overhead_tokens})")

            return total

        except Exception as e:
            logger.warning(f"Failed to calculate total context tokens for session {session_id}: {e}")
            # Fallback to just message tokens
            return ConversationService.get_cumulative_token_count(session_id)

    @staticmethod
    def migrate_file_conversations_to_db() -> int:
        """Migrate existing file-based conversations to database"""
        migrated_count = 0

        if not CONVERSATION_STORAGE_DIR.exists():
            logger.info("No conversation storage directory found, nothing to migrate")
            return 0

        for session_file in CONVERSATION_STORAGE_DIR.glob("*.json"):
            session_id = session_file.stem

            try:
                # Check if session already exists in database
                session_generator = get_session()
                db = next(session_generator)
                try:
                    existing_count = db.query(ConversationMessageModel).filter(
                        ConversationMessageModel.session_id == session_id
                    ).count()

                    if existing_count > 0:
                        logger.debug(f"Session {session_id} already exists in database, skipping")
                        continue

                    # Load messages from file
                    with open(session_file) as f:
                        message_data = json.load(f)

                    # Migrate each message
                    for msg_dict in message_data:
                        db_message = ConversationMessageModel(
                            session_id=session_id,
                            user_id=msg_dict.get("user_id", "unknown"),
                            role=msg_dict["role"],
                            content=msg_dict["content"],
                            timestamp=msg_dict["timestamp"]
                        )
                        db.add(db_message)
                        migrated_count += 1

                    db.commit()
                    logger.info(f"Migrated {len(message_data)} messages from {session_file}")

                except Exception:
                    db.rollback()
                    raise
                finally:
                    try:
                        next(session_generator)
                    except StopIteration:
                        pass

            except Exception as e:
                logger.error(f"Failed to migrate session {session_id}: {e}")

        logger.info(f"Migration completed: {migrated_count} messages migrated")
        return migrated_count

    @staticmethod
    def clear_conversation_messages(session_id: str) -> None:
        """Clear conversation messages for a session"""
        # Clear from database
        try:
            session_generator = get_session()
            db = next(session_generator)
            try:
                db.query(ConversationMessageModel).filter(
                    ConversationMessageModel.session_id == session_id
                ).delete()
                db.commit()
                logger.debug(f"Cleared conversation messages from PostgreSQL for session {session_id}")
            except Exception:
                db.rollback()
                raise
            finally:
                try:
                    next(session_generator)
                except StopIteration:
                    pass
        except Exception as e:
            logger.error(f"Failed to clear messages from PostgreSQL: {e}")
            raise

    @staticmethod
    def create_or_update_summary(
        session_id: str,
        user_id: str,
        summary: str,
        key_insights: list[str],
        tools_used: list[str],
        message_count: int
    ) -> bool:
        """Create or update conversation summary"""
        try:
            session_generator = get_session()
            db = next(session_generator)
            try:
                # Check if summary already exists (left join from ADKSession to get app_name even if summary doesn't exist)
                result = (
                    db.query(ADKSession.app, ConversationSummary)
                    .select_from(ADKSession)
                    .outerjoin(ConversationSummary, ADKSession.session_id == ConversationSummary.session_id)
                    .filter(ADKSession.session_id == session_id)
                    .first()
                )

                session_agent_type = result[0] if result else None
                existing = result[1] if result else None

                # import here to avoid circular imports
                from app.utils.conversation_utils import process_private_message

                if should_redact_conversation_messages_for(session_agent_type):
                    # Encrypt the summary and key insights if encryption is enabled, otherwise return false because redaction does not keep any of the original content
                    if app_config.feature_use_message_encryption:
                        summary = process_private_message(user_id, summary)
                        key_insights = [process_private_message(user_id, insight) for insight in key_insights]
                    else:
                        return False

                if existing:
                    # Update existing summary
                    existing.summary = summary
                    existing.key_insights = key_insights
                    existing.tools_used = tools_used
                    existing.message_count = message_count
                    existing.updated_at = datetime.utcnow()
                    logger.debug(f"Updated conversation summary for session {session_id}")
                else:
                    # Create new summary
                    new_summary = ConversationSummary(
                        session_id=session_id,
                        user_id=user_id,
                        summary=summary,
                        key_insights=key_insights,
                        tools_used=tools_used,
                        message_count=message_count
                    )
                    db.add(new_summary)
                    logger.debug(f"Created conversation summary for session {session_id}")

                db.commit()
                return True
            except Exception:
                db.rollback()
                raise
            finally:
                try:
                    next(session_generator)
                except StopIteration:
                    pass
        except Exception as e:
            logger.error(f"Failed to create/update summary for session {session_id}: {e}")
            return False

    @staticmethod
    def get_session_summary(session_id: str) -> dict[str, Any] | None:
        """Get conversation summary for a session"""
        try:
            session_generator = get_session()
            db = next(session_generator)
            try:
                result = (
                    db.query(ADKSession.app, ConversationSummary)
                    .select_from(ADKSession)
                    .outerjoin(ConversationSummary, ADKSession.session_id == ConversationSummary.session_id)
                    .filter(ADKSession.session_id == session_id)
                    .first()
                )

                session_agent_type = result[0] if result else None
                summary = result[1] if result else None

                if summary:
                    if should_redact_conversation_messages_for(session_agent_type) and \
                        app_config.feature_use_message_encryption and summary.summary is not None:
                        from app.utils.conversation_utils import try_decrypt_content
                        summary.summary = try_decrypt_content(
                            summary.summary, summary.user_id, context=f"summary for session {session_id}"
                        )

                        for i, insight in enumerate(summary.key_insights):
                            summary.key_insights[i] = try_decrypt_content(
                                insight, summary.user_id, context=f"insight for session {session_id}"
                            )

                    return {
                        "session_id": summary.session_id,
                        "user_id": summary.user_id,
                        "summary": summary.summary,
                        "key_insights": summary.key_insights or [],
                        "tools_used": summary.tools_used or [],
                        "message_count": summary.message_count,
                        "created_at": summary.created_at,
                        "updated_at": summary.updated_at
                    }
                return None
            except Exception:
                db.rollback()
                raise
            finally:
                try:
                    next(session_generator)
                except StopIteration:
                    pass
        except Exception as e:
            logger.error(f"Failed to get summary for session {session_id}: {e}")
            return None

    @staticmethod
    def get_user_session_summaries(user_id: str, limit: int = 50) -> list[dict[str, Any]]:
        """Get recent conversation summaries for a user"""
        try:
            session_generator = get_session()
            db = next(session_generator)
            try:
                results = (
                    db.query(ADKSession.app, ConversationSummary)
                    .select_from(ADKSession)
                    .outerjoin(ConversationSummary, ADKSession.session_id == ConversationSummary.session_id)
                    .filter(ADKSession.user_id == user_id)
                    .limit(limit)
                    .all()
                )

                summaries = []
                for result in results:
                    session_agent_type = result[0]
                    summary = result[1]

                    if should_redact_conversation_messages_for(session_agent_type) and \
                        summary.summary is not None:
                        if app_config.feature_use_message_encryption:
                            from app.utils.conversation_utils import try_decrypt_content
                            summary.summary = try_decrypt_content(
                                summary.summary, summary.user_id, context=f"summary for user {user_id}"
                            )

                            for i, insight in enumerate(summary.key_insights):
                                summary.key_insights[i] = try_decrypt_content(
                                    insight, summary.user_id, context=f"insight for user {user_id}"
                                )
                        else:
                            # Skip non redacted summaries as there will be none
                            continue

                    summaries.append({
                        "session_id": summary.session_id,
                        "user_id": summary.user_id,
                        "summary": summary.summary,
                        "key_insights": summary.key_insights or [],
                        "tools_used": summary.tools_used or [],
                        "message_count": summary.message_count,
                        "created_at": summary.created_at,
                        "updated_at": summary.updated_at
                    })
                return result
            except Exception:
                db.rollback()
                raise
            finally:
                try:
                    next(session_generator)
                except StopIteration:
                    pass
        except Exception as e:
            logger.error(f"Failed to get summaries for user {user_id}: {e}")
            return []

    @staticmethod
    def ensure_session_exists(
        session_id: str,
        user_id: str,
        app_name: str,
        agent_type: str,
        db: Session,
        conversation_title: str | None = None,
        cumulative_token_count: int = 0,
        summarization_count: int = 0,
        parent_session_id: str | None = None,
        metadata_json: dict | None = None,
        *,
        refresh_listing_fields: bool = False,
    ) -> None:
        """
        Ensure a session record exists in adk_sessions table.

        Args:
            session_id: The session identifier
            user_id: The user who owns the session
            app_name: The name of the application/agent
            agent_type: The type of agent
            db: Database session
            conversation_title: Optional title for the session
            cumulative_token_count: Initial token count (for cloning)
            summarization_count: Initial summarization count (for cloning)
            refresh_listing_fields: When True and the row already exists, also refresh
                ``app_name``, ``app``, ``user_id``, and ``metadata_json`` from the
                arguments (avoids a second query for Slack session sync).

        Raises:
            Exception: If database operation fails
        """
        existing = db.query(ADKSession).filter(
            ADKSession.session_id == session_id
        ).first()

        if not existing:
            new_session = ADKSession(
                session_id=session_id,
                user_id=user_id,
                app_name=app_name,
                app=agent_type,
                conversation_title=conversation_title,
                cumulative_token_count=cumulative_token_count,
                summarization_count=summarization_count,
                parent_session_id=parent_session_id,
                metadata_json=metadata_json,
            )
            db.add(new_session)
            logger.debug(f"Created session record for {session_id}")
        else:
            existing.last_update_time = datetime.utcnow()
            existing.updated_at = datetime.utcnow()
            if refresh_listing_fields:
                existing.app_name = app_name
                existing.app = agent_type
                existing.user_id = user_id
                if metadata_json is not None:
                    existing.metadata_json = metadata_json
            logger.debug(f"Updated session record for {session_id}")

    @staticmethod
    def get_session_app(session_id: str) -> str | None:
        """Return ``ADKSession.app`` (tile / agent name) for *session_id*.

        Returns ``None`` when the row is missing, ``app`` is NULL, or ``app`` is blank.
        Does not raise on missing rows.
        """
        db = SessionLocal()
        try:
            row = db.query(ADKSession).filter(ADKSession.session_id == session_id).first()
            if row is None:
                return None
            app_val = getattr(row, "app", None)
            if app_val is None:
                return None
            s = str(app_val).strip()
            return s or None
        except Exception as e:
            logger.warning("get_session_app failed for session_id=%s: %s", session_id, e)
            return None
        finally:
            db.close()

    @staticmethod
    def get_last_user_model_for_agent(user_id: str, agent_type: str) -> str | None:
        """Return the latest assistant ``model_id`` for *user_id* on tile *agent_type*.

        Joins ``conversation_messages`` to ``adk_sessions`` so only messages under sessions
        whose ``app`` matches the tile are considered. Used by Slack to mirror the model
        the user last used on the web for that tile (DB lock overrides still apply later).

        Returns ``None`` when no row matches, ``model_id`` is null/blank, or on any error.
        """
        db = SessionLocal()
        try:
            mid = (
                db.query(ConversationMessageModel.model_id)
                .join(ADKSession, ADKSession.session_id == ConversationMessageModel.session_id)
                .filter(
                    ADKSession.user_id == user_id,
                    ADKSession.app == agent_type,
                    ConversationMessageModel.role == "assistant",
                    ConversationMessageModel.model_id.isnot(None),
                    ConversationMessageModel.model_id != "",
                )
                .order_by(ConversationMessageModel.timestamp.desc())
                .limit(1)
                .scalar()
            )
            if mid is None:
                return None
            s = str(mid).strip()
            return s or None
        except Exception as e:
            logger.warning(
                "get_last_user_model_for_agent failed user_id=%s agent_type=%s: %s",
                user_id,
                agent_type,
                e,
            )
            return None
        finally:
            db.close()

    @staticmethod
    def generate_unique_session_id() -> str:
        """
        Generate a unique session ID.
        
        Returns:
            Unique session ID (UUID v4 string)
        """
        import uuid
        return str(uuid.uuid4())

    @staticmethod
    def clone_shared_conversation(
        source_session_id: str,
        source_user_id: str,
        target_user_id: str,
        source_session_info: dict,
        conversation_title: str | None,
        db: Session
    ) -> tuple[str, int]:
        """
        Clone a conversation into a new session for a different user. If the conversation is redacted while encryption is not enabled, the clone will fail.

        This orchestrates the complete cloning process:
        1. Generate new session ID
        2. Copy checkpoint data (validates source has checkpoints)
        3. Create new session record
        4. Copy all messages, decrypting if encryption is enabled and re-encrypting for the target user
        5. Commit transaction

        Args:
            source_session_id: Session to clone from
            source_user_id: User who owns the source session
            target_user_id: User who will own the cloned session
            source_session_info: Dict with 'app_name' and 'agent_type' from source
            conversation_title: Optional custom title for the cloned session (None to use original)
            db: Database session for transaction management

        Returns:
            Tuple of (new_session_id, message_count)

        Raises:
            ValueError: If source has no checkpoint data (validation error)
            Exception: If any clone operation fails (will trigger cleanup)
        """
        # Check if the source session has encryption enabled
        encryption_enabled = False
        if should_redact_conversation_messages_for(source_session_info["agent_type"]):
            if app_config.feature_use_message_encryption:
                encryption_enabled = True
            else:
                # Skip sharing of redacted conversation session
                raise ValueError("Cannot clone redacted conversation session")

        # Step 1: Generate unique session ID
        new_session_id = ConversationService.generate_unique_session_id()

        try:
            # Step 2: Copy checkpoint if available (optional - recovery will handle missing checkpoints)
            try:
                ConversationService.copy_checkpoint(
                    source_session_id=source_session_id,
                    target_session_id=new_session_id,
                    db=db
                )
                logger.info(f"Checkpoint copied for clone {source_session_id} -> {new_session_id}")
            except ValueError:
                # No checkpoint exists - this is OK, recovery will restore context on first message
                logger.info(f"No checkpoint to copy for {source_session_id}, cloning messages only (recovery will restore context on first message)")

            # Step 3: Create new session
            ConversationService.ensure_session_exists(
                session_id=new_session_id,
                user_id=target_user_id,
                app_name=source_session_info["app_name"],
                agent_type=source_session_info["agent_type"],
                db=db,
                conversation_title=conversation_title,
                cumulative_token_count=source_session_info.get("cumulative_token_count", 0),
                summarization_count=source_session_info.get("summarization_count", 0)
            )

            # Step 4: Copy messages
            message_count = ConversationService.bulk_copy_messages(
                source_session_id=source_session_id,
                target_session_id=new_session_id,
                target_user_id=target_user_id,
                db=db,
                encryption_enabled=encryption_enabled
            )

            # Step 5: Commit transaction
            db.commit()
            logger.info(f"Successfully cloned {source_session_id} -> {new_session_id}")

            return new_session_id, message_count

        except Exception as e:
            # Operational error - rollback and cleanup
            db.rollback()
            logger.error(f"Clone failed, cleaning up {new_session_id}, exception: {e}")

            try:
                ConversationService.cleanup_failed_clone_session(new_session_id, db)
                db.commit()
            except Exception as cleanup_error:
                logger.error(f"Cleanup failed: {cleanup_error}", exc_info=True)
                db.rollback()

            # Re-raise original error
            raise

    @staticmethod
    def copy_checkpoint(
        source_session_id: str,
        target_session_id: str,
        db: Session
    ) -> None:
        """
        Copy LangGraph checkpoint from source to target session.
        
        Validates source has checkpoints and copies all three tables:
        - checkpoints
        - checkpoint_blobs  
        - checkpoint_writes
        
        Args:
            source_session_id: Source session to copy from
            target_session_id: Target session to copy to
            db: Database session to use (enables transaction management)
            
        Raises:
            ValueError: If source has no checkpoint data
            Exception: If copy fails (duplicate keys, database errors)
        """
        from sqlalchemy import text

        # VALIDATION: Ensure source has checkpoint data
        checkpoint_count = db.execute(text("""
            SELECT COUNT(*) FROM checkpoints WHERE thread_id = :thread_id
        """), {"thread_id": source_session_id}).scalar()

        if checkpoint_count == 0:
            raise ValueError(
                f"Cannot clone session {source_session_id}: No checkpoint data exists. "
                f"The chat may be too new or never had agent responses."
            )

        logger.info(f"Copying {checkpoint_count} checkpoints from {source_session_id}")

        # Copy all three checkpoint tables (removed ON CONFLICT)
        db.execute(text("""
            INSERT INTO checkpoints 
                (thread_id, checkpoint_ns, checkpoint_id, parent_checkpoint_id, checkpoint_data, metadata)
            SELECT 
                :new_thread_id, checkpoint_ns, checkpoint_id, parent_checkpoint_id, checkpoint_data, metadata
            FROM checkpoints
            WHERE thread_id = :source_thread_id
        """), {"new_thread_id": target_session_id, "source_thread_id": source_session_id})

        db.execute(text("""
            INSERT INTO checkpoint_blobs 
                (thread_id, checkpoint_ns, channel, version, type, blob)
            SELECT 
                :new_thread_id, checkpoint_ns, channel, version, type, blob
            FROM checkpoint_blobs
            WHERE thread_id = :source_thread_id
        """), {"new_thread_id": target_session_id, "source_thread_id": source_session_id})

        db.execute(text("""
            INSERT INTO checkpoint_writes 
                (thread_id, checkpoint_ns, checkpoint_id, task_id, idx, channel, type, blob, task_path)
            SELECT 
                :new_thread_id, checkpoint_ns, checkpoint_id, task_id, idx, channel, type, blob, task_path
            FROM checkpoint_writes
            WHERE thread_id = :source_thread_id
        """), {"new_thread_id": target_session_id, "source_thread_id": source_session_id})

        # Verify copy
        blob_count = db.execute(text("""
            SELECT COUNT(*) FROM checkpoint_blobs WHERE thread_id = :thread_id
        """), {"thread_id": target_session_id}).scalar()

        logger.info(f"Checkpoint copied: {source_session_id} -> {target_session_id} ({checkpoint_count} checkpoints, {blob_count} blobs)")

    @staticmethod
    def bulk_copy_messages(
        source_session_id: str,
        target_session_id: str,
        target_user_id: str,
        db: Session,
        encryption_enabled: bool
    ) -> int:
        """
        Bulk copy messages from source to target session.
        
        Args:
            source_session_id: Source session
            target_session_id: Target session  
            target_user_id: New owner user ID
            db: Database session to use
            
        Returns:
            Number of messages copied
        """
        messages = ConversationService.get_conversation_messages(source_session_id)

        if not messages:
            logger.warning(f"Cloning conversation {source_session_id} with no messages")
            return 0

        if encryption_enabled:
            # Re-encrypt messages for the target user
            # Note: messages are already decrypted by get_conversation_messages()
            for msg in messages:
                nonce_b64, ciphertext_b64 = encrypt_for_user(target_user_id, msg.content)
                msg.content = json.dumps({"nonce": nonce_b64, "ciphertext": ciphertext_b64})

        # Bulk insert
        bulk_messages = [
            ConversationMessageModel(
                session_id=target_session_id,
                user_id=target_user_id,
                role=msg.role,
                content=msg.content,
                timestamp=msg.timestamp,
                token_count=msg.token_count,
                model_id=msg.model_id,
            )
            for msg in messages
        ]

        db.bulk_save_objects(bulk_messages)

        message_count = len(bulk_messages)
        logger.info(f"Bulk copied {message_count} messages: {source_session_id} -> {target_session_id}")

        return message_count

    @staticmethod
    def cleanup_failed_clone_session(session_id: str, db: Session) -> None:
        """
        Clean up a failed clone by deleting ALL related data.
        
        Deletes from: checkpoints, checkpoint_blobs, checkpoint_writes,
        conversation_files, conversation_summaries, conversation_messages, adk_sessions
        
        Args:
            session_id: Session to clean up
            db: Database session to use
            
        Raises:
            Exception: If cleanup fails
        """
        from sqlalchemy import text

        # Define cleanup operations (order matters: children before parents)
        checkpoint_tables = [
            ("checkpoint_writes", "thread_id"),
            ("checkpoint_blobs", "thread_id"),
            ("checkpoints", "thread_id"),
        ]

        session_tables = [
            ("conversation_files", "session_id"),
        ]

        # Delete from checkpoint tables
        deleted = {}
        for table, id_col in checkpoint_tables + session_tables:
            # Note: table and id_col are hardcoded constants above, not user input
            # This is safe from SQL injection
            count = db.execute(
                text(f"DELETE FROM {table} WHERE {id_col} = :id"),
                {"id": session_id}
            ).rowcount
            deleted[table] = count

        # Delete using ORM for models we have
        # ConversationMessageModel is imported at module level (line 16)
        deleted["summaries"] = db.query(ConversationSummary).filter(
            ConversationSummary.session_id == session_id
        ).delete()

        deleted["messages"] = db.query(ConversationMessageModel).filter(
            ConversationMessageModel.session_id == session_id
        ).delete()

        deleted["session"] = db.query(ADKSession).filter(
            ADKSession.session_id == session_id
        ).delete()

        logger.info(f"Cleaned up {session_id}: {deleted}")


def extract_insights_from_response(response_text: str, tools_used: list[str]) -> list[str]:
    """Extract key insights from agent response"""
    insights = []

    # Simple keyword-based insight extraction
    if "visualization" in response_text.lower() or any("visualization" in tool for tool in tools_used):
        insights.append("Data visualization generated")

    if "query" in response_text.lower() or any("query" in tool for tool in tools_used):
        insights.append("Database query executed")

    if "metric" in response_text.lower() or any("metric" in tool for tool in tools_used):
        insights.append("Metrics analysis performed")

    if "table" in response_text.lower() or any("table" in tool for tool in tools_used):
        insights.append("Data exploration conducted")

    # Look for numerical findings
    import re
    numbers = re.findall(r"\d+(?:,\d{3})*(?:\.\d+)?", response_text)
    if numbers:
        insights.append(f"Numerical analysis with {len(numbers)} data points")

    return insights


def create_conversation_summary(messages: list[str], tools_used: list[str]) -> str:
    """Create a brief summary of the conversation"""
    if not messages:
        return "Empty conversation"

    # Simple summary generation based on content
    summary_parts = []

    if tools_used:
        summary_parts.append(f"Used {len(set(tools_used))} analytics tools")

    # Count question patterns
    questions = sum(1 for msg in messages if "?" in msg)
    if questions > 0:
        summary_parts.append(f"Addressed {questions} questions")

    # Look for common analytics terms
    analytics_terms = ["data", "query", "analysis", "metric", "visualization", "report"]
    term_mentions = sum(1 for msg in messages for term in analytics_terms if term.lower() in msg.lower())

    if term_mentions > 5:
        summary_parts.append("In-depth analytics discussion")
    elif term_mentions > 0:
        summary_parts.append("Basic analytics query")

    if not summary_parts:
        summary_parts.append("General conversation")

    return "; ".join(summary_parts)

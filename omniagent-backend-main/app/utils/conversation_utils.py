"""
Conversation utilities for managing conversation state and persistence.
"""
import json
from typing import Any
import uuid

# Import LangChain utilities for enhanced message processing
from langchain_core.messages import AIMessage
from langchain_core.messages.utils import filter_messages


from app.utils.chat_encryption_utils import encrypt_for_user, decrypt_for_user
from app.utils.redaction_utils import redact_content
from app.agents.config.permissions import should_redact_conversation_messages_for
from app.core.config import logger  # Use custom logger from app config
from app.storage.conversation_service import ConversationService
from app.utils.content_utils import extract_text_for_storage
from app.core.config import app_config, logger


def process_private_message(user_id: str, content: str) -> str:
    """
    Process private message by encrypting or redaction based on configuration.

    Args:
        user_id: User ID for encryption
        content: Message content to process

    Returns:
        Processed message content
    """
    if app_config.feature_use_message_encryption:
        # Use encryption (new mode)
        nonce_b64, ciphertext_b64 = encrypt_for_user(user_id, content)
        content = json.dumps({"nonce": nonce_b64, "ciphertext": ciphertext_b64})
    else:
        # Use redaction (legacy mode)
        content = redact_content(content)
    return content


def try_decrypt_content(content: str, user_id: str, context: str = "") -> str:
    """
    Attempt to decrypt content if it's in encrypted format.

    This function handles the common pattern of:
    1. Checking if content is valid JSON
    2. Checking if the JSON has the encrypted format (nonce + ciphertext)
    3. Attempting decryption if encrypted

    Args:
        content: The content to potentially decrypt
        user_id: User ID for key derivation
        context: Optional context string for error logging (e.g., "session xyz")

    Returns:
        str: Decrypted content if successful, original otherwise
    """
    # Try to parse as JSON
    try:
        parsed_content = json.loads(content)
    except json.JSONDecodeError:
        # Not JSON - content is plaintext, use as-is
        return content

    # Check if it's in encrypted format
    if not (isinstance(parsed_content, dict) and "nonce" in parsed_content and "ciphertext" in parsed_content):
        # JSON but not encrypted format - use original content
        return content

    # Encrypted content - attempt decryption
    context_str = f" ({context})" if context else ""
    try:
        nonce_b64 = parsed_content["nonce"]
        ciphertext_b64 = parsed_content["ciphertext"]
        decrypted = decrypt_for_user(user_id, nonce_b64, ciphertext_b64)
        logger.debug(f"Decrypted message for user {user_id}{context_str}")
        return decrypted
    except Exception as decrypt_error:
        # Decryption failed - log error and return original to avoid data loss
        logger.error(
            f"Decryption failed for user {user_id}{context_str}: "
            f"{type(decrypt_error).__name__}: {decrypt_error}"
        )
        return content


def filter_messages_by_type(messages: list, include_types: list = None, exclude_types: list = None) -> list:
    """
    Filter messages by type using LangChain's built-in filter_messages utility.

    Args:
        messages: List of LangChain message objects
        include_types: List of message types to include (e.g., ['human', 'ai'])
        exclude_types: List of message types to exclude (e.g., ['system'])

    Returns:
        Filtered list of messages
    """
    if not messages:
        return messages

    try:
        # Use LangChain's built-in filter_messages for type-based filtering
        if include_types:
            filtered = filter_messages(messages, include_types=include_types)
        elif exclude_types:
            filtered = filter_messages(messages, exclude_types=exclude_types)
        else:
            # No filtering criteria provided, return original
            filtered = messages

        logger.debug(f"Filtered messages: {len(messages)} -> {len(filtered)} (include: {include_types}, exclude: {exclude_types})")
        return filtered

    except Exception as e:
        logger.warning(f"LangChain filter_messages failed: {e}, falling back to original messages")
        return messages


def get_or_create_thread_id(session_id: str) -> str:
    """Get or create a thread ID for LangGraph persistence.

    If session_id is provided and valid, use it as thread_id.
    Otherwise, create a new UUID for the thread.
    """
    if session_id and session_id.strip():
        return session_id
    return str(uuid.uuid4())


# Pattern-based extraction function removed - replaced with robust immediate storage approach


def validate_and_clean_message_history(messages: list) -> tuple[list, bool]:
    """
    Validate and clean message history to ensure tool calls have corresponding tool results.
    This prevents Claude/Bedrock validation errors about missing tool_result blocks.

    Handles LangChain message types:
    - AIMessage with tool_calls
    - ToolMessage with tool_call_id
    - HumanMessage (user messages)

    Uses LangChain built-ins for enhanced message processing.
    
    Returns:
        tuple: (cleaned_messages, had_orphaned_tool_calls)
            - cleaned_messages: List of cleaned messages
            - had_orphaned_tool_calls: True if any orphaned tool calls were found and removed
    """
    if not messages:
        return messages

    # Step 1: Use LangChain's filter_messages for basic preprocessing
    # Filter out any invalid or unsupported message types
    try:
        # First, ensure we only have valid message types (human, ai, tool, system)
        preprocessed_messages = filter_messages_by_type(
            messages,
            include_types=["human", "ai", "tool", "system"]
        )

        # Step 1.5: Use merge_message_runs to combine consecutive messages of same type
        try:
            from langchain_core.messages.utils import merge_message_runs
            merged_messages = merge_message_runs(preprocessed_messages)
            preprocessed_messages = merged_messages
        except Exception as merge_error:
            logger.debug(f"Message merging failed: {merge_error}, continuing without merging")

    except Exception as e:
        logger.warning(f"LangChain preprocessing failed: {e}, using original messages")
        preprocessed_messages = messages

    # Step 2: Proceed with custom tool call validation logic
    cleaned_messages = []
    pending_tool_calls = {}

    for i, message in enumerate(preprocessed_messages):
        message_type = type(message).__name__

        # Handle AI messages with tool calls
        if message_type == "AIMessage" and hasattr(message, "tool_calls") and message.tool_calls:
            # This is an AI message with tool calls
            tool_call_ids = []
            for tool_call in message.tool_calls:
                tool_id = tool_call.get("id") if isinstance(tool_call, dict) else getattr(tool_call, "id", None)
                if tool_id:
                    tool_call_ids.append(tool_id)
                    pending_tool_calls[tool_id] = tool_call

            cleaned_messages.append(message)

        # Handle tool result messages
        elif message_type == "ToolMessage":
            tool_call_id = getattr(message, "tool_call_id", None)
            if tool_call_id and tool_call_id in pending_tool_calls:
                # We have a matching tool call, include this result
                cleaned_messages.append(message)
                del pending_tool_calls[tool_call_id]
            else:
                # Keep tool results even if they seem orphaned to prevent tool repetition
                cleaned_messages.append(message)

        # Handle regular messages (HumanMessage, etc.)
        else:
            cleaned_messages.append(message)

    # If there are pending tool calls without results, handle them intelligently
    if pending_tool_calls:
        logger.info(f"Found {len(pending_tool_calls)} tool calls without results, preserving context")
        had_orphaned_tool_calls = True  # Track that we found orphaned tool calls

        # Create final list with intelligent tool call handling
        final_messages = []
        for message in cleaned_messages:
            message_type = type(message).__name__

            if message_type == "AIMessage" and hasattr(message, "tool_calls") and message.tool_calls:
                # Check if this message has any pending tool calls
                pending_tool_names = []
                completed_tool_calls = []

                for tool_call in message.tool_calls:
                    tool_id = tool_call.get("id") if isinstance(tool_call, dict) else getattr(tool_call, "id", None)
                    tool_name = tool_call.get("name") if isinstance(tool_call, dict) else getattr(tool_call, "name", "unknown")

                    if tool_id and tool_id in pending_tool_calls:
                        pending_tool_names.append(tool_name)
                    else:
                        completed_tool_calls.append(tool_call)

                if pending_tool_names:
                    # CRITICAL: When removing orphaned tool calls, we need to handle the case
                    # where an AIMessage has ONLY tool calls and no text content
                    
                    # If there are completed tool calls OR the message has text content, preserve it
                    # Otherwise, skip this message entirely (empty AI message is invalid)
                    has_text_content = message.content and str(message.content).strip()
                    
                    if completed_tool_calls or has_text_content:
                        # Copy additional_kwargs but remove any tool_calls information
                        cleaned_kwargs = dict(getattr(message, "additional_kwargs", {}))
                        # Remove any tool call related fields that might be in additional_kwargs
                        if 'tool_calls' in cleaned_kwargs:
                            del cleaned_kwargs['tool_calls']
                        if 'function_call' in cleaned_kwargs:
                            del cleaned_kwargs['function_call']
                        
                        # Copy response_metadata but clean tool call information
                        cleaned_response_metadata = dict(getattr(message, "response_metadata", {}))
                        if 'tool_calls' in cleaned_response_metadata:
                            del cleaned_response_metadata['tool_calls']
                        
                        # Create message with all original attributes but only completed tool calls
                        preserved_message = AIMessage(
                            content=message.content if has_text_content else "",
                            tool_calls=completed_tool_calls,  # Only include completed tool calls (may be empty)
                            # Copy cleaned attributes
                            id=getattr(message, "id", None),
                            name=getattr(message, "name", None),
                            additional_kwargs=cleaned_kwargs,
                            response_metadata=cleaned_response_metadata,
                            usage_metadata=getattr(message, "usage_metadata", None),
                        )
                        final_messages.append(preserved_message)
                    else:
                        # AIMessage with ONLY orphaned tool calls (no content, no completed calls) - skip it entirely
                        logger.warning(f"⚠️ Removing entire AIMessage with only orphaned tool calls: {pending_tool_names}")
                else:
                    # No pending tool calls, keep message as-is
                    final_messages.append(message)
            else:
                # Keep all non-tool-call messages
                final_messages.append(message)

        logger.info(f"Message cleaning preserved context: {len(messages)} -> {len(final_messages)} messages")
        return final_messages, had_orphaned_tool_calls

    return cleaned_messages, False  # No orphaned tool calls found


async def initialize_conversation_session(
    request: Any, # ADKAgentChatRequest
    thread_id: str
) -> None:
    """Initialize conversation session for frontend compatibility."""
    from app.storage.connection import get_session

    app_name = getattr(request, "agent_type", None)

    # Get database session
    session_generator = get_session()
    db = next(session_generator)
    try:
        ConversationService.ensure_session_exists(
            session_id=thread_id,
            user_id=getattr(request, "user_id", None),
            app_name=app_name,
            agent_type=getattr(request, "agent_type", None),
            db=db,
            parent_session_id=getattr(request, "parent_session_id", None),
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


async def _attach_token_counts_to_messages(messages: list, thread_id: str) -> list:
    """
    Load stored token counts from database and attach to messages.

    Args:
        messages: List of LangChain messages from checkpointer
        thread_id: Session ID to load token counts for

    Returns:
        Messages with token_count attached in additional_kwargs
    """
    from app.storage.connection import get_session
    from app.storage.models import ConversationMessage as ConversationMessageModel

    try:
        # Load all token counts for this session
        session_generator = get_session()
        db = next(session_generator)
        try:
            db_messages = db.query(ConversationMessageModel).filter(
                ConversationMessageModel.session_id == thread_id
            ).order_by(ConversationMessageModel.timestamp).all()

            # Create mapping of content -> token_count
            token_count_map = {}
            for db_msg in db_messages:
                if db_msg.token_count is not None:
                    # Use content as key (not perfect but workable)
                    content_key = str(db_msg.content)[:100]  # First 100 chars as key
                    token_count_map[content_key] = db_msg.token_count

            logger.debug(f"Loaded {len(token_count_map)} token counts from database for session {thread_id}")

            # Attach token counts to messages
            attached_count = 0
            for msg in messages:
                content_key = str(msg.content)[:100] if hasattr(msg, 'content') else ""
                if content_key in token_count_map:
                    # Attach token count to message metadata
                    if not hasattr(msg, 'additional_kwargs'):
                        msg.additional_kwargs = {}
                    msg.additional_kwargs['token_count'] = token_count_map[content_key]
                    attached_count += 1

            logger.debug(f"Attached {attached_count}/{len(messages)} token counts to messages")
            return messages

        finally:
            try:
                next(session_generator)
            except StopIteration:
                pass

    except Exception as e:
        logger.warning(f"Error loading token counts from database: {e}")
        return messages


async def load_conversation_state(checkpointer, config: dict) -> tuple[list, int, bool, bool, bool]:
    """
    Load existing conversation state from checkpointer.

    If no checkpoint exists but messages are stored in conversation_messages table,
    this function will recover the conversation state from those messages.
    This handles the case where checkpoints were lost due to transient DB failures.

    Returns:
        tuple: (current_messages, original_message_count, load_successful, recovered_from_db, messages_were_cleaned)
        - current_messages: The messages loaded/recovered
        - original_message_count: Number of messages
        - load_successful: Whether loading succeeded
        - recovered_from_db: True if messages were recovered from conversation_messages table
                            (not from checkpoint). When True, caller must pass messages to agent
                            since there's no checkpoint for agent to load from.
        - messages_were_cleaned: True if orphaned tool calls were removed. When True, caller must
                                pass cleaned messages to agent to prevent validation errors.
    """
    try:
        current_state = await checkpointer.aget(config)
        current_messages = []
        thread_id = config.get("configurable", {}).get("thread_id")

        # Handle different return types from aget:
        # 1. None - no checkpoint exists
        # 2. dict - checkpoint data directly (after first save)
        # 3. CheckpointTuple - has .values property (from some LangGraph versions)
        state_values = None
        if current_state is not None:
            if isinstance(current_state, dict):
                if "messages" in current_state:
                    state_values = current_state
                elif "channel_values" in current_state and "messages" in current_state["channel_values"]:
                    state_values = current_state["channel_values"]
            else:
                # CheckpointTuple or similar - try .values property
                values_attr = getattr(current_state, 'values', None)
                if values_attr is not None and not callable(values_attr):
                    state_values = values_attr
                elif hasattr(current_state, 'checkpoint'):
                    checkpoint = getattr(current_state, 'checkpoint', None)
                    if checkpoint and "channel_values" in checkpoint:
                        state_values = checkpoint["channel_values"]

        if state_values and "messages" in state_values:
            current_messages = state_values["messages"]
            original_message_count = len(current_messages)

            # Validate and clean message history
            try:
                cleaned_messages, had_orphaned_tool_calls = validate_and_clean_message_history(current_messages)
                messages_were_cleaned = had_orphaned_tool_calls  # Use the explicit flag instead of count comparison
                
                if messages_were_cleaned:
                    logger.info(f"Cleaned message history: {original_message_count} -> {len(cleaned_messages)} messages for session {thread_id}")
                    logger.warning(f"⚠️ Orphaned tool calls detected and removed - clearing checkpoint to prevent validation errors")
                    
                    # CRITICAL: Clear the checkpoint so LangGraph doesn't load the uncleaned version
                    # This forces the agent to use only the cleaned messages we pass
                    try:
                        await clear_tool_execution_state(thread_id)
                        logger.info(f"✅ Successfully cleared checkpoint for session {thread_id}")
                    except Exception as clear_error:
                        logger.error(f"Failed to clear checkpoint: {clear_error}")
                        # Continue anyway - we'll still pass cleaned messages

                # Attach stored token counts from database to messages
                try:
                    thread_id = config.get("configurable", {}).get("thread_id")
                    if thread_id:
                        cleaned_messages = await _attach_token_counts_to_messages(cleaned_messages, thread_id)
                except Exception as token_error:
                    logger.warning(f"Failed to attach token counts: {token_error}")

                return cleaned_messages, original_message_count, True, False, messages_were_cleaned  # Not recovered from DB
            except Exception as clean_error:
                logger.warning(f"Error cleaning message history: {clean_error}, using original messages")
                return current_messages, original_message_count, True, False, False  # Not recovered from DB, not cleaned
        else:
            # No checkpoint found - try to recover from conversation_messages table
            if thread_id:
                recovered_messages = await _recover_messages_from_database(thread_id)
                if recovered_messages:
                    logger.info(f"Recovered {len(recovered_messages)} messages from DB (checkpoint missing) for session {thread_id}")
                    return recovered_messages, len(recovered_messages), True, True, False  # Recovered from DB, not cleaned

                # For a new forked thread (post-summarization), recover the summary from the parent session
                if "_v" in thread_id:
                    summary_messages = await _load_summary_for_forked_thread(thread_id)
                    if summary_messages:
                        logger.info(f"Loaded summary from parent session for forked thread {thread_id}")
                        return summary_messages, len(summary_messages), True, True, False

            return [], 0, True, False, False

    except Exception as e:
        logger.warning(f"Could not load conversation state: {e}")
        return [], 0, False, False, False


async def _load_summary_for_forked_thread(thread_id: str) -> list:
    """
    For a new forked thread with no checkpoint, recover the summary AIMessage
    from the parent session's EventStore record.
    """
    import json
    import re

    from langchain_core.messages import AIMessage

    parent_session_id = re.sub(r'_v\d+$', '', thread_id)
    if parent_session_id == thread_id:
        return []

    stored_messages = ConversationService.get_conversation_messages(parent_session_id)
    for msg in reversed(stored_messages):
        if getattr(msg, 'message_type', None) == 'summarization_start':
            try:
                match = re.search(r'<summarization-result>(.*?)</summarization-result>', msg.content, re.DOTALL)
                if match:
                    result_data = json.loads(match.group(1))
                    summary_content = result_data.get('content', '')
                    if summary_content:
                        return [AIMessage(content=summary_content)]
            except Exception:
                pass
    return []


async def _recover_messages_from_database(thread_id: str) -> list:
    """
    Recover conversation messages from conversation_messages table.

    This is used when checkpoints are missing but messages were stored.
    Converts stored messages to LangChain message format.

    Note: Filters out [TOOL:...] and [THINKING] prefixed messages which were
    stored for UI display but shouldn't be restored as conversation history.

    Args:
        thread_id: The session/thread ID to recover messages for

    Returns:
        List of LangChain message objects, or empty list if no messages found
    """
    try:
        from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

        stored_messages = ConversationService.get_conversation_messages(thread_id)
        if not stored_messages:
            return []

        # Convert to LangChain message format, filtering out special UI-only messages
        langchain_messages = []
        for msg in stored_messages:
            content = msg.content or ""

            # Skip tool events and thinking blocks - stored for UI display only
            if content.startswith("[TOOL:") or content.startswith("[THINKING]"):
                continue

            if msg.role == "user":
                langchain_messages.append(HumanMessage(content=content))
            elif msg.role == "assistant":
                langchain_messages.append(AIMessage(content=content))
            elif msg.role == "system":
                langchain_messages.append(SystemMessage(content=content))
            else:
                langchain_messages.append(AIMessage(content=content))

        return langchain_messages

    except Exception as e:
        logger.warning(f"Failed to recover messages from database for {thread_id}: {e}")
        return []


async def clear_tool_execution_state(thread_id: str) -> None:
    """Clear tool execution state from checkpointer while preserving conversation history."""
    try:
        from sqlalchemy import text

        from app.storage.connection import get_session

        # Use proper session management with cleanup
        db_gen = get_session()
        db = next(db_gen)
        try:
            # Clear AsyncPostgresSaver tables for this thread_id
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
                        """), {"thread_id": thread_id})
                        deleted_count = result.rowcount
                        if deleted_count > 0:
                            logger.info(f"Cleared {deleted_count} records from {table_name} for session {thread_id}")
                    else:
                        logger.debug(f"Table {table_name} does not exist, skipping")
                except Exception as table_error:
                    logger.warning(f"Could not clear {table_name} for session {thread_id}: {table_error}")

            db.commit()
            logger.info(f"Successfully cleared tool execution state for session {thread_id}")
        finally:
            try:
                next(db_gen, None)  # This will close the session
            except StopIteration:
                pass
    except Exception as clear_error:
        logger.warning(f"Failed to clear tool execution state: {clear_error}")


async def store_conversation_messages(
    thread_id: str,
    user_content,
    user_message_timestamp: float,
    request: Any, # ADKAgentChatRequest
    tool_call_events: list,
    final_response: str,
    extracted_thinking_content: str = None,
    intermediate_responses: list = None,
    store_user_message: bool = True,  # Allow skipping user message if already stored
    model_name: str = None,  # Model name for token counting
    system_prompt: str = None,  # System prompt for token counting
    tools: list = None  # Tools for token counting
) -> None:
    """Store conversation messages to database for frontend UI compatibility."""
    try:
        encrypt_message = should_redact_conversation_messages_for(getattr(request, "agent_type", None))

        # Store user message (skip if already stored)
        if user_content and store_user_message:
            # Extract text from multimodal content for storage
            user_content_str = extract_text_for_storage(user_content)
            ConversationService.add_message(
                session_id=thread_id,
                role="user",
                content=user_content_str,
                timestamp=user_message_timestamp,
                user_id=getattr(request, "user_id", None),
                model_name=model_name,
                system_prompt=system_prompt,
                tools=tools,
                encryption_enabled=encrypt_message,
                model_id=model_name,
            )

        # Store thinking content if available
        if extracted_thinking_content and extracted_thinking_content.strip():
            thinking_timestamp = user_message_timestamp + 0.1
            ConversationService.add_message(
                session_id=thread_id,
                role="assistant",
                content=f"[THINKING] {extracted_thinking_content}",
                timestamp=thinking_timestamp,
                user_id=getattr(request, "user_id", None),
                model_name=model_name,
                system_prompt=system_prompt,
                tools=tools,
                encryption_enabled=encrypt_message,
                model_id=model_name,
                message_type="thinking_block",
            )

        # 🔧 CRITICAL FIX: Store intermediate responses separately to preserve chronological order
        current_timestamp = user_message_timestamp + 0.15

        # Store intermediate responses if available (for extended thinking with tool calls)
        if intermediate_responses:
            for i, intermediate_response in enumerate(intermediate_responses):
                if intermediate_response and intermediate_response.strip():
                    intermediate_timestamp = current_timestamp + (i * 0.05)
                    ConversationService.add_message(
                        session_id=thread_id,
                        role="assistant",
                        content=intermediate_response,
                        timestamp=intermediate_timestamp,
                        user_id=getattr(request, "user_id", None),
                        model_name=model_name,
                        system_prompt=system_prompt,
                        tools=tools,
                        encryption_enabled=encrypt_message,
                        model_id=model_name,
                    )
                    logger.debug(f"Stored intermediate response {i+1}: {len(intermediate_response)} chars at timestamp {intermediate_timestamp}")
            current_timestamp += len(intermediate_responses) * 0.05
        else:
            # No intermediate responses, use original timestamp calculation
            current_timestamp = user_message_timestamp + 0.2

        # Store tool events
        for i, tool_event in enumerate(tool_call_events):
            tool_timestamp = current_timestamp + 0.05 + (i * 0.1)

            # Extract tool name and result from nested structure
            tool_name = "unknown"
            tool_result = ""

            if tool_event.get("type") == "tool_call":
                # Extract from function_call structure
                parts = tool_event.get("content", {}).get("parts", [])
                if parts and "function_call" in parts[0]:
                    tool_name = parts[0]["function_call"].get("name", "unknown")
                    tool_result = f"Called with args: {parts[0]['function_call'].get('args', {})}"
            elif tool_event.get("type") == "tool_response":
                # Extract from function_response structure
                parts = tool_event.get("content", {}).get("parts", [])
                if parts and "function_response" in parts[0]:
                    tool_name = parts[0]["function_response"].get("name", "unknown")
                    tool_result = parts[0]["function_response"].get("response", {}).get("result", "")

            tool_content = f"[TOOL:{tool_name}] {tool_result}"
            ConversationService.add_message(
                session_id=thread_id,
                role="assistant",
                content=tool_content,
                timestamp=tool_timestamp,
                user_id=getattr(request, "user_id", None),
                model_name=model_name,
                system_prompt=system_prompt,
                tools=tools,
                encryption_enabled=encrypt_message,
                model_id=model_name,
            )
            current_timestamp = max(current_timestamp, tool_timestamp)

        # Store final response (cleaned of intermediate content)
        if final_response and final_response.strip():
            final_timestamp = current_timestamp + 0.1
            ConversationService.add_message(
                session_id=thread_id,
                role="assistant",
                content=final_response,
                timestamp=final_timestamp,
                user_id=getattr(request, "user_id", None),
                model_name=model_name,
                system_prompt=system_prompt,
                tools=tools,
                encryption_enabled=encrypt_message,
                model_id=model_name,
            )
            logger.debug(f"Stored final response: {len(final_response)} chars at timestamp {final_timestamp}")
        else:
            logger.debug("No final response to store (empty or whitespace only)")

        logger.info(f"Successfully stored conversation for session {thread_id}")

    except Exception as storage_error:
        logger.error(f"Failed to store conversation to database: {storage_error}")
        logger.exception("Full storage error traceback:")


async def store_conversation_messages_minimal(
    thread_id: str,
    user_content,
    user_message_timestamp: float,
    request: Any, # ADKAgentChatRequest
    tool_call_events: list,
    extracted_thinking_content: str = None,
    extracted_thinking_blocks: list = None,
    skip_final_response: bool = False,
    thinking_blocks_already_stored: bool = False,
    store_user_message: bool = True,  # Allow skipping user message if already stored
    model_name: str = None,  # Model name for token counting
    system_prompt: str = None,  # System prompt for token counting
    tools: list = None  # Tools for token counting
) -> None:
    """
    Store conversation messages with minimal content (for when responses were already stored).

    This is used when individual responses were stored during streaming to avoid duplication.
    Only stores user message, thinking content, and tool events.
    """
    try:
        encrypt_message = should_redact_conversation_messages_for(getattr(request, "agent_type", None))

        # Store user message (skip if already stored)
        if user_content and store_user_message:
            # Extract text from multimodal content for storage
            user_content_str = extract_text_for_storage(user_content)
            ConversationService.add_message(
                session_id=thread_id,
                role="user",
                content=user_content_str,
                timestamp=user_message_timestamp,
                user_id=getattr(request, "user_id", None),
                model_name=model_name,
                system_prompt=system_prompt,
                tools=tools,
                encryption_enabled=encrypt_message,
                model_id=model_name,
            )

        # 🔧 CRITICAL FIX: Only store thinking blocks if they weren't stored during streaming
        # Extended thinking stores immediately during streaming, non-extended uses final cleanup

        if not thinking_blocks_already_stored:
            # Store thinking content if available (multiple blocks or single block) - FALLBACK ONLY
            thinking_blocks_to_store = extracted_thinking_blocks or ([extracted_thinking_content] if extracted_thinking_content and extracted_thinking_content.strip() else [])

            for i, thinking_content in enumerate(thinking_blocks_to_store):
                if thinking_content and thinking_content.strip():
                    # 🔧 CRITICAL FIX: For NON-EXTENDED thinking, use fixed timestamp to appear before tool calls
                    # Tool calls start at user_message_timestamp + 0.05, so thinking must be before that
                    # Use 0.01 to ensure thinking blocks appear immediately after user message but before tool calls
                    thinking_timestamp = user_message_timestamp + 0.01 + (i * 0.001)  # Small increment for multiple blocks

                    ConversationService.add_message(
                        session_id=thread_id,
                        role="assistant",
                        content=f"[THINKING] {thinking_content}",
                        timestamp=thinking_timestamp,
                        user_id=request.user_id,
                        model_name=model_name,
                        system_prompt=system_prompt,
                        tools=tools,
                        encryption_enabled=encrypt_message,
                        model_id=model_name,
                        message_type="thinking_block",
                    )
                    logger.info(f"🔧 NON-EXTENDED thinking: Stored thinking block #{i+1}/{len(thinking_blocks_to_store)} at timestamp {thinking_timestamp}")
        else:
            logger.info(f"🔧 EXTENDED thinking: Skipped storing {len(extracted_thinking_blocks or [])} thinking blocks - already stored during streaming")

        # Skip tool events - they were already stored during streaming with immediate storage
        logger.info(f"Skipped storing {len(tool_call_events)} tool events - already stored during streaming")

        logger.info(f"Successfully stored minimal conversation for session {thread_id} (responses already stored during streaming)")

    except Exception as e:
        logger.error(f"Error storing minimal conversation messages: {e}")
        raise



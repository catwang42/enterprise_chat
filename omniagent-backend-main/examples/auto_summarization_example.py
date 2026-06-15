"""
Example: Auto-Summarization Implementation

This example shows how to implement automatic conversation summarization
when context approaches limits.
"""

import logging
from typing import Optional

from app.utils.context_manager import ContextManager, check_if_should_summarize
from app.storage.conversation_service import ConversationService

logger = logging.getLogger(__name__)


# ============================================================================
# EXAMPLE 1: Simple Threshold Check
# ============================================================================

def simple_summarization_check(session_id: str, model_name: str):
    """
    Simple check if conversation should be summarized.

    Usage: Call this before sending each user message.
    """
    # Quick check with default 85% threshold
    if check_if_should_summarize(session_id, model_name):
        logger.warning(f"Session {session_id} needs summarization!")

        # Your summarization logic here
        # summary = generate_summary(session_id)
        # apply_summary(session_id, summary)

        # Record it
        ConversationService.increment_summarization_count(session_id)


# ============================================================================
# EXAMPLE 2: Full Context Management
# ============================================================================

def advanced_context_management(
    session_id: str,
    model_name: str,
    system_prompt: Optional[str] = None,
    tools: Optional[list] = None
):
    """
    Advanced context management with multiple thresholds.

    Usage: Call this during streaming to monitor and respond to context usage.
    """
    # Create manager with custom thresholds
    manager = ContextManager(
        warning_threshold=0.80,  # Warn at 80%
        summarization_threshold=0.85,  # Summarize at 85%
        critical_threshold=0.95  # Critical at 95%
    )

    # Check status
    status = manager.check_context_status(
        session_id=session_id,
        model_name=model_name,
        system_prompt=system_prompt,
        tools=tools
    )

    logger.info(
        f"Context status: {status.total_tokens}/{status.context_limit} tokens "
        f"({status.usage_percentage:.1f}%), summarized {status.summarization_count}x"
    )

    # Handle different threshold levels
    if status.is_critical:
        logger.error(f"CRITICAL: Session {session_id} at {status.usage_percentage:.1f}% - may fail!")
        # Emergency summarization or reject new messages
        return {
            "action": "reject",
            "message": "Conversation context is full. Please start a new chat."
        }

    elif status.should_summarize:
        logger.warning(f"Session {session_id} at {status.usage_percentage:.1f}% - summarizing")

        # Check if we've summarized too many times
        if status.summarization_count >= 3:
            return {
                "action": "suggest_new_chat",
                "message": "This conversation has been summarized 3 times. Consider starting fresh."
            }

        # Perform summarization
        try:
            summary = perform_summarization(session_id)
            manager.record_summarization(session_id)

            return {
                "action": "summarized",
                "message": f"Condensed conversation to manage context (summarization #{status.summarization_count + 1})"
            }
        except Exception as e:
            logger.error(f"Summarization failed: {e}")
            return {
                "action": "failed",
                "message": "Failed to summarize conversation"
            }

    elif status.should_warn:
        logger.info(f"Session {session_id} at {status.usage_percentage:.1f}% - warning user")
        return {
            "action": "warn",
            "message": f"Context usage at {status.usage_percentage:.0f}%. Conversation may be summarized soon."
        }

    else:
        return {
            "action": "ok",
            "message": None
        }


# ============================================================================
# EXAMPLE 3: Streaming Integration
# ============================================================================

async def check_context_before_streaming(
    session_id: str,
    model_name: str,
    system_prompt: str,
    tools: list,
    user_input: str
) -> dict:
    """
    Check context before starting streaming response.

    Usage: Call this in your chat endpoint before invoking the agent.
    """
    from app.utils.context_manager import ContextManager

    manager = ContextManager(summarization_threshold=0.85)

    # Check if we should summarize before processing new message
    should_summarize, status = manager.should_trigger_summarization(
        session_id=session_id,
        model_name=model_name,
        system_prompt=system_prompt,
        tools=tools,
        max_summarizations=3  # Limit to 3 summarizations per conversation
    )

    if should_summarize:
        logger.warning(
            f"Context at {status.usage_percentage:.1f}% before processing user message - "
            f"summarizing first (count: {status.summarization_count})"
        )

        # Perform summarization before processing new message
        summary_result = await summarize_conversation_async(session_id)

        if summary_result["success"]:
            # Record the summarization
            new_count = manager.record_summarization(session_id)

            # Recalculate context after summarization
            new_status = manager.check_context_status(
                session_id, model_name, system_prompt, tools
            )

            logger.info(
                f"After summarization #{new_count}: "
                f"{new_status.total_tokens} tokens ({new_status.usage_percentage:.1f}%)"
            )

            return {
                "can_proceed": True,
                "summarized": True,
                "summarization_count": new_count,
                "context_usage": new_status.usage_percentage,
                "message": "Conversation was summarized to make room for your message"
            }
        else:
            logger.error(f"Summarization failed: {summary_result['error']}")
            return {
                "can_proceed": False,
                "summarized": False,
                "error": "Failed to summarize conversation",
                "suggestion": "Please start a new conversation"
            }

    # Context is fine, proceed normally
    return {
        "can_proceed": True,
        "summarized": False,
        "context_usage": status.usage_percentage
    }


# ============================================================================
# EXAMPLE 4: Sliding Window Summarization
# ============================================================================

def perform_summarization(session_id: str) -> dict:
    """
    Perform sliding window summarization.

    Takes oldest 50% of conversation and replaces with summary.
    """
    # Get all messages
    messages = ConversationService.get_conversation_messages(session_id)

    if len(messages) < 10:  # Don't summarize very short conversations
        logger.info(f"Session {session_id} too short to summarize ({len(messages)} messages)")
        return {"success": False, "reason": "too_short"}

    # Identify messages to summarize (oldest 50%)
    split_point = len(messages) // 2
    messages_to_summarize = messages[:split_point]
    messages_to_keep = messages[split_point:]

    logger.info(
        f"Summarizing {len(messages_to_summarize)} messages, "
        f"keeping {len(messages_to_keep)} recent messages"
    )

    # Generate summary (your implementation)
    summary_text = generate_summary_from_messages(messages_to_summarize)

    # Create summary message at the position of first summarized message
    summary_timestamp = messages_to_summarize[0].timestamp

    # Delete old messages
    for msg in messages_to_summarize:
        delete_message(session_id, msg.timestamp)

    # Insert summary
    ConversationService.add_message(
        session_id=session_id,
        role="assistant",
        content=f"[SUMMARY] Previous conversation: {summary_text}",
        timestamp=summary_timestamp,
        user_id=messages_to_summarize[0].user_id if hasattr(messages_to_summarize[0], 'user_id') else "system"
    )

    logger.info(f"Successfully summarized session {session_id}")

    return {
        "success": True,
        "messages_summarized": len(messages_to_summarize),
        "messages_kept": len(messages_to_keep),
        "summary_length": len(summary_text)
    }


# ============================================================================
# Helper functions (you would implement these)
# ============================================================================

def generate_summary_from_messages(messages: list) -> str:
    """Generate a summary from a list of messages."""
    # Your implementation here - could use LLM to generate summary
    # For example: Call OpenAI to summarize the conversation
    return "[Summary of earlier conversation]"


async def summarize_conversation_async(session_id: str) -> dict:
    """Async version of summarization."""
    try:
        result = perform_summarization(session_id)
        return result
    except Exception as e:
        return {"success": False, "error": str(e)}


def delete_message(session_id: str, timestamp: float):
    """Delete a message from the database."""
    # Your implementation
    pass


# ============================================================================
# Usage in Chat Endpoint
# ============================================================================

async def chat_endpoint_example(request):
    """
    Example showing how to integrate context management into chat endpoint.
    """
    session_id = request.session_id
    model_name = request.llm_provider  # e.g., "gpt-4o"
    system_prompt = "Your system prompt here"
    tools = []  # Your tools

    # Check context before processing
    context_check = await check_context_before_streaming(
        session_id=session_id,
        model_name=model_name,
        system_prompt=system_prompt,
        tools=tools,
        user_input=request.user_input
    )

    if not context_check["can_proceed"]:
        # Return error to user
        return {
            "error": context_check["error"],
            "suggestion": context_check.get("suggestion")
        }

    if context_check["summarized"]:
        # Notify user that conversation was summarized
        yield {
            "type": "system_notification",
            "content": context_check["message"],
            "notification_type": "info"
        }

    # Proceed with normal streaming
    # ... your streaming logic here ...

"""
User notification utilities for providing clear, positive feedback about system optimizations.
"""

import logging
from typing import Any, Dict, Optional, Tuple

logger = logging.getLogger(__name__)


def create_user_friendly_fallback_message(reason: str, input_characteristics: Optional[Dict] = None) -> Tuple[str, str]:
    """
    Create clear, positive user feedback for extended thinking fallback.

    Args:
        reason: Technical reason for fallback
        input_characteristics: Dict with info about input (image_count, total_tokens, etc.)

    Returns:
        Tuple of (user_message, notification_type)
        notification_type: 'success', 'info', 'warning'
    """

    # Extract characteristics
    image_count = input_characteristics.get("image_count", 0) if input_characteristics else 0
    total_tokens = input_characteristics.get("total_tokens", 0) if input_characteristics else 0

    # Determine message based on input characteristics and reason
    if image_count > 0:
        if image_count == 1:
            message = "🖼️ **Optimized for image analysis** - I've switched to specialized image processing mode to handle your image efficiently. Analysis will be thorough and fast!"
            notification_type = "success"
        else:
            message = f"🖼️ **Multi-image optimization active** - I've enabled high-speed processing mode for your {image_count} images. You'll get comprehensive analysis with faster response times!"
            notification_type = "success"

    elif total_tokens > 2_000_000:  # Very large input
        message = "⚡ **High-performance mode engaged** - I've switched to optimized processing for your comprehensive content. Analysis will be thorough with enhanced speed!"
        notification_type = "info"

    elif total_tokens > 1_000_000:  # Large input
        message = "🚀 **Smart processing activated** - I've adjusted my approach to ensure optimal performance for your detailed content."
        notification_type = "info"

    elif "extremely large" in reason.lower():
        message = "⚡ **Optimized processing mode** - I've switched to high-speed analysis to handle your substantial content efficiently. Results will be comprehensive!"
        notification_type = "info"

    elif "large" in reason.lower():
        message = "🚀 **Performance optimization active** - I've fine-tuned my processing approach for your content size to ensure the best results."
        notification_type = "info"

    else:
        message = "ℹ️ **Smart optimization applied** - I've automatically adjusted my processing method to provide you with the most effective analysis."
        notification_type = "info"

    logger.info(f"📢 Created user-friendly fallback message: {message} (type: {notification_type})")
    return message, notification_type


def create_error_feedback_message(error_type: str, error_details: Optional[str] = None) -> Tuple[str, str]:
    """
    Create user-friendly error messages instead of generic "Analysis completed."

    Args:
        error_type: Type of error encountered
        error_details: Optional additional error context

    Returns:
        Tuple of (user_message, notification_type)
    """

    if error_type == "token_limit":
        message = "⚠️ **Content too large** - Your request contains more content than I can process at once. Please try with smaller images or less text."
        notification_type = "warning"

    elif error_type == "recursion_limit":
        from app.streaming.constants import AGENT_DEFAULT_RECURSION_LIMIT
        message = f"🔄 **Tool call limit reached** - I've made extensive searches but reached the maximum number of tool calls ({AGENT_DEFAULT_RECURSION_LIMIT}).\n\n💡 **To continue this analysis**: Simply type **'continue'** and I'll pick up where I left off with additional tool calls.\n\n🔍 **Alternative**: Ask follow-up questions or request additional analysis in your next message."
        notification_type = "info"

    elif error_type == "recursion_limit_with_summary":
        from app.streaming.constants import AGENT_DEFAULT_RECURSION_LIMIT
        message = f"🔄 **Tool call limit reached** - I've made extensive searches but reached the maximum number of tool calls ({AGENT_DEFAULT_RECURSION_LIMIT}). The available results have been summarized above.\n\n💡 **To continue this analysis**: Simply type **'continue'** and I'll pick up where I left off with additional tool calls.\n\n🔍 **Alternative**: Ask follow-up questions or request additional analysis in your next message."
        notification_type = "info"

    elif error_type == "api_timeout":
        message = "⏱️ **Processing timeout** - Your request is taking longer than expected. Please try again, or break your content into smaller parts."
        notification_type = "warning"

    elif error_type == "model_error":
        message = "🔧 **Temporary processing issue** - I'm having trouble with this request. Please try again in a moment, or rephrase your question."
        notification_type = "warning"

    elif error_type == "network_error":
        message = "🌐 **Connection issue** - There's a temporary network problem. Please try your request again."
        notification_type = "warning"

    elif error_type == "rate_limit":
        message = "⏳ **High usage detected** - Please wait a moment before trying again. Your request will be processed shortly."
        notification_type = "warning"

    elif error_type == "conversation_too_long":
        message = (
            "💬 <strong>Chat history too long</strong> - This conversation has grown too large for the model to process.<br><br>"
            "✨ <strong>Please start a new chat</strong> to continue. You can use the '+ New Chat' button to begin a fresh conversation.<br><br>"
            "💡 <strong>Tip</strong>: For long analysis sessions, consider breaking your work into multiple focused conversations."
        )
        notification_type = "warning"

    else:
        # Generic fallback that's still better than "Analysis completed."
        message = "⚠️ **Processing issue** - I encountered a problem while analyzing your request. Please try again or rephrase your question."
        notification_type = "warning"
        if error_details:
            logger.error(f"🔧 Generic error created for: {error_type} - Details: {error_details}")

    logger.warning(f"⚠️ Created error feedback message: {message} (type: {notification_type})")
    return message, notification_type


def create_success_notification(content_type: str = "analysis") -> Tuple[str, str]:
    """
    Create positive completion messages.

    Args:
        content_type: Type of content processed

    Returns:
        Tuple of (user_message, notification_type)
    """

    if content_type == "image":
        message = "✅ **Image analysis complete** - I've successfully processed your image and provided detailed insights."
    elif content_type == "multi_image":
        message = "✅ **Multi-image analysis complete** - All your images have been processed successfully with comprehensive insights."
    elif content_type == "data":
        message = "✅ **Data analysis complete** - Your request has been processed successfully with detailed findings."
    else:
        message = "✅ **Analysis complete** - I've successfully processed your request and provided comprehensive insights."

    return message, "success"


def extract_input_characteristics(messages, tools=None, system_content="") -> Dict:
    """
    Extract characteristics from input to help create better notifications.

    Args:
        messages: List of conversation messages
        tools: Available tools
        system_content: System prompt content

    Returns:
        Dict with input characteristics
    """

    characteristics = {
        "image_count": 0,
        "total_tokens": 0,
        "has_large_content": False,
        "content_types": []
    }

    # Count images and estimate tokens
    for message in messages:
        if hasattr(message, "content") and isinstance(message.content, list):
            for item in message.content:
                if item.get("type") == "image_url":
                    characteristics["image_count"] += 1
                    characteristics["content_types"].append("image")

                    # Estimate image tokens (rough calculation)
                    image_url = item.get("image_url", {}).get("url", "")
                    if "base64," in image_url:
                        base64_part = image_url.split("base64,")[1]
                        estimated_tokens = len(base64_part) // 3  # Rough base64 to token conversion
                        characteristics["total_tokens"] += max(estimated_tokens, 5000)

                elif item.get("type") == "text":
                    text_content = item.get("text", "")
                    characteristics["total_tokens"] += len(text_content) // 2  # Rough char to token conversion
                    if len(text_content) > 10000:
                        characteristics["has_large_content"] = True
                        characteristics["content_types"].append("large_text")

    # Add system content
    if system_content:
        characteristics["total_tokens"] += len(system_content) // 2

    # Add tools
    if tools:
        tool_text = str(tools)
        characteristics["total_tokens"] += len(tool_text) // 2

    logger.debug(f"📊 Input characteristics: {characteristics}")
    return characteristics


def format_notification_event(
    message: str,
    notification_type: str = "info",
    session_id: str = "",
    error_type: str | None = None,
    error_detail: str | None = None,
    metadata: Dict[str, Any] | None = None,
) -> Dict:
    """
    Format a notification into the proper event structure for the frontend.

    Args:
        message: The notification message
        notification_type: Type of notification (success, info, warning, error)
        session_id: Session ID for the notification
        error_type: Optional machine-readable error category
        error_detail: Optional detailed error text
        metadata: Optional extra metadata for diagnostics

    Returns:
        Dict formatted as frontend event
    """
    event: Dict[str, Any] = {
        "type": "system_notification",
        "content": message,
        "notification_type": notification_type,
        "session_id": session_id,
        "dismissible": True,
        "timestamp": None  # Will be set by frontend
    }
    if error_type:
        event["error_type"] = error_type
    if error_detail:
        event["error_detail"] = error_detail
    if metadata:
        event["metadata"] = metadata
    return event

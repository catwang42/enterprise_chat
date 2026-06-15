"""
Content utilities for processing and extracting text from multimodal content.
"""

import logging
from typing import List, Union

logger = logging.getLogger(__name__)


def extract_text_for_storage(user_content: Union[str, List[dict]]) -> str:
    """
    Extract clean text from parsed user content for database storage.

    This utility handles the conversion of multimodal content (which may include
    images, files, etc.) into a human-readable text format suitable for database
    storage and display in the UI.

    Args:
        user_content: Parsed user content from parse_user_input()
                     Can be:
                     - A simple string (text-only input)
                     - A list of content parts (multimodal input with images/files)

    Returns:
        str: Clean text representation of the content

    Examples:
        >>> extract_text_for_storage("hello")
        "hello"

        >>> extract_text_for_storage([
        ...     {"type": "text", "text": "Check this out"},
        ...     {"type": "image_url", "name": "screenshot.png"}
        ... ])
        "Check this out\n[Image: screenshot.png]"
    """
    if isinstance(user_content, str):
        # Simple text input - return as-is
        return user_content

    elif isinstance(user_content, list):
        # Multimodal input - extract text parts and add placeholders for media
        text_parts = []

        for part in user_content:
            if isinstance(part, dict):
                part_type = part.get("type")

                if part_type == "text":
                    # Skip internal content (used for LLM processing only)
                    if not part.get("internal"):
                        text_parts.append(part.get("text", ""))

                elif part_type == "image_url":
                    # Add placeholder for images
                    filename = part.get("name", "image")
                    text_parts.append(f"[Image: {filename}]")

                elif part_type == "file":
                    # Add placeholder for files (if this format is used)
                    filename = part.get("name", "file")
                    text_parts.append(f"[File: {filename}]")

        return "\n".join(text_parts) if text_parts else str(user_content)

    else:
        # Fallback for unexpected formats
        logger.warning(
            "Unexpected user_content type: %s, falling back to str()",
            type(user_content).__name__
        )
        return str(user_content)


def extract_text_for_query(user_content: Union[str, List[dict]]) -> str:
    """
    Extract clean text from parsed user content for API queries.

    Similar to extract_text_for_storage() but optimized for sending to
    external APIs - excludes media placeholders and internal content.

    Args:
        user_content: Parsed user content from parse_user_input()

    Returns:
        str: Clean text suitable for API queries

    Examples:
        >>> extract_text_for_query("hello")
        "hello"

        >>> extract_text_for_query([
        ...     {"type": "text", "text": "Check this out"},
        ...     {"type": "image_url", "name": "screenshot.png"}
        ... ])
        "Check this out"
    """
    if isinstance(user_content, str):
        return user_content

    elif isinstance(user_content, list):
        # Extract only text parts, skip media
        text_parts = []

        for part in user_content:
            if isinstance(part, dict) and part.get("type") == "text":
                # Skip internal content
                if not part.get("internal"):
                    text_parts.append(part.get("text", ""))

        return "\n".join(text_parts) if text_parts else str(user_content)

    return str(user_content)


"""
Shared text processing utilities for robust string operations.

This module consolidates common text processing patterns used across the codebase,
replacing duplicated regex-based and string-based operations with reusable functions.
"""

import logging
from typing import Optional, Tuple, Union

logger = logging.getLogger(__name__)

# Constants
S3_IMAGE_EXTENSIONS = ('.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp')


class TagExtractor:
    """Extract content between tag pairs using string operations."""

    @staticmethod
    def extract_between_tags(
        text: str,
        start_tag: str,
        end_tag: str,
        strip: bool = True,
        return_both: bool = False
    ) -> Union[str, Tuple[str, Optional[str]]]:
        """
        Extract content between tag pairs.

        Args:
            text: Text to process
            start_tag: Opening tag (e.g., "[THINKING_BLOCK]")
            end_tag: Closing tag (e.g., "[/THINKING_BLOCK]")
            strip: Whether to strip extracted content
            return_both: If True, return (cleaned_text, extracted_content)

        Returns:
            If return_both=False: extracted content or original text if tags not found
            If return_both=True: (text_with_tags_removed, extracted_content)
        """
        start_idx = text.find(start_tag)
        if start_idx == -1:
            return (text, None) if return_both else text

        end_idx = text.find(end_tag, start_idx)
        if end_idx == -1:
            return (text, None) if return_both else text

        # Extract content between tags
        content_start = start_idx + len(start_tag)
        extracted = text[content_start:end_idx]
        if strip:
            extracted = extracted.strip()

        if return_both:
            # Remove the tag block from original text
            cleaned_text = text[:start_idx] + text[end_idx + len(end_tag):]
            if strip:
                cleaned_text = cleaned_text.strip()
            # Always return a string for extracted, never None
            return cleaned_text, (extracted if extracted else "")

        return extracted if extracted else ""

    @staticmethod
    def extract_thinking_block(
        text: str,
        remove_from_original: bool = False
    ) -> Union[str, Tuple[str, Optional[str]]]:
        """
        Extract [THINKING_BLOCK] content from text.

        Args:
            text: Text containing thinking block
            remove_from_original: If True, return (cleaned_text, thinking)

        Returns:
            Extracted thinking content, or tuple if remove_from_original=True
        """
        return TagExtractor.extract_between_tags(
            text,
            "[THINKING_BLOCK]",
            "[/THINKING_BLOCK]",
            strip=True,
            return_both=remove_from_original
        )

    @staticmethod
    def extract_xml_thinking(text: str) -> Tuple[str, str]:
        """
        Extract <thinking> content from text.

        Returns:
            (thinking_content, remaining_content)
        """
        cleaned_text, thinking = TagExtractor.extract_between_tags(
            text,
            "<thinking>",
            "</thinking>",
            strip=False,  # Don't strip to preserve whitespace in remaining
            return_both=True
        )
        # Strip only the thinking content, not the remaining content
        return (thinking.strip() if thinking else ""), cleaned_text


class URLDetector:
    """Detect and validate URLs in text."""

    @staticmethod
    def has_s3_url(
        content: str,
        image_only: bool = True,
        extensions: Tuple[str, ...] = S3_IMAGE_EXTENSIONS
    ) -> bool:
        """
        Check if content contains S3 URLs.

        Args:
            content: Text to check
            image_only: If True, only match image extensions
            extensions: Tuple of extensions to match

        Returns:
            True if S3 URL found
        """
        if not content:
            return False

        # Quick check for amazonaws domain
        if 'amazonaws.com' not in content:
            return False

        # Check for https:// URLs
        if 'https://' not in content:
            return False

        # If image_only, check for image extensions
        if image_only:
            content_lower = content.lower()
            return any(ext in content_lower for ext in extensions)

        return True

    @staticmethod
    def extract_urls_from_text(
        text: str,
        domain_filter: Optional[str] = None,
        extension_filter: Optional[Tuple[str, ...]] = None
    ) -> list[str]:
        """
        Extract all URLs from text.

        Args:
            text: Text to extract URLs from
            domain_filter: Only return URLs with this domain (e.g., 'amazonaws.com')
            extension_filter: Only return URLs with these extensions

        Returns:
            List of URLs found
        """
        if not text or 'https://' not in text:
            return []

        urls = []
        parts = text.split('https://')

        for part in parts[1:]:  # Skip first part (before first https://)
            # Find end of URL using common delimiters
            url_end = URLDetector.find_url_boundaries(part)
            url = 'https://' + part[:url_end]

            # Apply filters
            if domain_filter and domain_filter not in url:
                continue

            if extension_filter:
                if not any(url.lower().endswith(ext) for ext in extension_filter):
                    continue

            urls.append(url)

        return urls

    @staticmethod
    def find_url_boundaries(text: str, start_idx: int = 0) -> int:
        """
        Find the end of a URL starting at start_idx.

        Args:
            text: Text containing URL
            start_idx: Index where URL starts (default 0 for when text is already the URL part)

        Returns:
            Index where URL ends (relative to start_idx)
        """
        # Common URL delimiters
        delimiters = [' ', '"', '\n', '\r', '<', '>', ')', ']', '\t']

        url_end = len(text)
        for delimiter in delimiters:
            idx = text.find(delimiter, start_idx)
            if idx != -1 and idx < url_end:
                url_end = idx

        # Remove trailing punctuation that's likely sentence punctuation, not part of URL
        # but only if followed by space or end of string
        if url_end > 0:
            while url_end > start_idx and text[url_end - 1] in '.,:;!?':
                # Check if this punctuation is followed by space or end of string
                if url_end >= len(text) or text[url_end] in ' \n\r\t':
                    url_end -= 1
                else:
                    break

        return url_end


class TextCleaner:
    """Clean and normalize text."""

    @staticmethod
    def remove_excessive_whitespace(
        text: str,
        max_newlines: int = 2,
        max_spaces: int = 1
    ) -> str:
        """
        Remove excessive whitespace from text.

        Args:
            text: Text to clean
            max_newlines: Maximum consecutive newlines allowed
            max_spaces: Maximum consecutive spaces allowed

        Returns:
            Cleaned text
        """
        if not text:
            return text

        # Remove excessive newlines
        if max_newlines >= 1:
            target_newlines = '\n' * (max_newlines + 1)
            replacement_newlines = '\n' * max_newlines
            while target_newlines in text:
                text = text.replace(target_newlines, replacement_newlines)

        # Remove excessive spaces
        if max_spaces >= 1:
            target_spaces = ' ' * (max_spaces + 3)  # Start checking at 4+ spaces
            replacement_spaces = ' ' * max_spaces
            while target_spaces in text:
                text = text.replace(target_spaces, replacement_spaces)

        return text

    @staticmethod
    def remove_control_characters(
        text: str,
        keep_tabs: bool = True,
        keep_newlines: bool = True
    ) -> str:
        """
        Remove control characters using str.translate().

        Args:
            text: Text to clean
            keep_tabs: Keep tab characters (ASCII 9)
            keep_newlines: Keep newline (ASCII 10) and carriage return (ASCII 13)

        Returns:
            Text without control characters
        """
        if not text:
            return text

        # Build list of control characters to remove
        excluded = []
        if keep_tabs:
            excluded.append(9)  # Tab
        if keep_newlines:
            excluded.extend([10, 13])  # Newline, carriage return

        # Create string of control characters to remove (0-31 and 127)
        control_chars = ''.join(
            chr(i) for i in range(32) if i not in excluded
        )
        control_chars += chr(127)  # DEL character

        # Create translation table
        translator = str.maketrans('', '', control_chars)

        return text.translate(translator)


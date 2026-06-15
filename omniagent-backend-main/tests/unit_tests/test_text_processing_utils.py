"""
Unit tests for text_processing_utils module.

Tests the shared text processing utilities that replace duplicated code.
"""

import pytest

from app.utils.text_processing_utils import TagExtractor, URLDetector, TextCleaner


class TestTagExtractor:
    """Test TagExtractor class methods."""

    def test_extract_between_tags_simple(self):
        """Test simple tag extraction."""
        text = "[START]content[END]"
        result = TagExtractor.extract_between_tags(text, "[START]", "[END]")
        assert result == "content"

    def test_extract_between_tags_with_brackets(self):
        """Test extraction when content contains brackets."""
        text = "[START]array[0] and dict[key][END]"
        result = TagExtractor.extract_between_tags(text, "[START]", "[END]")
        assert result == "array[0] and dict[key]"

    def test_extract_between_tags_no_strip(self):
        """Test extraction without stripping."""
        text = "[START]  content  [END]"
        result = TagExtractor.extract_between_tags(text, "[START]", "[END]", strip=False)
        assert result == "  content  "

    def test_extract_between_tags_return_both(self):
        """Test extraction returning both cleaned text and extracted content."""
        text = "Before [START]middle[END] after"
        cleaned, extracted = TagExtractor.extract_between_tags(
            text, "[START]", "[END]", return_both=True
        )
        assert cleaned == "Before  after"
        assert extracted == "middle"

    def test_extract_between_tags_no_start_tag(self):
        """Test when start tag is missing."""
        text = "No tags here"
        result = TagExtractor.extract_between_tags(text, "[START]", "[END]")
        assert result == text

    def test_extract_between_tags_no_end_tag(self):
        """Test when end tag is missing."""
        text = "[START]incomplete"
        result = TagExtractor.extract_between_tags(text, "[START]", "[END]")
        assert result == text

    def test_extract_between_tags_return_both_no_tags(self):
        """Test return_both when tags are missing."""
        text = "No tags"
        cleaned, extracted = TagExtractor.extract_between_tags(
            text, "[START]", "[END]", return_both=True
        )
        assert cleaned == text
        assert extracted is None

    def test_extract_thinking_block(self):
        """Test thinking block extraction."""
        text = "[THINKING_BLOCK]I need to analyze[/THINKING_BLOCK]"
        result = TagExtractor.extract_thinking_block(text)
        assert result == "I need to analyze"

    def test_extract_thinking_block_with_remove(self):
        """Test thinking block extraction with removal."""
        text = "Before [THINKING_BLOCK]thinking[/THINKING_BLOCK] after"
        cleaned, thinking = TagExtractor.extract_thinking_block(text, remove_from_original=True)
        assert thinking == "thinking"
        assert cleaned == "Before  after"

    def test_extract_thinking_block_with_brackets_in_content(self):
        """Test thinking block with brackets in content."""
        text = "[THINKING_BLOCK]Use array[0] and dict[key][/THINKING_BLOCK]"
        result = TagExtractor.extract_thinking_block(text)
        assert "array[0]" in result
        assert "dict[key]" in result

    def test_extract_xml_thinking(self):
        """Test XML thinking tag extraction."""
        text = "<thinking>analyze this</thinking> response"
        thinking, remaining = TagExtractor.extract_xml_thinking(text)
        assert thinking == "analyze this"
        assert remaining == " response"

    def test_extract_xml_thinking_no_tags(self):
        """Test XML extraction when no tags present."""
        text = "Just regular text"
        thinking, remaining = TagExtractor.extract_xml_thinking(text)
        assert thinking == ""
        assert remaining == text


class TestURLDetector:
    """Test URLDetector class methods."""

    def test_has_s3_url_valid(self):
        """Test detection of valid S3 URL."""
        content = "https://bucket.s3.amazonaws.com/file.png"
        assert URLDetector.has_s3_url(content) is True

    def test_has_s3_url_multiple(self):
        """Test detection with multiple S3 URLs."""
        content = "First: https://b1.s3.amazonaws.com/a.png Second: https://b2.s3.amazonaws.com/b.jpg"
        assert URLDetector.has_s3_url(content) is True

    def test_has_s3_url_no_url(self):
        """Test when no S3 URL present."""
        content = "Just text without URLs"
        assert URLDetector.has_s3_url(content) is False

    def test_has_s3_url_wrong_domain(self):
        """Test with non-S3 domain."""
        content = "https://example.com/file.png"
        assert URLDetector.has_s3_url(content) is False

    def test_has_s3_url_non_image(self):
        """Test S3 URL without image extension."""
        content = "https://bucket.s3.amazonaws.com/document.pdf"
        assert URLDetector.has_s3_url(content, image_only=True) is False

    def test_has_s3_url_non_image_allowed(self):
        """Test S3 URL with image_only=False."""
        content = "https://bucket.s3.amazonaws.com/document.pdf"
        assert URLDetector.has_s3_url(content, image_only=False) is True

    def test_has_s3_url_empty(self):
        """Test with empty content."""
        assert URLDetector.has_s3_url("") is False
        assert URLDetector.has_s3_url(None) is False

    def test_has_s3_url_custom_extensions(self):
        """Test with custom extensions."""
        content = "https://bucket.s3.amazonaws.com/file.pdf"
        assert URLDetector.has_s3_url(content, image_only=True, extensions=('.pdf',)) is True

    def test_extract_urls_from_text_single(self):
        """Test extracting single URL."""
        text = "Check out https://example.com/page"
        urls = URLDetector.extract_urls_from_text(text)
        assert len(urls) == 1
        assert urls[0] == "https://example.com/page"

    def test_extract_urls_from_text_multiple(self):
        """Test extracting multiple URLs."""
        text = "First https://example.com/a second https://test.com/b"
        urls = URLDetector.extract_urls_from_text(text)
        assert len(urls) == 2

    def test_extract_urls_from_text_with_domain_filter(self):
        """Test URL extraction with domain filter."""
        text = "S3: https://bucket.s3.amazonaws.com/file.png Other: https://example.com/page"
        urls = URLDetector.extract_urls_from_text(text, domain_filter="amazonaws.com")
        assert len(urls) == 1
        assert "amazonaws.com" in urls[0]

    def test_extract_urls_from_text_with_extension_filter(self):
        """Test URL extraction with extension filter."""
        text = "Image: https://example.com/file.png Doc: https://example.com/file.pdf"
        urls = URLDetector.extract_urls_from_text(text, extension_filter=('.png', '.jpg'))
        assert len(urls) == 1
        assert urls[0].endswith('.png')

    def test_extract_urls_from_text_no_urls(self):
        """Test when no URLs present."""
        text = "Just regular text"
        urls = URLDetector.extract_urls_from_text(text)
        assert urls == []

    def test_extract_urls_from_text_with_delimiters(self):
        """Test URL extraction with various delimiters."""
        text = 'URL in quotes: "https://example.com/page" and https://test.com/other\nnewline'
        urls = URLDetector.extract_urls_from_text(text)
        assert len(urls) == 2
        assert not any('"' in url or '\n' in url for url in urls)

    def test_find_url_boundaries_space(self):
        """Test finding URL boundary at space."""
        text = "example.com/page more text"
        end_idx = URLDetector.find_url_boundaries(text)
        assert text[:end_idx] == "example.com/page"

    def test_find_url_boundaries_quote(self):
        """Test finding URL boundary at quote."""
        text = 'example.com/page"'
        end_idx = URLDetector.find_url_boundaries(text)
        assert text[:end_idx] == "example.com/page"

    def test_find_url_boundaries_newline(self):
        """Test finding URL boundary at newline."""
        text = "example.com/page\nmore"
        end_idx = URLDetector.find_url_boundaries(text)
        assert text[:end_idx] == "example.com/page"

    def test_find_url_boundaries_no_delimiter(self):
        """Test finding URL boundary when no delimiter."""
        text = "example.com/page"
        end_idx = URLDetector.find_url_boundaries(text)
        assert end_idx == len(text)


class TestTextCleaner:
    """Test TextCleaner class methods."""

    def test_remove_excessive_whitespace_newlines(self):
        """Test removing excessive newlines."""
        text = "Line1\n\n\nLine2"
        result = TextCleaner.remove_excessive_whitespace(text, max_newlines=2)
        assert result == "Line1\n\nLine2"

    def test_remove_excessive_whitespace_spaces(self):
        """Test removing excessive spaces."""
        text = "Word1    Word2"
        result = TextCleaner.remove_excessive_whitespace(text, max_spaces=1)
        assert "    " not in result

    def test_remove_excessive_whitespace_multiple_occurrences(self):
        """Test multiple occurrences of excessive whitespace."""
        text = "A\n\n\nB\n\n\nC"
        result = TextCleaner.remove_excessive_whitespace(text, max_newlines=2)
        assert result.count('\n\n\n') == 0

    def test_remove_excessive_whitespace_empty(self):
        """Test with empty text."""
        assert TextCleaner.remove_excessive_whitespace("") == ""
        assert TextCleaner.remove_excessive_whitespace(None) is None

    def test_remove_control_characters_default(self):
        """Test removing control characters with defaults."""
        text = "Normal\x00text\x01here"
        result = TextCleaner.remove_control_characters(text)
        assert result == "Normaltexthere"
        assert "\x00" not in result

    def test_remove_control_characters_keep_newlines(self):
        """Test that newlines are kept by default."""
        text = "Line1\nLine2\r\nLine3"
        result = TextCleaner.remove_control_characters(text)
        assert "\n" in result
        assert "\r" in result

    def test_remove_control_characters_keep_tabs(self):
        """Test that tabs are kept by default."""
        text = "Col1\tCol2"
        result = TextCleaner.remove_control_characters(text)
        assert "\t" in result

    def test_remove_control_characters_remove_all(self):
        """Test removing all control characters."""
        text = "Text\n\t\x00here"
        result = TextCleaner.remove_control_characters(
            text, keep_tabs=False, keep_newlines=False
        )
        assert result == "Texthere"

    def test_remove_control_characters_del_char(self):
        """Test removing DEL character (127)."""
        text = f"Text{chr(127)}here"
        result = TextCleaner.remove_control_characters(text)
        assert chr(127) not in result

    def test_remove_control_characters_empty(self):
        """Test with empty text."""
        assert TextCleaner.remove_control_characters("") == ""
        assert TextCleaner.remove_control_characters(None) is None


class TestIntegration:
    """Integration tests combining multiple utilities."""

    def test_extract_and_clean_thinking(self):
        """Test extracting thinking block and cleaning whitespace."""
        text = "[THINKING_BLOCK]Think\n\n\nHere[/THINKING_BLOCK] Response"
        cleaned, thinking = TagExtractor.extract_thinking_block(text, remove_from_original=True)
        thinking_cleaned = TextCleaner.remove_excessive_whitespace(thinking)

        assert "Think\n\nHere" == thinking_cleaned
        assert cleaned == "Response"

    def test_detect_and_extract_s3_urls(self):
        """Test detecting and extracting S3 URLs."""
        text = "Plot: https://bucket.s3.amazonaws.com/chart.png and more text"

        # First detect
        has_url = URLDetector.has_s3_url(text)
        assert has_url is True

        # Then extract
        urls = URLDetector.extract_urls_from_text(
            text,
            domain_filter="amazonaws.com",
            extension_filter=('.png', '.jpg')
        )
        assert len(urls) == 1
        assert urls[0] == "https://bucket.s3.amazonaws.com/chart.png"

    def test_complex_thinking_with_urls(self):
        """Test thinking block containing URLs."""
        text = "[THINKING_BLOCK]Check https://example.com/doc[/THINKING_BLOCK]"
        thinking = TagExtractor.extract_thinking_block(text)
        urls = URLDetector.extract_urls_from_text(thinking)

        assert len(urls) == 1
        assert "example.com" in urls[0]


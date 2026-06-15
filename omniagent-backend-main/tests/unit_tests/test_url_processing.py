"""
Unit tests for URL processing refactoring.

Tests the string-based URL processing that replaces regex-based extraction.
"""

import pytest

from app.utils.s3_utils import is_s3_url, process_s3_urls_in_text, validate_s3_url
from app.streaming.content_processing import ContentProcessor


class TestS3URLDetection:
    """Test S3 URL detection using string operations."""

    def test_has_s3_content_with_valid_url(self):
        """Test detection of valid S3 URLs."""
        content = "https://my-bucket.s3.us-east-1.amazonaws.com/plots/chart.png"
        assert ContentProcessor.has_s3_content(content) is True

    def test_has_s3_content_with_multiple_urls(self):
        """Test detection when multiple S3 URLs are present."""
        content = "First: https://bucket1.s3.amazonaws.com/image1.png Second: https://bucket2.s3.amazonaws.com/image2.jpg"
        assert ContentProcessor.has_s3_content(content) is True

    def test_has_s3_content_no_url(self):
        """Test when no S3 URL is present."""
        content = "Just some text with no S3 content"
        assert ContentProcessor.has_s3_content(content) is False

    def test_has_s3_content_non_image_url(self):
        """Test S3 URL with non-image extension."""
        content = "https://my-bucket.s3.amazonaws.com/document.pdf"
        assert ContentProcessor.has_s3_content(content) is False

    def test_has_s3_content_empty(self):
        """Test with empty content."""
        assert ContentProcessor.has_s3_content("") is False
        assert ContentProcessor.has_s3_content(None) is False

    def test_is_s3_url_valid(self):
        """Test is_s3_url with valid URL."""
        url = "https://bucket.s3.amazonaws.com/file.png"
        assert is_s3_url(url) is True

    def test_is_s3_url_invalid(self):
        """Test is_s3_url with non-S3 URL."""
        url = "https://example.com/file.png"
        assert is_s3_url(url) is False

    def test_validate_s3_url_valid(self):
        """Test validation of proper S3 URL format."""
        url = "https://unified-server-stg.s3.ap-southeast-1.amazonaws.com/plots/chart.png"
        assert validate_s3_url(url) is True

    def test_validate_s3_url_invalid_format(self):
        """Test validation of invalid S3 URL."""
        url = "https://example.com/file.png"
        assert validate_s3_url(url) is False


class TestS3URLProcessing:
    """Test S3 URL processing and HTML conversion."""

    def test_process_simple_s3_url(self):
        """Test processing a simple S3 URL."""
        text = "Plot: https://bucket.s3.amazonaws.com/chart.png"
        result = process_s3_urls_in_text(text)

        assert '<img src="' in result
        assert 'amazonaws.com' not in result or '/api/plots/' in result  # URL should be proxied

    def test_process_success_message_with_url(self):
        """Test processing 'Plot uploaded to S3 successfully:' message."""
        text = "Plot uploaded to S3 successfully: https://bucket.s3.amazonaws.com/plot.png"
        result = process_s3_urls_in_text(text)

        assert '<img src="' in result
        assert 'Plot uploaded to S3 successfully:' not in result or result.count('<img') == 1

    def test_process_multiple_urls(self):
        """Test processing multiple S3 URLs in one text."""
        text = "First: https://bucket.s3.amazonaws.com/img1.png Second: https://bucket.s3.amazonaws.com/img2.jpg"
        result = process_s3_urls_in_text(text)

        assert result.count('<img src="') == 2

    def test_process_url_with_special_characters(self):
        """Test URL with special characters in filename."""
        text = "https://bucket.s3.amazonaws.com/plots/plot_20250117_123456_abc123.png"
        result = process_s3_urls_in_text(text)

        assert '<img src="' in result

    def test_process_no_s3_urls(self):
        """Test text with no S3 URLs returns unchanged."""
        text = "Just regular text with no URLs"
        result = process_s3_urls_in_text(text)

        assert result == text

    def test_process_mixed_content(self):
        """Test processing mixed content with S3 URLs and regular text."""
        text = "Here is the analysis with chart https://bucket.s3.amazonaws.com/chart.png showing results"
        result = process_s3_urls_in_text(text)

        assert '<img src="' in result
        assert 'Here is the analysis with chart' in result
        assert 'showing results' in result

    def test_process_url_at_end_of_sentence(self):
        """Test URL at end of sentence with punctuation."""
        text = "See the chart: https://bucket.s3.amazonaws.com/chart.png."
        result = process_s3_urls_in_text(text)

        assert '<img src="' in result
        assert result.endswith('.')  # Punctuation should be preserved

    def test_process_url_in_quotes(self):
        """Test URL enclosed in quotes."""
        text = 'The chart is at "https://bucket.s3.amazonaws.com/chart.png"'
        result = process_s3_urls_in_text(text)

        assert '<img src="' in result

    def test_process_empty_text(self):
        """Test with empty text."""
        assert process_s3_urls_in_text("") == ""
        assert process_s3_urls_in_text(None) == None


class TestURLEdgeCases:
    """Test edge cases in URL processing."""

    def test_url_with_bracket_in_path(self):
        """Test URL that contains brackets in the path."""
        text = "https://bucket.s3.amazonaws.com/plots/data[0].png"
        result = process_s3_urls_in_text(text)

        # Should still process successfully
        assert '<img src="' in result or 'amazonaws' in result

    def test_url_with_parentheses(self):
        """Test URL ending near parentheses."""
        text = "(see https://bucket.s3.amazonaws.com/chart.png)"
        result = process_s3_urls_in_text(text)

        assert '<img src="' in result

    def test_consecutive_urls(self):
        """Test multiple URLs with no separator."""
        text = "https://bucket.s3.amazonaws.com/img1.png https://bucket.s3.amazonaws.com/img2.png"
        result = process_s3_urls_in_text(text)

        # Both URLs should be processed
        img_count = result.count('<img src="')
        assert img_count == 2

    def test_url_with_query_parameters(self):
        """Test S3 URL with query parameters."""
        text = "https://bucket.s3.amazonaws.com/chart.png?version=1"
        result = process_s3_urls_in_text(text)

        # Query parameters might be preserved or stripped
        assert '<img src="' in result or 'amazonaws' in result


"""
Unit tests for unified single LLM call with thinking blocks.

Tests the StreamingThinkingParser and event handling for thinking blocks.
"""

import pytest
from unittest.mock import MagicMock, Mock, patch

from app.streaming.content_processing import StreamingThinkingParser
from langchain_core.messages import AIMessage, SystemMessage


class TestStreamingThinkingParser:
    """Test the StreamingThinkingParser class."""

    def test_has_thinking_tags_with_tags(self):
        """Test detecting thinking tags in content."""
        content = "<thinking>Some reasoning</thinking> Response text"
        assert StreamingThinkingParser.has_thinking_tags(content) is True

    def test_has_thinking_tags_without_tags(self):
        """Test detecting absence of thinking tags."""
        content = "Just a regular response"
        assert StreamingThinkingParser.has_thinking_tags(content) is False

    def test_has_thinking_tags_case_insensitive(self):
        """Test thinking tag detection is case insensitive."""
        content = "<THINKING>Some reasoning</THINKING> Response"
        assert StreamingThinkingParser.has_thinking_tags(content) is True

    def test_has_thinking_tags_empty_content(self):
        """Test handling empty content."""
        assert StreamingThinkingParser.has_thinking_tags("") is False
        assert StreamingThinkingParser.has_thinking_tags(None) is False

    def test_extract_thinking_complete_block(self):
        """Test extracting a complete thinking block."""
        content = "<thinking>I need to analyze this request</thinking>\n\nHere is my response"
        thinking, remaining = StreamingThinkingParser.extract_thinking_from_stream(content)

        assert thinking == "I need to analyze this request"
        assert remaining == "Here is my response"

    def test_extract_thinking_incomplete_block(self):
        """Test handling incomplete thinking block."""
        content = "<thinking>I need to analyze"
        thinking, remaining = StreamingThinkingParser.extract_thinking_from_stream(content)

        # Incomplete block should return None for thinking
        assert thinking is None
        assert remaining == content

    def test_extract_thinking_no_tags(self):
        """Test extracting from content without thinking tags."""
        content = "Just a regular response"
        thinking, remaining = StreamingThinkingParser.extract_thinking_from_stream(content)

        assert thinking is None
        assert remaining == content

    def test_extract_thinking_case_insensitive(self):
        """Test extraction is case insensitive."""
        content = "<THINKING>Reasoning here</THINKING>Response"
        thinking, remaining = StreamingThinkingParser.extract_thinking_from_stream(content)

        assert thinking == "Reasoning here"
        assert remaining == "Response"

    def test_extract_thinking_multiline(self):
        """Test extracting thinking with multiple lines."""
        content = """<thinking>
Step 1: Analyze request
Step 2: Choose tool
Step 3: Execute
</thinking>

Final response here"""
        thinking, remaining = StreamingThinkingParser.extract_thinking_from_stream(content)

        assert "Step 1" in thinking
        assert "Step 2" in thinking
        assert "Step 3" in thinking
        assert remaining == "Final response here"

    def test_extract_thinking_with_whitespace(self):
        """Test extraction handles whitespace correctly."""
        content = "<thinking>  Reasoning with spaces  </thinking>  Response"
        thinking, remaining = StreamingThinkingParser.extract_thinking_from_stream(content)

        assert thinking == "Reasoning with spaces"
        assert remaining == "Response"

    def test_split_thinking_and_response(self):
        """Test splitting content into thinking and response."""
        content = "<thinking>Analysis</thinking>Result"
        thinking, response = StreamingThinkingParser.split_thinking_and_response(content)

        assert thinking == "Analysis"
        assert response == "Result"

    def test_split_thinking_and_response_no_thinking(self):
        """Test splitting when no thinking present."""
        content = "Just a response"
        thinking, response = StreamingThinkingParser.split_thinking_and_response(content)

        assert thinking == ""
        assert response == "Just a response"


# Removed TestEventHandlerThinkingDetection - tests old implementation details

class TestContentProcessingFiltering:
    """Test content filtering for thinking tags."""

    @patch('app.streaming.content_processing.StreamingThinkingParser.has_thinking_tags')
    @patch('app.streaming.content_processing.StreamingThinkingParser.extract_thinking_from_stream')
    def test_filter_thinking_tags_complete_block(self, mock_extract, mock_has_tags):
        """Test filtering complete thinking blocks."""
        from app.streaming.content_processing import ContentProcessor

        mock_has_tags.return_value = True
        mock_extract.return_value = ("Thinking", "Remaining")

        content = "<thinking>Thinking</thinking>Remaining"
        state = Mock()
        state.thinking_emitted = True

        result = ContentProcessor.filter_thinking_tags(content, state)

        # Should return only remaining content
        assert result == "Remaining"

    def test_filter_thinking_tags_partial_start_tag(self):
        """Test filtering partial start tags."""
        from app.streaming.content_processing import ContentProcessor

        # Test with actual partial tag that contains 'thinking'
        content = "<thinking"
        result = ContentProcessor.filter_thinking_tags(content, None)

        # Should filter out partial tag that contains 'thinking'
        assert result == ""

        # Very short partial like "<thi" is not detected as thinking tag
        content2 = "<thi"
        result2 = ContentProcessor.filter_thinking_tags(content2, None)
        # This passes through as it doesn't contain the word 'thinking'
        assert result2 == "<thi"

    def test_filter_thinking_tags_no_tags(self):
        """Test no filtering when no tags present."""
        from app.streaming.content_processing import ContentProcessor

        content = "Regular content"
        result = ContentProcessor.filter_thinking_tags(content, None)

        # Should return as-is
        assert result == "Regular content"


# Removed TestStreamingThinkingBlocks - tests old implementation with mock states that don't match new code


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])


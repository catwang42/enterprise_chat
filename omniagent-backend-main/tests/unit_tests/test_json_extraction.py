"""
Unit tests for JSON extraction refactoring.

Tests the bracket-matching JSON extraction that replaces regex-based extraction.
"""

import pytest

from app.streaming.content_processing import StructuredOutputHandler


class TestJSONExtraction:
    """Test JSON extraction with nested objects and complex structures."""

    def test_simple_json_extraction(self):
        """Test extraction of simple JSON with thinking and response."""
        content = '{"thinking": "I need to analyze this", "response": "Here is the answer"}'
        result = StructuredOutputHandler.extract_json_from_content(content)

        assert result is not None
        assert result["thinking"] == "I need to analyze this"
        assert result["response"] == "Here is the answer"

    def test_nested_json_extraction(self):
        """Test extraction with nested objects - this would fail with old regex."""
        content = '{"thinking": "Analysis: {step1: check, step2: verify}", "response": "Result: {status: ok}"}'
        result = StructuredOutputHandler.extract_json_from_content(content)

        assert result is not None
        assert "step1" in result["thinking"]
        assert "status" in result["response"]

    def test_json_with_brackets_in_strings(self):
        """Test JSON with brackets inside string values."""
        content = '{"thinking": "Use array[0] to get first item", "response": "dict[key] returns value"}'
        result = StructuredOutputHandler.extract_json_from_content(content)

        assert result is not None
        assert "array[0]" in result["thinking"]
        assert "dict[key]" in result["response"]

    def test_json_with_escaped_quotes(self):
        """Test JSON with escaped quotes in values."""
        content = '{"thinking": "She said \\"hello\\"", "response": "He replied \\"hi\\""}'
        result = StructuredOutputHandler.extract_json_from_content(content)

        assert result is not None
        # JSON parser correctly unescapes the quotes
        assert 'hello' in result["thinking"]
        assert 'hi' in result["response"]

    def test_json_extraction_with_prefix_text(self):
        """Test extraction when JSON is preceded by other text."""
        content = 'Some text before {"thinking": "analyze", "response": "result"} and after'
        result = StructuredOutputHandler.extract_json_from_content(content)

        assert result is not None
        assert result["thinking"] == "analyze"
        assert result["response"] == "result"

    def test_no_json_in_content(self):
        """Test when no valid JSON is present."""
        content = "This is just plain text with no JSON"
        result = StructuredOutputHandler.extract_json_from_content(content)

        assert result is None

    def test_incomplete_json(self):
        """Test handling of incomplete/malformed JSON."""
        content = '{"thinking": "incomplete", "response": '
        result = StructuredOutputHandler.extract_json_from_content(content)

        assert result is None

    def test_json_without_required_keys(self):
        """Test JSON that doesn't have thinking and response keys."""
        content = '{"other": "value", "data": "content"}'
        result = StructuredOutputHandler.extract_json_from_content(content)

        assert result is None

    def test_deeply_nested_json(self):
        """Test deeply nested JSON structures."""
        content = '{"thinking": "Deep: {a: {b: {c: value}}}", "response": "Nested: {x: {y: {z: result}}}"}'
        result = StructuredOutputHandler.extract_json_from_content(content)

        assert result is not None
        assert "{a:" in result["thinking"]
        assert "{x:" in result["response"]

    def test_json_with_newlines(self):
        """Test JSON with newlines and formatting."""
        # Use proper JSON format with escaped newlines
        content = '{"thinking": "First line\\nSecond line\\nThird line", "response": "Multi\\nLine\\nResponse"}'
        result = StructuredOutputHandler.extract_json_from_content(content)

        assert result is not None
        assert "First line" in result["thinking"]
        assert "Multi" in result["response"]


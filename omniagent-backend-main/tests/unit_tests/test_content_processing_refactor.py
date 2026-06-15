"""
Unit tests for content processing refactoring.

Tests string-based operations that replace regex processing.
"""

import pytest

from app.agents.conversation_flow import ThinkingProcessor


class TestThinkingBlockExtraction:
    """Test thinking block extraction using string operations."""

    def test_extract_simple_thinking_block(self):
        """Test extraction of simple thinking block."""
        content = "[THINKING_BLOCK]I need to analyze this[/THINKING_BLOCK] Here is the response"
        cleaned, thinking = ThinkingProcessor.extract_tool_call_thinking(content)

        assert thinking == "I need to analyze this"
        assert cleaned == "Here is the response"

    def test_extract_thinking_block_with_brackets(self):
        """Test extraction when thinking content contains brackets - would fail with old regex."""
        content = "[THINKING_BLOCK]Use array[0] and dict[key] to access items[/THINKING_BLOCK] Response"
        cleaned, thinking = ThinkingProcessor.extract_tool_call_thinking(content)

        assert thinking == "Use array[0] and dict[key] to access items"
        assert "array[0]" in thinking
        assert "dict[key]" in thinking
        assert cleaned == "Response"

    def test_extract_thinking_block_with_nested_brackets(self):
        """Test extraction with nested bracket structures."""
        content = "[THINKING_BLOCK]Process data[{a: [1,2,3]}, {b: [4,5,6]}][/THINKING_BLOCK] Done"
        cleaned, thinking = ThinkingProcessor.extract_tool_call_thinking(content)

        assert "{a: [1,2,3]}" in thinking
        assert "{b: [4,5,6]}" in thinking
        assert cleaned == "Done"

    def test_extract_thinking_block_multiline(self):
        """Test extraction with multiline content."""
        content = """[THINKING_BLOCK]Step 1: Analyze
Step 2: Process
Step 3: Return[/THINKING_BLOCK] Final answer"""
        cleaned, thinking = ThinkingProcessor.extract_tool_call_thinking(content)

        assert "Step 1" in thinking
        assert "Step 2" in thinking
        assert "Step 3" in thinking
        assert cleaned == "Final answer"

    def test_no_thinking_block(self):
        """Test when no thinking block is present."""
        content = "Just regular content without thinking blocks"
        cleaned, thinking = ThinkingProcessor.extract_tool_call_thinking(content)

        assert thinking is None
        assert cleaned == content

    def test_incomplete_thinking_block(self):
        """Test with incomplete/malformed thinking block."""
        content = "[THINKING_BLOCK]Started but not finished"
        cleaned, thinking = ThinkingProcessor.extract_tool_call_thinking(content)

        assert thinking is None
        assert cleaned == content

    def test_thinking_block_with_special_characters(self):
        """Test thinking block with special characters."""
        content = "[THINKING_BLOCK]Cost: $100, Rate: 50%, Time: 2hrs[/THINKING_BLOCK] Result"
        cleaned, thinking = ThinkingProcessor.extract_tool_call_thinking(content)

        assert "$100" in thinking
        assert "50%" in thinking
        assert cleaned == "Result"

    def test_thinking_block_only(self):
        """Test when content is only a thinking block."""
        content = "[THINKING_BLOCK]Only thinking[/THINKING_BLOCK]"
        cleaned, thinking = ThinkingProcessor.extract_tool_call_thinking(content)

        assert thinking == "Only thinking"
        assert cleaned == ""

    def test_empty_thinking_block(self):
        """Test empty thinking block."""
        content = "[THINKING_BLOCK][/THINKING_BLOCK] Response"
        cleaned, thinking = ThinkingProcessor.extract_tool_call_thinking(content)

        assert thinking == ""
        assert cleaned == "Response"


class TestStringOperationsEdgeCases:
    """Test edge cases in string operations."""

    def test_thinking_with_json_brackets(self):
        """Test thinking block containing JSON with nested brackets."""
        content = '[THINKING_BLOCK]{"data": {"nested": [1,2,3]}}[/THINKING_BLOCK] Response'
        cleaned, thinking = ThinkingProcessor.extract_tool_call_thinking(content)

        assert '{"data": {"nested": [1,2,3]}}' in thinking
        assert cleaned == "Response"

    def test_thinking_with_closing_bracket_in_text(self):
        """Test thinking block where content mentions closing bracket."""
        content = "[THINKING_BLOCK]Use ] to close arrays[/THINKING_BLOCK] Done"
        cleaned, thinking = ThinkingProcessor.extract_tool_call_thinking(content)

        assert "Use ] to close arrays" == thinking
        assert cleaned == "Done"

    def test_multiple_thinking_blocks(self):
        """Test handling multiple thinking blocks (should extract first)."""
        content = "[THINKING_BLOCK]First[/THINKING_BLOCK] Middle [THINKING_BLOCK]Second[/THINKING_BLOCK]"
        cleaned, thinking = ThinkingProcessor.extract_tool_call_thinking(content)

        # Should extract first block
        assert thinking == "First"
        # Cleaned should have first block removed
        assert "[THINKING_BLOCK]First[/THINKING_BLOCK]" not in cleaned

    def test_thinking_with_unicode(self):
        """Test thinking block with unicode characters."""
        content = "[THINKING_BLOCK]Analyze: → ✓ データ[/THINKING_BLOCK] Result"
        cleaned, thinking = ThinkingProcessor.extract_tool_call_thinking(content)

        assert "→" in thinking
        assert "✓" in thinking
        assert "データ" in thinking


class TestCharacterPreservation:
    """Test that characters are preserved correctly during processing."""

    def test_preserve_quotes(self):
        """Test that quotes are preserved."""
        content = '[THINKING_BLOCK]Say "hello" and "goodbye"[/THINKING_BLOCK] Done'
        cleaned, thinking = ThinkingProcessor.extract_tool_call_thinking(content)

        assert '"hello"' in thinking
        assert '"goodbye"' in thinking

    def test_preserve_brackets_in_response(self):
        """Test that brackets in response are preserved."""
        content = "[THINKING_BLOCK]Think[/THINKING_BLOCK] Array[0] and Dict[key]"
        cleaned, thinking = ThinkingProcessor.extract_tool_call_thinking(content)

        assert "Array[0]" in cleaned
        assert "Dict[key]" in cleaned

    def test_preserve_newlines(self):
        """Test that newlines are preserved."""
        content = "[THINKING_BLOCK]Line1\nLine2[/THINKING_BLOCK] Response\nLine"
        cleaned, thinking = ThinkingProcessor.extract_tool_call_thinking(content)

        assert "\n" in thinking
        assert "Response\nLine" == cleaned

    def test_preserve_whitespace(self):
        """Test that whitespace is generally preserved."""
        content = "[THINKING_BLOCK]  spaces  [/THINKING_BLOCK]  Response  "
        cleaned, thinking = ThinkingProcessor.extract_tool_call_thinking(content)

        # Thinking is stripped, but response whitespace should be preserved
        assert thinking.strip() == "spaces"

    def test_preserve_special_chars(self):
        """Test preservation of special characters."""
        content = "[THINKING_BLOCK]!@#$%^&*()[/THINKING_BLOCK] <>?:{}|"
        cleaned, thinking = ThinkingProcessor.extract_tool_call_thinking(content)

        assert thinking == "!@#$%^&*()"
        assert "<>?:{}|" in cleaned


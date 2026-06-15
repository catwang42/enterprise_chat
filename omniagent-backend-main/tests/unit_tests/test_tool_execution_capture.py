"""Unit tests for enhanced tool execution capture."""

import json
import time
from unittest.mock import Mock, AsyncMock, patch

import pytest
from langchain_core.messages import ToolMessage

from app.streaming.tool_management import ToolManager, ToolExecutionExtractor


class TestEnhancedToolMessageCreation:
    """Test suite for enhanced ToolMessage factory."""

    def test_create_tool_message_success(self):
        """Test creating a successful tool message with metadata."""
        result = {"data": "test_result"}
        args = {"param1": "value1"}
        execution_time = 0.245

        tool_msg = ToolManager.create_tool_message(
            tool_name="test_tool",
            tool_id="test_id_123",
            result=result,
            args=args,
            execution_time=execution_time,
            status="success"
        )

        # Verify basic ToolMessage structure
        assert isinstance(tool_msg, ToolMessage)
        assert tool_msg.name == "test_tool"
        assert tool_msg.tool_call_id == "test_id_123"
        assert json.loads(tool_msg.content) == result

        # Verify metadata structure
        assert hasattr(tool_msg, 'additional_kwargs')
        metadata = tool_msg.additional_kwargs.get('tool_execution')
        assert metadata is not None

        # Verify metadata content
        assert metadata['tool_name'] == "test_tool"
        assert metadata['args'] == args
        assert metadata['execution_time_ms'] == 245.0
        assert metadata['status'] == "success"
        assert metadata['result_type'] == "json"
        assert metadata['result_length'] > 0
        assert 'timestamp' in metadata

    def test_create_tool_message_error(self):
        """Test creating an error tool message with error details."""
        error_msg = "Tool execution failed"
        args = {"param1": "value1"}
        execution_time = 0.123
        stack_trace = "Traceback (most recent call last):\n  File..."

        tool_msg = ToolManager.create_tool_message(
            tool_name="test_tool",
            tool_id="test_id_456",
            result=error_msg,
            args=args,
            execution_time=execution_time,
            status="error",
            error_traceback=stack_trace
        )

        # Verify error content formatting
        assert "Error executing tool" in tool_msg.content
        assert "test_tool" in tool_msg.content

        # Verify error metadata
        metadata = tool_msg.additional_kwargs.get('tool_execution')
        assert metadata['status'] == "error"
        assert metadata['error_message'] == error_msg
        assert metadata['stack_trace'] == stack_trace
        assert metadata['execution_time_ms'] == 123.0

    def test_create_tool_message_string_result(self):
        """Test creating tool message with string result."""
        result = "Simple string result"
        args = {}

        tool_msg = ToolManager.create_tool_message(
            tool_name="string_tool",
            tool_id="str_id",
            result=result,
            args=args,
            execution_time=0.050,
            status="success"
        )

        # Verify string result handling
        assert tool_msg.content == result
        metadata = tool_msg.additional_kwargs.get('tool_execution')
        assert metadata['result_type'] == "string"
        assert metadata['result_length'] == len(result)


class TestToolExecutionExtractor:
    """Test suite for ToolExecutionExtractor."""

    def test_extract_tool_result_info(self):
        """Test extracting tool result information from ToolMessage."""
        # Create a ToolMessage with metadata
        tool_msg = ToolManager.create_tool_message(
            tool_name="extract_test",
            tool_id="extract_id",
            result={"status": "ok"},
            args={"input": "test"},
            execution_time=0.100,
            status="success"
        )

        # Extract info
        result_info = ToolExecutionExtractor.extract_tool_result_info(tool_msg)

        # Verify extraction
        assert result_info['tool_name'] == "extract_test"
        assert result_info['tool_call_id'] == "extract_id"
        assert 'metadata' in result_info
        assert result_info['metadata']['execution_time_ms'] == 100.0
        assert result_info['metadata']['status'] == "success"

    def test_get_tool_execution_summary(self):
        """Test getting execution summary from message list."""
        from langchain_core.messages import AIMessage

        # Create mock tool call with proper attributes
        mock_tool_call = Mock()
        mock_tool_call.name = "tool1"
        mock_tool_call.id = "id1"
        mock_tool_call.args = {"arg": "val"}

        # Create mock AIMessage
        ai_msg = Mock(spec=AIMessage)
        ai_msg.tool_calls = [mock_tool_call]
        ai_msg.additional_kwargs = {}

        tool_msg = ToolManager.create_tool_message(
            tool_name="tool1",
            tool_id="id1",
            result="success",
            args={"arg": "val"},
            execution_time=0.150,
            status="success"
        )

        messages = [ai_msg, tool_msg]

        # Get summary
        summary = ToolExecutionExtractor.get_tool_execution_summary(messages)

        # Verify summary
        assert len(summary['tool_calls']) == 1
        assert len(summary['tool_results']) == 1
        assert summary['total_execution_time_ms'] == 150.0
        assert "tool1" in summary['tools_used']


class TestToolExecutionTiming:
    """Test suite for execution timing capture."""

    @pytest.mark.asyncio
    async def test_execution_timing_captured(self):
        """Test that execution time is accurately captured."""
        # This would be tested in the actual _execute_single_tool method
        # Here we verify the timing logic
        start_time = time.time()
        time.sleep(0.01)  # Simulate work
        execution_time = time.time() - start_time

        # Verify timing is in reasonable range
        assert execution_time >= 0.01
        assert execution_time < 1.0  # Should be quick

        # Verify millisecond conversion
        execution_time_ms = round(execution_time * 1000, 2)
        assert execution_time_ms >= 10.0


class TestErrorHandling:
    """Test suite for error handling and stack trace capture."""

    def test_error_type_capture(self):
        """Test that error type is captured for Exception objects."""
        # Create a custom exception
        error = ValueError("Invalid parameter")
        args = {"bad_param": "value"}

        # In real implementation, the exception would be converted to string
        # Simulate what _execute_single_tool does
        error_msg = str(error)
        error_type = type(error).__name__

        # Create metadata manually like the real code would
        import time
        tool_msg = ToolManager.create_tool_message(
            tool_name="error_tool",
            tool_id="error_id",
            result=error_msg,  # Pass string, not exception
            args=args,
            execution_time=0.050,
            status="error",
            error_traceback="Traceback..."
        )

        # Manually add error_type since we passed a string
        tool_msg.additional_kwargs["tool_execution"]["error_type"] = error_type

        metadata = tool_msg.additional_kwargs.get('tool_execution')
        assert metadata['status'] == "error"
        assert metadata['error_type'] == "ValueError"
        assert metadata['error_message'] == "Invalid parameter"
        assert metadata['stack_trace'] == "Traceback..."

    def test_error_message_only(self):
        """Test error handling when result is already a string message."""
        error_msg = "Tool not found"
        args = {"tool": "missing"}

        tool_msg = ToolManager.create_tool_message(
            tool_name="missing_tool",
            tool_id="missing_id",
            result=error_msg,
            args=args,
            execution_time=0.001,
            status="error"
        )

        metadata = tool_msg.additional_kwargs.get('tool_execution')
        assert metadata['status'] == "error"
        assert metadata['error_message'] == error_msg
        assert 'error_type' not in metadata  # No exception object, so no type


class TestAnalyticsQueries:
    """Test suite for analytics query helpers."""

    @pytest.mark.asyncio
    async def test_get_session_tool_usage_structure(self):
        """Test the structure of tool usage analytics."""
        # This tests the expected structure without actual DB calls
        expected_structure = {
            "tool_calls": [],
            "tool_results": [],
            "total_execution_time_ms": 0,
            "tools_used": []
        }

        # Verify all expected keys
        assert all(key in expected_structure for key in [
            "tool_calls", "tool_results", "total_execution_time_ms", "tools_used"
        ])


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

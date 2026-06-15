"""Integration tests for tool execution metadata flow."""

import asyncio
import json
from unittest.mock import Mock, AsyncMock, patch

import pytest
from langchain_core.messages import AIMessage, ToolMessage

from app.streaming.stream_manager import AgentWorkflow
from app.streaming.tool_management import ToolManager, ToolExecutionExtractor


@pytest.fixture
def mock_tool():
    """Create a mock tool for testing."""
    tool = AsyncMock()
    tool.name = "test_search_tool"
    tool.ainvoke = AsyncMock(return_value="Search result: Test data found")
    return tool


@pytest.fixture
def mock_failing_tool():
    """Create a mock tool that fails."""
    tool = AsyncMock()
    tool.name = "failing_tool"
    tool.ainvoke = AsyncMock(side_effect=ValueError("Invalid query"))
    return tool


class TestToolExecutionFlow:
    """Integration tests for full tool execution flow."""

    @pytest.mark.asyncio
    async def test_successful_tool_execution_flow(self, mock_tool):
        """Test complete flow: tool call -> execution -> metadata capture."""
        # Setup
        tools = [mock_tool]

        workflow = AgentWorkflow(
            llm=Mock(),
            tools=tools
        )

        # Create a tool call
        tool_call = Mock()
        tool_call.name = "test_search_tool"
        tool_call.id = "call_123"
        tool_call.args = {"query": "test query"}

        # Execute tool
        result_message = await workflow._execute_single_tool(tool_call)

        # Verify result is a ToolMessage
        assert isinstance(result_message, ToolMessage)
        assert result_message.name == "test_search_tool"
        assert result_message.tool_call_id == "call_123"

        # Verify metadata exists
        assert hasattr(result_message, 'additional_kwargs')
        metadata = result_message.additional_kwargs.get('tool_execution')
        assert metadata is not None

        # Verify metadata content
        assert metadata['tool_name'] == "test_search_tool"
        assert metadata['args'] == {"query": "test query"}
        assert metadata['status'] == "success"
        assert metadata['execution_time_ms'] > 0
        assert metadata['result_type'] in ["string", "json"]

        # Verify tool was called
        mock_tool.ainvoke.assert_called_once_with({"query": "test query"})

    @pytest.mark.asyncio
    async def test_failed_tool_execution_flow(self, mock_failing_tool):
        """Test error handling captures full error details."""
        # Setup
        tools = [mock_failing_tool]

        workflow = AgentWorkflow(
            llm=Mock(),
            tools=tools
        )

        # Create a tool call
        tool_call = Mock()
        tool_call.name = "failing_tool"
        tool_call.id = "call_error_123"
        tool_call.args = {"bad_param": "value"}

        # Execute tool (should handle error gracefully)
        result_message = await workflow._execute_single_tool(tool_call)

        # Verify error message created
        assert isinstance(result_message, ToolMessage)
        assert result_message.name == "failing_tool"

        # Verify error metadata
        metadata = result_message.additional_kwargs.get('tool_execution')
        assert metadata is not None
        assert metadata['status'] == "error"
        assert metadata['error_type'] == "ValueError"
        assert metadata['error_message'] == "Invalid query"
        assert 'stack_trace' in metadata
        assert metadata['execution_time_ms'] > 0

    @pytest.mark.asyncio
    async def test_tool_not_found_error(self):
        """Test handling when tool is not found."""
        # Setup with empty tools
        workflow = AgentWorkflow(
            llm=Mock(),
            tools=[]
        )

        # Create tool call for non-existent tool
        tool_call = Mock()
        tool_call.name = "nonexistent_tool"
        tool_call.id = "call_404"
        tool_call.args = {"param": "value"}

        # Execute
        result_message = await workflow._execute_single_tool(tool_call)

        # Verify error handling
        assert isinstance(result_message, ToolMessage)
        assert "not found" in result_message.content.lower()

        metadata = result_message.additional_kwargs.get('tool_execution')
        assert metadata['status'] == "error"


class TestMetadataPersistence:
    """Test that metadata persists through LangGraph checkpoints."""

    def test_tool_message_serialization(self):
        """Test that ToolMessage with metadata can be serialized."""
        # Create tool message with metadata
        tool_msg = ToolManager.create_tool_message(
            tool_name="persist_test",
            tool_id="persist_id",
            result={"data": "test"},
            args={"input": "value"},
            execution_time=0.123,
            status="success"
        )

        # Verify metadata is attached
        assert hasattr(tool_msg, 'additional_kwargs')
        metadata = tool_msg.additional_kwargs.get('tool_execution')
        assert metadata is not None

        # Verify can be converted to dict (serializable)
        msg_dict = tool_msg.dict()
        assert 'additional_kwargs' in msg_dict
        assert 'tool_execution' in msg_dict['additional_kwargs']


class TestToolExecutionSummary:
    """Test aggregating tool execution data."""

    def test_execution_summary_aggregation(self):
        """Test aggregating multiple tool executions."""
        # Create multiple tool messages
        tool_msg1 = ToolManager.create_tool_message(
            tool_name="tool_a",
            tool_id="id_1",
            result="result 1",
            args={"param": "a"},
            execution_time=0.100,
            status="success"
        )

        tool_msg2 = ToolManager.create_tool_message(
            tool_name="tool_b",
            tool_id="id_2",
            result="result 2",
            args={"param": "b"},
            execution_time=0.250,
            status="success"
        )

        tool_msg3 = ToolManager.create_tool_message(
            tool_name="tool_a",
            tool_id="id_3",
            result="error",
            args={"param": "c"},
            execution_time=0.050,
            status="error"
        )

        messages = [tool_msg1, tool_msg2, tool_msg3]

        # Get summary
        summary = ToolExecutionExtractor.get_tool_execution_summary(messages)

        # Verify aggregation
        assert len(summary['tool_results']) == 3
        assert summary['total_execution_time_ms'] == 400.0  # 100 + 250 + 50
        assert set(summary['tools_used']) == {"tool_a", "tool_b"}

        # Verify individual results preserved
        assert all('metadata' in result for result in summary['tool_results'])


class TestEventStreamingMetadata:
    """Test metadata in streaming events."""

    def test_tool_end_event_includes_metadata(self):
        """Test that tool end events include metadata."""
        from app.streaming.tool_management import ToolEventHandlers, ToolCallMonitor

        # Create a tool message with metadata
        tool_msg = ToolManager.create_tool_message(
            tool_name="stream_tool",
            tool_id="stream_id",
            result="streaming result",
            args={"query": "test"},
            execution_time=0.200,
            status="success"
        )

        # Create event mimicking LangGraph tool end event
        event = {
            "name": "stream_tool",
            "data": {
                "output": tool_msg
            }
        }

        monitor = ToolCallMonitor()
        monitor.start_tool_call("stream_tool")

        # Process event
        tool_event = ToolEventHandlers.handle_tool_end(
            event=event,
            session_id="test_session",
            monitor=monitor
        )

        # Verify event structure
        assert tool_event['type'] == "tool_response"
        assert 'content' in tool_event

        # Verify metadata in event
        response_data = tool_event['content']['parts'][0]['function_response']['response']
        assert 'metadata' in response_data
        assert response_data['metadata']['execution_time_ms'] == 200.0
        assert response_data['metadata']['status'] == "success"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

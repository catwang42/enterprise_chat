"""Tool execution analytics utilities."""

import logging

from app.storage.connection import DATABASE_URL
from app.streaming.tool_management import ToolExecutionExtractor

logger = logging.getLogger(__name__)


class ToolAnalytics:
    """Query tool execution data from LangGraph checkpoints."""

    @staticmethod
    async def get_session_tool_usage(thread_id: str) -> dict:
        """Get tool usage statistics for a session."""
        from app.storage.langgraph_connection import CustomAsyncPostgresSaver

        try:
            postgres_url = DATABASE_URL.replace("postgresql+psycopg://", "postgresql://")

            async with CustomAsyncPostgresSaver.from_conn_string(postgres_url) as checkpointer:
                state = await checkpointer.aget({"configurable": {"thread_id": thread_id}})

                if not state or "messages" not in state.values:
                    return {"error": "No session data found"}

                messages = state.values["messages"]
                return ToolExecutionExtractor.get_tool_execution_summary(messages)

        except Exception as e:
            logger.error("Error retrieving tool usage: %s", e)
            return {"error": str(e)}

    @staticmethod
    async def get_tool_performance_metrics(thread_id: str, tool_name: str) -> dict:
        """Get performance metrics for specific tool."""
        summary = await ToolAnalytics.get_session_tool_usage(thread_id)

        if "error" in summary:
            return summary

        tool_results = [
            r for r in summary["tool_results"]
            if r["tool_name"] == tool_name
        ]

        if not tool_results:
            return {"error": f"No executions found for {tool_name}"}

        execution_times = [
            r["metadata"].get("execution_time_ms", 0)
            for r in tool_results
        ]

        return {
            "tool_name": tool_name,
            "execution_count": len(tool_results),
            "avg_execution_time_ms": sum(execution_times) / len(execution_times) if execution_times else 0,
            "min_execution_time_ms": min(execution_times) if execution_times else 0,
            "max_execution_time_ms": max(execution_times) if execution_times else 0,
            "total_execution_time_ms": sum(execution_times)
        }

import logging
from typing import Annotated

from langchain_core.messages import ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import InjectedToolArg, tool

logger = logging.getLogger(__name__)


@tool
async def retrieve_compacted_content(
    tool_call_id: str,
    config: Annotated[RunnableConfig, InjectedToolArg] = None,
) -> str:
    """Retrieve the full original content of a compacted tool response.

    When a previous tool response was too large, it was compacted to save context space.
    Use this when you see a compacted/truncated tool response and need the full original
    content to answer the user's question accurately.

    Args:
        tool_call_id: The tool_call_id of the compacted tool response to retrieve.
    """
    messages = config.get("configurable", {}).get("_messages", []) if config else []
    if not messages:
        return "Error: Message history not available."

    for msg in messages:
        if (
            isinstance(msg, ToolMessage)
            and msg.tool_call_id == tool_call_id
            and msg.additional_kwargs.get("tool_execution", {}).get("was_compacted")
        ):
            artifact = msg.artifact
            if artifact:
                return str(artifact)
            return "Error: This message was marked as compacted but the original content was not preserved."

    for msg in messages:
        if isinstance(msg, ToolMessage) and msg.tool_call_id == tool_call_id:
            return "This tool response was not compacted. The content shown is already the full response."

    return f"Error: No tool response found with tool_call_id '{tool_call_id}'."

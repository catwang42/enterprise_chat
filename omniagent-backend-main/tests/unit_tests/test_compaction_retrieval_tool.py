import pytest
from langchain_core.messages import ToolMessage

from app.tools.compaction_retrieval_tool import retrieve_compacted_content


def _make_config(messages: list) -> dict:
    return {"configurable": {"_messages": messages}}


def _make_compacted_tool_message(tool_call_id: str, compacted_content: str, original_content: str) -> ToolMessage:
    msg = ToolMessage(
        content=compacted_content,
        name="some_tool",
        tool_call_id=tool_call_id,
        id="msg-1",
        artifact=original_content,
    )
    msg.additional_kwargs = {"tool_execution": {"was_compacted": True, "original_length": len(original_content)}}
    return msg


def _make_normal_tool_message(tool_call_id: str, content: str) -> ToolMessage:
    return ToolMessage(content=content, name="some_tool", tool_call_id=tool_call_id, id="msg-2")


class TestRetrieveCompactedContent:

    @pytest.mark.asyncio
    async def test_retrieves_artifact_for_compacted_message(self):
        original = "full original content " * 100
        msg = _make_compacted_tool_message("tc-1", "truncated...", original)
        config = _make_config([msg])

        result = await retrieve_compacted_content.ainvoke({"tool_call_id": "tc-1"}, config=config)
        assert result == original

    @pytest.mark.asyncio
    async def test_not_compacted_message(self):
        msg = _make_normal_tool_message("tc-2", "small response")
        config = _make_config([msg])

        result = await retrieve_compacted_content.ainvoke({"tool_call_id": "tc-2"}, config=config)
        assert "not compacted" in result

    @pytest.mark.asyncio
    async def test_tool_call_id_not_found(self):
        msg = _make_normal_tool_message("tc-3", "some content")
        config = _make_config([msg])

        result = await retrieve_compacted_content.ainvoke({"tool_call_id": "tc-nonexistent"}, config=config)
        assert "No tool response found" in result

    @pytest.mark.asyncio
    async def test_compacted_but_no_artifact(self):
        msg = ToolMessage(content="truncated...", name="some_tool", tool_call_id="tc-4", id="msg-4")
        msg.additional_kwargs = {"tool_execution": {"was_compacted": True, "original_length": 5000}}
        config = _make_config([msg])

        result = await retrieve_compacted_content.ainvoke({"tool_call_id": "tc-4"}, config=config)
        assert "not preserved" in result

    @pytest.mark.asyncio
    async def test_no_messages_available(self):
        config = {"configurable": {}}

        result = await retrieve_compacted_content.ainvoke({"tool_call_id": "tc-5"}, config=config)
        assert "not available" in result

    @pytest.mark.asyncio
    async def test_no_config(self):
        result = await retrieve_compacted_content.ainvoke({"tool_call_id": "tc-6"}, config=None)
        assert "not available" in result

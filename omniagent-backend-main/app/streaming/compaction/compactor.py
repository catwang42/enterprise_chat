import logging

from langchain_core.messages import ToolMessage

from .strategy import CompactionStrategy

logger = logging.getLogger(__name__)


class ToolResultCompactor:
    """Orchestrates compaction of old ToolMessages in a message list."""

    def __init__(self, strategy: CompactionStrategy, threshold: int = 3000):
        self._strategy = strategy
        self._threshold = threshold

    async def compact_messages(self, messages: list) -> tuple[list, int]:
        """Compact ToolMessages that exceed the threshold.

        Returns:
            (updated_messages, estimated_tokens_saved)
        """
        tool_messages = [(i, m) for i, m in enumerate(messages) if isinstance(m, ToolMessage)]
        logger.debug(
            "Compaction scan: %d total messages, %d are ToolMessages, threshold=%d",
            len(messages), len(tool_messages), self._threshold,
        )
        for i, m in tool_messages:
            content_len = len(str(m.content))
            already_compacted = m.additional_kwargs.get("tool_execution", {}).get("was_compacted", False)
            logger.debug(
                "  ToolMessage[%d] name=%s content_len=%d compacted=%s",
                i, m.name, content_len, already_compacted,
            )

        candidates = [
            (i, m)
            for i, m in tool_messages
            if len(str(m.content)) > self._threshold
            and not m.additional_kwargs.get("tool_execution", {}).get("was_compacted")
        ]

        if not candidates:
            logger.debug("No compaction candidates found")
            return messages, 0

        updated = list(messages)
        total_saved = 0

        # Build lookup of tool_call_id -> args from AIMessages for retrieval responses
        from langchain_core.messages import AIMessage
        retrieval_sources: dict[str, str] = {}
        for m in messages:
            if isinstance(m, AIMessage) and hasattr(m, "tool_calls"):
                for tc in m.tool_calls:
                    if tc.get("name") == "retrieve_compacted_content":
                        retrieval_sources[tc["id"]] = tc.get("args", {}).get("tool_call_id", "")

        for idx, msg in candidates:
            original_content = str(msg.content)
            is_retrieval_response = msg.name == "retrieve_compacted_content"

            if is_retrieval_response:
                # Point back to the original tool response instead of creating a retrieval chain
                source_tool_call_id = retrieval_sources.get(msg.tool_call_id, "")
                compact_content = (
                    f"[Previously retrieved content from tool_call_id='{source_tool_call_id}'. "
                    f"Use retrieve_compacted_content tool with that tool_call_id to get it again.]"
                )
            else:
                compact_content = await self._strategy.compact(original_content, msg.name or "unknown", msg.tool_call_id or "")

            chars_saved = len(original_content) - len(compact_content)
            total_saved += chars_saved // 4  # rough token estimate

            compacted = ToolMessage(
                content=compact_content,
                name=msg.name,
                tool_call_id=msg.tool_call_id,
                id=msg.id,
                artifact=None if is_retrieval_response else original_content,
            )
            compacted.additional_kwargs = {**msg.additional_kwargs}
            compacted.additional_kwargs.setdefault("tool_execution", {})
            compacted.additional_kwargs["tool_execution"]["was_compacted"] = True
            compacted.additional_kwargs["tool_execution"]["original_length"] = len(original_content)

            updated[idx] = compacted

        logger.info("Compacted %d tool messages (~%d tokens saved)", len(candidates), total_saved)
        return updated, total_saved

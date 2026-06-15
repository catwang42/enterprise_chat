import logging

logger = logging.getLogger(__name__)


class RetrievalHintCompactionStrategy:
    """Replaces content with a hint to use the retrieve_compacted_content tool."""

    async def compact(self, content: str, tool_name: str, tool_call_id: str = "") -> str:
        original_len = len(content)
        result = f"[Content compacted — {original_len} chars. Use retrieve_compacted_content tool with tool_call_id='{tool_call_id}' to get full content.]"
        logger.info("Compacted %s: %d → %d chars", tool_name, original_len, len(result))
        return result

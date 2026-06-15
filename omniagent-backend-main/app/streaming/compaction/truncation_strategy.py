import logging

logger = logging.getLogger(__name__)


class TruncationCompactionStrategy:
    """Zero-cost compaction via smart truncation. Preserves structure."""

    def __init__(self, head_chars: int = 500, tail_chars: int = 200, head_lines: int = 10, tail_lines: int = 3):
        self.head_chars = head_chars
        self.tail_chars = tail_chars
        self.head_lines = head_lines
        self.tail_lines = tail_lines

    async def compact(self, content: str, tool_name: str, tool_call_id: str = "") -> str:
        original_len = len(content)
        stripped = content.strip()

        # JSON: keep opening structure + tail
        if stripped.startswith(("{", "[")):
            head = content[: self.head_chars]
            tail = content[-self.tail_chars :]
            result = f"{head}\n\n... [{original_len} chars total] ...\n\n{tail}"
            logger.info("Truncated [json] %s: %d → %d chars", tool_name, original_len, len(result))
            return result

        # Line-based: keep first N + last N lines
        lines = content.split("\n")
        if len(lines) > self.head_lines + self.tail_lines:
            head_section = "\n".join(lines[: self.head_lines])
            tail_section = "\n".join(lines[-self.tail_lines :])
            result = (
                f"{head_section}\n\n"
                f"... [{len(lines)} lines, {original_len} chars total] ...\n\n"
                f"{tail_section}"
            )
            logger.info("Truncated [lines] %s: %d → %d chars", tool_name, original_len, len(result))
            return result

        # Generic fallback
        result = content[: self.head_chars] + f"\n\n... [truncated from {original_len} chars]"
        logger.info("Truncated [generic] %s: %d → %d chars", tool_name, original_len, len(result))
        return result

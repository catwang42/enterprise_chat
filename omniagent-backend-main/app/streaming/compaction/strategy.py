from typing import Protocol


class CompactionStrategy(Protocol):
    async def compact(self, content: str, tool_name: str, tool_call_id: str = "") -> str: ...

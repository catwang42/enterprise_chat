"""Internal utilities for token usage extraction shared across providers.

Kept separate from router.py to avoid circular imports — router.py imports providers
at module level, so providers can't import from router.py.
"""
from typing import Any


def read_usage_field(obj: Any, key: str, default: int = 0) -> int:
    """
    Read a field from LangChain usage data, handling both dict and object shapes.

    LangChain's `usage_metadata` is a TypedDict (plain dict at runtime) in recent
    versions, so `getattr` returns the default for dict keys. Older versions or some
    wrappers may expose it as an object. This helper covers both.
    """
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)

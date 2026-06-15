"""
HubbleSession — a per-user session wrapper around the Hubble MCP connection.

Connects once when constructed, holds the MCP client and tools for the lifetime
of the session, and exposes the same query helpers as hubble_utils but without
reconnecting on every call.

Typical usage in a non-chat brick route:

    async with await HubbleSession.create(session_id) as h:
        schemas = await h.list_schemas("hive")
        tables  = await h.list_tables("hive", "my_db")
        result  = await h.inspect_query("SELECT * FROM hive.my_db.orders LIMIT 100")

Or manually:

    h = await HubbleSession.create(session_id)
    try:
        ...
    finally:
        await h.disconnect()
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import numpy as np

from app.utils.hubble_utils import (
    _execute_with_abort,
    _get_presto_tool,
    _unwrap_exception,
    connect_to_hubble,
    parse_hubble_result,
)

logger = logging.getLogger(__name__)

_RETRYABLE_GATEWAY_ERRORS = ("502", "503", "504", "Bad Gateway", "Service Unavailable", "Gateway Timeout")


class HubbleSession:
    """
    Stateful Hubble MCP session for non-chat bricks.

    Connect once via ``HubbleSession.create(session_id)``, then call query
    methods as many times as needed.  Call ``disconnect()`` (or use as an
    async context manager) to release the underlying MCP connection.
    """

    def __init__(self, session_id: str | None) -> None:
        self._session_id = session_id
        self._client: Any = None
        self._tools: list = []
        self._presto_tool: Any = None

    # -------------------------------------------------------------------------
    # Construction
    # -------------------------------------------------------------------------

    @classmethod
    async def create(cls, session_id: str | None) -> HubbleSession:
        """Resolve the Hubble token, connect, and return a ready session."""
        instance = cls(session_id)
        await instance.connect()
        return instance

    async def connect(self) -> None:
        """Open the MCP connection and cache client + tools on this instance."""
        self._client, self._tools = await connect_to_hubble(self._session_id)
        self._presto_tool = _get_presto_tool(self._tools)
        logger.info("HubbleSession connected — %d tools available", len(self._tools))

    async def disconnect(self) -> None:
        """Release the MCP client connection."""
        if self._client and hasattr(self._client, "cleanup"):
            await self._client.cleanup()
            logger.info("HubbleSession disconnected")
        self._client = None
        self._tools = []
        self._presto_tool = None

    # -------------------------------------------------------------------------
    # Async context manager support
    # -------------------------------------------------------------------------

    async def __aenter__(self) -> HubbleSession:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.disconnect()

    # -------------------------------------------------------------------------
    # Core query execution
    # -------------------------------------------------------------------------

    async def run_query(
        self,
        query: str,
        *,
        timeout: float = 300.0,
        abort_signal: dict | None = None,
        max_retries: int = 2,
        limit: int | None = None,
    ) -> Any:
        """
        Execute a Presto query using the already-connected session.

        Same retry and abort-signal semantics as the standalone
        ``run_presto_query`` in hubble_utils, but reuses the persistent
        MCP connection instead of opening a new one per call.
        """
        if self._presto_tool is None:
            raise RuntimeError("HubbleSession is not connected — call connect() first")

        if abort_signal and abort_signal.get("aborted"):
            logger.info("HubbleSession query aborted before starting")
            return {"aborted": True, "query": query}

        retry_delay = 1.0
        result: Any = None

        for attempt in range(max_retries + 1):
            if attempt > 0:
                logger.info("Retrying query, attempt %d/%d", attempt + 1, max_retries + 1)
                await asyncio.sleep(retry_delay * attempt)

            if abort_signal and abort_signal.get("aborted"):
                logger.info("HubbleSession query aborted before attempt %d", attempt + 1)
                return {"aborted": True, "query": query}

            try:
                tool_args: dict = {"query": query}
                if limit is not None:
                    tool_args["limit"] = limit

                if abort_signal is not None:
                    result = await asyncio.wait_for(
                        _execute_with_abort(self._presto_tool, query, abort_signal, extra_args=tool_args),
                        timeout=timeout,
                    )
                else:
                    result = await asyncio.wait_for(
                        self._presto_tool.ainvoke(tool_args),
                        timeout=timeout,
                    )
                logger.info("HubbleSession query succeeded on attempt %d", attempt + 1)
                return result

            except (asyncio.TimeoutError, ConnectionError, OSError) as retry_err:
                logger.warning(
                    "HubbleSession query attempt %d failed (%s): %s",
                    attempt + 1, type(retry_err).__name__, retry_err,
                )
                if attempt < max_retries:
                    continue
                logger.error("All %d HubbleSession query attempts failed", max_retries + 1)
                raise

            except BaseExceptionGroup as eg:
                detail = _unwrap_exception(eg)
                if attempt < max_retries and any(s in detail for s in _RETRYABLE_GATEWAY_ERRORS):
                    logger.warning(
                        "HubbleSession MCP gateway error on attempt %d (will retry): %s",
                        attempt + 1, detail,
                    )
                    continue
                logger.error("HubbleSession query TaskGroup error: %s", detail)
                raise RuntimeError(detail) from eg

        return result

    # -------------------------------------------------------------------------
    # Schema / table discovery
    # -------------------------------------------------------------------------

    async def list_schemas(self, catalog: str, *, timeout: float = 300.0) -> list[str]:
        """Return schema names for the given catalog."""
        raw = await self.run_query(f"SHOW SCHEMAS FROM {catalog}", timeout=timeout)
        rows = parse_hubble_result(raw)
        if not rows:
            return []
        first_key = next(iter(rows[0].keys()), None)
        if not first_key:
            return []
        return [
            str(row[first_key]).strip()
            for row in rows
            if row.get(first_key) not in (None, "")
        ]

    async def list_tables(
        self, catalog: str, schema: str, *, timeout: float = 300.0
    ) -> list[str]:
        """Return table names for the given catalog.schema."""
        raw = await self.run_query(f"SHOW TABLES FROM {catalog}.{schema}", timeout=timeout)
        rows = parse_hubble_result(raw)
        if not rows:
            return []
        first_key = next(iter(rows[0].keys()), None)
        if not first_key:
            return []
        return [
            str(row[first_key]).strip()
            for row in rows
            if row.get(first_key) not in (None, "")
        ]

    # -------------------------------------------------------------------------
    # Higher-level helpers
    # -------------------------------------------------------------------------

    async def inspect_query(
        self,
        query: str,
        *,
        timeout: float = 120.0,
        preview_rows: int = 20,
    ) -> dict:
        """Run a query and return ``{columns, preview, row_count}``."""
        raw = await self.run_query(query, timeout=timeout)

        if isinstance(raw, str) and (
            raw.startswith("Error executing query:") or "TABLE_NOT_FOUND" in raw
        ):
            raise RuntimeError(raw[:500])

        rows = parse_hubble_result(raw)
        if not rows:
            return {"columns": [], "preview": [], "row_count": 0}

        return {
            "columns": list(rows[0].keys()),
            "preview": rows[:preview_rows],
            "row_count": len(rows),
        }

    async def fetch_column(self, config: dict, *, timeout: float = 300.0) -> dict:
        """
        Run a query from a connector config and return numeric column statistics.

        Config keys: ``query`` (required), ``column`` (optional — defaults to
        the first numeric column found).

        Returns ``{column: [float, ...], stats: {...}, columns: [...]}``.
        """
        query = config.get("query", "")
        col_name = config.get("column", "")

        raw = await self.run_query(query, timeout=timeout)

        if isinstance(raw, str) and raw.startswith("Error"):
            raise RuntimeError(raw[:500])

        rows = parse_hubble_result(raw)
        if not rows:
            return {"column": [], "stats": {}, "columns": []}

        columns = list(rows[0].keys())
        col_map = {c.lower(): c for c in columns}
        actual_col = col_map.get(col_name.lower()) if col_name else None

        if not actual_col:
            if col_name:
                logger.warning(
                    "Column '%s' not in result %s — falling back to first numeric column",
                    col_name, columns,
                )
            for c in columns:
                try:
                    float(rows[0].get(c))  # type: ignore[arg-type]
                    actual_col = c
                    break
                except (TypeError, ValueError):
                    continue
            if not actual_col:
                actual_col = columns[0]
            logger.info("Auto-selected column: %s", actual_col)

        arr: list[float] = []
        for row in rows:
            v = row.get(actual_col)
            if v is not None:
                try:
                    arr.append(float(v))
                except (TypeError, ValueError):
                    pass

        stats: dict = {}
        if arr:
            np_arr = np.array(arr, dtype=float)
            stats = {
                "count": len(arr),
                "mean": float(np.mean(np_arr)),
                "std": float(np.std(np_arr)),
                "min": float(np.min(np_arr)),
                "max": float(np.max(np_arr)),
            }

        return {"column": arr, "stats": stats, "columns": columns}

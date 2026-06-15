"""
Hubble MCP utilities — shared across the analytics portal.

Provides a standardised interface for running Presto queries via the Hubble
MCP server. Any non-chat app (Monte, Funnelytics, Comms Compass, etc.) can
import from here instead of reimplementing connection and execution logic.

Public API
----------
connect_to_hubble(session_id)
    Resolve a Hubble token and return a connected (client, tools) pair.

run_presto_query(query, session_id, *, timeout, abort_signal, max_retries)
    Full end-to-end: authenticate → connect → execute → return raw result.

parse_hubble_result(raw)
    Parse the raw MCP tool output (JSON / Markdown table / CSV) into a list
    of row dicts.

inspect_query_via_hubble(query, session_id)
    Run a query and return {columns, preview, row_count}.

fetch_column_via_hubble(config, session_id)
    Run a query from a connector config dict and return {column, stats, columns}
    (Monte-style numeric column statistics).
"""

from __future__ import annotations

import asyncio
import csv
import io
import json
import logging
import re
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)
_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

# ─────────────────────────────────────────────────────────────────────────────
# Internal helpers
# ─────────────────────────────────────────────────────────────────────────────


async def _resolve_hubble_token(session_id: str | None) -> str:
    """
    Resolve a Hubble Bearer token.

    Tries OIDC token exchange first; falls back to the static
    ``hubble_token`` config value if exchange is unavailable.

    Raises:
        RuntimeError: If neither source yields a token.
    """
    from app.agents.services.mcp_auth_service import MCPAuthService
    from app.core.config import app_config

    token = await MCPAuthService.get_hubble_token(session_id)
    if token:
        logger.info("Using OIDC-exchanged Hubble token")
        return token

    if app_config.hubble_token:
        logger.info("OIDC unavailable — falling back to static HUBBLE_TOKEN config")
        return app_config.hubble_token

    raise RuntimeError(
        "No Hubble token available — sign in or set HUBBLE_TOKEN in config"
    )


def _unwrap_exception(exc: BaseException) -> str:
    """Unwrap the root cause from ExceptionGroup / TaskGroup wrappers."""
    if isinstance(exc, BaseExceptionGroup):
        for sub in exc.exceptions:
            return _unwrap_exception(sub)
    return f"{type(exc).__name__}: {exc}"


# ─────────────────────────────────────────────────────────────────────────────
# Connection
# ─────────────────────────────────────────────────────────────────────────────


async def connect_to_hubble(session_id: str | None) -> tuple[Any, list]:
    """
    Authenticate and connect to the Hubble MCP server.

    Args:
        session_id: OIDC session cookie value (may be None; falls back to
                    static token config).

    Returns:
        ``(client, tools)`` — a live ``MultiServerMCPClient`` instance and
        the list of MCP tools it exposes.

    Raises:
        RuntimeError: If the token cannot be resolved or the connection fails.
    """
    from app.core.config import app_config
    from langchain_mcp_adapters.client import MultiServerMCPClient

    hubble_token = await _resolve_hubble_token(session_id)

    if not app_config.mcp_hubble_url:
        raise RuntimeError("Hubble MCP URL not configured (mcp_hubble_url)")

    url = f"{app_config.mcp_hubble_url}/mcp/"
    logger.info("Connecting to Hubble MCP at %s", url)

    server_config = {
        "hubble": {
            "url": url,
            "transport": "streamable_http",
            "headers": {"Authorization": f"Bearer {hubble_token}"},
        }
    }

    try:
        client = MultiServerMCPClient(server_config)
        tools = await client.get_tools()
        logger.info("Hubble MCP connected — %d tools available", len(tools))
        return client, tools
    except BaseException as exc:
        detail = _unwrap_exception(exc)
        logger.error("Hubble MCP connection error: %s", detail)
        raise RuntimeError(detail) from exc


def _get_presto_tool(tools: list) -> Any:
    """
    Find the ``run_presto_query`` tool in a tools list.

    Raises:
        RuntimeError: If the tool is not present.
    """
    tool = next(
        (t for t in tools if getattr(t, "name", "") == "run_presto_query"), None
    )
    if not tool:
        raise RuntimeError("run_presto_query tool not available in Hubble MCP")
    return tool


# ─────────────────────────────────────────────────────────────────────────────
# Query execution
# ─────────────────────────────────────────────────────────────────────────────


async def run_presto_query(
    query: str,
    session_id: str | None,
    *,
    timeout: float = 300.0,
    abort_signal: dict | None = None,
    max_retries: int = 2,
    limit: int | None = None,
) -> Any:
    """
    Execute a Presto query via Hubble MCP and return the raw tool output.

    This is the canonical execution path shared by all non-chat apps. It
    handles token resolution, connection, tool lookup, abort-signal checking,
    retry with exponential back-off, and timeout.

    Args:
        query: SQL SELECT statement to execute.
        session_id: OIDC session cookie value for token resolution.
        timeout: Per-attempt timeout in seconds (default 300 s / 5 min).
        abort_signal: Optional mutable dict; if ``{"aborted": True}`` is set
                      while the query is running the task is cancelled and an
                      aborted result dict is returned.
        max_retries: Number of additional attempts on transient errors
                     (TimeoutError, ConnectionError, OSError). Default 2.

    Returns:
        Raw MCP tool output (string, list, or dict depending on Hubble version).
        On abort: returns a structured ``{"aborted": True, ...}`` dict.

    Raises:
        RuntimeError: If token resolution or connection fails.
        HTTPException / other: Propagated from the MCP layer on non-retryable
                               failures.
    """
    if abort_signal and abort_signal.get("aborted"):
        logger.info("Hubble query aborted before starting")
        return {"aborted": True, "query": query}

    client, tools = await connect_to_hubble(session_id)
    presto_tool = _get_presto_tool(tools)

    retry_delay = 1.0
    result: Any = None

    try:
        for attempt in range(max_retries + 1):
            if attempt > 0:
                logger.info(
                    "Retrying Hubble query, attempt %d/%d", attempt + 1, max_retries + 1
                )
                await asyncio.sleep(retry_delay * attempt)

            if abort_signal and abort_signal.get("aborted"):
                logger.info("Hubble query aborted before attempt %d", attempt + 1)
                return {"aborted": True, "query": query}

            try:
                tool_args: dict = {"query": query}
                if limit is not None:
                    tool_args["limit"] = limit
                if abort_signal is not None:
                    result = await asyncio.wait_for(
                        _execute_with_abort(presto_tool, query, abort_signal, extra_args=tool_args),
                        timeout=timeout,
                    )
                else:
                    result = await asyncio.wait_for(
                        presto_tool.ainvoke(tool_args),
                        timeout=timeout,
                    )
                logger.info("Hubble query succeeded on attempt %d", attempt + 1)
                break

            except (asyncio.TimeoutError, ConnectionError, OSError) as retry_err:
                logger.warning(
                    "Hubble query attempt %d failed (%s): %s",
                    attempt + 1, type(retry_err).__name__, retry_err,
                )
                if attempt < max_retries:
                    continue
                logger.error(
                    "All %d Hubble query attempts failed", max_retries + 1
                )
                raise
            except BaseExceptionGroup as eg:
                # asyncio.TaskGroup (used internally by the MCP client) raises
                # ExceptionGroup on sub-task failure.  Unwrap to the root cause
                # so callers receive a readable error rather than the opaque
                # "unhandled errors in a TaskGroup" wrapper.
                detail = _unwrap_exception(eg)
                # 502 / 503 / 504 from the MCP gateway are transient — retry
                # with the same back-off logic used for network errors.
                _RETRYABLE = ("502", "503", "504", "Bad Gateway", "Service Unavailable", "Gateway Timeout")
                if attempt < max_retries and any(s in detail for s in _RETRYABLE):
                    logger.warning(
                        "Hubble MCP gateway error on attempt %d (will retry): %s",
                        attempt + 1, detail,
                    )
                    continue
                logger.error("Hubble query TaskGroup error: %s", detail)
                raise RuntimeError(detail) from eg
    finally:
        if hasattr(client, "cleanup"):
            await client.cleanup()

    return result


async def _execute_with_abort(
    tool: Any, query: str, abort_signal: dict, extra_args: dict | None = None
) -> Any:
    """
    Run a presto tool invocation, polling abort_signal every 100 ms.

    Returns the tool result, or an aborted-result dict if the signal fires.
    """
    tool_args = extra_args if extra_args is not None else {"query": query}
    query_task = asyncio.create_task(tool.ainvoke(tool_args))

    while not query_task.done():
        if abort_signal.get("aborted"):
            logger.info("Hubble query abort signal received — cancelling task")
            query_task.cancel()
            try:
                await query_task
            except asyncio.CancelledError:
                pass
            return {"aborted": True, "query": query}
        await asyncio.sleep(0.1)

    try:
        result = await query_task
        if abort_signal.get("aborted"):
            logger.info("Hubble query completed but abort was set — treating as aborted")
            return {"aborted": True, "query": query}
        return result
    except asyncio.CancelledError:
        return {"aborted": True, "query": query}


# ─────────────────────────────────────────────────────────────────────────────
# Result parsing
# ─────────────────────────────────────────────────────────────────────────────


def parse_hubble_result(raw: Any) -> list[dict[str, Any]]:
    """
    Parse the raw output of ``run_presto_query`` into a list of row dicts.

    Hubble MCP may return:
    - A list of dicts directly (newer versions).
    - A JSON string encoding a list.
    - A Markdown table (``| col | col |`` format).
    - A CSV string.

    Returns an empty list if parsing fails or the result is empty.
    """
    # Already parsed
    if isinstance(raw, list) and raw and isinstance(raw[0], dict):
        return raw

    if not isinstance(raw, str):
        return []

    # JSON
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return data
        return []
    except (json.JSONDecodeError, TypeError):
        pass

    # Markdown table
    lines = [line.strip() for line in raw.strip().splitlines() if line.strip()]
    md_lines = [line for line in lines if line.startswith("|")]
    if len(md_lines) >= 3:
        # Strip the leading/trailing `|` before splitting so we get exactly one
        # element per column even when the table is non-padded (e.g. Hubble
        # returns `|---|` separators shorter than the data rows).  The old
        # position-based slicer assumed fixed-width columns which caused
        # adjacent column pipes to bleed into cell values as literal `|`.
        headers = [c.strip() for c in md_lines[0].strip("|").split("|")]
        rows: list[dict[str, Any]] = []

        n = len(headers)
        for line in md_lines[2:]:  # md_lines[1] is the separator row — skip it
            cells = [c.strip() for c in line.strip("|").split("|")]
            if not cells:
                continue
            if len(cells) > n:
                # A cell value contains `|` — extra splits appear as extra cells.
                # Truncate to N: the excess is part of the last split cell's value.
                cells = cells[:n]
            elif len(cells) < n:
                # Trailing empty cells (NULL / empty columns) were stripped.
                cells += [""] * (n - len(cells))
            rows.append(dict(zip(headers, cells)))

        if rows:
            return rows

    # CSV
    try:
        reader = csv.reader(io.StringIO(raw))
        csv_rows = list(reader)
        if len(csv_rows) > 1:
            headers_csv = csv_rows[0]
            return [dict(zip(headers_csv, row)) for row in csv_rows[1:]]
    except Exception:
        pass

    return []


def _validate_identifier(name: str, label: str) -> str:
    cleaned = (name or "").strip()
    if not cleaned or not _IDENTIFIER_RE.fullmatch(cleaned):
        raise ValueError(f"Invalid {label}: {name!r}")
    return cleaned


# ─────────────────────────────────────────────────────────────────────────────
# Hubble GraphQL API
# ─────────────────────────────────────────────────────────────────────────────


def _hubble_graphql_token() -> str:
    """
    Return the Hubble Personal Access Token for GraphQL API calls.

    The GraphQL API uses PATs (generated via Hubble UI), not OIDC-exchanged
    tokens. The static HUBBLE_TOKEN in config is always used here.
    """
    from app.core.config import app_config

    if not app_config.hubble_token:
        raise RuntimeError(
            "HUBBLE_TOKEN not configured — set it in secret.ini to use the Hubble GraphQL API"
        )
    return app_config.hubble_token


async def _hubble_graphql(gql: str) -> dict:
    """POST a GraphQL query to the Hubble API and return parsed JSON."""
    import httpx
    from app.core.config import app_config

    if not app_config.hubble_graphql_url:
        raise RuntimeError(
            "HUBBLE_GRAPHQL_URL not configured — add it to your env ini file (dev.ini / stg.ini / prd.ini)"
        )

    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            app_config.hubble_graphql_url,
            headers={"Authorization": f"Bearer {_hubble_graphql_token()}"},
            json={"query": gql},
        )
        resp.raise_for_status()
        return resp.json()


async def list_schemas_via_hubble(
    session_id: str | None,
    *,
    search: str | None = None,
    limit: int = 50,
    force_refresh: bool = False,  # no-op: GraphQL has no local cache to invalidate
) -> list[str]:
    if not search or not search.strip():
        # No search term — return top Hive schemas ordered by relevance.
        gql = """
        {
          search(input: {
            type: CONTAINER,
            query: "*",
            count: %d,
            filters: [{ field: "typeNames", value: "Schema" }]
          }) {
            searchResults {
              entity { ... on Container { properties { name } platform { name } } }
            }
          }
        }
        """ % min(limit, 50)
        data = await _hubble_graphql(gql)
        seen: set[str] = set()
        results: list[str] = []
        for r in data.get("data", {}).get("search", {}).get("searchResults", []):
            name = (r.get("entity", {}).get("properties") or {}).get("name", "")
            platform = (r.get("entity", {}).get("platform") or {}).get("name", "")
            if name and "hive" in platform.lower() and name not in seen:
                seen.add(name)
                results.append(name)
        return results

    gql = """
    {
      autoComplete(input: { type: CONTAINER, query: %s, limit: %d }) {
        entities { ... on Container { properties { name } } }
      }
    }
    """ % (json.dumps(search.strip()), min(limit, 200))
    data = await _hubble_graphql(gql)
    seen_search: set[str] = set()
    results_search: list[str] = []
    for entity in data.get("data", {}).get("autoComplete", {}).get("entities", []):
        name = (entity.get("properties") or {}).get("name", "")
        if name and name not in seen_search:
            seen_search.add(name)
            results_search.append(name)
    return sorted(results_search, key=str.lower)


async def list_tables_via_hubble(
    schema: str,
    session_id: str | None,
    *,
    search: str | None = None,
    limit: int = 500,
    force_refresh: bool = False,  # no-op: GraphQL has no local cache to invalidate
) -> list[str]:
    prefix = f"{schema}.{search or ''}"
    gql = """
    {
      autoComplete(input: { type: DATASET, query: %s, limit: %d }) {
        suggestions
      }
    }
    """ % (json.dumps(prefix), min(limit, 2000))
    data = await _hubble_graphql(gql)
    suggestions = data.get("data", {}).get("autoComplete", {}).get("suggestions", [])
    # Suggestions are "platform.schema.table" — extract just the table name.
    schema_dot = f"{schema}.".lower()
    tables: set[str] = set()
    for s in suggestions:
        idx = s.lower().find(schema_dot)
        if idx >= 0:
            table = s[idx + len(schema_dot):]
            if table:
                tables.add(table)
    return sorted(tables, key=str.lower)


# ─────────────────────────────────────────────────────────────────────────────
# Higher-level helpers
# ─────────────────────────────────────────────────────────────────────────────


async def inspect_query_via_hubble(
    query: str,
    session_id: str | None,
    *,
    timeout: float = 120.0,
    preview_rows: int = 20,
) -> dict:
    """
    Run a query via Hubble and return column metadata + a row preview.

    Args:
        query: SQL SELECT statement.
        session_id: OIDC session cookie value.
        timeout: Query timeout in seconds (default 120 s).
        preview_rows: Maximum number of rows to include in the preview.

    Returns:
        ``{"columns": [...], "preview": [...], "row_count": int}``

    Raises:
        RuntimeError: On connection or query failure.
    """
    raw = await run_presto_query(query, session_id, timeout=timeout)

    if isinstance(raw, str) and (
        raw.startswith("Error executing query:") or "TABLE_NOT_FOUND" in raw
    ):
        raise RuntimeError(raw[:500])

    rows = parse_hubble_result(raw)
    if not rows:
        return {"columns": [], "preview": [], "row_count": 0}

    columns = list(rows[0].keys())
    return {
        "columns": columns,
        "preview": rows[:preview_rows],
        "row_count": len(rows),
    }


async def _get_table_columns_via_graphql(schema: str, table: str) -> list[dict]:
    """
    Fetch column metadata using the Hubble GraphQL search API.
    Much faster than Presto DESCRIBE — uses the same PAT as schema/table listing.
    Returns a list of {name, type, extra, comment} dicts, or raises if not found.
    """
    gql = """
    {
      search(input: {
        type: DATASET,
        query: %s,
        count: 5
      }) {
        searchResults {
          entity {
            ... on Dataset {
              name
              schemaMetadata {
                fields {
                  fieldPath
                  nativeDataType
                  description
                }
              }
            }
          }
        }
      }
    }
    """ % json.dumps(f"{schema}.{table}")

    data = await _hubble_graphql(gql)
    results = (
        data.get("data", {}).get("search", {}).get("searchResults", [])
    )
    for r in results:
        entity = r.get("entity") or {}
        name = entity.get("name", "")
        if name == f"{schema}.{table}" or name == table:
            fields = (entity.get("schemaMetadata") or {}).get("fields", [])
            columns = []
            for f in fields:
                fp = f.get("fieldPath", "")
                if not fp:
                    continue
                # fieldPath format: "[version=2.0].[type=string].col_name"
                # Extract the last segment that doesn't start with '['
                segments = fp.split(".")
                col_name = next(
                    (s for s in reversed(segments) if s and not s.startswith("[")),
                    None,
                )
                if not col_name:
                    continue
                columns.append(
                    {
                        "name": col_name,
                        "type": str(f.get("nativeDataType") or "").lower(),
                        "extra": "",
                        "comment": f.get("description") or "",
                    }
                )
            if columns:
                return columns
    raise ValueError(f"Table {schema}.{table} not found via GraphQL")


async def get_table_definition_via_hubble(
    schema: str,
    table: str,
    session_id: str | None,
    *,
    timeout: float = 90.0,
) -> dict[str, Any]:
    safe_schema = _validate_identifier(schema, "schema")
    safe_table = _validate_identifier(table, "table")

    # Fast path: use the Hubble GraphQL API (same PAT as schema/table listing)
    try:
        columns = await _get_table_columns_via_graphql(safe_schema, safe_table)
        return {"schema": safe_schema, "table": safe_table, "columns": columns}
    except ValueError:
        # Table exists in Presto but hasn't been indexed in the Hubble catalog yet.
        logger.warning(
            "Table %s.%s not found in Hubble catalog index — falling back to Presto DESCRIBE",
            safe_schema,
            safe_table,
        )
    except Exception as gql_err:
        # Unexpected error (auth failure, network timeout, bad config, etc.).
        # Surface it loudly instead of silently triggering a slow Presto query.
        logger.error(
            "GraphQL column fetch failed for %s.%s (%s: %s) — falling back to Presto DESCRIBE",
            safe_schema,
            safe_table,
            type(gql_err).__name__,
            gql_err,
        )

    # Slow fallback: Presto DESCRIBE
    raw = await run_presto_query(
        f"DESCRIBE {safe_schema}.{safe_table}",
        session_id,
        timeout=timeout,
    )
    rows = parse_hubble_result(raw)
    normalized: list[dict[str, str]] = []
    for row in rows:
        key_map = {str(k).strip().lower(): k for k in row.keys()}
        name = str(
            row.get(key_map.get("column")) or row.get(key_map.get("col_name")) or ""
        ).strip()
        if not name or name.startswith("#"):
            continue
        col_type = str(
            row.get(key_map.get("type")) or row.get(key_map.get("data_type")) or ""
        ).strip()
        extra = str(row.get(key_map.get("extra")) or "").strip()
        comment = str(row.get(key_map.get("comment")) or "").strip()
        normalized.append(
            {
                "name": name,
                "type": col_type,
                "extra": extra,
                "comment": comment,
            }
        )

    return {
        "schema": safe_schema,
        "table": safe_table,
        "columns": normalized,
    }


async def fetch_column_via_hubble(
    config: dict,
    session_id: str | None,
    *,
    timeout: float = 300.0,
) -> dict:
    """
    Run a query from a connector config dict and return numeric column statistics.

    This is the Monte connector interface: reads ``config["query"]`` and
    ``config["column"]``, executes via Hubble, and returns summary stats
    plus the raw column values.

    Args:
        config: Connector config dict with keys ``query`` and optionally
                ``column`` (column name to extract; defaults to first numeric).
        session_id: OIDC session cookie value.
        timeout: Query timeout in seconds (default 300 s).

    Returns:
        ``{"column": [float, ...], "stats": {...}, "columns": [...]}``

    Raises:
        RuntimeError: On connection or query failure.
    """
    query = config.get("query", "")
    col_name = config.get("column", "")

    raw = await run_presto_query(query, session_id, timeout=timeout)

    if isinstance(raw, str) and raw.startswith("Error"):
        raise RuntimeError(raw[:500])

    rows = parse_hubble_result(raw)
    if not rows:
        return {"column": [], "stats": {}, "columns": []}

    columns = list(rows[0].keys())

    # Resolve the target column
    col_map = {c.lower(): c for c in columns}
    actual_col = col_map.get(col_name.lower()) if col_name else None

    if not actual_col:
        if col_name:
            logger.warning(
                "Column '%s' not in result %s — falling back to first numeric column",
                col_name, columns,
            )
        for c in columns:
            sample = rows[0].get(c)
            try:
                float(sample)  # type: ignore[arg-type]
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

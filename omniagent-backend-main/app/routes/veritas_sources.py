"""
Veritas — data source proxy endpoints.

All four ingestion modes feed a streaming CSV/Blob into the browser-side
DuckDB pipeline. Analytics-portal acts as a transient proxy only — data is
never written to disk or any database.

Endpoints
---------
POST /veritas/hubble/inspect  — size pre-flight for a Presto SQL query
POST /veritas/hubble/export   — stream full query result as CSV
POST /veritas/sheets/export   — stream a Google Sheet tab as CSV
POST /veritas/url/fetch       — proxy-fetch a remote CSV/Parquet URL
"""
from __future__ import annotations

import asyncio
import csv
import io
import logging
import re
from typing import AsyncGenerator

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/veritas", tags=["veritas-sources"])

_SHEETS_HUBBLE_SIZE_CAP = 200 * 1024 * 1024  # 200 MB
_URL_SIZE_CAP = 500 * 1024 * 1024  # 500 MB
_ALLOWED_CONTENT_TYPES = frozenset(
    {
        "text/csv",
        "text/plain",
        "application/octet-stream",
        "application/parquet",
        "application/vnd.apache.parquet",
    }
)
_ALLOWED_URL_RE = re.compile(r"^https?://", re.IGNORECASE)


# ─── Shared helpers ────────────────────────────────────────────────────────────


def _rows_to_csv_bytes(rows: list[dict]) -> bytes:
    """Serialise a list of row dicts to UTF-8 CSV bytes."""
    if not rows:
        return b""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


def _grid_to_csv_bytes(grid: list[list[str]]) -> bytes:
    """Serialise a row grid (list of lists) to UTF-8 CSV bytes."""
    if not grid:
        return b""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerows(grid)
    return buf.getvalue().encode("utf-8")


def _check_size(estimated_bytes: int, label: str, size_cap: int) -> None:
    """Raise HTTP 413 if estimated_bytes exceeds the provided size cap."""
    if estimated_bytes > size_cap:
        raise HTTPException(
            status_code=413,
            detail={
                "error": "size_limit_exceeded",
                "message": (
                    f"{label} is ~{estimated_bytes // (1024 * 1024)} MB "
                    f"— exceeds the {size_cap // (1024 * 1024)} MB limit."
                ),
                "estimated_bytes": estimated_bytes,
                "limit_bytes": size_cap,
            },
        )


def _chunked(data: bytes, chunk_size: int = 65536):
    """Yield data in fixed-size chunks for StreamingResponse."""
    for i in range(0, len(data), chunk_size):
        yield data[i : i + chunk_size]


# ─── Hubble inspect ────────────────────────────────────────────────────────────


class HubbleInspectRequest(BaseModel):
    query: str


@router.post("/hubble/inspect")
async def hubble_inspect(body: HubbleInspectRequest, request: Request):
    """
    Run a LIMIT-100 preview on a Presto query and estimate the full result size.

    When the user's query contains a SQL LIMIT clause, that value is used
    directly as the row-count estimate (reliable upper bound). Otherwise a
    COUNT(*) subquery is executed as a fallback. Returns columns, a 5-row
    preview, estimated total row count, and estimated_bytes.
    """
    from app.utils.hubble_utils import run_presto_query, parse_hubble_result

    query = body.query.strip().rstrip(";")
    if not query:
        raise HTTPException(status_code=400, detail="query is required")

    session_id = request.cookies.get("auth-session")

    limited_q = f"SELECT * FROM ({query}) _vp LIMIT 100"

    # Parse the SQL LIMIT from the user's query — used as the primary row-count
    # estimate because Hubble's internal execution cap (~10 K) makes COUNT(*)
    # subqueries unreliable for large tables.
    _limit_m = re.search(r"\blimit\s+(\d+)\b", query, re.IGNORECASE)
    user_sql_limit: int | None = int(_limit_m.group(1)) if _limit_m else None

    # Only run the COUNT query when the user wrote no SQL LIMIT, so Hubble's cap
    # doesn't skew the estimate.
    count_q = f"SELECT COUNT(*) AS _vc FROM ({query}) _vc_sub"

    try:
        if user_sql_limit is None:
            raw_preview, raw_count = await asyncio.gather(
                run_presto_query(limited_q, session_id, timeout=120.0),
                run_presto_query(count_q, session_id, timeout=120.0, limit=1_000_000),
            )
        else:
            raw_preview = await run_presto_query(limited_q, session_id, timeout=120.0)
            raw_count = None
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if isinstance(raw_preview, str) and raw_preview.startswith("Error"):
        raise HTTPException(status_code=400, detail=raw_preview[:500])

    rows = parse_hubble_result(raw_preview)
    if not rows:
        return {"columns": [], "preview": [], "row_count": 0, "estimated_bytes": 0}

    columns = list(rows[0].keys())

    # Resolve total row count for size estimation.
    # Priority: (1) user's SQL LIMIT — exact upper bound they requested;
    #           (2) COUNT query result — used only when no SQL LIMIT present;
    #           (3) preview row count — last resort.
    if user_sql_limit is not None:
        total_rows = user_sql_limit
    elif raw_count is not None:
        count_rows = parse_hubble_result(raw_count)
        total_rows = len(rows)
        if count_rows:
            raw_val = next(iter(count_rows[0].values()), None)
            try:
                total_rows = int(raw_val)  # type: ignore[arg-type]
            except (TypeError, ValueError):
                pass
    else:
        total_rows = len(rows)

    # Estimate total CSV bytes from sample avg bytes per row
    sample_bytes = len(_rows_to_csv_bytes(rows))
    avg_bytes_per_row = sample_bytes / len(rows)
    estimated_bytes = int(avg_bytes_per_row * total_rows)

    return {
        "columns": columns,
        "preview": rows[:5],
        "row_count": total_rows,
        "estimated_bytes": estimated_bytes,
    }


# ─── Hubble export ─────────────────────────────────────────────────────────────


class HubbleExportRequest(BaseModel):
    query: str


@router.post("/hubble/export")
async def hubble_export(body: HubbleExportRequest, request: Request):
    """Stream the full result of a Presto query as CSV."""
    from app.utils.hubble_utils import run_presto_query, parse_hubble_result

    query = body.query.strip().rstrip(";")
    if not query:
        raise HTTPException(status_code=400, detail="query is required")

    session_id = request.cookies.get("auth-session")

    # Derive a human-readable filename from the first table in the FROM clause,
    # e.g. "SELECT * FROM ocd_adw.d_passenger …" → "hubble_d_passenger.csv"
    _from_m = re.search(r"\bFROM\s+([\w.]+)", query, re.IGNORECASE)
    _table = (_from_m.group(1).split(".")[-1] if _from_m else "query").lower()
    export_filename = f"hubble_{_table}.csv"

    # Pass the SQL LIMIT to the Hubble tool — Hubble ignores SQL-level LIMIT
    # clauses and uses only the tool's limit parameter as the enforced row cap.
    _sql_limit_m = re.search(r"\blimit\s+(\d+)\b", query, re.IGNORECASE)
    tool_limit = int(_sql_limit_m.group(1)) if _sql_limit_m else 1_000_000

    try:
        raw = await run_presto_query(query, session_id, limit=tool_limit)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if isinstance(raw, str) and raw.startswith("Error"):
        raise HTTPException(status_code=400, detail=raw[:500])

    rows = parse_hubble_result(raw)
    # Clip to the SQL LIMIT — Hubble may return a few extra rows beyond the
    # requested tool limit due to internal batching.
    if _sql_limit_m:
        rows = rows[:tool_limit]
    logger.info(
        "veritas hubble_export: raw type=%s raw_len=%s parsed_rows=%d",
        type(raw).__name__,
        len(raw) if isinstance(raw, (str, list)) else "n/a",
        len(rows),
    )
    if not rows:
        return StreamingResponse(
            iter([b""]),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={export_filename}"},
        )

    csv_bytes = _rows_to_csv_bytes(rows)
    _check_size(len(csv_bytes), "Query result", _SHEETS_HUBBLE_SIZE_CAP)

    return StreamingResponse(
        _chunked(csv_bytes),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={export_filename}"},
    )


# ─── Sheets export ─────────────────────────────────────────────────────────────


class SheetsExportRequest(BaseModel):
    spreadsheet_id: str
    gid: int = 0
    access_token: str = ""  # optional — server-stored Drive token used as fallback


@router.get("/sheets/{spreadsheet_id}/tabs")
async def sheets_list_tabs(spreadsheet_id: str, request: Request):
    """List all worksheet tabs using server-side stored Google OAuth tokens."""
    from app.core.google_oauth_service import google_oauth_service
    from app.storage.google_tokens_repository import google_tokens_repository

    if not spreadsheet_id.strip():
        raise HTTPException(status_code=400, detail="spreadsheet_id is required")

    user_id: str | None = None
    session_id = request.cookies.get("auth-session")
    if session_id:
        try:
            from app.routes.oidc import oidc_auth_manager
            user_id = oidc_auth_manager.session_store.get_session_token(
                session_id, "username"
            )
        except Exception:
            pass
    if not user_id:
        user_id = request.session.get("user_id")
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")

    tokens = google_tokens_repository.get_tokens(user_id)
    if not tokens or not tokens.access_token:
        raise HTTPException(
            status_code=401,
            detail={
                "error": "google_auth_required",
                "message": "Google not connected.",
                "action": "connect",
            },
        )

    try:
        sheets_service = google_oauth_service.get_sheets_service(
            tokens.access_token, tokens.refresh_token
        )
        meta = (
            sheets_service.spreadsheets()
            .get(
                spreadsheetId=spreadsheet_id,
                fields="properties(title),sheets.properties(sheetId,title,index)",
            )
            .execute()
        )
        spreadsheet_name = (meta.get("properties") or {}).get("title", "")
        tabs = [
            {
                "gid": s["properties"]["sheetId"],
                "title": s["properties"]["title"],
                "index": s["properties"]["index"],
            }
            for s in meta.get("sheets", [])
        ]
        return {
            "spreadsheet_id": spreadsheet_id,
            "spreadsheet_name": spreadsheet_name,
            "tabs": tabs,
        }
    except Exception as exc:
        logger.error("Error listing sheet tabs for %s: %s", spreadsheet_id, exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/sheets/export")
async def sheets_export(body: SheetsExportRequest, request: Request):
    """
    Stream a Google Sheet tab as CSV.

    The browser may pass its own OAuth access token; if omitted the portal
    falls back to the server-stored Drive token for the current user
    (set during the Google Drive Picker OAuth flow).
    """
    from app.utils.google_drive_utils import fetch_gsheet_rows
    from app.utils.jwt_utils import get_username_from_request

    if not body.spreadsheet_id.strip():
        raise HTTPException(status_code=400, detail="spreadsheet_id is required")

    access_token: str | None = body.access_token.strip() or None
    user_id: str | None = None
    if not access_token:
        user_id = get_username_from_request(request)
        if not user_id:
            raise HTTPException(
                status_code=401,
                detail="No Google access token provided and session is not authenticated.",
            )

    try:
        grid = fetch_gsheet_rows(
            body.spreadsheet_id,
            body.gid,
            access_token=access_token,
            user_id=user_id,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    csv_bytes = _grid_to_csv_bytes(grid)
    _check_size(len(csv_bytes), "Google Sheet", _SHEETS_HUBBLE_SIZE_CAP)

    return StreamingResponse(
        _chunked(csv_bytes),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=sheets_export.csv"},
    )


# ─── URL proxy ─────────────────────────────────────────────────────────────────


class UrlFetchRequest(BaseModel):
    url: str


@router.post("/url/fetch")
async def url_fetch(body: UrlFetchRequest):
    """
    Proxy a remote CSV or Parquet URL through analytics-portal.

    Resolves browser CORS issues. Performs an HTTP HEAD check before streaming
    and blocks URLs that exceed 500 MB or have a disallowed content type.
    """
    url = body.url.strip()
    if not url:
        raise HTTPException(status_code=400, detail="url is required")
    if not _ALLOWED_URL_RE.match(url):
        raise HTTPException(status_code=400, detail="url must start with http:// or https://")

    # HEAD check — resolve size and content-type before streaming
    async with httpx.AsyncClient(follow_redirects=True, timeout=30) as client:
        try:
            head_resp = await client.head(url)
        except httpx.RequestError as exc:
            raise HTTPException(status_code=400, detail=f"Cannot reach URL: {exc}") from exc

    content_length = head_resp.headers.get("content-length")
    if content_length:
        try:
            _check_size(int(content_length), "Remote file", _URL_SIZE_CAP)
        except ValueError:
            pass

    raw_ct = (head_resp.headers.get("content-type") or "").lower()
    content_type = raw_ct.split(";")[0].strip()
    allowed = content_type in _ALLOWED_CONTENT_TYPES or url.lower().endswith(
        (".csv", ".parquet")
    )
    if not allowed:
        raise HTTPException(
            status_code=415,
            detail=(
                f"Unsupported content type '{content_type}'. "
                "Only CSV and Parquet URLs are supported."
            ),
        )

    output_filename = url.split("/")[-1].split("?")[0] or "download"

    async def _stream() -> AsyncGenerator[bytes, None]:
        total = 0
        async with httpx.AsyncClient(follow_redirects=True, timeout=300) as stream_client:
            async with stream_client.stream("GET", url) as resp:
                async for chunk in resp.aiter_bytes(chunk_size=65536):
                    total += len(chunk)
                    if total > _URL_SIZE_CAP:
                        # Headers are already sent at this point — abort the
                        # generator so the browser sees a truncated response
                        # and raises a network error.
                        logger.warning(
                            "veritas url/fetch: stream exceeded 500 MB cap at %d bytes — aborting",
                            total,
                        )
                        return
                    yield chunk

    return StreamingResponse(
        _stream(),
        media_type=content_type or "application/octet-stream",
        headers={"Content-Disposition": f"attachment; filename={output_filename}"},
    )

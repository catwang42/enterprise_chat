"""
Google Drive & Sheets utilities — shared across the analytics portal.

This module provides two capability groups:

**Group 1 — Drive file download & text extraction**
  Functions for downloading arbitrary files from Google Drive and extracting
  their text content for LLM context. Uses the Drive API v3 with server-stored
  OAuth tokens (from the OIDC / Google Drive picker flow).

  Public API:
    - download_google_drive_image(drive_link, user_id)
    - download_and_process_google_drive_file(drive_link, user_id, filename, mime_type)
    - extract_text_from_file_content(file_content, mime_type, filename)
    - get_google_workspace_mime_types()

**Group 2 — Sheets structured data access**
  Functions for fetching tabular row data from Google Sheets via the Sheets
  API v4. Supports three auth modes:

  • ``access_token`` provided directly (e.g. from frontend GIS sign-in or
    server-stored tokens resolved by the caller) — used by Monte connectors.
  • ``user_id`` only — looks up stored tokens via google_tokens_repository,
    uses the Sheets API with the ``spreadsheets`` scope already granted.
  • Public CSV / service-account fallback via HTTP.

  Public API:
    - fetch_gsheet_rows(spreadsheet_id, gid, *, access_token, user_id)
    - fetch_gsheet_column_stats(config, *, google_access_token, user_id)
    - inspect_gsheet(csv_url, google_access_token, user_id)
    - inspect_url(csv_url)                  ← backward-compat alias

  Low-level helpers (usable by other connectors):
    - gsheet_normalise_url(url)
    - gsheet_parse_spreadsheet_id(url)
    - gsheet_extract_gid(url)
"""

from __future__ import annotations

import csv
import io
import logging
import re
from pathlib import Path
from typing import Optional
from urllib.parse import quote

import httpx
import numpy as np

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────────────────────────────────────

_SHEETS_API = "https://sheets.googleapis.com/v4/spreadsheets"

_DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)

# ─────────────────────────────────────────────────────────────────────────────
# Group 1 — Drive file download & text extraction
# ─────────────────────────────────────────────────────────────────────────────


def _extract_file_id_from_drive_link(drive_link: str) -> Optional[str]:
    """Extract a Drive file ID from any Google Drive / Docs URL format."""
    if "drive.google.com" not in drive_link and "docs.google.com" not in drive_link:
        return drive_link  # treat as raw file ID

    patterns = [
        r"/file/d/([a-zA-Z0-9_-]+)",
        r"/spreadsheets/d/([a-zA-Z0-9_-]+)",
        r"/document/d/([a-zA-Z0-9_-]+)",
        r"/presentation/d/([a-zA-Z0-9_-]+)",
        r"/forms/d/([a-zA-Z0-9_-]+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, drive_link)
        if match:
            return match.group(1)
    return None


def _get_drive_tokens(user_id: str):
    """Resolve stored Google tokens for a user, trying @example.com suffix as fallback."""
    from app.storage.google_tokens_repository import google_tokens_repository

    tokens = google_tokens_repository.get_tokens(user_id)
    if (not tokens or not tokens.access_token) and "@" not in user_id:
        full_email = f"{user_id}@example.com"
        logger.info("Trying full email format: %s", full_email)
        tokens = google_tokens_repository.get_tokens(full_email)
    return tokens


async def download_google_drive_image(drive_link: str, user_id: str) -> Optional[bytes]:
    """
    Download an image from Google Drive using the user's stored access token.

    Args:
        drive_link: Google Drive webViewLink or raw file ID.
        user_id: User ID used to look up stored Google tokens.

    Returns:
        Image content as bytes, or None if the download failed.
    """
    try:
        from app.core.google_oauth_service import google_oauth_service

        tokens = _get_drive_tokens(user_id)
        if not tokens or not tokens.access_token:
            logger.error(
                "No Google tokens found for user %s (also tried @example.com if applicable)", user_id
            )
            return None

        logger.info("Found tokens for user %s, scopes: %s", user_id, tokens.scopes)

        file_id = _extract_file_id_from_drive_link(drive_link)
        if file_id is None:
            logger.error("Could not extract file ID from Google Drive link: %s", drive_link)
            return None

        logger.info("Downloading Google Drive image %s for user %s", file_id, user_id)
        drive_service = google_oauth_service.get_drive_service(tokens.access_token, tokens.refresh_token)
        file_content = drive_service.files().get_media(fileId=file_id).execute()
        logger.info("Successfully downloaded Google Drive image %s: %d bytes", file_id, len(file_content))
        return file_content

    except Exception as e:
        import traceback
        logger.error("Error downloading Google Drive image %s: %s", drive_link, e)
        logger.error("Exception type: %s", type(e).__name__)
        logger.error("Full traceback: %s", traceback.format_exc())
        return None


async def download_and_process_google_drive_file(
    drive_link: str, user_id: str, filename: str, mime_type: str
) -> tuple[Optional[bytes], Optional[str]]:
    """
    Download and process various file types from Google Drive.

    Args:
        drive_link: Google Drive webViewLink or raw file ID.
        user_id: User ID used to look up stored Google tokens.
        filename: Name of the file (used for extension-based type detection).
        mime_type: MIME type of the file.

    Returns:
        Tuple of (raw_bytes, extracted_text_or_None).
    """
    try:
        from app.core.google_oauth_service import google_oauth_service

        tokens = _get_drive_tokens(user_id)
        if not tokens or not tokens.access_token:
            logger.error("No Google tokens found for user %s", user_id)
            return None, None

        file_id = _extract_file_id_from_drive_link(drive_link)
        if file_id is None:
            logger.error("Could not extract file ID from Google Drive link: %s", drive_link)
            return None, None

        drive_service = google_oauth_service.get_drive_service(tokens.access_token, tokens.refresh_token)

        google_workspace_mime_types = get_google_workspace_mime_types()
        if mime_type in google_workspace_mime_types:
            export_mime_type = google_workspace_mime_types[mime_type]
            logger.info(
                "Exporting Google Workspace file %s (%s) as %s for user %s",
                filename, mime_type, export_mime_type, user_id,
            )
            file_content = drive_service.files().export_media(fileId=file_id, mimeType=export_mime_type).execute()
            mime_type = export_mime_type
        else:
            logger.info("Downloading Google Drive file %s (%s) for user %s", filename, mime_type, user_id)
            file_content = drive_service.files().get_media(fileId=file_id).execute()

        logger.info("Successfully downloaded Google Drive file %s: %d bytes", filename, len(file_content))

        processed_text = None
        try:
            processed_text = extract_text_from_file_content(file_content, mime_type, filename)
            if processed_text:
                logger.info("Successfully extracted text from %s: %d characters", filename, len(processed_text))
        except Exception as e:
            logger.warning("Could not extract text from %s: %s", filename, e)

        return file_content, processed_text

    except Exception as e:
        logger.error("Error downloading Google Drive file %s: %s", filename, e)
        return None, None


def extract_text_from_file_content(
    file_content: bytes, mime_type: str, filename: str
) -> Optional[str]:
    """
    Extract text content from various file types.

    Args:
        file_content: Raw file content as bytes.
        mime_type: MIME type of the file.
        filename: Name of the file (used as extension fallback).

    Returns:
        Extracted text content, or None if extraction failed.
    """
    try:
        # Excel files
        if mime_type in [
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "application/vnd.ms-excel",
        ] or filename.lower().endswith((".xlsx", ".xls")):
            try:
                import pandas as pd

                excel_file = io.BytesIO(file_content)
                engine = "openpyxl" if filename.lower().endswith(".xlsx") else "xlrd"
                sheets_data = pd.read_excel(excel_file, sheet_name=None, engine=engine)

                extracted_text = f"Excel file: {filename}\n\n"
                for sheet_name, df in sheets_data.items():
                    extracted_text += f"Sheet: {sheet_name}\n"
                    extracted_text += f"Dimensions: {df.shape[0]} rows × {df.shape[1]} columns\n"
                    extracted_text += f"Columns: {', '.join(df.columns.astype(str))}\n"
                    if not df.empty:
                        extracted_text += "\nSample data (first 10 rows):\n"
                        extracted_text += df.head(10).to_string(index=False, max_cols=10)
                        extracted_text += "\n"
                        numeric_cols = df.select_dtypes(include=["number"]).columns
                        if len(numeric_cols) > 0:
                            extracted_text += "\nNumeric column statistics:\n"
                            extracted_text += df[numeric_cols].describe().to_string()
                            extracted_text += "\n"
                    extracted_text += "\n" + "=" * 50 + "\n"
                return extracted_text

            except ImportError:
                logger.warning("pandas or openpyxl not available for Excel processing")
                return f"Excel file: {filename} (content extraction requires pandas and openpyxl libraries)"
            except Exception as e:
                logger.warning("Error processing Excel file %s: %s", filename, e)
                return f"Excel file: {filename} (error extracting content: {e!s})"

        # CSV files
        elif mime_type in ["text/csv", "application/csv"] or filename.lower().endswith(".csv"):
            try:
                import pandas as pd

                for encoding in ["utf-8", "latin-1", "cp1252"]:
                    try:
                        csv_content = file_content.decode(encoding)
                        df = pd.read_csv(io.StringIO(csv_content))
                        extracted_text = f"CSV file: {filename}\n"
                        extracted_text += f"Dimensions: {df.shape[0]} rows × {df.shape[1]} columns\n"
                        extracted_text += f"Columns: {', '.join(df.columns.astype(str))}\n\n"
                        if not df.empty:
                            extracted_text += "Sample data (first 10 rows):\n"
                            extracted_text += df.head(10).to_string(index=False)
                            extracted_text += "\n\n"
                            numeric_cols = df.select_dtypes(include=["number"]).columns
                            if len(numeric_cols) > 0:
                                extracted_text += "Numeric column statistics:\n"
                                extracted_text += df[numeric_cols].describe().to_string()
                        return extracted_text
                    except UnicodeDecodeError:
                        continue

                return f"CSV file: {filename} (encoding detection failed, file size: {len(file_content)} bytes)"

            except ImportError:
                logger.warning("pandas not available for CSV processing")
                try:
                    csv_content = file_content.decode("utf-8")[:2000]
                    return f"CSV file: {filename}\n\nContent preview:\n{csv_content}"
                except Exception:
                    return f"CSV file: {filename} (content extraction requires pandas library)"

        # PDF files
        elif mime_type == "application/pdf" or filename.lower().endswith(".pdf"):
            try:
                import PyPDF2

                pdf_reader = PyPDF2.PdfReader(io.BytesIO(file_content))
                extracted_text = f"PDF file: {filename}\nPages: {len(pdf_reader.pages)}\n\n"
                max_pages = min(5, len(pdf_reader.pages))
                for i in range(max_pages):
                    page_text = pdf_reader.pages[i].extract_text()
                    if page_text.strip():
                        extracted_text += f"Page {i + 1}:\n{page_text}\n\n"
                if len(pdf_reader.pages) > max_pages:
                    extracted_text += f"... (showing first {max_pages} pages of {len(pdf_reader.pages)})\n"
                return extracted_text

            except ImportError:
                logger.warning("PyPDF2 not available for PDF processing")
                return f"PDF file: {filename} (content extraction requires PyPDF2 library)"
            except Exception as e:
                logger.warning("Error processing PDF file %s: %s", filename, e)
                return f"PDF file: {filename} (error extracting content: {e!s})"

        # Text files
        elif mime_type.startswith("text/") or filename.lower().endswith(
            (".txt", ".md", ".json", ".xml", ".html")
        ):
            for encoding in ["utf-8", "latin-1", "cp1252"]:
                try:
                    text_content = file_content.decode(encoding)
                    if len(text_content) > 5000:
                        text_content = text_content[:5000] + "\n... (content truncated)"
                    return f"Text file: {filename}\n\nContent:\n{text_content}"
                except UnicodeDecodeError:
                    continue
            return f"Text file: {filename} (encoding detection failed)"

        # Word documents
        elif mime_type in [
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/msword",
        ] or filename.lower().endswith((".docx", ".doc")):
            try:
                import docx

                doc = docx.Document(io.BytesIO(file_content))
                extracted_text = f"Word document: {filename}\nParagraphs: {len(doc.paragraphs)}\n\n"
                content = [p.text for p in doc.paragraphs if p.text.strip()]
                full_text = "\n".join(content)
                if len(full_text) > 5000:
                    full_text = full_text[:5000] + "\n... (content truncated)"
                extracted_text += f"Content:\n{full_text}"
                return extracted_text

            except ImportError:
                logger.warning("python-docx not available for Word document processing")
                return f"Word document: {filename} (content extraction requires python-docx library)"
            except Exception as e:
                logger.warning("Error processing Word document %s: %s", filename, e)
                return f"Word document: {filename} (error extracting content: {e!s})"

        # PowerPoint files
        elif mime_type in [
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            "application/vnd.ms-powerpoint",
        ] or filename.lower().endswith((".pptx", ".ppt")):
            try:
                from pptx import Presentation

                prs = Presentation(io.BytesIO(file_content))
                extracted_text = f"PowerPoint presentation: {filename}\nSlides: {len(prs.slides)}\n\n"
                for i, slide in enumerate(prs.slides):
                    extracted_text += f"Slide {i + 1}:\n"
                    for shape in slide.shapes:
                        if hasattr(shape, "text") and shape.text.strip():
                            extracted_text += f"  {shape.text}\n"
                    extracted_text += "\n"
                return extracted_text

            except ImportError:
                logger.warning("python-pptx not available for PowerPoint processing")
                return f"PowerPoint presentation: {filename} (content extraction requires python-pptx library)"
            except Exception as e:
                logger.warning("Error processing PowerPoint file %s: %s", filename, e)
                return f"PowerPoint presentation: {filename} (error extracting content: {e!s})"

        # Google Sheets exported as Excel — delegate to Excel handler
        elif "spreadsheet" in mime_type.lower():
            return extract_text_from_file_content(
                file_content,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                filename,
            )

        else:
            return (
                f"File: {filename} ({mime_type})\n"
                f"Size: {len(file_content)} bytes\n"
                f"Content extraction not supported for this file type."
            )

    except Exception as e:
        logger.error("Error extracting text from %s: %s", filename, e)
        return f"File: {filename} (error during content extraction: {e!s})"


def get_google_workspace_mime_types() -> dict:
    """
    Return the mapping of Google Workspace MIME types to their export formats.

    Used by the Drive download path to export native Google Workspace files
    (Docs, Sheets, Slides, Forms) into standard Office formats before processing.
    """
    return {
        "application/vnd.google-apps.document": (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
        "application/vnd.google-apps.spreadsheet": (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ),
        "application/vnd.google-apps.presentation": (
            "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        ),
        "application/vnd.google-apps.form": "text/plain",
    }


# ─────────────────────────────────────────────────────────────────────────────
# Group 2 — Google Sheets structured data access (Sheets API v4)
# ─────────────────────────────────────────────────────────────────────────────
#
# Auth precedence (highest → lowest):
#   1. access_token passed directly at call time (frontend GIS / stored token)
#   2. user_id → google_tokens_repository lookup (server OIDC flow)
#   3. Public HTTP CSV download (no login required)
#   4. Service account via gspread (GOOGLE_SERVICE_ACCOUNT_JSON env var)


# ── URL helpers ───────────────────────────────────────────────────────────────

def gsheet_extract_gid(url: str) -> str:
    """Extract the worksheet GID from a Google Sheets URL. Returns '0' if not found."""
    m = re.search(r"[#?&]gid=(\d+)", url)
    return m.group(1) if m else "0"


def gsheet_normalise_url(url: str) -> str:
    """
    Convert any Google Sheets URL to a CSV export URL.

    Handles both 'publish to web' (/d/e/…) and regular spreadsheet URLs.
    """
    url = url.strip()
    m_e = re.search(r"/spreadsheets/d/e/([^/?#]+)", url)
    if m_e:
        key = m_e.group(1)
        gid = gsheet_extract_gid(url)
        return (
            f"https://docs.google.com/spreadsheets/d/e/{key}/pub"
            f"?gid={gid}&single=true&output=csv"
        )
    m = re.search(r"/spreadsheets/d/([a-zA-Z0-9-_]+)", url)
    if not m:
        return url
    sheet_id = m.group(1)
    if sheet_id == "e":
        return url
    gid = gsheet_extract_gid(url)
    if "/pub" in url and "output=csv" in url:
        return url
    return (
        f"https://docs.google.com/spreadsheets/d/{sheet_id}"
        f"/pub?gid={gid}&single=true&output=csv"
    )


def gsheet_parse_spreadsheet_id(url: str) -> Optional[str]:
    """
    Extract the spreadsheet ID suitable for Sheets API calls.

    Returns None for 'publish to web' URLs (which use a publish key, not a spreadsheet ID).
    """
    if "/spreadsheets/d/e/" in url:
        return None
    m = re.search(r"/spreadsheets/d/([a-zA-Z0-9-_]{10,})(?:/|$)", url)
    return m.group(1) if m else None


# ── Sheets API v4 helpers ─────────────────────────────────────────────────────

def _resolve_access_token(
    access_token: Optional[str],
    user_id: Optional[str],
) -> Optional[str]:
    """
    Resolve a Google access token from either a direct value or stored tokens.

    Tries access_token first; falls back to google_tokens_repository lookup
    using user_id (with @example.com suffix fallback). When using stored
    tokens, attempts a refresh via the OAuth service to avoid stale-token
    failures on the Sheets API.
    """
    if access_token and access_token.strip():
        return access_token.strip()
    if user_id:
        tokens = _get_drive_tokens(user_id)
        if tokens and tokens.refresh_token:
            from app.core.google_oauth_service import google_oauth_service
            try:
                refreshed = google_oauth_service.refresh_access_token(tokens.refresh_token)
                fresh_token = refreshed.get("access_token")
                if fresh_token:
                    logger.info("Refreshed Google access token for user %s", user_id)
                    return fresh_token
            except Exception as exc:
                logger.warning(
                    "Token refresh failed for user %s: %s — falling back to stored token",
                    user_id, exc,
                )
        if tokens and tokens.access_token:
            return tokens.access_token
    return None


def _sheets_worksheet_title(spreadsheet_id: str, gid: int, access_token: str) -> str:
    """Resolve a worksheet title from its GID via the Sheets API."""
    r = httpx.get(
        f"{_SHEETS_API}/{spreadsheet_id}",
        headers={"Authorization": f"Bearer {access_token}"},
        params={"fields": "sheets(properties(sheetId,title))"},
        timeout=30,
    )
    if r.status_code == 401:
        raise RuntimeError("Google OAuth token expired or invalid — sign in again.")
    if r.status_code == 403:
        raise RuntimeError(
            "Google denied access. Ensure the token has spreadsheets.readonly scope "
            "and your Google account can open this spreadsheet."
        )
    r.raise_for_status()
    sheets = (r.json() or {}).get("sheets") or []
    for s in sheets:
        props = s.get("properties") or {}
        if int(props.get("sheetId", -1)) == int(gid):
            t = props.get("title")
            if t:
                return str(t)
    if sheets:
        t = (sheets[0].get("properties") or {}).get("title")
        if t:
            return str(t)
    return "Sheet1"


def _sheets_fetch_rows_oauth(
    spreadsheet_id: str,
    gid: int,
    access_token: str,
    *,
    value_render_option: str = "FORMATTED_VALUE",
) -> list[list[str]]:
    """Read all rows from a worksheet via Sheets API v4 (user OAuth or service token)."""
    title = _sheets_worksheet_title(spreadsheet_id, gid, access_token)
    esc = title.replace("'", "''")
    range_a1 = f"'{esc}'!A1:ZZ100000"
    path_segment = quote(range_a1, safe="")
    url = f"{_SHEETS_API}/{spreadsheet_id}/values/{path_segment}"
    r = httpx.get(
        url,
        headers={"Authorization": f"Bearer {access_token}"},
        params={"valueRenderOption": value_render_option},
        timeout=120,
    )
    if r.status_code == 401:
        raise RuntimeError("Google OAuth token expired or invalid — sign in again.")
    if r.status_code == 403:
        raise RuntimeError(
            "Cannot read this tab with the current Google login. Open the sheet in "
            "the browser with the same account and confirm you have access."
        )
    r.raise_for_status()
    return (r.json() or {}).get("values") or []


# ── HTTP CSV fallback ─────────────────────────────────────────────────────────

def _sheets_candidate_urls(original: str, normalised: str) -> list[str]:
    """Return deduplicated list of CSV URLs to try in order."""
    out: list[str] = []
    for u in (normalised, original):
        if u and u.startswith("http") and u not in out:
            out.append(u)
    sid = gsheet_parse_spreadsheet_id(original)
    if sid:
        gid = gsheet_extract_gid(original)
        export = f"https://docs.google.com/spreadsheets/d/{sid}/export?format=csv&gid={gid}"
        if export not in out:
            out.append(export)
    return out


def _sheets_download_csv(csv_url: str) -> list[list[str]]:
    """Download and parse a CSV from a URL, with descriptive error messages."""
    try:
        resp = httpx.get(
            csv_url,
            timeout=25,
            follow_redirects=True,
            headers={"User-Agent": _DEFAULT_UA, "Accept": "text/csv,text/plain,*/*"},
        )
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        if status in (401, 403):
            raise RuntimeError(f"HTTP_{status}") from exc
        if status == 404:
            raise RuntimeError(
                "Sheet not found. If you use an edit link, try "
                "File → Share → Publish to web → CSV and paste that URL."
            ) from exc
        raise RuntimeError(f"HTTP {status} error fetching CSV.") from exc
    except Exception as exc:
        raise RuntimeError(f"Failed to fetch CSV: {exc}") from exc

    if "text/html" in resp.headers.get("content-type", ""):
        raise RuntimeError("HTML_RESPONSE")

    text = resp.text.replace("\r\n", "\n").replace("\r", "\n")
    rows = list(csv.reader(io.StringIO(text)))
    if rows and rows[0] and rows[0][0].strip().startswith("<"):
        raise RuntimeError("HTML_BODY")
    return rows


# ── Service-account fallback ──────────────────────────────────────────────────

def _sheets_service_account_path() -> Optional[Path]:
    """Return path to service account JSON if configured, else None."""
    try:
        from app.core.config import settings
        p = (getattr(settings, "google_service_account_json", None) or "").strip()
        if not p:
            return None
        path = Path(p).expanduser()
        return path if path.is_file() else None
    except Exception:
        return None


def _sheets_fetch_via_gspread(spreadsheet_id: str, gid: int) -> list[list[str]]:
    """Fetch rows via gspread using a service account."""
    try:
        import gspread
    except ImportError as exc:
        raise RuntimeError("gspread is not installed") from exc

    path = _sheets_service_account_path()
    if not path:
        raise RuntimeError("no_service_account")

    gc = gspread.service_account(filename=str(path))
    sh = gc.open_by_key(spreadsheet_id)
    ws = None
    getter = getattr(sh, "get_worksheet_by_id", None)
    if callable(getter):
        try:
            ws = getter(int(gid))
        except Exception:
            ws = None
    if ws is None:
        for candidate in sh.worksheets():
            if int(candidate.id) == int(gid):
                ws = candidate
                break
    if ws is None:
        ws = sh.sheet1
    return ws.get_all_values() or []


def _sheets_fetch_rows_http(csv_url: str) -> list[list[str]]:
    """
    Fetch rows from a Google Sheet using HTTP CSV download with service-account fallback.

    Raises RuntimeError with a user-friendly message if all paths fail.
    """
    original = csv_url.strip()
    normalised = gsheet_normalise_url(original)
    last_detail: Optional[str] = None

    for attempt in _sheets_candidate_urls(original, normalised):
        try:
            return _sheets_download_csv(attempt)
        except RuntimeError as e:
            last_detail = str(e)
            continue

    sid = gsheet_parse_spreadsheet_id(original)
    gid_int = int(gsheet_extract_gid(original))
    if sid and _sheets_service_account_path():
        try:
            return _sheets_fetch_via_gspread(sid, gid_int)
        except Exception as exc:
            last_detail = f"Service account: {exc}"

    sa_hint = (
        " Service account is configured but still failed — confirm the sheet is shared "
        "with the service account email from your JSON key (Viewer access)."
        if _sheets_service_account_path()
        else (
            " For **private** Enterprise/company sheets without publishing: create a Google Cloud "
            "service account, download its JSON key, set env ``GOOGLE_SERVICE_ACCOUNT_JSON`` "
            "to that file path, restart the API, and share the spreadsheet with the "
            "service account email. Then paste the sheet's **edit** link."
        )
    )
    raise RuntimeError(
        "Could not download the sheet as CSV (access denied or not published). "
        "**Option A — public CSV:** In Google Sheets: **File → Share → Publish to web** → "
        "choose the tab → **CSV** → copy the link it gives you (or use your edit URL after "
        'publishing). "Anyone with the link" sharing alone is often **not** enough for '
        "server-side download. "
        "**Option B — keep private:** use a service account (see backend ``.env.example``)."
        + sa_hint
        + (f" (Last error: {last_detail})" if last_detail else "")
    )


# ── Column helpers ────────────────────────────────────────────────────────────

def _sheets_resolve_column(headers: list[str], config: dict) -> int:
    """Resolve the target column index from config, with case-insensitive fallback."""
    col_name = config.get("column", "")
    if col_name:
        if col_name in headers:
            return headers.index(col_name)
        lower = [h.lower() for h in headers]
        if col_name.lower() in lower:
            return lower.index(col_name.lower())
    return int(config.get("column_index", 0))


def _rows_to_column_stats(rows: list[list[str]], config: dict) -> dict:
    """Convert a list of rows to Monte-style column statistics."""
    if not rows:
        return {"column": [], "stats": {}, "columns": []}
    headers = [str(h) for h in rows[0]]
    col_index = _sheets_resolve_column(headers, config)
    values: list[float] = []
    for row in rows[1:]:
        if col_index < len(row):
            raw = row[col_index]
            try:
                values.append(float(raw))
            except (ValueError, TypeError):
                if isinstance(raw, str):
                    cleaned = raw.strip().replace(",", "").replace("$", "").replace("€", "").replace("£", "").replace("%", "").replace(" ", "")
                    if cleaned:
                        try:
                            values.append(float(cleaned))
                        except (ValueError, TypeError):
                            pass
    stats: dict = {}
    if values:
        np_arr = np.array(values, dtype=float)
        stats = {
            "count": len(values),
            "mean": float(np.mean(np_arr)),
            "std": float(np.std(np_arr)),
            "min": float(np.min(np_arr)),
            "max": float(np.max(np_arr)),
        }
    return {"column": values, "stats": stats, "columns": headers}


# ── Public Sheets API ─────────────────────────────────────────────────────────

def fetch_gsheet_rows(
    spreadsheet_id: str,
    gid: int,
    *,
    access_token: Optional[str] = None,
    user_id: Optional[str] = None,
) -> list[list[str]]:
    """
    Fetch all rows from a Google Sheet worksheet via Sheets API v4.

    Auth precedence:
      1. ``access_token`` — used directly if provided (frontend GIS or pre-resolved server token).
      2. ``user_id`` — server-stored token looked up via google_tokens_repository.

    Args:
        spreadsheet_id: The spreadsheet ID (not the publish key).
        gid: Worksheet GID (0 for first sheet).
        access_token: Optional Google OAuth access token.
        user_id: Optional user ID for server-stored token lookup.

    Returns:
        List of rows (first row is headers).

    Raises:
        RuntimeError: If no token can be resolved or the API call fails.
    """
    token = _resolve_access_token(access_token, user_id)
    if not token:
        raise RuntimeError(
            "Google OAuth access token required. Sign in with Google, or ensure "
            "server-side tokens are available for this user."
        )
    return _sheets_fetch_rows_oauth(spreadsheet_id, gid, token)


def fetch_gsheet_column_stats(
    config: dict,
    *,
    google_access_token: Optional[str] = None,
    user_id: Optional[str] = None,
    _service_account_json: str = "",
) -> dict:
    """
    Fetch a numeric column from a Google Sheet and return summary statistics.

    This is the primary entry point for Monte connector nodes (``gsheets`` / ``csv_url``
    connector types). Supports three auth modes via ``config["auth_mode"]``:

    - ``"user_google"``: Uses ``google_access_token`` (or ``user_id`` fallback) + Sheets API v4.
    - anything else: Downloads the sheet as a public CSV URL (with service-account fallback).

    Args:
        config: Connector config dict. Keys: ``auth_mode``, ``spreadsheet_id``, ``gid``,
                ``csv_url``, ``column``, ``column_index``.
        google_access_token: Google OAuth access token (frontend GIS or pre-resolved).
        user_id: User ID for server-stored token fallback.
        _service_account_json: Unused legacy parameter (kept for backward compat).

    Returns:
        Dict with keys: ``column`` (list[float]), ``stats`` (dict), ``columns`` (list[str]).
    """
    auth_mode = (config.get("auth_mode") or "").lower()

    if auth_mode == "user_google":
        sid = config.get("spreadsheet_id") or ""
        gid = int(config.get("gid", 0))
        if not sid:
            raise ValueError("spreadsheet_id is required for user_google auth_mode.")
        token = _resolve_access_token(google_access_token, user_id)
        if not token:
            raise RuntimeError(
                "Google OAuth access token required. Sign in with Google, or ensure "
                "server-side tokens are available for this user."
            )
        rows = _sheets_fetch_rows_oauth(sid, gid, token, value_render_option="UNFORMATTED_VALUE")
        return _rows_to_column_stats(rows, config)

    csv_url = config.get("csv_url", "")
    if not csv_url:
        raise ValueError("csv_url is required in connector config (or use auth_mode=user_google).")
    rows = _sheets_fetch_rows_http(csv_url.strip())
    return _rows_to_column_stats(rows, config)


def inspect_gsheet(
    csv_url: str,
    google_access_token: Optional[str] = None,
    user_id: Optional[str] = None,
) -> dict:
    """
    Inspect a Google Sheet: return column names, a preview of rows, and metadata.

    Prefers the Sheets API v4 when a resolvable token + a spreadsheet ID are present.
    Falls back to HTTP CSV download otherwise.

    Args:
        csv_url: Google Sheets URL (edit, publish, or export format).
        google_access_token: Google OAuth access token (optional).
        user_id: User ID for server-stored token fallback (optional).

    Returns:
        Dict with keys: ``columns``, ``preview``, ``row_count``, ``resolved_url``,
        ``auth_mode``, ``spreadsheet_id``, ``gid``.
    """
    raw = (csv_url or "").strip()
    token = _resolve_access_token(google_access_token, user_id)
    sid = gsheet_parse_spreadsheet_id(raw) if raw else None

    if token and sid:
        gid = int(gsheet_extract_gid(raw))
        try:
            rows = _sheets_fetch_rows_oauth(sid, gid, token)
        except Exception as exc:
            raise RuntimeError(str(exc)) from exc
        normalised = f"https://docs.google.com/spreadsheets/d/{sid}/edit#gid={gid}"
        if not rows:
            return {
                "columns": [],
                "preview": [],
                "row_count": 0,
                "resolved_url": normalised,
                "auth_mode": "user_google",
                "spreadsheet_id": sid,
                "gid": gid,
            }
        headers = rows[0]
        preview = [dict(zip(headers, row)) for row in rows[1:6]]
        return {
            "columns": headers,
            "preview": preview,
            "row_count": len(rows) - 1,
            "resolved_url": normalised,
            "auth_mode": "user_google",
            "spreadsheet_id": sid,
            "gid": gid,
        }

    # HTTP / service-account path
    normalised = gsheet_normalise_url(raw)
    rows = _sheets_fetch_rows_http(raw)
    gid_http = int(gsheet_extract_gid(raw)) if gsheet_parse_spreadsheet_id(raw) else 0
    sid_http = gsheet_parse_spreadsheet_id(raw) or ""
    if not rows:
        return {
            "columns": [],
            "preview": [],
            "row_count": 0,
            "resolved_url": normalised,
            "auth_mode": "http_csv",
            "spreadsheet_id": sid_http or None,
            "gid": gid_http,
        }
    headers = rows[0]
    preview = [dict(zip(headers, row)) for row in rows[1:6]]
    return {
        "columns": headers,
        "preview": preview,
        "row_count": len(rows) - 1,
        "resolved_url": normalised,
        "auth_mode": "http_csv",
        "spreadsheet_id": sid_http or None,
        "gid": gid_http,
    }


def inspect_url(csv_url: str) -> dict:
    """Backward-compatible alias for inspect_gsheet with no auth token."""
    return inspect_gsheet(csv_url, None)

"""
Re-knew knowledge document fetcher.

Fetches Google Drive documents for the Re-knew agent and caches their
extracted text in the topx_knowledge_docs table.

Key safety rule: on fetch failure, the cached extracted_text is never
cleared — Re-knew continues serving the last good version.

Auth: uses a per-document anchor_user_id whose stored OAuth token is
refreshed automatically if within 5 minutes of expiry.
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

logger = logging.getLogger(__name__)

# How many minutes before token expiry we proactively refresh
_TOKEN_REFRESH_THRESHOLD_MINUTES = 5

# Spreadsheet MIME types — these get full row extraction via Sheets API
_SPREADSHEET_MIME_TYPES = {
    "application/vnd.google-apps.spreadsheet",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.ms-excel",
}


def _ensure_fresh_token(anchor_user_id: str) -> Optional[str]:
    """
    Return a valid access token for anchor_user_id, refreshing if needed.

    Returns None if no tokens are stored for this user.
    """
    from app.core.google_oauth_service import google_oauth_service
    from app.storage.google_tokens_repository import google_tokens_repository

    tokens = google_tokens_repository.get_tokens(anchor_user_id)
    if not tokens or not tokens.access_token:
        logger.error("No Google tokens stored for anchor_user_id=%s", anchor_user_id)
        return None

    # Proactively refresh if expiring soon
    if tokens.expires_at:
        expires_at = tokens.expires_at
        if not expires_at.tzinfo:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        threshold = datetime.now(timezone.utc) + timedelta(minutes=_TOKEN_REFRESH_THRESHOLD_MINUTES)
        if expires_at <= threshold:
            logger.info("Token for %s expiring soon, refreshing…", anchor_user_id)
            try:
                new_token_data = google_oauth_service.refresh_access_token(tokens.refresh_token)
                google_tokens_repository.store_tokens(anchor_user_id, new_token_data)
                return new_token_data["access_token"]
            except Exception as exc:
                logger.error("Token refresh failed for %s: %s", anchor_user_id, exc)
                # Fall through — try with the existing (possibly expired) token
    return tokens.access_token


def _extract_spreadsheet_text(file_id: str, drive_url: str, access_token: str) -> Optional[str]:
    """
    Use the Sheets API to extract all rows from a Google Spreadsheet.

    Tries each tab (GID) present in the URL first; falls back to GID=0.
    Returns a text representation of all rows.
    """
    import re
    from app.utils.google_drive_utils import fetch_gsheet_rows

    gid_match = re.search(r"[#&?]gid=(\d+)", drive_url)
    gid = int(gid_match.group(1)) if gid_match else 0

    try:
        rows = fetch_gsheet_rows(file_id, gid, access_token=access_token)
        if not rows:
            return None
        lines = []
        for row in rows:
            lines.append("\t".join(str(cell) for cell in row))
        text = "\n".join(lines)
        logger.info("Extracted %d rows from spreadsheet %s (gid=%d)", len(rows), file_id, gid)
        return text
    except Exception as exc:
        logger.warning("Sheets API extraction failed for %s gid=%d: %s", file_id, gid, exc)
        return None


async def fetch_and_cache_document(doc) -> None:
    """
    Fetch a Google Drive document and persist extracted text to the cache column.

    Args:
        doc: A TopXKnowledgeDoc ORM instance.

    On success: calls repo.update_cache(doc.id, text).
    On failure: calls repo.update_cache_error(doc.id, error) — never clears extracted_text.
    """
    from app.storage.connection import SessionLocal
    from app.storage.top40_repository import TopXKnowledgeDocRepository
    from app.utils.google_drive_utils import (
        _extract_file_id_from_drive_link,
        download_and_process_google_drive_file,
    )

    if not doc.anchor_user_id:
        logger.error("Doc id=%d has no anchor_user_id — cannot fetch", doc.id)
        db = SessionLocal()
        try:
            TopXKnowledgeDocRepository(db).update_cache_error(doc.id, "No anchor_user_id configured.")
        finally:
            db.close()
        return

    logger.info("Fetching knowledge doc id=%d name=%s", doc.id, doc.drive_file_name)

    access_token = _ensure_fresh_token(doc.anchor_user_id)
    if not access_token:
        err = f"No valid OAuth token for anchor_user_id={doc.anchor_user_id}"
        logger.error(err)
        db = SessionLocal()
        try:
            TopXKnowledgeDocRepository(db).update_cache_error(doc.id, err)
        finally:
            db.close()
        return

    extracted_text: Optional[str] = None
    error_msg: Optional[str] = None

    try:
        file_id = doc.drive_file_id or _extract_file_id_from_drive_link(doc.drive_url)
        mime_type = doc.mime_type or ""

        # For Google Sheets / Excel: use Sheets API for full row extraction
        if mime_type in _SPREADSHEET_MIME_TYPES or "spreadsheets" in doc.drive_url:
            extracted_text = _extract_spreadsheet_text(file_id, doc.drive_url, access_token)

        # Fall back to (or primary for Docs/Slides/PDFs) the generic Drive download
        if not extracted_text:
            _raw_bytes, extracted_text = await download_and_process_google_drive_file(
                doc.drive_url,
                doc.anchor_user_id,
                doc.drive_file_name or file_id,
                mime_type,
            )

        if not extracted_text:
            error_msg = "Drive download returned empty text."
        else:
            # Truncate to admin-configured max_chars
            max_chars = doc.max_chars or 30000
            if len(extracted_text) > max_chars:
                extracted_text = extracted_text[:max_chars]
                logger.info(
                    "Truncated doc id=%d to %d chars (max_chars=%d)",
                    doc.id, max_chars, max_chars,
                )

    except Exception as exc:
        error_msg = str(exc)
        logger.error("Error fetching doc id=%d: %s", doc.id, exc, exc_info=True)

    db = SessionLocal()
    try:
        repo = TopXKnowledgeDocRepository(db)
        if extracted_text:
            repo.update_cache(doc.id, extracted_text)
            logger.info(
                "Cached doc id=%d name=%s (%d chars)",
                doc.id, doc.drive_file_name, len(extracted_text),
            )
        else:
            repo.update_cache_error(doc.id, error_msg or "Unknown error")
    finally:
        db.close()


async def fetch_all_stale_docs() -> None:
    """Fetch all active docs that are stale or have never been fetched."""
    from app.storage.connection import SessionLocal
    from app.storage.top40_repository import TopXKnowledgeDocRepository

    db = SessionLocal()
    try:
        docs = TopXKnowledgeDocRepository(db).get_needing_refresh()
    finally:
        db.close()

    if not docs:
        logger.debug("No knowledge docs need refreshing.")
        return

    logger.info("Refreshing %d stale knowledge doc(s)…", len(docs))
    for doc in docs:
        await fetch_and_cache_document(doc)


async def fetch_doc_by_id(doc_id: int) -> bool:
    """
    Force-fetch a single doc by id. Used by the admin "Refresh Now" endpoint.

    Returns True if the fetch succeeded, False otherwise.
    """
    from app.storage.connection import SessionLocal
    from app.storage.top40_repository import TopXKnowledgeDocRepository

    db = SessionLocal()
    try:
        doc = TopXKnowledgeDocRepository(db).get_by_id(doc_id)
    finally:
        db.close()

    if doc is None:
        logger.error("fetch_doc_by_id: doc_id=%d not found", doc_id)
        return False

    await fetch_and_cache_document(doc)

    # Re-read to check status
    db = SessionLocal()
    try:
        updated = TopXKnowledgeDocRepository(db).get_by_id(doc_id)
        return updated is not None and updated.last_fetch_status == "ok"
    finally:
        db.close()


async def resolve_drive_file_metadata(drive_url: str, anchor_user_id: str) -> dict:
    """
    Resolve Google Drive file metadata (name, mimeType, webViewLink) from a URL.

    Called when an admin registers a new document so the UI can display the
    human-readable file name without the admin typing it manually.

    Returns a dict with keys: drive_file_id, drive_file_name, mime_type, web_view_link.
    Raises RuntimeError if the file cannot be accessed.
    """
    from app.core.google_oauth_service import google_oauth_service
    from app.utils.google_drive_utils import _extract_file_id_from_drive_link

    file_id = _extract_file_id_from_drive_link(drive_url)
    if not file_id:
        raise ValueError(f"Cannot extract file ID from URL: {drive_url}")

    access_token = _ensure_fresh_token(anchor_user_id)
    if not access_token:
        raise RuntimeError(f"No valid OAuth token for anchor_user_id={anchor_user_id}")

    drive_service = google_oauth_service.get_drive_service(access_token, None)
    try:
        meta = drive_service.files().get(
            fileId=file_id,
            fields="id,name,mimeType,webViewLink",
        ).execute()
    except Exception as exc:
        raise RuntimeError(f"Drive API error resolving file {file_id}: {exc}") from exc

    return {
        "drive_file_id": meta.get("id", file_id),
        "drive_file_name": meta.get("name"),
        "mime_type": meta.get("mimeType"),
        "web_view_link": meta.get("webViewLink"),
    }

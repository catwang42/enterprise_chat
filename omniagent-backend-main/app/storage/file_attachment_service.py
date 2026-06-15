"""
File Attachment Service for Multimodal Conversations

Handles storing and retrieving files uploaded during conversations.

Storage routing:
  < FILE_STORAGE_THRESHOLD_MB  → PostgreSQL BYTEA (file_data column)
  >= FILE_STORAGE_THRESHOLD_MB → AWS S3 (s3_key column, file_data NULL)

Files exceeding FILE_MAX_SIZE_MB are rejected with a ValueError.
Content-hash (SHA-256) deduplication avoids re-storing and re-indexing
identical files uploaded in the same or different sessions.
"""

import base64
import hashlib
import logging
from datetime import datetime, timedelta
from typing import List, Optional

from sqlalchemy import text

from app.core.config import app_config
from app.storage.connection import get_session
from app.storage.file_type_detector import (
    FileTypeCategory,
    detect_file_type_category,
    detect_text_encoding,
    get_all_supported_extensions,
)

logger = logging.getLogger(__name__)


def _size_limits() -> tuple[int, int]:
    """Return (threshold_bytes, max_bytes) from config."""
    return (
        app_config.file_storage_threshold_mb * 1024 * 1024,
        app_config.file_max_size_mb * 1024 * 1024,
    )


class FileData:
    """Represents a stored file with its metadata and content."""

    def __init__(
        self,
        file_id: str,
        filename: str,
        mime_type: str,
        file_size: int,
        content: bytes,
        created_at: datetime,
        category: Optional[str] = None,
        file_encoding: Optional[str] = None,
        storage_location: str = "db",
        s3_key: Optional[str] = None,
        storage_status: str = "raw",
        content_hash: Optional[str] = None,
    ):
        self.file_id = file_id
        self.filename = filename
        self.mime_type = mime_type
        self.file_size = file_size
        self.content = content
        self.created_at = created_at
        self.category = category or "plain_text"
        self.file_encoding = file_encoding or "utf-8"
        self.storage_location = storage_location
        self.s3_key = s3_key
        self.storage_status = storage_status
        self.content_hash = content_hash

    def to_base64(self) -> str:
        """Convert file content to base64 string."""
        return base64.b64encode(self.content).decode("utf-8")

    def to_data_url(self) -> str:
        """Convert file to data URL format for use in multimodal messages."""
        return f"data:{self.mime_type};base64,{self.to_base64()}"


def _compute_hash(file_content: bytes) -> str:
    """Return the SHA-256 hex digest of file_content."""
    return hashlib.sha256(file_content).hexdigest()


def _validate_and_categorize_file(
    filename: str,
    mime_type: str,
    file_content: bytes,
) -> tuple[FileTypeCategory, str]:
    """
    Validate file and return its category and encoding.

    Uses intelligent detection that supports all text-based files,
    similar to how Notepad++ handles files.

    Args:
        filename: Name of the file
        mime_type: MIME type of the file
        file_content: Binary content of the file

    Returns:
        Tuple of (category, encoding)

    Raises:
        ValueError: If file type is not supported (truly binary files)
    """
    sample_size = min(8192, len(file_content))
    content_sample = file_content[:sample_size]

    category = detect_file_type_category(filename, mime_type, content_sample)

    ACCEPTED_CATEGORIES = {
        FileTypeCategory.STRUCTURED_TEXT,
        FileTypeCategory.DOCUMENT,
        FileTypeCategory.SPREADSHEET,
        FileTypeCategory.PRESENTATION,
        FileTypeCategory.IMAGE,
        FileTypeCategory.PLAIN_TEXT,
        FileTypeCategory.UNKNOWN_TEXT,
    }

    if category not in ACCEPTED_CATEGORIES:
        supported_exts = get_all_supported_extensions()
        raise ValueError(
            f"File type not supported: {filename} ({mime_type}). "
            f"Detected as binary content. "
            f"Supported: text-based files, documents, images, spreadsheets. "
            f"Examples: {', '.join(supported_exts[:20])}..."
        )

    encoding = "utf-8"
    if category in (FileTypeCategory.PLAIN_TEXT, FileTypeCategory.UNKNOWN_TEXT):
        detected_encoding, confidence = detect_text_encoding(file_content)
        if confidence > 0.5:
            encoding = detected_encoding
            logger.info(
                "Detected encoding for %s: %s (confidence: %.2f)",
                filename, detected_encoding, confidence,
            )

    logger.info("File categorized: %s -> %s (encoding: %s)", filename, category.value, encoding)
    return category, encoding


class FileAttachmentService:
    """Service for managing file attachments in conversations."""

    @staticmethod
    def store_file(
        session_id: str,
        filename: str,
        mime_type: str,
        file_content: bytes,
    ) -> str:
        """
        Store a file and return its ID.

        Files < FILE_STORAGE_THRESHOLD_MB go to PostgreSQL BYTEA.
        Files >= FILE_STORAGE_THRESHOLD_MB go to S3; only metadata is in the DB.
        Files > FILE_MAX_SIZE_MB are rejected.

        If an identical file (same SHA-256) is already indexed in the DB for
        any session, the existing file_id is returned immediately to avoid
        redundant storage and re-embedding.

        Args:
            session_id: Session ID the file belongs to
            filename: Original filename
            mime_type: MIME type of the file
            file_content: Binary content of the file

        Returns:
            File ID (string representation of the BIGSERIAL id)

        Raises:
            ValueError: If file is too large or unsupported type
        """
        file_size = len(file_content)
        threshold_bytes, max_bytes = _size_limits()

        if file_size > max_bytes:
            raise ValueError(
                f"File too large ({file_size / 1024 / 1024:.1f}MB). "
                f"Maximum allowed size is {app_config.file_max_size_mb}MB."
            )

        category, encoding = _validate_and_categorize_file(filename, mime_type, file_content)
        content_hash = _compute_hash(file_content)

        # Deduplication: reuse an existing indexed file with the same content
        existing_id = FileAttachmentService._find_indexed_by_hash(content_hash)
        if existing_id:
            logger.info(
                "Dedup: reusing file_id=%s for %s (hash match, status=indexed)",
                existing_id, filename,
            )
            return existing_id

        # Route storage
        use_s3 = file_size >= threshold_bytes
        s3_key: Optional[str] = None
        db_file_data: Optional[bytes] = None

        if use_s3:
            # Insert metadata row first to get the DB id, then upload to S3
            file_id = FileAttachmentService._insert_metadata_row(
                session_id=session_id,
                filename=filename,
                mime_type=mime_type,
                file_size=file_size,
                category=category,
                encoding=encoding,
                content_hash=content_hash,
                storage_location="s3",
            )
            from app.utils.s3_upload_utils import build_conversation_file_key, upload_bytes_to_s3
            s3_key = build_conversation_file_key(session_id, file_id, filename)
            upload_bytes_to_s3(file_content, s3_key, content_type=mime_type)
            FileAttachmentService._update_s3_key(file_id, s3_key)
            logger.info(
                "Stored file %s (%d bytes, %s) to S3 key=%s with file_id=%s",
                filename, file_size, category.value, s3_key, file_id,
            )
        else:
            db_file_data = file_content
            file_id = FileAttachmentService._insert_metadata_row(
                session_id=session_id,
                filename=filename,
                mime_type=mime_type,
                file_size=file_size,
                category=category,
                encoding=encoding,
                content_hash=content_hash,
                storage_location="db",
                file_data=db_file_data,
            )
            logger.info(
                "Stored file %s (%d bytes, %s) in DB with file_id=%s",
                filename, file_size, category.value, file_id,
            )

        return file_id

    # ── internal helpers ──────────────────────────────────────────────────────

    @staticmethod
    def _find_indexed_by_hash(content_hash: str) -> Optional[str]:
        """Return the file_id of an already-indexed file with the same hash, or None."""
        session_gen = get_session()
        session = next(session_gen)
        try:
            result = session.execute(
                text(
                    "SELECT id FROM conversation_files "
                    "WHERE content_hash = :h AND storage_status = 'indexed' "
                    "LIMIT 1"
                ),
                {"h": content_hash},
            )
            row = result.fetchone()
            return str(row[0]) if row else None
        except Exception as e:
            logger.warning("Hash dedup query failed: %s", e)
            return None
        finally:
            session.close()

    @staticmethod
    def _insert_metadata_row(
        session_id: str,
        filename: str,
        mime_type: str,
        file_size: int,
        category: FileTypeCategory,
        encoding: str,
        content_hash: str,
        storage_location: str,
        file_data: Optional[bytes] = None,
    ) -> str:
        """Insert a row into conversation_files and return the new id as a string."""
        session_gen = get_session()
        session = next(session_gen)
        try:
            result = session.execute(
                text("""
                    INSERT INTO conversation_files
                        (session_id, filename, mime_type, file_size, file_data,
                         file_category, file_encoding, storage_location,
                         storage_status, content_hash)
                    VALUES
                        (:session_id, :filename, :mime_type, :file_size, :file_data,
                         :file_category, :file_encoding, :storage_location,
                         'raw', :content_hash)
                    RETURNING id
                """),
                {
                    "session_id": session_id,
                    "filename": filename,
                    "mime_type": mime_type,
                    "file_size": file_size,
                    "file_data": file_data,
                    "file_category": category.value,
                    "file_encoding": encoding,
                    "storage_location": storage_location,
                    "content_hash": content_hash,
                },
            )
            file_id = str(result.fetchone()[0])
            session.commit()
            return file_id
        except Exception as e:
            session.rollback()
            logger.error("Failed to insert file metadata for %s: %s", filename, e)
            raise
        finally:
            session.close()

    @staticmethod
    def _update_s3_key(file_id: str, s3_key: str) -> None:
        """Persist the s3_key on the already-inserted row."""
        session_gen = get_session()
        session = next(session_gen)
        try:
            session.execute(
                text(
                    "UPDATE conversation_files SET s3_key = :key "
                    "WHERE id = :fid"
                ),
                {"key": s3_key, "fid": file_id},
            )
            session.commit()
        except Exception as e:
            session.rollback()
            logger.error("Failed to update s3_key for file_id=%s: %s", file_id, e)
            raise
        finally:
            session.close()

    # ── public read API ───────────────────────────────────────────────────────

    @staticmethod
    def get_file_bytes(file_id: str) -> Optional[bytes]:
        """
        Fetch raw file bytes regardless of storage location.

        Transparently fetches from PostgreSQL BYTEA or S3 based on
        the storage_location column.

        Args:
            file_id: DB id of the file

        Returns:
            Raw bytes, or None if the file is not found
        """
        meta = FileAttachmentService._get_file_meta(file_id)
        if not meta:
            return None

        storage_location, s3_key, file_data = meta
        if storage_location == "s3":
            if not s3_key:
                logger.error("File %s is marked as s3 but has no s3_key", file_id)
                return None
            try:
                from app.utils.s3_upload_utils import download_bytes_from_s3
                return download_bytes_from_s3(s3_key)
            except Exception as e:
                logger.error("Failed to download file %s from S3: %s", file_id, e)
                return None
        return file_data

    @staticmethod
    def _get_file_meta(file_id: str) -> Optional[tuple]:
        """Return (storage_location, s3_key, file_data) or None."""
        session_gen = get_session()
        session = next(session_gen)
        try:
            result = session.execute(
                text(
                    "SELECT storage_location, s3_key, file_data "
                    "FROM conversation_files WHERE id = :fid"
                ),
                {"fid": file_id},
            )
            row = result.fetchone()
            return (row[0], row[1], row[2]) if row else None
        except Exception as e:
            logger.error("Failed to fetch file meta for %s: %s", file_id, e)
            return None
        finally:
            session.close()

    @staticmethod
    def get_file(file_id: str) -> Optional[FileData]:
        """
        Retrieve a file by its ID, including fetching bytes from S3 if needed.

        Args:
            file_id: ID of the file to retrieve

        Returns:
            FileData object or None if not found
        """
        session_gen = get_session()
        session = next(session_gen)

        try:
            result = session.execute(
                text("""
                    SELECT id, filename, mime_type, file_size, file_data,
                           created_at, file_category, file_encoding,
                           storage_location, s3_key, storage_status, content_hash
                    FROM conversation_files
                    WHERE id = :file_id
                """),
                {"file_id": file_id},
            )
            row = result.fetchone()
            if not row:
                return None

            (
                db_id, filename, mime_type, file_size, file_data,
                created_at, file_category, file_encoding,
                storage_location, s3_key, storage_status, content_hash,
            ) = row

            # Fetch bytes from S3 if stored there
            content = file_data
            if storage_location == "s3" and s3_key and content is None:
                try:
                    from app.utils.s3_upload_utils import download_bytes_from_s3
                    content = download_bytes_from_s3(s3_key)
                except Exception as e:
                    logger.error(
                        "Failed to fetch S3 content for file_id=%s: %s", file_id, e
                    )
                    content = b""

            return FileData(
                file_id=str(db_id),
                filename=filename,
                mime_type=mime_type,
                file_size=file_size,
                content=content or b"",
                created_at=created_at,
                category=file_category,
                file_encoding=file_encoding,
                storage_location=storage_location or "db",
                s3_key=s3_key,
                storage_status=storage_status or "raw",
                content_hash=content_hash,
            )

        except Exception as e:
            logger.error("Failed to retrieve file %s: %s", file_id, e)
            return None
        finally:
            session.close()

    @staticmethod
    def get_file_status(file_id: str) -> Optional[str]:
        """
        Return the storage_status of a file, or None if not found.

        Used by the status polling endpoint for the frontend.
        """
        session_gen = get_session()
        session = next(session_gen)
        try:
            result = session.execute(
                text("SELECT storage_status FROM conversation_files WHERE id = :fid"),
                {"fid": file_id},
            )
            row = result.fetchone()
            return row[0] if row else None
        except Exception as e:
            logger.error("Failed to get status for file %s: %s", file_id, e)
            return None
        finally:
            session.close()

    @staticmethod
    def update_storage_status(file_id: str, status: str) -> None:
        """Update the storage_status column for a file."""
        session_gen = get_session()
        session = next(session_gen)
        try:
            session.execute(
                text(
                    "UPDATE conversation_files SET storage_status = :status "
                    "WHERE id = :fid"
                ),
                {"status": status, "fid": file_id},
            )
            session.commit()
        except Exception as e:
            session.rollback()
            logger.error(
                "Failed to update storage_status to %s for file %s: %s",
                status, file_id, e,
            )
        finally:
            session.close()

    @staticmethod
    def get_session_files(session_id: str) -> List[FileData]:
        """
        Get metadata for all files in a session (content bytes NOT loaded).

        Content bytes are intentionally omitted here to avoid loading large
        S3-backed files into memory. Use get_file() for a specific file
        when the bytes are needed.

        Args:
            session_id: Session ID to get files for

        Returns:
            List of FileData objects (content = b"" for S3-backed files)
        """
        session_gen = get_session()
        session = next(session_gen)

        try:
            result = session.execute(
                text("""
                    SELECT id, filename, mime_type, file_size, NULL AS file_data,
                           created_at, file_category, file_encoding,
                           storage_location, s3_key, storage_status, content_hash
                    FROM conversation_files
                    WHERE session_id = :session_id
                    ORDER BY created_at ASC
                """),
                {"session_id": session_id},
            )

            files = []
            for row in result:
                (
                    db_id, filename, mime_type, file_size, _,
                    created_at, file_category, file_encoding,
                    storage_location, s3_key, storage_status, content_hash,
                ) = row
                files.append(FileData(
                    file_id=str(db_id),
                    filename=filename,
                    mime_type=mime_type,
                    file_size=file_size,
                    content=b"",
                    created_at=created_at,
                    category=file_category,
                    file_encoding=file_encoding,
                    storage_location=storage_location or "db",
                    s3_key=s3_key,
                    storage_status=storage_status or "raw",
                    content_hash=content_hash,
                ))

            return files

        except Exception as e:
            logger.error("Failed to get files for session %s: %s", session_id, e)
            return []
        finally:
            session.close()

    @staticmethod
    def delete_file(file_id: str) -> bool:
        """
        Delete a file from DB and S3 (if applicable).

        Returns True if a row was deleted.
        """
        # Fetch s3_key before deleting the row
        session_gen = get_session()
        session = next(session_gen)
        s3_key: Optional[str] = None
        try:
            result = session.execute(
                text(
                    "SELECT storage_location, s3_key FROM conversation_files "
                    "WHERE id = :fid"
                ),
                {"fid": file_id},
            )
            row = result.fetchone()
            if not row:
                return False
            if row[0] == "s3":
                s3_key = row[1]

            session.execute(
                text("DELETE FROM conversation_files WHERE id = :fid"),
                {"fid": file_id},
            )
            session.commit()
        except Exception as e:
            session.rollback()
            logger.error("Failed to delete file %s from DB: %s", file_id, e)
            return False
        finally:
            session.close()

        # Clean up S3 object (best-effort — DB row already gone)
        if s3_key:
            try:
                from app.utils.s3_upload_utils import delete_s3_object
                delete_s3_object(s3_key)
            except Exception as e:
                logger.error(
                    "DB row deleted but S3 cleanup failed for key %s: %s",
                    s3_key, e,
                )

        return True

    @staticmethod
    def cleanup_old_files(days_old: int = 30) -> int:
        """
        Clean up files older than specified days.

        S3-backed files are deleted from S3 before their DB rows are removed.

        Args:
            days_old: Number of days after which files should be deleted

        Returns:
            Number of files deleted
        """
        cutoff_date = datetime.utcnow() - timedelta(days=days_old)

        session_gen = get_session()
        session = next(session_gen)

        try:
            # Collect S3 keys of files to be deleted
            result = session.execute(
                text(
                    "SELECT id, s3_key FROM conversation_files "
                    "WHERE created_at < :cutoff AND storage_location = 's3'"
                ),
                {"cutoff": cutoff_date},
            )
            s3_keys = [(str(row[0]), row[1]) for row in result if row[1]]

            # Delete DB rows
            delete_result = session.execute(
                text("DELETE FROM conversation_files WHERE created_at < :cutoff"),
                {"cutoff": cutoff_date},
            )
            deleted_count = delete_result.rowcount
            session.commit()
        except Exception as e:
            session.rollback()
            logger.error("Failed to cleanup old files: %s", e)
            return 0
        finally:
            session.close()

        # Best-effort S3 cleanup after DB commit
        for file_id, key in s3_keys:
            try:
                from app.utils.s3_upload_utils import delete_s3_object
                delete_s3_object(key)
            except Exception as e:
                logger.warning(
                    "S3 cleanup failed for file_id=%s key=%s: %s", file_id, key, e
                )

        logger.info("Cleaned up %d files older than %d days", deleted_count, days_old)
        return deleted_count

    @staticmethod
    def cleanup_session_files(session_id: str) -> int:
        """
        Clean up all files for a specific session.

        Args:
            session_id: Session ID to clean up files for

        Returns:
            Number of files deleted
        """
        session_gen = get_session()
        session = next(session_gen)

        try:
            result = session.execute(
                text(
                    "SELECT id, s3_key FROM conversation_files "
                    "WHERE session_id = :sid AND storage_location = 's3'"
                ),
                {"sid": session_id},
            )
            s3_keys = [(str(row[0]), row[1]) for row in result if row[1]]

            delete_result = session.execute(
                text("DELETE FROM conversation_files WHERE session_id = :sid"),
                {"sid": session_id},
            )
            deleted_count = delete_result.rowcount
            session.commit()
        except Exception as e:
            session.rollback()
            logger.error(
                "Failed to cleanup files for session %s: %s", session_id, e
            )
            return 0
        finally:
            session.close()

        for file_id, key in s3_keys:
            try:
                from app.utils.s3_upload_utils import delete_s3_object
                delete_s3_object(key)
            except Exception as e:
                logger.warning(
                    "S3 cleanup failed for file_id=%s key=%s: %s", file_id, key, e
                )

        logger.info(
            "Cleaned up %d files for session %s", deleted_count, session_id
        )
        return deleted_count

"""Service for managing agent icon uploads to S3 (or local filesystem in dev)."""

import logging
import os
import urllib.parse
from datetime import datetime
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.config import app_config
from app.storage.agent_type_repository import AgentTypeDefinitionRepository
from app.utils.s3_utils import get_s3_client_for_proxy, parse_s3_url

logger = logging.getLogger(__name__)

ALLOWED_CONTENT_TYPES = {
    "image/png",
    "image/jpeg",
    "image/svg+xml",
    "image/webp",
}

ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".svg", ".webp"}

MAX_FILE_SIZE = 2 * 1024 * 1024  # 2MB

LOCAL_ICONS_DIR = Path(__file__).resolve().parent.parent.parent / "public" / "agent-icons"


class AgentIconService:
    """Service for uploading, replacing, and deleting agent icons in S3 or local filesystem."""

    @staticmethod
    def _is_local() -> bool:
        return app_config.is_dev()

    @staticmethod
    def _get_s3_client():
        return get_s3_client_for_proxy(app_config.s3_region)

    @staticmethod
    def _get_bucket_name() -> str:
        bucket_path = app_config.s3_bucket_path
        if not bucket_path:
            raise ValueError("S3_BUCKET_PATH not configured")
        if bucket_path.startswith("s3://"):
            return bucket_path.replace("s3://", "").split("/")[0]
        elif "/" in bucket_path:
            return bucket_path.split("/")[0]
        return bucket_path

    @staticmethod
    def _validate_file(file: UploadFile, content: bytes) -> str:
        """Validate file type and size. Returns the file extension."""
        if file.content_type and file.content_type not in ALLOWED_CONTENT_TYPES:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid file type '{file.content_type}'. Allowed: PNG, JPG, SVG, WebP",
            )

        filename = file.filename or ""
        ext = ""
        if "." in filename:
            ext = "." + filename.rsplit(".", 1)[1].lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid file extension '{ext}'. Allowed: {', '.join(ALLOWED_EXTENSIONS)}",
            )

        if len(content) > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=400,
                detail=f"File too large ({len(content)} bytes). Maximum size is {MAX_FILE_SIZE} bytes (2MB)",
            )

        return ext

    @staticmethod
    def _delete_old_icon(icon_path: str) -> None:
        """Delete old icon from S3 or local filesystem."""
        if AgentIconService._is_local():
            # Local: extract filename from path like /api/agent-icons/{filename}
            try:
                filename = icon_path.rsplit("/", 1)[-1]
                local_path = LOCAL_ICONS_DIR / filename
                if local_path.exists():
                    local_path.unlink()
                    logger.info(f"Deleted old local icon: {local_path}")
            except Exception as e:
                logger.warning(f"Failed to delete old local icon: {e}")
        else:
            # S3: extract s3_url from proxy URL query param
            try:
                if "s3_url=" not in icon_path:
                    logger.warning(f"Cannot extract S3 URL from icon_path: {icon_path}")
                    return
                s3_url_encoded = icon_path.split("s3_url=", 1)[1]
                s3_url = urllib.parse.unquote(s3_url_encoded)
                bucket_name, _, s3_key = parse_s3_url(s3_url)
                s3_client = AgentIconService._get_s3_client()
                s3_client.delete_object(Bucket=bucket_name, Key=s3_key)
                logger.info(f"Deleted old icon from S3: {s3_key}")
            except Exception as e:
                logger.warning(f"Failed to delete old icon from S3: {e}")

    @staticmethod
    async def upload_icon(
        file: UploadFile, agent_name: str, username: str, session: Session,
        base_url: str = "",
    ) -> dict:
        """Upload an icon for an agent, replacing any existing one."""
        content = await file.read()
        ext = AgentIconService._validate_file(file, content)

        repo = AgentTypeDefinitionRepository(session)
        agent_type = repo.get_by_agent_name(agent_name)
        if not agent_type:
            raise HTTPException(status_code=404, detail=f"Agent type '{agent_name}' not found")

        # Delete old icon if one exists
        if agent_type.icon_path:
            AgentIconService._delete_old_icon(agent_type.icon_path)

        # Generate filename
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_agent = agent_name.replace("/", "_").replace("\\", "_")
        filename = f"{safe_agent}_{timestamp}{ext}"

        if AgentIconService._is_local():
            # Local dev: write to public/agent-icons/
            LOCAL_ICONS_DIR.mkdir(parents=True, exist_ok=True)
            local_path = LOCAL_ICONS_DIR / filename
            local_path.write_bytes(content)

            icon_path = f"/api/agent-icons/{filename}"
            if base_url:
                icon_path = f"{base_url.rstrip('/')}{icon_path}"

            logger.info(f"Saved icon locally for agent '{agent_name}' by {username}: {local_path}")
        else:
            # S3 upload
            s3_key = f"agent-icons/{filename}"
            s3_client = AgentIconService._get_s3_client()
            bucket_name = AgentIconService._get_bucket_name()

            s3_client.put_object(
                Bucket=bucket_name,
                Key=s3_key,
                Body=content,
                ContentType=file.content_type or "application/octet-stream",
                Metadata={"uploaded_by": username, "agent_name": agent_name},
            )

            s3_url = f"https://{bucket_name}.s3.{app_config.s3_region}.amazonaws.com/{s3_key}"
            relative_path = f"/api/agent-icons/{filename}?s3_url={urllib.parse.quote(s3_url, safe='')}"
            icon_path = f"{base_url.rstrip('/')}{relative_path}" if base_url else relative_path

            logger.info(f"Uploaded icon for agent '{agent_name}' by {username}: {s3_key}")

        # Update DB
        repo.update(agent_name, updated_by=username, icon_path=icon_path)

        return {"icon_path": icon_path, "filename": filename}

    @staticmethod
    def delete_icon(agent_name: str, username: str, session: Session) -> None:
        """Delete an agent's icon and clear the DB field."""
        repo = AgentTypeDefinitionRepository(session)
        agent_type = repo.get_by_agent_name(agent_name)
        if not agent_type:
            raise HTTPException(status_code=404, detail=f"Agent type '{agent_name}' not found")

        if agent_type.icon_path:
            AgentIconService._delete_old_icon(agent_type.icon_path)

        repo.update(agent_name, updated_by=username, icon_path=None)
        logger.info(f"Deleted icon for agent '{agent_name}' by {username}")

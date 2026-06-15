"""Proxy endpoint for serving agent icons from S3 or local filesystem."""

import logging
import mimetypes
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse

from app.core.config import app_config
from app.utils.s3_utils import proxy_s3_content, validate_s3_url

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/agent-icons", tags=["agent-icons"])
sample_prompt_icons_router = APIRouter(prefix="/sample-prompt-icons", tags=["sample-prompt-icons"])
quick_action_icons_router = APIRouter(prefix="/quick-action-icons", tags=["quick-action-icons"])

LOCAL_ICONS_DIR = Path(__file__).resolve().parent.parent.parent / "public" / "agent-icons"
LOCAL_SAMPLE_PROMPT_ICONS_DIR = Path(__file__).resolve().parent.parent.parent / "public" / "sample-prompt-icons"
LOCAL_QUICK_ACTION_ICONS_DIR = Path(__file__).resolve().parent.parent.parent / "public" / "quick-action-icons"


@router.get("/{filename}")
async def get_agent_icon(
    filename: str,
    s3_url: str = Query(None, description="S3 URL to proxy"),
):
    """Serve agent icon from S3 or local filesystem."""
    if app_config.is_dev():
        # Local dev: serve from public/agent-icons/
        local_path = LOCAL_ICONS_DIR / filename
        if not local_path.exists() or not local_path.is_file():
            raise HTTPException(status_code=404, detail="Icon not found")
        # Prevent path traversal
        if not local_path.resolve().is_relative_to(LOCAL_ICONS_DIR.resolve()):
            raise HTTPException(status_code=400, detail="Invalid filename")
        media_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        return FileResponse(
            local_path,
            media_type=media_type,
            headers={"Cache-Control": "public, max-age=86400"},
        )

    # S3 mode
    if not s3_url:
        raise HTTPException(status_code=400, detail="s3_url query parameter is required")
    if not validate_s3_url(s3_url):
        raise HTTPException(status_code=400, detail="Invalid S3 URL")

    try:
        response = await proxy_s3_content(s3_url)
        response.headers["Cache-Control"] = "public, max-age=86400"
        return response
    except Exception as e:
        logger.error(f"Failed to serve agent icon {filename}: {e}")
        raise HTTPException(status_code=500, detail="Failed to serve icon")


@sample_prompt_icons_router.get("/{filename}")
async def get_sample_prompt_icon(
    filename: str,
    s3_url: str = Query(None, description="S3 URL to proxy"),
):
    """Serve sample prompt icon from S3 or local filesystem."""
    if app_config.is_dev():
        local_path = LOCAL_SAMPLE_PROMPT_ICONS_DIR / filename
        if not local_path.exists() or not local_path.is_file():
            raise HTTPException(status_code=404, detail="Icon not found")
        if not local_path.resolve().is_relative_to(LOCAL_SAMPLE_PROMPT_ICONS_DIR.resolve()):
            raise HTTPException(status_code=400, detail="Invalid filename")
        media_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        return FileResponse(
            local_path,
            media_type=media_type,
            headers={"Cache-Control": "public, max-age=86400"},
        )

    if not s3_url:
        raise HTTPException(status_code=400, detail="s3_url query parameter is required")
    if not validate_s3_url(s3_url):
        raise HTTPException(status_code=400, detail="Invalid S3 URL")

    try:
        response = await proxy_s3_content(s3_url)
        response.headers["Cache-Control"] = "public, max-age=86400"
        return response
    except Exception as e:
        logger.error(f"Failed to serve sample prompt icon {filename}: {e}")
        raise HTTPException(status_code=500, detail="Failed to serve icon")


@quick_action_icons_router.get("/{filename}")
async def get_quick_action_icon(
    filename: str,
    s3_url: str = Query(None, description="S3 URL to proxy"),
):
    """Serve quick action icon from S3 or local filesystem."""
    if app_config.is_dev():
        local_path = LOCAL_QUICK_ACTION_ICONS_DIR / filename
        if not local_path.exists() or not local_path.is_file():
            raise HTTPException(status_code=404, detail="Icon not found")
        if not local_path.resolve().is_relative_to(LOCAL_QUICK_ACTION_ICONS_DIR.resolve()):
            raise HTTPException(status_code=400, detail="Invalid filename")
        media_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        return FileResponse(
            local_path,
            media_type=media_type,
            headers={"Cache-Control": "public, max-age=86400"},
        )

    if not s3_url:
        raise HTTPException(status_code=400, detail="s3_url query parameter is required")
    if not validate_s3_url(s3_url):
        raise HTTPException(status_code=400, detail="Invalid S3 URL")

    try:
        response = await proxy_s3_content(s3_url)
        response.headers["Cache-Control"] = "public, max-age=86400"
        return response
    except Exception as e:
        logger.error(f"Failed to serve quick action icon {filename}: {e}")
        raise HTTPException(status_code=500, detail="Failed to serve icon")

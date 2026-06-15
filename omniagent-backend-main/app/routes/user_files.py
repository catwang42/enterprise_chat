"""
API endpoints for user file management (CSV, Markdown) and sharing.
Handles file creation, listing, and sharing for chat-based applications.
"""

import logging
from typing import Annotated, Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.routes.system_prompts import get_current_user_info
from app.services.user_file_service import UserFileService
from app.storage.connection import get_session
from app.storage.user_file_share_repository import UserFileShareRepository
from app.utils.s3_utils import proxy_s3_content, validate_s3_url
from app.utils.user_file_utils import (
    detect_exportable_data_in_text,
    detect_reportable_content,
    create_export_from_detected_data,
    detect_export_opportunities_in_response
)

logger = logging.getLogger(__name__)
router = APIRouter()


# Pydantic models for request/response
class CreateCSVRequest(BaseModel):
    data: List[Dict[str, Any]]
    filename: Optional[str] = None
    source_context: Optional[Dict[str, Any]] = None


class CreateMarkdownRequest(BaseModel):
    content: str
    filename: Optional[str] = None
    source_context: Optional[Dict[str, Any]] = None


class CreatePDFRequest(BaseModel):
    content: str
    filename: Optional[str] = None
    agent_name: Optional[str] = None
    source_context: Optional[Dict[str, Any]] = None


class FileResponse(BaseModel):
    filename: str
    shareable_url: str
    proxy_url: str
    share_token: str
    file_size: int
    content_type: str
    message: str


class UserFileInfo(BaseModel):
    id: int  # Changed from str to int (BIGSERIAL)
    filename: str
    content_type: str
    file_size: Optional[int]
    share_token: str
    created_at: str
    expires_at: str  # No longer optional
    access_count: int
    file_category: str
    is_expired: bool


class UserFilesResponse(BaseModel):
    files: List[UserFileInfo]
    statistics: Dict[str, int]


class OnDemandExportRequest(BaseModel):
    response_text: str
    export_type: str  # 'csv' or 'markdown'
    export_index: Optional[int] = 0  # For CSV exports when multiple are available
    filename: Optional[str] = None
    agent_context: Optional[Dict[str, Any]] = None

class DetectExportOpportunitiesRequest(BaseModel):
    text: str
    agent_context: Optional[Dict[str, Any]] = None


# File creation endpoints
@router.post("/create-csv", response_model=FileResponse)
async def create_csv_file(
    request: CreateCSVRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> FileResponse:
    """
    Create a CSV file from structured data and return shareable link.
    Used by chat interfaces to export data as CSV.
    """
    username, groups = user_info

    try:
        if not request.data:
            raise HTTPException(status_code=400, detail="Data cannot be empty")

        # Add user context to source context
        source_context = request.source_context or {}
        source_context.update({
            "created_by": username,
            "creation_method": "api",
            "user_groups": groups
        })

        result = await UserFileService.create_csv_file(
            data=request.data,
            username=username,
            filename=request.filename,
            source_context=source_context
        )

        return FileResponse(
            filename=result["filename"],
            shareable_url=result["shareable_url"],
            proxy_url=result["proxy_url"],
            share_token=result["share_token"],
            file_size=result["file_size"],
            content_type=result["content_type"],
            message=f"CSV file '{result['filename']}' created successfully"
        )

    except ValueError as e:
        logger.warning(f"Invalid CSV creation request: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to create CSV file for user {username}: {e}")
        raise HTTPException(status_code=500, detail="Failed to create CSV file")


@router.post("/create-markdown", response_model=FileResponse)
async def create_markdown_file(
    request: CreateMarkdownRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> FileResponse:
    """
    Create a Markdown file from content and return shareable link.
    Used by chat interfaces to export reports and analyses.
    """
    username, groups = user_info

    try:
        if not request.content.strip():
            raise HTTPException(status_code=400, detail="Content cannot be empty")

        # Add user context to source context
        source_context = request.source_context or {}
        source_context.update({
            "created_by": username,
            "creation_method": "api",
            "user_groups": groups
        })

        result = await UserFileService.create_markdown_file(
            content=request.content,
            username=username,
            filename=request.filename,
            source_context=source_context
        )

        return FileResponse(
            filename=result["filename"],
            shareable_url=result["shareable_url"],
            proxy_url=result["proxy_url"],
            share_token=result["share_token"],
            file_size=result["file_size"],
            content_type=result["content_type"],
            message=f"Markdown file '{result['filename']}' created successfully"
        )

    except ValueError as e:
        logger.warning(f"Invalid Markdown creation request: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to create Markdown file for user {username}: {e}")
        raise HTTPException(status_code=500, detail="Failed to create Markdown file")


@router.post("/create-pdf")
async def create_pdf_file(
    request: CreatePDFRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> StreamingResponse:
    """
    Create a PDF file from Markdown content with smart page breaks.
    Returns PDF directly for download (no S3 storage).
    """
    username, groups = user_info
    
    try:
        if not request.content.strip():
            raise HTTPException(status_code=400, detail="Content cannot be empty")
        
        # Generate PDF directly
        from datetime import datetime
        from app.utils.pdf_utils import markdown_to_pdf
        import io
        
        timestamp = datetime.now().strftime("%B %d, %Y at %I:%M %p")
        pdf_bytes = markdown_to_pdf(
            md_content=request.content,
            agent_name=request.agent_name,
            timestamp=timestamp
        )
        
        # Generate filename
        if request.filename:
            filename = request.filename if request.filename.endswith('.pdf') else f"{request.filename}.pdf"
        else:
            timestamp_file = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"report_{timestamp_file}.pdf"
        
        logger.info(f"Created PDF file {filename} ({len(pdf_bytes)} bytes) for user {username}")
        
        # Return PDF directly as streaming response
        return StreamingResponse(
            io.BytesIO(pdf_bytes),
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Content-Length": str(len(pdf_bytes))
            }
        )
        
    except ValueError as e:
        logger.warning(f"Invalid PDF creation request: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to create PDF file for user {username}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to create PDF file: {str(e)}")


@router.post("/export-from-response", response_model=FileResponse)
async def export_from_response(
    request: OnDemandExportRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> FileResponse:
    """
    Create export file on-demand from chat response text.
    Used when users click export options in chat responses.
    """
    username, groups = user_info

    try:
        if not request.response_text.strip():
            raise HTTPException(status_code=400, detail="Response text cannot be empty")

        if request.export_type == "csv":
            # Detect exportable data in response
            exportable_data = detect_exportable_data_in_text(request.response_text)

            if not exportable_data:
                raise HTTPException(status_code=400, detail="No exportable CSV data found in response")

            # Get the requested export (by index)
            export_index = request.export_index or 0
            if export_index >= len(exportable_data):
                raise HTTPException(status_code=400, detail=f"Export index {export_index} out of range")

            selected_export = exportable_data[export_index]

            # Add user context to source context
            source_context = request.agent_context or {}
            source_context.update({
                "created_by": username,
                "creation_method": "on_demand_export",
                "user_groups": groups,
                "export_index": export_index
            })

            result = await UserFileService.create_csv_file(
                data=selected_export["data"],
                username=username,
                filename=request.filename or selected_export["suggested_filename"],
                source_context=source_context
            )

            return FileResponse(
                filename=result["filename"],
                shareable_url=result["shareable_url"],
                proxy_url=result["proxy_url"],
                share_token=result["share_token"],
                file_size=result["file_size"],
                content_type=result["content_type"],
                message=f"CSV file '{result['filename']}' created from response data"
            )

        elif request.export_type == "markdown":
            # Check if response has reportable content
            report_info = detect_reportable_content(request.response_text)

            if not report_info:
                raise HTTPException(status_code=400, detail="Response does not contain suitable content for markdown export")

            # Add user context to source context
            source_context = request.agent_context or {}
            source_context.update({
                "created_by": username,
                "creation_method": "on_demand_export",
                "user_groups": groups
            })

            result = await UserFileService.create_markdown_file(
                content=request.response_text,
                username=username,
                filename=request.filename or report_info["suggested_filename"],
                source_context=source_context
            )

            return FileResponse(
                filename=result["filename"],
                shareable_url=result["shareable_url"],
                proxy_url=result["proxy_url"],
                share_token=result["share_token"],
                file_size=result["file_size"],
                content_type=result["content_type"],
                message=f"Markdown file '{result['filename']}' created from response content"
            )

        else:
            raise HTTPException(status_code=400, detail="Export type must be 'csv' or 'markdown'")

    except ValueError as e:
        logger.warning(f"Invalid export request: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
               logger.error(f"Failed to create export from response for user {username}: {e}")
               raise HTTPException(status_code=500, detail=f"Failed to create {request.export_type} export")


@router.post("/detect-export-opportunities")
async def detect_export_opportunities(
    request: DetectExportOpportunitiesRequest
) -> Dict[str, Any]:
    """
    Detect export opportunities in response text without creating files.
    Used by frontend to show export buttons dynamically.
    """
    try:
        if not request.text.strip():
            return {
                "csv_exports": [],
                "markdown_export": None,
                "has_opportunities": False
            }

        opportunities = detect_export_opportunities_in_response(
            request.text,
            request.agent_context
        )

        return opportunities

    except Exception as e:
        logger.error(f"Failed to detect export opportunities: {e}")
        raise HTTPException(status_code=500, detail="Failed to detect export opportunities")


# File management endpoints
@router.get("/my-files", response_model=UserFilesResponse)
async def get_my_files(
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    limit: int = Query(50, ge=1, le=100)
) -> UserFilesResponse:
    """Get all files created by the current user."""
    username, groups = user_info

    try:
        files = UserFileService.get_user_files(username, limit)
        statistics = UserFileService.get_share_statistics(username)

        return UserFilesResponse(
            files=[UserFileInfo(**file_data) for file_data in files],
            statistics=statistics
        )

    except Exception as e:
        logger.error(f"Failed to get files for user {username}: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve files")


@router.delete("/shares/{share_token}")
async def revoke_file_share(
    share_token: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> Dict[str, str]:
    """Revoke a file share (only owner can revoke)."""
    username, groups = user_info

    try:
        success = UserFileService.revoke_file_share(share_token, username)

        if success:
            return {"message": "File share revoked successfully"}
        else:
            raise HTTPException(
                status_code=404,
                detail="File share not found or you don't have permission to revoke it"
            )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to revoke file share {share_token} for user {username}: {e}")
        raise HTTPException(status_code=500, detail="Failed to revoke file share")


# File access endpoints (authenticated)
@router.get("/{filename}")
async def get_user_file(
    filename: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    s3_url: str = Query(..., description="S3 URL to proxy")
) -> StreamingResponse:
    """
    Serve user files through authenticated proxy.
    Similar to existing plot proxy functionality.
    """
    username, groups = user_info

    try:
        # Validate S3 URL
        if not validate_s3_url(s3_url):
            raise HTTPException(status_code=400, detail="Invalid S3 URL provided")

        # Check if user has access to this file (basic check - file should be in their directory)
        if f"user-files/{username}/" not in s3_url:
            logger.warning(f"User {username} attempted to access file not in their directory: {s3_url}")
            raise HTTPException(status_code=403, detail="Access denied to this file")

        logger.info(f"User {username} accessing file: {filename}")
        return await proxy_s3_content(s3_url)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to serve user file {filename} for user {username}: {e}")
        raise HTTPException(status_code=500, detail="Failed to serve file")


# Shared file endpoints (authentication required)
@router.get("/shared/{share_token}")
async def get_shared_file(
    share_token: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> StreamingResponse:
    """
    Access shared files via share token (requires authentication).
    """
    username, _ = user_info
    session_generator = get_session()
    session = next(session_generator)
    
    try:
        repo = UserFileShareRepository(session)
        file_share = repo.get_public_file_share(share_token)
        
        if not file_share:
            raise HTTPException(
                status_code=404,
                detail="File not found, expired, or access denied"
            )

        # Increment download counter (access_count tracks downloads)
        repo.increment_access_count(share_token)

        # Generate S3 URL from key
        bucket_name = UserFileService._get_bucket_name()
        s3_url = f"https://{bucket_name}.s3.{UserFileService._get_s3_client().meta.region_name}.amazonaws.com/{file_share.s3_key}"

        logger.info(f"Download shared file: {file_share.filename} (token: {share_token}) by user: {username}")

        # Proxy the S3 content
        response = await proxy_s3_content(s3_url)

        # Add filename to response headers for better download experience
        response.headers["Content-Disposition"] = f"inline; filename={file_share.filename}"

        return response

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to serve shared file {share_token}: {e}")
        raise HTTPException(status_code=500, detail="Failed to serve shared file")
    finally:
        try:
            next(session_generator)
        except StopIteration:
            pass


@router.get("/shared/{share_token}/info")
async def get_shared_file_info(
    share_token: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> Dict[str, Any]:
    """Get information about a shared file without downloading it (requires authentication)."""
    username, _ = user_info
    session_generator = get_session()
    session = next(session_generator)

    try:
        repo = UserFileShareRepository(session)
        file_share = repo.get_public_file_share(share_token)

        if not file_share:
            raise HTTPException(
                status_code=404,
                detail="File not found, expired, or access denied"
            )

        # Record viewer (without incrementing access_count, which tracks downloads)
        repo.record_viewer(
            share_token=share_token,
            viewer_user_id=username,
            tile_id=file_share.file_category,  # Use file category as tile_id
            increment_counter=False  # Don't increment - access_count is for downloads
        )

        # Get viewer information
        from app.storage.share_view_events_repository import ShareViewEventsRepository
        view_events_repo = ShareViewEventsRepository(session)
        viewer_count = view_events_repo.get_unique_viewer_count(share_token)
        viewer_summary = repo.get_viewer_summary(share_token, include_prefix=False)

        return {
            "filename": file_share.filename,
            "content_type": file_share.content_type,
            "file_size": file_share.file_size,
            "created_at": file_share.created_at.isoformat(),
            "expires_at": file_share.expires_at.isoformat(),
            "access_count": file_share.access_count,
            "file_category": file_share.file_category,
            "viewer_count": viewer_count,
            "viewer_summary": viewer_summary
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get shared file info {share_token}: {e}")
        raise HTTPException(status_code=500, detail="Failed to get file information")
    finally:
        try:
            next(session_generator)
        except StopIteration:
            pass

"""
Google Drive API Routes for Analytics Portal
Provides endpoints for interacting with Google Drive files
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from googleapiclient.errors import HttpError
from starlette.status import HTTP_401_UNAUTHORIZED, HTTP_500_INTERNAL_SERVER_ERROR

from app.core.google_oauth_service import google_oauth_service
from app.storage.google_tokens_repository import google_tokens_repository

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/google-drive", tags=["Google Drive"])


def get_current_user_id(request: Request) -> str:
    """
    Extract user ID from session or authentication context.
    Supports both legacy session-based auth (analytics-portal) and OIDC auth (omniagent-web).
    """
    # First, try to get user_id from session (legacy analytics-portal)
    user_id = request.session.get("user_id")
    if user_id:
        return user_id
    
    # If not found, try OIDC session (omniagent-web)
    session_id = request.cookies.get("auth-session")
    if session_id:
        try:
            from app.routes.oidc import oidc_auth_manager
            username = oidc_auth_manager.session_store.get_session_token(session_id, "username")
            if username:
                return username
        except Exception as e:
            logger.warning(f"Failed to retrieve user from OIDC session: {e}")
    
    raise HTTPException(
        status_code=HTTP_401_UNAUTHORIZED,
        detail="User not authenticated"
    )


def _is_token_invalid_error(error: Exception) -> bool:
    """
    Check if the error indicates invalid/expired/revoked tokens
    """
    error_str = str(error).lower()
    return any(keyword in error_str for keyword in [
        "invalid_grant",
        "token has been expired or revoked",
        "invalid credentials",
        "unauthorized",
        "access_denied"
    ])


async def _handle_token_error(user_id: str, error: Exception) -> HTTPException:
    """
    Handle token-related errors by cleaning up expired tokens and returning appropriate response
    """
    logger.warning(f"Token error detected for user {user_id}: {error}")

    # Clean up expired/invalid tokens from database
    try:
        google_tokens_repository.delete_tokens(user_id)
        logger.info(f"Cleaned up expired tokens for user {user_id}")
    except Exception as cleanup_error:
        logger.error(f"Error cleaning up tokens for user {user_id}: {cleanup_error}")

    # Return user-friendly error that frontend can handle
    return HTTPException(
        status_code=HTTP_401_UNAUTHORIZED,
        detail={
            "error": "google_auth_required",
            "message": "Your Google Drive access has been revoked or expired. Please reconnect your Google account.",
            "action": "reconnect"
        }
    )


@router.get("/files")
async def list_google_drive_files(
    request: Request,
    user_id: str = Depends(get_current_user_id),
    page_size: int = 100,
    q: Optional[str] = None,
    order_by: str = "modifiedTime desc",
    include_folders: bool = False,
    mime_type: Optional[str] = None,
):
    """
    List files from user's Google Drive
    
    Args:
        request: FastAPI request object
        user_id: Current user ID
        page_size: Number of files to return (max 1000)
        q: Search query for filtering files
        
    Returns:
        JSON response with list of Google Drive files
    """
    try:
        # Get user's Google tokens
        tokens = google_tokens_repository.get_tokens(user_id)

        if not tokens or not tokens.access_token:
            raise HTTPException(
                status_code=HTTP_401_UNAUTHORIZED,
                detail={
                    "error": "google_auth_required",
                    "message": "Google Drive not connected. Please connect your Google account.",
                    "action": "connect"
                }
            )

        logger.info(f"Using tokens for user {user_id}: scopes={tokens.scopes}, expires_at={tokens.expires_at}")

        # Get Google Drive service with refresh token for automatic token refresh
        drive_service = google_oauth_service.get_drive_service(tokens.access_token, tokens.refresh_token)

        # Build query parameters
        query_params = {
            "pageSize": min(page_size, 1000),  # Google Drive API limit
            "fields": "nextPageToken, files(id, name, mimeType, size, thumbnailLink, webViewLink, modifiedTime, parents, trashed)",
            "orderBy": order_by,
            "q": "trashed=false"  # Explicitly exclude trashed files
        }

        # Build the query filter
        query_parts = ["trashed=false"]
        if mime_type:
            query_parts.append(f"mimeType='{mime_type}'")
        if q:
            escaped_query = q.replace("'", "\\'")
            query_parts.append(f"name contains '{escaped_query}'")
        query_params["q"] = " and ".join(query_parts)

        # Call Google Drive API
        logger.info(f"Making Google Drive API call with params: {query_params}")
        results = drive_service.files().list(**query_params).execute()
        files = results.get("files", [])

        logger.info(f"Google Drive API returned {len(files)} total items for user {user_id}")
        logger.info(f"Full API response: {results}")

        # Also try a simpler query to see if there are any files at all
        if len(files) == 0:
            logger.info("Trying simplified query to check for any files...")
            simple_results = drive_service.files().list(pageSize=10, fields="files(id, name)", q="trashed=false").execute()
            simple_files = simple_results.get("files", [])
            logger.info(f"Simplified query returned {len(simple_files)} files: {simple_files}")

            # Also try without any query to see total files
            logger.info("Trying query without any filters...")
            all_results = drive_service.files().list(pageSize=10, fields="files(id, name)").execute()
            all_files = all_results.get("files", [])
            logger.info(f"Query without filters returned {len(all_files)} files: {all_files}")

        # Process files to include only necessary information
        processed_files = []
        folders_count = 0
        for file in files:
            # Count folders but skip them unless explicitly requested
            if file.get("mimeType") == "application/vnd.google-apps.folder":
                folders_count += 1
                if not include_folders:
                    continue

            processed_file = {
                "id": file.get("id"),
                "name": file.get("name"),
                "mimeType": file.get("mimeType"),
                "size": file.get("size"),
                "thumbnailLink": file.get("thumbnailLink"),
                "webViewLink": file.get("webViewLink"),
                "modifiedTime": file.get("modifiedTime"),
            }
            processed_files.append(processed_file)

        logger.info(f"Retrieved {len(processed_files)} files from Google Drive for user {user_id} (skipped {folders_count} folders)")

        return JSONResponse({
            "files": processed_files,
            "total": len(processed_files),
            "folders_skipped": folders_count,
            "nextPageToken": results.get("nextPageToken")
        })

    except HTTPException:
        raise
    except HttpError as e:
        # Handle Google API specific errors
        if e.resp.status in [401, 403] or _is_token_invalid_error(e):
            raise await _handle_token_error(user_id, e)
        logger.error(f"Google API error for user {user_id}: {e}")
        raise HTTPException(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve Google Drive files"
        )
    except Exception as e:
        # Handle other potential token errors (e.g., from oauth library)
        if _is_token_invalid_error(e):
            raise await _handle_token_error(user_id, e)
        logger.error(f"Error listing Google Drive files for user {user_id}: {e}")
        raise HTTPException(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve Google Drive files"
        )


@router.get("/debug")
async def debug_google_drive_files(
    request: Request,
    user_id: str = Depends(get_current_user_id)
):
    """
    Debug endpoint to understand what files are available vs. what we're showing
    """
    try:
        # Get user's Google tokens
        tokens = google_tokens_repository.get_tokens(user_id)

        if not tokens or not tokens.access_token:
            raise HTTPException(
                status_code=HTTP_401_UNAUTHORIZED,
                detail="Google Drive not connected"
            )

        # Get Google Drive service with refresh token for automatic token refresh
        drive_service = google_oauth_service.get_drive_service(tokens.access_token, tokens.refresh_token)

        debug_info = {}

        # 1. Get recent files (current behavior)
        recent_results = drive_service.files().list(
            pageSize=20,
            fields="files(id, name, mimeType, modifiedTime)",
            orderBy="modifiedTime desc",
            q="trashed=false"
        ).execute()
        debug_info["recent_files"] = recent_results.get("files", [])

        # 2. Get files by name (alphabetical)
        name_results = drive_service.files().list(
            pageSize=20,
            fields="files(id, name, mimeType, modifiedTime)",
            orderBy="name",
            q="trashed=false"
        ).execute()
        debug_info["alphabetical_files"] = name_results.get("files", [])

        # 3. Get all files without filters (first 20)
        all_results = drive_service.files().list(
            pageSize=20,
            fields="files(id, name, mimeType, modifiedTime, trashed)"
        ).execute()
        debug_info["all_files"] = all_results.get("files", [])

        # 4. Get folders only
        folder_results = drive_service.files().list(
            pageSize=10,
            fields="files(id, name, mimeType)",
            q="mimeType='application/vnd.google-apps.folder' and trashed=false"
        ).execute()
        debug_info["folders"] = folder_results.get("files", [])

        return JSONResponse(debug_info)

    except HttpError as e:
        # Handle Google API specific errors
        if e.resp.status in [401, 403] or _is_token_invalid_error(e):
            raise await _handle_token_error(user_id, e)
        logger.error(f"Google API error in debug endpoint: {e}")
        raise HTTPException(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Debug failed: {e!s}"
        )
    except Exception as e:
        # Handle other potential token errors
        if _is_token_invalid_error(e):
            raise await _handle_token_error(user_id, e)
        logger.error(f"Error in debug endpoint: {e}")
        raise HTTPException(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Debug failed: {e!s}"
        )


@router.get("/files/{file_id}")
async def get_google_drive_file(
    file_id: str,
    request: Request,
    user_id: str = Depends(get_current_user_id)
):
    """
    Get detailed information about a specific Google Drive file
    
    Args:
        file_id: Google Drive file ID
        request: FastAPI request object
        user_id: Current user ID
        
    Returns:
        JSON response with file details
    """
    try:
        # Get user's Google tokens
        tokens = google_tokens_repository.get_tokens(user_id)

        if not tokens or not tokens.access_token:
            raise HTTPException(
                status_code=HTTP_401_UNAUTHORIZED,
                detail={
                    "error": "google_auth_required",
                    "message": "Google Drive not connected. Please connect your Google account.",
                    "action": "connect"
                }
            )

        # Get Google Drive service with refresh token for automatic token refresh
        drive_service = google_oauth_service.get_drive_service(tokens.access_token, tokens.refresh_token)

        # Get file details
        file = drive_service.files().get(
            fileId=file_id,
            fields="id, name, mimeType, size, thumbnailLink, webViewLink, modifiedTime, description, parents"
        ).execute()

        logger.info(f"Retrieved file details for {file_id} for user {user_id}")

        return JSONResponse(file)

    except HTTPException:
        raise
    except HttpError as e:
        # Handle Google API specific errors
        if e.resp.status in [401, 403] or _is_token_invalid_error(e):
            raise await _handle_token_error(user_id, e)
        logger.error(f"Google API error getting file {file_id} for user {user_id}: {e}")
        raise HTTPException(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve file details"
        )
    except Exception as e:
        # Handle other potential token errors
        if _is_token_invalid_error(e):
            raise await _handle_token_error(user_id, e)
        logger.error(f"Error getting Google Drive file {file_id} for user {user_id}: {e}")
        raise HTTPException(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve file details"
        )

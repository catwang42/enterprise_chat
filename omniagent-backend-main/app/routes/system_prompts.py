import logging
import mimetypes
import urllib.parse
from pathlib import Path
from typing import Annotated

from botocore.exceptions import ClientError
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.agents.config.permissions import (
    DEFAULT_JWT_GROUPS_FIELDS,
    can_edit_agent,
    can_view_agent,
)
from app.core.config import app_config
from app.services.agent_service import agent_service
from app.storage.connection import get_session
from app.storage.system_prompt_repository import SystemPromptOverrideRepository
from app.utils.s3_utils import get_s3_client_for_proxy

# Configure logging
logger = logging.getLogger(__name__)

from app.utils.jwt_utils import get_username_from_request as jwt_get_username

router = APIRouter(prefix="/system-prompts", tags=["system-prompts"])

# Base path for original prompt files (fallback)
# Updated to use new YAML-based app structure
PROMPTS_BASE_PATH = Path(__file__).parent.parent / "apps" / "chat" / "prompts"

# System Context Configuration
SYSTEM_CONTEXT_FOLDER = "system-context"
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
MAX_TOTAL_SIZE_PER_AGENT = 100 * 1024 * 1024  # 100MB
ALLOWED_MIME_TYPES = {
    # Text / markup
    "text/plain", "text/csv", "text/markdown", "text/tab-separated-values",
    "text/x-python", "text/x-r-source", "text/yaml", "text/xml",
    # Application / structured
    "application/pdf", "application/json", "application/x-ipynb+json",
    "application/x-yaml", "application/xml", "application/sql",
    "application/toml",
    # Word documents
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/msword",
    # Images
    "image/jpeg", "image/png", "image/gif", "image/webp",
}
ALLOWED_EXTENSIONS = {
    # Plain text / markup
    ".txt", ".md", ".log",
    # Tabular
    ".csv", ".tsv",
    # Code / query
    ".sql", ".py", ".r",
    # Config / data
    ".yaml", ".yml", ".toml", ".xml", ".json", ".ipynb",
    # Documents
    ".pdf", ".docx", ".doc",
    # Images
    ".jpg", ".jpeg", ".png", ".gif", ".webp",
}

def _sanitize_system_context_relative_path(raw: str) -> str:
    """Normalize relative path for S3 keys: allow nested folders, block traversal."""
    if not raw or "\x00" in raw or ".." in raw:
        raise HTTPException(status_code=400, detail="Invalid filename")

    normalized = "/".join(p for p in raw.replace("\\", "/").split("/") if p and p != ".")

    if not normalized or len(normalized) > 2048 or normalized.count("/") > 64:
        raise HTTPException(status_code=400, detail="Invalid path length or depth")

    return normalized


def _resolve_context_upload_name(
    file: UploadFile,
    stored_filename: str | None,
    relative_path: str | None,
) -> str:
    """Prefer Form `stored_filename` (omniagent-web); else combine relative_path + basename."""
    if stored_filename and stored_filename.strip():
        return _sanitize_system_context_relative_path(stored_filename)

    base_name = (file.filename or "").strip()
    if not base_name:
        raise HTTPException(status_code=400, detail="Filename is required")

    if relative_path and relative_path.strip():
        return _sanitize_system_context_relative_path(f"{relative_path}/{Path(base_name).name}")

    return _sanitize_system_context_relative_path(base_name)


async def _clear_conversation_states_for_agent(agent_name: str) -> int:
    """
    Clear conversation states for all active sessions of a specific agent.
    This ensures existing conversations will reload system context files on next message.

    Returns:
        Number of sessions cleared
    """
    try:
        from sqlalchemy import text

        from app.storage.connection import get_session

        # Use proper session management with cleanup
        db_gen = get_session()
        db_conn = next(db_gen)

        try:
            # Convert agent_name to app_name for database lookup
            app_name = agent_service.get_app_name(agent_name)
            if not app_name:
                logger.warning(f"Unknown agent name: {agent_name}")
                return 0

            # Get all active sessions for this agent type from adk_sessions table
            result = db_conn.execute(text("""
                SELECT DISTINCT session_id
                FROM adk_sessions
                WHERE app_name = :app_name
                AND updated_at > NOW() - INTERVAL '7 days'
            """), {"app_name": app_name})

            active_sessions = [row[0] for row in result.fetchall()]

            if not active_sessions:
                logger.debug(f"No active sessions found for agent {agent_name}")
                return 0

            # Clear checkpointer data for each session
            cleared_sessions = 0
            checkpoint_tables = ["checkpoints", "checkpoint_writes", "checkpoint_blobs"]

            for table_name in checkpoint_tables:
                # Check if table exists first
                table_check = db_conn.execute(text("""
                    SELECT COUNT(*) FROM information_schema.tables
                    WHERE table_name = :table_name AND table_schema = 'public'
                """), {"table_name": table_name}).scalar()

                if table_check > 0:
                    # Clear records for all active sessions of this agent
                    for session_id in active_sessions:
                        result = db_conn.execute(text(f"""
                            DELETE FROM {table_name} WHERE thread_id = :thread_id
                        """), {"thread_id": session_id})

                        if table_name == "checkpoints" and result.rowcount > 0:
                            cleared_sessions += 1

            db_conn.commit()
            logger.debug(f"Cleared conversation states for {cleared_sessions} sessions of agent {agent_name}")
            return cleared_sessions

        finally:
            try:
                next(db_gen, None)  # Close the session
            except StopIteration:
                pass

    except Exception as e:
        logger.warning(f"Error clearing conversation states for agent {agent_name}: {e}")
        return 0


class SystemPromptInfo(BaseModel):
    """Information about a system prompt."""
    agent_name: str
    display_name: str
    file_name: str
    exists: bool
    size_bytes: int | None = None
    last_modified: str | None = None


class SystemPromptContent(BaseModel):
    """Content of a system prompt."""
    agent_name: str
    content: str


class SystemPromptUpdateRequest(BaseModel):
    """Request model for updating system prompt content."""
    content: str


class SystemContextFile(BaseModel):
    """Information about a system context file."""
    filename: str
    size_bytes: int
    last_modified: str
    content_type: str
    s3_key: str
    is_active: bool = True  # Whether this file is selected for system context
    uploaded_by: str | None = None  # Username of person who uploaded the file


class SystemContextFilesList(BaseModel):
    """List of system context files for an agent."""
    agent_name: str
    files: list[SystemContextFile]
    total_files: int
    total_size_bytes: int


class SystemContextUploadResponse(BaseModel):
    """Response for system context file upload."""
    filename: str
    success: bool
    message: str
    conflict: bool = False
    existing_file: SystemContextFile | None = None


class SystemContextConflictResolution(BaseModel):
    """Request to resolve file upload conflicts."""
    overwrite: bool = False


class SystemContextFileSelectionRequest(BaseModel):
    """Request to update file selection status."""
    is_active: bool


class SystemContextFileSelectionsRequest(BaseModel):
    """Request to update multiple file selections."""
    selections: dict[str, bool]  # filename -> is_active mapping


def get_display_name(agent_name: str) -> str:
    """Convert agent name to display name."""
    display_name = agent_service.get_display_name(agent_name)
    if display_name:
        return display_name
    return agent_name.replace("_", " ").title()


def get_original_prompt_file_path(agent_name: str) -> Path:
    """Get the full path to the original prompt file."""
    prompt_filename = agent_service.get_prompt_filename(agent_name)
    if prompt_filename:
        return PROMPTS_BASE_PATH / prompt_filename
    raise ValueError(f"Unknown agent: {agent_name}")

def get_effective_prompt_content(agent_name: str, repository: SystemPromptOverrideRepository, username: str = None) -> tuple[str, bool]:
    """Get effective prompt content (override if exists, otherwise original). Returns (content, is_override)"""
    if not agent_service.exists(agent_name):
        raise ValueError(f"Unknown agent: {agent_name}")

    # Check for override in database first
    try:
        override = repository.get_override(agent_name, username)
        if override:
            return override.content, True
    except SQLAlchemyError as e:
        logger.error(f"Database error getting override for {agent_name}: {e}")
        # Continue to fallback to original file

    # Fall back to original file
    original_path = get_original_prompt_file_path(agent_name)
    if not original_path.exists():
        raise FileNotFoundError(f"Original prompt file for agent '{agent_name}' not found")

    try:
        with open(original_path, encoding="utf-8") as f:
            content = f.read()
        return content, False
    except Exception as e:
        raise OSError(f"Error reading original prompt file: {e}")



def get_username_from_request(request: Request) -> str:
    """Extract username from request cookies or headers using the JWT utility."""
    return jwt_get_username(request)

async def extract_groups_from_request(request: Request) -> list[str]:
    """Extract groups/roles from session-based authentication. Returns list of groups."""
    # Try to get session ID from cookies
    session_id = request.cookies.get("auth-session")
    if not session_id:
        # Fallback for development/testing
        groups_header = request.headers.get("X-Groups", "")
        return groups_header.split(",") if groups_header else []

    try:
        # Import here to avoid circular imports
        from app.routes.oidc import oidc_auth_manager

        # Get JWT token from Redis session store
        id_token = oidc_auth_manager.session_store.get_session_token(session_id, "id_token")
        if not id_token:
            logger.warning(f"No JWT token found in session {session_id}")
            return []

        # Verify and decode the JWT token with JWK rotation fallback
        from app.utils.jwt_utils import verify_token_with_jwk_fallback
        decoded_claims = await verify_token_with_jwk_fallback(id_token)

        # Extract groups/roles from verified JWT
        groups = []
        for groups_field in DEFAULT_JWT_GROUPS_FIELDS:
            groups_data = decoded_claims.get(groups_field, [])
            if groups_data:
                if isinstance(groups_data, list):
                    groups.extend(groups_data)
                elif isinstance(groups_data, str):
                    groups.append(groups_data)
                msg = f"System prompts: Extracted groups {groups} from JWT field '{groups_field}'"
                # logger.info(msg)
                break

        return groups

    except Exception as e:
        logger.warning(f"Error extracting groups from session: {e}")
        return []


async def extract_user_info_from_request(request: Request) -> tuple[str, list[str]]:
    """Extract username and groups/roles from request. Returns (username, groups)"""
    username = get_username_from_request(request)
    groups = await extract_groups_from_request(request)
    return (username, groups)

def can_edit_prompt(username: str, groups: list[str], agent_name: str) -> bool:
    """Check if user can edit specific prompt based on roles/groups."""
    # First check visibility - if user can't view the agent, they can't edit it
    if not can_view_agent(username, groups, agent_name):
        return False

    # Then check edit permissions
    # insights_generation is user-specific and open to all users
    if agent_name == "insights_generation":
        return True
    return can_edit_agent(groups, agent_name)

async def get_current_user_info(request: Request) -> tuple[str, list[str]]:
    """Dependency to get current username and groups."""
    return await extract_user_info_from_request(request)


def _get_s3_client():
    """Get S3 client for system context operations."""
    try:
        s3_client = get_s3_client_for_proxy(app_config.s3_region)
        return s3_client
    except Exception as e:
        logger.error(f"Failed to create S3 client: {e}")
        raise HTTPException(status_code=500, detail="S3 service unavailable")


def _get_bucket_name() -> str:
    """Extract bucket name from s3_bucket_path config."""
    bucket_path = app_config.s3_bucket_path

    if not bucket_path:
        logger.error("S3_BUCKET_PATH not configured. Please check your secret.ini file.")
        raise HTTPException(
            status_code=500,
            detail="S3 storage not configured. Please contact your administrator."
        )

    # Remove s3:// prefix if present
    bucket_path = bucket_path.removeprefix("s3://")

    # Remove trailing slashes
    bucket_path = bucket_path.rstrip("/")

    # Split by '/' and take the first part (bucket name)
    bucket_name = bucket_path.split("/")[0]

    if not bucket_name:
        logger.error(f"Invalid S3 bucket path: {app_config.s3_bucket_path}")
        raise HTTPException(
            status_code=500,
            detail="Invalid S3 configuration. Please contact your administrator."
        )

    return bucket_name


def _get_system_context_s3_key(agent_name: str, filename: str, username: str = None) -> str:
    """Generate S3 key for system context file. For user-specific agents, username is included in path."""
    safe_relative = _sanitize_system_context_relative_path(filename)

    # For insights_generation, make it user-specific
    if agent_name == "insights_generation" and username:
        # Sanitize username as well
        safe_username = username.replace("/", "_").replace("\\", "_")
        return f"{SYSTEM_CONTEXT_FOLDER}/{agent_name}/{safe_username}/{safe_relative}"

    return f"{SYSTEM_CONTEXT_FOLDER}/{agent_name}/{safe_relative}"


async def _get_existing_file_info_s3(
    agent_name: str, filename: str, username: str = None,
) -> SystemContextFile | None:
    s3_client = _get_s3_client()
    s3_key = _get_system_context_s3_key(agent_name, filename, username)

    try:
        response = s3_client.head_object(
            Bucket=_get_bucket_name(),
            Key=s3_key,
        )

        stored_content_type = response.get("ContentType", "application/octet-stream")
        content_type = stored_content_type

        file_ext = Path(filename).suffix.lower() if filename else ""
        if file_ext == ".md" and stored_content_type != "text/markdown":
            content_type = "text/markdown"
        elif file_ext == ".csv" and stored_content_type not in ["text/csv"]:
            content_type = "text/csv"
        elif file_ext == ".json" and stored_content_type != "application/json":
            content_type = "application/json"

        return SystemContextFile(
            filename=filename,
            size_bytes=response["ContentLength"],
            last_modified=response["LastModified"].isoformat(),
            content_type=content_type,
            s3_key=s3_key,
        )
    except ClientError as e:
        if e.response["Error"]["Code"] == "404":
            return None
        logger.error(f"Error checking S3 object: {e}")
        raise HTTPException(status_code=500, detail="Error checking existing file")


async def _list_system_context_files_s3(
    agent_name: str, username: str = None,
) -> SystemContextFilesList:
    s3_client = _get_s3_client()

    if agent_name == "insights_generation" and username:
        safe_username = username.replace("/", "_").replace("\\", "_")
        prefix = f"{SYSTEM_CONTEXT_FOLDER}/{agent_name}/{safe_username}/"
    else:
        prefix = f"{SYSTEM_CONTEXT_FOLDER}/{agent_name}/"

    try:
        response = s3_client.list_objects_v2(
            Bucket=_get_bucket_name(),
            Prefix=prefix,
        )

        from app.storage.connection import get_session
        from app.storage.system_context_selections_repository import (
            SystemContextSelectionsRepository,
        )

        session_generator = get_session()
        session = next(session_generator)
        selections_repo = SystemContextSelectionsRepository(session)
        file_selections = selections_repo.get_file_selections(agent_name)

        try:
            next(session_generator)
        except StopIteration:
            pass

        files = []
        total_size = 0

        for obj in response.get("Contents", []):
            filename = obj["Key"][len(prefix) :]
            if filename:
                is_active = file_selections.get(filename, True)

                uploaded_by = None
                try:
                    head_response = s3_client.head_object(
                        Bucket=_get_bucket_name(),
                        Key=obj["Key"],
                    )
                    uploaded_by = head_response.get("Metadata", {}).get("uploaded_by")
                except ClientError as e:
                    logger.warning(f"Could not retrieve metadata for {filename}: {e}")

                file_ext = Path(filename).suffix.lower() if filename else ""
                if file_ext == ".md":
                    content_type = "text/markdown"
                elif file_ext == ".csv":
                    content_type = "text/csv"
                elif file_ext == ".json":
                    content_type = "application/json"
                else:
                    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"

                file_info = SystemContextFile(
                    filename=filename,
                    size_bytes=obj["Size"],
                    last_modified=obj["LastModified"].isoformat(),
                    content_type=content_type,
                    s3_key=obj["Key"],
                    is_active=is_active,
                    uploaded_by=uploaded_by,
                )
                files.append(file_info)
                total_size += obj["Size"]

        return SystemContextFilesList(
            agent_name=agent_name,
            files=files,
            total_files=len(files),
            total_size_bytes=total_size,
        )
    except ClientError as e:
        logger.error(f"Error listing S3 objects: {e}")
        raise HTTPException(status_code=500, detail="Error listing files")


def _put_system_context_to_s3(
    agent_name: str,
    logical_name: str,
    username: str,
    file_content: bytes,
    content_type: str,
) -> None:
    s3_client = _get_s3_client()
    s3_key = _get_system_context_s3_key(agent_name, logical_name, username)
    s3_client.put_object(
        Bucket=_get_bucket_name(),
        Key=s3_key,
        Body=file_content,
        ContentType=content_type,
        Metadata={
            "uploaded_by": username,
            "agent_name": agent_name,
        },
    )


def _delete_system_context_from_s3(s3_key: str) -> None:
    s3_client = _get_s3_client()
    s3_client.delete_object(
        Bucket=_get_bucket_name(),
        Key=s3_key,
    )


def _download_system_context_file_s3(
    agent_name: str,
    filename: str,
    username: str,
    existing_file: SystemContextFile,
):
    s3_client = _get_s3_client()
    s3_key = _get_system_context_s3_key(agent_name, filename, username)

    response = s3_client.get_object(
        Bucket=_get_bucket_name(),
        Key=s3_key,
    )

    encoded_filename = urllib.parse.quote(filename.encode("utf-8"))

    return StreamingResponse(
        response["Body"],
        media_type=existing_file.content_type,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}",
            "Content-Length": str(existing_file.size_bytes),
        },
    )


def _preview_system_context_file_s3(
    agent_name: str,
    filename: str,
    username: str,
    existing_file: SystemContextFile,
):
    s3_client = _get_s3_client()
    s3_key = _get_system_context_s3_key(agent_name, filename, username)

    response = s3_client.get_object(
        Bucket=_get_bucket_name(),
        Key=s3_key,
    )

    media_type = existing_file.content_type
    if existing_file.content_type in ["text/csv", "text/markdown", "application/json"]:
        media_type = "text/plain"

    return StreamingResponse(
        response["Body"],
        media_type=media_type,
        headers={
            "Content-Length": str(existing_file.size_bytes),
            "Cache-Control": "no-cache",
        },
    )


def _validate_file_upload(file: UploadFile, logical_name: str | None = None) -> None:
    """Validate uploaded file type and size."""
    if file.size and file.size > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum size is {MAX_FILE_SIZE // (1024*1024)}MB"
        )

    name_for_ext = logical_name or file.filename
    # Check file extension (use last path segment for nested paths)
    if name_for_ext:
        file_ext = Path(name_for_ext).suffix.lower()
        if file_ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"File type not allowed. Supported extensions: {', '.join(ALLOWED_EXTENSIONS)}"
            )

    # Check MIME type
    if file.content_type and file.content_type not in ALLOWED_MIME_TYPES:
        logger.warning(
            f"Potentially unsupported MIME type: {file.content_type} for file: {name_for_ext or file.filename}"
        )


async def _get_existing_file_info(agent_name: str, filename: str, username: str = None) -> SystemContextFile | None:
    """Check if file already exists in S3 (or local dev folder) and return its info."""
    return await _get_existing_file_info_s3(agent_name, filename, username)


async def _list_system_context_files(agent_name: str, username: str = None) -> SystemContextFilesList:
    """List all system context files for an agent with selection status."""
    return await _list_system_context_files_s3(agent_name, username)


# System Context API Endpoints

@router.get("/{agent_name}/context/files", response_model=SystemContextFilesList)
async def list_system_context_files(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
):
    """List all system context files for an agent. Available to all users who can view the agent."""
    if not agent_service.exists(agent_name):
        raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")

    username, groups = user_info

    # Check if user can view this agent
    if not can_view_agent(username, groups, agent_name):
        raise HTTPException(
            status_code=403,
            detail=f"Access denied to '{agent_name}'"
        )

    return await _list_system_context_files(agent_name, username)


@router.post("/{agent_name}/context/upload")
async def upload_system_context_file(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    file: UploadFile = File(...),
    overwrite: bool = Form(False),
    stored_filename: str | None = Form(None),
    relative_path: str | None = Form(None),
):
    """Upload a system context file for an agent."""
    if not agent_service.exists(agent_name):
        raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")

    username, groups = user_info
    if not can_edit_prompt(username, groups, agent_name):
        raise HTTPException(
            status_code=403,
            detail=f"User '{username}' does not have permission to manage context files for '{agent_name}'. Only admins can upload files."
        )

    logical_name = _resolve_context_upload_name(file, stored_filename, relative_path)

    # Validate file
    _validate_file_upload(file, logical_name)

    # Check if file already exists
    existing_file = await _get_existing_file_info(agent_name, logical_name, username)
    if existing_file and not overwrite:
        return SystemContextUploadResponse(
            filename=logical_name,
            success=False,
            message="File already exists",
            conflict=True,
            existing_file=existing_file
        )

    # Check total size limit
    current_files = await _list_system_context_files(agent_name, username)
    if not overwrite and (current_files.total_size_bytes + file.size) > MAX_TOTAL_SIZE_PER_AGENT:
        raise HTTPException(
            status_code=413,
            detail=f"Total storage limit exceeded. Maximum {MAX_TOTAL_SIZE_PER_AGENT // (1024*1024)}MB per agent"
        )

    try:
        file_content = await file.read()

        # Determine content type with explicit mapping for common file types
        content_type = file.content_type
        if not content_type:
            file_ext = Path(logical_name).suffix.lower() if logical_name else ""
            if file_ext == ".md":
                content_type = "text/markdown"
            elif file_ext == ".csv":
                content_type = "text/csv"
            elif file_ext == ".json":
                content_type = "application/json"
            else:
                content_type = mimetypes.guess_type(logical_name)[0] or "application/octet-stream"

        _put_system_context_to_s3(
            agent_name, logical_name, username, file_content, content_type
        )

        logger.info(f"Uploaded system context file {logical_name} for agent {agent_name} by user {username}")

        # Initialize file selection (default to active)
        from app.storage.connection import get_session
        from app.storage.system_context_selections_repository import (
            SystemContextSelectionsRepository,
        )

        session_generator = get_session()
        session = next(session_generator)

        try:
            selections_repo = SystemContextSelectionsRepository(session)
            selections_repo.initialize_file_selections(
                agent_name=agent_name,
                filenames=[logical_name],
                updated_by=username
            )
        except Exception as e:
            logger.warning(f"Failed to initialize file selection for {logical_name}: {e}")
        finally:
            try:
                next(session_generator)
            except StopIteration:
                pass

        # Clear agent cache and conversation states to ensure new context files are loaded immediately
        try:
            from app.streaming.agent_config import clear_agent_cache
            clear_agent_cache()
            logger.info(f"Cleared agent cache after system context file upload for {agent_name}")

            # Clear conversation states so existing sessions pick up the new context file
            await _clear_conversation_states_for_agent(agent_name)
            logger.info(f"Cleared conversation states after system context file upload for {agent_name}")
        except Exception as cache_error:
            logger.warning(f"Could not clear agent cache/states: {cache_error}")

        return SystemContextUploadResponse(
            filename=logical_name,
            success=True,
            message="File uploaded successfully"
        )

    except ClientError as e:
        logger.error(f"Error uploading to S3: {e}")
        raise HTTPException(status_code=500, detail="Error uploading file")


@router.delete("/{agent_name}/context/files/{filename:path}")
async def delete_system_context_file(
    agent_name: str,
    filename: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
):
    """Delete a system context file for an agent."""
    if not agent_service.exists(agent_name):
        raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")

    username, groups = user_info
    if not can_edit_prompt(username, groups, agent_name):
        raise HTTPException(
            status_code=403,
            detail=f"User '{username}' does not have permission to manage context files for '{agent_name}'. Only admins can delete files."
        )

    # Check if file exists
    existing_file = await _get_existing_file_info(agent_name, filename, username)
    if not existing_file:
        raise HTTPException(status_code=404, detail="File not found")

    s3_key = _get_system_context_s3_key(agent_name, filename, username)

    try:
        _delete_system_context_from_s3(s3_key)

        logger.info(f"Deleted system context file {filename} for agent {agent_name} by user {username}")

        # Remove file selection record
        from app.storage.connection import get_session
        from app.storage.system_context_selections_repository import (
            SystemContextSelectionsRepository,
        )

        session_generator = get_session()
        session = next(session_generator)

        try:
            selections_repo = SystemContextSelectionsRepository(session)
            selections_repo.remove_file_selection(agent_name, filename)
        except Exception as e:
            logger.warning(f"Failed to remove file selection for {filename}: {e}")
        finally:
            try:
                next(session_generator)
            except StopIteration:
                pass

        # Clear agent cache and conversation states to ensure deleted context files are no longer loaded
        try:
            from app.streaming.agent_config import clear_agent_cache
            clear_agent_cache()
            logger.info(f"Cleared agent cache after system context file deletion for {agent_name}")

            # Clear conversation states so existing sessions pick up the change
            await _clear_conversation_states_for_agent(agent_name)
            logger.info(f"Cleared conversation states after system context file deletion for {agent_name}")
        except Exception as cache_error:
            logger.warning(f"Could not clear agent cache/states: {cache_error}")

        return {"success": True, "message": "File deleted successfully"}

    except ClientError as e:
        logger.error(f"Error deleting from S3: {e}")
        raise HTTPException(status_code=500, detail="Error deleting file")


@router.get("/{agent_name}/context/files/{filename:path}/preview")
async def preview_system_context_file(
    agent_name: str,
    filename: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
):
    """Preview a system context file for an agent (inline viewing). Available to all users who can view the agent."""
    if not agent_service.exists(agent_name):
        raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")

    username, groups = user_info

    # Check if user can view this agent
    if not can_view_agent(username, groups, agent_name):
        raise HTTPException(
            status_code=403,
            detail=f"Access denied to '{agent_name}'"
        )

    # Check if file exists
    existing_file = await _get_existing_file_info(agent_name, filename, username)
    if not existing_file:
        raise HTTPException(status_code=404, detail="File not found")

    try:
        return _preview_system_context_file_s3(
            agent_name, filename, username, existing_file
        )

    except ClientError as e:
        logger.error(f"Error previewing from S3: {e}")
        raise HTTPException(status_code=500, detail="Error previewing file")


@router.get("/{agent_name}/context/files/{filename:path}")
async def download_system_context_file(
    agent_name: str,
    filename: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
):
    """Download a system context file for an agent. Available to all users who can view the agent."""
    if not agent_service.exists(agent_name):
        raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")

    username, groups = user_info

    # Check if user can view this agent
    if not can_view_agent(username, groups, agent_name):
        raise HTTPException(
            status_code=403,
            detail=f"Access denied to '{agent_name}'"
        )

    # Check if file exists
    existing_file = await _get_existing_file_info(agent_name, filename, username)
    if not existing_file:
        raise HTTPException(status_code=404, detail="File not found")

    try:
        return _download_system_context_file_s3(
            agent_name, filename, username, existing_file
        )

    except ClientError as e:
        logger.error(f"Error downloading from S3: {e}")
        raise HTTPException(status_code=500, detail="Error downloading file")


@router.put("/{agent_name}/context/files/{filename:path}/selection")
async def update_system_context_file_selection(
    agent_name: str,
    filename: str,
    request: SystemContextFileSelectionRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
):
    """Update the selection status of a system context file."""
    if not agent_service.exists(agent_name):
        raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")

    username, groups = user_info
    if not can_edit_prompt(username, groups, agent_name):
        raise HTTPException(
            status_code=403,
            detail=f"User '{username}' does not have permission to manage context files for '{agent_name}'. Only admins can modify file selections."
        )

    # Check if file exists
    existing_file = await _get_existing_file_info(agent_name, filename, username)
    if not existing_file:
        raise HTTPException(status_code=404, detail="File not found")

    # Update selection in database
    from app.storage.connection import get_session
    from app.storage.system_context_selections_repository import (
        SystemContextSelectionsRepository,
    )

    session_generator = get_session()
    session = next(session_generator)

    try:
        selections_repo = SystemContextSelectionsRepository(session)
        success = selections_repo.set_file_selection(
            agent_name=agent_name,
            filename=filename,
            is_active=request.is_active,
            updated_by=username
        )

        if success:
            logger.info(f"Updated selection for {agent_name}/{filename} to {request.is_active} by {username}")

            # Clear agent cache and conversation states to ensure selection changes are applied immediately
            try:
                from app.streaming.agent_config import clear_agent_cache
                clear_agent_cache()
                logger.info(f"Cleared agent cache after system context file selection change for {agent_name}")

                # Clear conversation states so existing sessions pick up the selection change
                await _clear_conversation_states_for_agent(agent_name)
                logger.info(f"Cleared conversation states after system context file selection change for {agent_name}")
            except Exception as cache_error:
                logger.warning(f"Could not clear agent cache/states: {cache_error}")

            return {
                "success": True,
                "message": "File selection updated successfully",
                "filename": filename,
                "is_active": request.is_active
            }
        raise HTTPException(status_code=500, detail="Failed to update file selection")

    finally:
        try:
            next(session_generator)
        except StopIteration:
            pass


@router.put("/{agent_name}/context/files/selections")
async def update_multiple_system_context_file_selections(
    agent_name: str,
    request: SystemContextFileSelectionsRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
):
    """Update the selection status of multiple system context files."""
    if not agent_service.exists(agent_name):
        raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")

    username, groups = user_info
    if not can_edit_prompt(username, groups, agent_name):
        raise HTTPException(
            status_code=403,
            detail=f"User '{username}' does not have permission to manage context files for '{agent_name}'. Only admins can modify file selections."
        )

    # Update selections in database
    from app.storage.connection import get_session
    from app.storage.system_context_selections_repository import (
        SystemContextSelectionsRepository,
    )

    session_generator = get_session()
    session = next(session_generator)

    try:
        selections_repo = SystemContextSelectionsRepository(session)
        success = selections_repo.set_multiple_selections(
            agent_name=agent_name,
            selections=request.selections,
            updated_by=username
        )

        if success:
            active_count = sum(1 for is_active in request.selections.values() if is_active)
            logger.info(f"Updated {len(request.selections)} file selections for {agent_name} by {username}")

            # Clear agent cache and conversation states to ensure selection changes are applied immediately
            try:
                from app.streaming.agent_config import clear_agent_cache
                clear_agent_cache()
                logger.info(f"Cleared agent cache after multiple system context file selection changes for {agent_name}")

                # Clear conversation states so existing sessions pick up the selection changes
                await _clear_conversation_states_for_agent(agent_name)
                logger.info(f"Cleared conversation states after multiple system context file selection changes for {agent_name}")
            except Exception as cache_error:
                logger.warning(f"Could not clear agent cache/states: {cache_error}")

            return {
                "success": True,
                "message": f"Updated {len(request.selections)} file selections",
                "active_files": active_count,
                "total_files": len(request.selections)
            }
        raise HTTPException(status_code=500, detail="Failed to update file selections")

    finally:
        try:
            next(session_generator)
        except StopIteration:
            pass


@router.get("/", response_model=list[SystemPromptInfo])
async def list_system_prompts(
    db: Annotated[Session, Depends(get_session)],
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
):
    """List all available system prompts. Hidden tiles are filtered based on user permissions."""
    repository = SystemPromptOverrideRepository(db)
    username, groups = user_info
    prompts = []

    def _app_sort_key(app) -> tuple:
        """Sort: Insights Lab first, then public, hidden, restricted — each alphabetical."""
        name = app.get_agent_name()
        if name == "insights_generation":
            return (0, "")
        hidden = app.is_hidden()
        restricted = app.is_restricted()
        display = get_display_name(name).lower()
        if restricted:
            return (3, display)
        if hidden:
            return (2, display)
        return (1, display)

    for app in sorted(agent_service.get_chat_apps().values(), key=_app_sort_key):
        agent_name = app.get_agent_name()

        # Filter based on visibility - skip agents the user cannot view
        if not can_view_agent(username, groups, agent_name):
            continue

        file_name = app.get_prompt_filename()
        try:
            # Check for override in database
            override = repository.get_override(agent_name)
            original_path = get_original_prompt_file_path(agent_name)

            prompt_info = SystemPromptInfo(
                agent_name=agent_name,
                display_name=get_display_name(agent_name),
                file_name=file_name,
                exists=override is not None or original_path.exists()
            )

            if override:
                # Use override metadata
                prompt_info.size_bytes = len(override.content.encode("utf-8"))
                prompt_info.last_modified = override.updated_at.timestamp()
            elif original_path.exists():
                # Use original file metadata
                stat = original_path.stat()
                prompt_info.size_bytes = stat.st_size
                prompt_info.last_modified = stat.st_mtime

            prompts.append(prompt_info)

        except Exception as e:
            logger.error(f"Error processing agent {agent_name}: {e}")
            # Continue with other agents, but mark this one as not existing
            prompts.append(SystemPromptInfo(
                agent_name=agent_name,
                display_name=get_display_name(agent_name),
                file_name=file_name,
                exists=False
            ))

    return prompts


@router.get("/permissions/{agent_name}")
async def get_user_permissions(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
):
    """Get user permissions for a specific agent."""
    if not agent_service.exists(agent_name):
        raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")

    username, groups = user_info
    return {
        "can_edit": can_edit_prompt(username, groups, agent_name),
        "can_edit_context": can_edit_prompt(username, groups, agent_name),  # Same as prompt editing for now
        "can_view": can_view_agent(username, groups, agent_name),
        "username": username
    }


@router.get("/{agent_name}", response_model=SystemPromptContent)
async def get_system_prompt(
    agent_name: str,
    db: Annotated[Session, Depends(get_session)],
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
):
    """Get the content of a specific system prompt."""
    if not agent_service.exists(agent_name):
        raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")

    username, groups = user_info

    # Check if user can view this agent
    if not can_view_agent(username, groups, agent_name):
        raise HTTPException(
            status_code=403,
            detail=f"Access denied to '{agent_name}'"
        )

    repository = SystemPromptOverrideRepository(db)

    try:
        content, is_override = get_effective_prompt_content(agent_name, repository, username)

        return SystemPromptContent(
            agent_name=agent_name,
            content=content
        )
    except (FileNotFoundError, ValueError) as e:
        raise HTTPException(status_code=404, detail=str(e))
    except (OSError, SQLAlchemyError) as e:
        logger.error(f"Error reading prompt content for {agent_name}: {e}")
        raise HTTPException(status_code=500, detail=f"Error reading prompt content: {e!s}")



@router.put("/{agent_name}", response_model=SystemPromptContent)
async def update_system_prompt(
    agent_name: str,
    request: SystemPromptUpdateRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Annotated[Session, Depends(get_session)]
):
    """Update the content of a system prompt."""
    if not agent_service.exists(agent_name):
        raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")
    username, groups = user_info

    # Check edit permission
    if not can_edit_prompt(username, groups, agent_name):
        raise HTTPException(
            status_code=403,
            detail=f"User '{username}' does not have permission to edit '{agent_name}' prompt"
        )

    repository = SystemPromptOverrideRepository(db)

    try:
        # Use upsert to create or update the override
        repository.upsert_override(agent_name, request.content, username)

        logger.info("System prompt override for '%s' updated by user '%s'", agent_name, username)

        # Clear agent cache to ensure new instructions are loaded
        try:
            from app.streaming.agent_config import clear_agent_cache
            clear_agent_cache()
            logger.info(f"Cleared agent cache after system prompt update for {agent_name}")
        except Exception as cache_error:
            logger.warning(f"Could not clear agent cache: {cache_error}")

        return SystemPromptContent(
            agent_name=agent_name,
            content=request.content
        )
    except SQLAlchemyError as e:
        logger.exception("Database error updating prompt %s", agent_name)
        raise HTTPException(status_code=500, detail=f"Database error: {e!s}") from e
    except Exception as e:
        logger.exception("Error updating prompt %s", agent_name)
        raise HTTPException(status_code=500, detail=f"Error updating prompt: {e!s}") from e


@router.post("/{agent_name}/refresh-conversations")
async def refresh_agent_conversations(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Annotated[Session, Depends(get_session)]
):
    """
    Refresh all active conversations for an agent to pick up system prompt changes.
    This endpoint clears conversation states so that new messages will load the updated system prompt.
    """
    if not agent_service.exists(agent_name):
        raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")

    username, groups = user_info

    # Check edit permission (same as system prompt editing)
    if not can_edit_prompt(username, groups, agent_name):
        raise HTTPException(
            status_code=403,
            detail=f"User '{username}' does not have permission to refresh conversations for '{agent_name}'"
        )

    try:
        # Clear all conversation states for this agent
        from sqlalchemy import text

        from app.storage.connection import get_session

        # Use proper session management with cleanup
        db_gen = get_session()
        db_conn = next(db_gen)

        try:
            # Get all active sessions for this agent type from conversation_messages table
            result = db_conn.execute(text("""
                SELECT DISTINCT session_id
                FROM conversation_messages
                WHERE agent_type = :agent_name
                AND created_at > NOW() - INTERVAL '7 days'
            """), {"agent_name": agent_name})

            active_sessions = [row[0] for row in result.fetchall()]

            if not active_sessions:
                logger.info(f"No active sessions found for agent {agent_name}")
                return {
                    "message": f"No active conversations found for agent '{agent_name}'",
                    "sessions_refreshed": 0,
                    "agent_name": agent_name
                }

            # Clear checkpointer data for each session
            cleared_sessions = 0
            checkpoint_tables = ["checkpoints", "checkpoint_writes", "checkpoint_blobs"]

            for table_name in checkpoint_tables:
                # Check if table exists first
                table_check = db_conn.execute(text("""
                    SELECT COUNT(*) FROM information_schema.tables
                    WHERE table_name = :table_name AND table_schema = 'public'
                """), {"table_name": table_name}).scalar()

                if table_check > 0:
                    # Clear records for all active sessions of this agent
                    for session_id in active_sessions:
                        result = db_conn.execute(text(f"""
                            DELETE FROM {table_name} WHERE thread_id = :thread_id
                        """), {"thread_id": session_id})

                        if table_name == "checkpoints" and result.rowcount > 0:
                            cleared_sessions += 1

            db_conn.commit()

            # Clear agent cache
            try:
                from app.streaming.agent_config import clear_agent_cache
                clear_agent_cache()
                logger.info("Cleared agent cache for conversation refresh")
            except Exception as cache_error:
                logger.warning(f"Could not clear agent cache: {cache_error}")

            logger.info(f"Successfully refreshed {cleared_sessions} conversations for agent {agent_name}")

            return {
                "message": f"Successfully refreshed conversations for agent '{agent_name}'. Users will need to send a new message to see updated system prompt.",
                "sessions_refreshed": cleared_sessions,
                "agent_name": agent_name,
                "note": "Existing conversations will load the new system prompt on the next user message."
            }

        finally:
            try:
                next(db_gen, None)  # Close the session
            except StopIteration:
                pass

    except Exception as e:
        logger.exception(f"Error refreshing conversations for agent {agent_name}")
        raise HTTPException(status_code=500, detail=f"Error refreshing conversations: {e!s}") from e


@router.post("/{agent_name}/context/refresh-conversations")
async def refresh_agent_conversations_for_context_changes(
    agent_name: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Annotated[Session, Depends(get_session)]
):
    """
    Refresh all active conversations for an agent to pick up system context file changes.
    This endpoint clears conversation states so that new messages will load the updated system context files.
    """
    if not agent_service.exists(agent_name):
        raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")

    username, groups = user_info

    # Check edit permission (same as system context file editing)
    if not can_edit_prompt(username, groups, agent_name):
        raise HTTPException(
            status_code=403,
            detail=f"User '{username}' does not have permission to refresh conversations for '{agent_name}'"
        )

    try:
        # Clear agent cache
        try:
            from app.streaming.agent_config import clear_agent_cache
            clear_agent_cache()
            logger.info("Cleared agent cache for system context refresh")
        except Exception as cache_error:
            logger.warning(f"Could not clear agent cache: {cache_error}")

        # Clear conversation states for this agent
        cleared_sessions = await _clear_conversation_states_for_agent(agent_name)

        if cleared_sessions == 0:
            return {
                "message": f"No active conversations found for agent '{agent_name}'",
                "sessions_refreshed": 0,
                "agent_name": agent_name
            }

        logger.info(f"Successfully refreshed {cleared_sessions} conversations for agent {agent_name} (system context changes)")

        return {
            "message": f"Successfully refreshed conversations for agent '{agent_name}'. Users will see updated system context files on their next message.",
            "sessions_refreshed": cleared_sessions,
            "agent_name": agent_name,
            "note": "Existing conversations will load the new system context files on the next user message."
        }

    except Exception as e:
        logger.exception(f"Error refreshing conversations for system context changes in agent {agent_name}")
        raise HTTPException(status_code=500, detail=f"Error refreshing conversations: {e!s}") from e

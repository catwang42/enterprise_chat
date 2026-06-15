"""
Message Banner Routes

This module provides API endpoints for managing site-wide message banners.
Admins can create, update, and delete banners. All users can view active banners.
"""

import logging
from datetime import datetime
from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.config.permissions import GLOBAL_ADMIN_GROUPS
from app.services.auth_service import AuthService
from app.storage.connection import get_session
from app.storage.message_banner_repository import MessageBannerRepository

# Configure logging
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/banners", tags=["Message Banner"])

# Initialize services
auth_service = AuthService()


# Pydantic models
class MessageBannerRequest(BaseModel):
    """Request model for creating/updating message banners."""
    title: str = Field(..., min_length=1, max_length=200, description="Banner title")
    message: str = Field(..., min_length=1, description="Banner message content")
    banner_type: str = Field(..., description="Banner type: info, warning, or error")
    effective_date: datetime = Field(..., description="When banner should start showing")
    expiry_date: datetime = Field(..., description="When banner should stop showing")
    priority: int = Field(0, description="Display priority (higher values shown first)")
    is_active: bool = Field(True, description="Whether banner is active")

    class Config:
        json_schema_extra = {
            "example": {
                "title": "System Maintenance",
                "message": "Scheduled maintenance will occur on Sunday from 2-4 AM UTC",
                "banner_type": "info",
                "effective_date": "2025-11-24T00:00:00Z",
                "expiry_date": "2025-11-25T00:00:00Z",
                "priority": 10,
                "is_active": True
            }
        }


class MessageBannerResponse(BaseModel):
    """Response model for message banner operations."""
    id: int
    title: str
    message: str
    banner_type: str
    is_active: bool
    priority: int
    effective_date: datetime
    expiry_date: datetime
    created_at: datetime
    created_by: str
    updated_at: datetime
    modified_by: str

    class Config:
        from_attributes = True


class ActiveBannerResponse(BaseModel):
    """Response model for active banners (public endpoint)."""
    id: int
    title: str
    message: str
    banner_type: str
    priority: int

    class Config:
        from_attributes = True


class MessageBannerOperationResponse(BaseModel):
    """Response for banner create/update/delete operations."""
    success: bool
    message: str
    banner: Optional[MessageBannerResponse] = None


# Dependencies
async def get_current_user_info(request: Request) -> tuple[str, list[str]]:
    """Dependency to get current username and groups."""
    return await auth_service.extract_user_info_from_request(request)


def check_admin_permission(user_info: tuple[str, list[str]]) -> str:
    """
    Check if user has admin permission for message banner management.
    Only users in global admin groups can manage banners.
    Returns username if authorized, raises HTTPException otherwise.
    """
    username, groups = user_info
    
    # Only allow global admin groups
    if not any(group in GLOBAL_ADMIN_GROUPS for group in groups):
        raise HTTPException(
            status_code=403,
            detail=f"User '{username}' does not have admin permissions to manage message banners. Only global admins can manage site-wide banners."
        )
    
    logger.info(f"Admin access granted to user '{username}' for message banner management")
    return username


# Route handlers

@router.get("/active", response_model=List[ActiveBannerResponse])
async def get_active_banners(
    session: Annotated[Session, Depends(get_session)]
):
    """
    Get all currently active banners for display.
    
    This endpoint is public and returns only banners that:
    - Have is_active=True
    - Have effective_date <= current time
    - Have expiry_date > current time OR expiry_date is NULL
    
    Banners are ordered by priority (descending) then created_at (ascending).
    """
    try:
        repository = MessageBannerRepository(session)
        banners = repository.get_active_banners()
        
        # Return only public-facing fields
        return [
            ActiveBannerResponse(
                id=banner.id,
                title=banner.title,
                message=banner.message,
                banner_type=banner.banner_type,
                priority=banner.priority
            )
            for banner in banners
        ]
    except Exception as e:
        logger.error(f"Error fetching active banners: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/", response_model=List[MessageBannerResponse])
async def list_all_banners(
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """
    List all message banners (admin only).
    
    Returns all banners including inactive ones, ordered by creation date (newest first).
    """
    username = check_admin_permission(user_info)
    
    try:
        repository = MessageBannerRepository(session)
        banners = repository.get_all_banners()
        return [MessageBannerResponse.model_validate(banner) for banner in banners]
    except Exception as e:
        logger.error(f"Error listing banners for admin '{username}': {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/{banner_id}", response_model=MessageBannerResponse)
async def get_banner(
    banner_id: int,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """
    Get a specific message banner by ID (admin only).
    """
    username = check_admin_permission(user_info)
    
    try:
        repository = MessageBannerRepository(session)
        banner = repository.get_banner_by_id(banner_id)
        
        if not banner:
            raise HTTPException(
                status_code=404,
                detail=f"Banner with ID {banner_id} not found"
            )
        
        return MessageBannerResponse.model_validate(banner)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching banner {banner_id} for admin '{username}': {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post("/", response_model=MessageBannerOperationResponse, status_code=201)
async def create_banner(
    request: MessageBannerRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """
    Create a new message banner (admin only).
    """
    username = check_admin_permission(user_info)
    
    # Validate banner_type
    if request.banner_type not in ['info', 'warning', 'error']:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid banner_type '{request.banner_type}'. Must be one of: info, warning, error"
        )
    
    # Validate dates
    if request.expiry_date and request.expiry_date <= request.effective_date:
        raise HTTPException(
            status_code=400,
            detail="expiry_date must be after effective_date"
        )
    
    try:
        repository = MessageBannerRepository(session)
        banner = repository.create_banner(
            title=request.title,
            message=request.message,
            banner_type=request.banner_type,
            effective_date=request.effective_date,
            expiry_date=request.expiry_date,
            priority=request.priority,
            is_active=request.is_active,
            created_by=username
        )
        
        logger.info(f"Banner '{banner.title}' created by admin '{username}' with ID {banner.id}")
        
        return MessageBannerOperationResponse(
            success=True,
            message=f"Message banner created successfully with ID {banner.id}",
            banner=MessageBannerResponse.model_validate(banner)
        )
    except ValueError as e:
        logger.warning(f"Validation error creating banner for admin '{username}': {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Error creating banner for admin '{username}': {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.put("/{banner_id}", response_model=MessageBannerOperationResponse)
async def update_banner(
    banner_id: int,
    request: MessageBannerRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """
    Update an existing message banner (admin only).
    """
    username = check_admin_permission(user_info)
    
    # Validate banner_type
    if request.banner_type not in ['info', 'warning', 'error']:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid banner_type '{request.banner_type}'. Must be one of: info, warning, error"
        )
    
    # Validate dates
    if request.expiry_date and request.expiry_date <= request.effective_date:
        raise HTTPException(
            status_code=400,
            detail="expiry_date must be after effective_date"
        )
    
    try:
        repository = MessageBannerRepository(session)
        banner = repository.update_banner(
            banner_id=banner_id,
            title=request.title,
            message=request.message,
            banner_type=request.banner_type,
            effective_date=request.effective_date,
            expiry_date=request.expiry_date,
            priority=request.priority,
            is_active=request.is_active,
            modified_by=username
        )
        
        if not banner:
            raise HTTPException(
                status_code=404,
                detail=f"Banner with ID {banner_id} not found"
            )
        
        logger.info(f"Banner ID {banner_id} updated by admin '{username}'")
        
        return MessageBannerOperationResponse(
            success=True,
            message=f"Message banner {banner_id} updated successfully",
            banner=MessageBannerResponse.model_validate(banner)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating banner {banner_id} for admin '{username}': {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.delete("/{banner_id}", response_model=MessageBannerOperationResponse)
async def delete_banner(
    banner_id: int,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """
    Delete a message banner (admin only).
    
    Permanently removes the banner from the database.
    """
    username = check_admin_permission(user_info)
    
    try:
        repository = MessageBannerRepository(session)
        success = repository.delete_banner(banner_id, soft_delete=False)
        
        if not success:
            raise HTTPException(
                status_code=404,
                detail=f"Banner with ID {banner_id} not found"
            )
        
        logger.info(f"Banner ID {banner_id} permanently deleted by admin '{username}'")
        
        return MessageBannerOperationResponse(
            success=True,
            message=f"Message banner {banner_id} permanently deleted successfully"
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting banner {banner_id} for admin '{username}': {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


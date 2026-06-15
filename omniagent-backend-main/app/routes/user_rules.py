import logging
from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.routes.system_prompts import get_current_user_info
from app.storage.connection import get_session
from app.storage.user_rules_repository import UserRulesRepository
from app.streaming.agent_config import AgentCacheManager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/user-rules", tags=["user-rules"])


class UserRulesRequest(BaseModel):
    """Request model for user rules."""

    username: str
    rules_content: str


class UserRulesResponse(BaseModel):
    """Response model for user rules."""

    id: int
    username: str
    rules_content: Optional[str]
    created_at: str
    updated_at: str

    class Config:
        from_attributes = True


# Favorites-related models and endpoints (MUST come before /{username} wildcard route)
class ToggleFavoriteRequest(BaseModel):
    """Request model for toggling favorite status."""
    app_id: str


class UserFavoritesResponse(BaseModel):
    """Response model for user favorites."""
    favorites: List[str]


class ToggleFavoriteResponse(BaseModel):
    """Response model for toggle favorite action."""
    app_id: str
    is_favorite: bool


@router.get("/favorites", response_model=UserFavoritesResponse)
async def get_user_favorites(
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Get all favorite app IDs for the current user."""
    username, _ = user_info
    repository = UserRulesRepository(session)
    
    try:
        favorites = repository.get_user_favorites(username)
        return UserFavoritesResponse(favorites=favorites)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving favorites: {str(e)}")


@router.post("/favorites/toggle", response_model=ToggleFavoriteResponse)
async def toggle_favorite(
    request: ToggleFavoriteRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    session: Annotated[Session, Depends(get_session)]
):
    """Toggle favorite status for an app for the current user."""
    username, _ = user_info
    repository = UserRulesRepository(session)
    
    try:
        _, is_favorite = repository.toggle_favorite(username, request.app_id)
        return ToggleFavoriteResponse(app_id=request.app_id, is_favorite=is_favorite)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error toggling favorite: {str(e)}")


# IMPORTANT: /{username} wildcard route MUST come AFTER all specific routes
@router.get("/{username}", response_model=Optional[UserRulesResponse])
async def get_user_rules(  # noqa: ANN201
    username: str, session: Annotated[Session, Depends(get_session)]
):
    """Get user rules by username."""
    repository = UserRulesRepository(session)
    user_rules = repository.get_user_rules(username)

    if not user_rules:
        return None

    return UserRulesResponse(
        id=user_rules.id,
        username=user_rules.username,
        rules_content=user_rules.rules_content,
        created_at=user_rules.created_at.isoformat(),
        updated_at=user_rules.updated_at.isoformat(),
    )


@router.post("/", response_model=UserRulesResponse)
async def create_user_rules(  # noqa: ANN201
    request: UserRulesRequest, session: Annotated[Session, Depends(get_session)]
):
    """Create new user rules."""
    repository = UserRulesRepository(session)

    try:
        user_rules = repository.create_user_rules(
            request.username, request.rules_content
        )
        return UserRulesResponse(
            id=user_rules.id,
            username=user_rules.username,
            rules_content=user_rules.rules_content,
            created_at=user_rules.created_at.isoformat(),
            updated_at=user_rules.updated_at.isoformat(),
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.put("/", response_model=UserRulesResponse)
async def upsert_user_rules(  # noqa: ANN201
    request: UserRulesRequest, session: Annotated[Session, Depends(get_session)]
):
    """Create or update user rules."""
    repository = UserRulesRepository(session)
    user_rules = repository.upsert_user_rules(request.username, request.rules_content)

    # Clear the agent cache so new conversations use updated user rules
    # Note: Existing conversations will continue using old rules until a new chat is started
    AgentCacheManager.clear_cache()
    logger.info(f"Agent cache cleared after user rules update for {request.username}")

    return UserRulesResponse(
        id=user_rules.id,
        username=user_rules.username,
        rules_content=user_rules.rules_content,
        created_at=user_rules.created_at.isoformat(),
        updated_at=user_rules.updated_at.isoformat(),
    )


@router.delete("/{username}")
async def delete_user_rules(  # noqa: ANN201
    username: str, session: Annotated[Session, Depends(get_session)]
):
    """Delete user rules by username."""
    repository = UserRulesRepository(session)
    success = repository.delete_user_rules(username)

    if not success:
        raise HTTPException(status_code=404, detail="User rules not found")

    # Clear the agent cache so new conversations don't use deleted rules
    AgentCacheManager.clear_cache()
    logger.info(f"Agent cache cleared after user rules deletion for {username}")

    return {"message": "User rules deleted successfully"}


@router.get("/", response_model=list[UserRulesResponse])
async def list_user_rules(session: Annotated[Session, Depends(get_session)]):  # noqa: ANN201
    """Get all user rules."""
    repository = UserRulesRepository(session)
    user_rules_list = repository.list_all_user_rules()

    return [
        UserRulesResponse(
            id=user_rules.id,
            username=user_rules.username,
            rules_content=user_rules.rules_content,
            created_at=user_rules.created_at.isoformat(),
            updated_at=user_rules.updated_at.isoformat(),
        )
        for user_rules in user_rules_list
    ]



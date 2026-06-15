"""
FastAPI route for Chat Replay URL endpoint.

This module provides an endpoint to retrieve the environment-specific
Chat Replay URL for external navigation.
"""

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import app_config

# Create router
router = APIRouter()


class ChatReplayUrlResponse(BaseModel):
    """Response model for chat replay URL endpoint."""
    
    url: str
    environment: str


@router.get("/chat-replay-url")
async def get_chat_replay_url() -> ChatReplayUrlResponse:
    """
    Get the environment-specific Chat Replay URL.
    
    Returns the appropriate URL based on the current environment:
    - dev/stg: staging URL
    - prd: production URL

    Returns:
        ChatReplayUrlResponse: The chat replay URL and environment info
    """
    return ChatReplayUrlResponse(
        url=app_config.chat_replay_url,
        environment=app_config.environment
    )


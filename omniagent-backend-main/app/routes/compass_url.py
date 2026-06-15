"""
FastAPI route for Agent Support Compass URL endpoint.

This module provides an endpoint to retrieve the environment-specific
Agent Support Compass URL for external navigation.
"""

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import app_config

# Create router
router = APIRouter()


class CompassUrlResponse(BaseModel):
    """Response model for compass URL endpoint."""
    
    url: str
    environment: str


@router.get("/compass-url")
async def get_compass_url() -> CompassUrlResponse:
    """
    Get the environment-specific Agent Support Compass URL.
    
    Returns the appropriate URL based on the current environment:
    - dev/stg: staging URL
    - prd: production URL

    Returns:
        CompassUrlResponse: The compass URL and environment info
    """
    return CompassUrlResponse(
        url=app_config.agent_support_compass_url,
        environment=app_config.environment
    )

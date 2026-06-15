"""
FastAPI route for Enterprise Bench URL endpoint.

This module provides an endpoint to retrieve the configured
Enterprise Bench URL for external navigation.
"""

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import app_config

router = APIRouter()


class BenchmarkUrlResponse(BaseModel):
    """Response model for grab bench URL endpoint."""

    url: str
    environment: str


@router.get("/grab-bench-url")
async def get_benchmark_url() -> BenchmarkUrlResponse:
    """
    Get the configured Enterprise Bench URL.

    Returns:
        BenchmarkUrlResponse: The grab bench URL and environment info
    """
    return BenchmarkUrlResponse(
        url=app_config.benchmark_url,
        environment=app_config.environment,
    )

"""
Visualization service for handling file serving and S3 proxy operations.

This module provides the VisualizationService class which handles visualization
file operations including local file serving, remote fetching, and S3 proxying.
It also provides VisualizationManager for detecting and extracting visualization
tool responses.
"""

import io
import logging
import urllib.parse
from pathlib import Path
from typing import Optional

import httpx
from fastapi.responses import FileResponse, StreamingResponse

from app.core.config import app_config
from app.utils.s3_utils import is_s3_url, proxy_s3_content

# HTTP timeout constants
HTTP_TIMEOUT_CONNECT = 600.0
HTTP_TIMEOUT_READ = 600.0
HTTP_TIMEOUT_WRITE = 600.0
HTTP_TIMEOUT_POOL = 60.0
HTTP_MAX_KEEPALIVE_CONNECTIONS = 5
HTTP_MAX_CONNECTIONS = 10

logger = logging.getLogger(__name__)


class VisualizationManager:
    """Handles detection and extraction of visualization tool responses."""

    VISUALIZATION_TOOLS = {"python_visualization", "plotly_visualization"}

    @staticmethod
    def is_visualization_tool_response(tool_response_event: dict) -> bool:
        """Check if this is a tool_response from a visualization tool."""
        if tool_response_event.get("type") != "tool_response":
            return False

        parts = tool_response_event.get("content", {}).get("parts", [])
        if not parts or "function_response" not in parts[0]:
            return False

        tool_name = parts[0]["function_response"].get("name", "")
        return tool_name in VisualizationManager.VISUALIZATION_TOOLS

    @staticmethod
    def extract_visualization_result(tool_response_event: dict) -> str | None:
        """Extract the result HTML/image from a visualization tool_response."""
        parts = tool_response_event.get("content", {}).get("parts", [])
        if not parts or "function_response" not in parts[0]:
            return None

        response_data = parts[0]["function_response"].get("response", {})
        # Try common result field names
        for key in ["result", "content", "output"]:
            if key in response_data:
                return str(response_data[key])
        return None


class VisualizationService:
    """Handles visualization file serving and S3 proxy operations."""

    @staticmethod
    async def get_visualization(filename: str, s3_url: Optional[str] = None) -> StreamingResponse:
        """Get visualization file, either from S3, local, or remote server."""
        if s3_url and is_s3_url(s3_url):
            return await VisualizationService._handle_s3_proxy(s3_url)

        # Try local first, then remote
        local_response = await VisualizationService._serve_local_plot(filename)
        if local_response:
            return local_response

        return await VisualizationService._serve_remote_plot(filename)

    @staticmethod
    async def _handle_s3_proxy(s3_url: str) -> StreamingResponse:
        """Handle S3 proxy requests."""
        decoded_url = urllib.parse.unquote(s3_url)
        logger.info("Proxying S3 URL: %s...", decoded_url[:100])
        return await proxy_s3_content(decoded_url)

    @staticmethod
    async def _serve_local_plot(filename: str) -> Optional[FileResponse]:
        """Serve plot from local static directory."""
        plot_path = f"app/static/plots/{filename}"
        if Path(plot_path).exists():
            logger.info("Serving local plot: %s", plot_path)
            # Determine media type based on file extension
            media_type = "text/html" if filename.lower().endswith('.html') else "image/png"
            return FileResponse(plot_path, media_type=media_type)
        return None

    @staticmethod
    async def _serve_remote_plot(filename: str) -> StreamingResponse:
        """Fetch and serve plot from remote server."""
        remote_url = f"{app_config.mcp_server_url}/static/plots/{filename}"
        logger.info("Fetching plot from remote: %s", remote_url)

        timeout = httpx.Timeout(
            connect=HTTP_TIMEOUT_CONNECT,
            read=HTTP_TIMEOUT_READ,
            write=HTTP_TIMEOUT_WRITE,
            pool=HTTP_TIMEOUT_POOL
        )
        limits = httpx.Limits(
            max_keepalive_connections=HTTP_MAX_KEEPALIVE_CONNECTIONS,
            max_connections=HTTP_MAX_CONNECTIONS
        )

        async with httpx.AsyncClient(timeout=timeout, limits=limits) as client:
            response = await client.get(remote_url)
            response.raise_for_status()

            # Determine media type based on file extension
            media_type = "text/html" if filename.lower().endswith('.html') else "image/png"

            return StreamingResponse(
                io.BytesIO(response.content),
                media_type=media_type,
                headers={"Content-Disposition": f"inline; filename={filename}"}
            )

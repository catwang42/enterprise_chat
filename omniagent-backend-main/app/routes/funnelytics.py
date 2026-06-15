"""
Isolated Funnelytics Routes

This module provides isolated backend routes for Funnelytics functionality
without using the agent system. It leverages MCP Hubble's run_presto_query
tool for database access with OIDC authentication.
"""

import asyncio
import json
import logging
import time
import traceback
from datetime import datetime
from typing import Annotated, Any, Literal, Union

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.services.mcp_auth_service import MCPAuthService
from app.agents.services.mcp_connection_service import MCPConnectionService
from app.apps.non_chat.funnelytics.ai_insights import FunnelyticsAIInsights
from app.apps.non_chat.funnelytics.query_builder import (
    FunnelQueryBuilder,
    TableConfig,
    get_table_config,
)
from app.apps.non_chat.funnelytics.visualization import FunnelVisualization
from app.core.config import app_config
from app.routes.system_prompts import get_current_user_info
from app.storage.city_repository import CityRepository

# Database imports for stateless operations
from app.storage.connection import get_session
from app.storage.funnelytics_faq_repository import FunnelyticsFaqRepository
from app.storage.funnelytics_feature_request_repository import FunnelyticsFeatureRequestRepository
from app.storage.funnelytics_session_repository import FunnelyticsSessionRepository
from app.storage.funnelytics_shared_repository import FunnelyticsSharedRepository
from app.storage.models import FunnelyticsSession, FunnelyticsSharedAnalysis
from app.utils.session_manager import _store_large_data, get_session_from_headers

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/funnelytics", tags=["funnelytics"])

# In-memory cache for cities data
_cities_cache = None
_cities_cache_timestamp = None
CITIES_CACHE_TTL = 3600  # Cache for 1 hour (in seconds)

# Global dictionary to store abort signals for active queries
# Key: session_id, Value: {"aborted": bool, "timestamp": float}
active_queries = {}


def get_frontend_url_for_context(frontend_context: str | None = None) -> tuple[str, str]:
    """
    Get the frontend URL and path prefix for omniagent-web.

    Args:
        frontend_context: 'omniagent-web' or 'analytics-portal' or None (defaults to analytics-portal)

    Returns:
        tuple: (base_url, path_prefix) - e.g., ('https://omniagent.example.com', '')
    """
    # Default to analytics-portal for backward compatibility
    base_url = app_config.frontend_url
    path_prefix = ""
    logger.debug(f"Using frontend URL: {base_url}")

    return base_url, path_prefix


# Pydantic models for request/response
class ImageDetail(BaseModel):
    imageURL: str
    annotation: str | None = None
    description: str | None = None
    updatedBy: str | None = None
    updatedAt: int | None = None
    grabDesignID: str | None = None
    source: str | None = None
    contentHash: int | None = None
    aiAnnotationStatus: str | None = None

class StateEventOption(BaseModel):
    """Represents a single state-event option"""
    stateName: str
    eventName: str
    scope: str
    scopeName: str
    eventWhere: str | None = None

class FunnelStep(BaseModel):
    id: str
    # Support both single event (backward compatibility) and multiple events (new feature)
    sourceScope: str | None = None  # Kept for backward compatibility
    sourceScopeName: str | None = None  # Kept for backward compatibility
    sourceStateName: str | None = None  # Kept for backward compatibility
    sourceEventName: str | None = None  # Kept for backward compatibility
    sourceEventWhere: str | None = None  # Kept for backward compatibility
    targetScope: str | None = None  # Kept for backward compatibility
    targetScopeName: str | None = None  # Kept for backward compatibility
    targetStateName: str | None = None  # Kept for backward compatibility
    targetEventName: str | None = None  # Kept for backward compatibility
    targetEventWhere: str | None = None  # Kept for backward compatibility

    # New fields for multi-state-event selection (OR logic)
    sourceEvents: list[StateEventOption] | None = None
    targetEvents: list[StateEventOption] | None = None

    # Image data for shared analysis (populated during analysis creation)
    sourceImages: list[ImageDetail] | None = None
    targetImages: list[ImageDetail] | None = None

class FunnelyticsRequest(BaseModel):
    model_config = {"populate_by_name": True}  # Allow both field name and alias

    start_date: str
    end_date: str
    country_code: Union[str, list[str]] | None = None  # Support both single and multiple countries
    city_name: str | None = None  # Keep for backward compatibility
    city_names: list[str] | None = None  # New field for multiple cities
    ost_type: Union[str, list[str]] | None = None  # Support both single and multiple OS types
    analysis_prompt: str | None = None
    funnel_steps: list[FunnelStep]
    partition: str | None = "country"  # New partition parameter
    metric: str | None = "users"  # Metric type: 'users', 'sessions', or 'custom'
    custom_metric_expression: str | None = Field(None, alias="customMetricExpression")  # Custom SQL expression for custom metric, e.g., "element_at(data,'store_id')"
    custom_metric_label: str | None = Field(None, alias="customMetricLabel")  # Human-readable label for custom metric, e.g., "Stores"
    query_name: str | None = None  # Optional user-defined name for the query
    description: str | None = None  # Optional user-defined description for the query
    table_config: dict[str, Any] | None = None  # BYOQ: full table configuration dict (defaults to GRAB_X_CONFIG if not provided)
    visualization_type: str | None = None  # Optional: visualization type for debug mode (sankey, funnel, side_by_side, trend_line)
    granularity: str | None = None  # Optional: granularity for trend line debug (daily, weekly, monthly, yearly)

class RegenerateInsightsRequest(BaseModel):
    question: str
    analysis_id: str | None = None  # Analysis ID for database operations (optional for backward compatibility)

class UpdateQueryNameRequest(BaseModel):
    analysis_id: str
    query_name: str

class UpdateDescriptionRequest(BaseModel):
    analysis_id: str
    description: str

class UpdateLabelOverridesRequest(BaseModel):
    analysis_id: str
    label_overrides: dict[str, str]  # {"node_0": "Custom Name", "node_1": "Another Name", ...}

class DeleteQueryRequest(BaseModel):
    analysis_id: str

class ClearHistoryRequest(BaseModel):
    include_shared: bool = True  # If False, only delete non-shared analyses

class CheckSharedStatusRequest(BaseModel):
    analysis_id: str

class RerunSharedAnalysisRequest(BaseModel):
    share_token: str
    start_date: str  # YYYY-MM-DD format
    end_date: str    # YYYY-MM-DD format

class ShareAnalysisRequest(BaseModel):
    analysis_id: str
    # Publishing always creates permanent, public links (no expiration)

class CertifyFunnelRequest(BaseModel):
    analysis_id: str
    pm_pic: str | None = None  # Product Manager PIC (optional)
    design_pic: str | None = None  # Design PIC (optional)
    pa_pic: str  # Product Analytics PIC (required)

class GenerateSharedVisualizationRequest(BaseModel):
    model_config = {"populate_by_name": True}  # Allow both field name and alias

    analysis_id: int | None = None  # Optional for rerun scenarios
    visualization_type: str
    metric_type: str
    current_partition: str
    query_results: list[dict[str, Any]]
    custom_metric_label: str | None = Field(None, alias="customMetricLabel")  # Label for custom metric (e.g., "Orders")
    # Side-by-side specific parameters
    left_partition: str | None = None
    right_partition: str | None = None
    chart_types: dict | None = None
    # Use D3 format instead of Plotly
    use_d3_format: bool | None = Field(True, alias="useD3Format")  # Default to D3 format
    funnel_steps: list[dict[str, Any]] | None = Field(None, alias="funnelSteps")

class FilterPartitionRequest(BaseModel):
    partition_value: str
    analysis_id: str | None = None  # Analysis ID for stateless operations (optional for backward compatibility)

class SideBySideRequest(BaseModel):
    model_config = {"populate_by_name": True}  # Allow both field name and alias

    metric: str = "users"
    custom_metric_label: str | None = Field(None, alias="customMetricLabel")  # Label for custom metric (required when metric='custom')
    left_partition: str = "Overall"
    right_partition: str = "Overall"
    chart_types: dict = {"left": "sankey", "right": "funnel"}
    analysis_id: str | None = None  # Analysis ID for stateless operations (optional for backward compatibility)


class SharedChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class SharedChatRequest(BaseModel):
    """Chat request against a published/shared funnel."""

    share_token: str
    messages: list[SharedChatMessage]

class UnfoldEventSearchRequest(BaseModel):
    search_term: str
    channel: str | None = None
    limit: int = 50

class UnfoldEventSearchResponse(BaseModel):
    events: list[dict[str, Any]]
    total_count: int | None = None
    error: str | None = None

class UnfoldScreensResponse(BaseModel):
    states: list[dict[str, Any]]  # Changed from screens to states
    total_count: int | None = None
    error: str | None = None

class StateDetailsResponse(BaseModel):
    state: dict[str, Any] | None = None
    error: str | None = None

def get_previous_day_date() -> str:
    """Get the previous day's date in YYYY-MM-DD format."""
    from datetime import timedelta
    return (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")


class HeatMapRequest(BaseModel):
    """Request model for heat map analysis."""
    model_config = {"populate_by_name": True}

    start_date: str | None = None  # Defaults to previous day if not provided
    end_date: str | None = None  # Defaults to previous day if not provided
    country_code: Union[str, list[str]] | None = None  # Support both single and multiple countries
    city_names: list[str] | None = None  # Multiple cities
    ost_type: Union[str, list[str]] | None = None  # Support both single and multiple OS types
    state_name: str  # The state to analyze (e.g., "Homepage")
    state_key: str  # The state key in format like 'mobile:pax:Homepage'
    app_type: str = "pax"  # Application type: 'pax', 'dax', 'mex'
    metric: str = "users"  # Metric type: 'users', 'sessions', 'custom'
    partition_field: str | None = None  # Partition field: 'country', 'user_os', 'pax_segment', or None for 'overall'
    custom_metric_expression: str | None = Field(None, alias="customMetricExpression")
    custom_metric_label: str | None = Field(None, alias="customMetricLabel")
    custom_where: str | None = Field(None, alias="custom_where")

    def get_start_date(self) -> str:
        """Get start date, defaulting to previous day if not provided."""
        return self.start_date if self.start_date else get_previous_day_date()

    def get_end_date(self) -> str:
        """Get end date, defaulting to previous day if not provided."""
        return self.end_date if self.end_date else get_previous_day_date()

class HeatMapResponse(BaseModel):
    """Response model for heat map analysis."""
    success: bool
    results: list[dict[str, Any]] | None = None  # Raw query results
    query_executed: str | None = None
    processing_time: float | None = None
    partition_values: list[str] | None = None  # Available partition values for filtering
    state_name: str | None = None  # The state that was analyzed
    app_type: str | None = None  # The app type used
    metric: str | None = None  # The metric type used
    # Error handling fields
    error: str | None = None
    message: str | None = None
    details: str | None = None

class HeatMapInsightsRequest(BaseModel):
    """Request model for heat map AI insights generation."""
    results: list[dict[str, Any]]
    state_name: str
    state_key: str
    app_type: str | None = "pax"
    partition_field: str | None = None
    available_partitions: list[str] | None = None
    start_date: str | None = None
    end_date: str | None = None
    filters: dict[str, Any] | None = None


class TrendLineRequest(BaseModel):
    """Request model for trend line analysis."""
    model_config = {"populate_by_name": True}

    start_date: str
    end_date: str
    country_code: Union[str, list[str]] | None = None
    city_names: list[str] | None = None
    ost_type: Union[str, list[str]] | None = None
    funnel_steps: list[FunnelStep]
    granularity: str = "daily"  # daily, weekly, monthly, yearly
    metric: str | None = "users"  # users or sessions
    partition: str | None = "country"  # country, user_os, or pax_segment
    table_config: dict[str, Any] | None = None  # BYOQ support
    analysis_id: str | None = None  # Optional: associate results with existing analysis for resume

    def is_using_grab_x_table(self) -> bool:
        """Check if the query is using the default grab_x.track_events or x_moveit.track_events table."""
        if not self.table_config:
            return True  # Default is grab_x table
        table_name = self.table_config.get("table_name", "grab_x.track_events_v2")
        # Both grab_x and x_moveit tables have 7-day limits
        return "grab_x.track_events" in table_name or "x_moveit.track_events" in table_name

    def get_max_days_allowed(self) -> int:
        """Get maximum days allowed for the date range based on table type."""
        return 7 if self.is_using_grab_x_table() else 999999  # 7 days for grab_x/moveit, unlimited for custom


class TrendLineDataPoint(BaseModel):
    """Single data point for trend line chart."""
    time_period: str  # Date string in YYYY-MM-DD format
    pair_id: str  # Unique identifier for the source->target pair
    pair_label: str  # Display label (e.g., "Home → Cart")
    source_event: str
    target_event: str
    source_count: int
    target_count: int
    conversion_count: int
    conversion_rate: float


class TrendLinePairSummary(BaseModel):
    """Summary statistics for a conversion pair."""
    pair_id: str
    pair_label: str
    source_event: str
    target_event: str
    avg_conversion_rate: float
    min_conversion_rate: float
    max_conversion_rate: float
    total_source_count: int
    total_conversion_count: int
    data_points: int


class TrendLineResponse(BaseModel):
    """Response model for trend line analysis."""
    success: bool
    data_points: list[dict[str, Any]] | None = None
    pair_summaries: list[dict[str, Any]] | None = None
    available_partition_values: list[str] | None = None  # Available partition values for filtering
    partition: str | None = None  # Partition type used (country, user_os, pax_segment)
    query_executed: str | None = None
    processing_time: float | None = None
    granularity: str | None = None
    date_range: dict[str, str] | None = None
    is_date_limited: bool | None = None  # True if grab_x table and 7-day limit applies
    max_days_allowed: int | None = None
    # Error handling fields
    error: str | None = None
    message: str | None = None
    details: str | None = None

class FunnelyticsResponse(BaseModel):
    results: str
    visualization: str | None = None
    insights: str | None = None
    query_executed: str | None = None
    processing_time: float | None = None
    partition_values: list[str] | None = None  # Available partition values for filtering
    analysis_id: str | None = None  # Analysis ID for stateless operations
    query_name: str | None = None  # Human-readable query name
    raw_query_results: list[dict] | None = None  # Raw query results for frontend formatting
    # Error handling fields
    error: str | None = None
    message: str | None = None
    details: str | None = None

class FunnelyticsService:
    """Service class to handle Funnelytics operations using MCP Hubble."""

    @staticmethod
    async def get_hubble_token(session_id: str | None) -> str | None:
        """Get Hubble authentication token for MCP access."""
        try:
            return await MCPAuthService.get_hubble_token(session_id)
        except Exception as e:
            logger.error(f"Failed to get Hubble token: {e}")
            return None

    @staticmethod
    async def execute_presto_query(query: str, session_id: str | None, abort_signal: dict | None = None) -> dict[str, Any]:
        """Execute Presto query using MCP Hubble run_presto_query tool."""
        try:
            # Check for early abort
            if abort_signal and abort_signal.get("aborted"):
                logger.info("Query execution aborted before starting")
                return {
                    "success": False,
                    "error": "query_aborted",
                    "message": "Query execution was interrupted by user",
                    "details": "User requested to stop the funnel generation",
                    "processing_time": 0.0,
                    "query": query
                }

            # Get authentication token
            hubble_token = await FunnelyticsService.get_hubble_token(session_id)
            if not hubble_token:
                raise HTTPException(status_code=401, detail="Unable to authenticate with Hubble service")

            # Create server configuration for Hubble
            # Use configuration from Analytics Portal - no hardcoded URLs
            if not app_config.mcp_hubble_url:
                raise HTTPException(status_code=503, detail="MCP Hubble URL not configured in Analytics Portal")

            server_config = {
                "url": f"{app_config.mcp_hubble_url}/mcp/",
                "transport": "streamable_http",
                "headers": {
                    "Authorization": f"Bearer {hubble_token}"
                }
            }

            # Connect to MCP Hubble server with enhanced debugging
            logger.info(f"Attempting MCP Hubble connection to: {server_config['url']}")
            start_connect_time = datetime.now()

            client, tools = await MCPConnectionService.try_connect_to_mcp_server("hubble", server_config)

            connect_duration = (datetime.now() - start_connect_time).total_seconds()
            logger.info(f"MCP Hubble connection attempt took {connect_duration:.2f} seconds")

            if not client:
                raise HTTPException(status_code=503, detail="Unable to connect to Hubble MCP service")

            # Find the run_presto_query tool
            presto_tool = None
            for tool in tools:
                if hasattr(tool, "name") and tool.name == "run_presto_query":
                    presto_tool = tool
                    break

            if not presto_tool:
                raise HTTPException(status_code=503, detail="run_presto_query tool not available in Hubble")

            # Execute the query using the tool with retry logic
            logger.info(f"Executing Presto query via MCP Hubble: {query[:200]}...")
            start_time = datetime.now()

            # Add retry logic for intermittent connection issues
            max_retries = 2
            retry_delay = 1.0  # seconds

            for attempt in range(max_retries + 1):
                try:
                    if attempt > 0:
                        logger.info(f"Retrying query execution, attempt {attempt + 1}/{max_retries + 1}")
                        await asyncio.sleep(retry_delay * attempt)  # Exponential backoff

                    # Check for abort before retry
                    if abort_signal and abort_signal.get("aborted"):
                        logger.info("Query execution aborted during retry")
                        return {
                            "success": False,
                            "error": "query_aborted",
                            "message": "Query execution was interrupted by user during retry",
                            "details": "User requested to stop the funnel generation",
                            "processing_time": (datetime.now() - start_time).total_seconds(),
                            "query": query
                        }

                    # Create a wrapper task to check abort signal periodically during query execution
                    async def execute_with_abort_check():
                        query_task = asyncio.create_task(presto_tool.ainvoke({"query": query}))

                        # Check abort signal every 100ms during query execution (more frequent)
                        while not query_task.done():
                            if abort_signal and abort_signal.get("aborted"):
                                logger.info("🛑 Query execution aborted during execution - canceling Python task")
                                logger.warning("⚠️  Note: The actual Presto database query may continue running until completion")
                                # Cancel the task and wait briefly for cleanup
                                query_task.cancel()
                                try:
                                    await query_task
                                except asyncio.CancelledError:
                                    pass  # Expected when task is cancelled
                                return {
                                    "success": False,
                                    "error": "query_aborted",
                                    "message": "Query execution was interrupted by user",
                                    "details": "User requested to stop the funnel generation during query execution. Note: Database query may still be running.",
                                    "processing_time": (datetime.now() - start_time).total_seconds(),
                                    "query": query
                                }
                            await asyncio.sleep(0.1)  # Check every 100ms (more frequent)

                        # If we get here, the task completed normally
                        try:
                            result = await query_task
                            # Final check - if abort signal was set during completion, still return aborted
                            if abort_signal and abort_signal.get("aborted"):
                                logger.info("🛑 Query completed but abort signal set - treating as aborted")
                                return {
                                    "success": False,
                                    "error": "query_aborted",
                                    "message": "Query execution was interrupted by user",
                                    "details": "User requested to stop the funnel generation. Query completed but treating as interrupted.",
                                    "processing_time": (datetime.now() - start_time).total_seconds(),
                                    "query": query
                                }
                            return result
                        except asyncio.CancelledError:
                            return {
                                "success": False,
                                "error": "query_aborted",
                                "message": "Query execution was interrupted by user",
                                "details": "Query task was cancelled during execution.",
                                "processing_time": (datetime.now() - start_time).total_seconds(),
                                "query": query
                            }

                    # Set a reasonable timeout for complex queries (5 minutes)
                    result = await asyncio.wait_for(
                        execute_with_abort_check(),
                        timeout=300.0  # 5 minutes timeout
                    )

                    logger.info(f"Query execution successful on attempt {attempt + 1}")
                    break  # Success, exit retry loop

                except (asyncio.TimeoutError, ConnectionError, OSError) as retry_error:
                    error_type = type(retry_error).__name__
                    logger.warning(f"Query attempt {attempt + 1} failed with {error_type}: {retry_error}")

                    # Log specific error details for debugging intermittent issues
                    if hasattr(retry_error, "errno"):
                        logger.warning(f"Error errno: {retry_error.errno}")
                    if hasattr(retry_error, "strerror"):
                        logger.warning(f"Error message: {retry_error.strerror}")

                    if attempt < max_retries:
                        logger.info(f"Retrying in {retry_delay * (attempt + 1)} seconds...")
                        continue
                    logger.error(f"All {max_retries + 1} query attempts failed with final error: {error_type}")

                    # Provide specific error handling for different failure types
                    if isinstance(retry_error, asyncio.TimeoutError):
                        raise asyncio.TimeoutError("Query timed out after all retry attempts")
                    if isinstance(retry_error, ConnectionError):
                        raise ConnectionError(f"Connection failed after {max_retries + 1} attempts: {retry_error}")
                    raise  # Re-raise the original error

                # Check if result is an error string (MCP Hubble returns errors as strings, not exceptions)
                if isinstance(result, str) and (
                    result.startswith("Error executing query:") or
                    "does not exist" in result or
                    "TABLE_NOT_FOUND" in result
                ):
                    logger.warning(f"Presto query returned error string: {result[:200]}...")

                    # Return structured error dict that will be handled by execute_funnel_query
                    if "does not exist" in result or "TABLE_NOT_FOUND" in result:
                        return {
                            "success": False,
                            "error": "table_not_found",
                            "message": "Required table does not exist. Please verify the table name and your access permissions.",
                            "details": result,
                            "processing_time": (datetime.now() - start_time).total_seconds(),
                            "query": query
                        }
                else:
                    return {
                        "success": False,
                        "error": "query_execution_failed",
                            "message": "Query execution failed",
                            "details": result,
                            "processing_time": (datetime.now() - start_time).total_seconds(),
                            "query": query
                        }

            # Check if result is an error string (MCP Hubble returns errors as strings, not exceptions)
            if isinstance(result, str) and (
                result.startswith("Error executing query:") or
                "does not exist" in result or
                "TABLE_NOT_FOUND" in result
            ):
                logger.warning(f"Presto query returned error string: {result[:200]}...")

                # Return structured error dict that will be handled by execute_funnel_query
                if "does not exist" in result or "TABLE_NOT_FOUND" in result:
                    return {
                        "success": False,
                        "error": "table_not_found",
                        "message": "Required table does not exist. Please verify the table name and your access permissions.",
                        "details": result,
                        "processing_time": (datetime.now() - start_time).total_seconds(),
                        "query": query
                    }
                return {
                    "success": False,
                    "error": "query_execution_failed",
                    "message": "Query execution failed",
                    "details": result,
                    "processing_time": (datetime.now() - start_time).total_seconds(),
                    "query": query
                }

            processing_time = (datetime.now() - start_time).total_seconds()
            logger.info(f"Query completed in {processing_time:.2f} seconds")

            # Clean up the connection
            await MCPConnectionService.close_mcp_clients([client])

            return {
                "success": True,
                "result": result,
                "processing_time": processing_time,
                "query": query
            }

        except Exception as e:
            # Handle exceptions (fallback for cases where MCP tool or connection throws exceptions)
            error_message = str(e)
            error_type = type(e).__name__
            processing_time = (datetime.now() - start_time).total_seconds() if "start_time" in locals() else 0.0

            logger.error(f"Presto query failed with {error_type} after {processing_time:.2f}s: {error_message}")

            # Classify error types for better debugging of intermittent issues
            if "502 Bad Gateway" in error_message or "503 Service Unavailable" in error_message:
                error_classification = "service_unavailable"
                user_message = "MCP Hubble service is temporarily unavailable. Please try again in a few moments."
            elif "socket hang up" in error_message or "Connection reset" in error_message:
                error_classification = "connection_dropped"
                user_message = "Connection to data service was interrupted. Please retry your query."
            elif "timeout" in error_message.lower() or isinstance(e, asyncio.TimeoutError):
                error_classification = "query_timeout"
                user_message = "Query execution timed out. Try reducing your date range or simplifying funnel steps."
            elif "does not exist" in error_message or "TABLE_NOT_FOUND" in error_message:
                error_classification = "table_not_found"
                user_message = "Required table does not exist. Please verify the table name and your access permissions."
            elif "authentication" in error_message.lower() or "401" in error_message:
                error_classification = "auth_failed"
                user_message = "Authentication failed. Please refresh the page and try again."
            else:
                error_classification = "unknown_error"
                user_message = f"Query execution failed: {error_message}"

            # Return structured error dict instead of raising HTTPException
            return {
                "success": False,
                "error": error_classification,
                "message": user_message,
                "details": f"{error_type}: {error_message}",
                "processing_time": processing_time,
                "query": query if "query" in locals() else "N/A",
                "retry_recommended": error_classification in ["service_unavailable", "connection_dropped", "query_timeout"]
            }

    @staticmethod
    def resolve_table_config(table_config_dict: dict[str, Any] | None = None) -> TableConfig:
        """
        Resolve table configuration from request or saved data.

        This function handles three cases:
        1. Full custom table config (multiple fields) - reconstructs TableConfig from dict
        2. Predefined table name (only table_name field) - looks up preset config
        3. None/empty - returns default GRAB_X_CONFIG

        Args:
            table_config_dict: Dictionary containing table configuration (from request or saved filters)

        Returns:
            TableConfig object ready for use in query building
        """
        if not table_config_dict:
            table_config = get_table_config("grab_x.track_events_v2")
            logger.debug("No table config provided, using default: grab_x.track_events_v2")
            return table_config

        # Log what we received for debugging
        logger.debug(f"resolve_table_config received dict with {len(table_config_dict)} keys: {list(table_config_dict.keys())}")
        logger.debug(f"resolve_table_config dict values: {table_config_dict}")

        # Check if it's a predefined table (only table_name field) or custom config (multiple fields)
        if len(table_config_dict) == 1 and "table_name" in table_config_dict:
            # Predefined table - look up config
            table_name = table_config_dict["table_name"]
            table_config = get_table_config(table_name)
            logger.info(f"Using table config lookup for predefined table: {table_name}")
        elif len(table_config_dict) > 1:
            # Full custom table config - reconstruct from dict
            table_config = TableConfig.from_dict(table_config_dict)
            logger.info(f"Using custom table config for table: {table_config.table_name}")
        else:
            # Invalid format - use default
            table_config = get_table_config("grab_x.track_events_v2")
            logger.warning(f"Invalid table config format (keys: {list(table_config_dict.keys())}), using default: grab_x.track_events_v2")

        return table_config

    @staticmethod
    def generate_funnel_transition_query(filters: dict[str, Any], funnel_steps: list[FunnelStep], partition: str = "country") -> str:
        """Generate optimized SQL query for funnel transition analysis using FunnelQueryBuilder."""
        if not funnel_steps:
            return ""

        # Convert Pydantic models to dictionaries for compatibility with query builder
        steps_dict = []
        for step in funnel_steps:
            step_dict = {
                "sourceScope": step.sourceScope,
                "targetScope": step.targetScope,
                "sourceStateName": step.sourceStateName,
                "targetStateName": step.targetStateName,
                "sourceEventName": step.sourceEventName,
                "sourceEventWhere": step.sourceEventWhere,
                "targetEventName": step.targetEventName,
                "targetEventWhere": step.targetEventWhere
            }
            # Include new multi-event format fields
            if step.sourceEvents:
                step_dict["sourceEvents"] = [event.dict() for event in step.sourceEvents]
            if step.targetEvents:
                step_dict["targetEvents"] = [event.dict() for event in step.targetEvents]
            steps_dict.append(step_dict)

        # Always use comprehensive query builder for analysis with specified partition
        # Extract metric parameters from request if available
        metric = filters.get("metric", "users")
        custom_metric_expression = filters.get("custom_metric_expression")

        # Log custom metric configuration for debugging
        if custom_metric_expression:
            logger.info(f"Custom metric configured - Expression: {custom_metric_expression}, Label: {filters.get('custom_metric_label', 'N/A')}")
        else:
            logger.debug(f"No custom metric expression provided. Using metric: {metric}")

        # Use saved table_config from filters if available (for reruns/clones), otherwise use default
        saved_table_config = filters.get("table_config")
        table_config = FunnelyticsService.resolve_table_config(saved_table_config)

        return FunnelQueryBuilder.generate_comprehensive_funnel_query(
            filters, steps_dict, metric=metric, partition=partition,
            custom_metric_expression=custom_metric_expression,
            table_config=table_config
        )

    @staticmethod
    def format_query_results(query_result: Any) -> str:
        """Format query results into HTML for display using FunnelVisualization."""
        try:
            # Enhanced logging for production debugging
            logger.info(f"Formatting query results - type: {type(query_result)}, length/size: {len(query_result) if hasattr(query_result, '__len__') else 'N/A'}")

            if not query_result:
                logger.warning("No query result data to format")
                return '<div class="bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded-lg p-4 text-blue-800 dark:text-blue-200">No data returned from query</div>'

            # Validate data format before processing
            is_valid, validation_message = FunnelyticsService.validate_data_format(query_result)
            logger.info(f"Data validation: {'PASSED' if is_valid else 'FAILED'} - {validation_message}")

            if not is_valid:
                return f"""
                <div class="bg-yellow-50 dark:bg-yellow-900/20 border border-yellow-200 dark:border-yellow-800 rounded-lg p-4">
                    <div class="flex items-center">
                        <svg class="w-5 h-5 text-yellow-600 dark:text-yellow-400 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-2.5L13.732 4c-.77-.833-1.964-.833-2.732 0L3.732 16.5c-.77.833.192 2.5 1.732 2.5z"></path>
                        </svg>
                        <div>
                            <strong class="text-yellow-800 dark:text-yellow-200">Invalid data format received</strong>
                            <div class="text-sm text-yellow-700 dark:text-yellow-300 mt-1">{validation_message}</div>
                        </div>
                    </div>
                </div>
                """

            # Parse result if it's a string - handle MCP Hubble response format
            if isinstance(query_result, str):
                logger.debug(f"Query result is string, first 200 chars: {query_result[:200]}")
                try:
                    import json
                    data = json.loads(query_result)
                    logger.info(f"Successfully parsed JSON string to: {type(data)}")
                except Exception as json_error:
                    logger.warning(f"JSON parsing failed: {json_error}")

                    # Check if it's a Markdown table (MCP Hubble format)
                    if query_result.strip().startswith("|") and "| --- |" in query_result:
                        logger.debug("Detected Markdown table format from MCP Hubble")
                        try:
                            lines = query_result.strip().split("\n")
                            # Remove empty lines
                            lines = [line.strip() for line in lines if line.strip()]

                            if len(lines) >= 3:  # Header, separator, at least one data row
                                # Parse headers from first row
                                header_line = lines[0].strip()
                                if header_line.startswith("|") and header_line.endswith("|"):
                                    headers = [col.strip() for col in header_line[1:-1].split("|")]
                                    logger.debug(f"Parsed Markdown table headers: {headers}")

                                    # Skip the separator row (| --- | --- | ...)
                                    data = []
                                    for line in lines[2:]:  # Skip header and separator
                                        if line.startswith("|") and line.endswith("|"):
                                            values = [val.strip() for val in line[1:-1].split("|")]
                                            if len(values) == len(headers):
                                                # Convert numeric strings to proper types
                                                processed_values = []
                                                for val in values:
                                                    # Try to convert to int/float for numeric values
                                                    if val.isdigit():
                                                        processed_values.append(int(val))
                                                    elif val.replace(".", "").replace("-", "").isdigit():
                                                        try:
                                                            processed_values.append(float(val))
                                                        except ValueError:
                                                            processed_values.append(val)
                                                    else:
                                                        processed_values.append(val)

                                                row_dict = dict(zip(headers, processed_values))
                                                data.append(row_dict)

                                    if data:
                                        logger.info(f"Successfully parsed Markdown table: {len(data)} rows with {len(headers)} columns")
                                        logger.debug(f"First row sample: {data[0] if data else 'No data'}")
                                    else:
                                        logger.warning("Markdown table parsing resulted in no data rows")
                                        return '<div class="bg-yellow-50 dark:bg-yellow-900/20 border border-yellow-200 dark:border-yellow-800 rounded-lg p-4 text-yellow-800 dark:text-yellow-200">Markdown table detected but no valid data rows found</div>'

                                else:
                                    logger.warning("Invalid Markdown table header format")
                                    return '<div class="bg-yellow-50 dark:bg-yellow-900/20 border border-yellow-200 dark:border-yellow-800 rounded-lg p-4 text-yellow-800 dark:text-yellow-200">Invalid Markdown table format</div>'
                            else:
                                logger.warning(f"Insufficient lines for Markdown table: {len(lines)}")
                                return '<div class="bg-yellow-50 dark:bg-yellow-900/20 border border-yellow-200 dark:border-yellow-800 rounded-lg p-4 text-yellow-800 dark:text-yellow-200">Markdown table format detected but insufficient data</div>'
                        except Exception as markdown_error:
                            logger.error(f"Markdown table parsing failed: {markdown_error}")
                            return f'<div class="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg p-4 text-red-800 dark:text-red-200">Failed to parse Markdown table: {markdown_error!s}</div>'
                    else:
                        # If not Markdown table, try to extract tabular data from text
                        lines = query_result.strip().split("\n")
                        logger.debug(f"Attempting CSV parsing, found {len(lines)} lines")
                        if len(lines) > 1:
                            # Try to parse as CSV-like format
                            try:
                                import csv
                                import io
                                reader = csv.reader(io.StringIO(query_result))
                                rows = list(reader)
                                if len(rows) > 1:
                                    headers = rows[0]
                                    data = [dict(zip(headers, row)) for row in rows[1:]]
                                    logger.info(f"CSV parsing successful: {len(data)} rows with headers: {headers}")
                                else:
                                    logger.warning("CSV parsing failed: insufficient rows")
                                    return f'<div class="bg-green-50 dark:bg-green-900/20 border border-green-200 dark:border-green-800 rounded-lg p-4"><pre class="text-green-800 dark:text-green-200 whitespace-pre-wrap">{query_result}</pre></div>'
                            except Exception as csv_error:
                                logger.warning(f"CSV parsing failed: {csv_error}")
                                return f'<div class="bg-green-50 dark:bg-green-900/20 border border-green-200 dark:border-green-800 rounded-lg p-4"><pre class="text-green-800 dark:text-green-200 whitespace-pre-wrap">{query_result}</pre></div>'
                        else:
                            return f'<div class="bg-green-50 dark:bg-green-900/20 border border-green-200 dark:border-green-800 rounded-lg p-4"><pre class="text-green-800 dark:text-green-200 whitespace-pre-wrap">{query_result}</pre></div>'
            else:
                data = query_result

            # Handle different MCP Hubble result formats
            if isinstance(data, dict):
                logger.debug(f"Processing dict data with keys: {list(data.keys())}")
                original_format = "single_dict"
                # Check if it's a wrapped result
                if "data" in data and isinstance(data["data"], list):
                    data = data["data"]
                    original_format = "wrapped_in_data"
                elif "rows" in data and isinstance(data["rows"], list):
                    data = data["rows"]
                    original_format = "wrapped_in_rows"
                elif "results" in data and isinstance(data["results"], list):
                    data = data["results"]
                    original_format = "wrapped_in_results"
                else:
                    # Convert single dict to list
                    data = [data]
                    original_format = "converted_to_list"
                logger.info(f"Data format detected: {original_format}, final data type: {type(data)}, length: {len(data) if hasattr(data, '__len__') else 'N/A'}")
            else:
                logger.debug(f"Data is already in format: {type(data)}")

            # Use FunnelVisualization for enhanced formatting
            if isinstance(data, list) and len(data) > 0 and isinstance(data[0], dict):
                logger.info(f"Formatting {len(data)} rows as enhanced table with columns: {list(data[0].keys())}")

                # Generate formatted table (includes header automatically)
                table_html = FunnelVisualization.format_results_as_table(data)
                logger.debug(f"Table HTML generated, length: {len(table_html)} chars")

                logger.info("Successfully formatted results as enhanced table")
                return table_html
            if isinstance(data, list) and len(data) > 0:
                # Handle list of non-dict data - convert to simple table
                simple_data = []
                for i, item in enumerate(data):
                    if isinstance(item, (list, tuple)):
                        simple_data.append({f"Column_{j}": val for j, val in enumerate(item)})
                    else:
                        simple_data.append({"Value": str(item), "Row": i})

                return FunnelVisualization.format_results_as_table(simple_data)
            return f'<div class="bg-green-50 dark:bg-green-900/20 border border-green-200 dark:border-green-800 rounded-lg p-4"><pre class="text-green-800 dark:text-green-200 whitespace-pre-wrap">{data!s}</pre></div>'

        except Exception as e:
            logger.error(f"Error formatting query results: {e}", exc_info=True)
            # Include debugging information in the error response
            error_details = {
                "error_type": type(e).__name__,
                "error_message": str(e),
                "query_result_type": type(query_result).__name__,
                "query_result_length": len(query_result) if hasattr(query_result, "__len__") else "N/A"
            }
            logger.error(f"Query result formatting error details: {error_details}")

            return f"""
            <div class="bg-yellow-50 dark:bg-yellow-900/20 border border-yellow-200 dark:border-yellow-800 rounded-lg p-4">
                <div class="flex items-center">
                    <svg class="w-5 h-5 text-yellow-600 dark:text-yellow-400 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-2.5L13.732 4c-.77-.833-1.964-.833-2.732 0L3.732 16.5c-.77.833.192 2.5 1.732 2.5z"></path>
                    </svg>
                    <div>
                        <strong class="text-yellow-800 dark:text-yellow-200">Results available but formatting failed</strong>
                        <div class="text-sm text-yellow-700 dark:text-yellow-300 mt-1">
                            Error: {e!s} | Type: {type(query_result).__name__}
                        </div>
                    </div>
                </div>
            </div>
            """

    @staticmethod
    def validate_data_format(data: Any) -> tuple[bool, str]:
        """
        Validate data format for compatibility with table formatting.

        Returns:
            Tuple of (is_valid, error_message)
        """
        try:
            if not data:
                return False, "Data is empty or None"

            if isinstance(data, str):
                if len(data.strip()) == 0:
                    return False, "Data string is empty"
                return True, "String data (will attempt parsing)"

            if isinstance(data, dict):
                if not data:
                    return False, "Dictionary is empty"
                # Check for common wrapper formats
                if any(key in data for key in ["data", "rows", "results"]):
                    return True, "Dictionary with expected wrapper format"
                return True, "Single dictionary (will convert to list)"

            if isinstance(data, list):
                if len(data) == 0:
                    return False, "List is empty"

                # Check if all items are dictionaries (ideal format)
                if all(isinstance(item, dict) for item in data):
                    # Validate that all dictionaries have consistent keys
                    if len(data) > 1:
                        first_keys = set(data[0].keys())
                        for i, item in enumerate(data[1:], 1):
                            item_keys = set(item.keys())
                            if item_keys != first_keys:
                                logger.warning(f"Inconsistent keys at row {i}: expected {first_keys}, got {item_keys}")

                    return True, f"List of {len(data)} dictionaries (optimal format)"

                # Check if it's a list of lists/tuples (can be converted)
                if all(isinstance(item, (list, tuple)) for item in data):
                    return True, f"List of {len(data)} lists/tuples (will convert)"

                return True, "List of mixed types (will attempt conversion)"

            return False, f"Unsupported data type: {type(data).__name__}"

        except Exception as e:
            return False, f"Validation error: {e!s}"

    @staticmethod
    async def generate_insights(
        query_result: Any,
        funnel_steps: list[FunnelStep],
        analysis_prompt: str | None = None,
        filters: dict[str, Any] | None = None
    ) -> str:
        """Generate AI insights from query results using EnterpriseGPT integration."""
        try:
            logger.info(f"AI Insights - Raw query_result type: {type(query_result)}, length/size: {len(query_result) if hasattr(query_result, '__len__') else 'N/A'}")
            logger.debug(f"AI Insights - Raw query_result sample: {str(query_result)[:500]}...")

            # Parse query result (use same logic as format_query_results)
            if isinstance(query_result, str):
                try:
                    import json
                    data = json.loads(query_result)
                    logger.info(f"AI Insights - Parsed JSON data type: {type(data)}, length: {len(data) if hasattr(data, '__len__') else 'N/A'}")
                except Exception as json_error:
                    logger.warning(f"AI Insights - JSON parsing failed: {json_error}")

                    # Check if it's a Markdown table (MCP Hubble format) - SAME LOGIC AS format_query_results
                    if query_result.strip().startswith("|") and "| --- |" in query_result:
                        logger.info("AI Insights - Detected Markdown table format from MCP Hubble")
                        try:
                            lines = query_result.strip().split("\n")
                            # Remove empty lines
                            lines = [line.strip() for line in lines if line.strip()]

                            if len(lines) >= 3:  # Header, separator, at least one data row
                                # Parse headers from first row
                                header_line = lines[0].strip()
                                if header_line.startswith("|") and header_line.endswith("|"):
                                    headers = [col.strip() for col in header_line[1:-1].split("|")]
                                    logger.info(f"AI Insights - Parsed Markdown table headers: {headers}")

                                    # Skip the separator row (| --- | --- | ...)
                                    data = []
                                    for line in lines[2:]:  # Skip header and separator
                                        if line.startswith("|") and line.endswith("|"):
                                            values = [val.strip() for val in line[1:-1].split("|")]
                                            if len(values) == len(headers):
                                                # Convert numeric strings to proper types
                                                processed_values = []
                                                for val in values:
                                                    # Try to convert to int/float for numeric values
                                                    if val.isdigit():
                                                        processed_values.append(int(val))
                                                    elif val.replace(".", "").replace("-", "").isdigit():
                                                        try:
                                                            processed_values.append(float(val))
                                                        except ValueError:
                                                            processed_values.append(val)
                                                    else:
                                                        processed_values.append(val)

                                                row_dict = dict(zip(headers, processed_values))
                                                data.append(row_dict)

                                    if data:
                                        logger.info(f"AI Insights - Successfully parsed Markdown table: {len(data)} rows with {len(headers)} columns")
                                    else:
                                        logger.warning("AI Insights - Markdown table parsing resulted in no data rows")
                                        data = []
                                else:
                                    logger.warning("AI Insights - Invalid Markdown table header format")
                                    data = []
                            else:
                                logger.warning(f"AI Insights - Insufficient lines for Markdown table: {len(lines)}")
                                data = []
                        except Exception as markdown_error:
                            logger.error(f"AI Insights - Markdown table parsing failed: {markdown_error}")
                            data = []
                    else:
                        logger.warning("AI Insights - String data is not JSON or Markdown table format")
                        data = []
            else:
                data = query_result or []
                logger.info(f"AI Insights - Using data as-is, type: {type(data)}, length: {len(data) if hasattr(data, '__len__') else 'N/A'}")

            # Final data preparation for AI
            final_data = data if isinstance(data, list) else []
            logger.info(f"AI Insights - Final data for AI: type={type(final_data)}, length={len(final_data)}, is_list={isinstance(data, list)}")

            if final_data and isinstance(final_data, list) and len(final_data) > 0:
                logger.info(f"AI Insights - Sample data row: {final_data[0] if final_data else 'No data'}")
            else:
                logger.warning(f"AI Insights - No valid data for AI analysis: {final_data}")

            # Convert Pydantic models to dictionaries
            steps_dict = []
            for step in funnel_steps:
                steps_dict.append({
                    "sourceScope": step.sourceScope,
                    "targetScope": step.targetScope,
                    "sourceStateName": step.sourceStateName,
                    "targetStateName": step.targetStateName,
                    "sourceEventName": step.sourceEventName,
                    "sourceEventWhere": step.sourceEventWhere,
                    "targetEventName": step.targetEventName,
                    "targetEventWhere": step.targetEventWhere
                })

            logger.info(f"AI Insights - Calling generate_ai_insights with {len(final_data)} data points and {len(steps_dict)} funnel steps")

            # Use AI insights service
            return await FunnelyticsAIInsights.generate_ai_insights(
                query_results=final_data,
                funnel_steps=steps_dict,
                analysis_prompt=analysis_prompt,
                filters=filters
            )

        except Exception as e:
            logger.error(f"Error generating insights: {e}")
            return FunnelyticsAIInsights._generate_fallback_insights([], [], analysis_prompt)

    @staticmethod
    async def generate_heatmap_insights(request: HeatMapInsightsRequest) -> str:
        """Generate AI insights for heat map (event traffic) results."""
        try:
            context = {
                "state_name": request.state_name,
                "state_key": request.state_key,
                "app_type": request.app_type,
                "partition_field": request.partition_field or "overall",
                "date_range": {"start": request.start_date, "end": request.end_date},
                "filters": request.filters or {},
                "available_partitions": request.available_partitions or [],
            }

            return await FunnelyticsAIInsights.generate_heatmap_insights(
                query_results=request.results,
                context=context
            )
        except Exception as e:
            logger.error(f"Error generating heat map insights: {e}")
            return FunnelyticsAIInsights._generate_heatmap_fallback([], {})

    @staticmethod
    async def fetch_and_store_step_images(step: FunnelStep) -> FunnelStep:
        """Fetch image data for a funnel step and populate the sourceImages and targetImages fields"""
        try:
            # Helper function to construct state key
            def construct_state_key(state_name: str, scope: str) -> str:
                if not state_name or not scope:
                    return ""
                app_type = scope.split(".")[0]
                return f"mobile:{app_type}:{state_name}"

            # Helper function to fetch state details
            async def fetch_state_details(state_key: str) -> list[ImageDetail]:
                if not state_key:
                    return []

                try:
                    base_url = app_config.scribe_endpoint
                    headers = {
                        "accept": "application/json",
                        "Authorization": f"App {app_config.scribe_app_token}",
                        "User-Agent": "analytics-portal"
                    }

                    timeout = httpx.Timeout(15.0, connect=5.0)

                    async with httpx.AsyncClient(timeout=timeout) as client:
                        response = await client.get(
                            f"{base_url}/unfoldbe/v2/states/{state_key}/details",
                            headers=headers
                        )

                        if response.status_code == 200:
                            data = response.json()
                            if data.get("state", {}).get("stateImageDetails"):
                                image_details = []
                                state_images = data["state"]["stateImageDetails"]

                                # Ensure it's a list
                                if not isinstance(state_images, list):
                                    logger.warning(f"⚠️ stateImageDetails is not a list, it's {type(state_images)}")
                                    return []

                                for idx, img_data in enumerate(state_images):
                                    # Check if img_data is valid
                                    if not isinstance(img_data, dict):
                                        logger.warning(f"⚠️ Image {idx} is not a dict, it's {type(img_data)}, skipping")
                                        continue

                                    # Check if it has imageURL
                                    if not img_data.get("imageURL"):
                                        logger.debug(f"Image {idx} has no imageURL, skipping")
                                        continue

                                    try:
                                        image_details.append(ImageDetail(
                                            imageURL=img_data["imageURL"],
                                            annotation=img_data.get("annotation"),
                                            description=img_data.get("description"),
                                            updatedBy=img_data.get("updatedBy"),
                                            updatedAt=img_data.get("updatedAt"),
                                            grabDesignID=img_data.get("grabDesignID"),
                                            source=img_data.get("source"),
                                            contentHash=img_data.get("contentHash"),
                                            aiAnnotationStatus=img_data.get("aiAnnotationStatus")
                                        ))
                                    except Exception as e:
                                        logger.error(f"❌ Failed to create ImageDetail for image {idx}: {e}")
                                        continue
                                return image_details
                        else:
                            logger.warning(f"Failed to fetch state details for {state_key}: {response.status_code}")

                except Exception as e:
                    logger.error(f"Error fetching state details for {state_key}: {e}")

                return []

            # Helper function to filter images by event
            def filter_images_by_event(images: list[ImageDetail], event_name: str) -> list[ImageDetail]:
                if not event_name or not images:
                    return images

                filtered_images = []
                for img in images:
                    # Skip if img is not a valid object/dict
                    if isinstance(img, list) or img is None:
                        logger.warning(f"⚠️ Skipping invalid image object: {type(img)}")
                        continue

                    # Get annotation - handle both dict and object formats
                    annotation_str = None
                    if isinstance(img, dict):
                        annotation_str = img.get("annotation")
                    elif hasattr(img, "annotation"):
                        annotation_str = img.annotation

                    if annotation_str:
                        try:
                            annotation = json.loads(annotation_str)

                            # Check if annotation is a dict (not a list or other type)
                            if not isinstance(annotation, dict):
                                logger.debug(f"Annotation is not a dict, it's {type(annotation)}, skipping filter")
                                continue

                            if annotation.get("boundingBoxes"):
                                for box in annotation["boundingBoxes"]:
                                    if (box.get("eventName") == event_name or
                                        (box.get("eventProperties", {}).get("name") == event_name)):
                                        filtered_images.append(img)
                                        break
                        except (json.JSONDecodeError, KeyError) as e:
                            logger.debug(f"Failed to parse annotation: {e}")
                            continue

                # If no images match the event, return all images instead of empty array
                return filtered_images if filtered_images else images

            # Fetch source images
            source_images = []

            # Handle both old single-state format and new multi-state format
            source_state_name = None
            source_scope = None
            source_event_name = None

            if step.sourceEvents and len(step.sourceEvents) > 0:
                # New multi-state format - use first event
                first_event = step.sourceEvents[0]
                # Handle both dict and object formats
                if isinstance(first_event, dict):
                    source_state_name = first_event.get("stateName")
                    source_scope = first_event.get("scope")
                    source_event_name = first_event.get("eventName")
                else:
                    source_state_name = first_event.stateName
                    source_scope = first_event.scope
                    source_event_name = first_event.eventName

                # Strip scope prefix from event name if present (e.g., "pax.track.geo.SCREEN_LOAD" -> "SCREEN_LOAD")
                if source_event_name and source_scope and source_event_name.startswith(source_scope + "."):
                    source_event_name = source_event_name[len(source_scope) + 1:]

            elif step.sourceStateName and step.sourceScope:
                # Old single-state format
                source_state_name = step.sourceStateName
                source_scope = step.sourceScope
                source_event_name = step.sourceEventName

            if source_state_name and source_scope:
                source_state_key = construct_state_key(source_state_name, source_scope)
                if source_state_key:
                    all_source_images = await fetch_state_details(source_state_key)
                    source_images = filter_images_by_event(all_source_images, source_event_name)
                else:
                    logger.warning(f"Failed to construct source state key for {source_state_name}/{source_scope}")
            # Fetch target images
            target_images = []

            # Handle both old single-state format and new multi-state format
            target_state_name = None
            target_scope = None
            target_event_name = None

            if step.targetEvents and len(step.targetEvents) > 0:
                # New multi-state format - use first event
                first_event = step.targetEvents[0]
                # Handle both dict and object formats
                if isinstance(first_event, dict):
                    target_state_name = first_event.get("stateName")
                    target_scope = first_event.get("scope")
                    target_event_name = first_event.get("eventName")
                else:
                    target_state_name = first_event.stateName
                    target_scope = first_event.scope
                    target_event_name = first_event.eventName

                # Strip scope prefix from event name if present (e.g., "pax.track.geo.START_NAV" -> "START_NAV")
                if target_event_name and target_scope and target_event_name.startswith(target_scope + "."):
                    target_event_name = target_event_name[len(target_scope) + 1:]

            elif step.targetStateName and step.targetScope:
                # Old single-state format
                target_state_name = step.targetStateName
                target_scope = step.targetScope
                target_event_name = step.targetEventName

            if target_state_name and target_scope:
                target_state_key = construct_state_key(target_state_name, target_scope)
                if target_state_key:
                    all_target_images = await fetch_state_details(target_state_key)
                    target_images = filter_images_by_event(all_target_images, target_event_name)
                else:
                    logger.warning(f"Failed to construct target state key for {target_state_name}/{target_scope}")
            # Create updated step with image data
            step_dict = step.dict()

            # Convert images to dicts, handling both Pydantic objects and dicts
            source_images_dicts = []
            for img in source_images:
                if isinstance(img, dict):
                    source_images_dicts.append(img)
                else:
                    source_images_dicts.append(img.dict())

            target_images_dicts = []
            for img in target_images:
                if isinstance(img, dict):
                    target_images_dicts.append(img)
                else:
                    target_images_dicts.append(img.dict())

            step_dict["sourceImages"] = source_images_dicts
            step_dict["targetImages"] = target_images_dicts

            return FunnelStep(**step_dict)

        except Exception as e:
            logger.error(f"Error fetching images for step {step.id}: {e}")
            # Return original step if image fetching fails
            return step

# Route endpoints
@router.post("/execute-query", response_model=FunnelyticsResponse)
async def execute_funnel_query(
    request: FunnelyticsRequest,
    http_request: Request,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> FunnelyticsResponse:
    """
    Execute funnel analysis query using MCP Hubble.

    This endpoint:
    1. Generates SQL query from funnel steps
    2. Executes query via MCP Hubble run_presto_query tool
    3. Formats results for display
    4. Generates AI insights (placeholder)
    """
    try:
        username, groups = user_info
        logger.info(f"Executing Funnelytics query for user: {username}")

        # Validate request
        if not request.funnel_steps:
            raise HTTPException(status_code=400, detail="At least one funnel step is required")

        # Extract session ID for MCP authentication
        session_id = http_request.cookies.get("auth-session")
        if not session_id:
            raise HTTPException(status_code=401, detail="Authentication session required")

        # Initialize abort signal for this session (clear any previous abort states)
        active_queries[session_id] = {
            "aborted": False,
            "timestamp": time.time()
        }

        # Auto-cleanup old queries to prevent memory leaks (older than 1 hour)
        current_time = time.time()
        stale_sessions = [
            sid for sid, data in active_queries.items()
            if current_time - data.get("timestamp", 0) > 3600  # 1 hour
        ]
        for sid in stale_sessions:
            del active_queries[sid]
        if stale_sessions:
            logger.info(f"🧹 Cleaned up {len(stale_sessions)} stale query sessions")

        logger.info(f"Starting funnel query for session {session_id[:8]}... - abort signal initialized")

        # Generate SQL query from funnel steps
        # Handle both single city (backward compatibility) and multiple cities
        # Handle multi-selection for cities
        city_names = request.city_names
        if not city_names and request.city_name:
            # Backward compatibility: convert single city to list
            city_names = [request.city_name]

        # Handle multi-selection for countries
        country_codes = []
        if isinstance(request.country_code, list):
            country_codes = request.country_code
        elif request.country_code:
            country_codes = [request.country_code]

        # Handle multi-selection for OS types
        os_types = []
        if isinstance(request.ost_type, list):
            os_types = request.ost_type
        elif request.ost_type:
            os_types = [request.ost_type]

        partition = request.partition or "country"  # Default to 'country' if not specified

        # Get table config for this query (for BYOQ support)
        table_config = FunnelyticsService.resolve_table_config(request.table_config)

        filters = {
            "start_date": request.start_date,
            "end_date": request.end_date,
            "country_code": request.country_code,  # Keep original for backward compatibility
            "country_codes": country_codes,  # New field for multiple countries
            "city_name": request.city_name,  # Keep for backward compatibility
            "city_names": city_names,  # New field for multiple cities
            "ost_type": request.ost_type,  # Keep original for backward compatibility
            "os_types": os_types,  # New field for multiple OS types
            "metric": request.metric or "users",  # Metric type: users, sessions, or custom
            "custom_metric_expression": request.custom_metric_expression,  # Custom SQL expression
            "custom_metric_label": request.custom_metric_label,  # Human-readable label for custom metric
            "partition_type": partition,  # Partition TYPE for republishing: "country", "os_type", "pax_segment"
            "table_config": table_config.to_dict()  # BYOQ: entire table config for query generation
        }

        # Log custom metric configuration from request (with field name detection)
        if request.custom_metric_expression:
            logger.info("📊 Custom Metric Request Received Successfully!")
            logger.info(f"   └─ Expression: '{request.custom_metric_expression}'")
            logger.info(f"   └─ Label: '{request.custom_metric_label}'")
            logger.info(f"   └─ Metric Type: {request.metric or 'users'}")
        else:
            logger.info(f"📊 Standard Metric Request - Type: {request.metric or 'users'}")
            logger.debug("   └─ custom_metric_expression is None or empty")

        logger.info(f"🔍 [DEBUG] About to generate query with partition: '{partition}'")
        try:
            query = FunnelyticsService.generate_funnel_transition_query(
                filters, request.funnel_steps, partition
            )
        except Exception as query_gen_error:
            logger.error(f"❌ [ERROR] Query generation failed: {query_gen_error}", exc_info=True)
            raise
        logger.info(f"🔍 [DEBUG] Query generated successfully, length: {len(query) if query else 0}")
        if not query:
            raise HTTPException(status_code=400, detail="Failed to generate valid SQL query")

        logger.info(f"Generated query length: {len(query)} characters")

        # Execute query via MCP Hubble with abort signal support
        query_result_obj = await FunnelyticsService.execute_presto_query(
            query, session_id, active_queries.get(session_id)
        )

        # Check if query_result_obj is an error dictionary
        if isinstance(query_result_obj, dict) and not query_result_obj.get("success", True):
            # This is an error response from execute_presto_query
            error_type = query_result_obj.get("error", "unknown")

            # Customize error message based on error type with retry recommendations
            retry_recommended = query_result_obj.get("retry_recommended", False)
            retry_text = "🔄 **Automatic retry was attempted.** " if retry_recommended else ""

            if error_type == "query_timeout":
                error_message = f"""
                <div class="bg-yellow-50 dark:bg-yellow-900/20 border-l-4 border-yellow-400 dark:border-yellow-600 p-4 rounded-lg">
                    <h5 class="text-yellow-800 dark:text-yellow-200 text-lg font-semibold mb-2">⏱️ Query Timeout</h5>
                    <p class="text-yellow-700 dark:text-yellow-300 mb-3">{retry_text}Your funnel analysis is taking too long to execute. Try these optimizations:</p>
                    <ul class="text-yellow-700 dark:text-yellow-300 list-disc list-inside space-y-1">
                        <li><strong>Reduce date range</strong> - Try analyzing a shorter time period (e.g., 1-2 weeks)</li>
                        <li><strong>Simplify funnel</strong> - Use fewer steps (2-3 maximum)</li>
                        <li><strong>Use specific filters</strong> - Add country or city filters to limit data</li>
                        <li><strong>Try again later</strong> - Database may be under heavy load</li>
                    </ul>
                </div>
                """
            elif error_type == "service_unavailable":
                error_message = f"""
                <div class="bg-blue-50 dark:bg-blue-900/20 border-l-4 border-blue-400 dark:border-blue-600 p-4 rounded-lg">
                    <h5 class="text-blue-800 dark:text-blue-200 text-lg font-semibold mb-2">🔧 Service Temporarily Unavailable</h5>
                    <p class="text-blue-700 dark:text-blue-300 mb-3">{retry_text}The data service is experiencing temporary issues.</p>
                    <p class="text-blue-800 dark:text-blue-200 font-semibold mb-2">What you can do:</p>
                    <ul class="text-blue-700 dark:text-blue-300 list-disc list-inside space-y-1">
                        <li>Wait 30-60 seconds and try again</li>
                        <li>The issue should resolve automatically</li>
                        <li>Contact support if problems persist</li>
                    </ul>
                </div>
                """
            elif error_type == "connection_dropped":
                error_message = f"""
                <div class="bg-yellow-50 dark:bg-yellow-900/20 border-l-4 border-yellow-400 dark:border-yellow-600 p-4 rounded-lg">
                    <h5 class="text-yellow-800 dark:text-yellow-200 text-lg font-semibold mb-2">📡 Connection Interrupted</h5>
                    <p class="text-yellow-700 dark:text-yellow-300 mb-2">{retry_text}The connection to the data service was interrupted during query execution.</p>
                    <p class="text-yellow-700 dark:text-yellow-300"><strong>This is usually temporary</strong> - please try running your query again.</p>
                </div>
                """
            elif error_type == "query_aborted":
                error_message = """
                <div class="bg-blue-50 dark:bg-blue-900/20 border-l-4 border-blue-400 dark:border-blue-600 p-4 rounded-lg">
                    <h5 class="text-blue-800 dark:text-blue-200 text-lg font-semibold mb-2">🛑 Query Interrupted by User</h5>
                    <p class="text-blue-700 dark:text-blue-300 mb-3">Funnel generation was stopped successfully at your request.</p>
                    <div class="bg-yellow-50 dark:bg-yellow-900/20 border border-yellow-200 dark:border-yellow-800 rounded p-3 mb-3">
                        <small class="text-yellow-800 dark:text-yellow-200"><strong>Note:</strong> The database query may still be running in the background and will complete on its own.
                        This is normal behavior for complex Presto queries.</small>
                    </div>
                    <p class="text-blue-800 dark:text-blue-200 font-semibold mb-2">For better performance next time:</p>
                    <ul class="text-blue-700 dark:text-blue-300 list-disc list-inside space-y-1">
                        <li>Reduce the date range for faster execution</li>
                        <li>Simplify your funnel steps (use fewer steps)</li>
                        <li>Add country or city filters to limit the data scope</li>
                        <li>Use shorter time periods (e.g., 1 week instead of 1 month)</li>
                    </ul>
                </div>
                """
            else:
                error_message = f"""
                <div class="bg-red-50 dark:bg-red-900/20 border-l-4 border-red-400 dark:border-red-600 p-4 rounded-lg">
                    <h5 class="text-red-800 dark:text-red-200 text-lg font-semibold mb-2">❌ Query Failed</h5>
                    <p class="text-red-700 dark:text-red-300 mb-2">{retry_text}{query_result_obj.get("message", "An error occurred during query execution.")}</p>
                    {f'<p class="text-sm text-red-600 dark:text-red-400"><strong>Details:</strong> {query_result_obj.get("details", "")}</p>' if query_result_obj.get("details") else ""}
                </div>
                """

                return FunnelyticsResponse(
                results=error_message, # Show optimization suggestions for timeouts
                visualization="", # No visualization for error
                insights="**Analysis not available** - Please resolve the query error first to generate insights.",
                query_executed=query_result_obj.get("query", query), # Use query from error dict or original
                processing_time=query_result_obj.get("processing_time", 0.0),
                error=query_result_obj.get("error"),
                message=query_result_obj.get("message"),
                details=query_result_obj.get("details")
            )

        # If not an error, extract the actual result and processing time
        actual_query_result_data = query_result_obj.get("result") if isinstance(query_result_obj, dict) else query_result_obj
        processing_time = query_result_obj.get("processing_time", 0.0) if isinstance(query_result_obj, dict) else 0.0

        # Format results for display
        formatted_results = FunnelyticsService.format_query_results(actual_query_result_data)

        # Generate AI insights for successful queries
        # Check for abort signal before AI insights generation
        if active_queries.get(session_id, {}).get("aborted"):
            logger.info("🛑 Skipping AI insights generation - query was interrupted by user")
            insights = "<div class='bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded-lg p-4'><h5 class='text-blue-800 dark:text-blue-200 text-lg font-semibold mb-2'>📊 AI Insights Skipped</h5><p class='text-blue-700 dark:text-blue-300'>AI insights generation was skipped because the query was interrupted.</p></div>"
        else:
            # Generate AI insights for successful queries
            insights = await FunnelyticsService.generate_insights(
                actual_query_result_data,
                request.funnel_steps,
                request.analysis_prompt,
                filters
            )

        # Extract partition values from query results for frontend dropdown
        partition_values = []
        # Check for abort signal before partition extraction
        if active_queries.get(session_id, {}).get("aborted"):
            logger.info("🛑 Skipping partition value extraction - query was interrupted by user")
            partition_values = []
        elif actual_query_result_data:
            try:
                result_data_for_partition = actual_query_result_data

                # Parse Markdown table data if it's a string (same logic as other parsing functions)
                if isinstance(result_data_for_partition, str):
                    try:
                        import json
                        result_data_for_partition = json.loads(result_data_for_partition)
                        logger.debug("Successfully parsed JSON for partition extraction")
                    except Exception as json_error:
                        logger.debug(f"JSON parsing failed for partition extraction, trying Markdown: {json_error}")

                        # Parse Markdown table (same logic as format_query_results and generate_insights)
                        if result_data_for_partition.strip().startswith("|") and "| --- |" in result_data_for_partition:
                            logger.debug("Detected Markdown table format for partition extraction")
                            try:
                                lines = result_data_for_partition.strip().split("\n")
                                lines = [line.strip() for line in lines if line.strip()]

                                if len(lines) >= 3:
                                    # Parse headers from first row
                                    header_line = lines[0].strip()
                                    if header_line.startswith("|") and header_line.endswith("|"):
                                        headers = [col.strip() for col in header_line[1:-1].split("|")]
                                        logger.debug(f"Partition extraction - Parsed Markdown headers: {headers}")

                                        # Skip the separator row (| --- | --- | ...)
                                        data = []
                                        for line in lines[2:]:  # Skip header and separator
                                            if line.startswith("|") and line.endswith("|"):
                                                values = [val.strip() for val in line[1:-1].split("|")]
                                                if len(values) == len(headers):
                                                    # Convert numeric strings to proper types
                                                    processed_values = []
                                                    for val in values:
                                                        if val.isdigit():
                                                            processed_values.append(int(val))
                                                        elif val.replace(".", "").replace("-", "").isdigit():
                                                            try:
                                                                processed_values.append(float(val))
                                                            except ValueError:
                                                                processed_values.append(val)
                                                        else:
                                                            processed_values.append(val)

                                                    row_dict = dict(zip(headers, processed_values))
                                                    data.append(row_dict)

                                        if data:
                                            result_data_for_partition = data
                                            logger.debug(f"Successfully parsed {len(data)} rows from Markdown for partition extraction")
                                        else:
                                            result_data_for_partition = []
                                    else:
                                        result_data_for_partition = []
                                else:
                                    result_data_for_partition = []
                            except Exception as markdown_error:
                                logger.error(f"Markdown table parsing failed for partition extraction: {markdown_error}")
                                result_data_for_partition = []
                        else:
                            logger.warning("Data is not JSON or Markdown format for partition extraction")
                            result_data_for_partition = []

                if isinstance(result_data_for_partition, list) and len(result_data_for_partition) > 0:
                    # Extract unique partition values - ensure all are strings (SQL casts to VARCHAR but parser may convert back)
                    partition_values_set = set()
                    for row in result_data_for_partition:
                        if isinstance(row, dict) and "partition_value" in row:
                            partition_value = row["partition_value"]
                            if partition_value is not None:
                                partition_value_str = str(partition_value)
                                if partition_value_str and partition_value_str != "Overall":
                                    partition_values_set.add(partition_value_str)
                    partition_values = sorted(list(partition_values_set))
                    logger.info(f"Extracted {len(partition_values)} unique partition values: {partition_values}")
            except Exception as e:
                logger.warning(f"Failed to extract partition values: {e}")

        # Generate advanced visualization config for successful queries
        visualization_config = None
        if actual_query_result_data:
            try:
                # Import the advanced visualization functions
                from plotly.utils import PlotlyJSONEncoder

                from app.apps.non_chat.funnelytics.visualization import (
                    create_sankey_visualization,
                )

                # Parse result for visualization using the same logic as format_query_results
                result_data_for_viz = actual_query_result_data
                if isinstance(result_data_for_viz, str):
                    try:
                        import json
                        result_data_for_viz = json.loads(result_data_for_viz)
                        logger.debug("Successfully parsed JSON for visualization")
                    except Exception as json_error:
                        logger.info(f"JSON parsing failed for visualization, trying Markdown: {json_error}")

                        # Check if it's a Markdown table (MCP Hubble format) - SAME LOGIC AS format_query_results
                        if result_data_for_viz.strip().startswith("|") and "| --- |" in result_data_for_viz:
                            logger.info("Detected Markdown table format for visualization")
                            try:
                                lines = result_data_for_viz.strip().split("\n")
                                lines = [line.strip() for line in lines if line.strip()]

                                if len(lines) >= 3:
                                    # Parse headers from first row
                                    header_line = lines[0].strip()
                                    if header_line.startswith("|") and header_line.endswith("|"):
                                        headers = [col.strip() for col in header_line[1:-1].split("|")]
                                        logger.info(f"Visualization - Parsed Markdown headers: {headers}")

                                        # Skip the separator row (| --- | --- | ...)
                                        data = []
                                        for line in lines[2:]:  # Skip header and separator
                                            if line.startswith("|") and line.endswith("|"):
                                                values = [val.strip() for val in line[1:-1].split("|")]
                                                if len(values) == len(headers):
                                                    # Convert numeric strings to proper types
                                                    processed_values = []
                                                    for val in values:
                                                        if val.isdigit():
                                                            processed_values.append(int(val))
                                                        elif val.replace(".", "").replace("-", "").isdigit():
                                                            try:
                                                                processed_values.append(float(val))
                                                            except ValueError:
                                                                processed_values.append(val)
                                                        else:
                                                            processed_values.append(val)

                                                    row_dict = dict(zip(headers, processed_values))
                                                    data.append(row_dict)

                                        if data:
                                            result_data_for_viz = data
                                            logger.info(f"Successfully parsed {len(data)} rows from Markdown for visualization")
                                        else:
                                            logger.warning("No valid data rows found in Markdown table for visualization")
                                            result_data_for_viz = []
                                else:
                                    logger.warning("Insufficient lines for Markdown table in visualization")
                                    result_data_for_viz = []
                            except Exception as markdown_error:
                                logger.error(f"Markdown table parsing failed for visualization: {markdown_error}")
                                result_data_for_viz = []
                        else:
                            logger.warning("Data is not JSON or Markdown format for visualization")
                            result_data_for_viz = []

                if isinstance(result_data_for_viz, list) and len(result_data_for_viz) > 0:
                    # Check for abort signal before visualization generation
                    if active_queries.get(session_id, {}).get("aborted"):
                        logger.info("🛑 Skipping visualization generation - query was interrupted by user")
                        visualization_config = "{}"  # Empty visualization config
                    else:
                        # Always use 'Overall' for initial visualization to match frontend default selection
                        # This ensures the visualization shows aggregated data by default, not the first row's partition
                        initial_partition_value = "Overall"
                        logger.info(f"Using default partition value for initial visualization: {initial_partition_value}")

                        # Create Sankey diagram by default
                        fig = create_sankey_visualization(
                            query_results=result_data_for_viz,
                            selected_metric=request.metric or "users",  # Use requested metric or default to users
                            filters=filters,
                            partition_value=initial_partition_value,
                            custom_metric_label=request.custom_metric_label
                        )
                        visualization_config = json.dumps(fig, cls=PlotlyJSONEncoder)
                        logger.info("Successfully generated Sankey visualization")
            except Exception as e:
                logger.warning(f"Could not generate Sankey visualization: {e}")
                # Check for abort signal before fallback visualization
                if active_queries.get(session_id, {}).get("aborted"):
                    logger.info("🛑 Skipping fallback visualization generation - query was interrupted by user")
                    visualization_config = "{}"
                else:
                    # Fallback to simple bar chart
                    try:
                        visualization_config = FunnelVisualization.generate_funnel_chart_config(
                            result_data_for_viz, "bar"
                        )
                        logger.info("Generated fallback bar chart visualization")
                    except Exception as e2:
                        logger.error(f"Failed to generate any visualization: {e2}")

        # Store query results in BOTH database and session for hybrid compatibility
        analysis_id = None
        query_name = None
        try:
            # Use parsed data for storage to avoid issues with visualization switching
            session_data_to_store = actual_query_result_data
            if isinstance(result_data_for_viz, list) and len(result_data_for_viz) > 0:
                # Use the successfully parsed data from visualization creation
                session_data_to_store = result_data_for_viz
                logger.info(f"Storing parsed data: {len(result_data_for_viz)} rows")
            else:
                logger.info("Storing raw data (will need parsing on retrieval)")

            # 1. Fetch and store image data for funnel steps (for shared analysis)
            funnel_steps_with_images = []
            for step in request.funnel_steps:
                try:
                    step_with_images = await FunnelyticsService.fetch_and_store_step_images(step)
                    funnel_steps_with_images.append(step_with_images)
                except Exception as e:
                    logger.error(f"Failed to fetch images for step {step.id}: {e}", exc_info=True)
                    funnel_steps_with_images.append(step)

            # 2. Store analysis in database (new stateless approach)
            session_gen = get_session()
            db = next(session_gen)
            try:
                repository = FunnelyticsSessionRepository(db)
                # Generate default query name if not provided
                default_query_name = f"Funnel Analysis - {request.start_date} to {request.end_date}" if not request.query_name else None

                # Set query_name BEFORE database call so it's available even if create_analysis fails
                query_name = request.query_name or default_query_name

                analysis = repository.create_analysis(
                    user_id=username,
                    funnel_steps=[step.dict() for step in funnel_steps_with_images],
                    filters=filters,  # filters already contains custom_metric_expression and custom_metric_label
                    date_range={
                        "start_date": request.start_date,
                        "end_date": request.end_date
                    },
                    query_results=session_data_to_store,
                    visualization_type="sankey",  # Default visualization
                    metric_type=request.metric or "users",  # Use requested metric or default to users
                    current_partition="Overall",  # Partition VALUE for initial view (partition TYPE is stored in filters.partition_type)
                    ai_insights=insights,  # Store AI insights in database
                    query_name=request.query_name or default_query_name,
                    description=request.description
                )
                analysis_id = str(analysis.id)
                logger.info(f"Stored funnel analysis in database with ID: {analysis_id} with name: {query_name}")

            except Exception as db_error:
                # Log database error but don't fail the request
                logger.error(f"Failed to store analysis in database: {db_error}", exc_info=True)
                logger.error(f"Database error details - Type: {type(db_error).__name__}, Message: {db_error!s}")
                # Set query_name even if database save fails
                if query_name is None:
                    default_query_name = f"Funnel Analysis - {request.start_date} to {request.end_date}" if not request.query_name else None
                    query_name = request.query_name or default_query_name
            finally:
                db.close()

            # 3. ALSO store in session for legacy compatibility during transition
            session_id = http_request.cookies.get("auth-session")
            if session_id:
                try:
                    session = get_session_from_headers(session_id, username)
                    session["funnel_results"] = {
                        "query_results": session_data_to_store,  # Use parsed data
                        "filters": filters,
                        "funnel_steps": [step.dict() for step in funnel_steps_with_images],
                        "current_visualization_type": "sankey",
                        "current_metric": request.metric or "users",
                        "current_partition": "Overall",
                        "custom_metric_label": request.custom_metric_label,  # Store custom metric label
                        "analysis_id": analysis_id  # Link to database record
                    }
                    session.modified = True
                    logger.info("Also stored query results in session for legacy compatibility")
                except Exception as session_error:
                    logger.warning(f"Failed to store in session (non-critical): {session_error}")

        except Exception as e:
            # Catch any other unexpected errors during storage
            logger.error(f"Unexpected error during query result storage: {e}", exc_info=True)
            # Continue anyway - the query was successful even if storage failed

        return FunnelyticsResponse(
            results=formatted_results,
            visualization=visualization_config,
            insights=insights,
            query_executed=query,
            processing_time=processing_time,
            partition_values=partition_values,
            analysis_id=analysis_id,
            query_name=query_name,
            raw_query_results=session_data_to_store if isinstance(session_data_to_store, list) else None
        )

    except HTTPException:
        raise
    except Exception as e:
        error_traceback = traceback.format_exc()
        logger.error(f"❌ [ERROR] Unexpected error in execute_funnel_query: {e}")
        logger.error(f"❌ [ERROR] Full traceback:\n{error_traceback}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {e!s}")
    finally:
        # Clean up abort signal for this session
        try:
            session_id = http_request.cookies.get("auth-session")
            if session_id and session_id in active_queries:
                del active_queries[session_id]
                logger.info(f"Cleaned up abort signal for session {session_id[:8]}...")
        except Exception as cleanup_error:
            logger.warning(f"Error during cleanup: {cleanup_error}")

@router.post("/debug-queries")
async def debug_funnel_queries(
    request: FunnelyticsRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> JSONResponse:
    """
    Debug endpoint to show generated SQL queries without execution.

    This endpoint generates and returns the SQL queries that would be executed
    for the given funnel steps, useful for debugging and query optimization.
    """
    try:
        username, groups = user_info
        logger.info(f"Debug queries request from user: {username}")

        # Validate request
        if not request.funnel_steps:
            raise HTTPException(status_code=400, detail="At least one funnel step is required")

        # Generate filters - handle both old and new field names for backward compatibility
        # Frontend sends all filters as lists, but query builder expects both old (single) and new (list) field names
        filters = {
            "start_date": request.start_date,
            "end_date": request.end_date,
            # Country: pass as list in country_codes, set country_code to None
            "country_code": None,  # Set to None to avoid .strip() error on list
            "country_codes": request.country_code if isinstance(request.country_code, list) else ([request.country_code] if request.country_code else None),
            # City: pass as list in city_names, set city_name to None
            "city_name": None,  # Set to None to avoid .strip() error on list
            "city_names": request.city_names if request.city_names else None,
            # OS: pass as list in os_types, set ost_type to None
            "ost_type": None,  # Set to None to avoid .strip() error on list
            "os_types": request.ost_type if isinstance(request.ost_type, list) else ([request.ost_type] if request.ost_type else None)
        }

        # Generate comprehensive query
        queries = {}

        try:
            # Get table config for this query (for BYOQ support)
            table_config = FunnelyticsService.resolve_table_config(request.table_config)

            # Check if this is a trend line visualization request
            visualization_type = getattr(request, "visualization_type", None)

            if visualization_type == "trend_line":
                # Generate trend line query
                granularity = getattr(request, "granularity", "daily")

                # Convert funnel steps to dicts
                funnel_steps_dicts = []
                for step in request.funnel_steps:
                    step_dict = step.dict()
                    # Ensure sourceEvents and targetEvents are properly serialized
                    # Convert None to empty list to avoid len(None) errors
                    if step.sourceEvents:
                        step_dict["sourceEvents"] = [event.dict() for event in step.sourceEvents]
                    else:
                        step_dict["sourceEvents"] = None  # Keep as None, not [], so _normalize_events_list falls back to old format

                    if step.targetEvents:
                        step_dict["targetEvents"] = [event.dict() for event in step.targetEvents]
                    else:
                        step_dict["targetEvents"] = None  # Keep as None, not [], so _normalize_events_list falls back to old format

                    funnel_steps_dicts.append(step_dict)

                logger.info(f"Debug: Generating trend line query with {len(funnel_steps_dicts)} steps, granularity={granularity}")
                logger.info(f"Debug: Filters = {filters}")
                logger.info(f"Debug: Metric = {request.metric or 'users'}")
                logger.info(f"Debug: Partition = {request.partition or 'country'}")
                logger.info(f"Debug: First step = {funnel_steps_dicts[0] if funnel_steps_dicts else 'None'}")

                trend_query = FunnelQueryBuilder.generate_trend_line_query(
                    filters=filters,
                    funnel_steps=funnel_steps_dicts,
                    granularity=granularity,
                    metric=request.metric or "users",
                    partition=request.partition or "country",
                    table_config=table_config
                )
                queries["trend_line"] = trend_query
            else:
                # Comprehensive query (the only query type now used for funnel visualizations)
                comprehensive_query = FunnelQueryBuilder.generate_comprehensive_funnel_query(
                    filters,
                    [step.dict() for step in request.funnel_steps],
                    metric=request.metric or "users",
                    partition=request.partition or "country",
                    custom_metric_expression=request.custom_metric_expression,
                    table_config=table_config
                )
                queries["comprehensive"] = comprehensive_query
        except Exception as e:
            query_type = "trend_line" if visualization_type == "trend_line" else "comprehensive"
            import traceback
            full_traceback = traceback.format_exc()
            logger.error(f"Error generating {query_type} query: {e}")
            logger.error(f"Full traceback:\n{full_traceback}")
            queries[query_type] = f"Error generating {query_type} query: {e!s}"

        # Create debug display - simplified without debug info headers
        debug_html = ""

        # Add query displays
        for query_type, query_sql in queries.items():
            if query_sql and not query_sql.startswith("Error"):
                debug_html += FunnelVisualization.create_debug_query_display(
                    query_sql, 0.0
                ).replace("Executed Query", f"{query_type.title()} Query").replace("Executed in", "Generated in")
            else:
                debug_html += f"""
                <div class="card mt-3">
                    <div class="card-header">
                        <h5><i class="fas fa-exclamation-triangle"></i> {query_type.title()} Query</h5>
                    </div>
                    <div class="card-body">
                        <div class="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg p-4"><code class="text-red-800 dark:text-red-200">{query_sql}</code></div>
                    </div>
                </div>
                """

        # No closing div needed since we removed the container

        return JSONResponse({
            "debug_html": debug_html,
            "queries": queries,
            "raw_queries": queries,  # Include raw SQL queries for editing
            "metadata": {
                "steps_count": len(request.funnel_steps),
                "filters_applied": sum(1 for v in [request.country_code, request.city_name, request.ost_type] if v),
                "date_range_days": (datetime.strptime(request.end_date, "%Y-%m-%d") - datetime.strptime(request.start_date, "%Y-%m-%d")).days
            }
        })

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in debug_funnel_queries: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Debug failed: {e!s}")


@router.post("/execute-custom-query")
async def execute_custom_query(
    request: dict,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> JSONResponse:
    """
    Execute a custom SQL query for funnel analysis.

    This endpoint allows users to execute edited SQL queries from the debug functionality.
    """
    try:
        username, groups = user_info
        logger.info(f"Custom query execution request from user: {username}")

        # Extract the custom query and original request parameters
        custom_query = request.get("custom_query", "").strip()
        original_request = request.get("original_request", {})

        if not custom_query:
            raise HTTPException(status_code=400, detail="Custom query is required")

        # Validate that the query looks like a reasonable SQL query
        if not any(keyword in custom_query.upper() for keyword in ["SELECT", "WITH"]):
            raise HTTPException(status_code=400, detail="Query must be a valid SQL SELECT statement")

        # Connect to MCP Hubble server and execute query
        try:
            # Get authentication token
            hubble_token = await MCPAuthService.get_hubble_token(None)  # Use None for session_id for now
            if not hubble_token:
                raise HTTPException(status_code=401, detail="Unable to authenticate with Hubble service")

            # Create server configuration for Hubble
            if not app_config.mcp_hubble_url:
                raise HTTPException(status_code=503, detail="MCP Hubble URL not configured in Analytics Portal")

            server_config = {
                "url": f"{app_config.mcp_hubble_url}/mcp/",
                "transport": "streamable_http",
                "headers": {
                    "Authorization": f"Bearer {hubble_token}"
                }
            }

            # Connect to MCP Hubble server
            logger.info("Attempting MCP Hubble connection for custom query execution")
            client, tools = await MCPConnectionService.try_connect_to_mcp_server("hubble", server_config)

            if not client:
                raise HTTPException(status_code=503, detail="Unable to connect to Hubble MCP service")

            # Find the run_presto_query tool
            presto_tool = None
            for tool in tools:
                if hasattr(tool, "name") and tool.name == "run_presto_query":
                    presto_tool = tool
                    break

            if not presto_tool:
                raise HTTPException(status_code=503, detail="run_presto_query tool not available in Hubble")

            logger.info(f"Executing custom query for user {username}")
            logger.debug(f"Custom query (first 200 chars): {custom_query[:200]}...")

            # Execute the custom query using the tool
            query_result = await presto_tool.ainvoke({"query": custom_query})

            if query_result is None:
                raise HTTPException(status_code=500, detail="Query execution returned no results")

            # Process the results similar to the main funnel analysis
            if isinstance(query_result, str):
                logger.debug(f"Query result is string, first 200 chars: {query_result[:200]}")

                # Try to parse as JSON first
                try:
                    import json
                    data = json.loads(query_result)
                    logger.debug("Successfully parsed JSON from MCP Hubble")
                except json.JSONDecodeError:
                    # Try Markdown table parsing
                    if "|" in query_result and "---" in query_result:
                        logger.debug("Detected Markdown table format from MCP Hubble")
                        lines = query_result.strip().split("\n")

                        # Find header and separator
                        header_idx = -1
                        separator_idx = -1
                        for i, line in enumerate(lines):
                            if "|" in line and header_idx == -1:
                                header_idx = i
                            elif "---" in line and header_idx != -1:
                                separator_idx = i
                                break

                        if header_idx != -1 and separator_idx != -1:
                            headers = [col.strip() for col in lines[header_idx].split("|") if col.strip()]
                            logger.debug(f"Parsed Markdown table headers: {headers}")

                            data = []
                            for line in lines[separator_idx + 1:]:
                                if "|" in line and line.strip():
                                    values = [val.strip() for val in line.split("|") if val.strip() or val.strip() == "0"]
                                    if len(values) == len(headers):
                                        row = dict(zip(headers, values))
                                        data.append(row)

                            logger.debug(f"First row sample: {data[0] if data else 'No data'}")
                        else:
                            raise ValueError("Invalid Markdown table format")
                    else:
                        # Try CSV parsing
                        import csv
                        from io import StringIO

                        lines = query_result.strip().split("\n")
                        logger.debug(f"Attempting CSV parsing, found {len(lines)} lines")

                        if len(lines) >= 2:
                            csv_reader = csv.DictReader(StringIO(query_result))
                            data = list(csv_reader)

                            if not data:
                                raise ValueError("No data rows found in CSV")
                        else:
                            raise ValueError("Insufficient data for CSV parsing")

            elif isinstance(query_result, dict):
                logger.debug(f"Processing dict data with keys: {list(query_result.keys())}")
                if "data" in query_result:
                    data = query_result["data"]
                elif "results" in query_result:
                    data = query_result["results"]
                else:
                    data = [query_result]

            elif isinstance(query_result, list):
                data = query_result
                logger.debug(f"Data is already in format: {type(data)}")

            else:
                raise ValueError(f"Unexpected query result format: {type(query_result)}")

            # Generate HTML table for results
            table_html = FunnelVisualization.format_results_as_table(data)
            logger.debug(f"Table HTML generated, length: {len(table_html)} chars")

            # Store results for potential visualization
            session_key = _store_large_data({
                "query_results": data,
                "custom_query": custom_query,
                "execution_time": time.time()
            }, prefix=f"custom_query_results_{username}")

            return JSONResponse({
                "success": True,
                "results_html": table_html,
                "raw_results": data,
                "session_key": session_key,
                "query_executed": custom_query,
                "metadata": {
                    "rows_returned": len(data) if data else 0,
                    "columns": list(data[0].keys()) if data and len(data) > 0 else []
                }
            })

        except Exception as mcp_error:
            logger.error(f"MCP Hubble connection/execution error: {mcp_error}", exc_info=True)
            raise HTTPException(status_code=500, detail=f"Query execution failed: {mcp_error!s}")

        finally:
            # MCP client cleanup is handled automatically
            pass

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in execute_custom_query: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Custom query execution failed: {e!s}")


@router.get("/health")
async def health_check():
    """Health check endpoint for Funnelytics service."""
    return {
        "service": "funnelytics",
        "status": "healthy",
        "integration": "mcp-hubble",
        "authentication": "oidc"
    }

@router.get("/config")
async def get_frontend_config():
    """
    Get frontend configuration for Funnelytics (public endpoint - no auth required).

    This endpoint provides essential configuration values that the frontend needs,
    including the correct Scribe web URL for the current environment.
    """
    try:
        from app.core.config import app_config

        # Determine the correct Scribe web URL based on environment
        if app_config.is_prod():
            scribe_web_url = "https://scribe.example.com"
        elif app_config.is_stg():
            scribe_web_url = "https://scribe.stg-example.com"
        else:  # dev and fallback
            scribe_web_url = "https://scribe.stg-example.com"

        return {
            "scribe_web_url": scribe_web_url,
            "environment": app_config.environment,
            "is_production": app_config.is_prod()
        }

    except Exception as e:
        logger.error(f"Error getting frontend config: {e}")
        # Return safe defaults in case of error
        return {
            "scribe_web_url": "https://scribe.stg-example.com",  # Safe default to staging
            "environment": "unknown",
            "is_production": False
        }

@router.get("/debug/scribe-config")
async def debug_scribe_config(user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]):
    """Debug endpoint to check Scribe configuration for Funnelytics."""
    try:
        username, groups = user_info
        logger.info(f"Debug Scribe config request from user: {username}")

        import os

        from app.core.config import app_config

        # Check configuration without exposing sensitive data
        config_status = {
            "scribe_endpoint_configured": bool(app_config.scribe_endpoint),
            "scribe_endpoint_value": app_config.scribe_endpoint if app_config.scribe_endpoint else "NOT SET",
            "scribe_app_token_configured": bool(app_config.scribe_app_token),
            "scribe_app_token_length": len(app_config.scribe_app_token) if app_config.scribe_app_token else 0,
            "environment": app_config.environment,
            "environment_from_env_var": os.environ.get("ENVIRONMENT", "NOT SET")
        }

        return config_status

    except Exception as e:
        logger.error(f"Error in debug_scribe_config: {e}")
        return {"error": str(e)}

@router.get("/debug/enterprisegpt-config")
async def debug_enterprisegpt_config(user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]):
    """Debug endpoint to check EnterpriseGPT configuration for Funnelytics."""
    try:
        username, groups = user_info
        logger.info(f"Debug EnterpriseGPT config request from user: {username}")

        from app.core.config import app_config

        # Check configuration without exposing sensitive data
        config_status = {
            "enterprisegpt_api_key_configured": bool(app_config.enterprisegpt_api_key),
            "enterprisegpt_endpoint_configured": bool(app_config.enterprisegpt_endpoint),
            "enterprisegpt_endpoint_value": app_config.enterprisegpt_endpoint[:50] + "..." if app_config.enterprisegpt_endpoint else None,
            "api_key_length": len(app_config.enterprisegpt_api_key) if app_config.enterprisegpt_api_key else 0
        }

        # Test client creation
        try:
            from app.apps.non_chat.funnelytics.ai_insights import FunnelyticsAIInsights
            client = FunnelyticsAIInsights.get_enterprisegpt_client()
            config_status["client_creation_successful"] = client is not None
            if client:
                config_status["client_model"] = getattr(client, "model_name", "unknown")
                config_status["client_base_url"] = getattr(client, "openai_api_base", "unknown")
        except Exception as e:
            config_status["client_creation_error"] = str(e)
            config_status["client_creation_successful"] = False

        return config_status

    except Exception as e:
        logger.error(f"Error in debug_enterprisegpt_config: {e}")
        return {"error": str(e)}


class SwitchVisualizationRequest(BaseModel):
    model_config = {"populate_by_name": True}  # Allow both field name and alias

    visualization_type: str  # 'sankey' or 'funnel'
    metric: str  # 'users' or 'sessions' or 'custom'
    custom_metric_label: str | None = Field(None, alias="customMetricLabel")  # Label for custom metric (required when metric='custom')
    analysis_id: str | None = None  # Analysis ID for stateless operations (optional for backward compatibility)
    partition_value: str | None = None  # Current partition value selected by user (e.g., "Overall", "SG", "MY")


@router.get("/debug/session-data")
async def debug_session_data(
    http_request: Request,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
):
    """Debug endpoint to check session data structure in production."""
    try:
        username, groups = user_info

        # Get session exactly like other endpoints
        session_id = http_request.cookies.get("auth-session") or http_request.headers.get("x-session-id")
        if not session_id:
            return {"error": "No session ID found", "session_id": None}

        session = get_session_from_headers(session_id, username)

        # Check session contents
        session_keys = list(session.keys()) if hasattr(session, "keys") else []
        has_funnel_results = "funnel_results" in session

        debug_info = {
            "session_id": session_id[:8] + "..." if session_id else None,
            "username": username,
            "session_keys": session_keys,
            "has_funnel_results": has_funnel_results,
            "session_type": type(session).__name__
        }

        if has_funnel_results:
            funnel_results = session["funnel_results"]
            funnel_keys = list(funnel_results.keys()) if isinstance(funnel_results, dict) else []

            query_results = funnel_results.get("query_results", {})
            query_results_type = type(query_results).__name__
            query_results_length = len(query_results) if hasattr(query_results, "__len__") else 0

            debug_info.update({
                "funnel_results_keys": funnel_keys,
                "query_results_type": query_results_type,
                "query_results_length": query_results_length,
                "current_partition": funnel_results.get("current_partition"),
                "current_metric": funnel_results.get("current_metric"),
                "current_visualization_type": funnel_results.get("current_visualization_type"),
                "has_data_key": "data" in funnel_results,
                "has_filters_key": "filters" in funnel_results
            })

            # Check data structure if it exists
            if isinstance(query_results, list) and len(query_results) > 0:
                first_row = query_results[0]
                debug_info.update({
                    "first_row_type": type(first_row).__name__,
                    "first_row_keys": list(first_row.keys()) if isinstance(first_row, dict) else "Not a dict"
                })

        return debug_info

    except Exception as e:
        logger.error(f"Error in debug_session_data: {e}", exc_info=True)
        return {"error": str(e), "error_type": type(e).__name__}


@router.post("/debug/test-visualization")
async def debug_test_visualization(
    request: SwitchVisualizationRequest,
    http_request: Request,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
):
    """Debug endpoint to test visualization creation with detailed logging."""
    try:
        username, groups = user_info
        logger.info(f"[DEBUG] Testing visualization for user: {username}, type: {request.visualization_type}, metric: {request.metric}")

        # Get session
        session_id = http_request.cookies.get("auth-session") or http_request.headers.get("x-session-id")
        if not session_id:
            return {"error": "No session ID found", "step": "session_retrieval"}

        session = get_session_from_headers(session_id, username)
        logger.info(f"[DEBUG] Session retrieved, keys: {list(session.keys())}")

        # Check for funnel results
        if "funnel_results" not in session:
            return {"error": "No cached query results found", "step": "session_check"}

        stored_results = session["funnel_results"]
        query_results = stored_results.get("query_results", {})
        filters = stored_results.get("filters", {})
        partition_value = stored_results.get("current_partition", "Overall")

        logger.info(f"[DEBUG] Query results type: {type(query_results)}, length: {len(query_results) if hasattr(query_results, '__len__') else 'No length'}")
        logger.info(f"[DEBUG] Partition value: {partition_value}")

        # Try to parse data if needed
        try:
            if isinstance(query_results, str):
                logger.info("[DEBUG] Query results is string, attempting to parse...")
                if query_results.startswith("|") and "\n" in query_results:
                    # Parse markdown table
                    import re
                    lines = query_results.strip().split("\n")
                    if len(lines) >= 3:
                        header_line = lines[0].strip("|").strip()
                        headers = [h.strip() for h in header_line.split("|")]

                        data_lines = [line for line in lines[2:] if line.strip() and not line.startswith("|-")]

                        parsed_data = []
                        for line in data_lines:
                            values = [v.strip() for v in line.strip("|").split("|")]
                            if len(values) == len(headers):
                                row_dict = dict(zip(headers, values))
                                for key, value in row_dict.items():
                                    if value.isdigit():
                                        row_dict[key] = int(value)
                                    elif re.match(r"^\d+\.\d+$", value):
                                        row_dict[key] = float(value)
                                parsed_data.append(row_dict)

                        query_results = parsed_data
                        logger.info(f"[DEBUG] Parsed markdown table, got {len(query_results)} rows")
                    else:
                        return {"error": "Invalid markdown table format", "step": "data_parsing"}
                else:
                    try:
                        import json
                        query_results = json.loads(query_results)
                        logger.info("[DEBUG] Parsed JSON string successfully")
                    except:
                        return {"error": "Unable to parse query_results string", "step": "data_parsing"}
        except Exception as parse_error:
            logger.error(f"[DEBUG] Data parsing error: {parse_error}")
            return {"error": f"Data parsing failed: {parse_error!s}", "step": "data_parsing"}

        # Test visualization creation
        try:
            from app.apps.non_chat.funnelytics.visualization import (
                create_funnel_visualization,
                create_sankey_visualization,
            )

            logger.info(f"[DEBUG] Attempting to create {request.visualization_type} visualization...")
            if request.visualization_type == "funnel":
                fig = create_funnel_visualization(
                    query_results=query_results,
                    selected_metric=request.metric,
                    filters=filters,
                    partition_value=partition_value
                )
            else:
                fig = create_sankey_visualization(
                    query_results=query_results,
                    selected_metric=request.metric,
                    filters=filters,
                    partition_value=partition_value
                )

            logger.info("[DEBUG] Visualization created successfully")

            # Test JSON serialization
            import json

            from plotly.utils import PlotlyJSONEncoder
            visualization_json = json.dumps(fig, cls=PlotlyJSONEncoder)
            logger.info(f"[DEBUG] JSON serialization successful, length: {len(visualization_json)}")

            return {
                "success": True,
                "visualization_length": len(visualization_json),
                "data_rows": len(query_results) if hasattr(query_results, "__len__") else 0,
                "partition_value": partition_value,
                "filters": filters,
                "step": "complete"
            }

        except Exception as viz_error:
            logger.error(f"[DEBUG] Visualization error: {viz_error}", exc_info=True)
            return {"error": f"Visualization creation failed: {viz_error!s}", "step": "visualization_creation"}

    except Exception as e:
        logger.error(f"[DEBUG] Debug test error: {e}", exc_info=True)
        return {"error": str(e), "step": "unknown", "error_type": type(e).__name__}


@router.post("/switch-visualization")
async def switch_visualization(
    request: SwitchVisualizationRequest,
    http_request: Request,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> dict:
    """
    Switch visualization type and metric using database-stored analysis.

    This endpoint switches between Sankey/Funnel charts and Users/Sessions metrics
    using query results stored in the database from previous execute-query calls.
    """
    try:
        username, groups = user_info
        logger.info(f"Switching visualization for user: {username} to {request.visualization_type} with {request.metric} metric (analysis_id: {request.analysis_id})")

        # Handle both new database approach and legacy session approach
        if request.analysis_id:
            # New database approach: get analysis from database
            logger.info(f"Using database approach with analysis_id: {request.analysis_id}")
            session_gen = get_session()
            db = next(session_gen)
            try:
                repository = FunnelyticsSessionRepository(db)
                analysis = repository.get_analysis(int(request.analysis_id), username)

                if not analysis:
                    raise HTTPException(
                        status_code=404,
                        detail=f"Analysis {request.analysis_id} not found. Please run a query first."
                    )

                # Verify ownership
                if analysis.user_id != username:
                    raise HTTPException(
                        status_code=403,
                        detail="Access denied. You can only view your own analyses."
                    )

                # Get data and filters from stored analysis
                query_results = analysis.query_results
                filters = analysis.filters
                # Use partition_value from request if provided, otherwise default to "Overall"
                partition_value = request.partition_value or "Overall"

            finally:
                db.close()

        else:
            # Legacy session approach: get data from session
            logger.info("Using legacy session approach (analysis_id not provided)")
            session_id = http_request.cookies.get("auth-session") or http_request.headers.get("x-session-id")
            if not session_id:
                raise HTTPException(status_code=401, detail="Session ID or analysis_id required for visualization switching")

            session = get_session_from_headers(session_id, username)

            if "funnel_results" not in session:
                raise HTTPException(
                    status_code=404,
                    detail="No cached query results found. Please run a query first."
                )

            stored_results = session["funnel_results"]
            query_results = stored_results.get("query_results", {})
            filters = stored_results.get("filters", {})
            # Use partition_value from request if provided, otherwise default to "Overall"
            partition_value = request.partition_value or "Overall"

        # Import visualization functions
        import json

        from plotly.utils import PlotlyJSONEncoder

        from app.apps.non_chat.funnelytics.visualization import (
            create_funnel_visualization,
            create_sankey_visualization,
        )

        try:
            logger.info(f"Using partition value for visualization switch: {partition_value}")

            # Debug: Log data structure for troubleshooting
            if isinstance(query_results, list) and len(query_results) > 0:
                logger.debug(f"Query results structure - type: {type(query_results)}, length: {len(query_results)}")
                logger.debug(f"First row columns: {list(query_results[0].keys()) if isinstance(query_results[0], dict) else 'Not a dict'}")

                # Validate custom metric availability
                if request.metric == "custom":
                    first_row = query_results[0] if isinstance(query_results[0], dict) else {}
                    has_custom_columns = all(col in first_row for col in ["source_custom_count", "target_custom_count", "conversion_custom_count"])

                    if not has_custom_columns:
                        logger.error(f"Custom metric requested but custom columns not found in data. Available columns: {list(first_row.keys())}")
                        raise HTTPException(
                            status_code=400,
                            detail="Custom metric data not available. To use custom metrics:\n\n"
                                   "1. Configure the 'Custom Metric' section with your SQL expression (e.g., element_at(data,'ORDER_ID'))\n"
                                   "2. Add a display label (e.g., 'Orders')\n"
                                   "3. Click 'Run Funnel' to execute a new query with custom metric tracking\n\n"
                                   "Note: You cannot switch to custom metrics on existing data - you must re-run the query."
                        )
                    logger.info("Custom metric columns verified in query results")
            else:
                logger.warning(f"Query results issue - type: {type(query_results)}, content: {str(query_results)[:200]}...")

            # Create the appropriate visualization using stored query results
            logger.info(f"Creating {request.visualization_type} visualization with {request.metric} metric")
            if request.visualization_type == "funnel":
                fig = create_funnel_visualization(
                    query_results=query_results,
                    selected_metric=request.metric,
                    filters=filters,
                    partition_value=partition_value,
                    custom_metric_label=request.custom_metric_label
                )
            else:  # Default to sankey
                fig = create_sankey_visualization(
                    query_results=query_results,
                    selected_metric=request.metric,
                    filters=filters,
                    partition_value=partition_value,
                    custom_metric_label=request.custom_metric_label
                )

            logger.info(f"Successfully created {request.visualization_type} figure, attempting JSON serialization")
            visualization_json = json.dumps(fig, cls=PlotlyJSONEncoder)
            logger.info(f"Successfully serialized visualization JSON (length: {len(visualization_json)} chars)")

            # Update analysis state (database or session depending on approach)
            if request.analysis_id:
                # Update database
                update_session_gen = get_session()
                update_db = next(update_session_gen)
                try:
                    repository = FunnelyticsSessionRepository(update_db)
                    repository.update_visualization_state(
                        analysis_id=int(request.analysis_id),
                        user_id=username,
                        visualization_type=request.visualization_type,
                        metric_type=request.metric
                    )
                finally:
                    update_db.close()
            else:
                # Update session for legacy approach
                session["funnel_results"]["current_visualization_type"] = request.visualization_type
                session["funnel_results"]["current_metric"] = request.metric
                session.modified = True

            return {
                "visualization": visualization_json,
                "visualization_type": request.visualization_type,
                "metric": request.metric,
                "success": True,
                "analysis_id": request.analysis_id  # Will be None for legacy approach
            }

        except Exception as viz_error:
            logger.error(f"Could not create {request.visualization_type} visualization: {viz_error}")
            raise HTTPException(status_code=500, detail=f"Failed to create visualization: {viz_error!s}")

    except Exception as e:
        logger.error(f"Error switching visualization: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to switch visualization: {e!s}")


class D3VisualizationRequest(BaseModel):
    """Request model for D3 visualization data."""
    analysis_id: str | None = None
    visualization_type: str = "sankey"  # "sankey" or "funnel"
    metric: str = "users"  # "users", "sessions", or "custom"
    partition_value: str | None = "Overall"
    custom_metric_label: str | None = Field(None, alias="customMetricLabel")

    model_config = {"populate_by_name": True}


@router.post("/d3-visualization")
async def get_d3_visualization(
    request: D3VisualizationRequest,
    http_request: Request,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> dict:
    """
    Get D3.js compatible visualization data.

    This endpoint returns visualization data in a format suitable for D3.js rendering,
    providing full control over hover behavior and eliminating drop-off node/link visibility issues.

    Returns:
        For Sankey: {"nodes": [...], "links": [...], "title": "...", "metricType": "..."}
        For Funnel: {"steps": [...], "title": "...", "metricType": "..."}
    """
    try:
        username, groups = user_info
        logger.info(f"Getting D3 visualization for user: {username}, type: {request.visualization_type}, metric: {request.metric}")

        # Import D3 visualization functions
        from app.apps.non_chat.funnelytics.visualization import (
            create_d3_funnel_data,
            create_d3_sankey_data,
        )

        # Get analysis from database
        if not request.analysis_id:
            raise HTTPException(
                status_code=400,
                detail="analysis_id is required for D3 visualization"
            )

        session_gen = get_session()
        db = next(session_gen)
        try:
            repository = FunnelyticsSessionRepository(db)
            analysis = repository.get_analysis(int(request.analysis_id), username)

            if not analysis:
                raise HTTPException(
                    status_code=404,
                    detail=f"Analysis {request.analysis_id} not found. Please run a query first."
                )

            # Get data and filters from stored analysis
            query_results = analysis.query_results
            filters = analysis.filters or {}
            partition_value = request.partition_value or "Overall"

        finally:
            db.close()

        if not query_results or (isinstance(query_results, list) and len(query_results) == 0):
            raise HTTPException(
                status_code=400,
                detail="No query results found. Please run a query first."
            )

        # Generate D3-compatible data
        if request.visualization_type == "funnel":
            d3_data = create_d3_funnel_data(
                query_results=query_results,
                selected_metric=request.metric,
                filters=filters,
                partition_value=partition_value,
                custom_metric_label=request.custom_metric_label,
                funnel_steps=analysis.funnel_steps  # Pass funnel steps with images
            )
        else:  # Default to sankey
            d3_data = create_d3_sankey_data(
                query_results=query_results,
                selected_metric=request.metric,
                filters=filters,
                partition_value=partition_value,
                custom_metric_label=request.custom_metric_label
            )

        logger.info(f"Successfully generated D3 {request.visualization_type} data")

        return {
            "success": True,
            "visualization_type": request.visualization_type,
            "metric": request.metric,
            "partition_value": partition_value,
            "data": d3_data
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting D3 visualization: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to get D3 visualization: {e!s}")


@router.get("/cities")
async def get_cities(
    search_term: str = "",
    country_code: str = "",
    limit: int = 100,
    db: Session = Depends(get_session),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None
) -> dict:
    """
    Get cities from cached database table with search and filtering capabilities.
    Uses in-memory caching for optimal performance.

    Args:
        search_term: Search term to filter city names
        country_code: Filter by country code (SG, MY, ID, etc.)
        limit: Maximum number of results to return

    Returns:
        Dictionary with cities array containing city information
    """
    global _cities_cache, _cities_cache_timestamp

    try:
        username, groups = user_info
        logger.info(f"Fetching cities for user: {username}, search: '{search_term}', country: '{country_code}'")

        city_repo = CityRepository(db)

        # Check if cache is empty and needs initial population
        if city_repo.is_cache_empty():
            logger.warning("City cache is empty. Please populate city data first.")
            return {
                "success": False,
                "message": "City cache is empty. Please populate city data first.",
                "cities": [],
                "total": 0
            }

        # Check in-memory cache first
        current_time = time.time()
        cache_key = f"{search_term}:{country_code}:{limit}"

        if (_cities_cache is not None and
            _cities_cache_timestamp is not None and
            current_time - _cities_cache_timestamp < CITIES_CACHE_TTL and
            cache_key in _cities_cache):

            logger.info(f"Returning cached cities data for key: {cache_key}")
            cached_result = _cities_cache[cache_key].copy()
            cached_result["cached"] = True
            return cached_result

        # Fetch from database
        cities = city_repo.get_cities_as_dict(
            country_code=country_code if country_code.strip() else None,
            search_term=search_term if search_term.strip() else None
        )

        # Apply limit
        if limit > 0:
            cities = cities[:limit]

        result = {
            "success": True,
            "cities": cities,
            "total": len(cities),
            "cached": False
        }

        # Update in-memory cache
        if _cities_cache is None:
            _cities_cache = {}

        _cities_cache[cache_key] = result
        _cities_cache_timestamp = current_time

        logger.info(f"Found {len(cities)} cities for search term '{search_term}', country: '{country_code}'")
        return result

    except Exception as e:
        logger.error(f"Error fetching cities: {e!s}")
        raise HTTPException(status_code=500, detail=f"Internal error: {e!s}")


@router.post("/regenerate-insights")
async def regenerate_insights(
    request: RegenerateInsightsRequest,
    http_request: Request,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> dict:
    """
    Regenerate insights with a new question/context using cached query results.

    This endpoint allows users to ask new questions about their funnel data
    without re-running the expensive database queries, using query results
    stored in the database or cached in session.
    """
    try:
        username, groups = user_info
        logger.info(f"Regenerating insights for user: {username} with question: {request.question} (analysis_id: {request.analysis_id})")

        cached_data = []
        funnel_steps = []
        filters = {}

        # Handle both new database approach and legacy session approach
        if request.analysis_id:
            # New database approach: get analysis from database
            logger.info(f"Using database approach for insights regeneration with analysis_id: {request.analysis_id}")
            session_gen = get_session()
            db = next(session_gen)
            try:
                repository = FunnelyticsSessionRepository(db)
                analysis = repository.get_analysis(int(request.analysis_id), username)

                if not analysis:
                    raise HTTPException(
                        status_code=404,
                        detail=f"Analysis {request.analysis_id} not found. Please run a query first."
                    )

                # Get data and configuration from stored analysis
                cached_data = analysis.query_results
                funnel_steps = analysis.funnel_steps
                filters = analysis.filters

                logger.info(f"Found database analysis: {len(cached_data) if isinstance(cached_data, list) else type(cached_data)} records, {len(funnel_steps)} funnel steps")

            finally:
                db.close()

        else:
            # Legacy session approach: get data from session
            logger.info("Using legacy session approach for insights regeneration (analysis_id not provided)")
            session_id = http_request.cookies.get("auth-session") or http_request.headers.get("x-session-id")
            if not session_id:
                raise HTTPException(status_code=401, detail="Session ID or analysis_id required for insights regeneration")

            session = get_session_from_headers(session_id, username)

            # Get stored results exactly like Flask: stored_results = session['funnel_results']
            if "funnel_results" not in session:
                raise HTTPException(
                    status_code=404,
                    detail="No cached query results found. Please run a query first."
                )

            stored_results = session["funnel_results"]
            cached_data = stored_results.get("data", [])
            funnel_steps = stored_results.get("funnel_steps", [])
            filters = stored_results.get("filters", {})

            logger.info(f"Found session data: {len(cached_data) if isinstance(cached_data, list) else type(cached_data)} records, {len(funnel_steps)} funnel steps")

        # Convert funnel_steps back to Pydantic objects for the wrapper function
        funnel_step_objects = []
        for step_dict in funnel_steps:
            funnel_step_objects.append(FunnelStep(
                id=step_dict.get("id", ""),
                sourceScope=step_dict.get("sourceScope", ""),
                sourceScopeName=step_dict.get("sourceScopeName", ""),
                sourceStateName=step_dict.get("sourceStateName", ""),
                sourceEventName=step_dict.get("sourceEventName", ""),
                sourceEventWhere=step_dict.get("sourceEventWhere"),
                targetScope=step_dict.get("targetScope", ""),
                targetScopeName=step_dict.get("targetScopeName", ""),
                targetStateName=step_dict.get("targetStateName", ""),
                targetEventName=step_dict.get("targetEventName", ""),
                targetEventWhere=step_dict.get("targetEventWhere")
            ))

        # Add comprehensive debugging for regenerate insights
        logger.info(f"Regenerate Insights - Cached data type: {type(cached_data)}")
        if isinstance(cached_data, list):
            logger.info(f"Regenerate Insights - Cached data length: {len(cached_data)}")
            if len(cached_data) > 0:
                logger.info(f"Regenerate Insights - First row keys: {list(cached_data[0].keys()) if isinstance(cached_data[0], dict) else 'Not a dict'}")
        elif isinstance(cached_data, str):
            logger.info(f"Regenerate Insights - Cached data is string, length: {len(cached_data)}, starts with: {cached_data[:100]}...")
        else:
            logger.warning(f"Regenerate Insights - Unexpected cached data type: {type(cached_data)}")

        logger.info(f"Regenerate Insights - Funnel step objects count: {len(funnel_step_objects)}")
        logger.info(f"Regenerate Insights - User question: {request.question[:200]}...")

        logger.info("Calling FunnelyticsService.generate_insights for regenerate insights")
        try:
            insights = await FunnelyticsService.generate_insights(
                cached_data,
                funnel_step_objects,
                request.question,  # Pass the user's question as the analysis prompt
                filters
            )
            logger.info(f"Generated insights length: {len(insights)} characters, contains fallback message: {'EnterpriseGPT integration is configured' in insights}")
        except Exception as insights_error:
            logger.error(f"Error in FunnelyticsService.generate_insights: {insights_error}", exc_info=True)
            # Return a meaningful error instead of failing silently
            insights = f"**Error generating insights**: {insights_error!s}\n\nPlease try again or contact support if the issue persists."

        # Store updated insights
        if request.analysis_id:
            # Update database with new insights
            update_session_gen = get_session()
            update_db = next(update_session_gen)
            try:
                repository = FunnelyticsSessionRepository(update_db)
                updated_analysis = repository.update_ai_insights(
                    analysis_id=int(request.analysis_id),
                    user_id=username,
                    ai_insights=insights
                )
                if updated_analysis:
                    logger.info(f"Updated AI insights in database for analysis {request.analysis_id}")
                else:
                    logger.warning(f"Failed to update AI insights in database for analysis {request.analysis_id}")
            finally:
                update_db.close()
        else:
            # Update session for legacy approach
            session["funnel_results"]["insights"] = insights
            session.modified = True
            logger.info("Updated AI insights in session (legacy approach)")

        logger.info("Successfully generated real AI insights for regeneration")

        return {
            "insights": insights,
            "question": request.question
        }

    except Exception as e:
        logger.error(f"Error regenerating insights: {e}", exc_info=True)
        # Fall back to AI service's fallback instead of hardcoded mock
        try:
            fallback_insights = FunnelyticsAIInsights._generate_fallback_insights(
                [], [], request.question
            )
            return {
                "insights": fallback_insights,
                "question": request.question
            }
        except Exception as fallback_error:
            logger.error(f"Fallback insights also failed: {fallback_error}")
            raise HTTPException(status_code=500, detail=f"Failed to regenerate insights: {e!s}")

@router.post("/heat-map-insights")
async def heat_map_insights(
    request: HeatMapInsightsRequest,
    http_request: Request,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> dict:
    """
    Generate concise AI insights for heat map (event traffic) results.
    """
    try:
        username, groups = user_info
        logger.info(f"Generating heat map insights for user: {username}, state: {request.state_name}")

        session_id = http_request.cookies.get("auth-session") or http_request.headers.get("x-session-id")
        if not session_id:
            raise HTTPException(status_code=401, detail="Authentication session required")

        insights = await FunnelyticsService.generate_heatmap_insights(request)
        return {"insights": insights}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating heat map insights: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to generate heat map insights")

@router.post("/filter-partition")
async def filter_partition(
    request: FilterPartitionRequest,
    http_request: Request,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> dict:
    """
    Filter visualization by partition value using database-stored analysis.

    This endpoint filters the visualization by a specific partition value
    using query results stored in the database from previous execute-query calls.
    """
    try:
        username, groups = user_info
        logger.info(f"Filtering partition for user: {username} to partition value: {request.partition_value} (analysis_id: {request.analysis_id})")

        # Handle both new database approach and legacy session approach
        if request.analysis_id:
            # New database approach: get analysis from database
            logger.info(f"Using database approach with analysis_id: {request.analysis_id}")
            session_gen = get_session()
            db = next(session_gen)
            try:
                repository = FunnelyticsSessionRepository(db)
                analysis = repository.get_analysis(int(request.analysis_id), username)

                if not analysis:
                    raise HTTPException(
                        status_code=404,
                        detail=f"Analysis {request.analysis_id} not found. Please run a query first."
                    )

                # Verify ownership
                if analysis.user_id != username:
                    raise HTTPException(
                        status_code=403,
                        detail="Access denied. You can only view your own analyses."
                    )

                # Get data and current state from stored analysis
                cached_data = analysis.query_results
                filters = analysis.filters
                current_metric = analysis.metric_type
                current_visualization_type = analysis.visualization_type

            finally:
                db.close()

        else:
            # Legacy session approach: get data from session
            logger.info("Using legacy session approach (analysis_id not provided)")
            session_id = http_request.cookies.get("auth-session") or http_request.headers.get("x-session-id")
            if not session_id:
                raise HTTPException(status_code=401, detail="Session ID or analysis_id required for partition filtering")

            session = get_session_from_headers(session_id, username)

            if "funnel_results" not in session:
                raise HTTPException(
                    status_code=404,
                    detail="No cached query results found. Please run a query first."
                )

            stored_results = session["funnel_results"]
            cached_data = stored_results.get("query_results", {})
            filters = stored_results.get("filters", {})
            current_metric = stored_results.get("current_metric", "users")
            current_visualization_type = stored_results.get("current_visualization_type", "sankey")

        logger.info(f"Found cached data: {len(cached_data) if isinstance(cached_data, list) else type(cached_data)} records")

        # Import visualization functions
        import json

        from plotly.utils import PlotlyJSONEncoder

        from app.apps.non_chat.funnelytics.visualization import (
            create_funnel_visualization,
            create_sankey_visualization,
        )

        try:
            # Create the appropriate visualization using cached query results with specified partition filter
            if current_visualization_type == "funnel":
                fig = create_funnel_visualization(
                    query_results=cached_data,
                    selected_metric=current_metric,
                    filters=filters,
                    partition_value=request.partition_value
                )
            else:  # Default to sankey
                fig = create_sankey_visualization(
                    query_results=cached_data,
                    selected_metric=current_metric,
                    filters=filters,
                    partition_value=request.partition_value
                )

            visualization_json = json.dumps(fig, cls=PlotlyJSONEncoder)

            # Update analysis state (database or session depending on approach)
            if request.analysis_id:
                # Update database
                update_session_gen = get_session()
                update_db = next(update_session_gen)
                try:
                    repository = FunnelyticsSessionRepository(update_db)
                    repository.update_visualization_state(
                        analysis_id=int(request.analysis_id),
                        user_id=username,
                        current_partition=request.partition_value
                    )
                finally:
                    update_db.close()
            else:
                # Update session for legacy approach
                session["funnel_results"]["current_partition"] = request.partition_value
                session.modified = True

            return {
                "success": True,
                "visualization": visualization_json,
                "partition_value": request.partition_value,
                "metric": current_metric,
                "visualization_type": current_visualization_type,
                "analysis_id": request.analysis_id  # Will be None for legacy approach
            }

        except Exception as viz_error:
            logger.error(f"Could not filter by partition value {request.partition_value}: {viz_error}")
            raise HTTPException(status_code=500, detail=f"Failed to filter by partition: {viz_error!s}")

    except Exception as e:
        logger.error(f"Error filtering by partition: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to filter by partition: {e!s}")

@router.get("/analysis/{analysis_id}")
async def get_analysis_by_id(
    analysis_id: int,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> dict:
    """
    Get complete analysis data by ID for resuming analysis.

    This endpoint retrieves all analysis data including query results,
    visualization state, and metadata for complete state restoration.
    """
    try:
        username, groups = user_info
        logger.info(f"Getting analysis {analysis_id} for user: {username}")

        # Get analysis from database
        session_gen = get_session()
        db = next(session_gen)
        try:
            repository = FunnelyticsSessionRepository(db)
            analysis = repository.get_analysis(analysis_id, username)

            if not analysis:
                raise HTTPException(
                    status_code=404,
                    detail=f"Analysis {analysis_id} not found."
                )

            # Verify ownership
            if analysis.user_id != username:
                raise HTTPException(
                    status_code=403,
                    detail="Access denied. You can only access your own analyses."
                )

            # Return complete analysis data for frontend restoration
            return {
                "analysis_id": str(analysis.id),
                "created_at": analysis.created_at.isoformat(),
                "updated_at": analysis.updated_at.isoformat(),
                "funnel_steps": analysis.funnel_steps,
                "filters": analysis.filters,
                "date_range": analysis.date_range,
                "query_results": analysis.query_results,
                "visualization_type": analysis.visualization_type,
                "metric_type": analysis.metric_type,
                "current_partition": analysis.current_partition,
                "ai_insights": analysis.ai_insights,  # Include AI insights from database
                "trend_line_results": analysis.trend_line_results,  # Include cached trend line results
                "success": True
            }

        finally:
            db.close()

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting analysis {analysis_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to get analysis: {e!s}")

@router.post("/interrupt-query")
async def interrupt_funnel_query(
    http_request: Request,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> dict:
    """
    Interrupt/stop an active funnel query for the current user session.

    This endpoint allows users to stop funnel generation that is taking too long,
    preventing timeouts and allowing them to retry with different parameters.
    """
    try:
        username, groups = user_info
        session_id = http_request.cookies.get("auth-session")

        if not session_id:
            raise HTTPException(status_code=401, detail="Session ID required to interrupt query")

        logger.info(f"Interrupt request received for user: {username}, session: {session_id[:8]}...")

        # Set abort signal for this session
        active_queries[session_id] = {
            "aborted": True,
            "timestamp": time.time()
        }

        logger.info(f"Query interrupt signal set for session {session_id[:8]}...")

        return {
            "success": True,
            "message": "Funnel generation has been interrupted successfully",
            "note": "The database query may continue running in the background",
            "session_id": session_id[:8] + "...",  # Partial session ID for confirmation
            "interrupted_at": time.time()
        }

    except Exception as e:
        logger.error(f"Error interrupting funnel query: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to interrupt query: {e!s}")

@router.post("/side-by-side-visualization")
async def side_by_side_visualization(
    request: SideBySideRequest,
    http_request: Request,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> dict:
    """
    Create side-by-side visualization with different partitions for comparison.

    This endpoint creates a side-by-side comparison using database-stored analysis,
    allowing users to compare different partitions with different chart types.
    """
    try:
        username, groups = user_info
        logger.info(f"Creating side-by-side visualization for user: {username} (analysis_id: {request.analysis_id})")
        logger.info(f"Request: left={request.left_partition}, right={request.right_partition}, metric={request.metric}")

        # Handle both new database approach and legacy session approach
        if request.analysis_id:
            # New database approach: get analysis from database
            logger.info(f"Using database approach with analysis_id: {request.analysis_id}")
            session_gen = get_session()
            db = next(session_gen)
            try:
                repository = FunnelyticsSessionRepository(db)
                analysis = repository.get_analysis(int(request.analysis_id), username)

                if not analysis:
                    raise HTTPException(
                        status_code=404,
                        detail=f"Analysis {request.analysis_id} not found. Please run a query first."
                    )

                # Verify ownership
                if analysis.user_id != username:
                    raise HTTPException(
                        status_code=403,
                        detail="Access denied. You can only view your own analyses."
                    )

                # Get data and filters from stored analysis
                cached_data = analysis.query_results
                filters = analysis.filters

            finally:
                db.close()

        else:
            # Legacy session approach: get data from session
            logger.info("Using legacy session approach (analysis_id not provided)")
            session_id = http_request.cookies.get("auth-session") or http_request.headers.get("x-session-id")
            if not session_id:
                raise HTTPException(status_code=401, detail="Session ID or analysis_id required for side-by-side visualization")

            session = get_session_from_headers(session_id, username)

            if "funnel_results" not in session:
                raise HTTPException(
                    status_code=404,
                    detail="No cached query results found. Please run a query first."
                )

            stored_results = session["funnel_results"]
            cached_data = stored_results.get("query_results", {})
            filters = stored_results.get("filters", {})

        if not cached_data:
            raise HTTPException(
                status_code=404,
                detail="No query results available for side-by-side visualization"
            )

        logger.info(f"Found cached data: {len(cached_data) if isinstance(cached_data, list) else type(cached_data)} records")

        # Import visualization function
        import json

        from plotly.utils import PlotlyJSONEncoder

        from app.apps.non_chat.funnelytics.visualization import (
            create_side_by_side_visualization,
        )

        try:
            # Debug: Log data structure for troubleshooting
            if isinstance(cached_data, list) and len(cached_data) > 0:
                logger.debug(f"Side-by-side data structure - length: {len(cached_data)}")
                logger.debug(f"First row columns: {list(cached_data[0].keys()) if isinstance(cached_data[0], dict) else 'Not a dict'}")

                # Validate custom metric availability
                if request.metric == "custom":
                    first_row = cached_data[0] if isinstance(cached_data[0], dict) else {}
                    has_custom_columns = all(col in first_row for col in ["source_custom_count", "target_custom_count", "conversion_custom_count"])

                    if not has_custom_columns:
                        logger.error(f"Custom metric requested but custom columns not found in data. Available columns: {list(first_row.keys())}")
                        raise HTTPException(
                            status_code=400,
                            detail="Custom metric data not available. To use custom metrics:\n\n"
                                   "1. Configure the 'Custom Metric' section with your SQL expression (e.g., element_at(data,'ORDER_ID'))\n"
                                   "2. Add a display label (e.g., 'Orders')\n"
                                   "3. Click 'Run Funnel' to execute a new query with custom metric tracking\n\n"
                                   "Note: You cannot switch to custom metrics on existing data - you must re-run the query."
                        )
                    logger.info("Custom metric columns verified for side-by-side visualization")
            else:
                logger.warning(f"Side-by-side data issue - type: {type(cached_data)}, content: {str(cached_data)[:200]}...")

            # Create side-by-side visualization
            logger.info(f"Creating side-by-side visualization: {request.chart_types}")
            fig = create_side_by_side_visualization(
                    query_results=cached_data,
                selected_metric=request.metric,
                    filters=filters,
                left_partition=request.left_partition,
                right_partition=request.right_partition,
                chart_types=request.chart_types,
                custom_metric_label=request.custom_metric_label
            )

            logger.info("Successfully created side-by-side figure, attempting JSON serialization")
            visualization_json = json.dumps(fig, cls=PlotlyJSONEncoder)
            logger.info(f"Successfully serialized side-by-side JSON (length: {len(visualization_json)} chars)")

            # Update analysis state (database or session depending on approach)
            if request.analysis_id:
                # Update database
                update_session_gen = get_session()
                update_db = next(update_session_gen)
                try:
                    repository = FunnelyticsSessionRepository(update_db)
                    repository.update_visualization_state(
                        analysis_id=int(request.analysis_id),
                        user_id=username,
                        visualization_type="side_by_side",
                        metric_type=request.metric
                    )
                finally:
                    update_db.close()
            else:
                # Update session for legacy approach
                session["funnel_results"]["current_visualization_type"] = "side_by_side"
                session["funnel_results"]["current_metric"] = request.metric
                session.modified = True

            return {
                "visualization": visualization_json,
                "visualization_type": "side_by_side",
                "metric": request.metric,
                "left_partition": request.left_partition,
                "right_partition": request.right_partition,
                "chart_types": request.chart_types,
                "success": True,
                "analysis_id": request.analysis_id  # Will be None for legacy approach
            }

        except Exception as viz_error:
            logger.error(f"Could not create side-by-side visualization: {viz_error}")
            raise HTTPException(status_code=500, detail=f"Failed to create side-by-side visualization: {viz_error!s}")

    except Exception as e:
        logger.error(f"Error in side-by-side visualization: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Side-by-side visualization failed: {e!s}")

@router.post("/update-query-name")
async def update_query_name(
    request: UpdateQueryNameRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> dict:
    """
    Update the name of a saved query.

    This endpoint allows users to rename their saved analyses for better organization.
    """
    try:
        username, groups = user_info
        logger.info(f"Updating query name for user: {username}, analysis_id: {request.analysis_id}, new name: {request.query_name}")

        # Update query name in database
        session_gen = get_session()
        db = next(session_gen)
        try:
            repository = FunnelyticsSessionRepository(db)
            updated_analysis = repository.update_query_name(
                analysis_id=int(request.analysis_id),
                user_id=username,
                query_name=request.query_name
            )

            if not updated_analysis:
                raise HTTPException(
                    status_code=404,
                    detail=f"Analysis {request.analysis_id} not found or access denied."
                )

            logger.info(f"Successfully updated query name for analysis {request.analysis_id}")
            return {
                "success": True,
                "analysis_id": request.analysis_id,
                "query_name": updated_analysis.query_name
            }

        finally:
            db.close()

    except Exception as e:
        logger.error(f"Error updating query name: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to update query name: {e!s}")

@router.post("/update-description")
async def update_description(
    request: UpdateDescriptionRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> dict:
    """
    Update the description of a saved query.

    This endpoint allows users to update the description of their saved analyses.
    """
    try:
        username, groups = user_info
        logger.info(f"Updating description for user: {username}, analysis_id: {request.analysis_id}")

        # Update description in database
        session_gen = get_session()
        db = next(session_gen)
        try:
            repository = FunnelyticsSessionRepository(db)
            updated_analysis = repository.update_description(
                analysis_id=int(request.analysis_id),
                user_id=username,
                description=request.description
            )

            if not updated_analysis:
                raise HTTPException(
                    status_code=404,
                    detail=f"Analysis {request.analysis_id} not found or access denied."
                )

            logger.info(f"Successfully updated description for analysis {request.analysis_id}")
            return {
                "success": True,
                "analysis_id": request.analysis_id,
                "description": updated_analysis.description
            }

        finally:
            db.close()

    except Exception as e:
        logger.error(f"Error updating description: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to update description: {e!s}")


class ConfirmPublishedChangesRequest(BaseModel):
    original_analysis_id: int
    new_analysis_id: int


@router.post("/confirm-published-changes")
async def confirm_published_changes(
    request: ConfirmPublishedChangesRequest,
    http_request: Request,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    x_frontend_context: Annotated[str | None, Header()] = None,
) -> dict:
    """
    Overwrite a published funnel's data with results from a freshly re-run analysis.

    The caller must own both analyses. Copies funnel_steps, filters, date_range,
    query_results, ai_insights, and metric_type from the new session into the original
    session so that the existing shared URL reflects the updated results.
    """
    try:
        username, groups = user_info
        logger.info(
            f"Confirming published changes for user: {username}, "
            f"original_analysis_id: {request.original_analysis_id}, "
            f"new_analysis_id: {request.new_analysis_id}"
        )

        session_gen = get_session()
        db = next(session_gen)
        try:
            repository = FunnelyticsSessionRepository(db)

            # Fetch new analysis (must be owned by caller)
            new_analysis = repository.get_analysis(
                analysis_id=request.new_analysis_id,
                user_id=username
            )
            if not new_analysis:
                raise HTTPException(
                    status_code=404,
                    detail="New analysis not found or access denied."
                )

            # Copy results into the original published analysis (must also be owned by caller)
            updated = repository.update_analysis_results(
                analysis_id=request.original_analysis_id,
                user_id=username,
                funnel_steps=new_analysis.funnel_steps,
                filters=new_analysis.filters,
                date_range=new_analysis.date_range,
                query_results=new_analysis.query_results,
                ai_insights=new_analysis.ai_insights,
                metric_type=new_analysis.metric_type or "users",
                trend_line_results=new_analysis.trend_line_results,
                label_overrides=new_analysis.label_overrides,
            )
            if not updated:
                raise HTTPException(
                    status_code=403,
                    detail="Original analysis not found or you do not have permission to edit it."
                )

            # Fetch the existing share token so we can return the published URL
            shared_record = (
                db.query(FunnelyticsSharedAnalysis)
                .filter(FunnelyticsSharedAnalysis.analysis_id == request.original_analysis_id)
                .filter(FunnelyticsSharedAnalysis.expires_at.is_(None))
                .first()
            )
            share_url = None
            if shared_record:
                base_url, path_prefix = get_frontend_url_for_context(x_frontend_context)
                share_url = f"{base_url}{path_prefix}/funnelytics/shared/{shared_record.share_token}"

            logger.info(
                f"Successfully confirmed published changes: "
                f"original={request.original_analysis_id}, new={request.new_analysis_id}"
            )
            return {
                "success": True,
                "original_analysis_id": request.original_analysis_id,
                "share_url": share_url,
            }

        finally:
            db.close()

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error confirming published changes: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to confirm published changes: {e!s}")


@router.post("/update-label-overrides")
async def update_label_overrides(
    request: UpdateLabelOverridesRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> dict:
    """
    Update label overrides for an analysis (for renaming nodes/steps in D3 visualization).

    This stores the label overrides in the database so they persist when shared.
    """
    try:
        username, groups = user_info
        logger.info(f"Updating label overrides for user: {username}, analysis_id: {request.analysis_id}")

        # Update label overrides in database
        session_gen = get_session()
        db = next(session_gen)
        try:
            # Get the analysis and check ownership
            analysis = db.query(FunnelyticsSession).filter(
                FunnelyticsSession.id == int(request.analysis_id),
                FunnelyticsSession.user_id == username
            ).first()

            if not analysis:
                raise HTTPException(
                    status_code=404,
                    detail=f"Analysis {request.analysis_id} not found or access denied."
                )

            # Update label overrides
            analysis.label_overrides = request.label_overrides
            analysis.updated_at = datetime.utcnow()  # noqa: DTZ003
            db.commit()

            logger.info(f"Successfully updated label overrides for analysis {request.analysis_id}")
            return {
                "success": True,
                "analysis_id": request.analysis_id,
                "label_overrides": analysis.label_overrides
            }

        finally:
            db.close()

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating label overrides: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to update label overrides: {e!s}")


@router.post("/delete-query")
async def delete_query(
    request: DeleteQueryRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> dict:
    """
    Delete a saved query.

    This endpoint allows users to delete their saved analyses.
    """
    try:
        username, groups = user_info
        logger.info(f"Deleting query for user: {username}, analysis_id: {request.analysis_id}")

        # Delete analysis from database
        session_gen = get_session()
        db = next(session_gen)
        try:
            repository = FunnelyticsSessionRepository(db)
            deleted = repository.delete_analysis(
                analysis_id=int(request.analysis_id),
                user_id=username
            )

            if not deleted:
                raise HTTPException(
                    status_code=404,
                    detail=f"Analysis {request.analysis_id} not found or access denied."
                )

            logger.info(f"Successfully deleted analysis {request.analysis_id}")
            return {
                "success": True,
                "analysis_id": request.analysis_id,
                "message": "Query deleted successfully"
            }

        finally:
            db.close()

    except Exception as e:
        logger.error(f"Error deleting query: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to delete query: {e!s}")

@router.get("/user-query-history")
async def get_user_query_history(
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> dict:
    """
    Get query history for the current user from the database.

    This endpoint retrieves all saved Funnelytics analyses for the authenticated user,
    enabling query history to be shared across different environments and sessions.
    Includes is_shared status for each analysis to avoid N+1 queries.
    """
    try:
        username, groups = user_info
        logger.info(f"Fetching query history for user: {username}")

        # Get user's analyses from database
        session_gen = get_session()
        db = next(session_gen)
        try:
            repository = FunnelyticsSessionRepository(db)

            # Get all analyses for the user, ordered by creation date (most recent first)
            analyses = (
                db.query(FunnelyticsSession)
                .filter(FunnelyticsSession.user_id == username)
                .order_by(FunnelyticsSession.created_at.desc())
                .limit(50)  # Limit to last 50 analyses for performance
                .all()
            )

            # Get shared status for all analyses in one query
            analysis_ids = [a.id for a in analyses]
            shared_analysis_ids = set()
            if analysis_ids:
                # Get all shared analyses for these IDs
                shared_records = db.query(FunnelyticsSharedAnalysis.analysis_id).filter(
                    FunnelyticsSharedAnalysis.analysis_id.in_(analysis_ids),
                    FunnelyticsSharedAnalysis.expires_at.is_(None)  # Only published (non-expiring) shares
                ).all()
                shared_analysis_ids = {r.analysis_id for r in shared_records}

            # Convert database records to API format
            analyses_data = []
            for analysis in analyses:
                analyses_data.append({
                    "analysis_id": str(analysis.id),
                    "query_name": analysis.query_name,
                    "created_at": analysis.created_at.isoformat(),
                    "updated_at": analysis.updated_at.isoformat(),
                    "last_accessed_at": analysis.last_accessed_at.isoformat(),
                    "funnel_steps": analysis.funnel_steps,
                    "filters": analysis.filters,
                    "date_range": analysis.date_range,
                    "visualization_type": analysis.visualization_type,
                    "metric_type": analysis.metric_type,
                    "current_partition": analysis.current_partition,
                    "has_ai_insights": bool(analysis.ai_insights),
                    "query_executed_at": analysis.query_executed_at.isoformat(),
                    "is_shared": analysis.id in shared_analysis_ids
                })

            logger.info(f"Successfully retrieved {len(analyses_data)} analyses for user {username}")
            return {
                "success": True,
                "analyses": analyses_data,
                "total_count": len(analyses_data)
            }

        finally:
            db.close()

    except Exception as e:
        logger.error(f"Error fetching query history: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to fetch query history: {e!s}")

@router.post("/check-shared-status")
async def check_shared_status(
    request: CheckSharedStatusRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> dict:
    """Check if an analysis has been shared."""
    try:
        username, groups = user_info
        logger.info(f"Checking shared status for analysis {request.analysis_id} by user: {username}")

        session_gen = get_session()
        db = next(session_gen)
        try:
            repository = FunnelyticsSessionRepository(db)
            is_shared = repository.is_analysis_shared(
                analysis_id=int(request.analysis_id),
                user_id=username
            )

            return {
                "success": True,
                "is_shared": is_shared,
                "analysis_id": request.analysis_id
            }

        finally:
            db.close()

    except Exception as e:
        logger.error(f"Error checking shared status: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to check shared status: {e!s}")

@router.post("/clear-query-history")
async def clear_query_history(
    request: ClearHistoryRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> dict:
    """
    Clear query history for the current user.

    Args:
        include_shared: If True, delete all analyses including shared ones.
                       If False, only delete non-shared analyses.
    """
    try:
        username, groups = user_info
        include_shared_str = "including shared" if request.include_shared else "excluding shared"
        logger.info(f"Clearing query history for user: {username} ({include_shared_str})")

        # Clear analyses for user from database
        session_gen = get_session()
        db = next(session_gen)
        try:
            repository = FunnelyticsSessionRepository(db)
            deleted_count = repository.clear_user_analyses(
                user_id=username,
                include_shared=request.include_shared
            )

            logger.info(f"Successfully cleared {deleted_count} analyses for user {username} ({include_shared_str})")
            return {
                "success": True,
                "deleted_count": deleted_count,
                "message": f"Cleared {deleted_count} queries from history"
            }

        finally:
            db.close()

    except Exception as e:
        logger.error(f"Error clearing query history: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to clear query history: {e!s}")

@router.get("/unfold-events", response_model=UnfoldEventSearchResponse)
async def search_unfold_events(
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    search_term: str | None = None,
    channel: str | None = None,
    limit: int = 50,
    app_type: str | None = None,
    state: str | None = None
) -> UnfoldEventSearchResponse:
    """
    Proxy endpoint to search events from unfold-be API.

    This endpoint proxies requests to the unfold-be service to avoid CORS issues
    and handle authentication on the backend. Returns events from all app types
    (dax, pax, mex) for the specified search term.
    """
    try:
        username, groups = user_info
        logger.info(f"Unfold events search for user: {username}, search_term: {search_term}")

        # Construct the unfold-be API URL from configuration
        base_url = app_config.scribe_endpoint

        # Build query parameters
        params = {
            "limit": limit
        }

        # Add optional parameters
        if search_term:
            params["searchTerm"] = search_term

        if channel:
            params["channel"] = channel

        if app_type:
            params["appType"] = app_type

        if state:
            params["state"] = state

        # Make the API call with proper authentication
        headers = {
            "accept": "application/json",
            "Authorization": f"App {app_config.scribe_app_token}",
            "User-Agent": "analytics-portal"
        }

        timeout = httpx.Timeout(30.0, connect=10.0)  # 30s total, 10s connect timeout

        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(
                f"{base_url}/unfoldbe/v2/events",
                params=params,
                headers=headers
            )

            if response.status_code == 200:
                data = response.json()
                logger.info(f"Successfully fetched {len(data.get('events', []))} events for search: {search_term}")

                return UnfoldEventSearchResponse(
                    events=data.get("events", []),
                    total_count=data.get("totalCount")
                )
            logger.error(f"Unfold-be API error: {response.status_code} - {response.text}")
            return UnfoldEventSearchResponse(
                events=[],
                error=f"API error: {response.status_code} - {response.text}"
            )

    except httpx.TimeoutException:
        logger.error(f"Timeout when calling unfold-be API for search: {search_term}")
        return UnfoldEventSearchResponse(
            events=[],
            error="Request timeout - please try again with a more specific search term"
        )
    except Exception as e:
        logger.error(f"Error fetching unfold events: {e}", exc_info=True)
        return UnfoldEventSearchResponse(
            events=[],
            error=f"Failed to fetch events: {e!s}"
        )

@router.get("/unfold-screens", response_model=UnfoldScreensResponse)
async def search_unfold_screens(
    search_term: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    app_type: str = "pax",
    limit: int = 50
) -> UnfoldScreensResponse:
    """
    Proxy endpoint to search states from unfold-be API.

    This endpoint proxies requests to the unfold-be service states endpoint
    to get available app states for the specified app type.
    """
    try:
        username, groups = user_info
        logger.info(f"Unfold states search for user: {username}, search_term: {search_term}, app_type: {app_type}")

        # Construct the unfold-be API URL for states from configuration
        base_url = app_config.scribe_endpoint

        # Build query parameters for states API
        params = {
            "appType": app_type,
            "searchTerm": search_term,
            "limit": limit
        }

        # Make the API call with proper authentication
        headers = {
            "accept": "application/json",
            "Authorization": f"App {app_config.scribe_app_token}",
            "User-Agent": "analytics-portal"
        }

        timeout = httpx.Timeout(30.0, connect=10.0)  # 30s total, 10s connect timeout

        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(
                f"{base_url}/unfoldbe/v2/states",
                params=params,
                headers=headers
            )

            if response.status_code == 200:
                data = response.json()
                logger.info(f"Successfully fetched {len(data.get('states', []))} states for search: {search_term}")

                # Map the v2/states API response to our expected format, ensuring stateKey is included
                states = data.get("states", [])

                # Ensure each state has the required fields including stateKey
                for state in states:
                    if "stateKey" not in state and "stateName" in state:
                        # Construct stateKey if missing (fallback)
                        app_type = state.get("appType", "pax")
                        channel = state.get("channel", "")
                        state_name = state.get("stateName", "")
                        state["stateKey"] = f"{channel}:{app_type}:{state_name}"

                return UnfoldScreensResponse(
                    states=states,
                    total_count=data.get("totalCount")
                )
            logger.error(f"Unfold-be states API error: {response.status_code} - {response.text}")
            return UnfoldScreensResponse(
                states=[],
                error=f"API error: {response.status_code} - {response.text}"
            )

    except httpx.TimeoutException:
        logger.error(f"Timeout when calling unfold-be states API for search: {search_term}")
        return UnfoldScreensResponse(
            states=[],
            error="Request timeout - please try again with a more specific search term"
        )
    except Exception as e:
        logger.error(f"Error fetching unfold states: {e}", exc_info=True)
        return UnfoldScreensResponse(
            states=[],
            error=f"Failed to fetch states: {e!s}"
        )


@router.get("/state-details/{state_key}", response_model=StateDetailsResponse)
async def get_state_details(
    state_key: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> StateDetailsResponse:
    """
    Fetch state details including images from unfold-be API.

    Args:
        state_key: The state key in format like 'mobile:pax:AB_AIRPORT_PU_CVP'

    Returns:
        StateDetailsResponse with state details and image URLs
    """
    try:
        username, groups = user_info
        logger.info(f"Fetching state details for user: {username}, state_key: {state_key}")

        # Construct the unfold-be API URL for state details
        base_url = app_config.scribe_endpoint

        # Make the API call with proper authentication
        headers = {
            "accept": "application/json",
            "Authorization": f"App {app_config.scribe_app_token}",
            "User-Agent": "analytics-portal"
        }

        timeout = httpx.Timeout(30.0, connect=10.0)  # 30s total, 10s connect timeout

        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(
                f"{base_url}/unfoldbe/v2/states/{state_key}/details",
                headers=headers
            )

            if response.status_code == 200:
                data = response.json()
                logger.info(f"Successfully fetched state details for: {state_key}")

                return StateDetailsResponse(
                    state=data.get("state")
                )
            logger.error(f"Unfold-be state details API error: {response.status_code} - {response.text}")
            return StateDetailsResponse(
                state=None,
                error=f"API error: {response.status_code} - {response.text}"
            )

    except httpx.TimeoutException:
        logger.error(f"Timeout when calling unfold-be state details API for: {state_key}")
        return StateDetailsResponse(
            state=None,
            error="Request timeout - please try again"
        )
    except Exception as e:
        logger.error(f"Error fetching state details: {e}", exc_info=True)
        return StateDetailsResponse(
            state=None,
            error=f"Failed to fetch state details: {e!s}"
        )


@router.get("/shared/state-details/{state_key}", response_model=StateDetailsResponse)
async def get_shared_state_details(
    state_key: str
) -> StateDetailsResponse:
    """
    Public endpoint to fetch state details for shared analyses (no authentication required).

    This endpoint is used by the shared analysis page to fetch state images for funnel steps
    without requiring user authentication.

    Args:
        state_key: The state key in format like 'mobile:pax:AB_AIRPORT_PU_CVP'

    Returns:
        StateDetailsResponse with state details and image URLs
    """
    try:
        logger.info(f"Fetching state details for shared analysis, state_key: {state_key}")

        # Construct the unfold-be API URL for state details
        base_url = app_config.scribe_endpoint

        # Make the API call with proper authentication
        headers = {
            "accept": "application/json",
            "Authorization": f"App {app_config.scribe_app_token}",
            "User-Agent": "analytics-portal"
        }

        timeout = httpx.Timeout(30.0, connect=10.0)  # 30s total, 10s connect timeout

        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(
                f"{base_url}/unfoldbe/v2/states/{state_key}/details",
                headers=headers
            )

            if response.status_code == 200:
                data = response.json()
                logger.info(f"Successfully fetched state details for shared analysis: {state_key}")

                return StateDetailsResponse(
                    state=data.get("state")
                )
            logger.error(f"Unfold-be state details API error for shared analysis: {response.status_code} - {response.text}")
            return StateDetailsResponse(
                state=None,
                error=f"API error: {response.status_code} - {response.text}"
            )

    except Exception as e:
        logger.error(f"Error fetching state details for shared analysis: {e}", exc_info=True)
        return StateDetailsResponse(
            state=None,
            error=f"Failed to fetch state details: {e!s}"
        )


@router.post("/share-analysis")
async def share_analysis(
    request: ShareAnalysisRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    x_frontend_context: Annotated[str | None, Header()] = None
) -> dict:
    """Publish a funnel analysis to make it discoverable by all users (permanent, public link)."""
    try:
        username, groups = user_info
        logger.info(f"Publish analysis request from user: {username} for analysis: {request.analysis_id} via frontend: {x_frontend_context}")

        session_gen = get_session()
        db_session = next(session_gen)
        try:
            shared_repo = FunnelyticsSharedRepository(db_session)

            # Get the analysis to check ownership and provide better error messages
            analysis = db_session.query(FunnelyticsSession).filter(
                FunnelyticsSession.id == int(request.analysis_id)
            ).first()

            if not analysis:
                logger.warning(f"Analysis {request.analysis_id} not found in database")
                raise HTTPException(
                    status_code=404,
                    detail="Analysis not found"
                )

            # Log ownership info for debugging
            logger.info(f"Analysis {request.analysis_id} owner: '{analysis.user_id}', requesting user: '{username}'")

            # Check ownership - allow if:
            # 1. User matches the analysis owner
            # 2. In development mode, if user is 'anonymous', treat them as the owner
            is_owner = analysis.user_id == username
            is_dev_anonymous = username == "anonymous"  # Development mode fallback

            if not is_owner and not is_dev_anonymous:
                logger.warning(f"User '{username}' does not have permission to publish analysis {request.analysis_id} (owner: '{analysis.user_id}')")
                raise HTTPException(
                    status_code=403,
                    detail=f"You don't have permission to publish this analysis. It belongs to user: {analysis.user_id}"
                )

            # Use the actual owner's user_id for the shared_by field (not 'anonymous')
            sharing_user_id = analysis.user_id if is_dev_anonymous else username
            logger.info(f"Publishing analysis {request.analysis_id} by user: {sharing_user_id}")

            # Create the published analysis (no expiration, always public)
            shared_analysis = shared_repo.create_shared_analysis(
                analysis_id=int(request.analysis_id),
                shared_by_user_id=sharing_user_id,  # Use the actual owner, not 'anonymous'
                expires_in_hours=None,  # Published funnels never expire
                allow_public_access=True  # Always public
            )

            # Generate the shareable URL based on frontend context
            base_url, path_prefix = get_frontend_url_for_context(x_frontend_context)
            share_url = f"{base_url}{path_prefix}/funnelytics/shared/{shared_analysis.share_token}"

            logger.info(f"Generated share URL: {share_url} for frontend context: {x_frontend_context}")

            return {
                "success": True,
                "share_token": shared_analysis.share_token,
                "share_url": share_url,
                "expires_at": shared_analysis.expires_at.isoformat() if shared_analysis.expires_at else None,
                "created_at": shared_analysis.created_at.isoformat()
            }
        finally:
            # Properly trigger the cleanup logic from get_session()
            try:
                next(session_gen)
            except StopIteration:
                pass

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error publishing analysis: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to publish analysis: {e!s}")


@router.get("/shared/{share_token}")
async def get_shared_analysis(
    share_token: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> dict:
    """Get a shared analysis by its token (requires authentication)."""
    username, _ = user_info

    try:
        logger.info(f"Accessing shared analysis with token: {share_token} by user: {username}")

        session_gen = get_session()
        db_session = next(session_gen)
        try:
            shared_repo = FunnelyticsSharedRepository(db_session)

            # Get the shared analysis with full details
            result = shared_repo.get_shared_analysis_with_details(share_token)

            if not result:
                raise HTTPException(status_code=404, detail="Shared analysis not found")

            shared_analysis, analysis = result

            # Debug logging for trend_line_results
            logger.info(f"📈 Shared Analysis ID {analysis.id}:")
            logger.info(f"📈 Has trend_line_results attr: {hasattr(analysis, 'trend_line_results')}")
            if hasattr(analysis, "trend_line_results"):
                trend_data = analysis.trend_line_results
                logger.info(f"📈 trend_line_results value: {trend_data}")
                logger.info(f"📈 trend_line_results type: {type(trend_data)}")
                # Ensure it's a dict/list, not a string
                if isinstance(trend_data, str):
                    try:
                        import json
                        trend_data = json.loads(trend_data)
                        logger.info("📈 Parsed string trend_line_results to dict/list")
                    except:
                        logger.error("📈 Failed to parse trend_line_results string")
                        trend_data = None
            else:
                trend_data = None

            # Check if expired
            if shared_analysis.is_expired():
                raise HTTPException(status_code=410, detail="Shared analysis has expired")

            # Check if public access is allowed
            if not shared_analysis.allow_public_access:
                raise HTTPException(status_code=403, detail="This analysis is not publicly accessible")

            # Record viewer and increment access count
            shared_repo.record_viewer(
                share_token=share_token,
                viewer_user_id=username,
                tile_id="funnelytics"
            )

            # Get viewer information
            from app.storage.share_view_events_repository import (
                ShareViewEventsRepository,
            )
            view_events_repo = ShareViewEventsRepository(db_session)
            viewer_count = view_events_repo.get_unique_viewer_count(share_token)
            recent_viewers = view_events_repo.get_recent_viewers(share_token, limit=3)
            viewer_summary = shared_repo.get_viewer_summary(share_token, include_prefix=False)

            # Return the analysis data
            return {
                "success": True,
                "analysis": {
                    "id": analysis.id,
                    "query_name": analysis.query_name,
                    "description": analysis.description,
                    "funnel_steps": analysis.funnel_steps,
                    "filters": analysis.filters,
                    "date_range": analysis.date_range,
                    "query_results": analysis.query_results,
                    "visualization_type": analysis.visualization_type,
                    "metric_type": analysis.metric_type,
                    "current_partition": analysis.current_partition,
                    "ai_insights": analysis.ai_insights,
                    "trend_line_results": trend_data,
                    "created_at": analysis.created_at.isoformat(),
                    "query_executed_at": analysis.query_executed_at.isoformat(),
                    "is_certified": analysis.is_certified if hasattr(analysis, "is_certified") else False,
                    "certified_at": analysis.certified_at.isoformat() if hasattr(analysis, "certified_at") and analysis.certified_at else None,
                    "certified_by": analysis.certified_by if hasattr(analysis, "certified_by") else None,
                    "pm_pic": analysis.pm_pic if hasattr(analysis, "pm_pic") else None,
                    "design_pic": analysis.design_pic if hasattr(analysis, "design_pic") else None,
                    "pa_pic": analysis.pa_pic if hasattr(analysis, "pa_pic") else None,
                    "label_overrides": analysis.label_overrides if hasattr(analysis, "label_overrides") else None
                },
                "shared_info": {
                    "shared_by": shared_analysis.shared_by_user_id,
                    "shared_at": shared_analysis.created_at.isoformat(),
                    "expires_at": shared_analysis.expires_at.isoformat() if shared_analysis.expires_at else None,
                    "access_count": shared_analysis.access_count,
                    "viewer_count": viewer_count,
                    "recent_viewers": recent_viewers,
                    "viewer_summary": viewer_summary
                }
            }
        finally:
            # Properly trigger the cleanup logic from get_session()
            try:
                next(session_gen)
            except StopIteration:
                pass

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting shared analysis: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to get shared analysis: {e!s}")


@router.post("/shared/chat")
async def chat_shared_analysis(
    request: SharedChatRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> dict:
    """
    Lightweight chat endpoint for published funnels.

    Uses the stored query results and funnel steps to ground replies. Memory is
    provided by the caller via the `messages` array (most recent turns first).
    """
    username, _ = user_info

    if not request.messages:
        raise HTTPException(status_code=400, detail="messages cannot be empty")

    session_gen = get_session()
    db_session = next(session_gen)
    try:
        shared_repo = FunnelyticsSharedRepository(db_session)
        result = shared_repo.get_shared_analysis_with_details(request.share_token)

        if not result:
            raise HTTPException(status_code=404, detail="Shared analysis not found")

        shared_analysis, analysis = result

        if shared_analysis.is_expired():
            raise HTTPException(status_code=410, detail="Shared analysis has expired")

        if not shared_analysis.allow_public_access:
            raise HTTPException(status_code=403, detail="This analysis is not publicly accessible")

        # Record viewer and increment counters for observability
        shared_repo.record_viewer(
            share_token=request.share_token,
            viewer_user_id=username,
            tile_id="funnelytics"
        )

        # Generate chat response using the stored context
        answer = await FunnelyticsAIInsights.chat_with_analysis(
            conversation=[msg.model_dump() for msg in request.messages],
            query_results=analysis.query_results or [],
            funnel_steps=analysis.funnel_steps or [],
            filters=analysis.filters or {}
        )

        return {"answer": answer}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error handling shared chat: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to process chat request")
    finally:
        try:
            next(session_gen)
        except StopIteration:
            pass


@router.post("/shared/rerun")
async def rerun_shared_analysis(
    request: RerunSharedAnalysisRequest,
    http_request: Request,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> dict:
    """
    Re-run a shared analysis with a different date range.

    This endpoint reuses all original analysis parameters (funnel steps, filters,
    partition, metric) but allows overriding the date range. It provides the full
    experience like /execute-query including:
    - Query execution via MCP Hubble
    - Result formatting
    - AI insights generation
    - Visualization generation
    - Partition values extraction

    Date range is unrestricted for most tables. For high-volume tables (grab_x.track_events_v2,
    x_moveit.track_events_v2) the range is capped at 28 days. Results are temporary and not saved to database.
    """
    start_time = time.time()

    try:
        username, _ = user_info
        logger.info(f"Re-running shared analysis with token: {request.share_token} by user: {username}")

        # Validate date format and range
        try:
            start_date_obj = datetime.strptime(request.start_date, "%Y-%m-%d")
            end_date_obj = datetime.strptime(request.end_date, "%Y-%m-%d")
        except ValueError as e:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid date format. Expected YYYY-MM-DD. Error: {e!s}"
            )

        # Validate start date is not after end date (same date is allowed for single-day analysis)
        if start_date_obj > end_date_obj:
            raise HTTPException(
                status_code=400,
                detail="Start date cannot be after end date"
            )

        date_diff = (end_date_obj - start_date_obj).days

        # Get the original shared analysis
        session_gen = get_session()
        db_session = next(session_gen)
        try:
            shared_repo = FunnelyticsSharedRepository(db_session)
            result = shared_repo.get_shared_analysis_with_details(request.share_token)

            if not result:
                raise HTTPException(status_code=404, detail="Shared analysis not found")

            shared_analysis, analysis = result

            # Check if expired
            if shared_analysis.is_expired():
                raise HTTPException(status_code=410, detail="Shared analysis has expired")

            # Check if public access is allowed
            if not shared_analysis.allow_public_access:
                raise HTTPException(status_code=403, detail="This analysis is not publicly accessible")

            # Validate date range: hard cap of 28 days only for high-volume tables
            LONG_RANGE_RESTRICTED_TABLES = {"grab_x.track_events_v2", "x_moveit.track_events_v2"}
            table_name = (analysis.filters or {}).get("table_config", {}).get("table_name", "")
            if date_diff > 28 and table_name in LONG_RANGE_RESTRICTED_TABLES:
                raise HTTPException(
                    status_code=400,
                    detail=f"Date range cannot exceed 28 days for table {table_name}. Current range: {date_diff} days"
                )

            # Record viewer access
            shared_repo.record_viewer(
                share_token=request.share_token,
                viewer_user_id=username,
                tile_id="funnelytics"
            )

            # Extract original analysis parameters BEFORE closing session
            original_filters = analysis.filters.copy()
            funnel_steps = analysis.funnel_steps
            # Get partition TYPE from filters (new approach) or fallback for backward compatibility
            partition = original_filters.get("partition_type") or "country"
            metric_type = analysis.metric_type or "users"
            custom_metric_expression = original_filters.get("custom_metric_expression")
            custom_metric_label = original_filters.get("custom_metric_label")

        finally:
            # Cleanup database session
            try:
                next(session_gen)
            except StopIteration:
                pass

        # Create new filters with updated date range (keeping all other original parameters)
        updated_filters = {
            **original_filters,
            "start_date": request.start_date,
            "end_date": request.end_date
        }

        logger.info(f"Re-run date range - Original: {original_filters.get('start_date')} to {original_filters.get('end_date')}")
        logger.info(f"Re-run date range - New: {request.start_date} to {request.end_date}")
        logger.info(f"Reusing original parameters - Metric: {metric_type}, Partition: {partition}")

        # table_config will be automatically extracted from updated_filters in generate_funnel_transition_query
        saved_table_config = original_filters.get("table_config")
        if saved_table_config:
            table_name = saved_table_config.get("table_name", "unknown")
            logger.info(f"Using saved table config for rerun: {table_name}")
        else:
            logger.info("No saved table config found, will use default GRAB_X_CONFIG")

        # Generate SQL query (same as execute-query)
        # table_config will be extracted from updated_filters automatically
        query = FunnelyticsService.generate_funnel_transition_query(
            updated_filters,
            [FunnelStep(**step) for step in funnel_steps],
            partition
        )

        if not query:
            raise HTTPException(status_code=400, detail="Failed to generate valid SQL query")

        logger.info(f"Generated re-run query length: {len(query)} characters")

        # Extract session ID for MCP authentication
        session_id = http_request.cookies.get("auth-session")
        if not session_id:
            raise HTTPException(status_code=401, detail="Authentication session required")

        # Execute query via MCP Hubble (same as execute-query)
        query_result_obj = await FunnelyticsService.execute_presto_query(
            query, session_id, None
        )

        # Check if query_result_obj is an error dictionary (same error handling as execute-query)
        if isinstance(query_result_obj, dict) and not query_result_obj.get("success", True):
            error_type = query_result_obj.get("error", "unknown")
            error_message = query_result_obj.get("message", "Query execution failed")

            # Provide user-friendly error messages
            if error_type == "query_timeout":
                detail = "Query timeout. Try reducing the date range or simplifying filters."
            elif error_type == "service_unavailable":
                detail = "Data service temporarily unavailable. Please try again in a moment."
            else:
                detail = f"Query execution failed: {error_type} - {error_message}"

            raise HTTPException(status_code=500, detail=detail)

        # Parse and format results (MCP Hubble returns data in "result" key)
        actual_query_result_data = query_result_obj.get("result", [])

        # Format results for display (same as execute-query)
        formatted_results = FunnelyticsService.format_query_results(actual_query_result_data)

        # Parse result data for downstream processing
        result_data_parsed = actual_query_result_data
        if isinstance(result_data_parsed, str):
            try:
                import json
                result_data_parsed = json.loads(result_data_parsed)
            except Exception:
                # Try Markdown parsing
                if result_data_parsed.strip().startswith("|") and "| --- |" in result_data_parsed:
                    lines = result_data_parsed.strip().split("\n")
                    lines = [line.strip() for line in lines if line.strip()]
                    if len(lines) >= 3:
                        header_line = lines[0].strip()
                        if header_line.startswith("|") and header_line.endswith("|"):
                            headers = [col.strip() for col in header_line[1:-1].split("|")]
                            data = []
                            for line in lines[2:]:
                                if line.startswith("|") and line.endswith("|"):
                                    values = [val.strip() for val in line[1:-1].split("|")]
                                    if len(values) == len(headers):
                                        processed_values = []
                                        for val in values:
                                            if val.isdigit():
                                                processed_values.append(int(val))
                                            elif val.replace(".", "").replace("-", "").isdigit():
                                                try:
                                                    processed_values.append(float(val))
                                                except ValueError:
                                                    processed_values.append(val)
                                            else:
                                                processed_values.append(val)
                                        row_dict = dict(zip(headers, processed_values))
                                        data.append(row_dict)
                            if data:
                                result_data_parsed = data

        # Generate AI insights (same as execute-query)
        insights = await FunnelyticsService.generate_insights(
            result_data_parsed,
            [FunnelStep(**step) for step in funnel_steps],
            None,  # No custom analysis_prompt for rerun
            updated_filters
        )

        # Extract partition values (same as execute-query)
        partition_values = []
        if isinstance(result_data_parsed, list) and len(result_data_parsed) > 0:
            try:
                partition_values_set = set()
                for row in result_data_parsed:
                    if isinstance(row, dict) and "partition_value" in row:
                        partition_value = row["partition_value"]
                        if partition_value is not None:
                            partition_value_str = str(partition_value)
                            if partition_value_str and partition_value_str != "Overall":
                                partition_values_set.add(partition_value_str)
                partition_values = sorted(list(partition_values_set))
                logger.info(f"Extracted {len(partition_values)} unique partition values for rerun")
            except Exception as e:
                logger.warning(f"Failed to extract partition values for rerun: {e}")

        # Generate visualization (same as execute-query)
        visualization_config = None
        if result_data_parsed and isinstance(result_data_parsed, list):
            try:
                from plotly.utils import PlotlyJSONEncoder

                from app.apps.non_chat.funnelytics.visualization import (
                    create_sankey_visualization,
                )

                # Use 'Overall' for initial visualization
                initial_partition_value = "Overall"
                logger.info(f"Generating Sankey visualization for rerun with partition: {initial_partition_value}")

                fig = create_sankey_visualization(
                    query_results=result_data_parsed,
                    selected_metric=metric_type,
                    filters=updated_filters,
                    partition_value=initial_partition_value,
                    custom_metric_label=custom_metric_label
                )
                visualization_config = json.dumps(fig, cls=PlotlyJSONEncoder)
                logger.info("Successfully generated Sankey visualization for rerun")
            except Exception as e:
                logger.warning(f"Could not generate Sankey visualization for rerun: {e}")
                # Fallback to simple bar chart
                try:
                    visualization_config = FunnelVisualization.generate_funnel_chart_config(
                        result_data_parsed, "bar"
                    )
                    logger.info("Generated fallback bar chart visualization for rerun")
                except Exception as e2:
                    logger.error(f"Failed to generate any visualization for rerun: {e2}")

        # Calculate processing time
        processing_time = time.time() - start_time

        # Return response matching what frontend expects (flat structure for easy access)
        logger.info(f"Rerun completed in {processing_time:.2f}s - returning full response")
        return {
            "success": True,
            "is_rerun": True,  # Flag to indicate this is a rerun, not the original analysis
            "results": formatted_results,  # Formatted HTML results for display
            "raw_query_results": result_data_parsed if isinstance(result_data_parsed, list) else [],  # Raw data for visualization (consistent with execute-query)
            "query_executed": query,  # SQL query that was executed (for debug queries)
            "filters": updated_filters,
            "funnel_steps": funnel_steps,
            "new_date_range": {
                "start_date": request.start_date,
                "end_date": request.end_date
            },
            "original_date_range": {
                "start_date": original_filters.get("start_date"),
                "end_date": original_filters.get("end_date")
            },
            "visualization_config": visualization_config,
            "visualization_type": "sankey",
            "metric_type": metric_type,
            "current_partition": partition or "Overall",
            "partition_values": partition_values,
            "ai_insights": insights,
            "processing_time": processing_time,
            "query_executed_at": datetime.utcnow().isoformat()
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error re-running shared analysis: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to re-run shared analysis: {e!s}")


@router.get("/my-shared-analyses")
async def get_my_shared_analyses(
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    x_frontend_context: Annotated[str | None, Header()] = None
) -> dict:
    """Get all shared analyses created by the current user."""
    try:
        username, groups = user_info
        logger.info(f"Getting shared analyses for user: {username} from frontend: {x_frontend_context}")

        session_gen = get_session()
        db_session = next(session_gen)
        try:
            shared_repo = FunnelyticsSharedRepository(db_session)
            session_repo = FunnelyticsSessionRepository(db_session)

            # Get user's shared analyses
            shared_analyses = shared_repo.get_user_shared_analyses(username)

            result = []
            for shared in shared_analyses:
                # Get the original analysis details
                analysis = session_repo.get_analysis_by_id(shared.analysis_id)
                if analysis:
                    # Generate URL based on frontend context
                    base_url, path_prefix = get_frontend_url_for_context(x_frontend_context)
                    share_url = f"{base_url}{path_prefix}/funnelytics/shared/{shared.share_token}"

                    result.append({
                        "share_token": shared.share_token,
                        "share_url": share_url,
                        "analysis_id": shared.analysis_id,
                        "analysis_name": analysis.query_name or f"Analysis {analysis.id}",
                        "created_at": shared.created_at.isoformat(),
                        "expires_at": shared.expires_at.isoformat() if shared.expires_at else None,
                        "is_expired": shared.is_expired(),
                        "access_count": shared.access_count,
                        "last_accessed_at": shared.last_accessed_at.isoformat() if shared.last_accessed_at else None
                    })

            return {
                "success": True,
                "shared_analyses": result
            }
        finally:
            # Properly trigger the cleanup logic from get_session()
            try:
                next(session_gen)
            except StopIteration:
                pass

    except Exception as e:
        logger.error(f"Error getting user shared analyses: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to get shared analyses: {e!s}")


@router.delete("/shared/{share_token}")
async def revoke_shared_analysis(
    share_token: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> dict:
    """Revoke (delete) a shared analysis if the user owns it."""
    try:
        username, groups = user_info
        logger.info(f"Revoking shared analysis {share_token} by user: {username}")

        session_gen = get_session()
        db_session = next(session_gen)
        try:
            shared_repo = FunnelyticsSharedRepository(db_session)

            success = shared_repo.revoke_shared_analysis(share_token, username)

            if not success:
                raise HTTPException(
                    status_code=404,
                    detail="Shared analysis not found or you don't have permission to revoke it"
                )

            return {
                "success": True,
                "message": "Shared analysis revoked successfully"
            }
        finally:
            # Properly trigger the cleanup logic from get_session()
            try:
                next(session_gen)
            except StopIteration:
                pass

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error revoking shared analysis: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to revoke shared analysis: {e!s}")


@router.get("/published-funnels")
async def get_published_funnels(
    x_frontend_context: Annotated[str | None, Header()] = None
) -> dict:
    """
    Get all published funnels (no authentication required - public endpoint).

    Published funnels are shared analyses with no expiration date,
    making them discoverable by all users in the explore page.

    The share_url is generated using the configured frontend URL (omniagent-web).
    The X-Frontend-Context header is accepted for backward compatibility but ignored.

    """
    try:
        logger.info(f"Fetching all published funnels for frontend: {x_frontend_context}")

        session_gen = get_session()
        db_session = next(session_gen)
        try:
            shared_repo = FunnelyticsSharedRepository(db_session)

            # Get all published analyses (expires_at = NULL means published)
            published_analyses = shared_repo.get_all_published_analyses()

            result = []
            for shared, analysis in published_analyses:
                # Generate URL based on frontend context
                base_url, path_prefix = get_frontend_url_for_context(x_frontend_context)
                share_url = f"{base_url}{path_prefix}/funnelytics/shared/{shared.share_token}"

                result.append({
                    "share_token": shared.share_token,
                    "share_url": share_url,
                    "analysis_id": shared.analysis_id,
                    "query_name": analysis.query_name or f"Analysis {analysis.id}",
                    "description": analysis.description,
                    "published_by": shared.shared_by_user_id,
                    "published_at": shared.created_at.isoformat(),
                    "access_count": shared.access_count,
                    "last_accessed_at": shared.last_accessed_at.isoformat() if shared.last_accessed_at else None,
                    # Include date range for preview
                    "date_range": analysis.date_range if hasattr(analysis, "date_range") else None,
                    "funnel_steps_count": len(analysis.funnel_steps) if analysis.funnel_steps else 0,
                    # Certification info (with backward compatibility)
                    "is_certified": getattr(analysis, "is_certified", False),
                    "certified_at": analysis.certified_at.isoformat() if hasattr(analysis, "certified_at") and analysis.certified_at else None,
                    "pm_pic": getattr(analysis, "pm_pic", None),
                    "design_pic": getattr(analysis, "design_pic", None),
                    "pa_pic": getattr(analysis, "pa_pic", None)
                })

            logger.info(f"Successfully retrieved {len(result)} published funnels")
            return {
                "success": True,
                "published_funnels": result
            }
        finally:
            # Properly trigger the cleanup logic from get_session()
            try:
                next(session_gen)
            except StopIteration:
                pass

    except Exception as e:
        logger.error(f"Error getting published funnels: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to get published funnels: {e!s}")


@router.post("/cleanup-duplicate-publications")
async def cleanup_duplicate_publications(
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> dict:
    """
    Clean up duplicate published analyses (admin/maintenance endpoint).

    For each analysis_id that has been published multiple times,
    keeps only the oldest publication and removes the duplicates.
    """
    try:
        username, groups = user_info
        logger.info(f"Cleanup duplicate publications request from user: {username}")

        session_gen = get_session()
        db_session = next(session_gen)
        try:
            shared_repo = FunnelyticsSharedRepository(db_session)

            # Run the cleanup
            deleted_count = shared_repo.cleanup_duplicate_published_analyses()

            logger.info(f"Successfully cleaned up {deleted_count} duplicate published analyses")
            return {
                "success": True,
                "deleted_count": deleted_count,
                "message": f"Removed {deleted_count} duplicate publication(s)"
            }
        finally:
            # Properly trigger the cleanup logic from get_session()
            try:
                next(session_gen)
            except StopIteration:
                pass

    except Exception as e:
        logger.error(f"Error cleaning up duplicate publications: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to cleanup duplicates: {e!s}")


@router.post("/generate-shared-visualization")
async def generate_shared_visualization(
    request: GenerateSharedVisualizationRequest
) -> dict:
    """Generate visualization for a shared analysis (public endpoint - no auth required).

    By default, returns D3-compatible data format. Set use_d3_format=False to get Plotly format.
    """
    try:
        logger.info(f"Generating visualization for shared analysis: {request.analysis_id or 'rerun'}, format: {'D3' if request.use_d3_format else 'Plotly'}")

        if not request.query_results or len(request.query_results) == 0:
            return {
                "success": True,
                "d3_data": None,
                "visualization": "",
                "visualization_type": request.visualization_type,
                "metric_type": request.metric_type
            }

        # Use D3 format by default (new frontend)
        if request.use_d3_format:
            try:
                from app.apps.non_chat.funnelytics.visualization import (
                    create_d3_funnel_data,
                    create_d3_sankey_data,
                )

                d3_data = None

                if request.visualization_type == "side_by_side":
                    # For side-by-side, return both sankey and funnel data for each partition
                    left_partition = request.left_partition or "Overall"
                    right_partition = request.right_partition or "Overall"
                    chart_types = request.chart_types or {"left": "sankey", "right": "funnel"}

                    # Generate left chart data
                    if chart_types.get("left") == "funnel":
                        left_data = create_d3_funnel_data(
                            query_results=request.query_results,
                            selected_metric=request.metric_type,
                            filters=None,
                            partition_value=left_partition,
                            custom_metric_label=request.custom_metric_label,
                            funnel_steps=request.funnel_steps
                        )
                    else:
                        left_data = create_d3_sankey_data(
                            query_results=request.query_results,
                            selected_metric=request.metric_type,
                            filters=None,
                            partition_value=left_partition,
                            custom_metric_label=request.custom_metric_label
                        )

                    # Generate right chart data
                    if chart_types.get("right") == "funnel":
                        right_data = create_d3_funnel_data(
                            query_results=request.query_results,
                            selected_metric=request.metric_type,
                            filters=None,
                            partition_value=right_partition,
                            custom_metric_label=request.custom_metric_label,
                            funnel_steps=request.funnel_steps
                        )
                    else:
                        right_data = create_d3_sankey_data(
                            query_results=request.query_results,
                            selected_metric=request.metric_type,
                            filters=None,
                            partition_value=right_partition,
                            custom_metric_label=request.custom_metric_label
                        )

                    d3_data = {
                        "left": left_data,
                        "right": right_data,
                        "left_partition": left_partition,
                        "right_partition": right_partition,
                        "chart_types": chart_types
                    }
                elif request.visualization_type == "sankey":
                    d3_data = create_d3_sankey_data(
                        query_results=request.query_results,
                        selected_metric=request.metric_type,
                        filters=None,
                        partition_value=request.current_partition,
                        custom_metric_label=request.custom_metric_label
                    )
                elif request.visualization_type == "funnel":
                    d3_data = create_d3_funnel_data(
                        query_results=request.query_results,
                        selected_metric=request.metric_type,
                        filters=None,
                        partition_value=request.current_partition,
                        custom_metric_label=request.custom_metric_label,
                        funnel_steps=request.funnel_steps
                    )
                else:
                    # Default to sankey
                    d3_data = create_d3_sankey_data(
                        query_results=request.query_results,
                        selected_metric=request.metric_type,
                        filters=None,
                        partition_value=request.current_partition,
                        custom_metric_label=request.custom_metric_label
                    )

                logger.info(f"Successfully generated D3 {request.visualization_type} data for shared analysis")
                return {
                    "success": True,
                    "d3_data": d3_data,
                    "visualization_type": request.visualization_type,
                    "metric_type": request.metric_type
                }

            except Exception as d3_error:
                logger.error(f"Error generating D3 visualization: {d3_error}", exc_info=True)
                return {
                    "success": False,
                    "d3_data": None,
                    "error": str(d3_error),
                    "visualization_type": request.visualization_type,
                    "metric_type": request.metric_type
                }

        # Legacy Plotly format (when use_d3_format=False)
        visualization_html = ""
        try:
            import json

            from plotly.utils import PlotlyJSONEncoder

            from app.apps.non_chat.funnelytics.visualization import (
                create_funnel_visualization,
                create_sankey_visualization,
                create_side_by_side_visualization,
            )

            if request.visualization_type == "side_by_side":
                # Handle side-by-side visualization
                fig = create_side_by_side_visualization(
                    query_results=request.query_results,
                    selected_metric=request.metric_type,
                    filters=None,
                    left_partition=request.left_partition or "Overall",
                    right_partition=request.right_partition or "Overall",
                    chart_types=request.chart_types or {"left": "sankey", "right": "funnel"},
                    custom_metric_label=request.custom_metric_label
                )
            elif request.visualization_type == "sankey":
                fig = create_sankey_visualization(
                    query_results=request.query_results,
                    selected_metric=request.metric_type,
                    filters=None,
                    partition_value=request.current_partition,
                    custom_metric_label=request.custom_metric_label
                )
            elif request.visualization_type == "funnel":
                fig = create_funnel_visualization(
                    query_results=request.query_results,
                    selected_metric=request.metric_type,
                    filters=None,
                    partition_value=request.current_partition,
                    custom_metric_label=request.custom_metric_label
                )
            else:
                # Default to sankey if unknown type
                fig = create_sankey_visualization(
                    query_results=request.query_results,
                    selected_metric=request.metric_type,
                    filters=None,
                    partition_value=request.current_partition,
                    custom_metric_label=request.custom_metric_label
                )

            # Convert Plotly figure to JSON
            visualization_html = json.dumps(fig, cls=PlotlyJSONEncoder)
            logger.info(f"Successfully generated Plotly {request.visualization_type} visualization for shared analysis")

        except Exception as viz_error:
            logger.error(f"Error generating Plotly visualization: {viz_error}", exc_info=True)
            visualization_html = ""

        return {
            "success": True,
            "visualization": visualization_html,
            "visualization_type": request.visualization_type,
            "metric_type": request.metric_type
        }

    except Exception as e:
        logger.error(f"Error generating shared visualization: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to generate visualization: {e!s}")


@router.post("/certify-funnel")
async def certify_funnel(
    request: CertifyFunnelRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> dict:
    """
    Certify a funnel analysis with PM, Design, and PA PICs.

    The PA PIC is required, while PM PIC and Design PIC are optional.
    Only the funnel owner can certify their funnel.
    """
    try:
        username, groups = user_info
        logger.info(f"Certify funnel request from user: {username} for analysis: {request.analysis_id}")

        # Validate PA PIC is provided
        if not request.pa_pic or not request.pa_pic.strip():
            raise HTTPException(
                status_code=400,
                detail="PA PIC is required for certification"
            )

        session_gen = get_session()
        db_session = next(session_gen)
        try:
            # Get the analysis to check ownership
            analysis = db_session.query(FunnelyticsSession).filter(
                FunnelyticsSession.id == int(request.analysis_id)
            ).first()

            if not analysis:
                logger.warning(f"Analysis {request.analysis_id} not found in database")
                raise HTTPException(
                    status_code=404,
                    detail="Analysis not found"
                )

            # Check ownership - allow if:
            # 1. User matches the analysis owner
            # 2. In development mode, if user is 'anonymous', treat them as the owner
            is_owner = analysis.user_id == username
            is_dev_anonymous = username == "anonymous"  # Development mode fallback

            if not is_owner and not is_dev_anonymous:
                logger.warning(f"User '{username}' does not have permission to certify analysis {request.analysis_id} (owner: '{analysis.user_id}')")
                raise HTTPException(
                    status_code=403,
                    detail="You do not have permission to certify this funnel. Only the owner can certify."
                )

            # Update certification fields
            analysis.is_certified = True
            analysis.certified_at = datetime.utcnow()  # noqa: DTZ003
            analysis.certified_by = username
            analysis.pm_pic = request.pm_pic.strip() if request.pm_pic else None
            analysis.design_pic = request.design_pic.strip() if request.design_pic else None
            analysis.pa_pic = request.pa_pic.strip()
            analysis.updated_at = datetime.utcnow()  # noqa: DTZ003

            db_session.commit()

            logger.info(f"Successfully certified analysis {request.analysis_id} by user: {username}")
            return {
                "success": True,
                "message": "Funnel certified successfully",
                "certified_at": analysis.certified_at.isoformat(),
                "certified_by": analysis.certified_by,
                "pm_pic": analysis.pm_pic,
                "design_pic": analysis.design_pic,
                "pa_pic": analysis.pa_pic
            }
        finally:
            # Properly trigger the cleanup logic from get_session()
            try:
                next(session_gen)
            except StopIteration:
                pass

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error certifying funnel: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to certify funnel: {e!s}")


@router.post("/heat-map-query", response_model=HeatMapResponse)
async def execute_heat_map_query(
    request: HeatMapRequest,
    http_request: Request,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> HeatMapResponse:
    """
    Execute a heat map query for a specific state.

    This endpoint:
    1. Fetches events for the specified state from unfold-be
    2. Generates SQL query to count unique users/sessions per event
    3. Executes query via MCP Hubble run_presto_query tool
    4. Returns results showing which events have the most traffic
    """
    try:
        username, groups = user_info
        logger.info(f"Executing heat map query for user: {username}")
        logger.info(f"Heat map request - State: {request.state_name}, App Type: {request.app_type}")

        # Extract session ID for MCP authentication
        session_id = http_request.cookies.get("auth-session")
        if not session_id:
            raise HTTPException(status_code=401, detail="Authentication session required")

        start_time = datetime.now()

        # Step 1: Fetch events for the state from unfold-be
        logger.info(f"Fetching events for state: {request.state_name} from unfold-be")

        base_url = app_config.scribe_endpoint
        headers = {
            "accept": "application/json",
            "Authorization": f"App {app_config.scribe_app_token}",
            "User-Agent": "analytics-portal"
        }

        # Build query parameters for events API
        params = {
            "appType": request.app_type,
            "state": request.state_name,
            "limit": 500  # Get all events for the state
        }

        events = []
        timeout = httpx.Timeout(30.0, connect=10.0)

        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(
                f"{base_url}/unfoldbe/v2/events",
                params=params,
                headers=headers
            )

            if response.status_code == 200:
                data = response.json()
                events = data.get("events", [])
                logger.info(f"Successfully fetched {len(events)} events for state: {request.state_name}")
            else:
                logger.warning(f"Failed to fetch events from unfold-be: {response.status_code}")
                # Continue without events - query will use default scope

        # Step 2: Build filters for query
        # Handle country_code - can be single string or list
        country_codes = None
        country_code = None
        if request.country_code:
            if isinstance(request.country_code, list):
                country_codes = request.country_code
            else:
                country_code = request.country_code

        # Handle ost_type - can be single string or list
        os_types = None
        ost_type = None
        if request.ost_type:
            if isinstance(request.ost_type, list):
                os_types = request.ost_type
            else:
                ost_type = request.ost_type

        # Use getter methods to apply default dates (previous day) if not provided
        start_date = request.get_start_date()
        end_date = request.get_end_date()

        logger.info(f"Heat map date range: {start_date} to {end_date}")

        filters = {
            "start_date": start_date,
            "end_date": end_date,
            "country_code": country_code,
            "country_codes": country_codes,
            "city_names": request.city_names,
            "ost_type": ost_type,
            "os_types": os_types
        }

        # Determine partition - use 'overall' if partition_field is None
        partition = request.partition_field if request.partition_field else "overall"

        # Step 3: Generate heat map query
        query = FunnelQueryBuilder.generate_heat_map_query(
            filters=filters,
            state_name=request.state_name,
            app_type=request.app_type,
            metric=request.metric,
            partition=partition,
            custom_metric_expression=request.custom_metric_expression,
            events=events,
            custom_where=request.custom_where
        )

        if not query:
            raise HTTPException(status_code=400, detail="Failed to generate valid SQL query")

        logger.info(f"Generated heat map query length: {len(query)} characters")

        # Step 4: Execute query via MCP Hubble
        query_result_obj = await FunnelyticsService.execute_presto_query(query, session_id)

        # Check if query execution failed
        if isinstance(query_result_obj, dict) and not query_result_obj.get("success", True):
            error_msg = query_result_obj.get("message", "Query execution failed")
            logger.error(f"Heat map query failed: {error_msg}")
            return HeatMapResponse(
                success=False,
                error=query_result_obj.get("error", "query_execution_failed"),
                message=error_msg,
                details=query_result_obj.get("details"),
                query_executed=query,
                processing_time=query_result_obj.get("processing_time", 0.0)
            )

        # Extract query result
        query_result = query_result_obj.get("result") if isinstance(query_result_obj, dict) else query_result_obj
        processing_time = query_result_obj.get("processing_time", 0.0) if isinstance(query_result_obj, dict) else (datetime.now() - start_time).total_seconds()

        # Step 5: Parse the result
        results = []
        partition_values = set()

        if query_result:
            # Parse Markdown table format from MCP Hubble
            if isinstance(query_result, str) and query_result.strip().startswith("|"):
                lines = query_result.strip().split("\n")
                lines = [line.strip() for line in lines if line.strip()]

                if len(lines) >= 3:
                    header_line = lines[0].strip()
                    if header_line.startswith("|") and header_line.endswith("|"):
                        headers = [col.strip() for col in header_line[1:-1].split("|")]

                        for line in lines[2:]:  # Skip header and separator
                            if line.startswith("|") and line.endswith("|"):
                                values = [val.strip() for val in line[1:-1].split("|")]
                                if len(values) == len(headers):
                                    processed_values = []
                                    for val in values:
                                        if val.isdigit():
                                            processed_values.append(int(val))
                                        elif val.replace(".", "").replace("-", "").isdigit():
                                            try:
                                                processed_values.append(float(val))
                                            except ValueError:
                                                processed_values.append(val)
                                        else:
                                            processed_values.append(val)

                                    row_dict = dict(zip(headers, processed_values))
                                    results.append(row_dict)

                                    # Collect partition values
                                    if "partition_value" in row_dict:
                                        partition_values.add(row_dict["partition_value"])
            elif isinstance(query_result, list):
                results = query_result
                for row in results:
                    if isinstance(row, dict) and "partition_value" in row:
                        partition_values.add(row["partition_value"])

        logger.info(f"Heat map query completed: {len(results)} rows, {len(partition_values)} partitions")

        return HeatMapResponse(
            success=True,
            results=results,
            query_executed=query,
            processing_time=processing_time,
            partition_values=list(partition_values) if partition_values else None,
            state_name=request.state_name,
            app_type=request.app_type,
            metric=request.metric
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error executing heat map query: {e}", exc_info=True)
        return HeatMapResponse(
            success=False,
            error="internal_error",
            message=f"Failed to execute heat map query: {e!s}",
            details=str(e)
        )


@router.post("/execute-trend-query", response_model=TrendLineResponse)
async def execute_trend_query(
    request: TrendLineRequest,
    http_request: Request,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> TrendLineResponse:
    """
    Execute trend line analysis query for conversion rate over time.

    This endpoint generates time-series data for each source->target conversion pair,
    allowing users to visualize conversion rate trends.

    Date Range Restrictions:
    - If using grab_x.track_events table: Maximum 7 days
    - If using custom table: Maximum 365 days
    """

    try:
        username, groups = user_info
        logger.info(f"Executing Trend Line query for user: {username}")

        # Validate request
        if not request.funnel_steps:
            raise HTTPException(status_code=400, detail="At least one funnel step is required")

        # Validate date range based on table type
        start_dt = datetime.strptime(request.start_date, "%Y-%m-%d")
        end_dt = datetime.strptime(request.end_date, "%Y-%m-%d")
        days_diff = (end_dt - start_dt).days + 1  # Include both start and end days

        max_days = request.get_max_days_allowed()
        is_date_limited = request.is_using_grab_x_table()

        # Debug logging
        logger.info("📅 Date range validation:")
        logger.info(f"  table_config: {request.table_config}")
        logger.info(f"  is_using_grab_x_table: {is_date_limited}")
        logger.info(f"  max_days_allowed: {max_days}")
        logger.info(f"  days_diff: {days_diff}")

        if days_diff > max_days:
            error_msg = f"Date range exceeds maximum allowed ({max_days} days for {'grab_x.track_events' if is_date_limited else 'custom'} table). Your range: {days_diff} days."
            return TrendLineResponse(
                success=False,
                error="date_range_exceeded",
                message=error_msg,
                is_date_limited=is_date_limited,
                max_days_allowed=max_days
            )

        if days_diff < 1:
            raise HTTPException(status_code=400, detail="End date must be after or equal to start date")

        # Extract session ID for MCP authentication
        session_id = http_request.cookies.get("auth-session")
        if not session_id:
            raise HTTPException(status_code=401, detail="Authentication session required")

        start_time = datetime.now()

        # Build filters
        country_codes = None
        country_code = None
        if request.country_code:
            if isinstance(request.country_code, list):
                country_codes = request.country_code
            else:
                country_code = request.country_code

        os_types = None
        ost_type = None
        if request.ost_type:
            if isinstance(request.ost_type, list):
                os_types = request.ost_type
            else:
                ost_type = request.ost_type

        filters = {
            "start_date": request.start_date,
            "end_date": request.end_date,
            "country_code": country_code,
            "country_codes": country_codes,
            "city_names": request.city_names,
            "ost_type": ost_type,
            "os_types": os_types
        }

        # Convert Pydantic models to dictionaries for query builder
        steps_dict = []
        for step in request.funnel_steps:
            step_dict = {
                "sourceScope": step.sourceScope,
                "targetScope": step.targetScope,
                "sourceStateName": step.sourceStateName,
                "targetStateName": step.targetStateName,
                "sourceEventName": step.sourceEventName,
                "sourceEventWhere": step.sourceEventWhere,
                "targetEventName": step.targetEventName,
                "targetEventWhere": step.targetEventWhere
            }
            if step.sourceEvents:
                step_dict["sourceEvents"] = [event.dict() for event in step.sourceEvents]
            if step.targetEvents:
                step_dict["targetEvents"] = [event.dict() for event in step.targetEvents]
            steps_dict.append(step_dict)

        # Resolve table config
        table_config = FunnelyticsService.resolve_table_config(request.table_config)

        # Generate trend line query
        query = FunnelQueryBuilder.generate_trend_line_query(
            filters=filters,
            funnel_steps=steps_dict,
            granularity=request.granularity,
            metric=request.metric or "users",
            partition=request.partition or "country",
            table_config=table_config
        )

        if not query:
            raise HTTPException(status_code=400, detail="Failed to generate valid SQL query")

        logger.info(f"Generated trend line query length: {len(query)} characters")

        # Execute query via MCP Hubble
        query_result_obj = await FunnelyticsService.execute_presto_query(query, session_id)

        # Check if query execution failed
        if isinstance(query_result_obj, dict) and not query_result_obj.get("success", True):
            error_msg = query_result_obj.get("message", "Query execution failed")
            logger.error(f"Trend line query failed: {error_msg}")
            return TrendLineResponse(
                success=False,
                error=query_result_obj.get("error", "query_execution_failed"),
                message=error_msg,
                details=query_result_obj.get("details"),
                query_executed=query,
                processing_time=query_result_obj.get("processing_time", 0.0),
                is_date_limited=is_date_limited,
                max_days_allowed=max_days
            )

        # Extract query result
        query_result = query_result_obj.get("result") if isinstance(query_result_obj, dict) else query_result_obj
        processing_time = query_result_obj.get("processing_time", 0.0) if isinstance(query_result_obj, dict) else (datetime.now() - start_time).total_seconds()

        # Parse the result
        data_points = []

        # Debug: Log what MCP returned
        print(f"🔍 MCP RESPONSE TYPE: {type(query_result)}")
        if query_result:
            if isinstance(query_result, str):
                print(f"🔍 MCP RESPONSE (first 500 chars): {query_result[:500]}")
            else:
                print(f"🔍 MCP RESPONSE: {query_result}")
        else:
            print(f"🔍 MCP RESPONSE IS EMPTY/NONE: {query_result}")

        if query_result:
            # Parse Markdown table format from MCP Hubble
            if isinstance(query_result, str) and query_result.strip().startswith("|"):
                lines = query_result.strip().split("\n")
                lines = [line.strip() for line in lines if line.strip()]

                if len(lines) >= 3:
                    header_line = lines[0].strip()
                    if header_line.startswith("|") and header_line.endswith("|"):
                        headers = [col.strip() for col in header_line[1:-1].split("|")]

                        for line in lines[2:]:  # Skip header and separator
                            if line.startswith("|") and line.endswith("|"):
                                values = [val.strip() for val in line[1:-1].split("|")]
                                if len(values) == len(headers):
                                    processed_values = []
                                    for val in values:
                                        if val.isdigit():
                                            processed_values.append(int(val))
                                        elif val.replace(".", "").replace("-", "").isdigit():
                                            try:
                                                processed_values.append(float(val))
                                            except ValueError:
                                                processed_values.append(val)
                                        else:
                                            processed_values.append(val)

                                    row_dict = dict(zip(headers, processed_values))
                                    if "partition_value" in row_dict and row_dict["partition_value"] is not None:
                                        row_dict["partition_value"] = str(row_dict["partition_value"])
                                    data_points.append(row_dict)
            elif isinstance(query_result, list):
                data_points = query_result

        # Normalize partition values to string for consistent API response typing.
        for point in data_points:
            if isinstance(point, dict) and "partition_value" in point and point["partition_value"] is not None:
                point["partition_value"] = str(point["partition_value"])

        # Extract available partition values from data
        available_partition_values = set()
        for point in data_points:
            partition_val_raw = point.get("partition_value")
            if partition_val_raw is None:
                continue
            partition_val = str(partition_val_raw).strip()
            if partition_val and partition_val != "All":
                available_partition_values.add(partition_val)

        # Sort and add "All" at the beginning
        available_partition_values_list = ["All"] + sorted(list(available_partition_values))

        # Calculate pair summaries (using "All" partition value data for overall stats)
        # Now using multi-metric data - calculate summaries for users (default display)
        pair_summaries = []
        pairs_data: dict[str, list[dict]] = {}

        # Debug: Check what pair_ids are in the data
        all_pair_ids = set(p.get("pair_id") for p in data_points)
        print(f"🔍 TREND LINE: All unique pair_ids in data_points: {all_pair_ids}")
        print(f"🔍 TREND LINE: Total data_points count: {len(data_points)}")

        # Filter to "All" for summaries to avoid double-counting
        all_data_points = [p for p in data_points if str(p.get("partition_value")) == "All"]
        print(f"🔍 TREND LINE: Data points with partition_value=All: {len(all_data_points)}")

        all_pair_ids_filtered = set(p.get("pair_id") for p in all_data_points)
        print(f"🔍 TREND LINE: Unique pair_ids in All data: {all_pair_ids_filtered}")

        for point in all_data_points:
            pair_id = point.get("pair_id", "unknown")
            if pair_id not in pairs_data:
                pairs_data[pair_id] = []
            pairs_data[pair_id].append(point)

        for pair_id, points in pairs_data.items():
            if not points:
                continue

            # Calculate conversion rates for users (default metric for summaries)
            source_user_counts = [p.get("source_user_count", 0) or 0 for p in points]
            conversion_user_counts = [p.get("conversion_user_count", 0) or 0 for p in points]

            # Calculate conversion rates from raw counts
            conversion_rates = []
            for p in points:
                src = p.get("source_user_count", 0) or 0
                conv = p.get("conversion_user_count", 0) or 0
                if src > 0:
                    conversion_rates.append(round(100.0 * conv / src, 2))

            pair_summaries.append({
                "pair_id": pair_id,
                "pair_label": points[0].get("pair_label", pair_id),
                "source_event": points[0].get("source_event", ""),
                "target_event": points[0].get("target_event", ""),
                "avg_conversion_rate": round(sum(conversion_rates) / len(conversion_rates), 2) if conversion_rates else 0,
                "min_conversion_rate": round(min(conversion_rates), 2) if conversion_rates else 0,
                "max_conversion_rate": round(max(conversion_rates), 2) if conversion_rates else 0,
                "total_source_count": sum(source_user_counts),
                "total_conversion_count": sum(conversion_user_counts),
                "data_points": len(points)
            })

        logger.info(f"Trend line query completed: {len(data_points)} data points, {len(pair_summaries)} pairs, {len(available_partition_values_list)} partition values")

        # Store trend line results in database if analysis_id is provided
        if request.analysis_id:
            try:
                session_gen = get_session()
                db = next(session_gen)
                try:
                    repository = FunnelyticsSessionRepository(db)
                    # Create funnel fingerprint for cache validation
                    funnel_fingerprint = json.dumps([{
                        "sourceScope": step.sourceScope,
                        "targetScope": step.targetScope,
                        "sourceStateName": step.sourceStateName,
                        "targetStateName": step.targetStateName,
                        "sourceEventName": step.sourceEventName,
                        "targetEventName": step.targetEventName,
                        "sourceEvents": [e.dict() for e in step.sourceEvents] if step.sourceEvents else None,
                        "targetEvents": [e.dict() for e in step.targetEvents] if step.targetEvents else None
                    } for step in request.funnel_steps])

                    trend_line_data = {
                        "data_points": data_points,
                        "pair_summaries": pair_summaries,
                        "available_partition_values": available_partition_values_list,
                        "partition": request.partition or "country",
                        "granularity": "daily",
                        "date_range": {"start_date": request.start_date, "end_date": request.end_date},
                        "metric_type": request.metric or "users",  # Store the metric type used
                        "funnel_fingerprint": funnel_fingerprint,  # For cache validation
                        "generated_at": datetime.now().isoformat()
                    }
                    repository.update_trend_line_results(
                        analysis_id=int(request.analysis_id),
                        user_id=username,
                        trend_line_results=trend_line_data
                    )
                    # Also update visualization type to trend_line so it restores correctly on resume
                    repository.update_visualization_state(
                        analysis_id=int(request.analysis_id),
                        user_id=username,
                        visualization_type="trend_line"
                    )
                    logger.info(f"Stored trend line results for analysis {request.analysis_id}")
                finally:
                    db.close()
            except Exception as e:
                logger.warning(f"Failed to store trend line results for analysis {request.analysis_id}: {e}")
                # Don't fail the request - just log the warning

        return TrendLineResponse(
            success=True,
            data_points=data_points,
            pair_summaries=pair_summaries,
            available_partition_values=available_partition_values_list,
            partition=request.partition or "country",
            query_executed=query,
            processing_time=processing_time,
            granularity="daily",  # Always daily - frontend aggregates
            date_range={"start_date": request.start_date, "end_date": request.end_date},
            is_date_limited=is_date_limited,
            max_days_allowed=max_days
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error executing trend line query: {e}", exc_info=True)
        return TrendLineResponse(
            success=False,
            error="internal_error",
            message=f"Failed to execute trend line query: {e!s}",
            details=str(e)
        )


# ─── FAQ Endpoints ────────────────────────────────────────────────────────────


class FaqQuestionCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=500)
    body: str = Field(..., min_length=1)


class FaqAnswerCreate(BaseModel):
    body: str = Field(..., min_length=1)


@router.get("/faq/questions")
async def list_faq_questions(
    search: str = "",
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_session),
):
    """List FAQ questions with optional search, pinned first."""
    try:
        repo = FunnelyticsFaqRepository(db)
        questions, total = repo.list_questions(
            search_term=search if search else None,
            page=page,
            page_size=page_size,
        )
        return {
            "success": True,
            "questions": [
                {
                    "id": q.id,
                    "title": q.title,
                    "body": q.body,
                    "asked_by": q.asked_by,
                    "is_pinned": q.is_pinned,
                    "is_resolved": q.is_resolved,
                    "answer_count": q.answer_count or 0,
                    "created_at": q.created_at.isoformat() if q.created_at else None,
                    "updated_at": q.updated_at.isoformat() if q.updated_at else None,
                }
                for q in questions
            ],
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    except Exception as e:
        logger.error(f"Error listing FAQ questions: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/faq/questions/{question_id}")
async def get_faq_question(
    question_id: int,
    db: Session = Depends(get_session),
):
    """Get a single FAQ question with all its answers."""
    try:
        repo = FunnelyticsFaqRepository(db)
        question = repo.get_question(question_id)
        if not question:
            raise HTTPException(status_code=404, detail="Question not found")

        answers = repo.get_answers_for_question(question_id)
        return {
            "success": True,
            "question": {
                "id": question.id,
                "title": question.title,
                "body": question.body,
                "asked_by": question.asked_by,
                "is_pinned": question.is_pinned,
                "is_resolved": question.is_resolved,
                "answer_count": question.answer_count or 0,
                "created_at": question.created_at.isoformat() if question.created_at else None,
                "updated_at": question.updated_at.isoformat() if question.updated_at else None,
            },
            "answers": [
                {
                    "id": a.id,
                    "body": a.body,
                    "answered_by": a.answered_by,
                    "is_accepted": a.is_accepted,
                    "created_at": a.created_at.isoformat() if a.created_at else None,
                }
                for a in answers
            ],
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting FAQ question {question_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/faq/questions")
async def create_faq_question(
    request: FaqQuestionCreate,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    """Create a new FAQ question."""
    username, _ = user_info
    try:
        repo = FunnelyticsFaqRepository(db)
        question = repo.create_question(
            title=request.title,
            body=request.body,
            asked_by=username,
        )
        return {
            "success": True,
            "question": {
                "id": question.id,
                "title": question.title,
                "body": question.body,
                "asked_by": question.asked_by,
                "is_pinned": question.is_pinned,
                "is_resolved": question.is_resolved,
                "answer_count": 0,
                "created_at": question.created_at.isoformat() if question.created_at else None,
            },
        }
    except Exception as e:
        logger.error(f"Error creating FAQ question: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/faq/questions/{question_id}/answers")
async def create_faq_answer(
    question_id: int,
    request: FaqAnswerCreate,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    """Create an answer for a FAQ question."""
    username, _ = user_info
    try:
        repo = FunnelyticsFaqRepository(db)
        answer = repo.create_answer(
            question_id=question_id,
            body=request.body,
            answered_by=username,
        )
        return {
            "success": True,
            "answer": {
                "id": answer.id,
                "question_id": answer.question_id,
                "body": answer.body,
                "answered_by": answer.answered_by,
                "is_accepted": answer.is_accepted,
                "created_at": answer.created_at.isoformat() if answer.created_at else None,
            },
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Error creating FAQ answer: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.patch("/faq/questions/{question_id}/pin")
async def toggle_faq_pin(
    question_id: int,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    """Toggle the pinned status of a FAQ question."""
    try:
        repo = FunnelyticsFaqRepository(db)
        is_pinned = repo.toggle_pin(question_id)
        return {"success": True, "is_pinned": is_pinned}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Error toggling FAQ pin: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.patch("/faq/questions/{question_id}/resolve")
async def toggle_faq_resolve(
    question_id: int,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    """Toggle the resolved status of a FAQ question. Only the author can do this."""
    username, _ = user_info
    try:
        repo = FunnelyticsFaqRepository(db)
        is_resolved = repo.mark_resolved(question_id, username)
        return {"success": True, "is_resolved": is_resolved}
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Error toggling FAQ resolve: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/faq/questions/{question_id}")
async def delete_faq_question(
    question_id: int,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    """Delete a FAQ question. Only the author can delete."""
    username, _ = user_info
    try:
        repo = FunnelyticsFaqRepository(db)
        deleted = repo.delete_question(question_id, username)
        if not deleted:
            raise HTTPException(status_code=404, detail="Question not found")
        return {"success": True}
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting FAQ question: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/faq/answers/{answer_id}")
async def delete_faq_answer(
    answer_id: int,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    """Delete a FAQ answer. Only the author can delete."""
    username, _ = user_info
    try:
        repo = FunnelyticsFaqRepository(db)
        deleted = repo.delete_answer(answer_id, username)
        if not deleted:
            raise HTTPException(status_code=404, detail="Answer not found")
        return {"success": True}
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting FAQ answer: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# ─── Feature Request Endpoints ───────────────────────────────────────────────


class FeatureRequestCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=500)
    description: str | None = None


class FeatureRequestStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(open|planned|in_progress|completed|declined)$")


@router.get("/feature-requests")
async def list_feature_requests(
    sort: str = "votes",
    page: int = 1,
    page_size: int = 20,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
    db: Session = Depends(get_session),
):
    """List feature requests with voting info for the current user."""
    username, _ = user_info
    try:
        repo = FunnelyticsFeatureRequestRepository(db)
        requests, total = repo.list_requests(
            sort_by=sort,
            page=page,
            page_size=page_size,
        )
        user_votes = set(repo.get_user_votes(username))

        return {
            "success": True,
            "feature_requests": [
                {
                    "id": r.id,
                    "title": r.title,
                    "description": r.description,
                    "requested_by": r.requested_by,
                    "status": r.status,
                    "vote_count": r.vote_count or 0,
                    "has_voted": r.id in user_votes,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                    "updated_at": r.updated_at.isoformat() if r.updated_at else None,
                }
                for r in requests
            ],
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    except Exception as e:
        logger.error(f"Error listing feature requests: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/feature-requests")
async def create_feature_request(
    request: FeatureRequestCreate,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    """Create a new feature request."""
    username, _ = user_info
    try:
        repo = FunnelyticsFeatureRequestRepository(db)
        fr = repo.create_request(
            title=request.title,
            description=request.description,
            requested_by=username,
        )
        return {
            "success": True,
            "feature_request": {
                "id": fr.id,
                "title": fr.title,
                "description": fr.description,
                "requested_by": fr.requested_by,
                "status": fr.status,
                "vote_count": 0,
                "has_voted": False,
                "created_at": fr.created_at.isoformat() if fr.created_at else None,
            },
        }
    except Exception as e:
        logger.error(f"Error creating feature request: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/feature-requests/{request_id}/vote")
async def toggle_feature_request_vote(
    request_id: int,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    """Toggle a vote on a feature request."""
    username, _ = user_info
    try:
        repo = FunnelyticsFeatureRequestRepository(db)
        voted, new_count = repo.toggle_vote(request_id, username)
        return {"success": True, "has_voted": voted, "vote_count": new_count}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Error toggling feature request vote: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.patch("/feature-requests/{request_id}/status")
async def update_feature_request_status(
    request_id: int,
    request: FeatureRequestStatusUpdate,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    """Update the status of a feature request."""
    try:
        repo = FunnelyticsFeatureRequestRepository(db)
        fr = repo.update_status(request_id, request.status)
        return {
            "success": True,
            "feature_request": {
                "id": fr.id,
                "status": fr.status,
                "updated_at": fr.updated_at.isoformat() if fr.updated_at else None,
            },
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Error updating feature request status: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/feature-requests/{request_id}")
async def delete_feature_request(
    request_id: int,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    """Delete a feature request. Only the author can delete."""
    username, _ = user_info
    try:
        repo = FunnelyticsFeatureRequestRepository(db)
        deleted = repo.delete_request(request_id, username)
        if not deleted:
            raise HTTPException(status_code=404, detail="Feature request not found")
        return {"success": True}
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting feature request: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

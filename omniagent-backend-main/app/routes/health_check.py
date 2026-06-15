from fastapi import APIRouter
from pydantic.main import BaseModel
from typing import Dict, Any
import logging

health_check_router = APIRouter()
logger = logging.getLogger(__name__)


class HealthCheckResponse(BaseModel):
    message: str


# This is used for heartbeats and health checks, do not remove
@health_check_router.get(
    "/health_check", response_model=HealthCheckResponse, summary="Health Check"
)
def health_check(greeting: str = "Hello", name: str = "World") -> dict[str, str]:
    """Returns greeting message."""
    message = f"{greeting} {name}!"
    return {"message": message}


@health_check_router.get(
    "/session_redis_stats",
    response_model=Dict[str, Any],
    summary="Session Redis Connection Statistics"
)
def get_session_redis_stats() -> Dict[str, Any]:
    """
    Get Redis connection pool statistics for session management.
    Useful for monitoring session Redis connection health and preventing memory leaks.
    """
    try:
        from app.utils.session_manager import get_session_redis_stats
        stats = get_session_redis_stats()
        logger.debug(f"Session Redis stats: {stats}")
        return stats
    except Exception as e:
        logger.error(f"Error getting session Redis stats: {e}")
        return {"status": "error", "error": str(e)}


@health_check_router.get(
    "/session_memory_usage",
    response_model=Dict[str, Any],
    summary="Session Memory Usage Statistics"
)
def get_session_memory_usage() -> Dict[str, Any]:
    """
    Get session memory usage statistics.
    Shows session count and estimated memory usage for both dev and production.
    """
    try:
        from app.utils.session_manager import get_session_memory_usage
        usage = get_session_memory_usage()
        logger.debug(f"Session memory usage: {usage}")
        return usage
    except Exception as e:
        logger.error(f"Error getting session memory usage: {e}")
        return {"status": "error", "error": str(e)}


@health_check_router.get(
    "/periodic_cleanup/status",
    response_model=Dict[str, Any],
    summary="Periodic Cleanup Status"
)
def get_periodic_cleanup_status() -> Dict[str, Any]:
    """
    Get the status of the periodic cleanup system.
    Shows when the next cleanup will run and system statistics.
    """
    try:
        from app.server import _cleanup_task
        from app.streaming.extended_thinking import get_cache_stats
        from app.routes.funnelytics import active_queries
        from app.utils.session_manager import _sessions

        # Get current resource usage
        stats = {
            "cleanup_task_running": _cleanup_task is not None and not _cleanup_task.done(),
            "extended_thinking_cache_entries": get_cache_stats()["total_entries"],
            "active_funnelytics_queries": len(active_queries),
            "active_sessions": len(_sessions),
            "cleanup_interval_hours": 12,
            "cleanup_enabled_environments": ["stg", "prd"]
        }

        # Add task status
        if _cleanup_task:
            if _cleanup_task.done():
                stats["task_status"] = "completed_or_failed"
                if _cleanup_task.exception():
                    stats["task_error"] = str(_cleanup_task.exception())
            else:
                stats["task_status"] = "running"
        else:
            stats["task_status"] = "not_started"

        return {"status": "success", "cleanup_status": stats}

    except Exception as e:
        logger.error(f"Error getting periodic cleanup status: {e}")
        return {"status": "error", "error": str(e)}


@health_check_router.post(
    "/periodic_cleanup/trigger",
    response_model=Dict[str, Any],
    summary="Trigger Manual Cleanup"
)
async def trigger_periodic_cleanup() -> Dict[str, Any]:
    """
    Manually trigger a periodic cleanup cycle.
    Useful for testing or emergency cleanup.
    """
    try:
        from app.server import run_cleanup_cycle

        logger.info("🧹 Manual cleanup triggered via API")
        cleanup_stats = await run_cleanup_cycle()

        return {
            "status": "success",
            "message": "Manual cleanup completed successfully",
            "cleanup_stats": cleanup_stats
        }
    except Exception as e:
        logger.error(f"Error during manual periodic cleanup: {e}")
        return {"status": "error", "error": str(e)}


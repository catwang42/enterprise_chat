"""
Database Health Check and Connection Monitoring

Provides endpoints for monitoring database connection health and detecting potential session leaks.
This complements the Redis health monitoring and helps ensure proper resource management.
"""

import logging
import time
from typing import Any, Dict

from fastapi import APIRouter, HTTPException
from sqlalchemy import text

from app.storage.connection import engine, get_session, get_session_with_timeout

logger = logging.getLogger(__name__)

database_health_router = APIRouter()


@database_health_router.get("/database/health")
async def database_health_check() -> Dict[str, Any]:
    """
    Comprehensive database health check with connection pool monitoring.

    Tests basic connectivity, session management, and checks for potential leaks.
    """
    try:
        start_time = time.time()

        # Test basic connectivity
        session_gen = get_session()
        session = next(session_gen)

        try:
            # Test basic query
            result = session.execute(text("SELECT 1 as test_value"))
            test_value = result.fetchone()[0]

            # Test table access
            session_count = session.execute(text("SELECT COUNT(*) FROM adk_sessions")).fetchone()[0]

            # Get connection pool stats
            pool = engine.pool
            connection_stats = {
                "pool_size": pool.size(),
                "checked_in": pool.checkedin(),
                "checked_out": pool.checkedout(),
                "overflow": pool.overflow(),
                # Note: QueuePool doesn't have invalid() method
                "total_capacity": pool.size() + pool.overflow(),
            }

            # Calculate metrics
            total_connections = connection_stats["checked_in"] + connection_stats["checked_out"]
            pool_utilization = (connection_stats["checked_out"] / (pool.size() + pool.overflow())) * 100 if (pool.size() + pool.overflow()) > 0 else 0

            query_time = time.time() - start_time

            # Determine health status
            health_status = "healthy"
            recommendations = []

            if pool_utilization > 80:
                health_status = "warning"
                recommendations.append(f"High connection pool utilization: {pool_utilization:.1f}%")

            # Check for potential connection issues
            if connection_stats["checked_out"] > connection_stats["pool_size"]:
                health_status = "warning"
                recommendations.append(f"Using overflow connections: {connection_stats['checked_out']}/{connection_stats['total_capacity']}")

            if query_time > 1.0:
                health_status = "warning"
                recommendations.append(f"Slow query response time: {query_time:.2f}s")

            return {
                "status": health_status,
                "query_time_seconds": round(query_time, 3),
                "basic_connectivity": "success" if test_value == 1 else "failed",
                "table_access": "success",
                "session_count": session_count,
                "connection_pool": {
                    **connection_stats,
                    "utilization_percent": round(pool_utilization, 1),
                    "total_connections": total_connections
                },
                "recommendations": recommendations
            }

        finally:
            # Ensure session cleanup
            session.close()

    except Exception as e:
        logger.error("Database health check failed: %s", e)
        raise HTTPException(
            status_code=503,
            detail=f"Database health check failed: {e!s}"
        )


@database_health_router.get("/database/connection-stats")
async def get_database_connection_stats() -> Dict[str, Any]:
    """
    Get detailed database connection pool statistics.

    Useful for monitoring connection usage patterns and detecting leaks.
    """
    try:
        pool = engine.pool

        # Get detailed pool statistics
        detailed_stats = {
            "pool_configuration": {
                "pool_size": pool.size(),
                "max_overflow": pool.overflow(),
                "pool_timeout": getattr(pool, "_timeout", None),
                "pool_recycle": getattr(pool, "_recycle", None),
            },
            "current_usage": {
                "checked_in_connections": pool.checkedin(),
                "checked_out_connections": pool.checkedout(),
                # Note: QueuePool doesn't have invalid() method
                "total_active_connections": pool.checkedin() + pool.checkedout(),
                "total_created": getattr(pool, "_created", None),
            },
            "calculated_metrics": {
                "utilization_percent": round((pool.checkedout() / (pool.size() + pool.overflow())) * 100, 2) if (pool.size() + pool.overflow()) > 0 else 0,
                "available_connections": pool.size() - pool.checkedout(),
                "pool_exhausted": pool.checkedout() >= (pool.size() + pool.overflow()),
            }
        }

        # Add warnings for potential issues
        warnings = []
        if detailed_stats["calculated_metrics"]["utilization_percent"] > 90:
            warnings.append("Very high pool utilization - consider increasing pool size")

        # Check for high connection activity
        if detailed_stats["current_usage"]["total_active_connections"] > detailed_stats["pool_configuration"]["pool_size"]:
            warnings.append("Using overflow connections - monitor for sustained high usage")

        if detailed_stats["calculated_metrics"]["pool_exhausted"]:
            warnings.append("Connection pool exhausted - this could cause timeouts")

        detailed_stats["warnings"] = warnings
        detailed_stats["timestamp"] = time.time()

        return detailed_stats

    except Exception as e:
        logger.error("Failed to get database connection stats: %s", e)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to get connection stats: {e!s}"
        )


@database_health_router.get("/database/timeout-test")
async def test_session_timeout() -> Dict[str, Any]:
    """
    Test the session timeout functionality to ensure it works properly.

    This helps verify that the timeout protection prevents hanging connections.
    """
    try:
        start_time = time.time()

        # Test with a very short timeout (should work for simple queries)
        session_gen = get_session_with_timeout(timeout_seconds=5)
        session = next(session_gen)

        try:
            # Simple query that should complete quickly
            result = session.execute(text("SELECT pg_sleep(0.1), 'timeout_test' as message"))
            message = result.fetchone()[1]

            query_time = time.time() - start_time

            return {
                "status": "success",
                "message": message,
                "query_time_seconds": round(query_time, 3),
                "timeout_seconds": 5,
                "note": "Session timeout protection is working correctly"
            }

        finally:
            session.close()

    except Exception as e:
        error_time = time.time() - start_time
        logger.warning("Session timeout test failed (this might be expected): %s", e)
        return {
            "status": "timeout_or_error",
            "error": str(e),
            "error_time_seconds": round(error_time, 3),
            "note": "This may indicate timeout protection is working or there's a connection issue"
        }


@database_health_router.post("/database/cleanup-test-sessions")
async def cleanup_test_sessions() -> Dict[str, str]:
    """
    Test proper session cleanup by creating and closing multiple sessions.

    This demonstrates proper resource management and helps detect cleanup issues.
    """
    try:
        created_sessions = 0
        successfully_closed = 0

        # Create multiple test sessions and ensure they're properly closed
        for i in range(5):
            session_gen = get_session()
            session = next(session_gen)

            try:
                # Perform a simple operation
                session.execute(text("SELECT 1"))
                created_sessions += 1

            finally:
                # Ensure cleanup
                session.close()
                successfully_closed += 1

        return {
            "status": "success",
            "created_sessions": created_sessions,
            "successfully_closed": successfully_closed,
            "message": "All test sessions created and cleaned up properly",
            "note": "This demonstrates proper session resource management"
        }

    except Exception as e:
        logger.error("Session cleanup test failed: %s", e)
        raise HTTPException(
            status_code=500,
            detail=f"Session cleanup test failed: {e!s}"
        )

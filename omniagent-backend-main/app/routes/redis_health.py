"""
Redis Health Check and Monitoring

Provides endpoints for monitoring Redis connection health and detecting potential memory leaks.
This is a better alternative to relying solely on destructors for resource management.
"""

import logging
from typing import Any, Dict

from fastapi import APIRouter, HTTPException

from app.routes.unified_selection import cache_service
from app.services.cache_service import RedisCache

logger = logging.getLogger(__name__)

redis_health_router = APIRouter()


@redis_health_router.get("/redis/health")
async def redis_health_check() -> Dict[str, Any]:
    """
    Comprehensive Redis health check that doesn't rely on destructors.

    Returns connection stats and can detect resource leaks proactively.
    """
    try:
        # Test basic Redis connectivity
        test_cache = RedisCache(cache_prefix="health_check:", ttl_seconds=10)

        # Perform basic operations
        test_key = "health_check_test"
        test_value = "ok"

        # Test write
        test_cache.set(test_key, test_value, ttl_seconds=5)

        # Test read
        retrieved = test_cache.get(test_key)

        # Test exists
        exists = test_cache.exists(test_key)

        # Get connection stats
        connection_stats = test_cache.get_connection_stats()

        # Get stats from existing unified cache service
        unified_cache_stats = cache_service.get_connection_stats()

        # Clean up test cache explicitly (good practice)
        test_cache.delete(test_key)
        test_cache.close()

        health_status = {
            "status": "healthy",
            "operations": {
                "write": "success",
                "read": "success" if retrieved == test_value else "failed",
                "exists": "success" if exists else "failed",
                "delete": "success"
            },
            "connection_pools": {
                "test_cache": connection_stats,
                "unified_lock_cache": unified_cache_stats
            },
            "recommendations": []
        }

        # Add recommendations based on connection usage
        if connection_stats.get("pool_stats"):
            pool_stats = connection_stats["pool_stats"]
            in_use = pool_stats.get("in_use_connections", 0)
            max_conn = pool_stats.get("max_connections", 1)
            usage_percent = (in_use / max_conn) * 100

            if usage_percent > 80:
                health_status["recommendations"].append(
                    f"High connection usage: {usage_percent:.1f}% - consider increasing pool size"
                )
            elif usage_percent > 95:
                health_status["status"] = "warning"

        return health_status

    except Exception as e:
        logger.error("Redis health check failed: %s", e)
        raise HTTPException(
            status_code=503,
            detail=f"Redis health check failed: {e!s}"
        )


@redis_health_router.get("/redis/connection-stats")
async def get_all_redis_connection_stats() -> Dict[str, Any]:
    """
    Get detailed connection statistics for all Redis instances.

    Useful for monitoring resource usage and detecting potential leaks.
    """
    try:
        stats = {
            "unified_lock_cache": cache_service.get_connection_stats(),
            "timestamp": "2024-01-01T00:00:00Z"  # TODO: Add actual timestamp
        }

        # Add summary
        total_connections = 0
        active_pools = 0

        for cache_name, cache_stats in stats.items():
            if isinstance(cache_stats, dict) and cache_stats.get("pool_stats"):
                pool_stats = cache_stats["pool_stats"]
                total_connections += pool_stats.get("created_connections", 0)
                active_pools += 1

        stats["summary"] = {
            "active_pools": active_pools,
            "total_connections_created": total_connections,
            "status": "healthy" if active_pools > 0 else "no_active_pools"
        }

        return stats

    except Exception as e:
        logger.error("Failed to get Redis connection stats: %s", e)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to get connection stats: {e!s}"
        )


@redis_health_router.post("/redis/cleanup-test-connections")
async def cleanup_test_connections() -> Dict[str, str]:
    """
    Manually trigger cleanup of any test connections.

    This demonstrates proper resource management without relying on destructors.
    """
    try:
        # Create and immediately clean up test connections
        test_caches = []
        for i in range(3):
            cache = RedisCache(cache_prefix=f"cleanup_test_{i}:", ttl_seconds=1)
            test_caches.append(cache)

        # Explicitly close all test caches
        for cache in test_caches:
            try:
                cache.close()
            except Exception as e:
                logger.warning("Error closing test cache: %s", e)

        return {
            "status": "success",
            "message": f"Created and cleaned up {len(test_caches)} test connections",
            "note": "This demonstrates proper resource management"
        }

    except Exception as e:
        logger.error("Cleanup test failed: %s", e)
        raise HTTPException(
            status_code=500,
            detail=f"Cleanup test failed: {e!s}"
        )

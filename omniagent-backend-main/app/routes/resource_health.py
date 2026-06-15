"""
Comprehensive Resource Health Monitoring

Provides endpoints for monitoring all types of resource usage and detecting potential memory leaks.
This includes memory usage, file descriptors, database connections, Redis connections, and more.
"""

import gc
import logging
import os
import resource
import socket
import time
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException

from app.core.config import app_config
from app.services.cache_service import RedisCache
from app.storage.connection import engine

logger = logging.getLogger(__name__)

resource_health_router = APIRouter()

# Constants for thresholds
MEMORY_WARNING_MB = 1000  # 1GB
FILE_DESCRIPTOR_WARNING = 1000
POOL_UTILIZATION_WARNING = 90
SYSTEM_MEMORY_WARNING = 90

# Instance identification for multi-server setups
INSTANCE_ID = str(uuid.uuid4())[:8]  # Short unique identifier
HOSTNAME = socket.gethostname()
PID = os.getpid()


@resource_health_router.get("/resources/health")
async def comprehensive_resource_health() -> dict[str, Any]:
    """
    Comprehensive resource health check covering all potential memory leak sources.

    Monitors:
    - System memory usage
    - File descriptor count
    - Database connection pools
    - Redis connections
    - Garbage collection stats
    - Process information
    """
    try:
        # Get basic process info without psutil
        # Memory usage (approximation)
        memory_usage = resource.getrusage(resource.RUSAGE_SELF)
        memory_mb = memory_usage.ru_maxrss / 1024  # On Linux, this is in KB

        # File descriptor count (Unix systems)
        try:
            fd_dir = "/proc/self/fd"
            if os.path.exists(fd_dir):
                num_fds = len(os.listdir(fd_dir))
            else:
                num_fds = "unavailable"
        except (OSError, PermissionError):
            num_fds = "unavailable"

        # Database connection pool stats
        db_pool = engine.pool
        db_stats = {
            "pool_size": db_pool.size(),
            "checked_out": db_pool.checkedout(),
            "checked_in": db_pool.checkedin(),
            "overflow": db_pool.overflow(),
            # Note: QueuePool doesn't have invalid() method, using alternative approach
            "total_connections": db_pool.size() + db_pool.overflow(),
            "utilization_percent": round((db_pool.checkedout() / (db_pool.size() + db_pool.overflow())) * 100, 1) if (db_pool.size() + db_pool.overflow()) > 0 else 0
        }

        # Redis connection stats
        try:
            test_cache = RedisCache(cache_prefix="health_check:")
            redis_stats = test_cache.get_connection_stats()
            test_cache.close()
        except Exception:
            redis_stats = {"status": "error", "error": "Failed to get Redis stats"}

        # Garbage collection stats
        gc_stats = {
            "counts": gc.get_count(),
            "uncollectable": len(gc.garbage),
            "stats": gc.get_stats() if hasattr(gc, "get_stats") else "unavailable"
        }

        # Basic system stats
        system_stats = {
            "load_average": os.getloadavg() if hasattr(os, "getloadavg") else "unavailable",
            "current_time": time.time()
        }

        # Determine overall health status
        status = "healthy"
        warnings = []

        # Memory warnings
        if memory_mb > MEMORY_WARNING_MB:
            warnings.append(f"High memory usage: {memory_mb:.1f}MB")
            status = "warning"

        # File descriptor warnings
        if isinstance(num_fds, int) and num_fds > FILE_DESCRIPTOR_WARNING:
            warnings.append(f"High file descriptor count: {num_fds}")
            status = "warning"

        # Garbage collection warnings
        if gc_stats["uncollectable"] > 0:
            warnings.append(f"Uncollectable objects detected: {gc_stats['uncollectable']}")

        # Database pool warnings
        if db_stats["utilization_percent"] > POOL_UTILIZATION_WARNING:
            warnings.append(f"High database pool utilization: {db_stats['utilization_percent']}%")
            status = "warning"

        # Check for connection utilization instead of invalid connections
        if db_stats["checked_out"] > (db_stats["pool_size"] * 0.8):
            warnings.append(f"High connection usage: {db_stats['checked_out']}/{db_stats['total_connections']} connections in use")
            status = "warning"

        # Redis warnings
        if redis_stats.get("status") != "connected":
            warnings.append("Redis connection issues detected")
            status = "warning"

        return {
            "status": status,
            "warnings": warnings,
            "instance": {
                "id": INSTANCE_ID,
                "hostname": HOSTNAME,
                "pid": PID,
                "environment": getattr(app_config, "environment", "unknown")
            },
            "process_memory": {
                "rss_mb": round(memory_mb, 1),
                "file_descriptors": num_fds
            },
            "database_connections": db_stats,
            "redis_connections": redis_stats,
            "garbage_collection": gc_stats,
            "system_resources": system_stats,
            "timestamp": time.time(),
            "multi_server_ready": True
        }

    except Exception as e:
        logger.exception("Resource health check failed")
        raise HTTPException(
            status_code=500,
            detail=f"Resource health check failed: {e!s}"
        ) from e


@resource_health_router.get("/resources/memory-leak-indicators")
async def detect_memory_leak_indicators() -> dict[str, Any]:
    """
    Detect specific indicators of memory leaks across different resource types.

    Returns detailed analysis of potential leak sources.
    """
    try:
        indicators = []
        risk_level = "low"

        # Check garbage collection
        if len(gc.garbage) > 0:
            indicators.append({
                "type": "uncollectable_objects",
                "count": len(gc.garbage),
                "severity": "medium",
                "description": "Objects that cannot be garbage collected, indicating potential circular references"
            })
            risk_level = "medium"

        # Check memory usage
        memory_usage = resource.getrusage(resource.RUSAGE_SELF)
        memory_mb = memory_usage.ru_maxrss / 1024
        if memory_mb > MEMORY_WARNING_MB:
            indicators.append({
                "type": "high_memory_usage",
                "value": f"{memory_mb:.1f}MB",
                "severity": "medium",
                "description": "Process memory usage is high, monitor for growth over time"
            })
            risk_level = "medium"

        # Check database connection pool
        db_pool = engine.pool
        utilization = (db_pool.checkedout() / (db_pool.size() + db_pool.overflow())) * 100 if (db_pool.size() + db_pool.overflow()) > 0 else 0
        pool_exhausted = db_pool.checkedout() >= (db_pool.size() + db_pool.overflow())

        if pool_exhausted:
            indicators.append({
                "type": "database_pool_exhausted",
                "severity": "high",
                "description": "Database connection pool is exhausted, potential session leaks"
            })
            risk_level = "high"
        elif utilization > POOL_UTILIZATION_WARNING:
            indicators.append({
                "type": "high_database_utilization",
                "value": f"{utilization}%",
                "severity": "medium",
                "description": "Database connection pool utilization is high"
            })
            if risk_level != "high":
                risk_level = "medium"

        # Check file descriptors
        try:
            fd_dir = "/proc/self/fd"
            if os.path.exists(fd_dir):
                num_fds = len(os.listdir(fd_dir))
            else:
                num_fds = 0

            if num_fds > FILE_DESCRIPTOR_WARNING:
                indicators.append({
                    "type": "high_file_descriptors",
                    "count": num_fds,
                    "severity": "medium",
                    "description": "High number of open file descriptors, check for unclosed files/connections"
                })
                if risk_level != "high":
                    risk_level = "medium"
        except (OSError, PermissionError):
            # File descriptor monitoring not available on this system
            pass

        # Check Redis connections
        try:
            test_cache = RedisCache(cache_prefix="leak_check:")
            redis_stats = test_cache.get_connection_stats()
            test_cache.close()
        except Exception:
            redis_stats = {"status": "error"}

        if redis_stats.get("status") == "error":
            indicators.append({
                "type": "redis_connection_error",
                "severity": "medium",
                "description": "Redis connection issues detected"
            })
            if risk_level != "high":
                risk_level = "medium"

        return {
            "risk_level": risk_level,
            "indicators": indicators,
            "recommendations": _generate_recommendations(indicators),
            "instance": {
                "id": INSTANCE_ID,
                "hostname": HOSTNAME,
                "pid": PID
            },
            "timestamp": time.time(),
            "summary": f"Found {len(indicators)} potential memory leak indicators"
        }

    except Exception as e:
        logger.exception("Memory leak detection failed")
        raise HTTPException(
            status_code=500,
            detail=f"Memory leak detection failed: {e!s}"
        ) from e


def _generate_recommendations(indicators: list[dict[str, Any]]) -> list[str]:
    """Generate specific recommendations based on detected indicators."""
    recommendations = []

    for indicator in indicators:
        indicator_type = indicator["type"]

        if indicator_type == "uncollectable_objects":
            recommendations.append("Review code for circular references and ensure proper cleanup")

        elif indicator_type == "high_memory_usage":
            recommendations.append("Monitor memory usage patterns and consider increasing server resources")

        elif indicator_type == "database_pool_exhausted":
            recommendations.append("Check for database session leaks and increase pool size if needed")

        elif indicator_type == "high_database_utilization":
            recommendations.append("Monitor database connection usage and optimize query patterns")

        elif indicator_type == "high_file_descriptors":
            recommendations.append("Check for unclosed file handles or network connections")

    if not recommendations:
        recommendations.append("No immediate action required - resource usage appears normal")

    return recommendations


@resource_health_router.post("/resources/force-garbage-collection")
async def force_garbage_collection() -> dict[str, Any]:
    """
    Force garbage collection and return statistics.

    Useful for testing memory cleanup and identifying unreferenced objects.
    """
    try:
        # Get stats before cleanup
        before_counts = gc.get_count()
        before_garbage = len(gc.garbage)

        # Force garbage collection
        collected = gc.collect()

        # Get stats after cleanup
        after_counts = gc.get_count()
        after_garbage = len(gc.garbage)

        return {
            "status": "completed",
            "objects_collected": collected,
            "before": {
                "generation_counts": before_counts,
                "uncollectable_objects": before_garbage
            },
            "after": {
                "generation_counts": after_counts,
                "uncollectable_objects": after_garbage
            },
            "improvement": {
                "objects_freed": collected,
                "garbage_reduced": before_garbage - after_garbage
            }
        }

    except Exception as e:
        logger.exception("Garbage collection failed")
        raise HTTPException(
            status_code=500,
            detail=f"Garbage collection failed: {e!s}"
        ) from e


@resource_health_router.get("/resources/detailed-stats")
async def get_detailed_resource_stats() -> dict[str, Any]:
    """
    Get comprehensive detailed statistics for all monitored resources.

    Useful for debugging and long-term monitoring.
    """
    try:
        # Basic memory info
        memory_usage = resource.getrusage(resource.RUSAGE_SELF)
        memory_mb = memory_usage.ru_maxrss / 1024

        # File info
        try:
            fd_dir = "/proc/self/fd"
            if os.path.exists(fd_dir):
                open_files = len(os.listdir(fd_dir))
            else:
                open_files = "unavailable"
            network_connections = "unavailable"  # Not easily available without psutil
        except (OSError, PermissionError):
            open_files = "unavailable"
            network_connections = "unavailable"

        return {
            "instance": {
                "id": INSTANCE_ID,
                "hostname": HOSTNAME,
                "pid": PID,
                "environment": getattr(app_config, "environment", "unknown")
            },
            "memory_detailed": {
                "max_rss_mb": round(memory_mb, 1),
                "user_time": memory_usage.ru_utime,
                "system_time": memory_usage.ru_stime
            },
            "file_system": {
                "open_files": open_files,
                "network_connections": network_connections
            },
            "database_pool_detailed": {
                "pool_size": engine.pool.size(),
                "max_overflow": engine.pool.overflow(),
                "checked_out": engine.pool.checkedout(),
                "checked_in": engine.pool.checkedin(),
                # Note: QueuePool doesn't have invalid() method
                "total_connections": engine.pool.size() + engine.pool.overflow(),
                "total_created": getattr(engine.pool, "_created", "unavailable")
            },
            "system_load": {
                "load_avg": os.getloadavg() if hasattr(os, "getloadavg") else "unavailable",
                "current_time": time.time()
            }
        }

    except Exception as e:
        logger.exception("Detailed stats collection failed")
        raise HTTPException(
            status_code=500,
            detail=f"Detailed stats collection failed: {e!s}"
        ) from e


@resource_health_router.get("/resources/cluster-discovery")
async def get_cluster_discovery_info() -> dict[str, Any]:
    """
    Provide information for cluster-wide monitoring and service discovery.

    This endpoint helps monitoring systems identify and track all instances
    in a multi-server deployment.
    """
    try:
        return {
            "instance": {
                "id": INSTANCE_ID,
                "hostname": HOSTNAME,
                "pid": PID,
                "environment": getattr(app_config, "environment", "unknown"),
                "service_name": "analytics-portal",
                "version": "1.0.0",  # You can make this dynamic
                "startup_time": time.time() - PID  # Approximation
            },
            "endpoints": {
                "health": "/api/resources/health",
                "memory_leaks": "/api/resources/memory-leak-indicators",
                "detailed_stats": "/api/resources/detailed-stats",
                "database_health": "/api/database/health",
                "redis_health": "/api/redis/health"
            },
            "monitoring_metadata": {
                "metrics_format": "json",
                "update_frequency_seconds": 30,
                "retention_recommended_hours": 24,
                "alerting_thresholds": {
                    "memory_warning_mb": MEMORY_WARNING_MB,
                    "fd_warning": FILE_DESCRIPTOR_WARNING,
                    "db_utilization_warning": POOL_UTILIZATION_WARNING
                }
            },
            "cluster_ready": True,
            "timestamp": time.time()
        }

    except Exception as e:
        logger.exception("Cluster discovery info failed")
        raise HTTPException(
            status_code=500,
            detail=f"Cluster discovery failed: {e!s}"
        ) from e

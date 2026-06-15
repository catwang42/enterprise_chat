"""
Cache Service

Provides Redis-based caching functionality for the analytics portal.
"""

from __future__ import annotations

import contextlib
import json
import logging
from typing import Any

import redis

from app.core.config import app_config
from app.utils.constants import (
    DEFAULT_CACHE_TTL_SECONDS,
    MIN_CACHE_TTL_SECONDS,
)

logger = logging.getLogger(__name__)


class RedisCache:
    """Redis-based cache service using direct Redis connection."""

    def __init__(self, cache_prefix: str = "analytics_portal:", ttl_seconds: int | None = None) -> None:
        """
        Initialize Redis cache service.

        Args:
            cache_prefix: Prefix for all cache keys
            ttl_seconds: Default TTL for cached items (uses config default if None)
                        Note: TTL is always enforced to prevent Redis memory issues
        """
        self.cache_prefix = cache_prefix

        # Always enforce TTL to prevent Redis memory leaks and hung connections
        # Use provided TTL, fall back to config, then to safe default
        if ttl_seconds is not None and ttl_seconds > 0:
            self.default_ttl = ttl_seconds
        elif app_config.cache_default_ttl_seconds > 0:
            self.default_ttl = app_config.cache_default_ttl_seconds
        else:
            # Safe fallback: never allow infinite cache
            self.default_ttl = DEFAULT_CACHE_TTL_SECONDS

        # Enforce minimum TTL to prevent extremely short-lived cache thrashing
        if self.default_ttl < MIN_CACHE_TTL_SECONDS:
            logger.warning(
                "Cache TTL %ds is very short, using %ds minimum to prevent Redis thrashing",
                self.default_ttl, MIN_CACHE_TTL_SECONDS
            )
            self.default_ttl = MIN_CACHE_TTL_SECONDS
        self._redis_client = None
        self._connection_closed = False

    def _get_redis_client(self) -> redis.Redis | None:
        """Get Redis client with lazy initialization."""
        if self._connection_closed:
            logger.warning("Attempting to use closed Redis connection. Reconnecting...")
            self._redis_client = None
            self._connection_closed = False

        if self._redis_client is None:
            try:
                # Use connection timeout from INI files (fallback to config default if not configured)
                connect_timeout = app_config.redis_connection_timeout if app_config.redis_connection_timeout > 0 else app_config.redis_default_timeout
                # Use shorter socket timeout for operations (half of connection timeout, min configured)
                socket_timeout = max(app_config.redis_min_socket_timeout, connect_timeout // 2)
                # Use cache max connections from INI files (fallback to general redis_max_connections)
                max_connections = app_config.redis_max_connections if app_config.redis_max_connections > 0 else app_config.redis_default_max_connections

                if app_config.redis_use_cluster:
                    # Redis Cluster mode — standalone client can't handle MOVED redirects
                    startup_nodes = [redis.cluster.ClusterNode(app_config.redis_host, app_config.redis_port)]
                    self._redis_client = redis.RedisCluster(
                        startup_nodes=startup_nodes,
                        decode_responses=True,
                        socket_connect_timeout=connect_timeout,
                        socket_timeout=socket_timeout,
                        skip_full_coverage_check=True,
                    )
                    self._redis_client.ping()
                    logger.info(
                        "Redis Cluster connection established for caching (prefix: %s)",
                        self.cache_prefix,
                    )
                else:
                    # Create connection pool with settings from INI files
                    pool = redis.ConnectionPool(
                        host=app_config.redis_host,
                        port=app_config.redis_port,
                        decode_responses=True,
                        socket_connect_timeout=connect_timeout,
                        socket_timeout=socket_timeout,
                        max_connections=max_connections,
                        retry_on_timeout=True,
                        retry_on_error=[redis.ConnectionError, redis.TimeoutError],
                        health_check_interval=app_config.redis_health_check_interval,
                        socket_keepalive=True  # Use system defaults for cross-platform compatibility
                    )

                    # Create Redis client with the connection pool
                    self._redis_client = redis.Redis(connection_pool=pool)
                    # Test connection with timeout protection (from config)
                    ping_timeout = max(app_config.redis_min_socket_timeout, app_config.redis_connection_timeout // 2) if app_config.redis_connection_timeout > 0 else app_config.redis_min_socket_timeout
                    with self._redis_client.pipeline() as pipe:
                        pipe.socket_timeout = ping_timeout
                        pipe.ping()
                        pipe.execute()
                    logger.info(
                        "Redis connection established for caching (prefix: %s, max_connections: %d)",
                        self.cache_prefix,
                        max_connections
                    )

            except redis.RedisError as e:
                logger.warning("Failed to connect to Redis: %s", e)
                self._redis_client = None

        return self._redis_client

    def _get_cache_key(self, key: str) -> str:
        """Generate cache key with prefix."""
        return f"{self.cache_prefix}{key}"

    def get(self, key: str, model_class: type | None = None) -> Any | None:
        """
        Get cached data.

        Args:
            key: Cache key
            model_class: Optional Pydantic model class to deserialize into

        Returns:
            Cached data or None if not found/expired
        """
        try:
            redis_client = self._get_redis_client()
            if not redis_client:
                return None

            cache_key = self._get_cache_key(key)
            # Use pipeline with timeout protection for GET operations (from config)
            operation_timeout = max(app_config.redis_min_socket_timeout, app_config.redis_connection_timeout // 2) if app_config.redis_connection_timeout > 0 else app_config.redis_min_socket_timeout
            with redis_client.pipeline() as pipe:
                pipe.socket_timeout = operation_timeout
                pipe.get(cache_key)
                results = pipe.execute()
            cached_data = results[0] if results else None

            if cached_data:
                try:
                    data = json.loads(cached_data)
                    logger.debug("Cache hit for key: %s", key)

                    # If model class provided, deserialize into it
                    if model_class:
                        return model_class(**data)
                    return data

                except (json.JSONDecodeError, TypeError, ValueError) as e:
                    logger.warning("Invalid cached data for key %s: %s", key, e)
                    self.delete(key)

        except redis.RedisError as e:
            logger.warning("Failed to get cached data for key %s: %s", key, e)

        return None

    def set(self, key: str, data: Any, ttl_seconds: int | None = None) -> None:
        """
        Cache data with TTL.

        Args:
            key: Cache key
            data: Data to cache (will be JSON serialized)
            ttl_seconds: TTL in seconds (uses default if not provided)
                        Note: TTL is always enforced, minimum 10 seconds
        """
        try:
            redis_client = self._get_redis_client()
            if not redis_client:
                return

            cache_key = self._get_cache_key(key)
            # Always use a positive TTL to prevent Redis memory issues
            if ttl_seconds is not None and ttl_seconds > 0:
                ttl = ttl_seconds
            else:
                ttl = self.default_ttl

            # Enforce minimum TTL to prevent Redis thrashing
            if ttl < MIN_CACHE_TTL_SECONDS:
                logger.warning(
                    "Cache TTL %ds for key %s is very short, using %ds minimum",
                    ttl, key, MIN_CACHE_TTL_SECONDS
                )
                ttl = MIN_CACHE_TTL_SECONDS

            # Serialize data
            if hasattr(data, "model_dump_json"):
                # Pydantic model
                serialized_data = data.model_dump_json()
            else:
                # Regular data
                serialized_data = json.dumps(data)

            # Store with TTL using pipeline with timeout protection (from config)
            operation_timeout = app_config.redis_connection_timeout if app_config.redis_connection_timeout > 0 else app_config.redis_default_timeout
            with redis_client.pipeline() as pipe:
                pipe.socket_timeout = operation_timeout
                pipe.setex(cache_key, ttl, serialized_data)
                pipe.execute()
            logger.debug("Cached data for key %s with %ds TTL", key, ttl)

        except redis.RedisError as e:
            logger.warning("Failed to cache data for key %s: %s", key, e)

    def delete(self, key: str) -> None:
        """
        Delete cached data.

        Args:
            key: Cache key to delete
        """
        try:
            redis_client = self._get_redis_client()
            if not redis_client:
                return

            cache_key = self._get_cache_key(key)
            # Use pipeline with timeout protection for DELETE operations (from config)
            operation_timeout = max(app_config.redis_min_socket_timeout, app_config.redis_connection_timeout // 2) if app_config.redis_connection_timeout > 0 else app_config.redis_min_socket_timeout
            with redis_client.pipeline() as pipe:
                pipe.socket_timeout = operation_timeout
                pipe.delete(cache_key)
                pipe.execute()
            logger.debug("Deleted cache for key: %s", key)

        except redis.RedisError as e:
            logger.warning("Failed to delete cache for key %s: %s", key, e)

    def exists(self, key: str) -> bool:
        """
        Check if key exists in cache.

        Args:
            key: Cache key to check

        Returns:
            True if key exists, False otherwise
        """
        try:
            redis_client = self._get_redis_client()
            if not redis_client:
                return False

            cache_key = self._get_cache_key(key)
            # Use pipeline with timeout protection for EXISTS operations (from config)
            operation_timeout = max(app_config.redis_min_socket_timeout, app_config.redis_connection_timeout // 2) if app_config.redis_connection_timeout > 0 else app_config.redis_min_socket_timeout
            with redis_client.pipeline() as pipe:
                pipe.socket_timeout = operation_timeout
                pipe.exists(cache_key)
                results = pipe.execute()
            return bool(results[0]) if results else False

        except redis.RedisError as e:
            logger.warning("Failed to check cache existence for key %s: %s", key, e)
            return False

    def close(self) -> None:
        """
        Explicitly close Redis connection and cleanup resources.
        This method should be called when the cache is no longer needed.
        """
        if self._redis_client and not self._connection_closed:
            try:
                # Close the connection pool if it exists
                if hasattr(self._redis_client, "connection_pool"):
                    self._redis_client.connection_pool.disconnect()
                    logger.debug("Redis connection pool disconnected")

                # Close the client connection
                if hasattr(self._redis_client, "close"):
                    self._redis_client.close()
                    logger.debug("Redis client connection closed")

                self._connection_closed = True
                logger.info("Redis cache connection closed for prefix: %s", self.cache_prefix)

            except redis.RedisError as e:
                logger.warning("Error closing Redis connection: %s", e)
            finally:
                self._redis_client = None

    def __enter__(self) -> RedisCache:
        """Context manager entry."""
        return self

    def __exit__(self, exc_type: type[BaseException] | None, exc_val: BaseException | None, exc_tb: object) -> None:
        """Context manager exit - ensures connection cleanup."""
        self.close()

    def get_connection_stats(self) -> dict[str, Any]:
        """
        Get connection pool statistics for monitoring.

        Returns:
            Dictionary with connection pool stats
        """
        if not self._redis_client or self._connection_closed:
            return {"status": "disconnected", "pool_stats": None}

        try:
            pool = self._redis_client.connection_pool
            return {
                "status": "connected",
                "pool_stats": {
                    "created_connections": pool.created_connections,
                    "available_connections": len(getattr(pool, "_available_connections", [])),
                    "in_use_connections": len(getattr(pool, "_in_use_connections", [])),
                    "max_connections": pool.max_connections,
                },
                "prefix": self.cache_prefix
            }
        except redis.RedisError as e:
            logger.warning("Failed to get connection stats: %s", e)
            return {"status": "error", "error": str(e)}

    def __del__(self) -> None:
        """
        Destructor to ensure Redis connections are closed when object is garbage collected.
        This serves as a safety net for resource cleanup.
        """
        try:
            # Only attempt cleanup if we have the necessary attributes
            if (hasattr(self, "_redis_client") and
                hasattr(self, "_connection_closed") and
                self._redis_client and
                not self._connection_closed):

                # Minimal cleanup - just disconnect the pool
                if hasattr(self._redis_client, "connection_pool"):
                    self._redis_client.connection_pool.disconnect()

                self._connection_closed = True

        except Exception as e:
            # Log the error if logging is still available, but don't raise
            with contextlib.suppress(Exception):
                logger.warning("Error in RedisCache destructor (non-fatal): %s", e)


class UnifiedLockStatusCache:
    """Specialized cache for unified lock status."""

    def __init__(self) -> None:
        # Use TTL from config for unified lock status caching (enforce minimum for safety)
        config_ttl = app_config.cache_unified_lock_ttl_seconds if app_config.cache_unified_lock_ttl_seconds > 0 else 30
        # Ensure TTL is at least minimum to prevent Redis thrashing
        ttl_seconds = max(MIN_CACHE_TTL_SECONDS, config_ttl)

        self.cache = RedisCache(
            cache_prefix="unified_lock_status:",
            ttl_seconds=ttl_seconds
        )

    def get_status(self, agent_name: str) -> Any:
        """Get cached unified lock status."""
        from app.routes.unified_selection import UnifiedLockStatus
        return self.cache.get(agent_name, UnifiedLockStatus)

    def cache_status(self, agent_name: str, status: Any) -> None:
        """Cache unified lock status."""
        self.cache.set(agent_name, status)

    def invalidate_status(self, agent_name: str) -> None:
        """Invalidate cached status for an agent."""
        self.cache.delete(agent_name)

    def close(self) -> None:
        """Close underlying Redis cache connection."""
        if hasattr(self, "cache") and self.cache:
            self.cache.close()

    def __enter__(self) -> UnifiedLockStatusCache:
        """Context manager entry."""
        return self

    def __exit__(self, exc_type: type[BaseException] | None, exc_val: BaseException | None, exc_tb: object) -> None:
        """Context manager exit - ensures connection cleanup."""
        self.close()

    def get_connection_stats(self) -> dict[str, Any]:
        """Get connection pool statistics for the underlying Redis cache."""
        if hasattr(self, "cache") and self.cache:
            return self.cache.get_connection_stats()
        return {"status": "no_cache_instance"}

    def __del__(self) -> None:
        """
        Destructor to ensure cleanup.

        Same principles as RedisCache.__del__ - minimal cleanup with error tolerance.
        """
        try:
            if hasattr(self, "cache") and self.cache and hasattr(self.cache, "_connection_closed"):
                if not self.cache._connection_closed:
                    self.cache.close()
        except Exception as e:
            # Attempt to log if possible, but don't raise
            with contextlib.suppress(Exception):
                logger.warning("Error in UnifiedLockStatusCache destructor (non-fatal): %s", e)

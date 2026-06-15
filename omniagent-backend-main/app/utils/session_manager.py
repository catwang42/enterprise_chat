import contextlib
import json
import logging
import time
import uuid
from typing import Any, Dict

import redis
from redis.cluster import RedisCluster

from app.core.config import app_config
from app.utils.constants import REDIS_SESSION_POOL_SIZE, SESSION_TTL_SECONDS

logger = logging.getLogger(__name__)



class SessionRedisManager:
    """
    Redis connection manager for session storage with proper cleanup.
    Based on the patterns from cache_service.py.
    """

    def __init__(self):
        self._redis_client = None
        self._connection_closed = False

    def verify_connection(self, max_retries: int = 2) -> bool:
        """Verify Redis connection health with quick ping test.
        
        Args:
            max_retries: Maximum number of retry attempts
            
        Returns:
            True if connection is healthy, False otherwise
        """
        # In development mode, Redis connections are not used - always return True
        if app_config.environment not in ["stg", "prd"]:
            logger.debug("Development mode: skipping Redis connection verification")
            return True
            
        if self._connection_closed or not self._redis_client:
            return False
            
        for attempt in range(max_retries + 1):
            try:
                # Quick ping to detect dead connections
                self._redis_client.ping()  # Direct ping works for both cluster and single Redis
                
                logger.debug("Redis connection verification successful")
                return True
                
            except (redis.ConnectionError, redis.TimeoutError) as e:
                logger.warning("Redis connection verification failed (attempt %d): %s", attempt + 1, e)
                if attempt == max_retries:
                    logger.error("Redis connection verification failed after %d attempts", max_retries + 1)
                    # Mark connection as closed to force reconnection
                    self._connection_closed = True
                    self._redis_client = None
                    return False
                time.sleep(0.1)  # Brief delay before retry
                
            except Exception as e:
                logger.warning("Unexpected error during Redis verification: %s", e)
                return False
                
        return False

    def ensure_healthy_connection(self, max_retries: int = 2):
        """Ensure we have a healthy Redis connection, reconnecting if necessary.
        
        This method combines verification and reconnection logic:
        1. Check if we have a connection
        2. Verify the connection is healthy
        3. If not healthy, attempt reconnection
        4. Return healthy client or None
        
        Args:
            max_retries: Maximum number of reconnection attempts
            
        Returns:
            Healthy Redis client or None if all attempts failed
        """
        # In development mode, Redis connections are not used - return None
        # This maintains compatibility with existing development mode behavior
        if app_config.environment not in ["stg", "prd"]:
            logger.debug("Development mode: Redis connections not used, returning None")
            return None
            
        for attempt in range(max_retries + 1):
            # Get or create connection
            client = self._get_redis_client()
            if not client:
                logger.warning("Failed to get Redis client (attempt %d)", attempt + 1)
                if attempt == max_retries:
                    return None
                time.sleep(0.1 * (2 ** attempt))  # Exponential backoff
                continue
                
            # Verify connection health
            if self.verify_connection(max_retries=1):  # Quick verification
                logger.debug("Redis connection is healthy")
                return client
                
            # Connection is unhealthy, force reconnection
            logger.warning("Redis connection unhealthy, forcing reconnection (attempt %d)", attempt + 1)
            self._connection_closed = True
            self._redis_client = None
            
            if attempt == max_retries:
                logger.error("Failed to establish healthy Redis connection after %d attempts", max_retries + 1)
                return None
                
            time.sleep(0.1 * (2 ** attempt))  # Exponential backoff
            
        return None

    def safe_redis_operation(self, operation_func, operation_name: str = "redis_operation", max_retries: int = 2, *args, **kwargs):
        """Safely execute a Redis operation with connection verification and reconnection.
        
        This method provides a generic wrapper for any Redis operation:
        1. Ensure healthy Redis connection (verify + reconnect if needed)
        2. Execute the provided operation function
        3. Retry with exponential backoff on connection failures
        
        Args:
            operation_func: Function that performs the Redis operation
            operation_name: Name of the operation for logging
            max_retries: Maximum number of retry attempts
            *args, **kwargs: Arguments to pass to operation_func
            
        Returns:
            Result of operation_func or None if all attempts failed
        """
        # In development mode, Redis operations are not used - return None
        # This maintains compatibility with existing development mode behavior
        if app_config.environment not in ["stg", "prd"]:
            logger.debug("Development mode: skipping Redis operation %s", operation_name)
            return None
            
        for attempt in range(max_retries + 1):
            try:
                # Ensure healthy Redis connection (verify + reconnect if needed)
                redis_client = self.ensure_healthy_connection(max_retries=2)
                if not redis_client:
                    logger.warning("Failed to establish healthy Redis connection for %s (attempt %d)", operation_name, attempt + 1)
                    if attempt == max_retries:
                        logger.error("Could not establish Redis connection after %d attempts for %s", max_retries + 1, operation_name)
                        return None
                    time.sleep(0.1 * (2 ** attempt))  # Exponential backoff
                    continue
                    
                # Execute the Redis operation with healthy connection
                result = operation_func(redis_client, *args, **kwargs)
                logger.debug("Successfully completed %s", operation_name)
                return result
                
            except (redis.ConnectionError, redis.TimeoutError, redis.RedisError) as infra_error:
                logger.warning("Infrastructure error during %s (attempt %d): %s", operation_name, attempt + 1, infra_error)
                # Mark connection as unhealthy to force reconnection on next attempt
                self._connection_closed = True
                self._redis_client = None
                
                if attempt == max_retries:
                    logger.error("Failed to complete %s after %d attempts", operation_name, max_retries + 1)
                    return None
                time.sleep(0.1 * (2 ** attempt))  # Exponential backoff
                
            except Exception as e:
                logger.warning("Unexpected error during %s: %s", operation_name, e)
                if attempt == max_retries:
                    return None
                time.sleep(0.1)
                
        return None

    def _get_redis_client(self):
        """Get Redis client with lazy initialization and proper connection pooling."""
        if self._connection_closed:
            logger.warning("Attempting to use closed Redis session connection. Reconnecting...")
            self._redis_client = None
            self._connection_closed = False

        if self._redis_client is None and app_config.environment in ["stg", "prd"]:
            try:

                # Check if Redis cluster should be used (from INI configuration)
                use_cluster = app_config.redis_use_cluster

                # Use connection timeout from INI files (fallback to config default if not configured)
                connect_timeout = app_config.redis_connection_timeout if app_config.redis_connection_timeout > 0 else app_config.redis_default_timeout
                # Use shorter socket timeout for operations (half of connection timeout, min configured)
                socket_timeout = max(app_config.redis_min_socket_timeout, connect_timeout // 2)
                # Use OIDC max connections from INI files (fallback to general redis_max_connections)
                max_connections = (app_config.redis_oidc_max_connections if app_config.redis_oidc_max_connections > 0
                                  else app_config.redis_max_connections if app_config.redis_max_connections > 0
                                  else app_config.redis_default_max_connections)

                if use_cluster:
                    # Redis Cluster for production with settings from INI files
                    self._redis_client = RedisCluster(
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
                else:
                    # Single Redis instance with connection pool using INI settings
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
                    self._redis_client = redis.Redis(connection_pool=pool)
                # Test connection 
                self._redis_client.ping()  # Direct ping works for both cluster and single Redis
                logger.info(
                    "Redis session connection established (timeout: %ds, max_connections: %d)",
                    connect_timeout, max_connections
                )

            except Exception as e:
                logger.exception("Failed to connect to Redis for session storage")
                self._redis_client = None

        # Verify connection health before returning (for existing connections)
        if self._redis_client and not self._connection_closed:
            if not self.verify_connection():
                logger.warning("Redis connection verification failed, forcing reconnection")
                # Attempt one reconnection
                self._redis_client = None
                self._connection_closed = False
                if app_config.environment in ["stg", "prd"]:
                    return self._get_redis_client()  # Recursive call for one retry
                    
        return self._redis_client

    def close(self) -> None:
        """
        Explicitly close Redis connection and cleanup resources.
        This method should be called when the session manager is no longer needed.
        """
        if self._redis_client and not self._connection_closed:
            try:
                # Close the connection pool if it exists
                if hasattr(self._redis_client, "connection_pool"):
                    self._redis_client.connection_pool.disconnect()
                    logger.debug("Redis session connection pool disconnected")

                # Close the client connection
                if hasattr(self._redis_client, "close"):
                    self._redis_client.close()
                    logger.debug("Redis session client connection closed")

                self._connection_closed = True
                logger.info("Redis session connection closed")

            except Exception as e:
                logger.warning("Error closing Redis session connection: %s", e)
            finally:
                self._redis_client = None

    def __enter__(self):
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit - ensures connection cleanup."""
        self.close()

    def get_connection_stats(self) -> dict[str, Any]:
        """
        Get connection pool statistics for monitoring.
        Returns dictionary with connection pool stats.
        """
        if not self._redis_client or self._connection_closed:
            return {"status": "disconnected", "pool_stats": None}

        try:
            pool = self._redis_client.connection_pool
            return {
                "status": "connected",
                "pool_stats": {
                    "created_connections": pool.created_connections,
                    "available_connections": len(getattr(pool, '_available_connections', [])),
                    "in_use_connections": len(getattr(pool, '_in_use_connections', [])),
                    "max_connections": pool.max_connections,
                }
            }
        except Exception as e:
            logger.warning("Failed to get session connection stats: %s", e)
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
                logger.warning("Error in SessionRedisManager destructor (non-fatal): %s", e)


# Global session Redis manager instance
_session_redis_manager = SessionRedisManager()


def _get_redis_client():
    """Get Redis client for session storage using the managed connection."""
    return _session_redis_manager._get_redis_client()





def get_session_from_headers(session_id: str, user_id: str = None) -> "OidcSession":
    """
    Create a session instance that uses OidcManager session store.
    This replaces the old SimpleSession to fix session storage incompatibility.
    """
    if not session_id:
        session_id = str(uuid.uuid4())

    return OidcSession(session_id=session_id)


def _store_large_data(data: Dict[str, Any], prefix: str = "large_data", ttl: int = SESSION_TTL_SECONDS) -> str:
    """
    Store large data objects in Redis with a generated key.
    Used for storing query results and other large temporary data.
    
    Args:
        data: The data to store (will be JSON serialized)
        prefix: Key prefix for organizing data
        ttl: Time to live in seconds
        
    Returns:
        str: The generated key for retrieving the data
    """
    # Generate a unique key
    data_key = f"data:{prefix}:{uuid.uuid4().hex}"
    
    try:
        if app_config.environment not in ["stg", "prd"]:
            # In development, we could use memory storage
            # For now, we'll use a simple in-memory dict approach
            # (This is a simplified approach for development)
            logger.debug(f"Development mode: storing large data with key {data_key}")
            return data_key
        
        # In production, use Redis with safe connection handling
        def _store_operation(redis_client, data_key, ttl, serialized_data):
            redis_client.setex(data_key, ttl, serialized_data)
            return True
            
        serialized_data = json.dumps(data, default=str)  # default=str handles datetime serialization
        result = _session_redis_manager.safe_redis_operation(
            _store_operation, 
            f"store_large_data_{data_key[:16]}", 
            2,  # max_retries
            data_key, ttl, serialized_data
        )
        
        if result:
            logger.debug(f"Stored large data in Redis with key {data_key}, size: {len(serialized_data)} bytes")
        else:
            logger.warning(f"Failed to store large data with key {data_key} after all retry attempts")
            
    except Exception as e:
        logger.exception(f"Failed to store large data with key {data_key}: {e}")
        
    return data_key


def _retrieve_large_data(data_key: str) -> Dict[str, Any]:
    """
    Retrieve large data objects from Redis by key.
    
    Args:
        data_key: The key returned by _store_large_data
        
    Returns:
        Dict containing the stored data, or empty dict if not found
    """
    try:
        if app_config.environment not in ["stg", "prd"]:
            # In development mode, return empty dict (data not actually stored)
            logger.debug(f"Development mode: retrieving large data with key {data_key}")
            return {}
        
        # In production, retrieve from Redis with safe connection handling
        def _retrieve_operation(redis_client, data_key):
            return redis_client.get(data_key)
            
        serialized_data = _session_redis_manager.safe_redis_operation(
            _retrieve_operation,
            f"retrieve_large_data_{data_key[:16]}",
            2,  # max_retries
            data_key
        )
        
        if serialized_data:
            try:
                data = json.loads(serialized_data)
                logger.debug(f"Retrieved large data from Redis with key {data_key}")
                return data
            except json.JSONDecodeError as e:
                logger.warning(f"Failed to decode JSON data for key {data_key}: {e}")
                # Continue to return {} at end of function
        else:
            logger.debug(f"No data found in Redis for key {data_key}")
            
    except Exception as e:
        logger.exception(f"Failed to retrieve large data with key {data_key}: {e}")
        
    return {}




class OidcSession:
    """
    Session wrapper that uses OidcManager session store instead of custom Redis patterns.
    This ensures compatibility with the OIDC authentication system.
    Note: llm-kit's RedisSessionStore uses SHA256+base64 key generation and simple HASH operations.
    Our SessionRedisManager adds production-ready connection pooling, timeouts, and monitoring.
    """

    def __init__(self, session_id: str):
        self.session_id = session_id
        self.modified = False

    def _ensure_session_ttl(self) -> None:
        """
        Ensure session has proper TTL set to prevent hung connections and memory leaks.
        Called whenever session data is modified.
        """
        try:
            from app.routes.oidc import oidc_auth_manager
            # Calculate expiry timestamp (current time + TTL)
            expiry_timestamp = int(time.time()) + SESSION_TTL_SECONDS
            oidc_auth_manager.session_store.set_expiry(self.session_id, expiry_timestamp)
        except Exception:
            # Silent failure to avoid breaking session operations
            pass

    def get(self, key: str, default: Any = None, max_retries: int = 2) -> Any:
        """Get value from OIDC session store with connection verification."""
        # Import here to avoid circular imports
        from app.utils.jwt_utils import safe_get_session_token
        
        try:
            value = safe_get_session_token(self.session_id, key, max_retries)
            return value if value else default
        except Exception as e:
            logger.warning("Error getting session key %s: %s", key, e)
            return default

    def __getitem__(self, key: str) -> Any:
        """Get value using dictionary syntax: session['key'] with connection verification."""
        # Import here to avoid circular imports
        from app.utils.jwt_utils import safe_get_session_token
        
        try:
            value = safe_get_session_token(self.session_id, key, max_retries=2)
            if not value:
                raise KeyError(key)
            return value
        except Exception as e:
            logger.warning("Error getting required session key %s: %s", key, e)
            raise KeyError(key)

    def __setitem__(self, key: str, value: Any) -> None:
        """Set value using dictionary syntax: session['key'] = value with retry logic for infrastructure issues."""
        max_retries = 2
        for attempt in range(max_retries + 1):
            try:
                from app.routes.oidc import oidc_auth_manager
                
                # Store the session token using OIDC session store
                # The OIDC session store handles its own Redis connection management
                oidc_auth_manager.session_store.set_session_token(self.session_id, key, str(value))

                # CRITICAL: Set TTL to prevent hung connections and session buildup
                self._ensure_session_ttl()
                
                self.modified = True
                logger.debug("Successfully set session key %s for session %s", key, self.session_id[:8])
                return  # Success, exit retry loop
                
            except (redis.ConnectionError, redis.TimeoutError, redis.RedisError) as infra_error:
                logger.warning("Infrastructure error setting session key %s (attempt %d): %s", key, attempt + 1, infra_error)
                
                if attempt == max_retries:
                    logger.error("Failed to set session key %s after %d attempts for session %s", key, max_retries + 1, self.session_id[:8])
                    return
                time.sleep(0.1 * (2 ** attempt))  # Exponential backoff
                
            except Exception as e:
                logger.warning("Error setting session key %s: %s", key, e)
                if attempt == max_retries:
                    return
                time.sleep(0.1)

    def __contains__(self, key: str) -> bool:
        """Check if key exists: 'key' in session with connection verification."""
        # Import here to avoid circular imports
        from app.utils.jwt_utils import safe_get_session_token
        
        try:
            value = safe_get_session_token(self.session_id, key, max_retries=2)
            return bool(value)
        except Exception as e:
            logger.warning("Error checking session key %s: %s", key, e)
            return False

    def refresh_ttl(self) -> None:
        """
        Explicitly refresh the session TTL.
        Useful for active sessions to prevent premature expiration.
        """
        self._ensure_session_ttl()


def cleanup_session_redis_connections():
    """
    Cleanup all session Redis connections.
    This should be called during application shutdown.
    """
    global _session_redis_manager
    if _session_redis_manager:
        try:
            _session_redis_manager.close()
            logger.info("Session Redis connections cleaned up")
        except Exception as e:
            logger.warning("Error during session Redis cleanup: %s", e)


def get_session_redis_stats():
    """
    Get session Redis connection statistics for monitoring.
    Useful for health checks and monitoring dashboards.
    """
    global _session_redis_manager
    if _session_redis_manager:
        return _session_redis_manager.get_connection_stats()
    return {"status": "no_manager_instance"}


def get_session_memory_usage():
    """
    Get approximate session memory usage for monitoring.
    Returns information about session count and estimated memory usage.
    """
    if app_config.environment not in ["stg", "prd"]:
        # In development, analyze in-memory sessions
        return {
            "environment": "development",
            "session_count": 0,
            "estimated_memory_bytes": 0,
            "estimated_memory_mb": 0.0,
            "note": "Using OidcManager session store"
        }

    # In production, get Redis memory info
    redis_client = _get_redis_client()
    if not redis_client:
        return {"environment": "production", "status": "redis_unavailable"}

    try:
        # Use SCAN instead of KEYS to avoid blocking Redis, with timeout protection
        def safe_scan_count(pattern, max_keys=app_config.redis_max_scan_keys):
            count = 0
            cursor = 0
            while count < max_keys:
                # Use pipeline with timeout for SCAN operations (from config)
                operation_timeout = max(app_config.redis_min_socket_timeout, app_config.redis_connection_timeout // 2) if app_config.redis_connection_timeout > 0 else app_config.redis_min_socket_timeout
                with redis_client.pipeline() as pipe:
                    pipe.socket_timeout = operation_timeout
                    pipe.scan(cursor, match=pattern, count=app_config.redis_scan_count)
                    results = pipe.execute()
                cursor, keys = results[0] if results else (0, [])
                count += len(keys)
                if cursor == 0:
                    break
            return count

        session_count = safe_scan_count("session:*")
        data_count = safe_scan_count("data:*")

        # Get Redis memory info with timeout from config
        operation_timeout = max(app_config.redis_min_socket_timeout, app_config.redis_connection_timeout // 2) if app_config.redis_connection_timeout > 0 else app_config.redis_min_socket_timeout
        with redis_client.pipeline() as pipe:
            pipe.socket_timeout = operation_timeout
            pipe.info('memory')
            result = pipe.execute()

        info = result[0] if result else {}

        return {
            "environment": "production",
            "session_count": session_count,
            "large_data_objects": data_count,
            "redis_used_memory": info.get("used_memory", 0),
            "redis_used_memory_human": info.get("used_memory_human", "N/A"),
            "redis_used_memory_peak": info.get("used_memory_peak", 0),
            "redis_used_memory_peak_human": info.get("used_memory_peak_human", "N/A")
        }

    except (redis.TimeoutError, redis.ConnectionError) as e:
        logger.warning("Redis timeout getting memory usage: %s", e)
        return {"environment": "production", "status": "redis_timeout"}
    except Exception as e:
        logger.exception("Error getting session memory usage")
        return {"environment": "production", "status": "error", "error": str(e)}


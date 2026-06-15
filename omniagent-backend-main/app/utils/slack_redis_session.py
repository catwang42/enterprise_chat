import logging

from app.core.config import app_config

logger = logging.getLogger(__name__)

# Redis-backed thread session mapping for conversation continuity across pods
_THREAD_SESSION_KEY_PREFIX = "analytics_portal:slack:thread:"
_THREAD_AGENT_KEY_PREFIX = "analytics_portal:slack:thread_agent:"
_SESSION_OWNER_KEY_PREFIX = "analytics_portal:slack:session_owner:"
_THREAD_SESSION_TTL_S = 7 * 24 * 3600  # 7 days

_slack_redis_client = None


def _reset_slack_redis_client() -> None:
    """Drop the cached client so the next use reconnects (recover from dead connections)."""
    global _slack_redis_client
    _slack_redis_client = None


def _get_slack_redis():
    """Return the shared Redis client singleton, creating it on first call."""
    global _slack_redis_client
    if _slack_redis_client is None:
        import redis.asyncio as _redis

        kwargs = dict(
            host=app_config.redis_host,
            port=app_config.redis_port,
            socket_connect_timeout=3,
            socket_timeout=3,
            decode_responses=True,
        )
        if app_config.redis_use_cluster:
            from redis.asyncio.cluster import RedisCluster as _AsyncRedisCluster
            _slack_redis_client = _AsyncRedisCluster(**kwargs)
        else:
            _slack_redis_client = _redis.Redis(**kwargs)
    return _slack_redis_client


async def _get_thread_session(thread_ts: str) -> str | None:
    """Get the agent session_id for a Slack thread from Redis.

    Returns:
        session_id  — found in Redis
        ""          — key absent (genuine first mention in thread)
        None        — Redis error (caller should skip thread-context injection)
    """
    try:
        client = _get_slack_redis()
        val = await client.get(f"{_THREAD_SESSION_KEY_PREFIX}{thread_ts}")
        if val:
            logger.debug(
                "Slack thread session lookup thread_ts=%s outcome=hit session_id=%s",
                thread_ts,
                val,
            )
        else:
            logger.info(
                "Slack thread session lookup thread_ts=%s outcome=miss (no Redis mapping)",
                thread_ts,
            )
        return val or ""
    except Exception:
        _reset_slack_redis_client()
        logger.warning(
            "Redis unavailable for thread session lookup (thread_ts=%s outcome=redis_error)",
            thread_ts,
        )
        return None


async def _set_thread_session(thread_ts: str, session_id: str) -> None:
    """Store the agent session_id for a Slack thread in Redis with TTL."""
    try:
        client = _get_slack_redis()
        await client.set(
            f"{_THREAD_SESSION_KEY_PREFIX}{thread_ts}",
            session_id,
            ex=_THREAD_SESSION_TTL_S,
        )
    except Exception:
        _reset_slack_redis_client()
        logger.warning("Redis unavailable for thread session store: %s", thread_ts)


async def _get_thread_agent_type(thread_ts: str) -> str | None:
    """Get the routed ``agent_type`` for a Slack thread from Redis.

    Returns:
        agent_type — non-empty string when cached
        ``""`` — key absent (new thread or not yet set)
        ``None`` — Redis error
    """
    try:
        client = _get_slack_redis()
        val = await client.get(f"{_THREAD_AGENT_KEY_PREFIX}{thread_ts}")
        return val or ""
    except Exception:
        _reset_slack_redis_client()
        logger.warning("Redis unavailable for thread agent lookup: %s", thread_ts)
        return None


async def _set_thread_agent_type(thread_ts: str, agent_type: str) -> None:
    """Store the routed tile ``agent_type`` for a Slack thread in Redis with TTL."""
    try:
        client = _get_slack_redis()
        await client.set(
            f"{_THREAD_AGENT_KEY_PREFIX}{thread_ts}",
            agent_type,
            ex=_THREAD_SESSION_TTL_S,
        )
    except Exception:
        _reset_slack_redis_client()
        logger.warning("Redis unavailable for thread agent store: %s", thread_ts)


async def _get_cached_session_owner(session_id: str) -> str | None:
    """Return OIDC owner user_id for this agent session from Redis, or None if miss/error."""
    try:
        client = _get_slack_redis()
        val = await client.get(f"{_SESSION_OWNER_KEY_PREFIX}{session_id}")
        return val or None
    except Exception:
        _reset_slack_redis_client()
        logger.warning("Redis unavailable for session owner lookup: %s", session_id)
        return None


async def _set_cached_session_owner(session_id: str, owner_user_id: str) -> None:
    """Cache session owner for handle_message (avoids DB on every thread reply)."""
    if not owner_user_id:
        return
    try:
        client = _get_slack_redis()
        await client.set(
            f"{_SESSION_OWNER_KEY_PREFIX}{session_id}",
            owner_user_id,
            ex=_THREAD_SESSION_TTL_S,
        )
    except Exception:
        _reset_slack_redis_client()
        logger.warning("Redis unavailable for session owner store: %s", session_id)

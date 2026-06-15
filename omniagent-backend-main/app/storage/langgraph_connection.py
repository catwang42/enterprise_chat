"""
Custom LangGraph connection using checkpoint_data column instead of checkpoint.
This implementation works around reserved word restrictions while maintaining LangGraph compatibility.

SUSTAINABILITY NOTES:
- This custom checkpointer overrides hardcoded SQL queries in LangGraph
- Monitor LangGraph updates for new SQL queries that reference 'checkpoint' column
- Test thoroughly with each LangGraph version update

RESILIENCE NOTES:
- ResilientPostgresSaver wraps the checkpointer with retry logic
- Handles transient connection failures automatically
- Prevents silent checkpoint loss due to DB connection issues
"""

import asyncio
import logging
import re
from functools import wraps
from typing import Any, Optional, Sequence

from langgraph.checkpoint.base import (
    ChannelVersions,
    Checkpoint,
    CheckpointMetadata,
    CheckpointTuple,
)
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg import AsyncConnection, OperationalError
from psycopg_pool import AsyncConnectionPool

logger = logging.getLogger(__name__)


# Retry configuration
DEFAULT_MAX_RETRIES = 3
DEFAULT_RETRY_DELAY = 0.5  # seconds
DEFAULT_MAX_RETRY_DELAY = 2.0  # seconds


def _is_retryable_error(error: Exception) -> bool:
    """Check if an error is retryable (transient connection issue)."""
    retryable_types = (
        OperationalError,
        ConnectionError,
        ConnectionResetError,
        BrokenPipeError,
        TimeoutError,
    )

    if isinstance(error, retryable_types):
        return True

    # Check error message for common transient issues
    error_msg = str(error).lower()
    retryable_messages = [
        "connection",
        "timeout",
        "temporarily unavailable",
        "too many clients",
        "connection refused",
        "connection reset",
        "broken pipe",
        "pool exhausted",
    ]

    return any(msg in error_msg for msg in retryable_messages)


class ResilientPostgresSaver:
    """
    Resilient wrapper for PostgreSQL checkpoint saver with automatic retry logic.

    This wrapper handles transient connection failures by:
    1. Retrying failed operations with exponential backoff
    2. Reconnecting on persistent failures
    3. Logging retry attempts for monitoring

    Usage:
        async with ResilientPostgresSaver(
            CustomAsyncPostgresSaver.from_conn_string(url),
            conn_string=url,
        ) as checkpointer:
            state = await checkpointer.aget(config)

    Based on: https://samir00.medium.com/production-proof-persistence-auto-reconnect-postgres-for-langgraph-33dc85b3f4b1
    """

    def __init__(
        self,
        checkpointer_cm: AsyncPostgresSaver,
        conn_string: str,
        max_retries: int = DEFAULT_MAX_RETRIES,
        retry_delay: float = DEFAULT_RETRY_DELAY,
        max_retry_delay: float = DEFAULT_MAX_RETRY_DELAY,
    ):
        """
        Initialize the resilient wrapper.

        Args:
            checkpointer_cm: The underlying checkpointer context manager (from from_conn_string)
            conn_string: Connection string for reconnection
            max_retries: Maximum number of retry attempts
            retry_delay: Initial delay between retries (seconds)
            max_retry_delay: Maximum delay between retries (seconds)
        """
        self._checkpointer_cm = checkpointer_cm  # The context manager
        self._checkpointer = None  # Will be set after __aenter__
        self._conn_string = conn_string
        self._max_retries = max_retries
        self._retry_delay = retry_delay
        self._max_retry_delay = max_retry_delay
        self._retry_count = 0  # For metrics
        self._total_retries = 0  # Cumulative retry count

    async def _execute_with_retry(self, operation_name: str, operation, *args, **kwargs):
        """
        Execute an operation with retry logic.

        Args:
            operation_name: Name of the operation (for logging)
            operation: Async callable to execute
            *args, **kwargs: Arguments to pass to the operation

        Returns:
            Result of the operation

        Raises:
            Exception: If all retries are exhausted
        """
        last_error = None

        for attempt in range(self._max_retries):
            try:
                result = await operation(*args, **kwargs)

                # Log successful retry recovery
                if attempt > 0:
                    logger.info(
                        f"Checkpointer {operation_name} succeeded on attempt {attempt + 1} "
                        f"(recovered from transient failure)"
                    )

                return result

            except Exception as error:
                last_error = error

                # Check if error is retryable
                if not _is_retryable_error(error):
                    logger.error(
                        f"Checkpointer {operation_name} failed with non-retryable error: {error}"
                    )
                    raise

                # Calculate delay with exponential backoff
                delay = min(
                    self._retry_delay * (2 ** attempt),
                    self._max_retry_delay
                )

                self._retry_count += 1
                self._total_retries += 1

                if attempt < self._max_retries - 1:
                    logger.warning(
                        f"Checkpointer {operation_name} failed (attempt {attempt + 1}/{self._max_retries}), "
                        f"retrying in {delay:.1f}s: {error}"
                    )
                    await asyncio.sleep(delay)

                    # Try to reconnect on connection errors
                    if attempt >= 1:  # Reconnect after 2nd failure
                        await self._try_reconnect()
                else:
                    logger.error(
                        f"Checkpointer {operation_name} failed after {self._max_retries} attempts: {error}"
                    )

        # All retries exhausted
        raise RuntimeError(
            f"Checkpointer {operation_name} failed after {self._max_retries} attempts. "
            f"Last error: {last_error}"
        )

    async def _try_reconnect(self):
        """Attempt to reconnect the checkpointer."""
        try:
            # Close existing connection if possible
            try:
                await self._checkpointer_cm.__aexit__(None, None, None)
            except Exception:
                pass  # Ignore errors during cleanup

            # Create a new checkpointer context manager and enter it
            new_checkpointer_cm = CustomAsyncPostgresSaver.from_conn_string(self._conn_string)
            self._checkpointer_cm = new_checkpointer_cm
            self._checkpointer = await new_checkpointer_cm.__aenter__()
            logger.info("Checkpointer reconnected successfully")
        except Exception as reconnect_error:
            logger.warning(f"Checkpointer reconnection failed: {reconnect_error}")

    # Wrap all checkpointer methods

    async def aget(self, config: dict) -> Optional[CheckpointTuple]:
        """Get checkpoint with retry logic.

        Returns None instead of raising if all retries fail, allowing
        the caller to recover from conversation_messages table.
        """
        try:
            return await self._execute_with_retry(
                "aget",
                self._checkpointer.aget,
                config
            )
        except Exception as e:
            # Return None to allow graceful degradation via conversation_messages recovery
            logger.warning(f"Checkpointer aget failed after retries, returning None for recovery: {e}")
            return None

    async def aput(
        self,
        config: dict,
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: ChannelVersions,
    ) -> dict:
        """Put checkpoint with retry logic.

        Returns empty dict instead of raising if all retries fail.
        Messages are also stored in conversation_messages table, so
        recovery can happen on next read.
        """
        try:
            return await self._execute_with_retry(
                "aput",
                self._checkpointer.aput,
                config,
                checkpoint,
                metadata,
                new_versions,
            )
        except Exception as e:
            logger.warning(f"Checkpointer aput failed after retries, checkpoint not saved: {e}")
            return {}

    async def aput_writes(
        self,
        config: dict,
        writes: Sequence[tuple[str, Any]],
        task_id: str,
        task_path: str = "",
    ) -> None:
        """Put writes with retry logic.

        Logs warning instead of raising if all retries fail.
        """
        try:
            return await self._execute_with_retry(
                "aput_writes",
                self._checkpointer.aput_writes,
                config,
                writes,
                task_id,
                task_path,
            )
        except Exception as e:
            logger.warning(f"Checkpointer aput_writes failed after retries: {e}")

    async def alist(self, config: dict, **kwargs):
        """List checkpoints with retry logic."""
        return await self._execute_with_retry(
            "alist",
            self._checkpointer.alist,
            config,
            **kwargs
        )

    def get_retry_stats(self) -> dict:
        """Get retry statistics for monitoring."""
        return {
            "current_retry_count": self._retry_count,
            "total_retries": self._total_retries,
            "max_retries_per_operation": self._max_retries,
        }

    # Async context manager protocol
    async def __aenter__(self):
        """Enter the async context manager."""
        self._checkpointer = await self._checkpointer_cm.__aenter__()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Exit the async context manager."""
        result = await self._checkpointer_cm.__aexit__(exc_type, exc_val, exc_tb)
        self._checkpointer = None
        return result

    # Delegate other attributes to the underlying checkpointer
    def __getattr__(self, name: str):
        """Delegate unknown attributes to the underlying checkpointer."""
        if self._checkpointer is None:
            raise RuntimeError(
                "Checkpointer not initialized. Use 'async with' context manager."
            )
        return getattr(self._checkpointer, name)


class CustomAsyncPostgresSaver(AsyncPostgresSaver):
    """
    Custom AsyncPostgresSaver that uses checkpoint_data column
    instead of checkpoint column to work around reserved word restrictions.
    This maintains compatibility with production database schema.
    
    MAINTENANCE WARNING:
    This class overrides SQL queries from LangGraph. When updating LangGraph:
    1. Check for new SQL attributes that reference 'checkpoint' column
    2. Update _setup_custom_sql() method if needed
    3. Test thoroughly in staging environment
    """

    def __init__(self, conn: AsyncConnection | AsyncConnectionPool[AsyncConnection], **kwargs):
        # Pass all kwargs to parent class to handle serde and other parameters
        super().__init__(conn, **kwargs)

        # Log current LangGraph version and SQL attributes for monitoring
        self._log_sql_attributes_for_monitoring()

        # Override all SQL queries to use checkpoint_data instead of checkpoint
        self._setup_custom_sql()

        # Validate that we've overridden all relevant SQL queries
        self._validate_sql_overrides()

    def _log_sql_attributes_for_monitoring(self):
        """
        Log SQL-related attributes that may need override.
        This helps detect when LangGraph adds new SQL queries.
        """
        # Check for SQL attributes that reference 'checkpoint' column (not checkpoint_data, etc.)
        for attr_name in dir(self):
            if "SQL" in attr_name.upper():
                attr_value = getattr(self, attr_name)
                if isinstance(attr_value, str):
                    if "checkpoint" in attr_value.lower() and "checkpoint_" not in attr_value.lower():
                        logger.warning(f"SQL attribute '{attr_name}' references 'checkpoint' column - may need override")

    def _setup_custom_sql(self):
        """Override SQL queries to use checkpoint_data instead of checkpoint column."""

        # Override SELECT query to map checkpoint_data -> checkpoint
        self.SELECT_SQL = """
select
    thread_id,
    checkpoint_data as checkpoint,
    checkpoint_ns,
    checkpoint_id,
    parent_checkpoint_id,
    metadata,
    (
        select array_agg(array[bl.channel::bytea, bl.type::bytea, bl.blob])
        from jsonb_each_text(checkpoint_data -> 'channel_versions')
        inner join checkpoint_blobs bl
            on bl.thread_id = checkpoints.thread_id
            and bl.checkpoint_ns = checkpoints.checkpoint_ns
            and bl.channel = jsonb_each_text.key
            and bl.version = jsonb_each_text.value
    ) as channel_values,
    (
        select
        array_agg(array[cw.task_id::text::bytea, cw.channel::bytea, cw.type::bytea, cw.blob] order by cw.task_id, cw.idx)
        from checkpoint_writes cw
        where cw.thread_id = checkpoints.thread_id
            and cw.checkpoint_ns = checkpoints.checkpoint_ns
            and cw.checkpoint_id = checkpoints.checkpoint_id
    ) as pending_writes,
    (
        select array_agg(array[cw.type::bytea, cw.blob] order by cw.task_path, cw.task_id, cw.idx)
        from checkpoint_writes cw
        where cw.thread_id = checkpoints.thread_id
            and cw.checkpoint_ns = checkpoints.checkpoint_ns
            and cw.checkpoint_id = checkpoints.parent_checkpoint_id
            and cw.channel = '__pregel_tasks'
    ) as pending_sends
from checkpoints
        """

        # Override UPSERT query to use checkpoint_data
        self.UPSERT_CHECKPOINTS_SQL = """
    INSERT INTO checkpoints (thread_id, checkpoint_ns, checkpoint_id, parent_checkpoint_id, checkpoint_data, metadata)
    VALUES (%s, %s, %s, %s, %s, %s)
    ON CONFLICT (thread_id, checkpoint_ns, checkpoint_id)
    DO UPDATE SET
        checkpoint_data = EXCLUDED.checkpoint_data,
        metadata = EXCLUDED.metadata;
        """

        # Other SQL queries don't reference the checkpoint column, so they can stay as-is

    def _validate_sql_overrides(self):
        """
        Validate that we haven't missed any SQL queries that reference 'checkpoint' column.
        This is a safety check to detect issues after LangGraph updates.
        """
        potentially_problematic = []

        for attr_name in dir(self):
            if "SQL" in attr_name.upper():
                attr_value = getattr(self, attr_name)
                if isinstance(attr_value, str):
                    # Check for references to 'checkpoint' column (but not checkpoint_data, checkpoint_ns, etc.)
                    if re.search(r"\bcheckpoint\b", attr_value.lower()):
                        # Check if we've properly overridden this
                        if "checkpoint_data" not in attr_value.lower():
                            potentially_problematic.append(attr_name)

        if potentially_problematic:
            logger.warning(f"SQL attributes that may need override review: {potentially_problematic}")
            for attr in potentially_problematic:
                attr_value = getattr(self, attr)
                logger.warning(f"{attr}: {attr_value[:100]}...")
        else:
            logger.info("SQL override validation passed - no problematic queries detected")


def get_langgraph_checkpointer() -> CustomAsyncPostgresSaver:
    """
    Create and return a custom checkpointer instance that works with checkpoint_data column.
    """
    try:
        from app.storage.connection import get_connection_pool

        conn_pool = get_connection_pool()
        checkpointer = CustomAsyncPostgresSaver(conn_pool)

        logger.info("LangGraph checkpointer created successfully with checkpoint_data column support")
        return checkpointer

    except Exception as e:
        logger.error(f"Failed to create LangGraph checkpointer: {e}")
        raise

"""
Audit Service for Top40 Scorecard
Provides field-level change tracking with separate transaction handling.

Migration: 064_create_top40_audit_history_tables.sql
"""

import logging
from datetime import datetime
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.apps.non_chat.top40.audit_config import (
    SOURCE_MANUAL,
    should_skip_audit_logging,
    should_track_field,
)
from app.storage.connection import SessionLocal
from app.storage.models import (
    TopxInitiativesHistory,
    TopxSuccessMetricsActualsHistory,
    TopxSuccessMetricsHistory,
)

logger = logging.getLogger(__name__)


def log_field_change(
    table_name: str,
    record_id: int,
    field_name: str,
    old_value: Any,
    new_value: Any,
    changed_by: str,
    source: str = SOURCE_MANUAL,
    initiative_id: Optional[int] = None,
    period: Optional[str] = None,
) -> bool:
    """
    Log a field change to the appropriate audit history table.

    Uses a SEPARATE transaction so that audit logging failures do not
    block the main update operation.

    Args:
        table_name: Table being updated ('top40_initiatives', 'top40_metrics', 'top40_success_metrics')
        record_id: ID of the record being updated
        field_name: Name of the field that changed
        old_value: Previous value (None if newly created)
        new_value: New value (None if cleared)
        changed_by: Username from get_current_user_info() (NOT email)
        source: Update source ('manual', 'midas', 'import', 'automated')
        initiative_id: Initiative ID for denormalized queries (required for metrics/actuals)
        period: Period string 'YYYY-MM' (required for actuals)

    Returns:
        True if audit log was successfully created, False otherwise
    """
    # Skip if field is not tracked
    if not should_track_field(table_name, field_name):
        logger.debug(f"[TopX] Audit: Skipping untracked field {table_name}.{field_name}")
        return False

    # Skip if value didn't actually change
    if old_value == new_value:
        logger.debug(f"[TopX] Audit: Skipping unchanged field {table_name}.{field_name}")
        return False

    # Skip Midas automated updates and monthly refresh automated clearing
    if should_skip_audit_logging(source=source, changed_by=changed_by):
        logger.debug(
            f"[TopX] Audit: Skipping automated update for {table_name}.{field_name} "
            f"(source={source}, changed_by={changed_by})"
        )
        return False

    # Convert values to strings, preserving None as actual NULL (not string "NULL")
    old_str = str(old_value) if old_value is not None else None
    new_str = str(new_value) if new_value is not None else None

    # Use separate database session for audit logging
    # This ensures audit failures don't block the main transaction
    audit_db = SessionLocal()
    try:
        # Insert into appropriate history table
        if table_name == "top40_initiatives":
            history_entry = TopxInitiativesHistory(
                initiative_id=record_id,
                field_name=field_name,
                old_value=old_str,
                new_value=new_str,
                changed_by=changed_by,
                changed_at=datetime.utcnow(),
                source=source,
            )
            audit_db.add(history_entry)

        elif table_name == "top40_metrics":
            if initiative_id is None:
                logger.error(
                    f"[TopX] Audit: initiative_id required for {table_name}.{field_name}"
                )
                return False

            history_entry = TopxSuccessMetricsHistory(
                metric_id=record_id,
                initiative_id=initiative_id,
                field_name=field_name,
                old_value=old_str,
                new_value=new_str,
                changed_by=changed_by,
                changed_at=datetime.utcnow(),
                source=source,
            )
            audit_db.add(history_entry)

        elif table_name == "top40_success_metrics":
            if initiative_id is None or period is None:
                logger.error(
                    f"[TopX] Audit: initiative_id and period required for {table_name}.{field_name}"
                )
                return False

            history_entry = TopxSuccessMetricsActualsHistory(
                metric_id=record_id,
                initiative_id=initiative_id,
                period=period,
                field_name=field_name,
                old_value=old_str,
                new_value=new_str,
                changed_by=changed_by,
                changed_at=datetime.utcnow(),
                source=source,
            )
            audit_db.add(history_entry)

        else:
            logger.warning(f"[TopX] Audit: Unknown table {table_name}")
            return False

        # Commit the audit log in its own transaction
        audit_db.commit()
        logger.info(
            f"[TopX] Audit: Logged change to {table_name}.{field_name} "
            f"by {changed_by} (record_id={record_id})"
        )
        return True

    except Exception as e:
        # Log error but don't raise - audit failures should not block main updates
        logger.error(
            f"[TopX] Audit: Failed to log change to {table_name}.{field_name}: {e}",
            exc_info=True,
        )
        audit_db.rollback()
        return False

    finally:
        # Always close the separate audit session
        audit_db.close()


def log_bulk_field_changes(
    table_name: str,
    record_id: int,
    field_changes: dict[str, tuple[Any, Any]],
    changed_by: str,
    source: str = SOURCE_MANUAL,
    initiative_id: Optional[int] = None,
    period: Optional[str] = None,
) -> dict[str, bool]:
    """
    Log multiple field changes for a single record update.

    Args:
        table_name: Table being updated
        record_id: ID of the record being updated
        field_changes: Dict mapping field_name -> (old_value, new_value)
        changed_by: Username from get_current_user_info()
        source: Update source
        initiative_id: Initiative ID for denormalized queries
        period: Period string for actuals

    Returns:
        Dict mapping field_name -> success status (True/False)
    """
    results = {}
    for field_name, (old_value, new_value) in field_changes.items():
        success = log_field_change(
            table_name=table_name,
            record_id=record_id,
            field_name=field_name,
            old_value=old_value,
            new_value=new_value,
            changed_by=changed_by,
            source=source,
            initiative_id=initiative_id,
            period=period,
        )
        results[field_name] = success

    return results

"""
Audit Trail Configuration for Top40 Scorecard
Defines which fields should be tracked in audit history tables.

Migration: 064_create_top40_audit_history_tables.sql
"""

# Frontend to Database field name mapping
# Frontend uses camelCase, database uses snake_case
# This mapping is used by API endpoints to translate queries
FRONTEND_TO_DB_FIELD_MAP = {
    # Initiative fields
    "impactHealthFlag": "impact_health_flag",
    "impactSummary": "impact_summary",
    # Metric definition fields
    "name": "metric_name",
    "baseline": "baseline",
    "target": "target",
    "midasMetricUrl": "midas_metric_url",
    # Actuals fields
    "actualValue": "actual_value",
    "actualFormatted": "actual_formatted",
    "expectedValue": "expected_value",
    "expectedFormatted": "expected_formatted",
}

# Reverse mapping: Database to Frontend field names (for API responses)
DB_TO_FRONTEND_FIELD_MAP = {v: k for k, v in FRONTEND_TO_DB_FIELD_MAP.items()}

# Fields to track for audit history (using database column names - snake_case)
TRACKED_FIELDS = {
    # Initiative-level fields
    "top40_initiatives": [
        "impact_health_flag",  # Monthly health status tracking
        "impact_summary",  # Impact narrative
    ],
    # Metric definition fields (from top40_metrics table)
    "top40_metrics": [
        "metric_name",  # Metric name changes
        "baseline",  # Baseline calibration
        "target",  # Target calibration
        "midas_metric_url",  # Data source URL changes
        "midas_metric_id",  # Primary metric ID changes
        "midas_secondary_url",  # Secondary Midas URL changes (migration 069)
        "midas_secondary_metric_id",  # Secondary metric ID changes (migration 069)
        "midas_dimensions_per_url",  # Per-URL dimension config changes (migration 069)
        "allow_multiple_midas_urls",  # Feature enable/disable (migration 069)
    ],
    # Period-based actuals (from top40_success_metrics table)
    # Only track MANUAL updates (source='manual'), skip Midas automated updates
    "top40_success_metrics": [
        "actual_value",  # Manual numeric actuals
        "actual_formatted",  # Manual text-based actuals (NA, TBD, etc.)
    ],
}


# Source types for audit logging
SOURCE_MANUAL = "manual"
SOURCE_MIDAS = "midas"
SOURCE_IMPORT = "import"
SOURCE_AUTOMATED = "automated"


def should_track_field(table_name: str, field_name: str) -> bool:
    """
    Check if a field should be tracked for audit history.

    Args:
        table_name: Name of the table (e.g., 'top40_initiatives')
        field_name: Name of the field (e.g., 'impact_health_flag')

    Returns:
        True if field should be tracked, False otherwise
    """
    tracked = TRACKED_FIELDS.get(table_name, [])
    return field_name in tracked


def should_skip_audit_logging(source: str = None, changed_by: str = None) -> bool:
    """
    Determine if audit logging should be skipped based on source and user context.

    Skip logging for:
    - Midas automated updates (source='midas')
    - Monthly refresh automated clearing (changed_by=None or source='automated')

    Args:
        source: Update source ('manual', 'midas', 'import', 'automated')
        changed_by: Username who made the change (None for automated processes)

    Returns:
        True if audit logging should be skipped, False otherwise
    """
    # Skip Midas automated updates
    if source == SOURCE_MIDAS:
        return True

    # Skip monthly refresh automated clearing
    if source == SOURCE_AUTOMATED or changed_by is None:
        return True

    return False

"""
Funnelytics Query Builder

This module contains the advanced query generation logic ported from the original
Funnelytics application, adapted to work with MCP Hubble instead of direct Presto connections.
"""

import logging
import re
from dataclasses import asdict, dataclass
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class TableConfig:
    """Configuration for source table schema.

    All expression fields should NOT include table alias (e.g., use 'pax' not 'funnel_table.pax').
    The query builder will add appropriate table aliases where needed.
    """
    table_name: str
    user_id_expr: str       # Expression for user ID (e.g., "COALESCE(TRY_CAST(dax as varchar), TRY_CAST(pax as varchar), mex)")  final output type = VARCHAR
    session_id_expr: str    # Expression for session ID (e.g., "sid")  final output type = VARCHAR
    timestamp_expr: str     # Expression for timestamp (e.g., "device_timestamp")  final output type = TIMESTAMP
    date_partition_expr: str  # Expression for date partition (e.g., "ingestion_date")  final output type = DATE
    scope_expr: str         # Expression for scope (e.g., "scope")  final output type = VARCHAR eg pax.track.geo
    state_expr: str         # Expression for state (e.g., "state")  final output type = VARCHAR eg streetsmart_home
    event_expr: str         # Expression for event (e.g., "event")  final output type = VARCHAR, eg pax.track.geo.map_click not map_click
    city_id_expr: str       # Expression for city ID (e.g., "TRY_CAST(city as INT)")  final output type = INT eg 6

    # Optional expressions (None = disable feature)
    ost_expr: str | None = None    # Expression for OS type (e.g., "ost") - None disables OST filtering  final output type = VARCHAR, eg 'Android'

    def to_dict(self) -> dict[str, Any]:
        """Convert TableConfig to dictionary for JSON serialization."""
        return asdict(self)

    @classmethod
    def from_dict(cls, config_dict: dict[str, Any]) -> "TableConfig":
        """Reconstruct TableConfig from dictionary (e.g., from JSON)."""
        return cls(**config_dict)


# =============================================================================
# TABLE CONFIGURATIONS
# =============================================================================

# Default table configuration for grab_x.track_events_v2
GRAB_X_CONFIG = TableConfig(
    table_name="grab_x.track_events_v2",
    user_id_expr="COALESCE(TRY_CAST(dax as varchar), TRY_CAST(pax as varchar), mex)",
    session_id_expr="sid",
    timestamp_expr="TRY_CAST(device_timestamp as TIMESTAMP)",
    date_partition_expr="TRY_CAST(ingestion_date as DATE)",
    scope_expr="scope",
    state_expr="state",
    event_expr="event",
    city_id_expr="TRY_CAST(city as INT)",
    ost_expr="ost"
)

# MoveIt Track Events table configuration
MOVEIT_CONFIG = TableConfig(
    table_name="x_moveit.track_events_v2",
    user_id_expr="COALESCE(TRY_CAST(dax as varchar), TRY_CAST(pax as varchar), mex)",
    session_id_expr="sid",
    timestamp_expr="TRY_CAST(device_timestamp as TIMESTAMP)",
    date_partition_expr="TRY_CAST(ingestion_date as DATE)",
    scope_expr="substr(scope, 7)",
    state_expr="state",
    event_expr="substr(event, 7)",
    city_id_expr="TRY_CAST(city as INT)",
    ost_expr="ost"
)

# Lookup dictionary for table configs by table name
TABLE_CONFIGS: dict[str, TableConfig] = {
    "grab_x.track_events_v2": GRAB_X_CONFIG,
    "x_moveit.track_events_v2": MOVEIT_CONFIG,
}


def get_table_config(table_name: str) -> TableConfig:
    """Get TableConfig by table name, defaults to GRAB_X_CONFIG if not found."""
    return TABLE_CONFIGS.get(table_name, GRAB_X_CONFIG)

class FunnelQueryBuilder:
    """Advanced query builder for funnel analysis."""
    PREDEFINED_PARTITIONS = {
        "",
        "overall",
        "country",
        "user_os",
        "predicted_current_affluence_segment",
        "pax_plat_lifecycle",
        "pax_segment",
    }
    # =========================================================================
    # BASE QUERY HELPERS
    # Used by: _build_base_query_cte() to construct the events_subset CTE
    # =========================================================================

    @staticmethod
    def _build_date_filter(start_date: str, end_date: str, table_config: TableConfig = GRAB_X_CONFIG) -> str:
        """Build date filter for partition column."""
        return f"funnel_table.funnel_date_partition BETWEEN DATE('{start_date}') AND DATE('{end_date}')"

    @staticmethod
    def _build_geographic_filters(country_code: str | None, city_name: str | None, end_date: str = None, city_names: list[str] | None = None, country_codes: list[str] | None = None, table_config: TableConfig = GRAB_X_CONFIG) -> tuple[str, str]:
        """Build geographic joins and filters based on table config."""
        # Build geo joins using aliased columns from funnel_table CTE
        geo_joins = """
        LEFT JOIN ocd_adw.d_city ON funnel_table.funnel_city_id = d_city.city_id
        LEFT JOIN ocd_adw.d_country ON d_city.country_id = d_country.country_id
        """

        geo_filters = ""

        # Handle country filtering - support both single and multiple countries
        if country_codes and len(country_codes) > 0:
            if len(country_codes) == 1:
                geo_filters += f" AND d_country.country_code = '{country_codes[0]}'"
            else:
                country_list = "', '".join(country_codes)
                geo_filters += f" AND d_country.country_code IN ('{country_list}')"
        elif country_code:
            # Backward compatibility for single country
            geo_filters += f" AND d_country.country_code = '{country_code}'"

        # Handle multiple cities (new functionality)
        if city_names and len(city_names) > 0:
            # Filter out empty city names
            valid_cities = [city.strip() for city in city_names if city and city.strip()]
            if valid_cities:
                if len(valid_cities) == 1:
                    # Single city - use LIKE for partial matching
                    geo_filters += f" AND LOWER(d_city.city_name) LIKE LOWER('%{valid_cities[0]}%')"
                else:
                    # Multiple cities - use IN clause for exact matching
                    city_list = "', '".join(valid_cities)
                    geo_filters += f" AND d_city.city_name IN ('{city_list}')"
        elif city_name and city_name.strip():
            # Backward compatibility - single city with LIKE
            city_name_clean = city_name.strip()
            geo_filters += f" AND LOWER(d_city.city_name) LIKE LOWER('%{city_name_clean}%')"

        return geo_joins, geo_filters

    @staticmethod
    def _build_partition_join_and_field(
        partition: str,
        end_date: str,
        table_config: TableConfig,
    ) -> tuple[str, str]:
        """Build partition-specific joins and partition expression."""
        partition_value = partition.strip() if partition and partition.strip() else "overall"
        partition_lower = partition_value.lower()

        if partition_lower == "country":
            return (
                "",
                "COALESCE(CAST(IF(d_country.country_code in ('SG', 'MY', 'ID', 'PH', 'TH', 'VN', 'MM', 'KH'), d_country.country_code, 'Other') AS VARCHAR), 'Unknown')",
            )

        if partition_lower == "user_os":
            return ("", "COALESCE(CAST(funnel_table.funnel_ost AS VARCHAR), 'Unknown')" if table_config.ost_expr else "'Overall'")

        if partition_lower == "predicted_current_affluence_segment":
            # CDP attribute partition (monthly snapshot).
            return (
                f"""
        LEFT JOIN persona.affluence_segment AS cdp_affluence
            ON funnel_table.funnel_user_id = TRY_CAST(cdp_affluence.passenger_id AS VARCHAR)
            AND date(cdp_affluence.__ref_date) = date_trunc('month', date('{end_date}'))
            AND predicted_current_affluence_segment IS NOT NULL
        """,
                "COALESCE(CAST(cdp_affluence.predicted_current_affluence_segment AS VARCHAR), 'Unknown')",
            )

        if partition_lower in ("pax_plat_lifecycle", "pax_segment"):
            # CDP attribute partition with country/vertical constraints for lifecycle consistency.
            # "pax_segment" is a UI alias that maps to the same engagement_lifecycle table.
            return (
                f"""
        LEFT JOIN persona.engagement_lifecycle AS cdp_lifecycle
            ON funnel_table.funnel_user_id = TRY_CAST(cdp_lifecycle.passenger_id AS VARCHAR)
            AND date(cdp_lifecycle.__ref_date) = date_trunc('month', date('{end_date}'))
            AND pax_plat_lifecycle IS NOT NULL
        """,
                "COALESCE(CAST(cdp_lifecycle.pax_plat_lifecycle AS VARCHAR), 'Unknown')",
            )

        # For non-predefined partition values, treat it as frontend-provided custom column.
        if partition_lower in FunnelQueryBuilder.PREDEFINED_PARTITIONS:
            return ("", "'Overall'")

        # Restrict to safe SQL identifiers (frontend also validates this).
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", partition_value):
            partition_expr = f"COALESCE(CAST(funnel_table.{partition_value} AS VARCHAR), 'Unknown')"
            return ("", partition_expr)

        return ("", "'Overall'")

    @staticmethod
    def _build_ost_filters(ost_type: str | None = None, os_types: list[str] | None = None, table_config: TableConfig = GRAB_X_CONFIG) -> str:
        """Build Operating System Type filters based on table config."""
        # If no OST expression configured, skip OST filtering entirely
        if not table_config.ost_expr:
            return ""

        # Handle multiple OS types (multi-selector)
        if os_types and len(os_types) > 0:
            valid_os_types = [os.strip().lower() for os in os_types if os and os.strip()]
            if valid_os_types:
                if len(valid_os_types) == 1:
                    return f" AND LOWER(funnel_table.funnel_ost) LIKE '%{valid_os_types[0]}%'"
                # Multiple OS types - use OR conditions
                os_conditions = [f"LOWER(funnel_table.funnel_ost) LIKE '%{os}%'" for os in valid_os_types]
                return f" AND ({' OR '.join(os_conditions)})"

        # Backward compatibility for single OS type (legacy)
        if ost_type and ost_type.strip():
            ost_type_clean = ost_type.strip().lower()
            return f" AND LOWER(funnel_table.funnel_ost) LIKE '%{ost_type_clean}%'"

        return ""

    @staticmethod
    def _collect_scopes_states_events(funnel_steps: list[dict[str, Any]]) -> tuple[set, set, set, bool]:
        """
        Collect all unique scopes, states, and events from funnel steps.

        Returns:
            tuple: (all_scopes, all_states, all_events, has_empty_state)
        """
        all_scopes = set()
        all_states = set()
        all_events = set()
        has_empty_state = False

        for step in funnel_steps:
            # Handle both old single-event format and new multi-event format
            if step.get("sourceEvents"):
                for event in step["sourceEvents"]:
                    all_scopes.add(event.get("scope"))
                    all_states.add(event.get("stateName"))
                    all_events.add(event.get("eventName"))
            else:
                all_scopes.add(step.get("sourceScope"))
                source_state = step.get("sourceStateName")
                if not source_state or source_state.strip() == "":
                    has_empty_state = True
                else:
                    all_states.add(source_state)
                all_events.add(step.get("sourceEventName"))

            if step.get("targetEvents"):
                for event in step["targetEvents"]:
                    all_scopes.add(event.get("scope"))
                    all_states.add(event.get("stateName"))
                    all_events.add(event.get("eventName"))
            else:
                all_scopes.add(step.get("targetScope"))
                target_state = step.get("targetStateName")
                if not target_state or target_state.strip() == "":
                    has_empty_state = True
                else:
                    all_states.add(target_state)
                all_events.add(step.get("targetEventName"))

        # Remove empty strings
        all_scopes = {s for s in all_scopes if s}
        all_events = {e for e in all_events if e and "." in e}

        return all_scopes, all_states, all_events, has_empty_state

    @staticmethod
    def _build_scope_filter(all_scopes: set, table_config: TableConfig) -> str:
        """Build SQL scope filter clause for base query WHERE."""
        scope_list = "', '".join(all_scopes)
        return f"funnel_table.funnel_scope in ('{scope_list}')"

    @staticmethod
    def _build_event_list_filter(all_events: set, table_config: TableConfig) -> str:
        """Build SQL event list filter clause for base query WHERE."""
        event_list = "', '".join(all_events)
        return f"funnel_table.funnel_event in ('{event_list}')"

    @staticmethod
    def _build_state_list_filter(all_states: set, has_empty_state: bool, table_config: TableConfig) -> str:
        """Build SQL state list filter clause for base query WHERE."""
        if all_states and has_empty_state:
            # Mix of empty and non-empty states - include 'NULL' as a string literal
            state_list = "', '".join(all_states)
            return f"funnel_table.funnel_state in ('{state_list}', 'NULL')"
        if all_states:
            # Only non-empty states
            state_list = "', '".join(all_states)
            return f"funnel_table.funnel_state in ('{state_list}')"
        # Only empty states - match string literal 'NULL'
        return "funnel_table.funnel_state IN ('NULL')"

    # =========================================================================
    # STEP QUERY HELPERS
    # Used by: _build_step_queries() to construct individual funnel step queries
    # =========================================================================

    @staticmethod
    def _build_state_condition(state_value: str | None, field_name: str = "state") -> str:
        """
        Build state condition for a single event that handles empty/None values.

        Args:
            state_value: The state value to filter on
            field_name: The field name to use in the condition (default: 'state')

        Returns:
            SQL condition string (e.g., "state IN ('Home')" or "state IN ('NULL')")
        """
        if not state_value or state_value.strip() == "":
            state_value = "NULL"
        return f"{field_name} IN ('{state_value}')"

    @staticmethod
    def _build_event_param_filters(event_param: str | None) -> str:
        """
        Build custom WHERE clause filters from user input for step events.
        Accepts any valid SQL WHERE conditions.

        Examples:
        element_at(data, 'NAV_TYPE') IN ('2w', '4w')
        funnel_table.ost = 'Android'
        element_at(data, 'USER_ID') IS NOT NULL AND funnel_table.ctry = 'SG'
        element_at(data, 'SCORE') > 100
        json_extract_scalar(data, '$.nested.field') = 'value'
        funnel_table.device_timestamp > date('2025-01-01')
        """
        if not event_param or not str(event_param).strip():
            return ""

        event_param = event_param.strip()

        # Basic SQL injection protection - check for dangerous keywords
        dangerous_keywords = [
            "drop", "delete", "insert", "update", "alter", "create",
            "truncate", "exec", "execute", "union", "declare", "sp_",
            "xp_", "begin", "commit", "rollback"
        ]

        event_param_lower = event_param.lower()
        for keyword in dangerous_keywords:
            if keyword in event_param_lower:
                logger.warning(f"WHERE clause contains potentially dangerous keyword '{keyword}': {event_param}")
                return ""

        # Wrap complex conditions with AND/OR in parentheses for proper precedence
        and_count = event_param_lower.count(" and ")
        or_count = event_param_lower.count(" or ")

        if and_count + or_count > 0:
            return f" AND ({event_param})"

        # Return simple single conditions without extra parentheses
        return f" AND {event_param}"

    @staticmethod
    def _normalize_events_list(step: dict[str, Any], event_type: str) -> list[dict[str, Any]]:
        """
        Normalize event list from step, handling both old single-event and new multi-event formats.

        Args:
            step: The funnel step dictionary
            event_type: Either 'source' or 'target'

        Returns:
            List of normalized event dictionaries
        """
        events_key = f"{event_type}Events"
        event_name_key = f"{event_type}EventName"
        state_name_key = f"{event_type}StateName"
        scope_key = f"{event_type}Scope"
        scope_name_key = f"{event_type}ScopeName"
        event_where_key = f"{event_type}EventWhere"

        events_list = step.get(events_key) or []  # Use 'or []' to handle None values
        if not events_list and step.get(event_name_key):
            # Backward compatibility: convert old format to new format
            events_list = [{
                "stateName": step.get(state_name_key, ""),
                "eventName": step[event_name_key],
                "scope": step[scope_key],
                "scopeName": step.get(scope_name_key, step[scope_key]),
                "eventWhere": step.get(event_where_key) or ""
            }]

        return events_list

    @staticmethod
    def _build_event_filters_and_conditions(
        events_list: list[dict[str, Any]],
        table_config: TableConfig
    ) -> tuple[str, str, str, str, str, str]:
        """
        Build event filters, conditions, and display labels for a list of events.

        Returns:
            tuple: (event_filter, event_condition, display_label, state, scope, event_where_processed)
        """
        event_filters = []
        event_conditions = []
        display_labels = []

        for event_opt in events_list:
            state = event_opt["stateName"]
            event_full = event_opt["eventName"]
            scope = event_opt["scope"]
            event_where = event_opt.get("eventWhere", "") or ""

            state_condition = FunnelQueryBuilder._build_state_condition(state, "events_subset.funnel_state")
            event_where_filter = FunnelQueryBuilder._build_event_param_filters(event_where)

            # Build filter for WHERE clause - use aliased columns from events_subset CTE
            # Note: These filters are used in step queries that select FROM events_subset
            filter_expr = f"events_subset.funnel_scope = '{scope}' and {state_condition} and events_subset.funnel_event = '{event_full}'" + event_where_filter
            event_filters.append(f"({filter_expr})")

            # Build condition for CASE expression - use aliased columns from events_subset CTE
            event_conditions.append(f"(events_subset.funnel_event = '{event_full}' and {state_condition})")

            # Build display label
            event_clean = event_full.split(".")[-1] if "." in event_full else event_full
            display_labels.append(f"{state}/{event_clean}")

        # Join all parts
        event_filter = " OR ".join(event_filters)
        event_condition = " OR ".join(event_conditions)
        display_label = " OR ".join(display_labels)

        # Use first event's metadata for backward compatibility
        first_state = events_list[0]["stateName"] if events_list else ""
        first_scope = events_list[0]["scope"] if events_list else ""
        event_where_processed = re.sub(r"[\W\s]+", "_", events_list[0].get("eventWhere", "") or "") if events_list else ""

        return event_filter, event_condition, display_label, first_state, first_scope, event_where_processed

    @staticmethod
    def _build_step_query(
        step_num: int,
        source_state: str,
        source_display: str,
        source_scope: str,
        source_event_where: str,
        target_state: str,
        target_display: str,
        target_scope: str,
        target_event_where: str,
        source_event_filter: str,
        source_event_condition: str,
        target_event_filter: str,
        target_event_condition: str,
        table_config: TableConfig,
        custom_metric_field: str = None
    ) -> str:
        """Build a single step query for the funnel."""
        # Build custom metric columns if enabled
        if custom_metric_field:
            custom_count_cols = """count(distinct case when source_timestamp is not null then custom_metric_id end) as source_custom_count,
                count(distinct case when target_timestamp is not null then custom_metric_id end) as target_custom_count,
                count(distinct case when source_timestamp is not null and target_timestamp is not null then custom_metric_id end) as conversion_custom_count,"""
            custom_field_in_subquery = "custom_metric_id,"
            custom_groupby = ", custom_metric_id"
        else:
            custom_count_cols = ""
            custom_field_in_subquery = ""
            custom_groupby = ""

        return f"""
            SELECT
                '{source_state}' as source_state,
                '{source_display}' as source_event,
                '{source_scope}' as source_scope,
                '{source_event_where}' as source_event_where,
                '{target_state}' as target_state,
                '{target_display}' as target_event,
                '{target_scope}' as target_scope,
                '{target_event_where}' as target_event_where,
                {step_num} as step_number,
                coalesce(partition_value, 'Overall') as partition_value,
                count(distinct case when source_timestamp is not null then funnel_session_id end) as source_session_count,
                count(distinct case when source_timestamp is not null then funnel_user_id end) as source_user_count,
                count(distinct case when target_timestamp is not null then funnel_session_id end) as target_session_count,
                count(distinct case when target_timestamp is not null then funnel_user_id end) as target_user_count,
                count(distinct case when source_timestamp is not null and target_timestamp is not null then funnel_session_id end) as conversion_session_count,
                count(distinct case when source_timestamp is not null and target_timestamp is not null then funnel_user_id end) as conversion_user_count,
                {custom_count_cols}
                ROUND(AVG(case when source_timestamp is not null and target_timestamp is not null
                    then to_unixtime(target_timestamp) - to_unixtime(source_timestamp)
                    else null end), 2) as time_spent_seconds
            FROM (
                SELECT
                    funnel_session_id,
                    funnel_user_id,
                    {custom_field_in_subquery}
                    partition_value,
                    min(if({source_event_condition}, events_subset.funnel_timestamp, null)) as source_timestamp,
                    min(if({target_event_condition}, events_subset.funnel_timestamp, null)) as target_timestamp
                FROM events_subset
                WHERE ({source_event_filter})
                OR ({target_event_filter})
                GROUP BY GROUPING SETS ((funnel_session_id, funnel_user_id{custom_groupby}, partition_value), (funnel_session_id, funnel_user_id{custom_groupby}))
            ) step_data_{step_num}
            GROUP BY 1, 2, 3, 4, 5, 6, 7, 8, 9, 10
            """

    @staticmethod
    def _build_step_queries(
        funnel_steps: list[dict[str, Any]],
        table_config: TableConfig,
        custom_metric_field: str = None
    ) -> list[str]:
        """Build all step queries for the funnel."""
        step_queries = []

        for i, step in enumerate(funnel_steps):
            step_num = i + 1

            # Normalize source events
            source_events_list = FunnelQueryBuilder._normalize_events_list(step, "source")
            if not source_events_list:
                logger.warning(f"Step {step_num} has no source events defined, skipping")
                continue

            # Normalize target events
            target_events_list = FunnelQueryBuilder._normalize_events_list(step, "target")
            if not target_events_list:
                logger.warning(f"Step {step_num} has no target events defined, skipping")
                continue

            # Build source event filters and conditions
            (source_event_filter, source_event_condition, source_display,
             source_state, source_scope, source_event_where) = \
                FunnelQueryBuilder._build_event_filters_and_conditions(source_events_list, table_config)

            # Build target event filters and conditions
            (target_event_filter, target_event_condition, target_display,
             target_state, target_scope, target_event_where) = \
                FunnelQueryBuilder._build_event_filters_and_conditions(target_events_list, table_config)

            # Build the step query
            step_query = FunnelQueryBuilder._build_step_query(
                step_num=step_num,
                source_state=source_state,
                source_display=source_display,
                source_scope=source_scope,
                source_event_where=source_event_where,
                target_state=target_state,
                target_display=target_display,
                target_scope=target_scope,
                target_event_where=target_event_where,
                source_event_filter=source_event_filter,
                source_event_condition=source_event_condition,
                target_event_filter=target_event_filter,
                target_event_condition=target_event_condition,
                table_config=table_config,
                custom_metric_field=custom_metric_field
            )
            step_queries.append(step_query)

        return step_queries

    # =========================================================================
    # PUBLIC API - Main entry point
    # =========================================================================

    @staticmethod
    def generate_comprehensive_funnel_query(
        filters: dict[str, Any],
        funnel_steps: list[dict[str, Any]],
        metric: str = "users",
        partition: str = "country",
        custom_metric_expression: str | None = None,
        table_config: TableConfig = GRAB_X_CONFIG
    ) -> str:
        """
        Generate comprehensive funnel transition analysis query.

        This is a more complete implementation based on the original Funnelytics logic.

        Args:
            filters: Date range and geographic filters
            funnel_steps: List of funnel step definitions
            metric: Metric type - 'users', 'sessions', or 'custom'
            partition: Partition field - predefined partition or custom table column name
            custom_metric_expression: SQL expression for custom metric (e.g., "element_at(data,'store_id')")
            table_config: TableConfig for source table schema (defaults to GRAB_X_CONFIG)
        """
        import json

        if not funnel_steps:
            return ""

        logger.info("=" * 80)
        logger.info("RECEIVED FUNNEL STEPS DATA:")
        logger.info(json.dumps(funnel_steps, indent=2))
        logger.info(f"Using table config: {table_config.table_name}")
        logger.info("=" * 80)

        # Step 1: Collect all scopes, states, and events from funnel steps
        all_scopes, all_states, all_events, has_empty_state = \
            FunnelQueryBuilder._collect_scopes_states_events(funnel_steps)

        if not all_scopes:
            raise ValueError("No valid scopes found in funnel steps")

        # Step 2: Build filter components
        date_filter = FunnelQueryBuilder._build_date_filter(
            filters["start_date"],
            filters["end_date"],
            table_config
        )
        geo_joins, geo_filters = FunnelQueryBuilder._build_geographic_filters(
            filters.get("country_code"),
            filters.get("city_name"),
            filters["end_date"],
            filters.get("city_names"),
            filters.get("country_codes"),
            table_config
        )
        ost_filters = FunnelQueryBuilder._build_ost_filters(
            filters.get("ost_type"),
            filters.get("os_types"),
            table_config
        )
        scope_filter = FunnelQueryBuilder._build_scope_filter(all_scopes, table_config)
        state_filter = FunnelQueryBuilder._build_state_list_filter(all_states, has_empty_state, table_config)
        event_filter = FunnelQueryBuilder._build_event_list_filter(all_events, table_config)
        partition_joins, partition_field = FunnelQueryBuilder._build_partition_join_and_field(
            partition,
            filters["end_date"],
            table_config,
        )

        # Step 3: Determine custom metric field
        if custom_metric_expression:
            custom_metric_field = custom_metric_expression
            logger.info(f"✓ Custom metric enabled in query builder - Expression: {custom_metric_expression}")
        else:
            custom_metric_field = None
            logger.debug(f"No custom metric - using standard metrics only (metric type: {metric})")

        # Step 4: Build step queries
        step_queries = FunnelQueryBuilder._build_step_queries(
            funnel_steps=funnel_steps,
            table_config=table_config,
            custom_metric_field=custom_metric_field
        )

        # Step 5: Assemble final query
        custom_field_select = f", {custom_metric_field} as custom_metric_id" if custom_metric_field else ""
        custom_final_cols = """source_custom_count,
            target_custom_count,
            conversion_custom_count,""" if custom_metric_field else ""

        query = f"""
        WITH funnel_table AS (
            SELECT
            * ,
            {table_config.user_id_expr} as funnel_user_id,
            {table_config.session_id_expr} as funnel_session_id,
            {table_config.timestamp_expr} as funnel_timestamp,
            {table_config.date_partition_expr} as funnel_date_partition,
            {table_config.scope_expr} as funnel_scope,
            {table_config.state_expr} as funnel_state,
            {table_config.event_expr} as funnel_event,
            {table_config.city_id_expr} as funnel_city_id
            {f", {table_config.ost_expr} as funnel_ost" if table_config.ost_expr else ""}
            FROM {table_config.table_name}
        ),
        events_subset AS (
            SELECT
                funnel_table.*,
                {partition_field} as partition_value{custom_field_select}
            FROM funnel_table
            {geo_joins}
            {partition_joins}
            WHERE 1=1
            AND {date_filter}
            AND {scope_filter}
            AND {state_filter}
            AND {event_filter}
            {geo_filters}
            {ost_filters}
        )
        SELECT
            source_state,
            source_event,
            source_scope,
            source_event_where,
            target_state,
            target_event,
            target_scope,
            target_event_where,
            step_number,
            partition_value,
            source_session_count,
            source_user_count,
            target_session_count,
            target_user_count,
            conversion_session_count,
            conversion_user_count,
            {custom_final_cols}
            time_spent_seconds
        FROM (
            {' UNION ALL '.join(step_queries)}
        ) all_steps
        ORDER BY partition_value, step_number
        """

        logger.info("=" * 80)
        logger.info("GENERATED COMPREHENSIVE FUNNEL QUERY:")
        logger.info("=" * 80)
        logger.info(query.strip())
        logger.info("=" * 80)

        return query.strip()

    @staticmethod
    def generate_heat_map_query(
        filters: dict[str, Any],
        state_name: str,
        app_type: str = "pax",
        metric: str = "users",
        partition: str = "overall",
        custom_metric_expression: str | None = None,
        events: list[dict[str, Any]] | None = None,
        table_config: TableConfig = GRAB_X_CONFIG,
        custom_where: str | None = None
    ) -> str:
        """
        Generate a heat map query that shows event traffic for a specific state.

        This query retrieves all events for a given state and counts the total
        number of events to identify which events have the most traffic.
        Results are partitioned by the specified partition field and ordered
        by total events descending. All events are returned (no limit).

        Args:
            filters: Date range and geographic filters
            state_name: The state to analyze (e.g., "Homepage", "Booking")
            app_type: Application type - 'pax', 'dax', or 'mex'
            metric: Metric type (kept for API compatibility)
            partition: Partition field - predefined partition or custom table column name
            custom_metric_expression: SQL expression for custom metric (kept for API compatibility)
            events: Optional list of events to filter on (from unfoldbe)
            table_config: Table configuration for BYOQ support
            custom_where: Optional custom WHERE clause filter from user input

        Returns:
            SQL query string for heat map analysis with top 20 events per partition
        """
        import json
        logger.info("=" * 80)
        logger.info("GENERATING HEAT MAP QUERY:")
        logger.info(f"  State: {state_name}")
        logger.info(f"  App Type: {app_type}")
        logger.info(f"  Metric: {metric}")
        logger.info(f"  Partition: {partition}")
        logger.info(f"  Table: {table_config.table_name}")
        logger.info(f"  Filters: {json.dumps(filters, indent=2)}")
        if events:
            logger.info(f"  Events count: {len(events)}")
        logger.info("=" * 80)

        # Determine scope based on app_type
        scope_mapping = {
            "pax": "pax.track.app",
            "dax": "dax.track.app",
            "mex": "mex.track.app"
        }
        default_scope = scope_mapping.get(app_type, "pax.track.app")

        # Build date filter using table_config
        date_filter = FunnelQueryBuilder._build_date_filter(
            filters["start_date"],
            filters["end_date"],
            table_config
        )

        # Build geographic filters using table_config
        geo_joins, geo_filters = FunnelQueryBuilder._build_geographic_filters(
            filters.get("country_code"),
            filters.get("city_name"),
            filters.get("end_date"),
            filters.get("city_names"),
            filters.get("country_codes"),
            table_config
        )
        # If no explicit country filter, restrict to SEA countries to avoid "Other" bucket
        if not filters.get("country_codes") and not filters.get("country_code"):
            geo_filters += " AND d_country.country_code IN ('SG','MY','ID','PH','TH','VN','MM','KH')"

        # Build OS type filters using table_config
        ost_filters = FunnelQueryBuilder._build_ost_filters(
            filters.get("ost_type"),
            filters.get("os_types"),
            table_config
        )

        # Build state filter condition using table_config.state_expr
        state_condition = FunnelQueryBuilder._build_state_condition(state_name, table_config.state_expr)

        # Build scope filter - get all scopes for the app type
        if events and len(events) > 0:
            # Extract unique scopes from events
            scopes = set()
            for event in events:
                scope = event.get("scope") or event.get("scopeId")
                if scope:
                    scopes.add(scope)
            if scopes:
                scope_list = "', '".join(scopes)
                scope_filter = f"{table_config.scope_expr} IN ('{scope_list}')"
            else:
                scope_filter = f"{table_config.scope_expr} = '{default_scope}'"
        else:
            # Default to app tracking scope
            scope_filter = f"{table_config.scope_expr} = '{default_scope}'"

        # Build custom WHERE clause filter
        custom_where_filter = FunnelQueryBuilder._build_event_param_filters(custom_where)

        # Build partition field using table_config expressions
        partition_joins, partition_field = FunnelQueryBuilder._build_partition_join_and_field(
            partition,
            filters["end_date"],
            table_config,
        )

        # Build the heat map query using table_config.table_name
        # Create a CTE with aliased columns (similar to regular funnel queries) so geo_joins and date_filter can reference them
        query = f"""
        WITH funnel_table AS (
            SELECT
                *,
                {table_config.user_id_expr} as funnel_user_id,
                {table_config.session_id_expr} as funnel_session_id,
                {table_config.city_id_expr} as funnel_city_id,
                {table_config.date_partition_expr} as funnel_date_partition
            FROM {table_config.table_name}
        ),
        heat_map_data AS (
            SELECT
                {table_config.event_expr} as event,
                {table_config.scope_expr} as scope,
                {table_config.state_expr} as state,
                funnel_user_id,
                funnel_session_id,
                {partition_field} AS partition_value
            FROM funnel_table
            {geo_joins}
            {partition_joins}
            WHERE 1=1
                AND {date_filter}
                AND {scope_filter}
                AND {state_condition}
                {geo_filters}
                {ost_filters}
                {custom_where_filter}
        ),
        event_counts AS (
            SELECT
                event,
                scope,
                state,
                COALESCE(partition_value, 'Overall') AS partition_value,
                COUNT(*) AS total_events,
                COUNT(DISTINCT funnel_session_id) AS session_count,
                COUNT(DISTINCT funnel_user_id) AS user_count
            FROM heat_map_data
            GROUP BY GROUPING SETS (
                (event, scope, state, partition_value),
                (event, scope, state)
            )
        ),
        ranked_events AS (
            SELECT
                event,
                scope,
                state,
                partition_value,
                total_events,
                session_count,
                user_count,
                ROW_NUMBER() OVER (PARTITION BY partition_value ORDER BY total_events DESC) AS rank
            FROM event_counts
        )
        SELECT
            event,
            scope,
            state,
            partition_value,
            total_events,
            session_count,
            user_count
        FROM ranked_events
        ORDER BY partition_value, total_events DESC
        """

        logger.info("=" * 80)
        logger.info("GENERATED HEAT MAP QUERY:")
        logger.info("=" * 80)
        logger.info(query.strip())
        logger.info("=" * 80)

        return query.strip()

    @staticmethod
    def generate_trend_line_query(
        filters: dict[str, Any],
        funnel_steps: list[dict[str, Any]],
        granularity: str = "daily",
        metric: str = "users",
        partition: str = "country",
        table_config: TableConfig = GRAB_X_CONFIG
    ) -> str:
        """
        Generate trend line query for conversion rate over time.

        This query always fetches DAILY data with partition breakdowns using GROUPING SETS.
        The frontend can then aggregate to weekly/monthly/yearly and filter by partition values.

        Args:
            filters: Date range and geographic filters
            funnel_steps: List of funnel step definitions
            granularity: Time granularity - ignored, always fetches daily for frontend aggregation
            metric: Metric type - 'users' or 'sessions'
            partition: Partition field - 'country', 'user_os', or 'pax_segment'
            table_config: TableConfig for source table schema

        Returns:
            SQL query string for trend line analysis with partition breakdowns
        """

        if not funnel_steps:
            return ""

        logger.info("=" * 80)
        logger.info("GENERATING TREND LINE QUERY:")
        logger.info(f"  Metric: {metric}")
        logger.info(f"  Partition: {partition}")
        logger.info(f"  Table: {table_config.table_name}")
        logger.info(f"  Funnel steps: {len(funnel_steps)}")
        logger.info("  Note: Always fetching daily data with partition breakdowns")
        logger.info("=" * 80)

        # Step 1: Collect all scopes, states, and events from funnel steps
        all_scopes, all_states, all_events, has_empty_state = \
            FunnelQueryBuilder._collect_scopes_states_events(funnel_steps)

        if not all_scopes:
            raise ValueError("No valid scopes found in funnel steps")

        partition_joins, partition_field = FunnelQueryBuilder._build_partition_join_and_field(
            partition,
            filters["end_date"],
            table_config,
        )
        logger.info(f"  Partition expression: {partition_field}")

        # Step 2: Build filter components
        date_filter = FunnelQueryBuilder._build_date_filter(
            filters["start_date"],
            filters["end_date"],
            table_config
        )
        geo_joins, geo_filters = FunnelQueryBuilder._build_geographic_filters(
            filters.get("country_code"),
            filters.get("city_name"),
            filters["end_date"],
            filters.get("city_names"),
            filters.get("country_codes"),
            table_config
        )
        ost_filters = FunnelQueryBuilder._build_ost_filters(
            filters.get("ost_type"),
            filters.get("os_types"),
            table_config
        )
        scope_filter = FunnelQueryBuilder._build_scope_filter(all_scopes, table_config)
        state_filter = FunnelQueryBuilder._build_state_list_filter(all_states, has_empty_state, table_config)
        event_filter = FunnelQueryBuilder._build_event_list_filter(all_events, table_config)

        # Always use daily granularity - frontend will aggregate
        time_period_expr = "funnel_table.funnel_date_partition"

        # Step 4: Build step queries for trend analysis with GROUPING SETS for partition breakdown
        print(f"🔍 TREND LINE: Processing {len(funnel_steps)} funnel steps with partition: {partition}")
        step_queries = []
        for i, step in enumerate(funnel_steps):
            step_num = i + 1
            source_events = step.get("sourceEvents") or []
            target_events = step.get("targetEvents") or []
            print(f"🔍 TREND LINE Step {step_num}: sourceEvents={len(source_events)}, targetEvents={len(target_events)}")
            print(f"🔍 TREND LINE Step {step_num} raw data: {step}")

            # Normalize source events
            source_events_list = FunnelQueryBuilder._normalize_events_list(step, "source")
            if not source_events_list:
                print(f"⚠️ TREND LINE Step {step_num}: NO SOURCE EVENTS - SKIPPING")
                continue

            # Normalize target events
            target_events_list = FunnelQueryBuilder._normalize_events_list(step, "target")
            if not target_events_list:
                print(f"⚠️ TREND LINE Step {step_num}: NO TARGET EVENTS - SKIPPING")
                continue

            print(f"✅ TREND LINE Step {step_num}: {len(source_events_list)} source, {len(target_events_list)} target events - PROCESSING")

            # Build source event filters and conditions
            (source_event_filter, source_event_condition, source_display,
             source_state, source_scope, source_event_where) = \
                FunnelQueryBuilder._build_event_filters_and_conditions(source_events_list, table_config)

            # Build target event filters and conditions
            (target_event_filter, target_event_condition, target_display,
             target_state, target_scope, target_event_where) = \
                FunnelQueryBuilder._build_event_filters_and_conditions(target_events_list, table_config)

            # Create pair identifier and label
            pair_id = f"step_{step_num}_{source_state}_{target_state}".replace(" ", "_").replace("/", "_")
            # Use ASCII arrow to avoid encoding issues in SQL
            pair_label = f"{source_display} -> {target_display}"

            # Escape single quotes in display strings for SQL safety
            pair_label_escaped = pair_label.replace("'", "''")
            source_display_escaped = source_display.replace("'", "''")
            target_display_escaped = target_display.replace("'", "''")

            # Query with GROUPING SETS for: (date, partition_value), (date) for 'All'
            # Returns BOTH user and session counts so frontend can switch metrics without re-querying
            step_query = f"""
                SELECT
                    CAST(time_period AS VARCHAR) as time_period,
                    COALESCE(partition_value, 'All') as partition_value,
                    '{pair_id}' as pair_id,
                    '{pair_label_escaped}' as pair_label,
                    '{source_display_escaped}' as source_event,
                    '{target_display_escaped}' as target_event,
                    -- User counts
                    count(distinct case when source_timestamp is not null then funnel_user_id end) as source_user_count,
                    count(distinct case when target_timestamp is not null then funnel_user_id end) as target_user_count,
                    count(distinct case when source_timestamp is not null and target_timestamp is not null then funnel_user_id end) as conversion_user_count,
                    -- Session counts
                    count(distinct case when source_timestamp is not null then funnel_session_id end) as source_session_count,
                    count(distinct case when target_timestamp is not null then funnel_session_id end) as target_session_count,
                    count(distinct case when source_timestamp is not null and target_timestamp is not null then funnel_session_id end) as conversion_session_count
                FROM (
                    SELECT
                        funnel_user_id,
                        funnel_session_id,
                        time_period,
                        partition_value,
                        min(if({source_event_condition}, events_subset.funnel_timestamp, null)) as source_timestamp,
                        min(if({target_event_condition}, events_subset.funnel_timestamp, null)) as target_timestamp
                    FROM events_subset
                    WHERE ({source_event_filter})
                    OR ({target_event_filter})
                    GROUP BY funnel_user_id, funnel_session_id, time_period, partition_value
                ) step_data_{step_num}
                GROUP BY GROUPING SETS (
                    (time_period, partition_value),
                    (time_period)
                )
            """
            step_queries.append(step_query)
            print(f"✅ TREND LINE: Added query for step {step_num} with pair_id: {pair_id}")

        print(f"🎯 TREND LINE: Generated {len(step_queries)} step queries out of {len(funnel_steps)} funnel steps")
        if not step_queries:
            raise ValueError("No valid funnel steps could be processed")

        # Step 5: Assemble final query with partition value in events_subset
        query = f"""
        WITH funnel_table AS (
            SELECT
                *,
                {table_config.user_id_expr} as funnel_user_id,
                {table_config.session_id_expr} as funnel_session_id,
                {table_config.timestamp_expr} as funnel_timestamp,
                {table_config.date_partition_expr} as funnel_date_partition,
                {table_config.scope_expr} as funnel_scope,
                {table_config.state_expr} as funnel_state,
                {table_config.event_expr} as funnel_event,
                {table_config.city_id_expr} as funnel_city_id
                {f", {table_config.ost_expr} as funnel_ost" if table_config.ost_expr else ""}
            FROM {table_config.table_name}
        ),
        events_subset AS (
            SELECT
                funnel_table.*,
                {time_period_expr} as time_period,
                {partition_field} as partition_value
            FROM funnel_table
            {geo_joins}
            {partition_joins}
            WHERE 1=1
            AND {date_filter}
            AND {scope_filter}
            AND {state_filter}
            AND {event_filter}
            {geo_filters}
            {ost_filters}
        )
        SELECT
            time_period,
            partition_value,
            pair_id,
            pair_label,
            source_event,
            target_event,
            -- User metrics
            source_user_count,
            target_user_count,
            conversion_user_count,
            -- Session metrics
            source_session_count,
            target_session_count,
            conversion_session_count
        FROM (
            {' UNION ALL '.join(step_queries)}
        ) all_trends
        ORDER BY pair_id, partition_value, time_period
        LIMIT 100000
        """

        logger.info("=" * 80)
        logger.info("GENERATED TREND LINE QUERY:")
        logger.info("=" * 80)
        logger.info(query.strip())
        logger.info("=" * 80)

        return query.strip()

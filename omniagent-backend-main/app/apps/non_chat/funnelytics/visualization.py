"""
Funnelytics Visualization

This module handles the visualization generation for funnel analysis results,
adapted from the original Funnelytics visualization.py but simplified for web display.
"""

import json
import logging
from typing import Any

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

logger = logging.getLogger(__name__)

class FunnelVisualization:
    """Handles visualization generation for funnel analysis results."""

    @staticmethod
    def generate_funnel_chart_config(
        results: list[dict[str, Any]],
        chart_type: str = "bar"
    ) -> str | None:
        """
        Generate Plotly chart configuration for funnel results.

        Args:
            results: Query results as list of dictionaries
            chart_type: Type of chart ('bar', 'funnel', 'line')

        Returns:
            JSON string with Plotly chart configuration
        """
        try:
            if not results:
                return None

            # Extract data for visualization
            labels = []
            values = []

            # Handle different result formats
            if "step_name" in results[0]:
                # Multi-step funnel results
                for row in results:
                    labels.append(row.get("step_name", "Unknown"))
                    values.append(row.get("converted_users", 0))

                chart_config = {
                    "data": [{
                        "type": "funnel" if chart_type == "funnel" else "bar",
                        "x": labels,
                        "y": values,
                        "name": "Funnel Conversion",
                        "marker": {
                            "color": ["#A5B68D", "#8FA876", "#799A5F", "#638C48", "#4D7E31"]
                        }
                    }],
                    "layout": {
                        "title": "Funnel Analysis Results",
                        "xaxis": {"title": "Funnel Steps"},
                        "yaxis": {"title": "Converted Users"},
                        "showlegend": False,
                        "height": 400
                    }
                }
            else:
                # Simple aggregation results
                for row in results[:10]:  # Limit to top 10
                    # Use country, scope, or other available dimension
                    label = row.get("country", row.get("scope", row.get("partition_value", "Unknown")))
                    value = row.get("unique_users", row.get("total_users", row.get("total_events", 0)))

                    labels.append(str(label))
                    values.append(value)

                chart_config = {
                    "data": [{
                        "type": chart_type,
                        "x": labels,
                        "y": values,
                        "name": "Users",
                        "marker": {
                            "color": "#A5B68D"
                        }
                    }],
                    "layout": {
                        "title": "Funnel Analysis Results",
                        "xaxis": {"title": "Dimension"},
                        "yaxis": {"title": "Users"},
                        "showlegend": False,
                        "height": 400
                    }
                }

            return json.dumps(chart_config)

        except Exception as e:
            logger.error(f"Error generating chart config: {e}")
            return None

    @staticmethod
    def generate_conversion_rate_chart(results: list[dict[str, Any]]) -> str | None:
        """Generate conversion rate visualization."""
        try:
            if not results:
                return None

            labels = []
            conversion_rates = []

            for row in results:
                label = row.get("step_name", row.get("partition_value", "Unknown"))
                rate = row.get("conversion_rate", 0)

                labels.append(str(label))
                conversion_rates.append(float(rate))

            chart_config = {
                "data": [{
                    "type": "bar",
                    "x": labels,
                    "y": conversion_rates,
                    "name": "Conversion Rate (%)",
                    "marker": {
                        "color": "#8FA876"
                    }
                }],
                "layout": {
                    "title": "Conversion Rates by Step",
                    "xaxis": {"title": "Steps"},
                    "yaxis": {"title": "Conversion Rate (%)"},
                    "showlegend": False,
                    "height": 400
                }
            }

            return json.dumps(chart_config)

        except Exception as e:
            logger.error(f"Error generating conversion rate chart: {e}")
            return None

    @staticmethod
    def format_results_as_table(results: list[dict[str, Any]]) -> str:
        """
        Format query results as an HTML table with enhanced styling matching the reference implementation.

        Args:
            results: Query results as list of dictionaries

        Returns:
            HTML string with formatted table
        """
        try:
            if not results:
                return """
                <div class="alert alert-info text-center">
                    <i class="fas fa-info-circle me-2"></i>
                    No data returned from query
                </div>
                """

            # Create responsive table matching original implementation (no detailed stats header)
            html = """
            <div class="d-flex justify-content-between align-items-center mb-3">
                <div>
                    <span class="badge bg-primary me-2">""" + f"{len(results)}" + """ rows</span>
                    <span class="badge bg-info me-2">""" + f"{len(results[0].keys())}" + """ columns</span>
                </div>
                <div class="text-muted small">
                    <i class="fas fa-info-circle me-1"></i>
                    Hover over cells to see full content
                </div>
            </div>
            <div class="table-responsive" style="max-height: 500px; overflow-y: auto;">
                <table class="table table-striped table-hover table-sm">
                    <thead style="position: sticky; top: 0; z-index: 10; background-color: #7A9A5F !important;">
                        <tr>
            """

            # Table headers (simpler, matching original)
            for key in results[0].keys():
                formatted_key = key.replace("_", " ").title()
                html += f"""
                <th scope="col" style="color: white !important; border-bottom: 2px solid #A5B68D;"
                    title="{key}">{formatted_key}</th>
                """

            html += """
                        </tr>
                    </thead>
                    <tbody>
            """

            # Table rows - show FULL content like original (no truncation)
            for i, row in enumerate(results):
                html += '<tr onmouseover="this.style.backgroundColor=\'#E8F0E0\';" onmouseout="this.style.backgroundColor=\'\'">'

                for key, value in row.items():
                    # Format values but show FULL text (no truncation)
                    if value is None or value == "":
                        formatted_value = '<span class="text-muted">N/A</span>'
                    elif isinstance(value, float):
                        if "rate" in key.lower() or "percent" in key.lower():
                            formatted_value = f"{value:.2f}%"
                        elif "time" in key.lower() and "seconds" in key.lower():
                            if value < 60:
                                formatted_value = f"{value:.1f}s"
                            elif value < 3600:
                                formatted_value = f"{value/60:.1f}m"
                            else:
                                formatted_value = f"{value/3600:.1f}h"
                        else:
                            formatted_value = f"{value:,.2f}"
                    elif isinstance(value, int):
                        # Show abbreviated form but with full number in title
                        if value >= 1000000:
                            formatted_value = f'<span title="{value:,}">{value/1000000:.1f}M</span>'
                        elif value >= 1000:
                            formatted_value = f'<span title="{value:,}">{value/1000:.1f}K</span>'
                        else:
                            formatted_value = f"{value:,}"
                    else:
                        # Show FULL text like original implementation
                        formatted_value = str(value)

                    html += f'<td style="font-size: 0.9rem;" title="{value}">{formatted_value}</td>'

                html += "</tr>"

                # Show reasonable number of rows for performance
                if i >= 999:
                    break

            html += """
                    </tbody>
                </table>
            </div>
            """

            # Enhanced summary info matching reference style
            if len(results) > 1000:
                html += f"""
                <div class="alert alert-info mt-3">
                    <div class="d-flex align-items-center">
                        <i class="fas fa-info-circle me-2"></i>
                        <span>Showing first 1,000 rows of {len(results):,} total results.
                        <strong>Performance tip:</strong> Consider adding more filters to reduce dataset size.</span>
                    </div>
                </div>
                """
            else:
                html += f"""
                <div class="alert alert-success mt-3">
                    <div class="d-flex align-items-center">
                        <i class="fas fa-check-circle me-2"></i>
                        <span>Showing all {len(results):,} results</span>
                    </div>
                </div>
                """

            return html

        except Exception as e:
            logger.error(f"Error formatting results table: {e}")
            return f"""
            <div class="alert alert-warning">
                <div class="d-flex align-items-center">
                    <i class="fas fa-exclamation-triangle me-2"></i>
                    <span>Results available but formatting failed: {e!s}</span>
                </div>
            </div>
            """

    @staticmethod
    def generate_summary_statistics(results: list[dict[str, Any]]) -> str:
        """Generate simple summary statistics matching the original implementation."""
        # This method is deprecated - the summary is now included directly in format_results_as_table()
        # to avoid duplication. Returning empty string for backward compatibility.
        return ""

    @staticmethod
    def create_debug_query_display(query: str, execution_time: float) -> str:
        """Create a formatted display for the executed query."""
        try:
            # Escape HTML to prevent XSS
            formatted_query = query.strip().replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").replace("'", "&#39;")

            # Escape query for clipboard (escape backticks and backslashes for template literal)
            escaped_query = query.replace("\\", "\\\\").replace("`", "\\`").replace("$", "\\$")

            # Use the same simple structure as rerun for consistency
            # Add max-height and overflow-y for scrollable long queries
            # Add copy button
            html = f"""
            <div class="p-4 bg-gray-50 dark:bg-gray-900 rounded-lg">
                <h4 class="font-semibold mb-2 text-gray-900 dark:text-gray-100">Executed SQL Query:</h4>
                <pre class="bg-gray-100 dark:bg-gray-800 text-gray-900 dark:text-gray-100 p-4 rounded overflow-x-auto overflow-y-auto text-xs" style="max-height: 400px;"><code>{formatted_query}</code></pre>
                <div class="mt-2">
                    <button class="px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-800 text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors" onclick="navigator.clipboard.writeText(`{escaped_query}`)">
                        <i class="fas fa-copy mr-1"></i>Copy Query
                    </button>
                </div>
            </div>
            """

            return html

        except Exception as e:
            logger.error(f"Error creating debug query display: {e}")
            return f'<div class="p-4 bg-yellow-50 dark:bg-yellow-900/20 border border-yellow-200 dark:border-yellow-800 rounded-lg text-yellow-800 dark:text-yellow-200">Query executed in {execution_time:.2f}s</div>'


# Advanced visualization functions adapted from original Funnelytics
def _get_metric_config(selected_metric, custom_metric_label=None):
    """Get metric configuration based on selected metric type

    Args:
        selected_metric: Type of metric - 'users', 'sessions', or 'custom'
        custom_metric_label: Human-readable label for custom metrics (e.g., "Stores")

    Returns:
        Dictionary with metric configuration including type and column names
    """
    metric_configs = {
        "sessions": {
            "metric_type": "Sessions",
            "source_count_col": "source_session_count",
            "target_count_col": "target_session_count",
            "conversion_count_col": "conversion_session_count"
        },
        "users": {
            "metric_type": "Users",
            "source_count_col": "source_user_count",
            "target_count_col": "target_user_count",
            "conversion_count_col": "conversion_user_count"
        },
        "custom": {
            "metric_type": custom_metric_label or "Custom Metric",
            "source_count_col": "source_custom_count",
            "target_count_col": "target_custom_count",
            "conversion_count_col": "conversion_custom_count"
        }
    }
    return metric_configs.get(selected_metric, metric_configs["users"])

def _format_event_label(state: str, event: str, event_params: str = None) -> str:
    """Format event label for visualization display.

    Creates simple, consistent labels: "STATE - EVENT" or "STATE - EVENT - PARAMS"

    Args:
        state: State name
        event: Event name
        event_params: Optional event parameters

    Returns:
        Simple label string with " - " separators
    """
    if event_params and event_params not in ("None", "null", ""):
        return f"{state} - {event} - {event_params}"
    return f"{state} - {event}"


def _create_sankey_data(transition_df, source_count_col, conversion_count_col):
    """Create nodes and links for the Sankey diagram

    Returns:
        all_nodes: List of node labels ("STATE - EVENT" format)
        node_display_labels: List of short display labels (step numbers) - kept for backward compatibility
        sources, targets, link_values, conversion_rates, time_display_values: Link data
        is_dropoff_link: List of booleans indicating which links are drop-off links
        dropoff_idx: Index of the drop-off node (-1 if none)
    """
    all_nodes = []  # list of node labels
    node_display_labels = []  # list of short display labels (step numbers) - legacy
    sources = []  # list of source node indices
    targets = []  # list of target node indices
    link_values = []  # list of link values for each source-target pair
    conversion_rates = []  # list of conversion rates for each source-target pair
    time_display_values = []  # list of formatted time display values for each source-target pair

    step_counter = 1  # Counter for step numbers
    source_counts = {}  # track source totals for drop-off calc
    conversion_sums = {}  # track converted totals per source

    # Sort by step_number to ensure consistent node ordering regardless of data source order
    if "step_number" in transition_df.columns:
        transition_df = transition_df.sort_values("step_number")

    # Collect unique nodes from transitions (in step order)
    for _, row in transition_df.iterrows():
        source_event_where = row.get("source_event_where", "")
        target_event_where = row.get("target_event_where", "")
        step_num = row.get("step_number", step_counter)

        # Create simple labels
        source_node = _format_event_label(row["source_state"], row["source_event"], source_event_where)
        target_node = _format_event_label(row["target_state"], row["target_event"], target_event_where)

        if source_node not in all_nodes:
            all_nodes.append(source_node)
            # Label as step_source (e.g., "step_1_source", "step_2_source") - legacy
            node_display_labels.append(f"step_{step_num}_source")

        if target_node not in all_nodes:
            all_nodes.append(target_node)
            # Label as step_target (e.g., "step_1_target", "step_2_target") - legacy
            node_display_labels.append(f"step_{step_num}_target")

    # Create main transition links
    for _, row in transition_df.iterrows():
        source_event_where = row.get("source_event_where", "")
        target_event_where = row.get("target_event_where", "")

        # Create simple labels to match node identification
        source_node = _format_event_label(row["source_state"], row["source_event"], source_event_where)
        target_node = _format_event_label(row["target_state"], row["target_event"], target_event_where)

        source_idx = all_nodes.index(source_node)
        target_idx = all_nodes.index(target_node)

        sources.append(source_idx)
        targets.append(target_idx)

        # Robust conversion for conversion count (handle strings from Markdown parsing)
        conversion_raw = row[conversion_count_col]
        if pd.isna(conversion_raw) or conversion_raw == "None":
            value = 0
        else:
            try:
                value = int(float(str(conversion_raw)))  # Convert via string->float->int for safety
            except (ValueError, TypeError):
                value = 0
        link_values.append(value)

        # Robust conversion for source count (handle strings from Markdown parsing)
        source_raw = row[source_count_col]
        if pd.isna(source_raw) or source_raw == "None":
            source_count = 0
        else:
            try:
                source_count = float(str(source_raw))
            except (ValueError, TypeError):
                source_count = 0
        conversion_rate = (value / source_count * 100) if source_count > 0 else 0
        conversion_rates.append(conversion_rate)

        # Get time spent value and format it with proper type conversion
        time_spent_raw = row.get("time_spent_seconds", 0)

        # Handle different data types from MCP Hubble parsing
        if pd.isna(time_spent_raw) or time_spent_raw == "None" or time_spent_raw is None:
            time_spent = 0
        elif isinstance(time_spent_raw, str):
            try:
                time_spent = float(time_spent_raw)
            except (ValueError, TypeError):
                time_spent = 0
        else:
            time_spent = float(time_spent_raw) if time_spent_raw is not None else 0

        if time_spent < 0:
            time_display_values.append("-")
        else:
            time_display_values.append(f"{time_spent:.0f} seconds")

        # Track totals for drop-off calculation (needed for visual tapering)
        if source_node not in source_counts:
            source_counts[source_node] = 0
        source_counts[source_node] = max(source_counts[source_node], source_count)

        if source_node not in conversion_sums:
            conversion_sums[source_node] = 0
        conversion_sums[source_node] += value

    # Add invisible drop-off links to preserve visual tapering
    # These links show where the unconverted users went (the "gap" in the flow)
    dropoff_idx = -1
    is_dropoff_link = []  # Track which links are drop-off links

    # Mark existing real links as not drop-off
    for _ in range(len(sources)):
        is_dropoff_link.append(False)

    for source_key, total_source in source_counts.items():
        converted_total = conversion_sums.get(source_key, 0)
        remaining = max(total_source - converted_total, 0)
        if remaining > 0:
            if dropoff_idx == -1:
                all_nodes.append("Drop-off")
                node_display_labels.append("")  # hidden label
                dropoff_idx = len(all_nodes) - 1
            source_idx = all_nodes.index(source_key)
            sources.append(source_idx)
            targets.append(dropoff_idx)
            link_values.append(remaining)
            conversion_rates.append(0)
            time_display_values.append("")
            is_dropoff_link.append(True)  # Mark as drop-off link

    return all_nodes, node_display_labels, sources, targets, link_values, conversion_rates, time_display_values, is_dropoff_link, dropoff_idx


def _create_funnel_data(transition_df, source_count_col, conversion_count_col):
    """Create funnel data (steps and values) for the funnel chart

    Returns:
        funnel_display_labels: Short display labels (e.g., "step_1_source", "step_1_target") - legacy
        funnel_full_labels: Event labels ("STATE - EVENT" format)
        funnel_values: Count values for each step
    """
    funnel_display_labels = []  # Short labels like "step_1_source", "step_1_target" - legacy
    funnel_full_labels = []  # Event labels
    funnel_values = []

    # Ensure source_event_where and target_event_where columns exist (backward compatibility for old funnels)
    if "source_event_where" not in transition_df.columns:
        transition_df["source_event_where"] = ""
    if "target_event_where" not in transition_df.columns:
        transition_df["target_event_where"] = ""

    # Group by source to create funnel steps, but preserve step_number order
    # First sort by step_number to maintain proper funnel order
    transition_df_sorted = transition_df.sort_values("step_number")

    # Track step numbers for each source
    source_step_numbers = {}
    for _, row in transition_df_sorted.iterrows():
        source_key = (row["source_state"], row["source_event"], row.get("source_event_where", ""))
        if source_key not in source_step_numbers:
            source_step_numbers[source_key] = row.get("step_number", len(source_step_numbers) + 1)

    source_groups = transition_df_sorted.groupby(["source_state", "source_event", "source_event_where"], sort=False)

    for (source_state, source_event, source_event_where), group in source_groups:
        # Get the source count (should be the same for all rows in the group) with robust conversion
        source_count_raw = group[source_count_col].iloc[0]
        step_num = group["step_number"].iloc[0] if "step_number" in group.columns else len(funnel_display_labels) + 1

        # Robust conversion for source count
        if pd.isna(source_count_raw) or source_count_raw == "None":
            source_count = 0
        else:
            try:
                source_count = int(float(str(source_count_raw)))
            except (ValueError, TypeError):
                source_count = 0

        # Create simple label
        label = _format_event_label(source_state, source_event, source_event_where)
        display_label = f"step_{step_num}_source"  # legacy

        funnel_display_labels.append(display_label)
        funnel_full_labels.append(label)
        funnel_values.append(source_count)

    # Add final targets that aren't sources (end states)
    source_keys = set()
    for _, row in transition_df.iterrows():
        source_key = _format_event_label(row["source_state"], row["source_event"], row.get("source_event_where", ""))
        source_keys.add(source_key)

    # Get unique target states/events and create formatted labels
    unique_targets = transition_df_sorted[["target_state", "target_event", "target_event_where", "step_number"]].drop_duplicates(
        subset=["target_state", "target_event", "target_event_where"]
    )
    for _, target_row in unique_targets.iterrows():
        target_key = _format_event_label(target_row["target_state"], target_row["target_event"], target_row.get("target_event_where", ""))
        step_num = target_row.get("step_number", len(funnel_display_labels) + 1)

        # Only add if it's not already a source
        if target_key not in source_keys:
            target_group = transition_df[
                (transition_df["target_state"] == target_row["target_state"]) &
                (transition_df["target_event"] == target_row["target_event"]) &
                (transition_df["target_event_where"] == target_row.get("target_event_where", ""))
            ]
            if not target_group.empty:
                # Robust conversion for target conversions sum
                conversion_values = []
                for conv_raw in target_group[conversion_count_col]:
                    if pd.isna(conv_raw) or conv_raw == "None":
                        conversion_values.append(0)
                    else:
                        try:
                            conversion_values.append(int(float(str(conv_raw))))
                        except (ValueError, TypeError):
                            conversion_values.append(0)

                total_conversions = sum(conversion_values)
                display_label = f"step_{step_num}_target"  # legacy
                funnel_display_labels.append(display_label)
                funnel_full_labels.append(target_key)
                funnel_values.append(total_conversions)

    return funnel_display_labels, funnel_full_labels, funnel_values


def _create_empty_figure():
    """Create empty figure for no data scenarios"""
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=["No Data"],
        y=[0],
        name="No Results",
        marker_color="lightgray"
    ))

    fig.update_layout(
        title="Funnel Analysis - No Data Available",
        xaxis_title="Steps",
        yaxis_title="Count",
        height=700
    )
    return fig


def create_sankey_visualization(query_results, selected_metric="users", filters=None, partition_value="Overall", custom_metric_label=None):
    """Create Sankey diagram visualization for funnel flow

    Args:
        query_results: Query results as list of dictionaries or DataFrame
        selected_metric: Type of metric - 'users', 'sessions', or 'custom'
        filters: Filter configuration
        partition_value: Partition value to filter on
        custom_metric_label: Human-readable label for custom metrics (e.g., "Stores")
    """

    # Extract custom metric label from filters if not provided
    if custom_metric_label is None and filters and isinstance(filters, dict):
        custom_metric_label = filters.get("custom_metric_label")

    # Handle different data formats
    if isinstance(query_results, dict):
        if "funnel_transitions" not in query_results or query_results["funnel_transitions"].empty:
            return _create_empty_figure()
        transition_df = query_results["funnel_transitions"]
    elif isinstance(query_results, list):
        # Convert list to DataFrame
        transition_df = pd.DataFrame(query_results)
        if transition_df.empty:
            return _create_empty_figure()
    else:
        logger.warning(f"Unexpected query_results format: {type(query_results)}")
        return _create_empty_figure()

    # Filter by partition value (only if the column exists).
    # Normalize both sides to string because parsed data may contain numeric partition values.
    selected_partition = str(partition_value)
    if "partition_value" in transition_df.columns:
        transition_df = transition_df[transition_df["partition_value"].astype(str) == selected_partition]
    elif partition_value != "Overall":
        # If partition_value column doesn't exist but user selected a specific partition, return empty
        logger.warning(f"partition_value column not found in data, cannot filter by {partition_value}")
        return _create_empty_figure()

    if transition_df.empty:
        return _create_empty_figure()

    # Ensure source_event_where and target_event_where columns exist (backward compatibility for old funnels)
    if "source_event_where" not in transition_df.columns:
        transition_df["source_event_where"] = ""
    if "target_event_where" not in transition_df.columns:
        transition_df["target_event_where"] = ""

    # Get metric configuration
    config = _get_metric_config(selected_metric, custom_metric_label)
    metric_type = config["metric_type"]
    source_count_col = config["source_count_col"]
    target_count_col = config["target_count_col"]
    conversion_count_col = config["conversion_count_col"]

    # Validate that required columns exist in the data
    missing_columns = []
    for col_name, col_purpose in [
        (source_count_col, "source count"),
        (target_count_col, "target count"),
        (conversion_count_col, "conversion count")
    ]:
        if col_name not in transition_df.columns:
            missing_columns.append(f"{col_name} ({col_purpose})")

    if missing_columns:
        logger.warning(f"Missing metric columns for {selected_metric}: {missing_columns}")
        logger.info(f"Available columns: {list(transition_df.columns)}")

        # Try fallback to the opposite metric's columns
        fallback_metric = "users" if selected_metric == "sessions" else "sessions"
        fallback_config = _get_metric_config(fallback_metric)

        # Check if fallback columns exist
        fallback_available = all(
            col in transition_df.columns
            for col in [fallback_config["source_count_col"], fallback_config["target_count_col"], fallback_config["conversion_count_col"]]
        )

        if fallback_available:
            logger.info(f"Using fallback metric columns from {fallback_metric}")
            source_count_col = fallback_config["source_count_col"]
            target_count_col = fallback_config["target_count_col"]
            conversion_count_col = fallback_config["conversion_count_col"]
        else:
            logger.error(f"No suitable metric columns found for {selected_metric}. Cannot create visualization.")
            return _create_empty_figure()

    # Create Sankey data (nodes and links)
    all_nodes, node_display_labels, sources, targets, link_values, conversion_rates, time_display_values, is_dropoff_link, dropoff_idx = _create_sankey_data(
        transition_df, source_count_col, conversion_count_col
    )

    # Debug output
    logger.debug(f"Node labels: {all_nodes}")
    logger.debug(f"Link values: {link_values}")
    logger.debug(f"Conversion rates: {conversion_rates}")
    logger.debug(f"Time display values: {time_display_values}")

    # Node colors and customdata - drop-off node is invisible
    node_colors: list[str] = []
    node_customdata: list[str] = []
    for i, label in enumerate(all_nodes):
        if i == dropoff_idx:
            node_colors.append("rgba(0,0,0,0)")  # Invisible
            node_customdata.append("")
        else:
            node_colors.append("#b7afa5")
            node_customdata.append(label)

    # Node hovertemplate - use array to disable hover on drop-off node
    node_hovertemplates: list[str] = []
    for i in range(len(all_nodes)):
        if i == dropoff_idx:
            node_hovertemplates.append("")  # No tooltip for drop-off
        else:
            node_hovertemplates.append(f"%{{customdata}}<br>%{{value:,}} {metric_type.lower()}<extra></extra>")

    # Link colors - drop-off links are invisible (following the sample code pattern)
    # The key is to NOT set hovertemplate at all - let Plotly use default behavior
    # which doesn't show hover for transparent links
    link_colors: list[str] = []

    for i, is_dropoff in enumerate(is_dropoff_link):
        if is_dropoff:
            link_colors.append("rgba(0,0,0,0)")  # Invisible - no hover with default behavior
        else:
            link_colors.append("#f5f3ee")

    fig = go.Figure()
    fig.add_trace(go.Sankey(
        node=dict(
            pad=15,
            thickness=20,
            line=dict(color="rgba(0,0,0,0)", width=0),
            label=all_nodes,  # Use actual labels instead of step numbers
            customdata=node_customdata,
            color=node_colors,
            hovertemplate=node_hovertemplates,
        ),
        link=dict(
            source=sources,
            target=targets,
            value=link_values,
            color=link_colors,
            # NO hovertemplate - use Plotly default behavior
            # Transparent links won't show hover with default behavior
        )
    ))

    # Build title with filters
    title_parts = [f"Funnel Flow Sankey Diagram - {metric_type}"]

    if filters:
        filter_parts = []
        if filters.get("country_code"):
            filter_parts.append(f"Country: {filters['country_code']}")
        if filters.get("city_name"):
            filter_parts.append(f"City: {filters['city_name']}")
        if filters.get("ost_type"):
            # Handle both single string and array of OS types
            ost_value = filters["ost_type"]
            if isinstance(ost_value, list):
                if len(ost_value) == 1:
                    filter_parts.append(f"OS: {ost_value[0].capitalize()}")
                else:
                    os_names = [os.capitalize() for os in ost_value]
                    filter_parts.append(f"OS: {', '.join(os_names)}")
            else:
                filter_parts.append(f"OS: {ost_value.capitalize()}")

        if filter_parts:
            title_parts.append(f"({', '.join(filter_parts)})")

    full_title = " ".join(title_parts)

    # Update layout
    fig.update_layout(
        hovermode="x",
        title={
            "text": full_title,
            "x": 0.5,
            "xanchor": "center",
            "font": {"size": 20}
        },
        height=700,
        font_size=14,
        margin=dict(l=50, r=50, t=120, b=80),
        annotations=[
            dict(
                text=f"Nodes numbered by step order. Hover over nodes/links for full event details."
                f"<br>Node size = {metric_type.lower()} volume. Time spent = target - source timestamp.",
                showarrow=False,
                xref="paper", yref="paper",
                x=0.5, y=-0.08,
                xanchor="center", yanchor="top",
                font=dict(size=12, color="gray")
            )
        ]
    )

    return fig


def create_funnel_visualization(query_results, selected_metric="users", filters=None, partition_value="Overall", custom_metric_label=None):
    """Create funnel chart visualization for funnel flow

    Args:
        query_results: Query results as list of dictionaries or DataFrame
        selected_metric: Type of metric - 'users', 'sessions', or 'custom'
        filters: Filter configuration
        partition_value: Partition value to filter on
        custom_metric_label: Human-readable label for custom metrics (e.g., "Stores")
    """

    # Extract custom metric label from filters if not provided
    if custom_metric_label is None and filters and isinstance(filters, dict):
        custom_metric_label = filters.get("custom_metric_label")

    # Handle different data formats
    if isinstance(query_results, dict):
        if "funnel_transitions" not in query_results or query_results["funnel_transitions"].empty:
            return _create_empty_figure()
        transition_df = query_results["funnel_transitions"]
    elif isinstance(query_results, list):
        # Convert list to DataFrame
        transition_df = pd.DataFrame(query_results)
        if transition_df.empty:
            return _create_empty_figure()
    else:
        logger.warning(f"Unexpected query_results format: {type(query_results)}")
        return _create_empty_figure()

    # Filter by partition value (only if the column exists).
    # Normalize both sides to string because parsed data may contain numeric partition values.
    selected_partition = str(partition_value)
    if "partition_value" in transition_df.columns:
        transition_df = transition_df[transition_df["partition_value"].astype(str) == selected_partition]
    elif partition_value != "Overall":
        # If partition_value column doesn't exist but user selected a specific partition, return empty
        logger.warning(f"partition_value column not found in data, cannot filter by {partition_value}")
        return _create_empty_figure()

    if transition_df.empty:
        return _create_empty_figure()

    # Ensure source_event_where and target_event_where columns exist (backward compatibility for old funnels)
    if "source_event_where" not in transition_df.columns:
        transition_df["source_event_where"] = ""
    if "target_event_where" not in transition_df.columns:
        transition_df["target_event_where"] = ""

    # Get metric configuration
    config = _get_metric_config(selected_metric, custom_metric_label)
    metric_type = config["metric_type"]
    source_count_col = config["source_count_col"]
    conversion_count_col = config["conversion_count_col"]

    # Validate that required columns exist in the data
    missing_columns = []
    for col_name, col_purpose in [
        (source_count_col, "source count"),
        (conversion_count_col, "conversion count")
    ]:
        if col_name not in transition_df.columns:
            missing_columns.append(f"{col_name} ({col_purpose})")

    if missing_columns:
        logger.warning(f"Missing metric columns for {selected_metric}: {missing_columns}")
        logger.info(f"Available columns: {list(transition_df.columns)}")

        # Try fallback to the opposite metric's columns
        fallback_metric = "users" if selected_metric == "sessions" else "sessions"
        fallback_config = _get_metric_config(fallback_metric)

        # Check if fallback columns exist
        fallback_available = all(
            col in transition_df.columns
            for col in [fallback_config["source_count_col"], fallback_config["conversion_count_col"]]
        )

        if fallback_available:
            logger.info(f"Using fallback metric columns from {fallback_metric}")
            source_count_col = fallback_config["source_count_col"]
            conversion_count_col = fallback_config["conversion_count_col"]
        else:
            logger.error(f"No suitable metric columns found for {selected_metric}. Cannot create visualization.")
            return _create_empty_figure()

    # Create funnel data
    funnel_display_labels, funnel_full_labels, funnel_values = _create_funnel_data(
        transition_df, source_count_col, conversion_count_col
    )

    # Create funnel chart with actual labels
    fig = go.Figure()
    fig.add_trace(go.Funnel(
        y=funnel_full_labels,  # Use actual event labels
        x=funnel_values,
        textinfo="value+percent initial",
        textposition="inside",
        hovertemplate="%{y}<br>%{x:,.0f} " + metric_type.lower() + "<br>%{percentInitial:.1%} of initial<br>%{percentPrevious:.1%} of previous<extra></extra>",
        marker={"color": "#f0ede6"},
        connector={"line": {"color": "#b7afa5", "width": 3}}
    ))

    # Build title with filters
    title_parts = [f"Funnel Chart - {metric_type}"]

    if filters:
        filter_parts = []
        if filters.get("country_code"):
            filter_parts.append(f"Country: {filters['country_code']}")
        if filters.get("city_name"):
            filter_parts.append(f"City: {filters['city_name']}")
        if filters.get("ost_type"):
            # Handle both single string and array of OS types
            ost_value = filters["ost_type"]
            if isinstance(ost_value, list):
                if len(ost_value) == 1:
                    filter_parts.append(f"OS: {ost_value[0].capitalize()}")
                else:
                    os_names = [os.capitalize() for os in ost_value]
                    filter_parts.append(f"OS: {', '.join(os_names)}")
            else:
                filter_parts.append(f"OS: {ost_value.capitalize()}")

        if filter_parts:
            title_parts.append(f"({', '.join(filter_parts)})")

    full_title = " ".join(title_parts)

    # Update layout
    fig.update_layout(
        title={
            "text": full_title,
            "x": 0.5,
            "xanchor": "center",
            "font": {"size": 20}
        },
        height=700,
        font_size=14,
        margin=dict(l=50, r=50, t=120, b=80),
        plot_bgcolor="rgba(0,0,0,0)",   # Transparent plotting area
        annotations=[
            dict(
                text=f"Each step shows {metric_type.lower()} volume. Hover for conversion details.",
                showarrow=False,
                xref="paper", yref="paper",
                x=0.5, y=-0.08,
                xanchor="center", yanchor="top",
                font=dict(size=12, color="gray")
            )
        ]
    )

    return fig


def create_side_by_side_visualization(query_results, selected_metric="users", filters=None,
                                    left_partition="Overall", right_partition="Overall",
                                    chart_types=None, custom_metric_label=None):
    """
    Create side-by-side visualization with different partitions for comparison

    Args:
        query_results: Query results as list of dictionaries (from MCP Hubble)
        selected_metric: 'users', 'sessions', or 'custom'
        filters: Filter configuration
        left_partition: Partition value for left chart
        right_partition: Partition value for right chart
        chart_types: Dict with 'left' and 'right' keys specifying chart types ('sankey' or 'funnel')
        custom_metric_label: Human-readable label for custom metrics (e.g., "Stores")
    """
    try:
        # Extract custom metric label from filters if not provided
        if custom_metric_label is None and filters and isinstance(filters, dict):
            custom_metric_label = filters.get("custom_metric_label")

        # Handle different data formats
        if isinstance(query_results, dict):
            if "funnel_transitions" not in query_results or query_results["funnel_transitions"].empty:
                return _create_empty_figure()
            transition_df = query_results["funnel_transitions"]
        elif isinstance(query_results, list):
            # Convert list to DataFrame
            transition_df = pd.DataFrame(query_results)
            if transition_df.empty:
                return _create_empty_figure()
        else:
            logger.warning(f"Unexpected query_results format: {type(query_results)}")
            return _create_empty_figure()

        # Default chart types
        if chart_types is None:
            chart_types = {"left": "sankey", "right": "funnel"}

        # Ensure partition_value column exists
        if "partition_value" not in transition_df.columns:
            logger.warning("partition_value column not found, cannot create side-by-side comparison")
            return _create_empty_figure()

        # Ensure source_event_where and target_event_where columns exist (backward compatibility for old funnels)
        if "source_event_where" not in transition_df.columns:
            transition_df["source_event_where"] = ""
        if "target_event_where" not in transition_df.columns:
            transition_df["target_event_where"] = ""

        # Filter data for each partition
        left_df = transition_df[transition_df["partition_value"] == left_partition].copy()
        right_df = transition_df[transition_df["partition_value"] == right_partition].copy()

        # Check if data exists for both partitions
        if left_df.empty and right_df.empty:
            logger.warning(f"No data found for partitions: {left_partition} and {right_partition}")
            return _create_empty_figure()

        # Get metric configuration
        config = _get_metric_config(selected_metric, custom_metric_label)
        metric_type = config["metric_type"]
        source_count_col = config["source_count_col"]
        target_count_col = config["target_count_col"]
        conversion_count_col = config["conversion_count_col"]

        # Validate that required columns exist in the data
        missing_columns = []
        for col_name, col_purpose in [
            (source_count_col, "source count"),
            (target_count_col, "target count"),
            (conversion_count_col, "conversion count")
        ]:
            if col_name not in transition_df.columns:
                missing_columns.append(f"{col_name} ({col_purpose})")

        if missing_columns:
            logger.warning(f"Missing metric columns for side-by-side {selected_metric}: {missing_columns}")
            logger.info(f"Available columns: {list(transition_df.columns)}")

            # Try fallback to the opposite metric's columns
            fallback_metric = "users" if selected_metric == "sessions" else "sessions"
            fallback_config = _get_metric_config(fallback_metric)

            # Check if fallback columns exist
            fallback_available = all(
                col in transition_df.columns
                for col in [fallback_config["source_count_col"], fallback_config["target_count_col"], fallback_config["conversion_count_col"]]
            )

            if fallback_available:
                logger.info(f"Using fallback metric columns from {fallback_metric} for side-by-side")
                source_count_col = fallback_config["source_count_col"]
                target_count_col = fallback_config["target_count_col"]
                conversion_count_col = fallback_config["conversion_count_col"]
            else:
                logger.error(f"No suitable metric columns found for side-by-side {selected_metric}. Cannot create visualization.")
                return _create_empty_figure()

        # Determine subplot specs based on chart types
        left_spec = {"type": chart_types["left"]} if chart_types["left"] == "sankey" else {}
        right_spec = {"type": chart_types["right"]} if chart_types["right"] == "sankey" else {}

        # Create subplots with dynamic titles
        left_title = f"{chart_types['left'].title()} - {left_partition}"
        right_title = f"{chart_types['right'].title()} - {right_partition}"

        fig = make_subplots(
            rows=1, cols=2,
            subplot_titles=(left_title, right_title),
            specs=[[left_spec, right_spec]],
            horizontal_spacing=0.12
        )

        # Add left chart
        if not left_df.empty:
            if chart_types["left"] == "sankey":
                # Prepare Sankey data for left
                left_nodes, left_display_labels, left_sources, left_targets, left_values, left_rates, left_time, left_is_dropoff, left_dropoff_idx = _create_sankey_data(
                    left_df, source_count_col, conversion_count_col
                )

                # Node colors and customdata - drop-off node is invisible
                left_node_colors: list[str] = []
                left_node_customdata: list[str] = []
                left_node_hovertemplates: list[str] = []
                for i, label in enumerate(left_nodes):
                    if i == left_dropoff_idx:
                        left_node_colors.append("rgba(0,0,0,0)")
                        left_node_customdata.append("")
                        left_node_hovertemplates.append("")
                    else:
                        left_node_colors.append("#b7afa5")
                        left_node_customdata.append(label)
                        left_node_hovertemplates.append(f"%{{customdata}}<br>%{{value:,}} {metric_type.lower()}<extra></extra>")

                # Link colors - drop-off links are invisible (no hovertemplate for default behavior)
                left_link_colors: list[str] = []

                for i, is_dropoff in enumerate(left_is_dropoff):
                    if is_dropoff:
                        left_link_colors.append("rgba(0,0,0,0)")
                    else:
                        left_link_colors.append("#f5f3ee")

                fig.add_trace(
                    go.Sankey(
                        node=dict(
                            pad=15,
                            thickness=20,
                            line=dict(color="rgba(0,0,0,0)", width=0),
                            label=left_display_labels,
                            customdata=left_node_customdata,
                            color=left_node_colors,
                            hovertemplate=left_node_hovertemplates,
                        ),
                        link=dict(
                            source=left_sources,
                            target=left_targets,
                            value=left_values,
                            color=left_link_colors,
                            # NO hovertemplate - use Plotly default behavior
                        ),
                        name=left_partition
                    ),
                    row=1, col=1
                )

            elif chart_types["left"] == "funnel":
                # Prepare Funnel data for left
                left_display_labels, left_full_labels, left_funnel_values = _create_funnel_data(
                    left_df, source_count_col, conversion_count_col
                )

                fig.add_trace(
                    go.Funnel(
                        y=left_display_labels,  # Short labels like "step_1_source", "step_1_target"
                        x=left_funnel_values,
                        textinfo="value+percent initial",
                        textposition="inside",
                        customdata=left_full_labels,  # Full event names for hover
                        hovertemplate="%{customdata}<br>%{x:,.0f} " + metric_type.lower() + "<br>%{percentInitial:.1%} of initial<br>%{percentPrevious:.1%} of previous<extra></extra>",
                        textfont={"size": 12},
                        marker={"color": "#d6cfc6"},
                        connector={"line": {"color": "#b7afa5", "width": 2}},
                        name=left_partition
                    ),
                    row=1, col=1
                )

        # Add right chart
        if not right_df.empty:
            if chart_types["right"] == "sankey":
                # Prepare Sankey data for right
                right_nodes, right_display_labels, right_sources, right_targets, right_values, right_rates, right_time, right_is_dropoff, right_dropoff_idx = _create_sankey_data(
                    right_df, source_count_col, conversion_count_col
                )

                # Node colors and customdata - drop-off node is invisible
                right_node_colors: list[str] = []
                right_node_customdata: list[str] = []
                right_node_hovertemplates: list[str] = []
                for i, label in enumerate(right_nodes):
                    if i == right_dropoff_idx:
                        right_node_colors.append("rgba(0,0,0,0)")
                        right_node_customdata.append("")
                        right_node_hovertemplates.append("")
                    else:
                        right_node_colors.append("#b7afa5")
                        right_node_customdata.append(label)
                        right_node_hovertemplates.append(f"%{{customdata}}<br>%{{value:,}} {metric_type.lower()}<extra></extra>")

                # Link colors - drop-off links are invisible (no hovertemplate for default behavior)
                right_link_colors: list[str] = []

                for i, is_dropoff in enumerate(right_is_dropoff):
                    if is_dropoff:
                        right_link_colors.append("rgba(0,0,0,0)")
                    else:
                        right_link_colors.append("#f5f3ee")

                fig.add_trace(
                    go.Sankey(
                        node=dict(
                            pad=15,
                            thickness=20,
                            line=dict(color="rgba(0,0,0,0)", width=0),
                            label=right_display_labels,
                            customdata=right_node_customdata,
                            color=right_node_colors,
                            hovertemplate=right_node_hovertemplates,
                        ),
                        link=dict(
                            source=right_sources,
                            target=right_targets,
                            value=right_values,
                            color=right_link_colors,
                            # NO hovertemplate - use Plotly default behavior
                        ),
                        name=right_partition
                    ),
                    row=1, col=2
                )

            elif chart_types["right"] == "funnel":
                # Prepare Funnel data for right
                right_display_labels, right_full_labels, right_funnel_values = _create_funnel_data(
                    right_df, source_count_col, conversion_count_col
                )

                fig.add_trace(
                    go.Funnel(
                        y=right_display_labels,  # Short labels like "step_1_source", "step_1_target"
                        x=right_funnel_values,
                        textinfo="value+percent initial",
                        textposition="inside",
                        customdata=right_full_labels,  # Full event names for hover
                        hovertemplate="%{customdata}<br>%{x:,.0f} " + metric_type.lower() + "<br>%{percentInitial:.1%} of initial<br>%{percentPrevious:.1%} of previous<extra></extra>",
                        textfont={"size": 12},
                        marker={"color": "#f0ede6"},
                        connector={"line": {"color": "#b7afa5", "width": 2}},
                        name=right_partition
                    ),
                    row=1, col=2
                )

        # Build title with filters and partition info
        title_parts = [f"Side-by-Side Comparison - {metric_type}"]
        if left_partition != right_partition:
            title_parts.append(f"({left_partition} vs {right_partition})")

        if filters:
            filter_parts = []
            if filters.get("country_code"):
                filter_parts.append(f"Country: {filters['country_code']}")
            if filters.get("city_name"):
                filter_parts.append(f"City: {filters['city_name']}")
            if filters.get("ost_type"):
                # Handle both single string and array of OS types
                ost_value = filters["ost_type"]
                if isinstance(ost_value, list):
                    if len(ost_value) == 1:
                        filter_parts.append(f"OS: {ost_value[0].capitalize()}")
                    else:
                        os_names = [os.capitalize() for os in ost_value]
                        filter_parts.append(f"OS: {', '.join(os_names)}")
                else:
                    filter_parts.append(f"OS: {ost_value.capitalize()}")

            if filter_parts:
                title_parts.append(f"[{', '.join(filter_parts)}]")

        full_title = " ".join(title_parts)

        # Update layout with improved spacing and font sizes
        fig.update_layout(
            height=700,
            autosize=True,
            title={
                "text": full_title,
                "x": 0.5,
                "xanchor": "center",
                "font": {"size": 16}
            },
            font_size=12,
            margin=dict(l=20, r=20, t=80, b=50),
            plot_bgcolor="rgba(0,0,0,0)",   # Transparent plotting area
            annotations=[
                dict(
                    text=f"Compare funnel performance across different partitions: {left_partition} (left) vs {right_partition} (right)",
                    showarrow=False,
                    xref="paper", yref="paper",
                    x=0.5, y=-0.04,
                    xanchor="center", yanchor="top",
                    font=dict(size=10, color="gray")
                )
            ]
        )

        # Hide y-axis labels on the right side for funnel charts to avoid duplication
        if chart_types.get("right") == "funnel":
            fig.update_yaxes(showticklabels=False, row=1, col=2)

        return fig

    except Exception as e:
        logger.error(f"Error creating side-by-side visualization: {e}")
        return _create_empty_figure()


# ============================================================================
# D3.js Compatible Data Format Functions
# ============================================================================

def create_d3_sankey_data(query_results, selected_metric="users", filters=None, partition_value="Overall", custom_metric_label=None):
    """Create D3.js compatible Sankey data format.

    Returns a dictionary with nodes and links arrays suitable for d3-sankey library.
    Drop-off nodes and links are excluded completely (not just invisible).

    Args:
        query_results: Query results as list of dictionaries or DataFrame
        selected_metric: Type of metric - 'users', 'sessions', or 'custom'
        filters: Filter configuration
        partition_value: Partition value to filter on
        custom_metric_label: Human-readable label for custom metrics

    Returns:
        dict: {
            "nodes": [{"id": "...", "label": "...", "isDropoff": bool}],
            "links": [{"source": "...", "target": "...", "value": int, "conversionRate": float, "timeSpent": str, "isDropoff": bool}],
            "title": "...",
            "metricType": "..."
        }
    """
    # Extract custom metric label from filters if not provided
    if custom_metric_label is None and filters and isinstance(filters, dict):
        custom_metric_label = filters.get("custom_metric_label")

    # Handle different data formats
    if isinstance(query_results, dict):
        if "funnel_transitions" not in query_results or query_results["funnel_transitions"].empty:
            return {"nodes": [], "links": [], "title": "No data", "metricType": "users"}
        transition_df = query_results["funnel_transitions"]
    elif isinstance(query_results, list):
        transition_df = pd.DataFrame(query_results)
        if transition_df.empty:
            return {"nodes": [], "links": [], "title": "No data", "metricType": "users"}
    else:
        logger.warning(f"Unexpected query_results format: {type(query_results)}")
        return {"nodes": [], "links": [], "title": "No data", "metricType": "users"}

    # Filter by partition value.
    # Normalize both sides to string because parsed data may contain numeric partition values.
    selected_partition = str(partition_value)
    if "partition_value" in transition_df.columns:
        transition_df = transition_df[transition_df["partition_value"].astype(str) == selected_partition]
    elif partition_value != "Overall":
        return {"nodes": [], "links": [], "title": "No data", "metricType": "users"}

    if transition_df.empty:
        return {"nodes": [], "links": [], "title": "No data", "metricType": "users"}

    # Ensure event_where columns exist
    if "source_event_where" not in transition_df.columns:
        transition_df["source_event_where"] = ""
    if "target_event_where" not in transition_df.columns:
        transition_df["target_event_where"] = ""

    # Get metric configuration
    config = _get_metric_config(selected_metric, custom_metric_label)
    metric_type = config["metric_type"]
    source_count_col = config["source_count_col"]
    conversion_count_col = config["conversion_count_col"]

    # Validate columns
    if source_count_col not in transition_df.columns or conversion_count_col not in transition_df.columns:
        fallback_metric = "users" if selected_metric == "sessions" else "sessions"
        fallback_config = _get_metric_config(fallback_metric)
        if all(col in transition_df.columns for col in [fallback_config["source_count_col"], fallback_config["conversion_count_col"]]):
            source_count_col = fallback_config["source_count_col"]
            conversion_count_col = fallback_config["conversion_count_col"]
        else:
            return {"nodes": [], "links": [], "title": "No data", "metricType": metric_type}

    # Create Sankey data
    all_nodes, node_display_labels, sources, targets, link_values, conversion_rates, time_display_values, is_dropoff_link, dropoff_idx = _create_sankey_data(
        transition_df, source_count_col, conversion_count_col
    )

    # Build D3-compatible nodes array (excluding drop-off nodes)
    d3_nodes = []
    node_id_map = {}  # Map old index to new index (after filtering)

    for i, label in enumerate(all_nodes):
        if i == dropoff_idx:
            continue  # Skip drop-off node entirely
        node_id = f"node_{i}"
        d3_nodes.append({
            "id": node_id,
            "label": label,
            "isDropoff": False
        })
        node_id_map[i] = node_id

    # Build D3-compatible links array
    # Include drop-off links for proper tapering visualization, but mark them as invisible
    d3_links = []
    connected_node_ids = set()  # Track which nodes are actually connected

    for i, (source_idx, target_idx, value, conv_rate, time_spent, is_dropoff) in enumerate(
        zip(sources, targets, link_values, conversion_rates, time_display_values, is_dropoff_link)
    ):
        if value <= 0:
            continue  # Skip zero-value links

        source_id = node_id_map.get(source_idx)
        target_id = node_id_map.get(target_idx)

        # For drop-off links, we still include them for layout calculation (tapering effect)
        # but mark them as invisible so they won't render
        if is_dropoff:
            # Create a virtual "sink" node for drop-off that won't be visible
            # Use the source node as both source and target (self-loop won't render)
            # Actually, we'll add drop-off value to allow proper node sizing
            if source_id:
                d3_links.append({
                    "source": source_id,
                    "target": "__dropoff__",  # Virtual sink node
                    "value": value,
                    "conversionRate": 0,
                    "timeSpent": "",
                    "isDropoff": True  # Mark as drop-off for hiding
                })
                connected_node_ids.add(source_id)
        elif source_id and target_id:
            d3_links.append({
                "source": source_id,
                "target": target_id,
                "value": value,
                "conversionRate": conv_rate,
                "timeSpent": time_spent,
                "isDropoff": False
            })
            connected_node_ids.add(source_id)
            connected_node_ids.add(target_id)

    # Add virtual drop-off sink node if we have drop-off links
    has_dropoff = any(link.get("isDropoff") for link in d3_links)
    if has_dropoff:
        d3_nodes.append({
            "id": "__dropoff__",
            "label": "",
            "isDropoff": True
        })

    # Filter nodes to only include those that are connected by links (except dropoff sink)
    d3_nodes = [node for node in d3_nodes if node["id"] in connected_node_ids or node["id"] == "__dropoff__"]

    # Build title
    title_parts = [f"Funnel Flow - {metric_type}"]
    if filters:
        filter_parts = []
        if filters.get("country_code"):
            filter_parts.append(f"Country: {filters['country_code']}")
        if filters.get("city_name"):
            filter_parts.append(f"City: {filters['city_name']}")
        if filters.get("ost_type"):
            ost_value = filters["ost_type"]
            if isinstance(ost_value, list):
                filter_parts.append(f"OS: {', '.join(os.capitalize() for os in ost_value)}")
            else:
                filter_parts.append(f"OS: {ost_value.capitalize()}")
        if filter_parts:
            title_parts.append(f"({', '.join(filter_parts)})")

    # Debug logging
    logger.info(f"D3 Sankey Data - Nodes: {len(d3_nodes)}, Links: {len(d3_links)}")
    for node in d3_nodes:
        logger.debug(f"  Node: {node['id']} -> {node['label']}")
    for link in d3_links:
        logger.info(f"  Link: {link['source']} -> {link['target']}, value={link['value']}, rate={link['conversionRate']:.1f}%")

    return {
        "nodes": d3_nodes,
        "links": d3_links,
        "title": " ".join(title_parts),
        "metricType": metric_type.lower()
    }


def create_d3_funnel_data(query_results, selected_metric="users", filters=None, partition_value="Overall", custom_metric_label=None, funnel_steps=None):
    """Create D3.js compatible Funnel data format.

    Returns a dictionary with steps array suitable for D3 funnel visualization.

    Args:
        query_results: Query results as list of dictionaries or DataFrame
        selected_metric: Type of metric - 'users', 'sessions', or 'custom'
        filters: Filter configuration
        partition_value: Partition value to filter on
        custom_metric_label: Human-readable label for custom metrics
        funnel_steps: Optional funnel step definitions with image data

    Returns:
        dict: {
            "steps": [{"id": "...", "label": "...", "value": int, "percentOfInitial": float, "percentOfPrevious": float, "sourceImages": [...], "targetImages": [...]}],
            "title": "...",
            "metricType": "..."
        }
    """
    # Extract custom metric label from filters if not provided
    if custom_metric_label is None and filters and isinstance(filters, dict):
        custom_metric_label = filters.get("custom_metric_label")

    # Handle different data formats
    if isinstance(query_results, dict):
        if "funnel_transitions" not in query_results or query_results["funnel_transitions"].empty:
            return {"steps": [], "title": "No data", "metricType": "users"}
        transition_df = query_results["funnel_transitions"]
    elif isinstance(query_results, list):
        transition_df = pd.DataFrame(query_results)
        if transition_df.empty:
            return {"steps": [], "title": "No data", "metricType": "users"}
    else:
        logger.warning(f"Unexpected query_results format: {type(query_results)}")
        return {"steps": [], "title": "No data", "metricType": "users"}

    # Filter by partition value.
    # Normalize both sides to string because parsed data may contain numeric partition values.
    selected_partition = str(partition_value)
    if "partition_value" in transition_df.columns:
        transition_df = transition_df[transition_df["partition_value"].astype(str) == selected_partition]
    elif partition_value != "Overall":
        return {"steps": [], "title": "No data", "metricType": "users"}

    if transition_df.empty:
        return {"steps": [], "title": "No data", "metricType": "users"}

    # Ensure event_where columns exist
    if "source_event_where" not in transition_df.columns:
        transition_df["source_event_where"] = ""
    if "target_event_where" not in transition_df.columns:
        transition_df["target_event_where"] = ""

    # Get metric configuration
    config = _get_metric_config(selected_metric, custom_metric_label)
    metric_type = config["metric_type"]
    source_count_col = config["source_count_col"]
    conversion_count_col = config["conversion_count_col"]

    # Validate columns
    if source_count_col not in transition_df.columns or conversion_count_col not in transition_df.columns:
        fallback_metric = "users" if selected_metric == "sessions" else "sessions"
        fallback_config = _get_metric_config(fallback_metric)
        if all(col in transition_df.columns for col in [fallback_config["source_count_col"], fallback_config["conversion_count_col"]]):
            source_count_col = fallback_config["source_count_col"]
            conversion_count_col = fallback_config["conversion_count_col"]
        else:
            return {"steps": [], "title": "No data", "metricType": metric_type}

    # Create funnel data
    funnel_display_labels, funnel_full_labels, funnel_values = _create_funnel_data(
        transition_df, source_count_col, conversion_count_col
    )

    # Build D3-compatible steps array
    d3_steps = []
    initial_value = funnel_values[0] if funnel_values else 1

    # Build D3-compatible steps array
    for i, (label, value) in enumerate(zip(funnel_full_labels, funnel_values)):
        percent_of_initial = (value / initial_value * 100) if initial_value > 0 else 0
        percent_of_previous = 100.0 if i == 0 else (value / funnel_values[i - 1] * 100) if funnel_values[i - 1] > 0 else 0

        step_data = {
            "id": f"step_{i}",
            "label": label,
            "value": value,
            "percentOfInitial": percent_of_initial,
            "percentOfPrevious": percent_of_previous
        }

        # Add image data if funnel_steps are provided
        if funnel_steps and isinstance(funnel_steps, list):
            # Normal case: step index matches funnel_steps index
            funnel_step_idx = i if i < len(funnel_steps) else None
            # Last viz step may exceed funnel_steps when final target state is a separate step
            # (e.g. A→B, B→C, C→D creates 4 viz steps but 3 transitions; last step = target of last transition)
            if funnel_step_idx is None and i == len(funnel_full_labels) - 1 and len(funnel_steps) > 0:
                funnel_step_idx = len(funnel_steps) - 1  # Use last transition's target for final state

            if funnel_step_idx is not None:
                funnel_step = funnel_steps[funnel_step_idx]
                if isinstance(funnel_step, dict):
                    # For last visualization step: prioritize targetImages (target state image)
                    is_last_viz_step = i == len(funnel_full_labels) - 1
                    if is_last_viz_step and funnel_step.get("targetImages"):
                        step_data["targetImages"] = funnel_step["targetImages"]
                        if funnel_step.get("sourceImages") is not None:
                            step_data["sourceImages"] = funnel_step["sourceImages"]
                    else:
                        if "sourceImages" in funnel_step and funnel_step["sourceImages"] is not None:
                            step_data["sourceImages"] = funnel_step["sourceImages"]
                        if "targetImages" in funnel_step and funnel_step["targetImages"] is not None:
                            step_data["targetImages"] = funnel_step["targetImages"]

        d3_steps.append(step_data)

    # Build title
    title_parts = [f"Funnel Chart - {metric_type}"]
    if filters:
        filter_parts = []
        if filters.get("country_code"):
            filter_parts.append(f"Country: {filters['country_code']}")
        if filters.get("city_name"):
            filter_parts.append(f"City: {filters['city_name']}")
        if filters.get("ost_type"):
            ost_value = filters["ost_type"]
            if isinstance(ost_value, list):
                filter_parts.append(f"OS: {', '.join(os.capitalize() for os in ost_value)}")
            else:
                filter_parts.append(f"OS: {ost_value.capitalize()}")
        if filter_parts:
            title_parts.append(f"({', '.join(filter_parts)})")

    return {
        "steps": d3_steps,
        "title": " ".join(title_parts),
        "metricType": metric_type.lower()
    }

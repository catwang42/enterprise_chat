"""
Top40 Impact Scorecard non-chat application.

Business logic for the Top40 scorecard page, including Midas API integration
and response formatting helpers.
"""

from .midas_client import MidasClient, MetricDataRequest
from .service import (
    Top40Service,
    compute_cycle_periods,
    compute_last_complete_period,
    format_initiative,
    format_metric_value,
    format_monthly_actual,
    format_reporting_cycle,
    format_updated_at,
)

__all__ = [
    "MidasClient",
    "MetricDataRequest",
    "Top40Service",
    "compute_cycle_periods",
    "compute_last_complete_period",
    "format_initiative",
    "format_metric_value",
    "format_monthly_actual",
    "format_reporting_cycle",
    "format_updated_at",
]

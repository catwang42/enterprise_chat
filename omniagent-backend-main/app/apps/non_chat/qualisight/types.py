"""
Domain types for QualiSight analysis.

This module is intentionally framework-agnostic so business logic remains easy to test.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any


class AnalysisType(str, Enum):
    """Supported QualiSight analysis methods."""

    THEME_FREQUENCY = "theme_frequency"
    SOURCE_BREAKDOWN = "source_breakdown"


@dataclass
class BookingFilter:
    """Filter options used to narrow booking-level qualitative records."""

    country_codes: list[str] = field(default_factory=list)
    cities: list[str] = field(default_factory=list)
    booking_codes: list[str] = field(default_factory=list)
    product_lines: list[str] = field(default_factory=list)
    feedback_sources: list[str] = field(default_factory=list)
    start_date: datetime | None = None
    end_date: datetime | None = None


@dataclass
class QualiSightBookingRecord:
    """Input record representing one booking feedback payload."""

    booking_code: str
    feedback_text: str
    country_code: str | None = None
    city: str | None = None
    product_line: str | None = None
    feedback_source: str | None = None
    rating: float | None = None
    created_at: datetime | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class QualiSightAnalysisInput:
    """Complete analysis payload consumed by business logic."""

    name: str
    description: str | None
    filters: BookingFilter
    records: list[QualiSightBookingRecord]
    analysis_types: list[AnalysisType]
    max_topics: int | None = None
    custom_focus_prompt: str | None = None

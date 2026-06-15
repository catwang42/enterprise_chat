"""
Enhanced logging utilities for Energon (Marketing AI) with:
1. Correlation IDs (energon_report_id) on all logs
2. Structured error logging with context
3. Stage timing summaries
4. Persistent metadata context (using contextvars)
"""

import asyncio
import contextvars
import json
import logging
import time
from contextlib import asynccontextmanager, contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Optional

# Context variables for persistent metadata across async/sync code
_energon_report_id: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "energon_report_id", default=None
)
_user: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("user", default=None)
_country: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("country", default=None)
_vertical: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("vertical", default=None)
_product_offering: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "product_offering", default=None
)


def set_energon_context(
    report_id: str,
    user: Optional[str] = None,
    country: Optional[str] = None,
    vertical: Optional[str] = None,
    product_offering: Optional[str] = None,
) -> None:
    """
    Set the Energon request context. This persists across all logging calls for this async task.
    
    Call this once at the start of report generation.
    """
    _energon_report_id.set(report_id)
    if user:
        _user.set(user)
    if country:
        _country.set(country)
    if vertical:
        _vertical.set(vertical)
    if product_offering:
        _product_offering.set(product_offering)


def get_energon_context() -> dict[str, Any]:
    """Get current Energon context as a dict. Used internally for logging."""
    return {
        "report_id": _energon_report_id.get(),
        "user": _user.get(),
        "country": _country.get(),
        "vertical": _vertical.get(),
        "product_offering": _product_offering.get(),
    }


def clear_energon_context() -> None:
    """Clear the Energon context. Call when report generation completes."""
    _energon_report_id.set(None)
    _user.set(None)
    _country.set(None)
    _vertical.set(None)
    _product_offering.set(None)


class EnergorLogFilter(logging.Filter):
    """
    Log filter that injects Energon context (report_id, user, country, etc.)
    into every log record for easy correlation.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        ctx = get_energon_context()
        record.energon_report_id = ctx.get("report_id") or "N/A"
        record.energon_user = ctx.get("user") or "N/A"
        record.energon_country = ctx.get("country") or "N/A"
        return True


class EnergorFormatter(logging.Formatter):
    """
    Custom formatter that includes Energon context in log messages.
    Format: TIMESTAMP LOGGER - LEVEL - [Marketing AI (Energon) - energon_report_id: report_id] MESSAGE
    
    Example:
      2026-05-04 11:31:31 - app.apps.non_chat.comms_compass.report.report_service - INFO - [Marketing AI (Energon) - energon_report_id: 20260504-113012-b2e243366] stage=data_collection complete: duration=79.3s...
    """

    def format(self, record: logging.LogRecord) -> str:
        # Get the base formatted message (without our injection)
        base_msg = super().format(record)
        
        # Extract report_id from the record
        report_id = getattr(record, "energon_report_id", None)
        
        # If no report_id, return as-is
        if not report_id or report_id == "N/A":
            return base_msg
        
        # Parse the base message: "TIMESTAMP - LOGGER - LEVEL - MESSAGE"
        # Split on first 3 occurrences of " - "
        parts = base_msg.split(" - ", 3)
        if len(parts) < 4:
            return base_msg
        
        timestamp = parts[0]
        logger_name = parts[1]
        level = parts[2]
        message = parts[3]
        
        # Inject Energon context into the message
        energon_prefix = f"[Marketing AI (Energon) - energon_report_id: {report_id}] "
        
        # If message already has the prefix, don't double-inject
        if message.startswith("[Marketing AI (Energon)"):
            # Already has the prefix, return as-is
            pass
        else:
            # Add the prefix
            message = energon_prefix + message
        
        return f"{timestamp} - {logger_name} - {level} - {message}"


@dataclass
class ErrorContext:
    """Structured error context for detailed error logging."""

    error_code: str
    error_title: str
    error_message: str
    stage: str
    component: str
    exception_type: Optional[str] = None
    exception_line: Optional[str] = None
    recovery_action: str = "fail"
    error_severity: str = "blocking"
    additional_context: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "error_code": self.error_code,
            "error_title": self.error_title,
            "error_message": self.error_message,
            "stage": self.stage,
            "component": self.component,
            "exception_type": self.exception_type,
            "exception_line": self.exception_line,
            "recovery_action": self.recovery_action,
            "error_severity": self.error_severity,
            "additional_context": self.additional_context,
        }


def log_error_with_context(
    logger: logging.Logger,
    context: ErrorContext,
) -> None:
    """
    Log an error with full structured context.
    
    Example:
        context = ErrorContext(
            error_code="LLM_JSON_PARSE",
            error_title="LLM Response JSON Parsing Failed",
            error_message="Malformed JSON in LLM response",
            stage="amplify",
            component="AmplifyAgent",
            exception_type="json.JSONDecodeError",
            exception_line="line 145: json.loads(text)",
            recovery_action="skip_pattern_extraction",
            error_severity="non_blocking",
            additional_context={
                "llm_response_tokens": 3891,
                "response_size_bytes": 15234,
                "char_position": 2491,
            }
        )
        log_error_with_context(logger, context)
    """
    ctx_dict = context.to_dict()
    ctx_json = json.dumps(ctx_dict, default=str)
    
    logger.error(
        f"[Marketing AI (Energon)] [{context.component}] {context.error_title}\n"
        f"  Error Code: {context.error_code}\n"
        f"  Stage: {context.stage}\n"
        f"  Recovery: {context.recovery_action} (severity: {context.error_severity})\n"
        f"  Exception: {context.exception_type} at {context.exception_line}\n"
        f"  Details: {ctx_json}"
    )


@dataclass
class StageMetrics:
    """Metrics for a single stage in the report generation pipeline."""

    stage: str
    status: str  # "complete", "failed", "skipped"
    duration_sec: float
    items_processed: int = 0
    additional_metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "status": self.status,
            "duration_sec": round(self.duration_sec, 2),
            "items_processed": self.items_processed,
            **self.additional_metrics,
        }


def log_stage_complete(
    logger: logging.Logger,
    metrics: StageMetrics,
) -> None:
    """
    Log stage completion with timing and metrics in JSON format.
    
    Example:
        metrics = StageMetrics(
            stage="data_collection",
            status="complete",
            duration_sec=79.3,
            items_processed=1491,
            additional_metrics={
                "Amplify": 490,
                "Boost": 245,
                "Continue": 38,
                "Deprioritise": 255,
            }
        )
        log_stage_complete(logger, metrics)
    """
    metrics_dict = metrics.to_dict()
    report_id = _energon_report_id.get() or "N/A"
    
    logger.info(
        f"[Marketing AI (Energon) - energon_report_id: {report_id}] stage_complete: %s",
        json.dumps(metrics_dict, default=str)
    )


@contextmanager
def stage_timer(
    logger: logging.Logger,
    stage_name: str,
    on_complete: Optional[callable] = None,
):
    """
    Context manager to measure and log stage duration.
    
    Example:
        with stage_timer(logger, "data_collection") as timer:
            # do work
            items = await fetch_data()
        
        # Automatically logs stage completion with duration
        # Call on_complete callback if provided for custom metrics
    """
    start_time = time.time()
    
    class Timer:
        def __init__(self):
            self.start = start_time
            self.items = 0
            self.metrics = {}
        
        def add_metric(self, key: str, value: Any) -> None:
            self.metrics[key] = value
    
    timer = Timer()
    try:
        yield timer
    finally:
        duration = time.time() - start_time
        metrics = StageMetrics(
            stage=stage_name,
            status="complete",
            duration_sec=duration,
            items_processed=timer.items,
            additional_metrics=timer.metrics,
        )
        log_stage_complete(logger, metrics)


@asynccontextmanager
async def async_stage_timer(
    logger: logging.Logger,
    stage_name: str,
):
    """
    Async context manager to measure and log stage duration.
    
    Example:
        async with async_stage_timer(logger, "amplify") as timer:
            patterns = await amplify_agent.analyze(items)
            timer.items = len(patterns)
            timer.add_metric("patterns_found", len(patterns))
    """
    start_time = time.time()
    
    class Timer:
        def __init__(self):
            self.start = start_time
            self.items = 0
            self.metrics = {}
        
        def add_metric(self, key: str, value: Any) -> None:
            self.metrics[key] = value
    
    timer = Timer()
    try:
        yield timer
    finally:
        duration = time.time() - start_time
        metrics = StageMetrics(
            stage=stage_name,
            status="complete",
            duration_sec=duration,
            items_processed=timer.items,
            additional_metrics=timer.metrics,
        )
        log_stage_complete(logger, metrics)

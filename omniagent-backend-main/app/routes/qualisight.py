import ast
import asyncio
import io
import json
import logging
import random
import uuid
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.services.mcp_auth_service import MCPAuthService
from app.agents.services.mcp_connection_service import MCPConnectionService
from app.apps.non_chat.qualisight import (
    AnalysisType,
    BookingFilter,
    QualiSightAnalysisInput,
    QualiSightAnalysisService,
    QualiSightBookingRecord,
    get_ml_clustering_service,
)
from app.apps.non_chat.qualisight.query_builder import (
    DEFAULT_MAX_RECORDS,
    ServiceType,
    build_combined_query,
    get_food_product_filter_names,
    get_mart_product_filter_names,
    get_omni_product_filter_names,
    get_transport_product_filter_names,
)
from app.apps.non_chat.qualisight.translation_service import (
    qualisight_translation_service,
)
from app.core.config import app_config
from app.routes.system_prompts import get_current_user_info
from app.storage.city_repository import CityRepository
from app.storage.connection import SessionLocal, get_session
from app.storage.models import QualiSightPreviewMessage
from app.storage.qualisight_preview_repository import QualiSightPreviewRepository
from app.storage.qualisight_repository import QualiSightRepository
from app.storage.qualisight_shared_repository import QualiSightSharedRepository

router = APIRouter(prefix="/qualisight", tags=["qualisight"])
logger = logging.getLogger(__name__)

MAX_PREVIEW_MESSAGES = 1000


class AnalysisMethod(str, Enum):
    CLUSTERING = "CLUSTERING"
    THEMATIC = "THEMATIC"


class QualiSightBookingRecordRequest(BaseModel):
    booking_code: str
    feedback_text: str
    country_code: str | None = None
    city: str | None = None
    product_line: str | None = None
    feedback_source: str | None = None
    rating: float | None = None
    created_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class QualiSightFilterRequest(BaseModel):
    service_type: ServiceType = ServiceType.TRANSPORT
    country_codes: list[str] | None = None
    country: list[str] | None = None
    cities: list[str] | None = None
    city: list[str] | None = None
    booking_codes: list[str] | None = None
    booking_code: list[str] | None = None
    product_lines: list[str] | None = None
    feedback_sources: list[str] | None = None
    taxi_types: list[str] | None = None
    status_filters: list[str] | None = None
    transport_product_filters: list[str] | None = None
    chat_severity: list[str] | None = None
    order_status: list[str] | None = None
    merchant_ids: list[str] | None = None
    food_product_filters: list[str] | None = None
    mart_product_filters: list[str] | None = None
    omni_product_filters: list[str] | None = None
    max_records: int = 100000
    custom_sql_conditions: str | None = None
    start_date: datetime | None = None
    end_date: datetime | None = None


class CreateQualiSightAnalysisRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: str | None = Field(None, max_length=2000)
    filters: QualiSightFilterRequest = Field(default_factory=QualiSightFilterRequest)
    analysis_method: AnalysisMethod = AnalysisMethod.CLUSTERING
    analysis_types: list[AnalysisType] = Field(
        default_factory=lambda: [AnalysisType.THEME_FREQUENCY],
    )
    records: list[QualiSightBookingRecordRequest] = Field(
        ...,
        min_length=1,
        description="Raw booking-level qualitative records to analyze.",
    )


class QualiSightPreviewRequest(BaseModel):
    filters: QualiSightFilterRequest = Field(default_factory=QualiSightFilterRequest)
    feedback_sources: list[str] = Field(default_factory=list)
    records: list[QualiSightBookingRecordRequest] = Field(default_factory=list)
    source_query: str | None = Field(
        None,
        description="Optional raw Presto SQL query. If provided, it overrides generated query.",
    )


class AnalysisFromPreviewRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: str | None = Field(None, max_length=2000)
    analysis_method: AnalysisMethod = AnalysisMethod.CLUSTERING
    max_topics: int | None = Field(None, ge=3, le=25, description="Max topics for THEMATIC analysis (3–25)")
    clustering_granularity: str | None = Field(None, description="Granularity for CLUSTERING: fine | balanced | coarse")
    custom_focus_prompt: str | None = Field(
        None,
        max_length=2000,
        description="Optional focus area for THEMATIC analysis (e.g. 'driver behavior', 'app usability')",
    )


class SaveAnalysisRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: str | None = Field(None, max_length=2000)
    tags: list[str] | None = None
    is_favorite: bool = False
    is_public: bool | None = None


class SaveAnalysisResponse(BaseModel):
    analysis_id: str
    name: str
    saved: bool
    message: str


class FavoriteToggleRequest(BaseModel):
    is_favorite: bool


class ShareAnalysisRequest(BaseModel):
    analysis_id: str


class DataPreviewMessageResponse(BaseModel):
    message_index: int
    original_message: str
    translated_message: str | None = None
    booking_code: str | None = None
    feedback_source: str
    created_at: str | None = None
    merchant_id: str | None = None
    sessionid: str | None = None


class DataPreviewResponse(BaseModel):
    preview_id: str
    filters_used: dict[str, Any]
    feedback_sources: list[str]
    total_messages_found: int
    sampled_messages_count: int
    is_sampled: bool
    sample_data: list[DataPreviewMessageResponse]
    is_translated: bool
    created_at: datetime
    expires_at: datetime


class TranslationStatus(BaseModel):
    preview_id: str
    is_complete: bool
    progress_percentage: float
    translated_count: int
    total_count: int
    error_message: str | None = None


class QualiSightAnalysisResponse(BaseModel):
    analysis_id: str
    name: str
    description: str | None = None
    status: str = "COMPLETED"
    analysis_method: AnalysisMethod = AnalysisMethod.CLUSTERING
    error_message: str | None = None
    progress_percentage: float | None = None
    filters: dict[str, Any]
    analysis_types: list[str]
    input_records_count: int
    filtered_records_count: int
    results: dict[str, Any]
    tags: list[str] | None = None
    is_favorite: bool = False
    is_public: bool = False
    owner_user_id: str | None = None
    is_owner: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


def _to_domain_filters(request: QualiSightFilterRequest) -> BookingFilter:
    country_codes = request.country_codes or request.country
    cities = request.cities or request.city
    booking_codes = request.booking_codes or request.booking_code
    return BookingFilter(
        country_codes=country_codes,
        cities=cities,
        booking_codes=booking_codes,
        product_lines=request.product_lines,
        feedback_sources=request.feedback_sources,
        start_date=request.start_date,
        end_date=request.end_date,
    )


def _to_booking_filter_from_preview_filters(raw_filters: dict[str, Any] | None) -> BookingFilter:
    payload = raw_filters or {}

    def _to_list(value: Any) -> list[str]:
        if isinstance(value, list):
            return [str(item) for item in value if str(item).strip()]
        return []

    def _to_datetime(value: Any) -> datetime | None:
        if value is None or isinstance(value, datetime):
            return value
        try:
            value_str = str(value).strip()
            if not value_str:
                return None
            return datetime.fromisoformat(value_str.replace("Z", "+00:00"))
        except Exception:
            return None

    return BookingFilter(
        country_codes=_to_list(payload.get("country_codes") or payload.get("country")),
        cities=_to_list(payload.get("cities") or payload.get("city")),
        booking_codes=_to_list(payload.get("booking_codes") or payload.get("booking_code")),
        product_lines=_to_list(payload.get("product_lines")),
        feedback_sources=_to_list(payload.get("feedback_sources")),
        start_date=_to_datetime(payload.get("start_date")),
        end_date=_to_datetime(payload.get("end_date")),
    )


def _to_domain_records(
    records: list[QualiSightBookingRecordRequest],
) -> list[QualiSightBookingRecord]:
    return [
        QualiSightBookingRecord(
            booking_code=record.booking_code,
            feedback_text=record.feedback_text,
            country_code=record.country_code,
            city=record.city,
            product_line=record.product_line,
            feedback_source=record.feedback_source,
            rating=record.rating,
            created_at=record.created_at,
            metadata=record.metadata,
        )
        for record in records
    ]


def _infer_analysis_method(results: dict[str, Any], analysis_types: list[str]) -> AnalysisMethod:
    execution = results.get("_execution") if isinstance(results, dict) else None
    method_raw = execution.get("analysis_method") if isinstance(execution, dict) else None
    if method_raw == AnalysisMethod.THEMATIC.value:
        return AnalysisMethod.THEMATIC
    if method_raw == AnalysisMethod.CLUSTERING.value:
        return AnalysisMethod.CLUSTERING
    if isinstance(results, dict) and "clustering" in results:
        return AnalysisMethod.CLUSTERING
    return AnalysisMethod.THEMATIC


def _execution_metadata(results: dict[str, Any]) -> dict[str, Any]:
    execution = results.get("_execution") if isinstance(results, dict) else None
    if not isinstance(execution, dict):
        return {}
    return execution


def _public_results(results: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(results, dict):
        return {}
    payload = dict(results)
    payload.pop("_execution", None)
    payload.pop("_metadata", None)
    return payload


def _to_response(
    entity,
    viewer_user_id: str | None = None,
    viewer_favorite_ids: set[str] | None = None,
) -> QualiSightAnalysisResponse:
    results_payload = entity.results or {}
    execution = _execution_metadata(results_payload)
    analysis_types = entity.analysis_types or []
    method = _infer_analysis_method(results_payload, analysis_types)
    metadata = results_payload.get("_metadata") or {}

    is_owner = entity.user_id == viewer_user_id if viewer_user_id is not None else True

    favorite_ids = viewer_favorite_ids or set()
    is_favorite = entity.analysis_id in favorite_ids or (
        is_owner and bool(metadata.get("is_favorite", False))
    )

    return QualiSightAnalysisResponse(
        analysis_id=entity.analysis_id,
        name=entity.name,
        description=entity.description,
        status=execution.get("status", "COMPLETED"),
        analysis_method=method,
        error_message=execution.get("error_message"),
        progress_percentage=execution.get("progress_percentage"),
        filters=entity.filters or {},
        analysis_types=analysis_types,
        input_records_count=entity.input_records_count,
        filtered_records_count=entity.filtered_records_count,
        results=_public_results(results_payload),
        tags=metadata.get("tags"),
        is_favorite=is_favorite,
        is_public=bool(metadata.get("is_public", False)),
        owner_user_id=entity.user_id,
        is_owner=is_owner,
        created_at=entity.created_at,
        updated_at=entity.updated_at,
    )


def _preview_messages_to_response(
    messages: list[QualiSightPreviewMessage],
) -> list[DataPreviewMessageResponse]:
    return [
        DataPreviewMessageResponse(
            message_index=msg.message_index,
            original_message=msg.original_message,
            translated_message=msg.translated_message,
            booking_code=msg.booking_code,
            feedback_source=msg.feedback_source,
            created_at=msg.created_at_original,
            merchant_id=msg.merchant_id,
            sessionid=msg.sessionid,
        )
        for msg in messages
    ]


def _build_rich_export_csv(entity) -> str:
    """Produce a multi-section CSV matching the standard export format."""
    import csv as csv_module
    buf = io.StringIO()
    writer = csv_module.writer(buf)

    results = entity.results or {}
    execution = _execution_metadata(results)
    metadata = results.get("_metadata") or {}

    # ── Section 1: Analysis metadata ──────────────────────────────────────────
    writer.writerow(["=== ANALYSIS INFO ==="])
    writer.writerow(["Field", "Value"])
    writer.writerow(["Analysis ID", entity.analysis_id])
    writer.writerow(["Name", entity.name])
    writer.writerow(["Description", entity.description or ""])
    writer.writerow(["Method", execution.get("analysis_method", "UNKNOWN")])
    writer.writerow(["Status", execution.get("status", "UNKNOWN")])
    writer.writerow(["Total Messages", entity.filtered_records_count])
    writer.writerow(["Created At", str(entity.created_at or "")])
    writer.writerow([])

    # ── Section 2: Summary (themes / clusters) ────────────────────────────────
    writer.writerow(["=== SUMMARY ==="])
    top_themes = results.get("theme_frequency", {}).get("top_themes", [])
    clusters = results.get("clustering", {}).get("clusters", [])

    if clusters:
        writer.writerow(["Cluster ID", "Label", "Size", "Percentage", "Keywords"])
        total = entity.filtered_records_count or 1
        for cl in clusters:
            pct = round(cl.get("size", 0) / total * 100, 2) if total else 0
            keywords = ", ".join(cl.get("top_tokens", []))
            writer.writerow([cl.get("cluster_id", ""), cl.get("label", ""), cl.get("size", 0), pct, keywords])
    elif top_themes:
        writer.writerow(["Theme", "Count", "Percentage"])
        total = sum(t.get("count", 0) for t in top_themes) or 1
        for theme in top_themes:
            pct = round(theme.get("count", 0) / total * 100, 2)
            writer.writerow([theme.get("theme", ""), theme.get("count", 0), pct])
    else:
        writer.writerow(["No summary data available"])
    writer.writerow([])

    # ── Section 3: Message-level data ─────────────────────────────────────────
    writer.writerow(["=== MESSAGES ==="])
    message_rows: list[dict] = []
    topics = results.get("topics", {}).get("topics", []) if isinstance(results.get("topics"), dict) else []

    for cl in clusters:
        for msg in cl.get("representative_messages", []):
            if isinstance(msg, dict):
                message_rows.append({
                    "cluster_id": cl.get("cluster_id", ""),
                    "cluster_label": cl.get("label", ""),
                    "booking_code": msg.get("booking_code", ""),
                    "feedback_source": msg.get("feedback_source", ""),
                    "message": msg.get("text", msg.get("feedback_text", "")),
                    "created_at": msg.get("created_at", ""),
                })
            elif isinstance(msg, str):
                message_rows.append({
                    "cluster_id": cl.get("cluster_id", ""),
                    "cluster_label": cl.get("label", ""),
                    "booking_code": "",
                    "feedback_source": "",
                    "message": msg,
                    "created_at": "",
                })

    for topic in topics:
        if not isinstance(topic, dict):
            continue
        for msg in topic.get("sample_messages", []):
            if isinstance(msg, dict):
                message_rows.append({
                    "cluster_id": topic.get("topic_id", ""),
                    "cluster_label": topic.get("title", ""),
                    "booking_code": msg.get("booking_code", ""),
                    "feedback_source": msg.get("feedback_source", ""),
                    "message": msg.get("message", msg.get("text", msg.get("feedback_text", ""))),
                    "created_at": msg.get("created_at", ""),
                })
            elif isinstance(msg, str):
                message_rows.append({
                    "cluster_id": topic.get("topic_id", ""),
                    "cluster_label": topic.get("title", ""),
                    "booking_code": "",
                    "feedback_source": "",
                    "message": msg,
                    "created_at": "",
                })

    if message_rows:
        id_col = "Topic ID" if topics and not clusters else "Cluster ID"
        label_col = "Topic" if topics and not clusters else "Cluster Label"
        writer.writerow([id_col, label_col, "Booking Code", "Source", "Message", "Created At"])
        for row in message_rows:
            writer.writerow([
                row["cluster_id"], row["cluster_label"], row["booking_code"],
                row["feedback_source"], row["message"], row["created_at"],
            ])
    else:
        writer.writerow(["No message-level data available"])
    writer.writerow([])

    # ── Section 4: Source breakdown ────────────────────────────────────────────
    writer.writerow(["=== DATA QUALITY & BREAKDOWN ==="])
    sources = results.get("source_breakdown", {}).get("sources", [])
    if sources:
        writer.writerow(["Source", "Count"])
        for src in sources:
            writer.writerow([src.get("source", ""), src.get("count", "")])
        writer.writerow([])

    # Tags / favorite metadata
    if metadata:
        writer.writerow(["=== USER METADATA ==="])
        writer.writerow(["Tags", ", ".join(metadata.get("tags") or [])])
        writer.writerow(["Favorited", "Yes" if metadata.get("is_favorite") else "No"])

    return buf.getvalue()


def _escape_sql(value: str) -> str:
    return value.replace("'", "''")


def _parse_markdown_table(table_text: str) -> list[dict[str, Any]]:
    lines = [line.strip() for line in table_text.split("\n") if line.strip()]
    if len(lines) < 3:
        return []
    header_line = lines[0]
    separator_line = lines[1]
    if "|" not in header_line or "|" not in separator_line:
        return []

    headers = [col.strip() for col in header_line.strip("|").split("|")]
    if not headers:
        return []

    rows: list[dict[str, Any]] = []
    for line in lines[2:]:
        if not line.startswith("|"):
            continue
        values = [val.strip() for val in line.strip("|").split("|")]
        if len(values) != len(headers):
            continue
        row_dict = dict(zip(headers, values))
        rows.append(row_dict)
    return rows


def _coerce_row_datetime(value: Any) -> datetime | None:
    """Best-effort parsing for timestamp-like row values."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    try:
        value_str = str(value).strip()
        if not value_str:
            return None
        # Handle common UTC suffix from serialized timestamps.
        value_str = value_str.replace("Z", "+00:00")
        return datetime.fromisoformat(value_str)
    except Exception:
        return None


def _normalize_presto_result(raw_result: Any) -> list[dict[str, Any]]:
    if isinstance(raw_result, list):
        return [row for row in raw_result if isinstance(row, dict)]

    if isinstance(raw_result, str):
        # Funnelytics-compatible handling: JSON first, then markdown table.
        try:
            parsed = json.loads(raw_result)
            if isinstance(parsed, list):
                return [row for row in parsed if isinstance(row, dict)]
            if isinstance(parsed, dict):
                # Handle {"result": "markdown_table"} format from MCP
                if "result" in parsed and isinstance(parsed["result"], str):
                    return _parse_markdown_table(parsed["result"])
                rows = parsed.get("rows")
                columns = parsed.get("columns")
                if isinstance(rows, list) and isinstance(columns, list):
                    return [
                        {str(col): row[idx] if idx < len(row) else None for idx, col in enumerate(columns)}
                        for row in rows
                        if isinstance(row, list)
                    ]
        except json.JSONDecodeError:
            return _parse_markdown_table(raw_result)
    return []


def _extract_session_id(http_request: Request, session_id_header: str | None) -> str | None:
    return session_id_header or http_request.cookies.get("auth-session")


def _parse_chat_messages(raw_messages: Any, fallback_time: Any) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = []
    parsed = raw_messages
    if isinstance(parsed, str):
        stripped = parsed.strip()
        if stripped in ("", "[]", "null", "None", "NA", "N/A"):
            parsed = []
        else:
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError:
                try:
                    parsed = ast.literal_eval(stripped)
                except (ValueError, SyntaxError):
                    parsed = []

    if not isinstance(parsed, list):
        return messages

    for item in parsed:
        if isinstance(item, str):
            if ":" not in item:
                continue
            sender, message = item.split(":", 1)
            messages.append(
                {
                    "sender": sender.strip().upper(),
                    "message": message.strip(),
                    "time": fallback_time,
                }
            )
        elif isinstance(item, dict):
            sender = (
                item.get("sender")
                or item.get("role")
                or item.get("from")
                or item.get("actor")
                or "UNKNOWN"
            )
            message = (
                item.get("message")
                or item.get("text")
                or item.get("content")
                or item.get("body")
                or ""
            )
            event_time = item.get("time") or item.get("timestamp") or item.get("created_at") or fallback_time
            if str(message).strip():
                messages.append(
                    {
                        "sender": str(sender).strip().upper(),
                        "message": str(message).strip(),
                        "time": event_time,
                    }
                )
    return messages


def _parse_timeline(raw_timeline: Any) -> list[Any]:
    if raw_timeline is None:
        return []
    if isinstance(raw_timeline, list):
        return raw_timeline
    if isinstance(raw_timeline, str):
        stripped = raw_timeline.strip()
        if stripped in ("", "[]", "null", "None", "NA", "N/A"):
            return []
        try:
            parsed = json.loads(stripped)
            return parsed if isinstance(parsed, list) else []
        except json.JSONDecodeError:
            try:
                parsed = ast.literal_eval(stripped)
                return parsed if isinstance(parsed, list) else []
            except (ValueError, SyntaxError):
                return []
    return []


def _extract_message_timestamps(chatroom_timeline: Any) -> list[str]:
    timeline = _parse_timeline(chatroom_timeline)
    timestamps: list[str] = []
    for event in timeline:
        if isinstance(event, list) and len(event) >= 4:
            timestamp = event[3]
            if timestamp is not None and str(timestamp).strip():
                timestamps.append(str(timestamp))
    return timestamps


def _build_chat_messages_with_timeline(
    row: dict[str, Any],
    fallback_time: Any,
) -> list[dict[str, Any]]:
    message_timestamps = _extract_message_timestamps(row.get("chatroom_timeline"))
    raw_message_payload = (
        row.get("message_content_with_SYS")
        or row.get("message_content")
        or row.get("message_content_with_sys")
    )
    messages = _parse_chat_messages(raw_message_payload, fallback_time)
    if not message_timestamps:
        return messages
    return [
        {
            **message,
            "time": message_timestamps[idx] if idx < len(message_timestamps) else message.get("time", fallback_time),
        }
        for idx, message in enumerate(messages)
    ]


def _format_utc_timestamp(ts: Any) -> str | None:
    if ts is None:
        return None
    ts_str = str(ts).strip()
    if ts_str.lower() in {"", "null", "none", "na", "n/a"}:
        return None
    if not ts_str:
        return None
    if "Z" in ts_str or "+" in ts_str or "-" in ts_str[-6:]:
        return ts_str
    return ts_str.replace(" ", "T") + "Z"


def _build_timeline_events(row: dict[str, Any]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []

    calling_timeline = _parse_timeline(row.get("calling_timeline"))
    for event in calling_timeline:
        if isinstance(event, dict):
            time_val = _format_utc_timestamp(event.get("time"))
            if time_val:
                events.append(
                    {
                        "label": event.get("label", "Call Event"),
                        "time": time_val,
                        "icon": event.get("icon", "📞"),
                    }
                )
        elif isinstance(event, list) and len(event) >= 7:
            caller = event[1] if len(event) > 1 else "UNKNOWN"
            status = event[2] if len(event) > 2 else ""
            duration = event[5] if len(event) > 5 else "0"
            timestamp = event[6] if len(event) > 6 else ""
            time_val = _format_utc_timestamp(timestamp)
            if time_val:
                events.append(
                    {
                        "label": f"{caller} Call ({status}, {duration}s)",
                        "time": time_val,
                        "icon": "📞",
                    }
                )

    lifecycle_events = [
        ("Booking Allocated", row.get("allocated_at_utc"), "🎁"),
        ("DAX Moves to PAX", row.get("dax_moves_to_pax_utc"), "🚗"),
        ("DAX at PAX", row.get("dax_at_pax_utc"), "📍"),
        ("DAX with PAX", row.get("dax_with_pax_utc"), "👥"),
        ("Booking Completed", row.get("completed_time_utc"), "✅"),
        ("Booking Cancelled", row.get("cancel_time_utc"), "❌"),
    ]
    for label, raw_time, icon in lifecycle_events:
        time_val = _format_utc_timestamp(raw_time)
        if time_val:
            events.append({"label": label, "time": time_val, "icon": icon})

    return events


def _run_preview_translation_task(preview_id: str, user_id: str) -> None:
    db = SessionLocal()
    try:
        preview_repo = QualiSightPreviewRepository(db)
        preview, messages = preview_repo.get_preview(preview_id, user_id)
        if not preview or not messages:
            return

        untranslated = [msg for msg in messages if not msg.translated_message]
        if not untranslated:
            preview_repo.set_preview_translated(preview_id, user_id)
            return

        chunk_size = 50
        total_untranslated = len(untranslated)
        translated_so_far = 0
        logger.info(
            "Starting batch preview translation for %s: %d messages (chunk_size=%d)",
            preview_id,
            total_untranslated,
            chunk_size,
        )
        for start_idx in range(0, len(untranslated), chunk_size):
            chunk = untranslated[start_idx : start_idx + chunk_size]
            translated_texts = qualisight_translation_service.translate_batch(
                [msg.original_message for msg in chunk]
            )
            translated_by_index = {
                msg.message_index: (translated or msg.original_message)
                for msg, translated in zip(chunk, translated_texts, strict=False)
            }
            preview_repo.update_message_translations_batch(
                preview_id,
                user_id,
                translated_by_index,
            )
            translated_so_far += len(chunk)
            logger.info(
                "Preview %s translation progress: %d/%d translated",
                preview_id,
                translated_so_far,
                total_untranslated,
            )
        preview_repo.set_preview_translated(preview_id, user_id)
        logger.info(
            "Preview %s translation completed: %d/%d translated",
            preview_id,
            translated_so_far,
            total_untranslated,
        )
    except Exception as exc:
        logger.exception("Background translation failed for preview %s: %s", preview_id, exc)
    finally:
        db.close()


async def _execute_presto_query_via_hubble(
    query: str, session_id: str | None, max_rows: int = DEFAULT_MAX_RECORDS
) -> list[dict[str, Any]]:
    # Use Hubble MCP run_presto_query tool to match existing production-trusted path.
    # Note: Hubble MCP defaults to 1000 rows, so we explicitly pass max_rows to get more.
    if not session_id:
        raise HTTPException(status_code=401, detail="Missing auth session for Hubble query execution")
    if not app_config.mcp_hubble_url:
        raise HTTPException(status_code=503, detail="MCP Hubble URL not configured")

    hubble_token = await MCPAuthService.get_hubble_token(session_id)
    if not hubble_token:
        hubble_token = app_config.hubble_token or None
    if not hubble_token:
        raise HTTPException(status_code=401, detail="Unable to authenticate with Hubble service")

    normalized_hubble_url = app_config.mcp_hubble_url.strip().rstrip("/")
    if not normalized_hubble_url.endswith("/mcp"):
        normalized_hubble_url = f"{normalized_hubble_url}/mcp"

    server_config = {
        "url": f"{normalized_hubble_url}/",
        "transport": "streamable_http",
        "headers": {"Authorization": f"Bearer {hubble_token}"},
    }
    client = None
    try:
        client, tools = await MCPConnectionService.try_connect_to_mcp_server("hubble", server_config)
        if not client:
            raise HTTPException(status_code=503, detail="Unable to connect to Hubble MCP service")

        presto_tool = next(
            (tool for tool in tools if hasattr(tool, "name") and tool.name == "run_presto_query"),
            None,
        )
        if not presto_tool:
            raise HTTPException(status_code=503, detail="run_presto_query tool not available in Hubble")

        max_attempts = 3
        for attempt in range(1, max_attempts + 1):
            result = await asyncio.wait_for(
                presto_tool.ainvoke({"query": query, "max_rows": max_rows}), timeout=300.0
            )
            if isinstance(result, str) and result.startswith("Error executing query:"):
                upper_result = result.upper()
                is_retryable = (
                    "REMOTE_TASK_ERROR" in upper_result
                    or "INTERNAL_ERROR" in upper_result
                    or "TOO_MANY_REQUESTS_FAILED" in upper_result
                )
                if is_retryable and attempt < max_attempts:
                    await asyncio.sleep(attempt)
                    continue
                if is_retryable:
                    raise HTTPException(
                        status_code=503,
                        detail="Temporary Presto backend failure. Please retry shortly.",
                    )
                raise HTTPException(status_code=400, detail=result)
            break
        return _normalize_presto_result(result)
    except asyncio.TimeoutError as exc:
        raise HTTPException(status_code=504, detail="Presto query timed out") from exc
    finally:
        if client:
            await MCPConnectionService.close_mcp_clients([client])


async def _resolve_city_ids(
    city_filters: list[str],
    session_id: str | None,
) -> list[str]:
    if not city_filters:
        return []
    explicit_ids = [value for value in city_filters if str(value).isdigit()]
    names = [value for value in city_filters if not str(value).isdigit()]
    if not names:
        return explicit_ids

    lower_names = ", ".join([f"lower('{_escape_sql(name)}')" for name in names])
    city_query = f"""
    SELECT DISTINCT CAST(city_id AS VARCHAR) AS city_id
    FROM hive.ocd_adw.d_city
    WHERE lower(city_name) IN ({lower_names})
    """
    rows = await _execute_presto_query_via_hubble(city_query, session_id)
    resolved = [str(row.get("city_id")) for row in rows if row.get("city_id")]
    return list(dict.fromkeys(explicit_ids + resolved))


async def _build_combined_feedback_query(
    filters: QualiSightFilterRequest,
    feedback_sources: list[str],
    session_id: str | None,
) -> str:
    start = filters.start_date or datetime.now() - timedelta(days=6)
    end = filters.end_date or datetime.now()
    if not feedback_sources:
        raise HTTPException(status_code=400, detail="At least one feedback source must be selected")
    effective_sources = feedback_sources
    city_filter_values = filters.cities or filters.city or []
    city_ids = await _resolve_city_ids(city_filter_values, session_id)
    filter_payload = {
        "service_type": filters.service_type.value,
        "start_date": start.strftime("%Y-%m-%d"),
        "end_date": end.strftime("%Y-%m-%d"),
        "country_codes": filters.country_codes or [],
        "country": filters.country or [],
        "city": city_filter_values,
        "booking_codes": filters.booking_codes or [],
        "booking_code": filters.booking_code or [],
        "taxi_types": filters.taxi_types or [],
        "status_filters": filters.status_filters or [],
        "transport_product_filters": filters.transport_product_filters or [],
        "chat_severity": filters.chat_severity or [],
        "order_status": filters.order_status or [],
        "merchant_ids": filters.merchant_ids or [],
        "food_product_filters": filters.food_product_filters or [],
        "mart_product_filters": filters.mart_product_filters or [],
        "omni_product_filters": filters.omni_product_filters or [],
        "max_records": filters.max_records,
        "custom_sql_conditions": filters.custom_sql_conditions,
    }
    return build_combined_query(filters=filter_payload, feedback_sources=effective_sources, city_ids=city_ids)


def _merge_and_dedupe_query_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge rows from multiple source queries and combine by booking/order."""

    def _row_created_at_sort_key(value: dict[str, Any]) -> datetime:
        parsed = _coerce_row_datetime(value.get("created_at") or value.get("created_at_local"))
        return parsed or datetime.min

    # Process newest first so merged rows inherit most recent metadata by default.
    sorted_rows = sorted(rows, key=_row_created_at_sort_key, reverse=True)

    merged: list[dict[str, Any]] = []
    merged_by_key: dict[str, dict[str, Any]] = {}

    for row in sorted_rows:
        message = str(row.get("message") or "").strip()
        if not message:
            continue

        booking_code = str(row.get("booking_code") or "").strip()
        order_id = str(row.get("order_id") or "").strip()
        group_id = booking_code or order_id
        if group_id:
            group_key = f"booking::{group_id}"
        else:
            # No stable transaction key - keep this row independent.
            source_marker = str(
                row.get("feedback_sources_present")
                or row.get("feedback_source")
                or "UNKNOWN"
            ).strip()
            group_key = (
                f"isolated::{source_marker}::{message}::"
                f"{str(row.get('created_at') or row.get('created_at_local') or '').strip()}"
            )

        existing = merged_by_key.get(group_key)

        source_marker = str(
            row.get("feedback_sources_present")
            or row.get("feedback_source")
            or "UNKNOWN"
        ).strip()
        source_tokens = [token.strip() for token in source_marker.split(",") if token.strip()]

        if existing is None:
            new_row = dict(row)
            new_row["_messages"] = [message]
            new_row["_message_set"] = {message}
            new_row["_sources"] = set(source_tokens or ["UNKNOWN"])
            new_row["_latest_created_at"] = _row_created_at_sort_key(row)
            merged_by_key[group_key] = new_row
            merged.append(new_row)
            continue

        if message not in existing["_message_set"]:
            existing["_message_set"].add(message)
            existing["_messages"].append(message)

        for token in source_tokens:
            existing["_sources"].add(token)

        row_created_at = _row_created_at_sort_key(row)
        if row_created_at > existing["_latest_created_at"]:
            existing["_latest_created_at"] = row_created_at
            # Keep latest metadata values while preserving merged message/source lists.
            for key, value in row.items():
                if key in ("message", "feedback_sources_present", "feedback_source"):
                    continue
                if value not in (None, ""):
                    existing[key] = value

    finalized_rows: list[dict[str, Any]] = []
    for row in merged:
        messages = row.pop("_messages", [])
        row.pop("_message_set", None)
        sources = row.pop("_sources", set())
        row.pop("_latest_created_at", None)

        row["message"] = "\n\n".join(messages)
        row["feedback_sources_present"] = ", ".join(sorted(sources)) if sources else "UNKNOWN"
        finalized_rows.append(row)

    finalized_rows.sort(key=_row_created_at_sort_key, reverse=True)
    return finalized_rows


@router.post("/get-data", response_model=DataPreviewResponse)
async def get_data_preview(
    http_request: Request,
    request: QualiSightPreviewRequest,
    session_id: str | None = Header(None, alias="x-session-id"),
    db: Session = Depends(get_session),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
):
    """
    Build and persist a preview dataset.

    For migration compatibility, this endpoint expects records in request payload.
    """
    if user_info is None:
        raise HTTPException(status_code=401, detail="Unauthorized")
    username, _groups = user_info

    if not request.feedback_sources:
        raise HTTPException(status_code=400, detail="At least one feedback source must be selected")
    effective_feedback_sources = request.feedback_sources
    try:
        records: list[QualiSightBookingRecord]
        if request.records:
            records = _to_domain_records(request.records)
        else:
            effective_session_id = _extract_session_id(http_request, session_id)
            source_query: str
            query_rows: list[dict[str, Any]]

            if request.source_query:
                source_query = request.source_query
                query_rows = await _execute_presto_query_via_hubble(source_query, effective_session_id)
            elif len(effective_feedback_sources) > 1:
                rows_by_source: list[dict[str, Any]] = []
                source_queries: dict[str, str] = {}
                for source in effective_feedback_sources:
                    single_source_query = await _build_combined_feedback_query(
                        request.filters,
                        [source],
                        effective_session_id,
                    )
                    source_rows = await _execute_presto_query_via_hubble(
                        single_source_query,
                        effective_session_id,
                    )
                    source_queries[source] = single_source_query
                    rows_by_source.extend(source_rows)

                source_query = json.dumps(source_queries)
                query_rows = _merge_and_dedupe_query_rows(rows_by_source)
            else:
                source_query = await _build_combined_feedback_query(
                    request.filters,
                    effective_feedback_sources,
                    effective_session_id,
                )
                query_rows = await _execute_presto_query_via_hubble(source_query, effective_session_id)

            if not query_rows:
                diag_filters = request.filters.model_dump()
                logger.warning(
                    f"[QualiSight Debug] No data found. Filters: service_type={diag_filters.get('service_type')}, "
                    f"country={diag_filters.get('country') or diag_filters.get('country_codes')}, "
                    f"dates={diag_filters.get('start_date')} to {diag_filters.get('end_date')}, "
                    f"transport_product_filters={diag_filters.get('transport_product_filters')}, "
                    f"sources={effective_feedback_sources}"
                )
                raise HTTPException(
                    status_code=400,
                    detail="No data found for selected filters and feedback sources"
                )
            # Map country_id back to country code for filtering compatibility
            country_id_to_code = {"1": "MY", "2": "PH", "3": "TH", "4": "SG", "5": "VN", "6": "ID", "9": "MM", "10": "KH"}
            records = [
                QualiSightBookingRecord(
                    booking_code=str(row.get("booking_code") or ""),
                    feedback_text=str(row.get("message") or ""),
                    country_code=country_id_to_code.get(str(row.get("country_id")), str(row.get("country_id") or row.get("country_code") or "")) or None,
                    city=str(row.get("city_name") or row.get("city_id") or row.get("city") or "") or None,
                    feedback_source=str(
                        row.get("feedback_sources_present")
                        or row.get("feedback_source")
                        or "UNKNOWN"
                    ),
                    created_at=_coerce_row_datetime(
                        row.get("created_at")
                        or row.get("created_at_local")
                        or row.get("timestamp")
                        or row.get("event_time")
                        or row.get("time")
                    ),
                    metadata={
                        "source_query": source_query,
                    },
                )
                for row in query_rows
                if row.get("message")
            ]

        if not records:
            raise HTTPException(status_code=400, detail="No records available for preview generation")

        filter_obj = _to_domain_filters(request.filters)
        service = QualiSightAnalysisService()
        filtered = service.apply_filters(records, filter_obj)

        sampled = filtered
        is_sampled = False
        if len(filtered) > MAX_PREVIEW_MESSAGES:
            sampled = random.sample(filtered, k=MAX_PREVIEW_MESSAGES)
            is_sampled = True

        preview_id = str(uuid.uuid4())
        expires_at = datetime.now(timezone.utc) + timedelta(hours=24)
        messages_payload = [
            {
                "message_index": idx + 1,
                "original_message": rec.feedback_text,
                "translated_message": None,
                "booking_code": rec.booking_code,
                "feedback_source": rec.feedback_source or "UNKNOWN",
                "created_at": rec.created_at.isoformat() if rec.created_at else None,
                "merchant_id": rec.metadata.get("merchant_id"),
                "sessionid": rec.metadata.get("sessionid"),
            }
            for idx, rec in enumerate(sampled)
        ]

        preview_repo = QualiSightPreviewRepository(db)
        preview = preview_repo.create_preview(
            preview_id=preview_id,
            user_id=username,
            filters=request.filters.model_dump(mode="json"),
            feedback_sources=effective_feedback_sources,
            messages=messages_payload,
            expires_at=expires_at,
            total_messages_found=len(filtered),
            sampled_messages_count=len(sampled),
            is_sampled=is_sampled,
        )

        _entity, messages = preview_repo.get_preview(preview_id, username)
        response = DataPreviewResponse(
            preview_id=preview.preview_id,
            filters_used=preview.filters,
            feedback_sources=preview.feedback_sources or [],
            total_messages_found=preview.total_messages_found,
            sampled_messages_count=preview.sampled_messages_count,
            is_sampled=preview.is_sampled,
            sample_data=_preview_messages_to_response(messages),
            is_translated=preview.is_translated,
            created_at=preview.created_at,
            expires_at=preview.expires_at,
        )
        logger.info(
            "QualiSight /get-data success: user=%s preview_id=%s total=%d sampled=%d",
            username,
            response.preview_id,
            response.total_messages_found,
            response.sampled_messages_count,
        )
        return response
    except HTTPException as exc:
        logger.warning(
            "QualiSight /get-data failed: user=%s status=%d detail=%s",
            username,
            exc.status_code,
            exc.detail,
        )
        raise
    except Exception as exc:
        logger.exception(
            "QualiSight /get-data failed: user=%s error=%s",
            username,
            exc,
        )
        raise


@router.get("/get-data/{preview_id}", response_model=DataPreviewResponse)
async def get_saved_data_preview(
    preview_id: str,
    db: Session = Depends(get_session),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
):
    if user_info is None:
        raise HTTPException(status_code=401, detail="Unauthorized")
    username, _groups = user_info

    preview_repo = QualiSightPreviewRepository(db)
    preview, messages = preview_repo.get_preview(preview_id, username)
    if not preview:
        raise HTTPException(status_code=404, detail="Data preview not found")

    return DataPreviewResponse(
        preview_id=preview.preview_id,
        filters_used=preview.filters,
        feedback_sources=preview.feedback_sources or [],
        total_messages_found=preview.total_messages_found,
        sampled_messages_count=preview.sampled_messages_count,
        is_sampled=preview.is_sampled,
        sample_data=_preview_messages_to_response(messages),
        is_translated=preview.is_translated,
        created_at=preview.created_at,
        expires_at=preview.expires_at,
    )


@router.post("/translate-data/{preview_id}", response_model=TranslationStatus)
async def translate_preview_data(
    preview_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_session),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
):
    """Translate all preview messages in the background."""
    if user_info is None:
        raise HTTPException(status_code=401, detail="Unauthorized")
    username, _groups = user_info

    preview_repo = QualiSightPreviewRepository(db)
    preview, messages = preview_repo.get_preview(preview_id, username)
    if not preview:
        raise HTTPException(status_code=404, detail="Data preview not found")

    translated_count = sum(1 for msg in messages if msg.translated_message)
    total_count = len(messages)
    if preview.is_translated or (total_count > 0 and translated_count == total_count):
        if not preview.is_translated:
            preview_repo.set_preview_translated(preview_id, username)
        return TranslationStatus(
            preview_id=preview_id,
            is_complete=True,
            progress_percentage=100.0,
            translated_count=translated_count,
            total_count=total_count,
            error_message=None,
        )

    if total_count == 0:
        preview_repo.set_preview_translated(preview_id, username)
        return TranslationStatus(
            preview_id=preview_id,
            is_complete=True,
            progress_percentage=100.0,
            translated_count=0,
            total_count=0,
            error_message=None,
        )

    background_tasks.add_task(_run_preview_translation_task, preview_id, username)
    progress = (translated_count / total_count * 100.0) if total_count else 0.0

    return TranslationStatus(
        preview_id=preview_id,
        is_complete=False,
        progress_percentage=progress,
        translated_count=translated_count,
        total_count=total_count,
        error_message=None,
    )


@router.get("/translate-data/{preview_id}/status", response_model=TranslationStatus)
async def get_translation_status(
    preview_id: str,
    db: Session = Depends(get_session),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
):
    if user_info is None:
        raise HTTPException(status_code=401, detail="Unauthorized")
    username, _groups = user_info

    preview_repo = QualiSightPreviewRepository(db)
    preview, messages = preview_repo.get_preview(preview_id, username)
    if not preview:
        raise HTTPException(status_code=404, detail="Data preview not found")

    translated_count = sum(1 for msg in messages if msg.translated_message)
    total_count = len(messages)
    progress = (translated_count / total_count * 100.0) if total_count else 0.0

    return TranslationStatus(
        preview_id=preview_id,
        is_complete=preview.is_translated,
        progress_percentage=progress,
        translated_count=translated_count,
        total_count=total_count,
        error_message=None,
    )


@router.post("/translate-message/{preview_id}/{message_index}")
async def translate_individual_message(
    preview_id: str,
    message_index: int,
    db: Session = Depends(get_session),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
):
    if user_info is None:
        raise HTTPException(status_code=401, detail="Unauthorized")
    username, _groups = user_info

    preview_repo = QualiSightPreviewRepository(db)
    _preview, messages = preview_repo.get_preview(preview_id, username)
    target = next((msg for msg in messages if msg.message_index == message_index), None)
    if not target:
        raise HTTPException(status_code=404, detail="Message not found")

    if target.translated_message:
        translated = target.translated_message
        already_translated = True
    else:
        translated = qualisight_translation_service.translate_single(target.original_message)
        preview_repo.update_message_translation(preview_id, username, message_index, translated)
        already_translated = False

        # Mark preview translated once all messages are translated.
        _preview, refreshed_messages = preview_repo.get_preview(preview_id, username)
        if refreshed_messages and all(msg.translated_message for msg in refreshed_messages):
            preview_repo.set_preview_translated(preview_id, username)

    return {
        "message_index": message_index,
        "original_message": target.original_message,
        "translated_message": translated,
        "already_translated": already_translated,
    }


@router.post("/translate-messages-batch")
async def translate_messages_batch(request: dict[str, Any]):
    messages = request.get("messages") or []
    if not messages:
        raise HTTPException(status_code=400, detail="No messages provided")
    translated_messages = qualisight_translation_service.translate_batch(
        [str(message or "") for message in messages]
    )
    return {
        "translated_messages": translated_messages,
        "count": len(translated_messages),
    }


def _run_analysis_from_preview_task(
    analysis_id: str,
    preview_id: str,
    username: str,
    name: str,
    description: str | None,
    method: AnalysisMethod,
    max_topics: int | None = None,
    clustering_granularity: str | None = None,
    custom_focus_prompt: str | None = None,
) -> None:
    db = SessionLocal()
    try:
        repository = QualiSightRepository(db)
        preview_repo = QualiSightPreviewRepository(db)

        repository.update_analysis_processing_state(
            analysis_id=analysis_id,
            user_id=username,
            status="EXTRACTING_DATA",
            analysis_method=method.value,
            progress_percentage=10.0,
        )

        preview, preview_messages = preview_repo.get_preview(preview_id, username)
        if not preview:
            repository.update_analysis_processing_state(
                analysis_id=analysis_id,
                user_id=username,
                status="FAILED",
                analysis_method=method.value,
                error_message="Data preview not found or expired",
            )
            return

        # Auto-translate any messages that were not pre-translated by the user.
        # This ensures all text fed to the embedding model is in English,
        # which produces semantically coherent cross-language clusters.
        untranslated = [
            (msg.message_index, msg.original_message)
            for msg in preview_messages
            if not msg.translated_message
        ]
        if untranslated and method == AnalysisMethod.CLUSTERING:
            repository.update_analysis_processing_state(
                analysis_id=analysis_id,
                user_id=username,
                status="TRANSLATING",
                analysis_method=method.value,
                progress_percentage=20.0,
            )
            indices, texts = zip(*untranslated)
            try:
                auto_translated = qualisight_translation_service.translate_batch(list(texts))
                translated_by_index = {
                    idx: auto_translated[i]
                    for i, idx in enumerate(indices)
                    if auto_translated[i]
                }
                # Persist lazily so future re-runs skip translation
                preview_repo.update_message_translations_batch(
                    preview_id=preview_id,
                    user_id=username,
                    translated_by_index=translated_by_index,
                )
            except Exception:
                translated_by_index = {}

            # Refresh messages to pick up newly persisted translations
            _, preview_messages = preview_repo.get_preview(preview_id, username)

        records: list[QualiSightBookingRecord] = []
        for msg in preview_messages:
            text = msg.translated_message or msg.original_message
            records.append(
                QualiSightBookingRecord(
                    booking_code=msg.booking_code or "",
                    feedback_text=text,
                    feedback_source=msg.feedback_source,
                    created_at=None,
                    metadata={
                        "created_at": msg.created_at_original,
                        "merchant_id": msg.merchant_id,
                        "sessionid": msg.sessionid,
                        "original_message": msg.original_message,
                    },
                )
            )

        if not records:
            repository.update_analysis_processing_state(
                analysis_id=analysis_id,
                user_id=username,
                status="FAILED",
                analysis_method=method.value,
                error_message="No messages found in preview",
            )
            return

        if method == AnalysisMethod.CLUSTERING:
            repository.update_analysis_processing_state(
                analysis_id=analysis_id,
                user_id=username,
                status="GENERATING_EMBEDDINGS",
                analysis_method=method.value,
                progress_percentage=45.0,
            )
            clustering_kwargs: dict = {}
            if clustering_granularity:
                clustering_kwargs["granularity"] = clustering_granularity
            output = get_ml_clustering_service().run(records, **clustering_kwargs)
        else:
            repository.update_analysis_processing_state(
                analysis_id=analysis_id,
                user_id=username,
                status="THEMATIC_ANALYZING",
                analysis_method=method.value,
                progress_percentage=45.0,
            )
            analysis_input = QualiSightAnalysisInput(
                name=name,
                description=description,
                filters=_to_booking_filter_from_preview_filters(preview.filters),
                records=records,
                analysis_types=[
                    AnalysisType.THEME_FREQUENCY,
                    AnalysisType.SOURCE_BREAKDOWN,
                ],
                max_topics=max_topics,
                custom_focus_prompt=custom_focus_prompt,
            )
            output = QualiSightAnalysisService().run(analysis_input)

        repository.finalize_analysis_results(
            analysis_id=analysis_id,
            user_id=username,
            analysis_types=output["analysis_types"],
            input_records_count=output["input_records_count"],
            filtered_records_count=output["filtered_records_count"],
            results=output["results"],
            analysis_method=method.value,
        )
    except Exception as exc:
        logger.exception("Async QualiSight analysis failed")
        repository = QualiSightRepository(db)
        repository.update_analysis_processing_state(
            analysis_id=analysis_id,
            user_id=username,
            status="FAILED",
            analysis_method=method.value,
            error_message=str(exc),
        )
    finally:
        db.close()


@router.post("/analyze/{preview_id}", response_model=QualiSightAnalysisResponse)
async def analyze_from_preview(
    preview_id: str,
    analysis_request: AnalysisFromPreviewRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_session),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
):
    """Start async analysis on a persisted preview dataset."""
    if user_info is None:
        raise HTTPException(status_code=401, detail="Unauthorized")
    username, _groups = user_info

    preview_repo = QualiSightPreviewRepository(db)
    preview, preview_messages = preview_repo.get_preview(preview_id, username)
    if not preview:
        raise HTTPException(status_code=404, detail="Data preview not found")
    repository = QualiSightRepository(db)
    analysis_id = str(uuid.uuid4())
    entity = repository.create_analysis(
        analysis_id=analysis_id,
        user_id=username,
        name=analysis_request.name,
        description=analysis_request.description,
        filters=preview.filters,
        analysis_types=[],
        input_records_count=len(preview_messages),
        filtered_records_count=0,
        results={
            "_execution": {
                "status": "PENDING",
                "analysis_method": analysis_request.analysis_method.value,
                "error_message": None,
                "progress_percentage": 0.0,
            }
        },
    )
    background_tasks.add_task(
        _run_analysis_from_preview_task,
        analysis_id,
        preview_id,
        username,
        analysis_request.name,
        analysis_request.description,
        analysis_request.analysis_method,
        analysis_request.max_topics,
        analysis_request.clustering_granularity,
        analysis_request.custom_focus_prompt,
    )
    return _to_response(entity)


@router.post("/analyses", response_model=QualiSightAnalysisResponse)
async def create_analysis(
    request: CreateQualiSightAnalysisRequest,
    db: Session = Depends(get_session),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
):
    """Create and persist a QualiSight qualitative analysis."""
    if user_info is None:
        raise HTTPException(status_code=401, detail="Unauthorized")

    username, _groups = user_info
    service = QualiSightAnalysisService()
    repository = QualiSightRepository(db)

    analysis_input = QualiSightAnalysisInput(
        name=request.name,
        description=request.description,
        filters=_to_domain_filters(request.filters),
        records=_to_domain_records(request.records),
        analysis_types=request.analysis_types,
    )
    if request.analysis_method == AnalysisMethod.CLUSTERING:
        try:
            output = get_ml_clustering_service().run(analysis_input.records)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
    else:
        output = service.run(analysis_input)
    analysis_id = str(uuid.uuid4())
    results_payload = dict(output["results"])
    results_payload["_execution"] = {
        "status": "COMPLETED",
        "analysis_method": request.analysis_method.value,
        "error_message": None,
    }

    entity = repository.create_analysis(
        analysis_id=analysis_id,
        user_id=username,
        name=request.name,
        description=request.description,
        filters=request.filters.model_dump(mode="json"),
        analysis_types=output["analysis_types"],
        input_records_count=output["input_records_count"],
        filtered_records_count=output["filtered_records_count"],
        results=results_payload,
    )
    return _to_response(entity)


@router.get("/analyses", response_model=list[QualiSightAnalysisResponse])
async def list_analyses(
    limit: int = 50,
    method: str | None = None,
    db: Session = Depends(get_session),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
):
    """List analyses created by the authenticated user, with optional status/method filters."""
    if user_info is None:
        raise HTTPException(status_code=401, detail="Unauthorized")

    username, _groups = user_info
    repository = QualiSightRepository(db)
    entities = repository.list_analyses(
        user_id=username,
        limit=limit,
        method=method,
    )
    favorite_ids = repository.get_favorite_analysis_ids(username)
    return [
        _to_response(
            entity,
            viewer_user_id=username,
            viewer_favorite_ids=favorite_ids,
        )
        for entity in entities
    ]


@router.get("/analyses/explore", response_model=list[QualiSightAnalysisResponse])
async def list_explore_analyses(
    limit: int = 100,
    method: str | None = None,
    scope: str = "all",
    db: Session = Depends(get_session),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
):
    """Explore analyses: all (public+mine), mine, or favorites (including others' public)."""
    if user_info is None:
        raise HTTPException(status_code=401, detail="Unauthorized")

    username, _groups = user_info
    repository = QualiSightRepository(db)
    entities = repository.list_explore_analyses(
        viewer_user_id=username,
        limit=limit,
        method=method,
        scope=scope,
    )
    favorite_ids = repository.get_favorite_analysis_ids(username)
    return [
        _to_response(
            entity,
            viewer_user_id=username,
            viewer_favorite_ids=favorite_ids,
        )
        for entity in entities
    ]


@router.get("/analyses/{analysis_id}", response_model=QualiSightAnalysisResponse)
async def get_analysis(
    analysis_id: str,
    db: Session = Depends(get_session),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
):
    """Get a specific QualiSight analysis for the authenticated user."""
    if user_info is None:
        raise HTTPException(status_code=401, detail="Unauthorized")

    username, _groups = user_info
    repository = QualiSightRepository(db)
    entity = repository.get_analysis_for_viewer(
        analysis_id=analysis_id,
        viewer_user_id=username,
        allow_public=True,
    )
    if not entity:
        raise HTTPException(status_code=404, detail="Analysis not found")
    favorite_ids = repository.get_favorite_analysis_ids(username)
    return _to_response(
        entity,
        viewer_user_id=username,
        viewer_favorite_ids=favorite_ids,
    )


@router.post("/analyses/{analysis_id}/save", response_model=SaveAnalysisResponse)
async def save_analysis(
    analysis_id: str,
    request: SaveAnalysisRequest,
    db: Session = Depends(get_session),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
):
    if user_info is None:
        raise HTTPException(status_code=401, detail="Unauthorized")
    username, _groups = user_info

    repository = QualiSightRepository(db)
    entity = repository.update_analysis_metadata(
        analysis_id=analysis_id,
        user_id=username,
        name=request.name,
        description=request.description,
        tags=request.tags,
        is_favorite=request.is_favorite,
        is_public=request.is_public,
    )
    if not entity:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return SaveAnalysisResponse(
        analysis_id=analysis_id,
        name=entity.name,
        saved=True,
        message="Analysis saved successfully",
    )


@router.post("/analyses/{analysis_id}/favorite")
async def toggle_analysis_favorite(
    analysis_id: str,
    request: FavoriteToggleRequest,
    db: Session = Depends(get_session),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
):
    """Set per-user favorite status for an analysis the viewer can access."""
    if user_info is None:
        raise HTTPException(status_code=401, detail="Unauthorized")
    username, _groups = user_info

    repository = QualiSightRepository(db)
    entity = repository.get_analysis_for_viewer(
        analysis_id=analysis_id,
        viewer_user_id=username,
        allow_public=True,
    )
    if not entity:
        raise HTTPException(status_code=404, detail="Analysis not found")

    repository.set_analysis_favorite(
        analysis_id=analysis_id,
        user_id=username,
        is_favorite=request.is_favorite,
    )

    # Keep backward compatibility for owner-specific metadata favorites.
    if entity.user_id == username:
        repository.update_analysis_metadata(
            analysis_id=analysis_id,
            user_id=username,
            is_favorite=request.is_favorite,
        )

    return {
        "analysis_id": analysis_id,
        "is_favorite": request.is_favorite,
        "message": "Favorite updated successfully",
    }


@router.get("/analyses/{analysis_id}/clusters")
async def get_analysis_clusters(
    analysis_id: str,
    db: Session = Depends(get_session),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
):
    if user_info is None:
        raise HTTPException(status_code=401, detail="Unauthorized")
    username, _groups = user_info
    repository = QualiSightRepository(db)
    entity = repository.get_analysis_for_viewer(
        analysis_id=analysis_id,
        viewer_user_id=username,
        allow_public=True,
    )
    if not entity:
        raise HTTPException(status_code=404, detail="Analysis not found")
    execution = _execution_metadata(entity.results or {})
    if execution.get("status") not in (None, "COMPLETED"):
        raise HTTPException(status_code=409, detail="Analysis is still processing")

    results_payload = entity.results or {}
    raw_clusters = (
        (results_payload.get("clustering") or {}).get("clusters", [])
        if isinstance(results_payload, dict)
        else []
    )

    clusters: list[dict[str, Any]] = []
    if isinstance(raw_clusters, list) and raw_clusters:
        for idx, item in enumerate(raw_clusters):
            if not isinstance(item, dict):
                continue

            raw_messages = (
                item.get("representative_messages")
                or item.get("sample_messages")
                or []
            )
            sample_messages: list[dict[str, Any]] = []
            if isinstance(raw_messages, list):
                for msg in raw_messages:
                    if isinstance(msg, str):
                        text = msg.strip()
                        if text:
                            sample_messages.append({"message": text})
                        continue
                    if not isinstance(msg, dict):
                        continue

                    text = (
                        msg.get("message")
                        or msg.get("text")
                        or msg.get("feedback_text")
                        or ""
                    )
                    text = str(text).strip()
                    if not text:
                        continue
                    sample_messages.append(
                        {
                            "message": text,
                            "translated_message": msg.get("translated_message"),
                            "booking_code": msg.get("booking_code"),
                            "feedback_source": msg.get("feedback_source"),
                            "country": msg.get("country"),
                            "city": msg.get("city"),
                            "created_at": msg.get("created_at"),
                        }
                    )

            raw_cluster_id = item.get("cluster_id", idx)
            try:
                cluster_id = int(raw_cluster_id)
            except (TypeError, ValueError):
                cluster_id = idx

            raw_size = item.get("size", 0)
            try:
                size = int(raw_size)
            except (TypeError, ValueError):
                size = 0

            clusters.append(
                {
                    "cluster_id": cluster_id,
                    "label": str(item.get("label") or item.get("theme") or "unknown"),
                    "size": size,
                    "insight": str(item.get("insight") or "").strip() or None,
                    "description": str(item.get("description") or item.get("insight") or "").strip() or None,
                    "top_tokens": [
                        str(token).strip()
                        for token in (item.get("top_tokens") or item.get("keywords") or [])
                        if str(token).strip()
                    ],
                    "representative_messages": sample_messages,
                    "sample_messages": sample_messages,
                }
            )

    # Fallback for legacy payloads that only have theme_frequency.
    if not clusters:
        themes = (
            (results_payload.get("theme_frequency") or {}).get("top_themes", [])
            if isinstance(results_payload, dict)
            else []
        )
        clusters = [
            {
                "cluster_id": idx,
                "label": item.get("theme", "unknown"),
                "size": item.get("count", 0),
                "insight": None,
                "description": None,
                "top_tokens": [],
                "representative_messages": [],
                "sample_messages": [],
            }
            for idx, item in enumerate(themes)
            if isinstance(item, dict)
        ]
    return {
        "analysis_id": analysis_id,
        "total_messages": entity.filtered_records_count,
        "total_clusters": len(clusters),
        "clusters": clusters,
    }


@router.get("/analyses/{analysis_id}/visualization/data")
async def get_analysis_visualization_data(
    analysis_id: str,
    db: Session = Depends(get_session),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
):
    """Return UMAP 2D coordinates and cluster labels for interactive scatter visualization."""
    if user_info is None:
        raise HTTPException(status_code=401, detail="Unauthorized")
    username, _groups = user_info
    repository = QualiSightRepository(db)
    entity = repository.get_analysis_for_viewer(
        analysis_id=analysis_id,
        viewer_user_id=username,
        allow_public=True,
    )
    if not entity:
        raise HTTPException(status_code=404, detail="Analysis not found")
    execution = _execution_metadata(entity.results or {})
    if execution.get("status") not in (None, "COMPLETED"):
        raise HTTPException(status_code=409, detail="Analysis is still processing")
    if execution.get("analysis_method") != "CLUSTERING":
        raise HTTPException(
            status_code=400,
            detail="Visualization is only available for clustering analyses",
        )

    results_payload = entity.results or {}
    viz = results_payload.get("_visualization") or {}
    umap_embeddings = viz.get("umap_embeddings")
    cluster_labels = viz.get("cluster_labels")
    cluster_labels_text = viz.get("cluster_labels_text")
    visualization_messages = viz.get("visualization_messages")

    if not umap_embeddings or not cluster_labels or not cluster_labels_text:
        raise HTTPException(
            status_code=404,
            detail="Visualization data not available for this analysis. It may have been run before this feature was added.",
        )

    # Build points for frontend (x, y, cluster_id, label, message preview)
    points = []
    n = min(len(umap_embeddings), len(cluster_labels))
    for i in range(n):
        if len(umap_embeddings[i]) < 2:
            continue
        cid = int(cluster_labels[i])
        label = (
            "Uncategorized"
            if cid < 0
            else (cluster_labels_text[cid] if cluster_labels_text and 0 <= cid < len(cluster_labels_text) else f"Cluster {cid}")
        )
        msg_data = visualization_messages[i] if visualization_messages and i < len(visualization_messages) else {}
        points.append({
            "x": float(umap_embeddings[i][0]),
            "y": float(umap_embeddings[i][1]),
            "cluster_id": cid,
            "label": label,
            "message": (msg_data.get("message") or "")[:200],
            "booking_code": msg_data.get("booking_code") or "",
            "feedback_source": msg_data.get("feedback_source") or "",
        })

    return {
        "analysis_id": analysis_id,
        "points": points,
        "cluster_labels_text": cluster_labels_text or [],
    }


@router.get("/analyses/{analysis_id}/topics")
async def get_analysis_topics(
    analysis_id: str,
    db: Session = Depends(get_session),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
):
    if user_info is None:
        raise HTTPException(status_code=401, detail="Unauthorized")
    username, _groups = user_info
    repository = QualiSightRepository(db)
    entity = repository.get_analysis_for_viewer(
        analysis_id=analysis_id,
        viewer_user_id=username,
        allow_public=True,
    )
    if not entity:
        raise HTTPException(status_code=404, detail="Analysis not found")
    execution = _execution_metadata(entity.results or {})
    if execution.get("status") not in (None, "COMPLETED"):
        raise HTTPException(status_code=409, detail="Analysis is still processing")

    results_payload = entity.results or {}

    # Preferred: explicit topic payload (if upstream starts storing rich topics).
    raw_topics = (
        results_payload.get("topics", {}).get("topics", [])
        if isinstance(results_payload, dict)
        else []
    )
    topics: list[dict[str, Any]] = []
    if isinstance(raw_topics, list) and raw_topics:
        for idx, item in enumerate(raw_topics):
            if not isinstance(item, dict):
                continue
            raw_messages = item.get("sample_messages") or []
            sample_messages: list[dict[str, Any]] = []
            if isinstance(raw_messages, list):
                for msg in raw_messages:
                    if isinstance(msg, str):
                        text = msg.strip()
                        if text:
                            sample_messages.append({"message": text})
                        continue
                    if not isinstance(msg, dict):
                        continue
                    text = (
                        msg.get("message")
                        or msg.get("text")
                        or msg.get("feedback_text")
                        or ""
                    )
                    text = str(text).strip()
                    if not text:
                        continue
                    sample_messages.append(
                        {
                            "message": text,
                            "translated_message": msg.get("translated_message"),
                            "booking_code": msg.get("booking_code"),
                            "feedback_source": msg.get("feedback_source"),
                            "country": msg.get("country"),
                            "city": msg.get("city"),
                            "created_at": msg.get("created_at"),
                        }
                    )

            topics.append(
                {
                    "topic_id": idx,
                    "title": str(item.get("title") or item.get("theme") or "unknown"),
                    "summary": str(item.get("summary") or ""),
                    "sample_messages": sample_messages,
                    "message_count_estimate": int(item.get("message_count_estimate") or item.get("count") or 0),
                }
            )

    # Fallback: derive topics from clustering payload when available.
    if not topics:
        raw_clusters = (
            (results_payload.get("clustering") or {}).get("clusters", [])
            if isinstance(results_payload, dict)
            else []
        )
        if isinstance(raw_clusters, list) and raw_clusters:
            for idx, item in enumerate(raw_clusters):
                if not isinstance(item, dict):
                    continue
                raw_messages = (
                    item.get("sample_messages")
                    or item.get("representative_messages")
                    or []
                )
                sample_messages: list[dict[str, Any]] = []
                if isinstance(raw_messages, list):
                    for msg in raw_messages:
                        if isinstance(msg, str):
                            text = msg.strip()
                            if text:
                                sample_messages.append({"message": text})
                            continue
                        if not isinstance(msg, dict):
                            continue
                        text = (
                            msg.get("message")
                            or msg.get("text")
                            or msg.get("feedback_text")
                            or ""
                        )
                        text = str(text).strip()
                        if not text:
                            continue
                        sample_messages.append(
                            {
                                "message": text,
                                "translated_message": msg.get("translated_message"),
                                "booking_code": msg.get("booking_code"),
                                "feedback_source": msg.get("feedback_source"),
                                "country": msg.get("country"),
                                "city": msg.get("city"),
                                "created_at": msg.get("created_at"),
                            }
                        )

                topics.append(
                    {
                        "topic_id": idx,
                        "title": str(item.get("label") or item.get("theme") or "unknown"),
                        "summary": str(item.get("insight") or ""),
                        "sample_messages": sample_messages,
                        "message_count_estimate": int(item.get("size") or item.get("count") or 0),
                    }
                )

    # Last fallback: legacy theme frequency only.
    if not topics:
        themes = (
            (results_payload.get("theme_frequency") or {}).get("top_themes", [])
            if isinstance(results_payload, dict)
            else []
        )
        topics = [
            {
                "topic_id": idx,
                "title": item.get("theme", "unknown"),
                "summary": f"Theme '{item.get('theme', 'unknown')}' appears {item.get('count', 0)} times.",
                "sample_messages": [],
                "message_count_estimate": item.get("count", 0),
            }
            for idx, item in enumerate(themes)
            if isinstance(item, dict)
        ]
    return {
        "analysis_id": analysis_id,
        "total_messages": entity.filtered_records_count,
        "total_topics": len(topics),
        "topics": topics,
    }


@router.get("/analyses/{analysis_id}/export")
async def export_analysis_data(
    analysis_id: str,
    db: Session = Depends(get_session),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
):
    if user_info is None:
        raise HTTPException(status_code=401, detail="Unauthorized")
    username, _groups = user_info
    repository = QualiSightRepository(db)
    entity = repository.get_analysis_for_viewer(
        analysis_id=analysis_id,
        viewer_user_id=username,
        allow_public=True,
    )
    if not entity:
        raise HTTPException(status_code=404, detail="Analysis not found")
    execution = _execution_metadata(entity.results or {})
    if execution.get("status") not in (None, "COMPLETED"):
        raise HTTPException(status_code=409, detail="Analysis is still processing")

    csv_content = _build_rich_export_csv(entity)
    filename = f"qualisight_{analysis_id}_export.csv"
    return StreamingResponse(
        io.BytesIO(csv_content.encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/api/filter-options")
async def get_filter_options():
    return {
        "service_types": [
            {"id": ServiceType.TRANSPORT.value, "name": "Transport"},
            {"id": ServiceType.FOOD.value, "name": "Food"},
            {"id": ServiceType.MART_ECOMMERCE.value, "name": "Mart/eCommerce"},
            {"id": ServiceType.OMNI_COMMERCE.value, "name": "OmniCommerce"},
        ],
        "analysis_methods": [
            {"id": AnalysisMethod.CLUSTERING.value, "name": "Clustering"},
            {"id": AnalysisMethod.THEMATIC.value, "name": "Thematic"},
        ],
        "feedback_sources": [
            {"id": "CHAT", "name": "Chat"},
            {"id": "PAX_FEEDBACK", "name": "Pax Feedback"},
            {"id": "DAX_FEEDBACK", "name": "Dax Feedback"},
            {"id": "SUPPORT_TICKETS", "name": "Support Tickets"},
            {"id": "FOOD_CHAT", "name": "Food Chat"},
            {"id": "PAX_FEEDBACK_FOR_MERCHANT", "name": "Pax Feedback for Merchant"},
            {"id": "PAX_FEEDBACK", "name": "Pax Feedback"},
            {"id": "DAX_FEEDBACK", "name": "Dax Feedback"},
            {"id": "FOOD_SUPPORT", "name": "Food Support"},
        ],
        "transport_product_filters": [
            {"id": name, "name": name} for name in get_transport_product_filter_names()
        ],
        "food_product_filters": [
            {"id": name, "name": name} for name in get_food_product_filter_names()
        ],
        "mart_product_filters": [
            {"id": name, "name": name} for name in get_mart_product_filter_names()
        ],
        "omni_product_filters": [
            {"id": name, "name": name} for name in get_omni_product_filter_names()
        ],
        "chat_severity_options": [
            {"id": "no_comms", "name": "No Comms"},
            {"id": "call_only", "name": "Call Only"},
            {"id": "handshake", "name": "Handshake (1-4 msgs)"},
            {"id": "low", "name": "Low (5-7 msgs)"},
            {"id": "mid", "name": "Mid (8-12 msgs)"},
            {"id": "high", "name": "High (13-16 msgs)"},
            {"id": "very_high", "name": "Very High (17+ msgs)"},
        ],
    }


@router.get("/api/cities/all")
async def get_all_cities(
    search_term: str = "",
    country_code: str = "",
    limit: int = 1000,
    db: Session = Depends(get_session),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
):
    if user_info is None:
        raise HTTPException(status_code=401, detail="Unauthorized")

    city_repo = CityRepository(db)
    if city_repo.is_cache_empty():
        return {"cities": [], "total_count": 0, "success": False, "message": "City cache is empty"}

    rows = city_repo.get_cities_as_dict(
        country_code=country_code.strip() or None,
        search_term=search_term.strip() or None,
    )
    if limit > 0:
        rows = rows[:limit]

    cities = []
    for row in rows:
        city_name = row.get("city_name")
        country = row.get("country_name") or row.get("country_code")
        cities.append(
            {
                # Keep compatibility with old payload keys.
                "city_id": city_name,
                "city_name": city_name,
                "country_id": row.get("country_code"),
                "country_name": row.get("country_name"),
                "display_name": f"{city_name}, {country}",
                # Include explicit country_code for consumers that prefer it.
                "country_code": row.get("country_code"),
            }
        )
    return {"cities": cities, "total_count": len(cities)}


@router.get("/booking/{booking_code}/chat-interactions")
async def get_booking_chat_interactions(
    booking_code: str,
    http_request: Request,
    session_id: str | None = Header(None, alias="x-session-id"),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
):
    if user_info is None:
        raise HTTPException(status_code=401, detail="Unauthorized")
    query = f"""
    SELECT
        booking_code,
        booking_state_simple,
        product,
        traveller,
        created_at_local,
        message_content_with_SYS,
        PAX_chat_count,
        DAX_chat_count,
        PAX_call_count,
        DAX_call_count,
        allocated_at_utc,
        dax_moves_to_pax_utc,
        dax_at_pax_utc,
        completed_time_utc,
        cancel_time_utc
    FROM hive.comms_pa.f_bookings_interactions_verbose
    WHERE booking_code = '{_escape_sql(booking_code)}'
    ORDER BY date DESC
    LIMIT 1
    """
    rows = await _execute_presto_query_via_hubble(
        query,
        _extract_session_id(http_request, session_id),
    )
    if not rows:
        return {
            "booking_code": booking_code,
            "status": "NOT_FOUND",
            "timeline_events": [],
            "messages": [],
            "metadata": {"error": "No chat data found for this booking"},
        }
    row = rows[0]
    timeline_events: list[dict[str, Any]] = []
    for label, raw_time, icon in [
        ("Booking Allocated", row.get("allocated_at_utc"), "🎁"),
        ("DAX Moves to PAX", row.get("dax_moves_to_pax_utc"), "🚗"),
        ("DAX at PAX", row.get("dax_at_pax_utc"), "📍"),
        ("Booking Completed", row.get("completed_time_utc"), "✅"),
        ("Booking Cancelled", row.get("cancel_time_utc"), "❌"),
    ]:
        time_val = _format_utc_timestamp(raw_time)
        if time_val:
            timeline_events.append({"label": label, "time": time_val, "icon": icon})

    messages = _build_chat_messages_with_timeline(row, row.get("created_at_local"))

    return {
        "booking_code": booking_code,
        "status": row.get("booking_state_simple", "UNKNOWN"),
        "timeline_events": timeline_events,
        "messages": messages,
        "metadata": {
            "pax_chat_count": row.get("PAX_chat_count", 0),
            "dax_chat_count": row.get("DAX_chat_count", 0),
            "pax_call_count": row.get("PAX_call_count", 0),
            "dax_call_count": row.get("DAX_call_count", 0),
            "product": row.get("product", ""),
            "traveller": row.get("traveller", ""),
        },
    }


@router.get("/chat-replay/{transaction_id}")
async def get_chat_replay(
    transaction_id: str,
    http_request: Request,
    date: str | None = None,
    source: str | None = None,
    session_id: str | None = Header(None, alias="x-session-id"),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
):
    if user_info is None:
        raise HTTPException(status_code=401, detail="Unauthorized")
    date_filter = ""
    if date:
        escaped_date = _escape_sql(date)
        date_filter = (
            f"AND date BETWEEN DATE('{escaped_date}') - INTERVAL '1' DAY "
            f"AND DATE('{escaped_date}') + INTERVAL '1' DAY"
        )

    # For MEX_CHAT, query MEX-PAX interactions instead of DAX-PAX
    is_mex_chat = source and source.upper() == "MEX_CHAT"
    mex_filter = "AND MEX_PAX_interaction = TRUE" if is_mex_chat else ""

    query = f"""
    SELECT
        country_id,
        booking_code,
        order_id,
        booking_state_simple,
        product,
        traveller,
        created_at_local,
        cancel_reason,
        pu_name,
        do_name,
        city_id,
        booking_source,
        dax_os,
        message_content_with_SYS,
        chatroom_timeline,
        calling_timeline,
        PAX_chat_count,
        DAX_chat_count,
        PAX_call_count,
        DAX_call_count,
        time_zone,
        allocated_at_utc,
        dax_moves_to_pax_utc,
        dax_at_pax_utc,
        dax_with_pax_utc,
        completed_time_utc,
        cancel_time_utc,
        passenger_id,
        driver_id
    FROM hive.comms_pa.f_bookings_interactions_verbose
    WHERE (booking_code = '{_escape_sql(transaction_id)}' OR order_id = '{_escape_sql(transaction_id)}')
      {date_filter}
      {mex_filter}
    ORDER BY date DESC, created_at_local DESC
    """
    rows = await _execute_presto_query_via_hubble(
        query,
        _extract_session_id(http_request, session_id),
    )
    if not rows:
        return {
            "transaction_id": transaction_id,
            "date": date,
            "status": "NOT_FOUND",
            "timeline_events": [],
            "messages": [],
            "metadata": {"error": "No chat data found for this transaction"},
        }
    primary_row = rows[0]

    def _first_non_empty(*keys: str) -> Any:
        for row in rows:
            for key in keys:
                if key in row:
                    value = row.get(key)
                    if value not in (None, ""):
                        return value
        return None

    def _as_int(value: Any) -> int:
        if value in (None, ""):
            return 0
        try:
            return int(value)
        except (TypeError, ValueError):
            return 0

    merged_messages: list[dict[str, Any]] = []
    merged_timeline_events: list[dict[str, Any]] = []
    seen_message_keys: set[tuple[str, str, str | None]] = set()
    seen_event_keys: set[tuple[str, str, str]] = set()

    for row in rows:
        fallback_time = row.get("created_at_local")
        row_messages = _build_chat_messages_with_timeline(row, fallback_time)
        for message in row_messages:
            sender = str(message.get("sender") or "UNKNOWN").strip().upper()
            text = str(message.get("message") or "").strip()
            if not text:
                continue
            normalized_time = _format_utc_timestamp(message.get("time")) or (
                str(message.get("time")).strip() if message.get("time") else None
            )
            message_key = (sender, text, normalized_time)
            if message_key in seen_message_keys:
                continue
            seen_message_keys.add(message_key)
            merged_messages.append(
                {
                    "sender": sender,
                    "message": text,
                    "time": normalized_time,
                }
            )

        row_events = _build_timeline_events(row)
        for event in row_events:
            label = str(event.get("label") or "").strip()
            icon = str(event.get("icon") or "📍").strip() or "📍"
            normalized_time = _format_utc_timestamp(event.get("time")) or ""
            if not label or not normalized_time:
                continue
            event_key = (label, normalized_time, icon)
            if event_key in seen_event_keys:
                continue
            seen_event_keys.add(event_key)
            merged_timeline_events.append(
                {
                    "label": label,
                    "time": normalized_time,
                    "icon": icon,
                }
            )

    return {
        "transaction_id": transaction_id,
        "date": date,
        "booking_code": _first_non_empty("booking_code") or _first_non_empty("order_id") or transaction_id,
        "order_id": _first_non_empty("order_id"),
        "status": _first_non_empty("booking_state_simple") or "UNKNOWN",
        "timeline_events": merged_timeline_events,
        "messages": merged_messages,
        "metadata": {
            "pax_chat_count": sum(
                _as_int(row.get("PAX_chat_count")) for row in rows
            ),
            "dax_chat_count": sum(
                _as_int(row.get("DAX_chat_count")) for row in rows
            ),
            "pax_call_count": sum(
                _as_int(row.get("PAX_call_count")) for row in rows
            ),
            "dax_call_count": sum(
                _as_int(row.get("DAX_call_count")) for row in rows
            ),
            "product": _first_non_empty("product") or "",
            "traveller": _first_non_empty("traveller") or "",
            "country_id": _first_non_empty("country_id"),
            "city_id": _first_non_empty("city_id"),
            "pu_name": _first_non_empty("pu_name") or "",
            "do_name": _first_non_empty("do_name") or "",
            "booking_source": _first_non_empty("booking_source") or "",
            "dax_os": _first_non_empty("dax_os") or "",
            "cancel_reason": _first_non_empty("cancel_reason") or "",
            "created_at_local": _first_non_empty("created_at_local") or primary_row.get("created_at_local"),
            "passenger_id": _first_non_empty("passenger_id"),
            "driver_id": _first_non_empty("driver_id"),
            "time_zone": _first_non_empty("time_zone"),
            "matched_row_count": len(rows),
        },
    }


@router.post("/share-analysis")
async def share_analysis(
    request: ShareAnalysisRequest,
    db: Session = Depends(get_session),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
    x_frontend_context: str | None = Header(None, alias="X-Frontend-Context"),
):
    """Create a shareable link for a QualiSight analysis (published, no expiration)."""
    if user_info is None:
        raise HTTPException(status_code=401, detail="Unauthorized")

    username, _groups = user_info
    shared_repo = QualiSightSharedRepository(db)
    if not shared_repo.is_analysis_shareable(request.analysis_id, username):
        raise HTTPException(status_code=404, detail="Analysis not found or you don't have permission to share it")

    shared_analysis = shared_repo.create_shared_analysis(
        analysis_id=request.analysis_id,
        shared_by_user_id=username,
        expires_in_hours=None,
        allow_public_access=True,
    )
    base_url = app_config.frontend_url
    path_prefix = ""
    share_url = f"{base_url}{path_prefix}/qualisight/shared/{shared_analysis.share_token}"

    return {
        "share_token": shared_analysis.share_token,
        "share_url": share_url,
        "expires_at": shared_analysis.expires_at.isoformat() if shared_analysis.expires_at else None,
        "created_at": shared_analysis.created_at.isoformat(),
    }


@router.get("/shared/{share_token}")
async def get_shared_analysis(
    share_token: str,
    db: Session = Depends(get_session),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
):
    """Get a shared QualiSight analysis by token (requires authentication). Records viewer for tracking."""
    if user_info is None:
        raise HTTPException(status_code=401, detail="Unauthorized")

    username, _groups = user_info
    shared_repo = QualiSightSharedRepository(db)
    result = shared_repo.get_shared_analysis_with_details(share_token)
    if not result:
        raise HTTPException(status_code=404, detail="Shared analysis not found")

    shared_analysis, analysis = result
    if shared_analysis.is_expired():
        raise HTTPException(status_code=410, detail="Shared analysis has expired")
    if not shared_analysis.allow_public_access:
        raise HTTPException(status_code=403, detail="This analysis is not publicly accessible")

    shared_repo.record_viewer(
        share_token=share_token,
        viewer_user_id=username,
        tile_id="qualisight",
    )

    from app.storage.share_view_events_repository import ShareViewEventsRepository

    view_events_repo = ShareViewEventsRepository(db)
    viewer_count = view_events_repo.get_unique_viewer_count(share_token)
    recent_viewers = view_events_repo.get_recent_viewers(share_token, limit=3)
    viewer_summary = shared_repo.get_viewer_summary(share_token, include_prefix=False)

    favorite_ids = QualiSightRepository(db).get_favorite_analysis_ids(username)
    response = _to_response(
        analysis,
        viewer_user_id=username,
        viewer_favorite_ids=favorite_ids,
    )
    response_dict = response.model_dump()
    response_dict["shared_info"] = {
        "shared_by": shared_analysis.shared_by_user_id,
        "shared_at": shared_analysis.created_at.isoformat(),
        "expires_at": shared_analysis.expires_at.isoformat() if shared_analysis.expires_at else None,
        "access_count": shared_analysis.access_count,
        "viewer_count": viewer_count,
        "recent_viewers": recent_viewers,
        "viewer_summary": viewer_summary,
    }
    return response_dict


@router.get("/my-shared-analyses")
async def get_my_shared_analyses(
    db: Session = Depends(get_session),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
    x_frontend_context: str | None = Header(None, alias="X-Frontend-Context"),
):
    """Get all shared analyses created by the current user."""
    if user_info is None:
        raise HTTPException(status_code=401, detail="Unauthorized")

    username, _groups = user_info
    shared_repo = QualiSightSharedRepository(db)
    qualisight_repo = QualiSightRepository(db)
    base_url = app_config.frontend_url
    path_prefix = ""

    shared_analyses = shared_repo.get_user_shared_analyses(username)
    result = []
    for shared in shared_analyses:
        analysis = qualisight_repo.get_analysis(shared.analysis_id, username)
        if analysis:
            share_url = f"{base_url}{path_prefix}/qualisight/shared/{shared.share_token}"
            result.append({
                "share_token": shared.share_token,
                "share_url": share_url,
                "analysis_id": shared.analysis_id,
                "analysis_name": analysis.name,
                "created_at": shared.created_at.isoformat(),
                "expires_at": shared.expires_at.isoformat() if shared.expires_at else None,
                "is_expired": shared.is_expired(),
                "access_count": shared.access_count,
                "last_accessed_at": shared.last_accessed_at.isoformat() if shared.last_accessed_at else None,
            })
    return {"shared_analyses": result}


@router.delete("/shared/{share_token}")
async def revoke_shared_analysis(
    share_token: str,
    db: Session = Depends(get_session),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
):
    """Revoke (delete) a shared analysis if the user owns it."""
    if user_info is None:
        raise HTTPException(status_code=401, detail="Unauthorized")

    username, _groups = user_info
    shared_repo = QualiSightSharedRepository(db)
    success = shared_repo.revoke_shared_analysis(share_token, username)
    if not success:
        raise HTTPException(
            status_code=404,
            detail="Shared analysis not found or you don't have permission to revoke it",
        )
    return {"message": "Shared analysis revoked successfully"}


@router.delete("/analyses/{analysis_id}")
async def delete_analysis(
    analysis_id: str,
    db: Session = Depends(get_session),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
):
    """Delete a specific QualiSight analysis for the authenticated user."""
    if user_info is None:
        raise HTTPException(status_code=401, detail="Unauthorized")

    username, _groups = user_info
    repository = QualiSightRepository(db)
    deleted = repository.delete_analysis(analysis_id=analysis_id, user_id=username)
    if not deleted:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return {"status": "deleted", "analysis_id": analysis_id}

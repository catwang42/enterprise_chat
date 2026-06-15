"""
Pure business logic for QualiSight.

This module contains filtering and qualitative analysis algorithms without HTTP or DB coupling.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timezone
from typing import Any

from langchain_core.prompts import ChatPromptTemplate
from llm_kit.langchain.model import ChatEnterpriseGPT

from app.apps.non_chat.qualisight.types import (
    AnalysisType,
    BookingFilter,
    QualiSightAnalysisInput,
    QualiSightBookingRecord,
)
from app.core.config import app_config, logger

STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "to",
    "was",
    "were",
    "with",
}

class QualiSightAnalysisService:
    """Runs filtering and qualitative analyses on booking feedback."""

    def __init__(self) -> None:
        self._thematic_analysis_chain = self._build_thematic_analysis_chain()

    def _build_thematic_analysis_chain(self):
        try:
            model_name = "aws/us.anthropic.claude-sonnet-4-20250514-v1:0"
            llm = ChatEnterpriseGPT.with_unified_api(
                enterprisegpt_env=app_config.environment,
                api_key=app_config.enterprisegpt_api_key,
                model_name=model_name,
            )
            prompt = ChatPromptTemplate.from_messages(
                [
                    (
                        "system",
                        "You are an expert qualitative researcher specializing in thematic analysis. "
                        "Analyze customer feedback to identify key themes, topics, and insights. "
                        "RESPOND WITH VALID JSON ONLY. Do not include markdown code blocks or additional text.",
                    ),
                    (
                        "user",
                        "{analysis_prompt}",
                    ),
                ]
            )
            return prompt | llm
        except Exception as exc:  # noqa: BLE001
            logger.warning("QualiSight thematic LLM init failed: %s", exc)
            return None

    @staticmethod
    def _to_utc_aware(value: datetime | None) -> datetime | None:
        """Normalize datetimes to UTC-aware values for safe comparison."""
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def run(self, analysis_input: QualiSightAnalysisInput) -> dict[str, Any]:
        """Run configured analyses on filtered records."""
        filtered_records = self.apply_filters(analysis_input.records, analysis_input.filters)
        analysis_types = analysis_input.analysis_types or [AnalysisType.THEME_FREQUENCY]
        top_k = analysis_input.max_topics or 15

        results: dict[str, Any] = {}
        for analysis_type in analysis_types:
            if analysis_type == AnalysisType.THEME_FREQUENCY:
                results[analysis_type.value] = self._theme_frequency(filtered_records, top_k=top_k)
            elif analysis_type == AnalysisType.SOURCE_BREAKDOWN:
                results[analysis_type.value] = self._source_breakdown(filtered_records)

        thematic_payload = self._run_thematic_analysis(
            records=filtered_records,
            max_topics=top_k,
            custom_focus_prompt=analysis_input.custom_focus_prompt,
        )
        if thematic_payload.get("topics"):
            results["topics"] = {"topics": thematic_payload["topics"]}
        results["insights"] = {
            "key_insights": thematic_payload.get("summary_insights", ""),
            "overall_insights": thematic_payload.get("overall_insights", []),
        }

        return {
            "analysis_types": [analysis_type.value for analysis_type in analysis_types],
            "input_records_count": len(analysis_input.records),
            "filtered_records_count": len(filtered_records),
            "results": results,
        }

    def _run_thematic_analysis(
        self,
        records: list[QualiSightBookingRecord],
        max_topics: int,
        custom_focus_prompt: str | None = None,
    ) -> dict[str, Any]:
        indexed_messages = [
            (idx, (record.feedback_text or "").strip())
            for idx, record in enumerate(records)
            if (record.feedback_text or "").strip()
        ]
        messages = [msg for _idx, msg in indexed_messages]
        if not messages:
            return {
                "topics": [],
                "summary_insights": "No messages provided for analysis.",
                "overall_insights": [],
            }
        if self._thematic_analysis_chain is None:
            return {
                "topics": [],
                "summary_insights": "Thematic analysis is currently unavailable.",
                "overall_insights": [],
            }

        prompt = self._create_thematic_prompt(
            messages, max_topics=max_topics, custom_focus_prompt=custom_focus_prompt
        )
        try:
            response = self._thematic_analysis_chain.invoke({"analysis_prompt": prompt})
            response_text = str(getattr(response, "content", response)).strip()
            parsed = self._extract_json_with_fallback(response_text)
        except Exception as exc:  # noqa: BLE001
            logger.warning("QualiSight thematic analysis invocation failed: %s", exc)
            return {
                "topics": [],
                "summary_insights": f"Thematic analysis could not be completed: {exc!s}.",
                "overall_insights": [],
            }

        raw_topics = parsed.get("topics") if isinstance(parsed, dict) else []
        summary_insights = (
            str(parsed.get("summary_insights") or "").strip()
            if isinstance(parsed, dict)
            else ""
        )

        normalized_topics: list[dict[str, Any]] = []
        for idx, item in enumerate(raw_topics if isinstance(raw_topics, list) else []):
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or f"Topic {idx + 1}").strip()
            summary = str(item.get("summary") or "").strip()
            sample_indices = self._parse_sample_message_indices(
                sample_messages=item.get("sample_messages", []),
                total_messages=len(messages),
            )
            normalized_topics.append(
                {
                    "topic_id": len(normalized_topics),
                    "title": title,
                    "summary": summary,
                    "sample_indices": sample_indices,
                    "message_count_estimate": int(item.get("message_count_estimate") or 0),
                }
            )

        assignments = self._assign_topics_to_messages(
            messages=messages,
            topics=normalized_topics,
        )
        assignment_counts = Counter(
            assignment
            for assignment in assignments
            if isinstance(assignment, int) and 0 <= assignment < len(normalized_topics)
        )

        topic_payloads: list[dict[str, Any]] = []
        for topic in normalized_topics:
            topic_id = int(topic["topic_id"])
            message_count = int(assignment_counts.get(topic_id, 0))

            sample_messages: list[dict[str, Any]] = []
            sample_indices = topic.get("sample_indices", [])
            if not sample_indices and assignments:
                sample_indices = [
                    i
                    for i, assignment in enumerate(assignments)
                    if assignment == topic_id
                ][:5]

            for msg_idx in sample_indices[:10]:
                if not (0 <= msg_idx < len(indexed_messages)):
                    continue
                record_index = indexed_messages[msg_idx][0]
                record = records[record_index]
                display_text = (record.feedback_text or "").strip()
                original = (record.metadata or {}).get("original_message")
                original_str = (original or "").strip() if original else ""
                # When user translated preview: feedback_text=translated, metadata.original_message=original.
                # Show original as main and translated as secondary when both exist.
                if original_str and display_text and display_text != original_str:
                    msg_for_display = original_str
                    translated_for_display = display_text
                else:
                    msg_for_display = display_text
                    translated_for_display = None
                sample_messages.append(
                    {
                        "message": msg_for_display,
                        "translated_message": translated_for_display,
                        "booking_code": record.booking_code,
                        "feedback_source": record.feedback_source,
                        "country": record.country_code,
                        "city": record.city,
                        "created_at": str(record.created_at) if record.created_at else None,
                    }
                )

            topic_payloads.append(
                {
                    "topic_id": topic_id,
                    "title": topic["title"],
                    "summary": topic["summary"],
                    "sample_messages": sample_messages,
                    "message_count_estimate": message_count,
                }
            )

        overall_insights = [
            line.strip("- ").strip()
            for line in summary_insights.splitlines()
            if line.strip()
        ][:8]
        return {
            "topics": topic_payloads,
            "summary_insights": summary_insights,
            "overall_insights": overall_insights,
        }

    def _create_thematic_prompt(
        self,
        messages: list[str],
        max_topics: int,
        custom_focus_prompt: str | None = None,
    ) -> str:
        sample_size = min(200, len(messages))
        formatted_messages: list[str] = []
        for idx, msg in enumerate(messages[:sample_size], start=1):
            truncated = msg[:500] + "..." if len(msg) > 500 else msg
            formatted_messages.append(f"{idx}. {truncated}")

        effective_max_topics = min(max_topics, max(1, len(formatted_messages) // 2))
        analysis_focus = (
            f"\n\nSPECIAL FOCUS: {custom_focus_prompt.strip()}"
            if custom_focus_prompt and custom_focus_prompt.strip()
            else ""
        )
        logger.info(
            "QualiSight thematic prompt using %s messages, max topics: %s (effective: %s)%s",
            len(formatted_messages),
            max_topics,
            effective_max_topics,
            ", custom focus" if analysis_focus else "",
        )

        return f"""
Analyze the following {len(formatted_messages)} customer feedback messages to identify ROOT CAUSE themes, not surface-level symptoms.{analysis_focus}

CUSTOMER FEEDBACK MESSAGES:
{chr(10).join(formatted_messages)}

CRITICAL INSTRUCTIONS FOR ROOT CAUSE ANALYSIS:
1. Create ONLY up to {effective_max_topics} truly distinct, non-overlapping ROOT CAUSE themes.
2. Focus on UNDERLYING OPERATIONAL ISSUES, not just customer experience symptoms.
3. For sample_messages, return message NUMBERS only (e.g., "1", "3", "7"), not message text.
4. Themes should be mutually exclusive where possible.

REQUIRED JSON FORMAT:
{{
    "topics": [
        {{
            "title": "Root Cause Theme",
            "summary": "Operational/system issue description with actionable implications.",
            "sample_messages": ["1", "3", "7"],
            "message_count_estimate": 2
        }}
    ],
    "summary_insights": "Overall insights on key operational improvements."
}}

RESPOND WITH VALID JSON ONLY.
"""

    def _extract_json_with_fallback(self, text: str) -> dict[str, Any]:
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
        try:
            json_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL | re.IGNORECASE)
            if json_match:
                return json.loads(json_match.group(1))
        except (json.JSONDecodeError, AttributeError):
            pass
        try:
            extracted = re.search(r"\{.*\}", text, re.DOTALL)
            if extracted:
                return json.loads(extracted.group(0))
        except (json.JSONDecodeError, AttributeError):
            pass
        logger.warning("QualiSight thematic JSON parsing failed")
        return {
            "topics": [],
            "summary_insights": "Unable to parse thematic analysis response.",
        }

    def _parse_sample_message_indices(
        self,
        sample_messages: Any,
        total_messages: int,
    ) -> list[int]:
        if not isinstance(sample_messages, list):
            return []
        indices: list[int] = []
        for value in sample_messages:
            as_str = str(value).strip()
            if not as_str.isdigit():
                continue
            idx = int(as_str) - 1
            if 0 <= idx < total_messages and idx not in indices:
                indices.append(idx)
        return indices

    def _assign_topics_to_messages(
        self,
        messages: list[str],
        topics: list[dict[str, Any]],
    ) -> list[int]:
        if not topics or not messages:
            return []
        topic_descriptions = [
            f"{idx}. {topic.get('title', '')}: {topic.get('summary', '')}"
            for idx, topic in enumerate(topics)
        ]
        assignments: list[int] = []
        batch_size = 20
        for start in range(0, len(messages), batch_size):
            batch = messages[start:start + batch_size]
            assignments.extend(
                self._classify_message_batch(batch, topic_descriptions)
            )
        if len(assignments) != len(messages):
            return []
        return assignments

    def _classify_message_batch(
        self,
        messages: list[str],
        topic_descriptions: list[str],
    ) -> list[int]:
        """Classify messages to topics. Always returns len(messages) assignments."""
        if not messages or not topic_descriptions or self._thematic_analysis_chain is None:
            return [0] * len(messages)
        prompt = f"""
Classify each message to the most relevant topic. Return ONLY a JSON array of topic indices (0-based), one per message. No other text.

TOPICS:
{chr(10).join(topic_descriptions)}

MESSAGES:
{chr(10).join([f"{idx + 1}. {(msg[:400] + '...') if len(msg) > 400 else msg}" for idx, msg in enumerate(messages)])}

Return format: [0, 1, 2, 0, 1]
Exactly {len(messages)} numbers. Only the JSON array.
"""
        num_topics = len(topic_descriptions)
        default_fallback = [i % num_topics for i in range(len(messages))]
        for attempt in range(3):
            try:
                response = self._thematic_analysis_chain.invoke({"analysis_prompt": prompt})
                response_text = str(getattr(response, "content", response))
                json_match = re.search(r"\[[\d,\s\-]+\]", response_text)
                if not json_match:
                    if attempt < 2:
                        continue
                    logger.warning(
                        "QualiSight thematic batch: no JSON array found after %d attempts",
                        attempt + 1,
                    )
                    return default_fallback
                parsed = json.loads(json_match.group(0))
                if not isinstance(parsed, list):
                    if attempt < 2:
                        continue
                    return default_fallback
                normalized: list[int] = []
                for i in range(len(messages)):
                    if i < len(parsed):
                        val = parsed[i]
                        if isinstance(val, int) and 0 <= val < num_topics:
                            normalized.append(val)
                        else:
                            normalized.append(0)
                    else:
                        normalized.append(0)
                return normalized
            except (json.JSONDecodeError, Exception) as exc:  # noqa: BLE001
                if attempt < 2:
                    logger.debug(
                        "QualiSight thematic batch attempt %d failed: %s",
                        attempt + 1,
                        exc,
                    )
                    continue
                logger.warning(
                    "QualiSight thematic assignment failed after 3 attempts: %s",
                    exc,
                )
                return default_fallback
        return default_fallback

    def apply_filters(
        self,
        records: list[QualiSightBookingRecord],
        booking_filter: BookingFilter,
    ) -> list[QualiSightBookingRecord]:
        """Apply booking-level filters to the input record list."""
        if not records:
            return []

        country_filter = {value.upper() for value in booking_filter.country_codes}
        city_filter = {value.lower() for value in booking_filter.cities}
        booking_filter_set = {value.lower() for value in booking_filter.booking_codes}
        product_filter = {value.lower() for value in booking_filter.product_lines}
        source_filter = {value.lower() for value in booking_filter.feedback_sources}

        result: list[QualiSightBookingRecord] = []
        for record in records:
            record_created_at = self._to_utc_aware(record.created_at)
            start_date = self._to_utc_aware(booking_filter.start_date)
            end_date = self._to_utc_aware(booking_filter.end_date)

            if country_filter and (record.country_code or "").upper() not in country_filter:
                continue
            if city_filter and (record.city or "").lower() not in city_filter:
                continue
            if booking_filter_set and record.booking_code.lower() not in booking_filter_set:
                continue
            if product_filter and (record.product_line or "").lower() not in product_filter:
                continue
            if source_filter:
                raw_source = (record.feedback_source or "").strip().lower()
                source_tokens = {
                    token.strip()
                    for token in raw_source.split(",")
                    if token.strip()
                }
                if not source_tokens:
                    source_tokens = {raw_source} if raw_source else set()
                if source_tokens and source_tokens.isdisjoint(source_filter):
                    continue
            if start_date and record_created_at and record_created_at < start_date:
                continue
            if end_date and record_created_at and record_created_at > end_date:
                continue
            result.append(record)

        return result

    def _theme_frequency(self, records: list[QualiSightBookingRecord], top_k: int = 15) -> dict[str, Any]:
        """Extract frequent tokens as lightweight theme candidates."""
        token_counter: Counter[str] = Counter()
        for record in records:
            tokens = re.findall(r"[A-Za-z0-9']+", record.feedback_text.lower())
            token_counter.update(token for token in tokens if len(token) >= 3 and token not in STOPWORDS)

        top_tokens = token_counter.most_common(top_k)
        return {
            "top_themes": [{"theme": token, "count": count} for token, count in top_tokens],
        }

    def _source_breakdown(self, records: list[QualiSightBookingRecord]) -> dict[str, Any]:
        """Aggregate feedback volume by source channel."""
        source_counts: Counter[str] = Counter()
        for record in records:
            source = (record.feedback_source or "unknown").strip().lower() or "unknown"
            source_counts[source] += 1
        return {
            "sources": [{"source": source, "count": count} for source, count in source_counts.most_common()],
        }

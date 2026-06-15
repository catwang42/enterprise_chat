from __future__ import annotations

import asyncio
import contextlib
import logging
import math
import re
from collections.abc import Coroutine
from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd

from app.apps.non_chat.comms_compass.config import ReportConfig
from app.apps.non_chat.comms_compass.recommendation.data_agent import DataAgent
from app.apps.non_chat.comms_compass.recommendation.quadrant_agents.amplify_agent import (
    AmplifyAgent,
)
from app.apps.non_chat.comms_compass.recommendation.quadrant_agents.boost_agent import (
    BoostAgent,
)
from app.apps.non_chat.comms_compass.recommendation.quadrant_agents.continue_agent import (
    ContinueAgent,
)
from app.apps.non_chat.comms_compass.recommendation.quadrant_agents.deprioritise_agent import (
    DeprioritiseAgent,
)
from app.apps.non_chat.comms_compass.report.insights_synthesis_agent import (
    InsightsSynthesisAgent,
)
from app.apps.non_chat.comms_compass.report.charts.chart_factory import ChartFactory

logger = logging.getLogger(__name__)


def _classify_exception(exc: BaseException) -> dict:
    """Map a pipeline exception to a structured failure_detail dict for the frontend."""
    import sqlalchemy.exc as sa_exc

    exc_type = type(exc).__name__
    exc_msg = str(exc)[:300]

    if isinstance(exc, asyncio.TimeoutError):
        return {
            "code": "QUERY_TIMEOUT",
            "title": "Data Query Timed Out",
            "detail": "A backend data query took too long to complete.",
            "causes": [
                "A Presto query exceeded the maximum allowed execution time",
                "Try again — intermittent load issues may resolve automatically",
            ],
        }
    if isinstance(exc, asyncio.CancelledError):
        return {
            "code": "QUERY_TIMEOUT",
            "title": "Generation Cancelled or Timed Out",
            "detail": "The generation task was cancelled or interrupted.",
            "causes": [
                "The report was cancelled by the user or a timeout was reached",
            ],
        }

    # httpx optional import guard
    try:
        import httpx
        if isinstance(exc, httpx.TimeoutException):
            return {
                "code": "API_TIMEOUT",
                "title": "AI API Request Timed Out",
                "detail": "A request to an AI provider timed out.",
                "causes": [
                    "The AI model took too long to respond",
                    "Try regenerating — this is usually transient",
                ],
            }
        if isinstance(exc, (httpx.HTTPStatusError, httpx.RequestError)):
            return {
                "code": "AI_PROCESSING_ERROR",
                "title": "AI API Error",
                "detail": f"An error occurred communicating with the AI provider: {exc_msg}",
                "causes": [
                    "The AI provider returned an unexpected error",
                    "Try again in a few minutes",
                ],
            }
    except ImportError:
        pass

    if isinstance(exc, sa_exc.SQLAlchemyError):
        return {
            "code": "DATABASE_ERROR",
            "title": "Database Error",
            "detail": "A database error occurred during report generation.",
            "causes": [
                "A transient database connectivity or query issue",
                "Contact #energon-support if this persists",
            ],
        }

    if "llm" in exc_type.lower() or "openai" in exc_type.lower() or "anthropic" in exc_type.lower():
        return {
            "code": "AI_PROCESSING_ERROR",
            "title": "AI Processing Error",
            "detail": f"An error occurred during AI insight generation: {exc_msg}",
            "causes": [
                "The AI model returned an unexpected response",
                "Try regenerating the report",
            ],
        }

    return {
        "code": "UNKNOWN_ERROR",
        "title": "Generation Failed",
        "detail": f"An unexpected error occurred: {exc_type}",
        "causes": [],
    }


def _enrich_quadrants_with_ai_variants_sync(
    quadrants: dict[str, Any],
    country: str,
    vertical: str,
    product_offering: str,
) -> None:
    """
    Populate ``variants`` on Boost ``suggested_combinations`` and Continue ``winning_formulas``.

    BoostAgent/ContinueAgent leave ``variants`` empty; they are populated here with AI-generated
    push copy. Content is generated for every displayed winning combination in both quadrants.
    """
    from app.apps.non_chat.comms_compass.content_generation.generator import (
        generate_content_variants,
    )

    boost_per_segment = ReportConfig.BOOST_COMBOS_PER_SEGMENT
    max_cont = ReportConfig.MAX_CONTINUE_AI_FORMULAS
    n_var = ReportConfig.VARIANTS_TO_GENERATE

    def _run_generation(
        *,
        rec: dict[str, str],
        campaign_objective: str,
        additional_context: str,
        label: str,
    ) -> list[dict[str, Any]]:
        try:
            result = generate_content_variants(
                country=country,
                vertical=vertical,
                product_offering=product_offering,
                recommendation=rec,
                num_variants=n_var,
                campaign_objective=campaign_objective,
                additional_context=additional_context,
            )
            if not result.get("success"):
                logger.warning("⚡ [Marketing AI - Energon] Report AI variants (%s) failed: %s", label, result.get("error"))
                return []
            variants = result.get("variants") or []
            if len(variants) < n_var:
                logger.info(
                    "⚡ [Marketing AI - Energon] Report AI variants (%s): requested %d, got %d (LLM partial)",
                    label,
                    n_var,
                    len(variants),
                )
            return variants
        except Exception as e:
            logger.exception("⚡ [Marketing AI - Energon] Report AI variants (%s): %s", label, e)
            return []

    # --- Continue first (winning formulas), best open rates first ---
    cont = quadrants.get("Continue") or {}
    formulas = list(cont.get("winning_formulas") or [])
    formulas.sort(key=lambda f: float(f.get("open_rate") or 0.0), reverse=True)
    for idx, formula in enumerate(formulas[:max_cont]):
        rec = {
            "value_proposition": (formula.get("value_proposition") or "").strip() or "Convenience",
            "primary_tone": (formula.get("primary_tone") or "").strip() or "Friendly",
            "user_segment_type": "All Users",
            "promo_type": (formula.get("promo_type") or "no_promo") or "no_promo",
        }
        formula["variants"] = _run_generation(
            rec=rec,
            campaign_objective="Comms report: replicate winning Continue quadrant formula",
            additional_context="Match the proven value proposition, tone, and promo type.",
            label=f"Continue[{idx + 1}]",
        )
        logger.info(
            "⚡ [Marketing AI - Energon] report AI variants (Continue): idx=%d vp=%s tone=%s count=%d",
            idx + 1,
            rec["value_proposition"][:48],
            rec["primary_tone"][:48],
            len(formula["variants"]),
        )

    # --- Boost: generate content for every displayed combo in each segment ---
    boost = quadrants.get("Boost") or {}
    insights = boost.get("insights") or {}
    suggested = insights.get("suggested_combinations") or []

    for seg_block in suggested:
        ut = seg_block.get("user_segment_type") or "All Users"
        combos = (seg_block.get("combinations") or [])[:boost_per_segment]
        for idx, combo in enumerate(combos):
            rec = {
                "value_proposition": (combo.get("value_proposition") or "").strip() or "Convenience",
                "primary_tone": (combo.get("primary_tone") or "").strip() or "Friendly",
                "user_segment_type": ut,
                "promo_type": (combo.get("promo_type") or "no_promo") or "no_promo",
            }
            combo["variants"] = _run_generation(
                rec=rec,
                campaign_objective="Comms report: apply insights from high-performing label combinations",
                additional_context=(
                    f"User segment: {ut}. Align copy with this Boost recommendation's labels."
                ),
                label=f"Boost[{ut}#{idx + 1}]",
            )
            logger.info(
                "⚡ [Marketing AI - Energon] report AI variants (Boost): segment=%s combo_idx=%d vp=%s count=%d",
                ut,
                idx + 1,
                rec["value_proposition"][:48],
                len(combo["variants"]),
            )


def _aggregate_llm_usage(*usages: dict | None) -> dict[str, Any]:
    """Aggregate token counts by model from multiple LLM usage dicts.

    Returns ``{"by_model": {...}, "total": {...}}`` where each model entry and
    the total each contain ``input_tokens``, ``output_tokens``, ``total_tokens``.
    None entries and zero-count entries are skipped.
    """
    by_model: dict[str, dict[str, int]] = {}
    grand = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
    for u in usages:
        if not isinstance(u, dict):
            continue
        model = u.get("model") or "unknown"
        inp = u.get("input_tokens", 0)
        out = u.get("output_tokens", 0)
        tot = u.get("total_tokens", 0)
        if inp == 0 and out == 0 and tot == 0:
            continue
        if model not in by_model:
            by_model[model] = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
        by_model[model]["input_tokens"] += inp
        by_model[model]["output_tokens"] += out
        by_model[model]["total_tokens"] += tot
        grand["input_tokens"] += inp
        grand["output_tokens"] += out
        grand["total_tokens"] += tot
    return {"by_model": by_model, "total": grand}


def _get_previous_whole_month_dates() -> tuple[str, str]:
    import calendar

    today = datetime.now()
    if today.month == 1:
        prev_year, prev_month = today.year - 1, 12
    else:
        prev_year, prev_month = today.year, today.month - 1
    last_day = calendar.monthrange(prev_year, prev_month)[1]
    start_date = datetime(prev_year, prev_month, 1)
    end_date = datetime(prev_year, prev_month, last_day)
    return start_date.strftime("%Y-%m-%d"), end_date.strftime("%Y-%m-%d")



def _clean_for_json(obj: Any) -> Any:
    if obj is None or isinstance(obj, (str, bool)):
        return obj
    if isinstance(obj, dict):
        return {k: _clean_for_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean_for_json(x) for x in obj]
    if hasattr(obj, "item"):
        try:
            val = obj.item()
            if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
                return None
            return val
        except Exception:
            pass
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    return obj


def _is_cancelled(energon_report_id: str) -> bool:
    """Open a short-lived DB session to check whether the report has been cancelled.

    Called between pipeline stages. Each call is a single indexed PK lookup (~1 ms).
    Returns False if the row cannot be found (treat as not-cancelled to avoid
    silently swallowing pipeline errors).
    """
    try:
        from app.storage.connection import SessionLocal
        from app.storage.energon_report_repository import EnergonReportRepository

        db = SessionLocal()
        try:
            return EnergonReportRepository(db).is_cancelled(energon_report_id)
        finally:
            db.close()
    except Exception:
        return False


def _check_and_return_if_cancelled(energon_report_id: str, stage: str, empty_response: dict) -> tuple[bool, dict]:
    """Check if report is cancelled; log and return if so.

    Returns (True, empty_response) if cancelled, (False, None) otherwise.
    """
    if _is_cancelled(energon_report_id):
        logger.info("⚡ [Marketing AI - Energon] report cancelled after %s: %s", stage, energon_report_id)
        return True, empty_response
    return False, None


async def _run_cancellable(
    coro: Coroutine,
    energon_report_id: str,
    check_interval: float = 5.0,
) -> tuple[Any, bool]:
    """Run a coroutine while periodically checking if the report was cancelled.

    Polls the DB every *check_interval* seconds. If a cancellation is detected
    the underlying asyncio Task is cancelled immediately and (None, True) is
    returned. Otherwise (result, False) is returned when the coroutine finishes
    normally.
    """
    task = asyncio.create_task(coro)
    try:
        while True:
            done, _ = await asyncio.wait({task}, timeout=check_interval)
            if done:
                return task.result(), False
            if _is_cancelled(energon_report_id):
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
                return None, True
    except asyncio.CancelledError:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await task
        raise


class ReportService:
    _REPORT_ID_RE = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{9}$")

    async def generate_report(
        self,
        session_id: str | None,
        country: str,
        vertical: str,
        product_offering: str,
        product_offering_for_db: str | None = None,
        analysis_start_date: str | None = None,
        analysis_end_date: str | None = None,
        user_id: str = "",
        energon_report_id: str | None = None,
    ) -> dict[str, Any]:
        if analysis_start_date is None or analysis_end_date is None:
            analysis_start_date, analysis_end_date = _get_previous_whole_month_dates()
        po_for_db = product_offering_for_db or product_offering

        from app.core.config import app_config
        from app.storage.connection import SessionLocal
        from app.storage.energon_report_repository import (
            EnergonReportRepository,
            generate_energon_report_id,
        )

        if energon_report_id and self._REPORT_ID_RE.match(energon_report_id):
            pass  # use the frontend-generated ID as-is
        else:
            energon_report_id = generate_energon_report_id()
        share_url = f"{(app_config.frontend_url or 'https://omniagent.example.com').rstrip('/')}/marketing-ai/energon/shared/{energon_report_id}"

        db = SessionLocal()
        try:
            repo = EnergonReportRepository(db)
            repo.create_report(
                energon_report_id=energon_report_id,
                user_id=user_id,
                country=country,
                vertical=vertical,
                product_offering=product_offering,
                analysis_start_date=analysis_start_date,
                analysis_end_date=analysis_end_date,
            )
        except Exception as e:
            logger.warning("⚡ [Marketing AI - Energon] Failed to persist Energon report row at start: %s", e)
        finally:
            db.close()

        data_agent = DataAgent(
            session_id=session_id,
            country=country,
            vertical=vertical,
            product_offering=po_for_db,
            analysis_start_date=analysis_start_date,
            analysis_end_date=analysis_end_date,
        )

        empty_response = {
            "report_meta": {
                "energon_report_id": energon_report_id,
                "country": country,
                "vertical": vertical,
                "product_offering": product_offering,
                "share_url": share_url,
                "analysis_period": {"start": analysis_start_date, "end": analysis_end_date},
                "content_date_range": "the available period",
                "content_count": 0,
                "content_data_status": "insufficient",
                "version": "energon_report_v1",
                "success": False,
            },
            "report_data": {
                "scatter_thresholds": {"sent_threshold": 0, "or_threshold": 0},
                "quadrants": {},
            },
            "report_ai_insights": {
                "executive_summary": {"start": [], "continue": [], "stop": []},
                "insights": {
                    "amplify": {},
                    "boost": {},
                    "continue": {},
                    "deprioritise": {},
                },
                "recommendations": [],
                "llm_usage": None,
            },
            "report_ai_content": {
                "generation_metadata": {
                    "feature_enabled": False,
                    "generated_at": None,
                    "model_used": None,
                    "generation_params": None,
                },
                "content": {},
                "llm_usage": None,
            },
        }

        logger.info(
            "⚡ [Marketing AI - Energon] report started: country=%s vertical=%s product=%s period=%s to %s",
            country, vertical, product_offering, analysis_start_date, analysis_end_date,
        )
        try:
            content_result, was_cancelled = await _run_cancellable(
                data_agent.get_content_insights_data(),
                energon_report_id,
            )
            if was_cancelled:
                logger.info("⚡ [Marketing AI - Energon] report cancelled during data_collection: %s", energon_report_id)
                return empty_response
            quadrant_analysis_df = content_result.get("quadrant_analysis_df", pd.DataFrame())
            content_date_range = content_result.get("content_date_range", "the available period")
            content_min_date = content_result.get("content_min_date")
            content_max_date = content_result.get("content_max_date")

            a_content = content_result.get("a_content", pd.DataFrame())
            b_content = content_result.get("b_content", pd.DataFrame())
            c_content = content_result.get("c_content", pd.DataFrame())
            d_content = content_result.get("d_content", pd.DataFrame())
            a_rec_df = content_result.get("a_rec_df", pd.DataFrame())
            b_rec_df = content_result.get("b_rec_df", pd.DataFrame())
            c_rec_df = content_result.get("c_rec_df", pd.DataFrame())
            d_rec_df = content_result.get("d_rec_df", pd.DataFrame())

            logger.info(
                "⚡ [Marketing AI - Energon] stage=data_collection complete: content_items=%d "
                "Amplify=%d Boost=%d Continue=%d Deprioritise=%d",
                len(quadrant_analysis_df),
                len(a_rec_df),
                len(b_rec_df),
                len(c_rec_df),
                len(d_rec_df),
            )
            db = SessionLocal()
            try:
                EnergonReportRepository(db).record_stage_completion(energon_report_id, "data_collection")
            except Exception:
                pass
            finally:
                db.close()

            cancelled, resp = _check_and_return_if_cancelled(energon_report_id, "data_collection", empty_response)
            if cancelled:
                return resp

            logger.info("⚡ [Marketing AI - Energon] stage=amplify starting: items=%d", len(a_content))
            quadrants = {}
            if not a_rec_df.empty and not a_content.empty:
                amp_agent = AmplifyAgent(country=country, vertical=vertical, product_offering=product_offering)
                quadrants["Amplify"] = amp_agent.generate_insights(a_rec_df, a_content)
            else:
                quadrants["Amplify"] = {"count": 0, "templates": [], "insights": {}}
            logger.info("⚡ [Marketing AI - Energon] stage=amplify complete: patterns=%d scale_up=%d",
                len(quadrants["Amplify"].get("insights", {}).get("success_patterns", [])),
                len(quadrants["Amplify"].get("insights", {}).get("scale_up_opportunities", [])),
            )
            db = SessionLocal()
            try:
                EnergonReportRepository(db).record_stage_completion(energon_report_id, "amplify")
            except Exception:
                pass
            finally:
                db.close()

            cancelled, resp = _check_and_return_if_cancelled(energon_report_id, "amplify", empty_response)
            if cancelled:
                return resp

            logger.info("⚡ [Marketing AI - Energon] stage=continue starting: items=%d", len(c_content))
            if not c_rec_df.empty and not c_content.empty:
                cont_agent = ContinueAgent(country=country, vertical=vertical, product_offering=product_offering)
                quadrants["Continue"] = cont_agent.generate_insights(c_rec_df, c_content)
            else:
                quadrants["Continue"] = {"count": 0, "templates": [], "insights": {}, "winning_formulas": []}
            logger.info("⚡ [Marketing AI - Energon] stage=continue complete: patterns=%d winning_formulas=%d",
                len(quadrants["Continue"].get("insights", {}).get("success_patterns", [])),
                len(quadrants["Continue"].get("winning_formulas", [])),
            )
            db = SessionLocal()
            try:
                EnergonReportRepository(db).record_stage_completion(energon_report_id, "continue")
            except Exception:
                pass
            finally:
                db.close()

            cancelled, resp = _check_and_return_if_cancelled(energon_report_id, "continue", empty_response)
            if cancelled:
                return resp

            logger.info("⚡ [Marketing AI - Energon] stage=boost starting: items=%d", len(b_content))
            if not b_rec_df.empty or not b_content.empty:
                boost_agent = BoostAgent(country=country, vertical=vertical, product_offering=product_offering)
                quadrants["Boost"] = boost_agent.generate_insights(b_rec_df, b_content)
            else:
                quadrants["Boost"] = {"count": 0, "templates": [], "insights": {}}
            logger.info("⚡ [Marketing AI - Energon] stage=boost complete: segments=%d",
                len(quadrants["Boost"].get("insights", {}).get("suggested_combinations", [])),
            )
            db = SessionLocal()
            try:
                EnergonReportRepository(db).record_stage_completion(energon_report_id, "boost")
            except Exception:
                pass
            finally:
                db.close()

            cancelled, resp = _check_and_return_if_cancelled(energon_report_id, "boost", empty_response)
            if cancelled:
                return resp

            logger.info("⚡ [Marketing AI - Energon] stage=deprioritise starting: items=%d", len(d_content))
            if not d_content.empty:
                dep_agent = DeprioritiseAgent(country=country, vertical=vertical, product_offering=product_offering)
                quadrants["Deprioritise"] = dep_agent.generate_insights(d_rec_df, d_content)
            else:
                quadrants["Deprioritise"] = {"count": 0, "templates": [], "insights": {}}
            logger.info("⚡ [Marketing AI - Energon] stage=deprioritise complete: anti_patterns=%d",
                len(quadrants["Deprioritise"].get("insights", {}).get("anti_patterns", [])),
            )
            db = SessionLocal()
            try:
                EnergonReportRepository(db).record_stage_completion(energon_report_id, "deprioritise")
            except Exception:
                pass
            finally:
                db.close()

            _usage_amplify = quadrants["Amplify"].get("llm_usage")
            _usage_continue = quadrants["Continue"].get("llm_usage")
            _usage_deprioritise = quadrants["Deprioritise"].get("llm_usage")

            cancelled, resp = _check_and_return_if_cancelled(energon_report_id, "deprioritise", empty_response)
            if cancelled:
                return resp

            if ReportConfig.GENERATE_AI_VARIANTS:
                logger.info("⚡ [Marketing AI - Energon] stage=ai_content starting")
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(
                    None,
                    _enrich_quadrants_with_ai_variants_sync,
                    quadrants,
                    country,
                    vertical,
                    product_offering,
                )
                logger.info("⚡ [Marketing AI - Energon] stage=ai_content complete")
                db = SessionLocal()
                try:
                    EnergonReportRepository(db).record_stage_completion(energon_report_id, "ai_content")
                except Exception:
                    pass
                finally:
                    db.close()

            cancelled, resp = _check_and_return_if_cancelled(energon_report_id, "ai_content", empty_response)
            if cancelled:
                return resp

            synthesis_agent = InsightsSynthesisAgent(
                country=country,
                vertical=vertical,
                product_offering=product_offering,
            )
            logger.info("⚡ [Marketing AI - Energon] stage=synthesis starting")
            synthesis_result = synthesis_agent.synthesize_and_validate(
                quadrants=quadrants,
            )
            validated_quadrants = synthesis_result.get("validated_quadrants", quadrants)
            start_stop_continue = synthesis_result.get("start_stop_continue", {})
            _usage_synthesis = synthesis_result.get("llm_usage")
            logger.info(
                "⚡ [Marketing AI - Energon] stage=synthesis complete: contradictions=%d start=%d continue=%d stop=%d",
                len(synthesis_result.get("contradictions_detected", [])),
                len(start_stop_continue.get("start", [])),
                len(start_stop_continue.get("continue", [])),
                len(start_stop_continue.get("stop", [])),
            )
            db = SessionLocal()
            try:
                EnergonReportRepository(db).record_stage_completion(energon_report_id, "synthesis")
            except Exception:
                pass
            finally:
                db.close()


            content_insights = {
                "quadrants": validated_quadrants,
                "key_takeaway": "Content performance analyzed across all quadrants",
                "executive_summary": start_stop_continue,
            }

            total_content = sum(
                validated_quadrants.get(q, {}).get("count", 0)
                for q in ["Amplify", "Continue", "Boost", "Deprioritise"]
            )
            content_data_status = "full" if total_content >= ReportConfig.CONTENT_STATUS_FULL_THRESHOLD else (
                "limited" if total_content >= ReportConfig.CONTENT_STATUS_LIMITED_THRESHOLD else "insufficient"
            )

            # JSON-first flow: generate structured report payload; HTML is optional and left blank.
            final_html = ""
            executive_summary = start_stop_continue

            recommendations = []
            for q in ["Continue", "Boost"]:
                qdata = validated_quadrants.get(q, {})
                templates = qdata.get("templates", [])
                for t in templates[:10]:
                    recommendations.append({
                        "value_proposition": t.get("value_proposition", ""),
                        "primary_tone": t.get("primary_tone", ""),
                        "user_segment_type": t.get("user_segment_type", "All Users"),
                        "open_rate": t.get("open_rate"),
                    })

            insights = {
                "amplify": validated_quadrants.get("Amplify", {}).get("insights", {}),
                "continue": validated_quadrants.get("Continue", {}).get("insights", {}),
                "deprioritise": validated_quadrants.get("Deprioritise", {}).get("insights", {}),
                "boost": validated_quadrants.get("Boost", {}).get("insights", {}),
            }

            scatter_thresholds = {
                "sent_threshold": float(
                    quadrant_analysis_df["sent_threshold"].iloc[0]
                    if "sent_threshold" in quadrant_analysis_df.columns
                    else quadrant_analysis_df["sent_count"].median()
                ),
                "or_threshold": float(
                    quadrant_analysis_df["open_rate_threshold"].iloc[0]
                    if "open_rate_threshold" in quadrant_analysis_df.columns
                    else quadrant_analysis_df["open_rate"].median()
                ),
            }

            quadrants_for_payload: dict[str, Any] = {}
            for q_name in ["Amplify", "Boost", "Continue", "Deprioritise"]:
                raw_q = validated_quadrants.get(q_name, {})
                if not isinstance(raw_q, dict):
                    quadrants_for_payload[q_name] = {}
                    continue
                q_copy = dict(raw_q)
                # Keep AI insights under report_ai_insights.insights (sample shape).
                q_copy.pop("insights", None)
                q_copy.pop("llm_usage", None)
                quadrants_for_payload[q_name] = q_copy

            payload = {
                "report_meta": {
                    "energon_report_id": energon_report_id,
                    "country": country,
                    "vertical": vertical,
                    "product_offering": product_offering,
                    "share_url": share_url,
                    "analysis_period": {
                        "start": content_min_date or analysis_start_date,
                        "end": content_max_date or analysis_end_date,
                    },
                    "content_date_range": content_date_range,
                    "content_count": total_content,
                    "content_data_status": content_data_status,
                    "version": "energon_report_v1",
                    "success": True,
                },
                "report_data": {
                    "scatter_thresholds": _clean_for_json(scatter_thresholds),
                    "quadrants": _clean_for_json(quadrants_for_payload),
                },
                "report_ai_insights": {
                    "executive_summary": _clean_for_json(start_stop_continue),
                    "insights": _clean_for_json(insights),
                    "recommendations": _clean_for_json(recommendations),
                    "llm_usage": _clean_for_json(_usage_synthesis) if _usage_synthesis else None,
                },
                "report_ai_content": {
                    "generation_metadata": {
                        "feature_enabled": False,
                        "generated_at": None,
                        "model_used": None,
                        "generation_params": None,
                    },
                    "content": {},
                    "llm_usage": None,
                },
            }
            db = SessionLocal()
            try:
                aggregated_llm_usage = _aggregate_llm_usage(
                    _usage_amplify,
                    _usage_continue,
                    _usage_deprioritise,
                    _usage_synthesis,
                )
                # JSON-first: report_html is intentionally empty; frontend renders from report_data.
                # JSON-first: report_html is intentionally empty; frontend renders from report_data.
                EnergonReportRepository(db).mark_complete(
                    energon_report_id,
                    status="success",
                    report_html="",
                    report_data=_clean_for_json(payload),
                    analysis_start_date=content_min_date,
                    analysis_end_date=content_max_date,
                    llm_usage=aggregated_llm_usage if aggregated_llm_usage["total"]["total_tokens"] > 0 else None,
                )
            except Exception as e:
                logger.warning("⚡ [Marketing AI - Energon] Failed to persist completed Energon report: %s", e)
            finally:
                db.close()

            logger.info(
                "⚡ [Marketing AI - Energon] report complete: country=%s vertical=%s product=%s "
                "total_content=%d report_id=%s",
                country, vertical, product_offering, total_content, energon_report_id,
            )
            return _clean_for_json(payload)
        except Exception as e:
            logger.exception("⚡ [Marketing AI - Energon] Report generation failed: %s", e)
            failure_detail = _classify_exception(e)
            db = SessionLocal()
            try:
                EnergonReportRepository(db).mark_complete(
                    energon_report_id,
                    status="failure",
                    failure_detail=failure_detail,
                )
            except Exception:
                pass
            finally:
                db.close()
            return empty_response

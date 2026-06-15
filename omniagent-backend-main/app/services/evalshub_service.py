# ruff: noqa: ANN001,ANN202,ANN204,ANN206,ANN401,C901,EM101,EM102,PERF401,PLC0415,PLR2004,RUF046,SIM101,SIM105,TRY003

import inspect
import asyncio
import json
import logging
import os
import time
import uuid
from collections import Counter
from dataclasses import dataclass
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage

from app.core.config import app_config
from app.services.agent_service import agent_service
from app.services.enterprisegpt_model_catalog_service import EnterpriseGPTModelCatalogService

logger = logging.getLogger(__name__)


@dataclass
class EvaluationRunResult:
    run_id: str
    total_cases: int
    uploaded: int
    failed: int
    error_count: int


@dataclass
class TraceSnapshot:
    trace_id: str
    case_id: str
    outcome: str
    user_input: str
    reference_output: str
    prediction_output: str
    numeric_score: float | None
    selected_values: list[str]
    justifications: list[str]
    error_message: str


class EvalsHubService:
    """Facade for interacting with EvalsHub SDK and brick execution runtime."""

    _client = None
    _async_client = None
    _default_evaluator = "omniagent_default"
    _default_case_timeout_seconds = 300.0
    _tracer_fallback_logged = False

    @classmethod
    def _get_settings(cls) -> tuple[str, str, str]:
        api_key = app_config.evalshub_api_key or os.environ.get("EVALSHUB_API_KEY", "") or app_config.enterprisegpt_api_key
        agent_identifier = app_config.evalshub_agent_identifier
        base_url = app_config.evalshub_base_url

        if not agent_identifier:
            raise ValueError("Missing EVALSHUB_AGENT_IDENTIFIER configuration")
        if not base_url:
            raise ValueError("Missing EVALSHUB_BASE_URL configuration")
        if not api_key:
            raise ValueError("Missing Evalshub API key (EVALSHUB_API_KEY or ENTERPRISEGPT_API_KEY)")

        return api_key, agent_identifier, base_url

    @classmethod
    def get_client(cls):
        if cls._client is None:
            from evalshub.client import EvalsHubClient

            api_key, agent_identifier, base_url = cls._get_settings()
            cls._client = EvalsHubClient(
                api_key=api_key,
                agent_identifier=agent_identifier,
                base_url=base_url,
                logger=logger,
            )
        return cls._client

    @classmethod
    def get_async_client(cls):
        if cls._async_client is None:
            from evalshub.async_client import AsyncEvalsHubClient

            api_key, agent_identifier, base_url = cls._get_settings()
            cls._async_client = AsyncEvalsHubClient(
                api_key=api_key,
                agent_identifier=agent_identifier,
                base_url=base_url,
                logger=logger,
            )
        return cls._async_client

    @classmethod
    def get_dataset_id_by_name(cls, dataset_name: str) -> str:
        from evalshub.errors import NotFoundError

        try:
            dataset = cls.get_client().get_dataset_by_name(dataset_name)
        except NotFoundError as exc:
            raise ValueError(f"No dataset found with the name '{dataset_name}'.") from exc

        if not getattr(dataset, "id", None):
            raise ValueError(f"Dataset '{dataset_name}' was found but has no id.")

        return dataset.id

    @staticmethod
    async def _maybe_await(value: Any) -> Any:
        if inspect.isawaitable(value):
            return await value
        return value

    @classmethod
    async def _resolve_evaluator(cls, client: Any, evaluator: str | None) -> Any:
        evaluator_selector = str(evaluator if evaluator is not None else cls._default_evaluator).strip()
        if not evaluator_selector:
            evaluator_selector = cls._default_evaluator

        try:
            all_evaluators = await cls._maybe_await(client.list_evaluators(active=True))
        except TypeError:
            all_evaluators = await cls._maybe_await(client.list_evaluators())

        if not all_evaluators:
            raise ValueError("No evaluators found for this agent in EvalsHub.")

        evaluator_selector_lower = evaluator_selector.lower()

        if evaluator_selector_lower == "overall":
            raise ValueError("Evaluator 'overall' is a system aggregator and cannot be used for aevaluate runs.")

        def _matches(candidate: Any) -> bool:
            evaluator_id = str(getattr(candidate, "id", "")).strip()
            evaluator_slug = str(getattr(candidate, "slug", "")).strip()
            evaluator_name = str(getattr(candidate, "name", "")).strip()
            return (
                evaluator_selector == evaluator_id
                or evaluator_selector_lower == evaluator_slug.lower()
                or evaluator_selector_lower == evaluator_name.lower()
            )

        resolved = next((candidate for candidate in all_evaluators if _matches(candidate)), None)
        if resolved is None:
            available = []
            for candidate in all_evaluators:
                candidate_slug = str(getattr(candidate, "slug", "")).strip()
                if candidate_slug.lower() == "overall":
                    continue
                candidate_id = str(getattr(candidate, "id", "")).strip()
                candidate_name = str(getattr(candidate, "name", "")).strip()
                available.append(f"{candidate_name} [slug={candidate_slug}, id={candidate_id}]")

            available_str = ", ".join(available) if available else "none"
            raise ValueError(
                f"Evaluator '{evaluator_selector}' not found. "
                f"Use evaluator id, slug, or name. Available evaluators: {available_str}"
            )

        resolved_slug = str(getattr(resolved, "slug", "")).strip().lower()
        if resolved_slug == "overall":
            raise ValueError("Evaluator 'overall' is a system aggregator and cannot be used for aevaluate runs.")

        return resolved

    @classmethod
    async def run_brick_evaluation(
        cls,
        dataset_id: str,
        brick_name: str,
        run_name: str,
        evaluator: str = "omniagent_default",
        max_concurrency: int = 3,
        runnable_config: dict[str, Any] | None = None,
        on_case_complete: Any | None = None,
        config_overrides: dict[str, Any] | None = None,
    ) -> EvaluationRunResult:
        from asyncio import Lock

        from evalshub.evaluate.aevaluate import aevaluate
        from evalshub.helpers.feedback_builders import create_feedback_builder
        from opentelemetry import context as otel_context
        from opentelemetry import trace as otel_trace
        from opentelemetry.trace import INVALID_SPAN_CONTEXT, NonRecordingSpan
        from opentelemetry.trace import Tracer

        target_max_concurrency = _coerce_positive_int(max_concurrency, default=3)

        case_timeout_seconds = cls._default_case_timeout_seconds
        if config_overrides and config_overrides.get("case_timeout_seconds") is not None:
            try:
                case_timeout_seconds = max(float(config_overrides["case_timeout_seconds"]), 1.0)
            except (TypeError, ValueError):
                logger.warning(
                    "Invalid case_timeout_seconds override: %s. Using default %.1fs.",
                    config_overrides.get("case_timeout_seconds"),
                    cls._default_case_timeout_seconds,
                )
                case_timeout_seconds = cls._default_case_timeout_seconds

        runner = await BrickTargetRunner.create(
            brick_name=brick_name,
            runnable_config=runnable_config,
            config_overrides=config_overrides,
        )
        eval_tracer: Tracer = cls._build_eval_tracer()

        # Fetch only active cases from the dataset
        client = cls.get_async_client()
        try:
            cases = await client.list_cases(dataset_id, status="active")
            logger.info("Brick eval: Fetched %d active cases from dataset %s", len(cases), dataset_id)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Brick eval: Failed to fetch active cases, falling back to all cases: %s", exc)
            cases = None

        started_count = 0
        completed_count = 0
        in_flight_count = 0
        failed_count = 0
        total_count = len(cases) if cases else 0

        evaluator_max_concurrency = target_max_concurrency
        if config_overrides and config_overrides.get("eval_evaluator_max_concurrency") is not None:
            evaluator_max_concurrency = max(
                1,
                _coerce_positive_int(
                    config_overrides.get("eval_evaluator_max_concurrency"),
                    default=evaluator_max_concurrency,
                ),
            )

        if total_count > 0:
            pipeline_default = min(max(total_count, target_max_concurrency * 3), 200)
        else:
            pipeline_default = min(target_max_concurrency * 3, 64)
        pipeline_max_concurrency = max(target_max_concurrency, pipeline_default)
        if config_overrides and config_overrides.get("eval_pipeline_max_concurrency") is not None:
            pipeline_max_concurrency = max(
                target_max_concurrency,
                _coerce_positive_int(
                    config_overrides.get("eval_pipeline_max_concurrency"),
                    default=pipeline_max_concurrency,
                ),
            )

        progress_lock = Lock()
        target_semaphore = asyncio.Semaphore(target_max_concurrency)
        evaluator_semaphore = asyncio.Semaphore(evaluator_max_concurrency)

        logger.info(
            "Brick eval concurrency: target_max=%d, evaluator_max=%d, pipeline_max=%d",
            target_max_concurrency,
            evaluator_max_concurrency,
            pipeline_max_concurrency,
        )

        async def target_brick(case):
            nonlocal started_count, completed_count, in_flight_count, failed_count
            # This runs inside the SDK's evalshub.target span (a child of evalshub.evaluation).
            # We create a named child span here so the httpx call to /api/agent/adk/chat
            # propagates a meaningful traceparent header. The sub-agent's OTel spans become
            # children of evalshub.evaluation (same trace_id), so EvalHub can display the
            # full conversation history under the case trace.
            case_id = str(getattr(case, "id", "unknown"))
            async with target_semaphore:
                async with progress_lock:
                    started_count += 1
                    in_flight_count += 1
                    if on_case_complete and total_count > 0:
                        await _emit_case_progress(
                            callback=on_case_complete,
                            completed=completed_count,
                            total=total_count,
                            case_id=case_id,
                            in_flight=in_flight_count,
                            started=started_count,
                            failed=failed_count,
                            phase="started",
                        )
                case_input = normalize_user_input(getattr(case, "userInput", ""))
                case_failed = False
                with eval_tracer.start_as_current_span(
                    "evalshub.case_evaluation",
                    attributes={"evalshub.case_id": case_id},
                ):
                    try:
                        output = await asyncio.wait_for(
                            runner.run_case(case_input),
                            timeout=case_timeout_seconds,
                        )
                    except Exception as exc:  # noqa: BLE001
                        case_failed = True
                        # Never drop a case from the run. Return a deterministic error payload
                        # so EvalsHub still records and annotates this example.
                        output = _format_case_runtime_error(exc)
                        logger.exception(
                            "Brick eval case failed (brick=%s, case_id=%s). Recording error output for annotation.",
                            brick_name,
                            case_id,
                        )
                async with progress_lock:
                    if case_failed:
                        failed_count += 1
                    completed_count += 1
                    in_flight_count = max(in_flight_count - 1, 0)
                    if on_case_complete and total_count > 0:
                        await _emit_case_progress(
                            callback=on_case_complete,
                            completed=completed_count,
                            total=total_count,
                            case_id=case_id,
                            in_flight=in_flight_count,
                            started=started_count,
                            failed=failed_count,
                            phase="completed",
                        )
                if case_failed:
                    output = f"{output}\n(case_id={case_id})"
                return {"output": output}

        try:
            resolved_evaluator = await cls._resolve_evaluator(client=client, evaluator=evaluator)
            feedback_builder = await cls._maybe_await(
                create_feedback_builder(client=client, evaluator_id=resolved_evaluator.id)
            )
            async def throttled_feedback_builder(*args, **kwargs):
                async with evaluator_semaphore:
                    maybe = feedback_builder(*args, **kwargs)
                    if inspect.isawaitable(maybe):
                        return await maybe
                    return maybe

            throttled_feedback_builder.__name__ = getattr(
                feedback_builder,
                "__name__",
                "feedback_builder",
            )
            logger.info(
                "Brick eval: Using evaluator '%s' (slug=%s, id=%s)",
                getattr(resolved_evaluator, "name", "<unknown>"),
                getattr(resolved_evaluator, "slug", "<unknown>"),
                getattr(resolved_evaluator, "id", "<unknown>"),
            )

            # Use explicit cases (active only) if fetched successfully, otherwise fall back to dataset_id
            aevaluate_kwargs = {
                "client": client,
                "target": target_brick,
                "dataset_id": dataset_id,
                "evaluators": [throttled_feedback_builder],
                "run_name": run_name,
                "max_concurrency": pipeline_max_concurrency,
                "blocking": False,
                "tracer": eval_tracer,
                "metadata": {
                    "initiatedBy": "run_brick_evaluation_tool",
                    "brickName": brick_name,
                    "concurrency": {
                        "target_max_concurrency": target_max_concurrency,
                        "eval_evaluator_max_concurrency": evaluator_max_concurrency,
                        "pipeline_max_concurrency": pipeline_max_concurrency,
                    },
                    "evaluator": {
                        "id": str(getattr(resolved_evaluator, "id", "")),
                        "slug": str(getattr(resolved_evaluator, "slug", "")),
                        "name": str(getattr(resolved_evaluator, "name", "")),
                    },
                },
            }
            if cases:
                aevaluate_kwargs["cases"] = cases

            # Detach from the current OTel trace context before calling aevaluate
            # so that asyncio.create_task() inside the SDK captures a context with
            # no active span. Without this, every case's call_tile_chat HTTP request
            # inherits the parent traceparent header (via httpx auto-instrumentation),
            # causing all cases to share the same trace ID instead of each producing
            # its own independent trace.
            _empty_ctx = otel_trace.set_span_in_context(NonRecordingSpan(INVALID_SPAN_CONTEXT))
            _token = otel_context.attach(_empty_ctx)
            try:
                results = await aevaluate(**aevaluate_kwargs)
                await results.wait()
            finally:
                otel_context.detach(_token)
            summary = results.get_summary()
            await cls._mark_run_completed(
                client=client,
                run_id=summary.run_id,
                dataset_id=dataset_id,
            )
            return EvaluationRunResult(
                run_id=summary.run_id,
                total_cases=summary.total_cases,
                uploaded=summary.uploaded,
                failed=summary.failed,
                error_count=summary.error_count,
            )
        finally:
            await runner.close()

    @classmethod
    async def _mark_run_completed(
        cls,
        client: Any,
        run_id: str,
        dataset_id: str | None = None,
    ) -> None:
        if not run_id:
            return

        update_method = getattr(client, "update_run_status", None)
        if callable(update_method):
            try:
                kwargs: dict[str, Any] = {"run_id": run_id, "status": "completed"}
                if dataset_id:
                    kwargs["dataset_id"] = dataset_id
                response = update_method(**kwargs)
                if inspect.isawaitable(response):
                    await response
                logger.info("EvalsHub run %s marked completed", run_id)
                return
            except Exception as exc:  # noqa: BLE001
                logger.warning("Unable to mark EvalsHub run %s as completed: %s", run_id, exc)

        patch_method = getattr(client, "_patch", None)
        if not callable(patch_method):
            return

        if dataset_id:
            path = f"/v1/agents/{app_config.evalshub_agent_identifier}/datasets/{dataset_id}/runs/{run_id}"
        else:
            path = f"/v1/agents/{app_config.evalshub_agent_identifier}/runs/{run_id}"
        try:
            response = patch_method(path, json={"status": "completed"})
            if inspect.isawaitable(response):
                await response
            logger.info("EvalsHub run %s marked completed", run_id)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Unable to mark EvalsHub run %s as completed: %s", run_id, exc)

    @classmethod
    def _build_eval_tracer(cls):
        """Return a tracer that yields valid span/trace IDs for EvalHub SDK composite IDs."""
        from opentelemetry import trace as otel_trace

        tracer = otel_trace.get_tracer(__name__)
        if cls._is_tracer_recording(tracer):
            return tracer

        try:
            from opentelemetry.sdk.trace import TracerProvider

            provider = TracerProvider()
            fallback = provider.get_tracer("app.services.evalshub_service.eval_runtime")
            if cls._is_tracer_recording(fallback):
                if not cls._tracer_fallback_logged:
                    logger.warning(
                        "Eval tracer provider is non-recording; using dedicated SDK tracer "
                        "to avoid duplicate EvalHub trace IDs."
                    )
                    cls._tracer_fallback_logged = True
                return fallback
        except Exception as exc:  # noqa: BLE001
            logger.warning("Failed to initialize fallback eval tracer provider: %s", exc)

        return tracer

    @staticmethod
    def _is_tracer_recording(tracer: Any) -> bool:
        try:
            with tracer.start_as_current_span("evalshub.tracer_probe") as span:
                span_ctx = span.get_span_context()
                return bool(span.is_recording() and span_ctx.is_valid and span_ctx.trace_id and span_ctx.span_id)
        except Exception:  # noqa: BLE001
            return False

    @classmethod
    def generate_scorecard(cls, dataset_id: str, run_id: str) -> str:
        client = cls.get_client()
        run, traces, readiness_note = fetch_run_and_results_with_polling(
            client=client,
            dataset_id=dataset_id,
            run_id=run_id,
            timeout_seconds=75.0,
            poll_interval_seconds=2.0,
        )

        pass_count, fail_count, unevaluated_count, failed_trace_ids = summarize_trace_outcomes(traces)
        snapshots = build_trace_snapshots(traces)

        total_cases = len(traces)
        run_summary = getattr(run, "resultSummary", None)
        if run_summary and getattr(run_summary, "totalExamples", None) is not None:
            total_cases = max(total_cases, int(run_summary.totalExamples))

        if pass_count + fail_count == 0 and run_summary and getattr(run_summary, "passRate", None) is not None:
            pass_count = int(round(total_cases * float(run_summary.passRate)))
            fail_count = max(total_cases - pass_count, 0)

        pass_rate = (pass_count / total_cases * 100) if total_cases > 0 else 0.0
        trace_health = summarize_trace_health(snapshots)
        positives, improvements = build_trace_insights(snapshots, pass_count, fail_count, unevaluated_count)

        lines = [
            "### Evaluation Scorecard",
            f"- **Run ID:** {run_id}",
            f"- **Dataset ID:** {dataset_id}",
            f"- **Total Cases:** {total_cases}",
            f"- **Passed:** {pass_count}",
            f"- **Failed:** {fail_count}",
            f"- **Unevaluated:** {unevaluated_count}",
            f"- **Pass Rate:** {pass_rate:.2f}%",
        ]

        if readiness_note:
            lines.append(f"- **Data Readiness:** {readiness_note}")

        lines.extend(
            [
                "\n#### Trace Health",
                f"- **Traces Retrieved:** {trace_health['total']}",
                f"- **With Evaluations:** {trace_health['with_evaluations']}",
                f"- **With Prediction Output:** {trace_health['with_prediction']}",
                f"- **With Reference Output:** {trace_health['with_reference']}",
            ]
        )

        lines.append("\n#### What Went Well")
        lines.extend(f"- {item}" for item in positives)

        lines.append("\n#### Needs Improvement")
        lines.extend(f"- {item}" for item in improvements)

        lines.extend(
            [
                "\n#### Passed Case Samples",
                *format_snapshot_lines([s for s in snapshots if s.outcome == "pass"], limit=5),
                "\n#### Failed Case Samples",
                *format_snapshot_lines([s for s in snapshots if s.outcome == "fail"], limit=5),
                "\n#### Unevaluated Case Samples",
                *format_snapshot_lines([s for s in snapshots if s.outcome == "unevaluated"], limit=3),
            ]
        )

        if failed_trace_ids:
            lines.append("\n#### Failed Trace IDs")
            for trace_id in failed_trace_ids[:20]:
                lines.append(f"- `{trace_id}`")
            if len(failed_trace_ids) > 20:
                lines.append(f"- ... and {len(failed_trace_ids) - 20} more")

        return "\n".join(lines)

    @classmethod
    def generate_scorecard_structured(cls, dataset_id: str, run_id: str) -> dict[str, Any]:
        """Generate a structured scorecard for rich frontend rendering."""
        client = cls.get_client()
        run, traces, readiness_note = fetch_run_and_results_with_polling(
            client=client,
            dataset_id=dataset_id,
            run_id=run_id,
            timeout_seconds=75.0,
            poll_interval_seconds=2.0,
        )

        pass_count, fail_count, unevaluated_count, failed_trace_ids = summarize_trace_outcomes(traces)
        snapshots = build_trace_snapshots(traces)

        total_cases = len(traces)
        run_summary = getattr(run, "resultSummary", None)
        if run_summary and getattr(run_summary, "totalExamples", None) is not None:
            total_cases = max(total_cases, int(run_summary.totalExamples))

        if pass_count + fail_count == 0 and run_summary and getattr(run_summary, "passRate", None) is not None:
            pass_count = int(round(total_cases * float(run_summary.passRate)))
            fail_count = max(total_cases - pass_count, 0)

        pass_rate = (pass_count / total_cases) if total_cases > 0 else 0.0
        trace_health = summarize_trace_health(snapshots)
        positives, improvements = build_trace_insights(snapshots, pass_count, fail_count, unevaluated_count)

        failed_cases: list[dict[str, str]] = []
        for snapshot in snapshots:
            if snapshot.outcome == "fail":
                failed_cases.append(
                    {
                        "case_id": snapshot.case_id,
                        "user_input": snapshot.user_input[:500] if snapshot.user_input else "",
                        "expected": snapshot.reference_output[:500] if snapshot.reference_output else "",
                        "got": snapshot.prediction_output[:500] if snapshot.prediction_output else "",
                        "justification": (
                            snapshot.justifications[0]
                            if snapshot.justifications
                            else "Prediction does not match reference output"
                        ),
                    }
                )
                if len(failed_cases) >= 5:
                    break

        passed_cases: list[dict[str, str]] = []
        for snapshot in snapshots:
            if snapshot.outcome == "pass":
                passed_cases.append(
                    {
                        "case_id": snapshot.case_id,
                        "user_input": snapshot.user_input[:500] if snapshot.user_input else "",
                        "expected": snapshot.reference_output[:500] if snapshot.reference_output else "",
                        "got": snapshot.prediction_output[:500] if snapshot.prediction_output else "",
                    }
                )
                if len(passed_cases) >= 3:
                    break

        key_findings: list[str] = []
        if fail_count > 0 and fail_count == total_cases:
            key_findings.append(f"All {total_cases} test cases failed")
        elif fail_count > 0:
            key_findings.append(f"{fail_count} out of {total_cases} test cases failed")
        if pass_count > 0:
            key_findings.append(f"{pass_count} test cases passed successfully")

        failure_reasons: dict[str, int] = {}
        for snapshot in snapshots:
            if snapshot.outcome == "fail" and snapshot.justifications:
                reason = snapshot.justifications[0]
                failure_reasons[reason] = failure_reasons.get(reason, 0) + 1
        common_issues = sorted(failure_reasons.items(), key=lambda x: -x[1])[:3]

        recommendations: list[str] = []
        failed_snapshots = [s for s in snapshots if s.outcome == "fail"]

        data_access_keywords = ["clarify", "unable to", "cannot access", "not available", "missing", "no data"]
        data_access_issues: list[str] = []
        for snapshot in failed_snapshots:
            prediction = (snapshot.prediction_output or "").lower()
            if any(keyword in prediction for keyword in data_access_keywords):
                data_access_issues.append((snapshot.user_input or "")[:100])

        if data_access_issues:
            examples = ", ".join(set(data_access_issues[:3]))[:200]
            recommendations.append(
                "Data Access Issues: The brick appears to have trouble accessing certain metrics or data sources. "
                f"Examples: {examples}"
            )

        if any("does not match" in str(issue[0]).lower() for issue in common_issues):
            recommendations.append(
                "Output Format Mismatch: Even when data is retrieved, the format may not match the expected "
                "reference format. Consider aligning output structure with golden dataset expectations."
            )

        metric_keywords = ["metric", "midas", "query", "table", "column"]
        metric_issues = any(
            any(keyword in (snapshot.prediction_output or "").lower() for keyword in metric_keywords)
            for snapshot in failed_snapshots
        )
        if metric_issues and len(recommendations) < 4:
            recommendations.append(
                "Metric Availability: Some requested metrics may not be available in the data source "
                "or require different query approaches."
            )

        date_keywords = ["date", "time range", "period", "2025", "2026", "future"]
        date_issues = any(
            any(
                keyword in (snapshot.user_input or "").lower() or keyword in (snapshot.prediction_output or "").lower()
                for keyword in date_keywords
            )
            for snapshot in failed_snapshots
        )
        if date_issues and len(recommendations) < 4:
            recommendations.append(
                "Date Range Handling: Some queries involve date ranges that may not have data available yet "
                "or require specific date handling logic."
            )

        if pass_rate < 0.5 and not recommendations:
            recommendations.append(
                "Low Pass Rate: The brick's responses differ significantly from expected outputs. "
                "Review the brick logic and ensure it has access to required data sources."
            )

        if not recommendations and any("error" in str(snapshot.error_message or "").lower() for snapshot in failed_snapshots):
            recommendations.append(
                "Execution Errors: Some test cases encountered errors during execution. Check brick logs for details."
            )

        return {
            "summary": {
                "run_id": run_id,
                "dataset_id": dataset_id,
                "total_cases": total_cases,
                "passed": pass_count,
                "failed": fail_count,
                "unevaluated": unevaluated_count,
                "pass_rate": pass_rate,
            },
            "trace_health": trace_health,
            "insights": {
                "what_went_well": positives,
                "needs_improvement": improvements,
            },
            "key_findings": key_findings,
            "common_issues": [{"reason": reason, "count": count} for reason, count in common_issues],
            "recommendations": recommendations,
            "failed_cases": failed_cases,
            "passed_cases": passed_cases,
            "failed_trace_ids": failed_trace_ids[:20],
            "readiness_note": readiness_note,
        }


class BrickTargetRunner:
    """Executes eval cases through the same tile chat endpoint path used by frontend chat."""
    _MAX_RETRIES = 1
    _INITIAL_RETRY_DELAY_SECONDS = 1.0
    _UNSUPPORTED_ANTHROPIC_MODEL_TOKENS = (
        "claude-3-5-sonnet-20240620",
        "claude-3-5-sonnet-20241022",
        "claude-3-7-sonnet-20250219",
    )
    _ANTHROPIC_FALLBACK_MODEL_CANDIDATES = (
        "global.anthropic.claude-sonnet-4-6",
        "us.anthropic.claude-sonnet-4-5-20250929-v1:0",
        "us.anthropic.claude-sonnet-4-20250514-v1:0",
    )

    def __init__(
        self,
        agent_name: str,
        runnable_config: dict[str, Any] | None,
        tile_config: dict[str, Any],
        config_overrides: dict[str, Any] | None = None,
    ):
        self.agent_name = agent_name
        self._runnable_config = runnable_config
        self._tile_config = tile_config
        self._config_overrides = config_overrides or {}

    @classmethod
    async def create(
        cls,
        brick_name: str,
        runnable_config: dict[str, Any] | None = None,
        config_overrides: dict[str, Any] | None = None,
    ) -> "BrickTargetRunner":
        from app.tools.tile_tools import list_available_tiles

        agent_name = resolve_agent_name(brick_name)

        raw_tiles = await list_available_tiles.ainvoke({"config": runnable_config})
        tiles_payload = parse_tool_json_payload(raw_tiles, "list_available_tiles")
        available_tiles = tiles_payload.get("available_tiles", [])
        if not isinstance(available_tiles, list):
            raise TypeError("list_available_tiles returned invalid tile list payload.")

        tile_config = next(
            (tile for tile in available_tiles if str(tile.get("name", "")).strip().lower() == agent_name),
            None,
        )
        if not tile_config:
            raise ValueError(
                f"Tile '{agent_name}' not found in list_available_tiles. "
                "Ensure the tile is available to the current user."
            )

        return cls(
            agent_name=agent_name,
            runnable_config=runnable_config,
            tile_config=tile_config,
            config_overrides=config_overrides,
        )

    async def run_case(self, user_input: Any) -> str:
        last_error: Exception | None = None
        for attempt in range(self._MAX_RETRIES + 1):
            try:
                return await self._run_case_once(user_input)
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                if attempt >= self._MAX_RETRIES or not _is_retryable_case_error(exc):
                    raise
                delay = self._INITIAL_RETRY_DELAY_SECONDS * (2 ** attempt)
                logger.warning(
                    "Brick eval case retrying after transient failure (agent=%s, attempt=%d/%d, delay=%.1fs): %s",
                    self.agent_name,
                    attempt + 1,
                    self._MAX_RETRIES + 1,
                    delay,
                    exc,
                )
                await asyncio.sleep(delay)

        if last_error:
            raise last_error
        raise ValueError(f"Tile execution failed for '{self.agent_name}' with unknown error.")

    async def _run_case_once(self, user_input: Any) -> str:
        from app.tools.tile_tools import call_tile_chat

        # _build_tile_chat_payload already injects self._runnable_config as the "config"
        # key so the underlying function receives auth_session_id correctly.
        #
        # We call .coroutine() directly instead of .ainvoke() because ainvoke runs
        # through LangChain's callback/config machinery which detaches the current
        # OTel context, preventing HTTPXClientInstrumentor from propagating
        # traceparent to the sub-agent HTTP request. Calling the coroutine directly
        # keeps the evalshub.case_evaluation span active so the sub-agent's spans
        # appear as children of the evaluation trace in EvalHub.
        request_payload = self._build_tile_chat_payload(user_input)
        raw_response = await call_tile_chat.coroutine(**request_payload)
        response_payload = parse_tool_json_payload(raw_response, "call_tile_chat")

        if not response_payload.get("success"):
            detail = response_payload.get("detail") or response_payload.get("error") or raw_response
            raise ValueError(f"Tile execution failed for '{self.agent_name}': {detail}")

        output = str(response_payload.get("message", "") or "").strip()
        if output:
            return output

        events = response_payload.get("events")
        if isinstance(events, list):
            for event in reversed(events):
                if isinstance(event, dict) and event.get("type") == "final":
                    content = event.get("content")
                    if isinstance(content, str) and content.strip():
                        return content

            # Fallback: recover latest textual response even when final event is missing.
            for event in reversed(events):
                if not isinstance(event, dict):
                    continue
                event_type = str(event.get("type", ""))
                if event_type != "agent_response":
                    continue
                content = _event_content_to_text(event.get("content"))
                if content:
                    return content

            notification = _extract_error_notification(events)
            if notification:
                raise ValueError(
                    "Tile execution returned a system notification instead of a model response "
                    f"(error_type={notification['error_type'] or 'unknown'}, "
                    f"notification_type={notification['notification_type'] or 'unknown'}): "
                    f"{notification['message']}"
                )

        raise ValueError(f"Tile execution produced an empty response for '{self.agent_name}'.")

    def _build_tile_chat_payload(self, user_input: Any) -> dict[str, Any]:
        input_text = normalize_user_input(user_input)
        model_config = self._tile_config.get("model_config", {}) or {}
        mcp_config = self._tile_config.get("mcp_config", {}) or {}
        temperature_config = self._tile_config.get("temperature_config", {}) or {}
        thinking_config = self._tile_config.get("extended_thinking_config", {}) or {}

        overrides = self._config_overrides
        provider = str(overrides.get("llm_provider") or model_config.get("effective_llm_provider", "anthropic"))
        effective_model = overrides.get("model") or model_config.get("effective_model")
        effective_model = self._normalize_eval_model(provider, effective_model)

        payload: dict[str, Any] = {
            "agent_type": self.agent_name,
            "user_input": input_text,
            "session_id": f"evalshub_{uuid.uuid4().hex}",
            "user_id": "evalshub_runner",
            "title": str(self._tile_config.get("app_name") or self.agent_name),
            "llm_provider": provider,
            "temperature": float(
                overrides.get("temperature")
                if overrides.get("temperature") is not None
                else temperature_config.get("effective_temperature", 0.0)
            ),
            "enabled_mcps": ",".join(
                mcp for mcp in (mcp_config.get("effective_enabled_mcps") or []) if isinstance(mcp, str)
            )
            or None,
            "mcp_ranking": (
                json.dumps(mcp_config.get("mcp_ranking"))
                if mcp_config.get("mcp_ranking") is not None
                else None
            ),
            "tool_selections": (
                json.dumps(mcp_config.get("tool_selections"))
                if mcp_config.get("tool_selections") is not None
                else None
            ),
            "enable_extended_thinking": bool(
                overrides.get("enable_extended_thinking")
                if overrides.get("enable_extended_thinking") is not None
                else thinking_config.get("effective_enable_extended_thinking", False)
            ),
            "thinking_budget_tokens": (
                overrides.get("thinking_budget_tokens")
                or thinking_config.get("effective_thinking_budget_tokens")
            ),
            "system_prompt_override": overrides.get("system_prompt") or None,
            "config": self._runnable_config,
        }

        if effective_model:
            if provider == "openai":
                payload["openai_model"] = effective_model
            elif provider == "anthropic":
                payload["anthropic_model"] = effective_model
            elif provider == "google":
                payload["google_model"] = effective_model
            elif provider == "azure_ai":
                payload["azure_ai_model"] = effective_model

        # Remove null values to let downstream defaults apply naturally.
        return {key: value for key, value in payload.items() if value is not None}

    def _normalize_eval_model(
        self,
        provider: str,
        requested_model: Any,
    ) -> Any:
        """Normalize eval model selections to supported runtime models."""
        model = str(requested_model).strip() if requested_model is not None else ""
        provider_models = EnterpriseGPTModelCatalogService.get_supported_models_by_provider().get(
            str(provider).strip(),
            [],
        )

        normalized = EnterpriseGPTModelCatalogService.normalize_supported_model(
            str(provider).strip(),
            model or None,
            provider_models,
        )

        if normalized and normalized != model:
            logger.warning(
                "Brick eval: model '%s' is unsupported or unavailable for provider '%s'; "
                "falling back to '%s' for agent=%s",
                model or "<empty>",
                provider,
                normalized,
                self.agent_name,
            )

        return normalized or requested_model

    async def close(self) -> None:
        # Tile execution is done via HTTP endpoint calls; no persistent local client to close.
        return None


def parse_tool_json_payload(raw_payload: Any, tool_name: str) -> dict[str, Any]:
    if isinstance(raw_payload, dict):
        return raw_payload

    if isinstance(raw_payload, str):
        try:
            parsed = json.loads(raw_payload)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"{tool_name} returned non-JSON payload: {raw_payload[:200]}"
            ) from exc

        if isinstance(parsed, dict):
            return parsed
        raise ValueError(
            f"{tool_name} returned JSON but not an object payload: {type(parsed).__name__}"
        )
    raise TypeError(
        f"{tool_name} returned unsupported payload type: {type(raw_payload).__name__}"
    )


def resolve_agent_name(brick_name: str) -> str:
    """Resolve a user-provided brick name to an internal agent name."""
    if not brick_name or not brick_name.strip():
        raise ValueError("brick_name is required")

    raw = brick_name.strip()
    normalized = raw.lower().replace("-", "_").replace(" ", "_")

    candidates = [raw, normalized]
    display_match = agent_service.get_agent_name_by_app_name(raw)
    if display_match:
        candidates.append(display_match)

    for candidate in candidates:
        if candidate and agent_service.exists(candidate):
            return candidate

    raise ValueError(
        f"Unknown brick '{brick_name}'. Use a valid agent name or tile display name."
    )


def normalize_user_input(user_input: Any) -> str:
    if isinstance(user_input, str):
        return user_input
    if isinstance(user_input, (dict, list)):
        return json.dumps(user_input, ensure_ascii=True)
    return str(user_input)


def extract_agent_text_output(result: Any) -> str:
    """Extract readable assistant text from LangGraph invoke output."""
    if isinstance(result, dict):
        messages = result.get("messages")
        if isinstance(messages, list) and messages:
            return _message_to_text(messages[-1])

    if isinstance(result, BaseMessage):
        return _message_to_text(result)

    return str(result)


def _message_to_text(message: Any) -> str:
    if isinstance(message, AIMessage) or isinstance(message, BaseMessage):
        content = message.content
    else:
        content = getattr(message, "content", None)

    if isinstance(content, str):
        return content

    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                text_part = item.get("text")
                if isinstance(text_part, str):
                    parts.append(text_part)
        if parts:
            return "\n".join(parts)

    return str(content)


def _event_content_to_text(content: Any) -> str:
    """Extract readable text from event payload content."""
    if isinstance(content, str):
        return content.strip()

    if isinstance(content, dict):
        parts = content.get("parts", [])
        if isinstance(parts, list):
            text_parts: list[str] = []
            for part in parts:
                if isinstance(part, str):
                    text_parts.append(part)
                elif isinstance(part, dict):
                    text = part.get("text")
                    if isinstance(text, str) and text.strip():
                        text_parts.append(text.strip())
            if text_parts:
                return "\n".join(text_parts)

    return ""


def _extract_error_notification(events: list[Any]) -> dict[str, str] | None:
    """Extract latest warning/error system notification from event list."""
    for event in reversed(events):
        if not isinstance(event, dict) or event.get("type") != "system_notification":
            continue

        notification_type = str(event.get("notification_type", "") or "").strip().lower()
        error_type = str(event.get("error_type", "") or "").strip().lower()
        message = _event_content_to_text(event.get("content"))
        if not message and isinstance(event.get("content"), str):
            message = str(event.get("content")).strip()
        error_detail = str(event.get("error_detail", "") or "").strip()

        temporary_issue = "temporary processing issue" in message.lower()
        # Treat explicit warning/error notifications as failures. Also treat the
        # generic temporary issue text as an execution failure even when metadata
        # is missing from transformed events.
        if notification_type not in {"warning", "error"} and not error_type and not temporary_issue:
            continue

        if not message:
            message = "No error message provided by downstream tile."

        return {
            "notification_type": notification_type,
            "error_type": error_type,
            "message": message,
            "error_detail": error_detail,
        }
    return None


async def _emit_case_progress(
    callback: Any,
    completed: int,
    total: int,
    case_id: str,
    in_flight: int,
    started: int,
    failed: int,
    phase: str,
) -> None:
    """Emit case progress while keeping backward compatibility with old callback signatures."""
    if callback is None:
        return

    try:
        await callback(
            completed,
            total,
            case_id,
            in_flight,
            started=started,
            failed=failed,
            phase=phase,
        )
    except TypeError:
        await callback(completed, total, case_id, in_flight)


def _format_case_runtime_error(exc: Exception) -> str:
    message = str(exc).strip()
    if not message:
        message = f"{type(exc).__name__}: No error details provided."
    message = message[:500]
    return (
        "[EVAL_CASE_RUNTIME_ERROR]\n"
        f"type={type(exc).__name__}\n"
        f"detail={message}"
    )


def _is_retryable_case_error(exc: Exception) -> bool:
    """Heuristic check for transient errors worth retrying once."""
    message = str(exc).lower()
    retry_tokens = [
        "temporary",
        "temporarily unavailable",
        "timeout",
        "timed out",
        "processing issue",
        "model_error",
        "network",
        "connection",
        "rate limit",
        "429",
        "500",
        "502",
        "503",
        "504",
    ]
    return any(token in message for token in retry_tokens)


def _coerce_positive_int(value: Any, default: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return parsed if parsed > 0 else default


def summarize_trace_outcomes(traces: list[Any]) -> tuple[int, int, int, list[str]]:
    passed = 0
    failed = 0
    unevaluated = 0
    failed_trace_ids: list[str] = []

    for trace in traces:
        outcome = infer_trace_pass_fail(trace)
        trace_id = safe_str(resolve_field(trace, [["id"], ["traceId"], ["trace_id"]])) or "unknown"

        if outcome is True:
            passed += 1
        elif outcome is False:
            failed += 1
            failed_trace_ids.append(trace_id)
        else:
            unevaluated += 1

    return passed, failed, unevaluated, failed_trace_ids


def fetch_run_and_results_with_polling(
    client: Any,
    dataset_id: str,
    run_id: str,
    timeout_seconds: float = 75.0,
    poll_interval_seconds: float = 2.0,
) -> tuple[Any, list[Any], str | None]:
    deadline = time.monotonic() + max(timeout_seconds, 1.0)
    latest_run: Any = None
    latest_traces: list[Any] = []
    last_error: Exception | None = None

    while True:
        run_error: Exception | None = None
        traces_error: Exception | None = None

        try:
            latest_run = client.get_run(dataset_id=dataset_id, run_id=run_id)
        except Exception as exc:  # noqa: BLE001
            run_error = exc
            last_error = exc

        try:
            traces = client.get_run_results(dataset_id=dataset_id, run_id=run_id)
            latest_traces = traces or []
        except Exception as exc:  # noqa: BLE001
            traces_error = exc
            last_error = exc

        if run_error is None and traces_error is None:
            if _is_results_ready(latest_run, latest_traces):
                return latest_run, latest_traces, None
        elif not _is_retryable_evalshub_error(run_error or traces_error):
            raise (run_error or traces_error)  # type: ignore[misc]

        if time.monotonic() >= deadline:
            break
        time.sleep(max(poll_interval_seconds, 0.1))

    if latest_run is None and last_error:
        raise last_error

    run_status = str(getattr(latest_run, "status", "") or "").strip() or "unknown"
    readiness_note = (
        "Run results are still syncing. "
        f"Latest status: `{run_status}`. Partial results shown; retry shortly for final totals."
    )
    return latest_run, latest_traces, readiness_note


def _is_results_ready(run: Any, traces: list[Any]) -> bool:
    if traces:
        return True

    status = str(getattr(run, "status", "") or "").strip().lower()
    run_summary = getattr(run, "resultSummary", None)
    total_examples = safe_int(getattr(run_summary, "totalExamples", None))
    uploaded_examples = safe_int(getattr(run_summary, "uploadedExamples", None))
    failed_examples = safe_int(getattr(run_summary, "failedExamples", None))
    done_examples = safe_int(getattr(run_summary, "doneExamples", None))

    if total_examples == 0:
        return status in {"completed", "complete", "finished"}

    counters = [value for value in [uploaded_examples, failed_examples, done_examples] if value is not None]
    if counters and total_examples is not None:
        return max(counters) >= total_examples

    return status in {"completed", "complete", "finished"} and total_examples is not None


def _is_retryable_evalshub_error(exc: Exception | None) -> bool:
    if exc is None:
        return False

    message = str(exc).lower()
    retry_tokens = [
        "timeout",
        "timed out",
        "read timed out",
        "temporarily unavailable",
        "connection reset",
        "connection aborted",
        "service unavailable",
        "bad gateway",
        "gateway timeout",
        "502",
        "503",
        "504",
    ]
    return any(token in message for token in retry_tokens)


def build_trace_snapshots(traces: list[Any]) -> list[TraceSnapshot]:
    snapshots: list[TraceSnapshot] = []
    for trace in traces:
        outcome_raw = infer_trace_pass_fail(trace)
        outcome = "unevaluated"
        if outcome_raw is True:
            outcome = "pass"
        elif outcome_raw is False:
            outcome = "fail"

        selected_values, numeric_scores, justifications = extract_feedback_fields(trace)
        snapshot = TraceSnapshot(
            trace_id=safe_str(resolve_field(trace, [["id"], ["traceId"], ["trace_id"]])) or "unknown",
            case_id=safe_str(resolve_field(trace, [["caseId"], ["case_id"], ["case", "id"]])) or "unknown",
            outcome=outcome,
            user_input=safe_str(
                resolve_field(
                    trace,
                    [["userInput"], ["user_input"], ["input"], ["case", "userInput"], ["case", "user_input"]],
                )
            ),
            reference_output=safe_str(
                resolve_field(
                    trace,
                    [
                        ["referenceOutput"],
                        ["reference_output"],
                        ["expectedOutput"],
                        ["case", "referenceOutput"],
                        ["case", "reference_output"],
                    ],
                )
            ),
            prediction_output=extract_prediction_text(trace),
            numeric_score=(sum(numeric_scores) / len(numeric_scores)) if numeric_scores else None,
            selected_values=selected_values,
            justifications=justifications,
            error_message=safe_str(resolve_field(trace, [["error"], ["errorMessage"], ["failureReason"]])),
        )
        snapshots.append(snapshot)
    return snapshots


def summarize_trace_health(snapshots: list[TraceSnapshot]) -> dict[str, int]:
    return {
        "total": len(snapshots),
        "with_evaluations": sum(1 for s in snapshots if s.selected_values or s.numeric_score is not None),
        "with_prediction": sum(1 for s in snapshots if bool(s.prediction_output.strip())),
        "with_reference": sum(1 for s in snapshots if bool(s.reference_output.strip())),
    }


def build_trace_insights(
    snapshots: list[TraceSnapshot],
    pass_count: int,
    fail_count: int,
    unevaluated_count: int,
) -> tuple[list[str], list[str]]:
    if not snapshots:
        return (
            ["Run is created and metadata is available."],
            ["No trace rows retrieved yet. Retry scorecard in a short while to analyze case-level behavior."],
        )

    passed = [s for s in snapshots if s.outcome == "pass"]
    failed = [s for s in snapshots if s.outcome == "fail"]
    positives: list[str] = []
    improvements: list[str] = []

    positives.append(f"{pass_count} cases passed evaluator checks.")
    if passed:
        exact_matches = sum(
            1
            for s in passed
            if normalize_text(s.prediction_output) and normalize_text(s.prediction_output) == normalize_text(s.reference_output)
        )
        if exact_matches:
            positives.append(f"{exact_matches} passing cases had exact text matches against reference outputs.")
        avg_pass_score = average([s.numeric_score for s in passed if s.numeric_score is not None])
        if avg_pass_score is not None:
            positives.append(f"Average score on passing cases is {avg_pass_score:.2f}.")

    if fail_count > 0:
        improvements.append(f"{fail_count} cases failed evaluator checks.")
    if unevaluated_count > 0:
        improvements.append(f"{unevaluated_count} cases have no clear pass/fail signal yet.")

    empty_predictions = sum(1 for s in snapshots if not normalize_text(s.prediction_output))
    if empty_predictions:
        improvements.append(f"{empty_predictions} traces returned empty or missing prediction output.")

    mismatch_count = sum(
        1
        for s in failed
        if normalize_text(s.reference_output) and normalize_text(s.prediction_output)
        and normalize_text(s.reference_output) != normalize_text(s.prediction_output)
    )
    if mismatch_count:
        improvements.append(
            f"{mismatch_count} failed traces look like reference/prediction content mismatches."
        )

    top_fail_reasons = top_failure_reasons(failed, limit=3)
    for reason, count in top_fail_reasons:
        improvements.append(f"Common failure reason ({count}): {reason}")

    if len(improvements) == 0:
        improvements.append("No dominant failure pattern detected from available trace metadata.")

    return positives, improvements


def format_snapshot_lines(snapshots: list[TraceSnapshot], limit: int) -> list[str]:
    if not snapshots:
        return ["- None"]

    lines: list[str] = []
    for snapshot in snapshots[:limit]:
        score_text = f"{snapshot.numeric_score:.2f}" if snapshot.numeric_score is not None else "n/a"
        selection_text = ",".join(snapshot.selected_values) if snapshot.selected_values else "n/a"
        line = (
            f"- Trace `{snapshot.trace_id}` (case `{snapshot.case_id}`) | score={score_text} | "
            f'labels={selection_text} | input="{truncate(snapshot.user_input, 120)}" | '
            f'prediction="{truncate(snapshot.prediction_output, 120)}" | '
            f'reference="{truncate(snapshot.reference_output, 120)}"'
        )
        if snapshot.error_message:
            line += f' | error="{truncate(snapshot.error_message, 120)}"'
        lines.append(line)

    if len(snapshots) > limit:
        lines.append(f"- ... and {len(snapshots) - limit} more")

    return lines


def top_failure_reasons(failed_snapshots: list[TraceSnapshot], limit: int = 3) -> list[tuple[str, int]]:
    reason_counter: Counter[str] = Counter()
    for snapshot in failed_snapshots:
        reasons = snapshot.justifications or []
        if not reasons:
            reason_counter["No evaluator justification provided."] += 1
            continue
        for reason in reasons:
            reason_counter[truncate(reason.strip(), 180)] += 1
    return reason_counter.most_common(limit)


def extract_feedback_fields(trace: Any) -> tuple[list[str], list[float], list[str]]:
    evaluations = resolve_field(trace, [["evaluations"]]) or []
    if not isinstance(evaluations, list):
        evaluations = []
    selected_values: list[str] = []
    numeric_scores: list[float] = []
    justifications: list[str] = []

    for feedback in evaluations:
        selected_from_feedback = resolve_field(feedback, [["selectedValues"], ["selected_values"]]) or []
        for value in selected_from_feedback:
            selected_values.append(str(value))

        numeric_score = resolve_field(feedback, [["numericScore"], ["numeric_score"]])
        if numeric_score is not None:
            try:
                numeric_scores.append(float(numeric_score))
            except (TypeError, ValueError):
                pass

        justification = safe_str(resolve_field(feedback, [["justification"], ["reason"]]))
        if justification:
            justifications.append(justification)

    deduped_selected_values = sorted({value.strip().lower() for value in selected_values if value.strip()})
    return deduped_selected_values, numeric_scores, justifications


def extract_prediction_text(trace: Any) -> str:
    prediction = resolve_field(trace, [["prediction"], ["agentOutput"], ["output"], ["response"]])
    if isinstance(prediction, dict):
        output_candidate = resolve_field(prediction, [["output"], ["text"], ["content"], ["answer"]])
        return safe_str(output_candidate or prediction)
    return safe_str(prediction)


def resolve_field(data: Any, candidate_paths: list[list[str]]) -> Any:
    for path in candidate_paths:
        value = resolve_nested_value(data, path)
        if value not in (None, ""):
            return value
    return None


def resolve_nested_value(data: Any, path: list[str]) -> Any:
    current = data
    for key in path:
        if isinstance(current, dict):
            current = current.get(key)
        else:
            current = getattr(current, key, None)
        if current is None:
            return None
    return current


def safe_str(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=True)
    return str(value).strip()


def safe_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def average(values: list[float]) -> float | None:
    if not values:
        return None
    return sum(values) / len(values)


def normalize_text(value: str) -> str:
    return " ".join(value.strip().lower().split())


def truncate(text: str, limit: int) -> str:
    cleaned = " ".join((text or "").strip().split())
    if len(cleaned) <= limit:
        return cleaned
    return f"{cleaned[: max(limit - 3, 0)]}..."


def infer_trace_pass_fail(trace: Any) -> bool | None:
    evaluations = resolve_field(trace, [["evaluations"]]) or []
    if not isinstance(evaluations, list):
        evaluations = []
    if not evaluations:
        return None

    saw_pass = False
    saw_fail = False
    numeric_scores: list[float] = []

    for feedback in evaluations:
        numeric_score = resolve_field(feedback, [["numericScore"], ["numeric_score"]])
        if numeric_score is not None:
            try:
                numeric_scores.append(float(numeric_score))
            except (TypeError, ValueError):
                pass

        selected_values = resolve_field(feedback, [["selectedValues"], ["selected_values"]]) or []
        for value in selected_values:
            lowered = str(value).strip().lower()
            if lowered in {"pass", "passed", "success"}:
                saw_pass = True
            if lowered in {"fail", "failed", "error"}:
                saw_fail = True

    if saw_fail:
        return False
    if saw_pass:
        return True
    if numeric_scores:
        avg_score = sum(numeric_scores) / len(numeric_scores)
        return avg_score >= 0.5

    return None

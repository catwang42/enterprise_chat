"""
Brick execution service for custom UI execution.

Orchestrates brick execution for form-based UIs and delegates eval runs to EvalsHubService.
"""

import asyncio
import logging
import uuid
from collections.abc import AsyncGenerator
from typing import Any

from app.services.cache_service import RedisCache
from app.services.evals_options_provider import EvalsOptionsProvider
from app.services.evalshub_service import EvalsHubService
from app.services.enterprisegpt_model_catalog_service import EnterpriseGPTModelCatalogService

_evals_cache = RedisCache(cache_prefix="eval_run:", ttl_seconds=86400)

logger = logging.getLogger(__name__)


class BrickExecutionService:
    """Service for executing bricks via custom UI interfaces."""

    @classmethod
    async def execute(
        cls,
        brick_name: str,
        parameters: dict[str, Any],
        runnable_config: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Execute a brick with given parameters (non-streaming)."""
        if brick_name == "evals_agent":
            config_overrides = parameters.pop("config_overrides", None)
            return await cls._execute_evals(parameters, runnable_config, config_overrides)
        raise ValueError(f"Unsupported brick: {brick_name}")

    @classmethod
    async def execute_streaming(
        cls,
        brick_name: str,
        parameters: dict[str, Any],
        runnable_config: dict[str, Any] | None = None,
    ) -> AsyncGenerator[dict[str, Any], None]:
        """Execute a brick and stream progress updates."""
        if brick_name == "evals_agent":
            config_overrides = parameters.pop("config_overrides", None)
            async for event in cls._execute_evals_streaming(
                parameters,
                runnable_config,
                config_overrides,
            ):
                yield event
            return
        yield {"type": "error", "data": {"error": f"Unsupported brick: {brick_name}"}}

    @classmethod
    async def get_brick_config(
        cls,
        brick_name: str,
        runnable_config: dict[str, Any] | None = None,
        username: str | None = None,
    ) -> "BrickConfigResponse":
        """Fetch the current effective configuration for a brick."""
        from app.routes.brick_ui import (
            BrickConfigResponse,
            BrickExtendedThinkingConfig,
            BrickModelConfig,
            BrickTemperatureConfig,
        )
        from app.routes.system_prompts import get_effective_prompt_content
        from app.services.agent_service import agent_service
        from app.services.evalshub_service import BrickTargetRunner, resolve_agent_name
        from app.storage.connection import SessionLocal
        from app.storage.system_prompt_repository import SystemPromptOverrideRepository

        agent_name = resolve_agent_name(brick_name)

        runner = await BrickTargetRunner.create(
            brick_name=brick_name,
            runnable_config=runnable_config,
        )
        tile_config = runner._tile_config

        model_cfg = tile_config.get("model_config", {}) or {}
        temp_cfg = tile_config.get("temperature_config", {}) or {}
        thinking_cfg = tile_config.get("extended_thinking_config", {}) or {}

        system_prompt = ""
        try:
            db = SessionLocal()
            try:
                repo = SystemPromptOverrideRepository(db)
                system_prompt, _ = get_effective_prompt_content(agent_name, repo, username)
            finally:
                db.close()
        except Exception:  # noqa: BLE001
            logger.warning("Could not fetch system prompt for brick=%s", brick_name, exc_info=True)

        display_name = agent_service.get_display_name(agent_name) or agent_name

        fallback_models_by_provider = EnterpriseGPTModelCatalogService.get_supported_models_by_provider()

        catalog_models_by_provider = await EnterpriseGPTModelCatalogService.get_models_by_provider()
        available_providers = [
            str(p).strip()
            for p in (model_cfg.get("available_llm_providers", []) or fallback_models_by_provider.keys())
            if str(p).strip()
        ]
        available_providers = list(dict.fromkeys(available_providers))

        effective_provider = str(model_cfg.get("effective_llm_provider", "anthropic")).strip() or "anthropic"
        effective_model = str(model_cfg.get("effective_model", "")).strip()
        if effective_provider not in available_providers:
            available_providers.append(effective_provider)

        models_by_provider: dict[str, list[str]] = {}
        for provider in available_providers:
            merged = cls._merge_unique_model_lists(
                catalog_models_by_provider.get(provider, []),
                fallback_models_by_provider.get(provider, []),
            )
            if provider == effective_provider and effective_model:
                merged = cls._merge_unique_model_lists([effective_model], merged)
            models_by_provider[provider] = merged

        effective_model = EnterpriseGPTModelCatalogService.normalize_supported_model(
            effective_provider,
            effective_model,
            models_by_provider.get(effective_provider, []),
        ) or effective_model

        effective_models = models_by_provider.get(effective_provider, [])
        if not effective_models and effective_model:
            effective_models = [effective_model]
            models_by_provider[effective_provider] = effective_models

        return BrickConfigResponse(
            brick_name=agent_name,
            display_name=display_name,
            model=BrickModelConfig(
                llm_provider=effective_provider,
                model=effective_model,
                is_locked=model_cfg.get("is_locked", False),
                available_models=effective_models,
                available_providers=available_providers,
                models_by_provider=models_by_provider,
            ),
            temperature=BrickTemperatureConfig(
                temperature=float(temp_cfg.get("effective_temperature", 0.0)),
                min=float(temp_cfg.get("min_temperature", 0.0)),
                max=float(temp_cfg.get("max_temperature", 2.0)),
                is_locked=temp_cfg.get("is_locked", False),
            ),
            extended_thinking=BrickExtendedThinkingConfig(
                enabled=bool(thinking_cfg.get("effective_enable_extended_thinking", False)),
                budget_tokens=int(thinking_cfg.get("effective_thinking_budget_tokens") or 10000),
                min_budget_tokens=int(thinking_cfg.get("min_thinking_budget_tokens", 1000)),
                max_budget_tokens=int(thinking_cfg.get("max_thinking_budget_tokens", 100000)),
                is_locked=thinking_cfg.get("is_locked", False),
            ),
            system_prompt=system_prompt,
        )

    @staticmethod
    def _merge_unique_model_lists(*model_lists: list[str]) -> list[str]:
        merged: list[str] = []
        seen: set[str] = set()
        for model_list in model_lists:
            for model in model_list:
                model_name = str(model).strip()
                if not model_name:
                    continue
                if model_name in seen:
                    continue
                seen.add(model_name)
                merged.append(model_name)
        return merged

    @classmethod
    def get_evals_session(cls, eval_session_id: str) -> dict[str, Any] | None:
        """Return persisted eval run state by eval_session_id, or None if not found."""
        return _evals_cache.get(eval_session_id)

    @classmethod
    async def get_options(
        cls,
        brick_name: str,
        field: str,
        runnable_config: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Get dynamic dropdown options for a brick form field."""
        if brick_name == "evals_agent":
            return await EvalsOptionsProvider.get_options(
                field,
                runnable_config=runnable_config,
            )
        raise ValueError(f"Unsupported brick: {brick_name}")

    @classmethod
    async def _execute_evals(
        cls,
        parameters: dict[str, Any],
        runnable_config: dict[str, Any] | None = None,
        config_overrides: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        target_brick = parameters.get("target_brick")
        dataset_name = parameters.get("dataset_name")
        run_name = parameters.get("run_name")
        max_concurrency = parameters.get("max_concurrency", 3)

        if not target_brick:
            raise ValueError("target_brick is required")
        if not dataset_name:
            raise ValueError("dataset_name is required")

        if not run_name:
            run_name = f"eval-{target_brick}-{uuid.uuid4().hex[:8]}"

        logger.info(
            "Evals execution: target_brick=%s, dataset=%s, run_name=%s, overrides=%s",
            target_brick,
            dataset_name,
            run_name,
            list(config_overrides.keys()) if config_overrides else [],
        )

        dataset_id = EvalsHubService.get_dataset_id_by_name(dataset_name)

        result = await EvalsHubService.run_brick_evaluation(
            dataset_id=dataset_id,
            brick_name=target_brick,
            run_name=run_name,
            max_concurrency=max_concurrency,
            runnable_config=runnable_config,
            config_overrides=config_overrides,
        )

        scorecard_data = EvalsHubService.generate_scorecard_structured(dataset_id, result.run_id)

        return {
            "run_id": result.run_id,
            "total_cases": result.total_cases,
            "passed": scorecard_data["summary"]["passed"],
            "failed": scorecard_data["summary"]["failed"],
            "pass_rate": scorecard_data["summary"]["pass_rate"],
            "dataset_id": dataset_id,
            "target_brick": target_brick,
            "scorecard": scorecard_data,
        }

    @staticmethod
    async def _persist_eval_completion(
        eval_task: "asyncio.Task[Any]",
        eval_session_id: str,
        dataset_id: str,
        target_brick: str,
        dataset_name: str,
        run_name: str,
        config_overrides: dict[str, Any] | None,
    ) -> None:
        """Persist eval completion to Redis regardless of SSE connection state.

        Runs as an independent asyncio task so a client disconnect (refresh) doesn't
        prevent the cache from being updated — the polling frontend needs this to
        transition from 'running' to 'complete' and show results.
        """
        try:
            result = await asyncio.shield(eval_task)
            scorecard_data = EvalsHubService.generate_scorecard_structured(dataset_id, result.run_id)
            pass_rate = scorecard_data["summary"]["pass_rate"]
            final_data = {
                "run_id": result.run_id,
                "total_cases": result.total_cases,
                "passed": scorecard_data["summary"]["passed"],
                "failed": scorecard_data["summary"]["failed"],
                "pass_rate": pass_rate,
                "dataset_id": dataset_id,
                "target_brick": target_brick,
                "dataset_name": dataset_name,
                "run_name": run_name,
                "config_overrides": config_overrides,
                "scorecard": scorecard_data,
            }
            _evals_cache.set(eval_session_id, {"status": "complete", **final_data})
        except Exception as exc:
            logger.warning("Evals persist task error for session %s: %s", eval_session_id, exc)
            _evals_cache.set(eval_session_id, {"status": "failed", "error": str(exc)})

    @classmethod
    async def _execute_evals_streaming(
        cls,
        parameters: dict[str, Any],
        runnable_config: dict[str, Any] | None = None,
        config_overrides: dict[str, Any] | None = None,
    ) -> AsyncGenerator[dict[str, Any], None]:

        target_brick = parameters.get("target_brick")
        dataset_name = parameters.get("dataset_name")
        run_name = parameters.get("run_name")
        max_concurrency = parameters.get("max_concurrency", 3)

        if not target_brick:
            yield {"type": "error", "data": {"error": "target_brick is required"}}
            return
        if not dataset_name:
            yield {"type": "error", "data": {"error": "dataset_name is required"}}
            return

        if not run_name:
            run_name = f"eval-{target_brick}-{uuid.uuid4().hex[:8]}"

        progress_queue: asyncio.Queue = asyncio.Queue()
        eval_session_id: str | None = None

        async def on_case_complete(
            completed: int,
            total: int,
            case_id: str,
            in_flight: int,
            *,
            started: int = 0,
            failed: int = 0,
            phase: str = "completed",
        ) -> None:
            await progress_queue.put(
                {
                    "completed": completed,
                    "total": total,
                    "case_id": case_id,
                    "in_flight": in_flight,
                    "started": started,
                    "failed": failed,
                    "phase": phase,
                }
            )

        try:
            yield {
                "type": "progress",
                "data": {
                    "percentage": 5,
                    "step": "Fetching dataset",
                    "details": f"Loading dataset '{dataset_name}'...",
                },
            }

            dataset_id = EvalsHubService.get_dataset_id_by_name(dataset_name)

            yield {
                "type": "progress",
                "data": {
                    "percentage": 10,
                    "step": "Loading test cases",
                    "details": "Fetching active test cases...",
                },
            }

            client = EvalsHubService.get_async_client()
            cases = await client.list_cases(dataset_id, status="active")
            total_cases = len(cases)

            yield {
                "type": "progress",
                "data": {
                    "percentage": 15,
                    "step": "Test cases loaded",
                    "details": f"Found {total_cases} active test cases",
                    "total_cases": total_cases,
                    "completed_cases": 0,
                },
            }

            yield {
                "type": "progress",
                "data": {
                    "percentage": 15,
                    "step": "Running evaluations",
                    "details": f"Starting evaluation of {total_cases} test cases...",
                    "total_cases": total_cases,
                    "completed_cases": 0,
                },
            }

            eval_session_id = uuid.uuid4().hex
            _evals_cache.set(eval_session_id, {
                "status": "running",
                "dataset_id": dataset_id,
                "target_brick": target_brick,
                "dataset_name": dataset_name,
                "run_name": run_name,
                "config_overrides": config_overrides,
                "total_cases": total_cases,
            })
            yield {"type": "eval_session", "data": {"eval_session_id": eval_session_id}}

            eval_task = asyncio.create_task(
                EvalsHubService.run_brick_evaluation(
                    dataset_id=dataset_id,
                    brick_name=target_brick,
                    run_name=run_name,
                    max_concurrency=max_concurrency,
                    runnable_config=runnable_config,
                    on_case_complete=on_case_complete,
                    config_overrides=config_overrides,
                )
            )

            # Persist completion to Redis independently of the SSE connection.
            # If the client disconnects (refresh), the generator is cancelled but
            # eval_task keeps running — this background task ensures Redis is updated
            # to "complete" so the polling frontend can pick up the results.
            asyncio.create_task(
                BrickExecutionService._persist_eval_completion(
                    eval_task=eval_task,
                    eval_session_id=eval_session_id,
                    dataset_id=dataset_id,
                    target_brick=target_brick,
                    dataset_name=dataset_name,
                    run_name=run_name,
                    config_overrides=config_overrides,
                )
            )

            while not eval_task.done():
                try:
                    progress_data = await asyncio.wait_for(progress_queue.get(), timeout=0.5)
                    # Coalesce bursty progress events so the frontend sees the latest
                    # concurrency/counter state instead of stale intermediate snapshots.
                    while True:
                        try:
                            progress_data = progress_queue.get_nowait()
                        except asyncio.QueueEmpty:
                            break
                    completed = progress_data["completed"]
                    total = progress_data["total"]
                    started = progress_data.get("started", completed + progress_data.get("in_flight", 0))
                    in_flight = progress_data.get("in_flight", 0)
                    failed = progress_data.get("failed", 0)
                    phase = progress_data.get("phase", "completed")
                    eval_percentage = (completed / total * 70) if total > 0 else 0
                    percentage = int(15 + eval_percentage)
                    if in_flight > 0:
                        details = (
                            f"{completed}/{total} completed, {in_flight} in flight"
                            f" ({failed} failed so far)"
                        )
                    elif phase == "started":
                        details = f"Started {started}/{total} cases ({completed} completed)"
                    else:
                        details = f"Completed {completed} of {total} test cases ({failed} failed)"

                    yield {
                        "type": "progress",
                        "data": {
                            "percentage": percentage,
                            "step": "Running evaluations",
                            "details": details,
                            "total_cases": total,
                            "completed_cases": completed,
                            "started_cases": started,
                            "running_cases": in_flight,
                            "failed_cases": failed,
                        },
                    }
                except asyncio.TimeoutError:
                    continue

            result = await eval_task

            while not progress_queue.empty():
                try:
                    progress_queue.get_nowait()
                except asyncio.QueueEmpty:
                    break

            yield {
                "type": "progress",
                "data": {
                    "percentage": 85,
                    "step": "Evaluation complete",
                    "details": f"Processed {result.total_cases} cases",
                    "total_cases": result.total_cases,
                    "completed_cases": result.total_cases,
                },
            }

            yield {
                "type": "progress",
                "data": {
                    "percentage": 90,
                    "step": "Generating scorecard",
                    "details": "Analyzing results...",
                    "total_cases": result.total_cases,
                    "completed_cases": result.total_cases,
                },
            }

            scorecard_data = EvalsHubService.generate_scorecard_structured(dataset_id, result.run_id)
            pass_rate = scorecard_data["summary"]["pass_rate"]

            yield {
                "type": "progress",
                "data": {
                    "percentage": 100,
                    "step": "Complete",
                    "details": f"Pass rate: {pass_rate:.1%}",
                    "total_cases": result.total_cases,
                    "completed_cases": result.total_cases,
                },
            }

            final_data = {
                "run_id": result.run_id,
                "total_cases": result.total_cases,
                "passed": scorecard_data["summary"]["passed"],
                "failed": scorecard_data["summary"]["failed"],
                "pass_rate": pass_rate,
                "dataset_id": dataset_id,
                "target_brick": target_brick,
                "dataset_name": dataset_name,
                "run_name": run_name,
                "config_overrides": config_overrides,
                "scorecard": scorecard_data,
            }
            _evals_cache.set(eval_session_id, {"status": "complete", **final_data})
            yield {"type": "final_result", "data": final_data}
        except ValueError as exc:
            logger.warning("Evals streaming error: %s", exc)
            if eval_session_id:
                _evals_cache.set(eval_session_id, {"status": "failed", "error": str(exc)})
            yield {"type": "error", "data": {"error": str(exc)}}
        except Exception as exc:
            logger.exception("Evals streaming error: %s", exc)
            if eval_session_id:
                _evals_cache.set(eval_session_id, {"status": "failed", "error": f"Evaluation failed: {exc}"})
            yield {"type": "error", "data": {"error": f"Evaluation failed: {exc}"}}

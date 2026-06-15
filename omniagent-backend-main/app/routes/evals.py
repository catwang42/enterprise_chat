"""Evaluation endpoint for running EvalsHub evaluations against the ADK agent."""

import random
from functools import partial
from typing import Any

from evalshub.evaluate.aevaluate import aevaluate
from evalshub.helpers.feedback_builders import create_feedback_builder
from evalshub.models import Case
from fastapi import APIRouter, BackgroundTasks, HTTPException
from opentelemetry import context as otel_context
from opentelemetry import trace as otel_trace
from opentelemetry.trace import INVALID_SPAN_CONTEXT, NonRecordingSpan
from pydantic import BaseModel, Field
from requests.exceptions import ConnectionError as RequestsConnectionError

from app.agents.config import AgentType, LLMProvider
from app.core.config import app_config, logger
from app.utils.constants import (
    DEFAULT_AZURE_AI_MODEL,
    DEFAULT_GOOGLE_MODEL,
    DEFAULT_OPENAI_MODEL,
)
from tests.evalshub_evaluation.agents.adk_agent import ADKEvaluationAgent
from tests.evalshub_evaluation.constants import EvalThresholds
from tests.evalshub_evaluation.evalshub_client import (
    create_evalshub_client,
    get_evaluators_by_slug,
)

# Patch EvalsHub SDK to normalize model names for EnterpriseGPT unified API
def _patch_evalshub_model_resolution():
    """Patch get_llm_from_model_name to add openai/ prefix for OpenAI models without prefix."""
    try:
        from evalshub.helpers import evaluator_helpers
        from llm_kit.langchain.model import ChatEnterpriseGPT

        original_get_llm = evaluator_helpers.get_llm_from_model_name

        def patched_get_llm_from_model_name(model_name: str, output_model: type):
            # Normalize model name - add openai/ prefix for OpenAI models without prefix
            # Note: "anthropic." (dot) is AWS Bedrock format and should not be prefixed
            if model_name and not model_name.startswith(("openai/", "azure/", "aws/", "google/", "azure_ai/", "anthropic/", "anthropic.")):
                if model_name.startswith(("gpt-", "o1", "o3")):
                    model_name = f"openai/{model_name}"
                    logger.debug("Normalized model name to: %s", model_name)
            return original_get_llm(model_name, output_model)

        evaluator_helpers.get_llm_from_model_name = patched_get_llm_from_model_name
        logger.info("Patched EvalsHub SDK model name resolution for EnterpriseGPT unified API")
    except Exception as e:
        logger.warning("Could not patch EvalsHub SDK model resolution: %s", e)

# Apply the patch on module load
_patch_evalshub_model_resolution()

evals_router = APIRouter(prefix="/internal/evals")


class EvalsExperimentRequest(BaseModel):
    """Request body for kicking off an EvalsHub evaluation."""

    agent_type: AgentType = Field(..., description="Type of ADK agent to evaluate")
    dataset_name: str = Field(
        default="test-enigma",
        description="Name of the EvalsHub dataset to evaluate against",
    )
    evaluator_slugs: list[str] | None = Field(
        default=None,
        description="Evaluator slugs to use. Defaults to all evaluators.",
    )
    llm_provider: LLMProvider = Field(
        default=LLMProvider.ANTHROPIC,
        description="LLM provider to use for evaluation",
    )
    openai_model: str = Field(
        default=DEFAULT_OPENAI_MODEL,
        description="OpenAI model name (if provider is OPENAI)",
    )
    anthropic_model: str | None = Field(
        default=None,
        description="Anthropic model name (if provider is ANTHROPIC)",
    )
    google_model: str = Field(
        default=DEFAULT_GOOGLE_MODEL,
        description="Google model name (if provider is GOOGLE)",
    )
    azure_ai_model: str = Field(
        default=DEFAULT_AZURE_AI_MODEL,
        description="Azure AI model name (if provider is AZURE_AI)",
    )
    dataset_limit: int | None = Field(
        default=1,
        description="Limit the number of cases to evaluate from the dataset",
    )


class ExperimentKickoffResponse(BaseModel):
    experiment_name: str
    run_url: str


async def _predict(case: Case, agent: ADKEvaluationAgent) -> dict[str, Any]:
    """Run prediction for a single evaluation case."""
    logger.debug("Running prediction for case id=%s, input_len=%d", getattr(case, "id", "?"), len(case.userInput or ""))
    result = await agent.run_prediction(case.userInput)
    logger.debug("Prediction completed for case id=%s", getattr(case, "id", "?"))
    return result


async def _mark_run_completed(client: Any, run_id: str) -> None:
    """PATCH the run status to 'completed' directly.

    The SDK's final flush only updates the status via upload_run_feedback, which
    skips the API call when the buffer is empty (all items already sent in earlier
    batches). We work around this by PATCHing the run endpoint ourselves.
    """
    path = f"/v1/agents/{app_config.evalshub_agent_identifier}/runs/{run_id}"
    try:
        await client._patch(path, json={"status": "completed"})
        logger.info("Evals: Run %s marked as completed", run_id)
    except Exception as e:
        logger.error("Evals: Failed to mark run %s as completed: %s", run_id, e)


async def _process_evaluation_results(
    results: Any, agent: ADKEvaluationAgent, client: Any
) -> None:
    """Background task to wait for evaluation completion and release resources."""
    try:
        await results.wait()
        summary = results.get_summary()
        logger.info(
            "Evals: Evaluation completed — total=%s, uploaded=%s, failed=%s",
            summary.total_cases if summary else "?",
            summary.uploaded if summary else "?",
            summary.failed if summary else "?",
        )
        await _mark_run_completed(client, results.run_id)
    except Exception as e:
        logger.exception("Evals: Background processing failed: %s", e)
    finally:
        logger.info("Evals: Cleaning up evaluation resources")
        await client.aclose()
        await agent.cleanup()


def _validate_evalshub_config() -> None:
    """Validate EvalsHub configuration."""
    if not app_config.enterprisegpt_api_key:
        msg = "ENTERPRISEGPT_API_KEY not configured"
        raise ValueError(msg)
    if not app_config.evalshub_agent_identifier:
        msg = "EVALSHUB_AGENT_IDENTIFIER not configured"
        raise ValueError(msg)
    if not app_config.evalshub_base_url:
        msg = "EVALSHUB_BASE_URL not configured"
        raise ValueError(msg)
    if not app_config.evalshub_console_url:
        msg = "EVALSHUB_CONSOLE_URL not configured"
        raise ValueError(msg)


@evals_router.post(
    "",
    summary="Run EvalsHub Evaluation against ADK Agent",
)
async def run_evalshub_experiment(
    background_tasks: BackgroundTasks,
    request: EvalsExperimentRequest,
) -> ExperimentKickoffResponse:
    """Start an EvalsHub evaluation and return its run URL immediately.

    Initializes the evaluation run synchronously to obtain the run ID, then
    processes evaluation cases in the background.

    Args:
        background_tasks: FastAPI background tasks manager.
        request: Request body with agent_type, dataset_name, evaluator_slugs, etc.

    Returns:
        Response containing experiment name and direct link to the run results.

    Raises:
        HTTPException: If validation or connection errors occur.
    """
    agent_type = request.agent_type
    dataset_name = request.dataset_name
    evaluator_slugs = request.evaluator_slugs

    logger.info(
        "Evals: Request received agent_type=%s, dataset_name=%s, provider=%s",
        agent_type.value,
        dataset_name,
        request.llm_provider,
    )

    try:
        logger.info("Evals: Validating EvalsHub configuration")
        _validate_evalshub_config()

        agent = ADKEvaluationAgent(
            agent_type=agent_type,
            llm_provider=request.llm_provider,
            openai_model=request.openai_model,
            anthropic_model=request.anthropic_model,
            google_model=request.google_model,
            azure_ai_model=request.azure_ai_model,
        )

        logger.info("Evals: Initializing ADK evaluation agent for %s", agent_type.value)
        await agent.initialize()

        logger.info("Evals: Fetching evaluators (slugs=%s)", evaluator_slugs)
        evaluators = await get_evaluators_by_slug(evaluator_slugs)

        # Keep the client open so the background task can continue using it
        client = create_evalshub_client()
        try:
            logger.info("Evals: Fetching dataset '%s' from EvalsHub", dataset_name)
            dataset = await client.get_dataset_by_name(dataset_name)
            dataset_id = str(dataset.id)
            logger.info("Evals: Dataset id=%s fetched", dataset_id)

            try:
                cases = await client.list_cases(dataset_id, status="active")
                logger.info("Evals: Fetched %d active cases from dataset", len(cases))
            except Exception as e:
                if "Case" in str(e) and "context" in str(e):
                    # Fallback: manually fix context field if SDK validation fails
                    logger.warning("Evals: SDK validation failed, attempting manual recovery")
                    resp = await client._request("GET", f"/datasets/{dataset_id}/cases", params={"status": "active"})
                    raw_data = resp.json()
                    cases = []
                    for item in raw_data:
                        if "context" in item and isinstance(item["context"], str):
                            item["context"] = {"raw_context": item["context"]}
                        try:
                            cases.append(Case.model_validate(item))
                        except Exception:
                            continue
                    if not cases:
                        raise ValueError("No valid cases could be loaded from dataset") from e
                    logger.info("Evals: Recovered %d active cases with manual fixes", len(cases))
                else:
                    raise

            total = len(cases)
            logger.info("Evals: Loaded %d cases from dataset", total)

            if request.dataset_limit is not None and request.dataset_limit > 0:
                cases = random.sample(cases, min(total, request.dataset_limit))
                logger.info("Evals: Limited dataset to %d cases", len(cases))
            else:
                sample_size = min(int(total * EvalThresholds.SAMPLE_RATE), EvalThresholds.MAX_CASES or total)
                if sample_size < total:
                    cases = random.sample(cases, sample_size)
                    logger.info("Evals: Sampled %d/%d cases", sample_size, total)

            feedback_builders = []
            for evaluator in evaluators:
                builder = await create_feedback_builder(client=client, evaluator_id=evaluator.id)
                feedback_builders.append(builder)

            run_name = f"api-adk-evaluation-{agent_type.name.lower()}-{dataset_name}"
            logger.info("Evals: Starting aevaluate run_name=%s, cases=%d", run_name, len(cases))

            # blocking=False: creates the run immediately and starts processing
            # cases as an asyncio task, so run_id is available right away.
            #
            # We detach from the current OTel trace context before calling
            # aevaluate so the asyncio.create_task() inside the SDK captures
            # a context with no active span. Without this, every case's
            # evalshub.evaluation span would be a child of the HTTP request
            # span, collapsing all cases into a single trace. Each case should
            # produce its own root span and therefore its own trace.
            _empty_ctx = otel_trace.set_span_in_context(NonRecordingSpan(INVALID_SPAN_CONTEXT))
            _token = otel_context.attach(_empty_ctx)
            try:
                results = await aevaluate(
                    client=client,
                    target=partial(_predict, agent=agent),
                    cases=cases,
                    dataset_id=dataset_id,
                    run_name=run_name,
                    description=f"API-triggered evaluation for agent_type={agent_type.value}, dataset={dataset_name}",
                    evaluators=feedback_builders,
                    metadata={
                        "initiatedBy": "api",
                        "agentType": agent_type.value,
                        "evaluators": [ev.slug for ev in evaluators],
                        "environment": app_config.environment,
                    },
                    max_concurrency=2,
                    upload_batch_size=5,
                    blocking=False,
                )
            finally:
                otel_context.detach(_token)

            run_id = results.run_id
            run_url = f"{app_config.evalshub_console_url}/agents/{app_config.evalshub_agent_identifier}/datasets/{dataset_id}/runs/{run_id}/results"

            logger.info("Evals: Run created run_id=%s, run_url=%s — cases processing in background", run_id, run_url)
            background_tasks.add_task(_process_evaluation_results, results, agent, client)

            return ExperimentKickoffResponse(experiment_name=run_name, run_url=run_url)

        except Exception:
            await client.aclose()
            await agent.cleanup()
            raise

    except ValueError as e:
        logger.warning("Evals: Validation failed: %s", e)
        raise HTTPException(status_code=400, detail=str(e)) from e
    except RequestsConnectionError as e:
        logger.error("Evals: EvalsHub connection error: %s", e)
        raise HTTPException(status_code=503, detail="EvalsHub service unavailable") from e
    except Exception as e:
        logger.exception("Evals: Error kicking off experiment: %s", e)
        raise HTTPException(status_code=500, detail="Internal server error") from e

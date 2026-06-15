import logging
from typing import Annotated

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import InjectedToolArg, tool

from app.services.evalshub_service import EvalsHubService

logger = logging.getLogger(__name__)


@tool
def get_dataset_id(dataset_name: str) -> str:
    """
    Use this tool to look up the ID of a golden dataset by its name before running an evaluation.

    Args:
        dataset_name: Human-readable dataset name

    Returns:
        Dataset ID string or an error message if not found.
    """
    try:
        return EvalsHubService.get_dataset_id_by_name(dataset_name)
    except Exception as exc:  # noqa: BLE001
        logger.warning("get_dataset_id failed for dataset '%s': %s", dataset_name, exc)
        return f"Error: {exc}"


@tool
async def run_brick_evaluation(
    dataset_id: str,
    brick_name: str,
    run_name: str,
    evaluator: str = "omniagent_default",
    config: Annotated[RunnableConfig, InjectedToolArg] = None,
) -> dict:
    """
    Use this tool to trigger an evaluation run.

    It executes the selected brick against the golden dataset and evaluates the traces.

    Args:
        dataset_id: Golden dataset ID
        brick_name: Brick/tile name to execute for each case
        run_name: User-friendly run name
        evaluator: Evaluator selector (id, slug, or name). Defaults to omniagent_default.

    Returns:
        Dict with run_id, summary stats, and status message.
    """
    try:
        result = await EvalsHubService.run_brick_evaluation(
            dataset_id=dataset_id,
            brick_name=brick_name,
            run_name=run_name,
            evaluator=evaluator,
            max_concurrency=3,
            runnable_config=config,
        )
    except Exception as exc:
        logger.exception("run_brick_evaluation failed")
        return {
            "status": "error",
            "message": str(exc),
        }
    else:
        has_errors = result.error_count > 0 or result.uploaded < result.total_cases
        status = (
            "Evaluation completed with errors. Inspect run details before scorecard generation."
            if has_errors
            else "Evaluation Complete. Ready for scorecard generation."
        )
        return {
            "run_id": result.run_id,
            "total_cases": result.total_cases,
            "uploaded": result.uploaded,
            "failed": result.failed,
            "error_count": result.error_count,
            "status": status,
        }


@tool
def generate_eval_scorecard(dataset_id: str, run_id: str) -> str:
    """
    Use this tool after an evaluation has finished to generate a scorecard summary.

    Args:
        dataset_id: Dataset ID used for the run
        run_id: Completed run ID

    Returns:
        Markdown scorecard summary.
    """
    try:
        return EvalsHubService.generate_scorecard(dataset_id=dataset_id, run_id=run_id)
    except Exception as exc:
        logger.exception("generate_eval_scorecard failed")
        return f"Error: {exc}"

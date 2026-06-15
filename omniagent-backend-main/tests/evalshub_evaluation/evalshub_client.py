"""Shared EvalsHub client initialization for evaluation scripts.

This module provides a centralized way to initialize the AsyncEvalsHubClient
with proper configuration from app config.

Usage:
    from tests.evalshub_evaluation.evalshub_client import get_evalshub_client

    async with get_evalshub_client() as client:
        # Use the client
        agent = await client.get_agent()
        datasets = await client.list_datasets()
"""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from evalshub.async_client import AsyncEvalsHubClient

from app.core.config import app_config
from tests.evalshub_evaluation.constants import Evaluators


def get_evalshub_config() -> dict[str, str]:
    """Get EvalsHub configuration from app config.

    Returns:
        Dictionary with api_key, agent_identifier, and base_url.

    Raises:
        ValueError: If required configuration is missing.
    """
    api_key = app_config.enterprisegpt_api_key
    evalshub_agent_identifier = app_config.evalshub_agent_identifier
    evalshub_base_url = app_config.evalshub_base_url

    if not api_key:
        msg = "ENTERPRISEGPT_API_KEY not configured"
        raise ValueError(msg)
    if not evalshub_agent_identifier:
        msg = "EVALSHUB_AGENT_IDENTIFIER not configured"
        raise ValueError(msg)
    if not evalshub_base_url:
        msg = "EVALSHUB_BASE_URL not configured"
        raise ValueError(msg)

    return {
        "api_key": api_key,
        "agent_identifier": evalshub_agent_identifier,
        "base_url": evalshub_base_url,
    }


@asynccontextmanager
async def get_evalshub_client() -> AsyncGenerator[AsyncEvalsHubClient, None]:
    """Get a configured AsyncEvalsHubClient as an async context manager.

    Example:
        async with get_evalshub_client() as client:
            agent = await client.get_agent()
            datasets = await client.list_datasets()

    Yields:
        Configured AsyncEvalsHubClient instance.
    """
    config = get_evalshub_config()
    client = AsyncEvalsHubClient(**config)
    try:
        yield client
    finally:
        await client.aclose()


def create_evalshub_client() -> AsyncEvalsHubClient:
    """Create a new AsyncEvalsHubClient instance.

    Note: When using this function directly, you must manually call
    client.aclose() when done, or use get_evalshub_client() context
    manager instead for automatic cleanup.

    Returns:
        Configured AsyncEvalsHubClient instance.
    """
    config = get_evalshub_config()
    return AsyncEvalsHubClient(**config)


async def get_evaluators_by_slug(evaluator_slugs: list[str] | None = None) -> list:
    """Get evaluators from EvalsHub by slug.

    Args:
        evaluator_slugs: List of evaluator slugs to fetch. If None, fetches default set.

    Returns:
        List of Evaluator objects matching the requested slugs.

    Raises:
        ValueError: If any requested evaluator is not found.
    """
    if evaluator_slugs is None:
        evaluator_slugs = Evaluators.all()

    async with get_evalshub_client() as client:
        all_evaluators = await client.list_evaluators()

        evaluators = [
            evaluator
            for evaluator in all_evaluators
            if evaluator.slug in evaluator_slugs
        ]

        found_slugs = {evaluator.slug for evaluator in evaluators}
        missing_slugs = set(evaluator_slugs) - found_slugs

        if missing_slugs:
            available_slugs = [e.slug for e in all_evaluators]
            msg = (
                f"Evaluators not found: {', '.join(missing_slugs)}. "
                f"Available slugs: {', '.join(available_slugs)}"
            )
            raise ValueError(msg)

        return evaluators


async def get_dataset_by_name(dataset_name: str | None = None):
    """Get a dataset from EvalsHub by name.

    Args:
        dataset_name: Name of the dataset to fetch.

    Returns:
        Dataset object matching the requested name.

    Raises:
        ValueError: If the dataset is not found.
    """
    async with get_evalshub_client() as client:
        try:
            return await client.get_dataset_by_name(dataset_name)
        except Exception:
            datasets = await client.list_datasets()

            matching_datasets = [ds for ds in datasets if ds.name == dataset_name]

            if not matching_datasets:
                available_names = [ds.name for ds in datasets]
                msg = (
                    f"Dataset '{dataset_name}' not found. "
                    f"Available datasets: {', '.join(available_names)}"
                )
                raise ValueError(msg) from None

            return matching_datasets[0]

if __name__ == "__main__":
    import asyncio

    async def main():
        async with get_evalshub_client() as client:
            datasets = await client.list_datasets()
            print(f"Datasets: {datasets}")

            evaluators = await client.list_evaluators()
            print(f"Evaluators: {evaluators}")

    asyncio.run(main())

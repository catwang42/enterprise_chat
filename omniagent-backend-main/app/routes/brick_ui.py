"""
Brick UI API routes for custom UI execution.

Provides endpoints for:
1. Executing bricks via form-based inputs (non-chat)
2. Streaming execution with progress updates via SSE
3. Fetching dynamic dropdown options for custom UI forms
4. Fetching brick configuration (model, temperature, system prompt, etc.)
"""

import json
import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.routes.system_prompts import get_current_user_info
from app.services.brick_execution_service import BrickExecutionService
from app.utils.auth_utils import extract_auth_session_id

logger = logging.getLogger(__name__)

brick_ui_router = APIRouter(prefix="/brick")


class BrickExecutionRequest(BaseModel):
    """Request body for brick execution."""

    brick_name: str = Field(..., description="Name of the brick to execute (e.g., 'evals_agent')")
    parameters: dict[str, Any] = Field(
        default_factory=dict,
        description="Parameters specific to the brick execution",
    )


class BrickExecutionResponse(BaseModel):
    """Response from brick execution."""

    status: str = Field(..., description="Execution status: pending, running, completed, failed")
    run_id: str | None = Field(default=None, description="Unique run identifier")
    result: dict[str, Any] | None = Field(default=None, description="Execution result data")
    error: str | None = Field(default=None, description="Error message if failed")


class OptionItem(BaseModel):
    """A single dropdown option."""

    value: str = Field(..., description="Option value")
    label: str = Field(..., description="Display label")
    description: str | None = Field(default=None, description="Optional description")


class BrickModelConfig(BaseModel):
    """Model configuration for a brick."""

    llm_provider: str = Field(..., description="LLM provider (anthropic, openai, google, azure_ai)")
    model: str = Field(..., description="Model ID")
    is_locked: bool = Field(..., description="Whether model is admin-locked")
    available_models: list[str] = Field(default_factory=list, description="Available model IDs for this provider")
    available_providers: list[str] = Field(default_factory=list, description="Available LLM providers")
    models_by_provider: dict[str, list[str]] = Field(default_factory=dict, description="Available model IDs by provider")


class BrickTemperatureConfig(BaseModel):
    """Temperature configuration for a brick."""

    temperature: float = Field(..., description="Current effective temperature")
    min: float = Field(0.0, description="Minimum allowed temperature")
    max: float = Field(2.0, description="Maximum allowed temperature")
    is_locked: bool = Field(..., description="Whether temperature is admin-locked")


class BrickExtendedThinkingConfig(BaseModel):
    """Extended thinking configuration for a brick."""

    enabled: bool = Field(..., description="Whether extended thinking is enabled")
    budget_tokens: int = Field(..., description="Thinking budget in tokens")
    min_budget_tokens: int = Field(1000, description="Minimum budget tokens")
    max_budget_tokens: int = Field(100000, description="Maximum budget tokens")
    is_locked: bool = Field(..., description="Whether extended thinking is admin-locked")


class BrickConfigResponse(BaseModel):
    """Full configuration for a brick."""

    brick_name: str = Field(..., description="Resolved brick/agent name")
    display_name: str = Field(..., description="Human-readable display name")
    model: BrickModelConfig
    temperature: BrickTemperatureConfig
    extended_thinking: BrickExtendedThinkingConfig
    system_prompt: str = Field(..., description="Current effective system prompt")


def build_runnable_config(
    auth_session_id: str | None,
    username: str,
    groups: list[str],
) -> dict[str, Any]:
    """Build RunnableConfig for downstream LangGraph tools."""
    return {
        "configurable": {
            "auth_session_id": auth_session_id,
            "username": username,
            "groups": groups,
        }
    }


@brick_ui_router.post(
    "/execute/stream",
    summary="Execute brick with streaming progress",
    description="Execute a brick with form-based parameters and stream progress updates via SSE.",
)
async def execute_brick_streaming(
    http_request: Request,
    request: BrickExecutionRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
) -> StreamingResponse:
    """Execute a brick with streaming progress updates."""
    username, groups = user_info
    auth_session_id = extract_auth_session_id(http_request)

    logger.info(
        "Brick UI: Streaming execution request for brick=%s, user=%s, params=%s",
        request.brick_name,
        username,
        list(request.parameters.keys()),
    )

    runnable_config = build_runnable_config(auth_session_id, username, groups)

    async def event_generator():
        try:
            async for event in BrickExecutionService.execute_streaming(
                brick_name=request.brick_name,
                parameters=request.parameters,
                runnable_config=runnable_config,
            ):
                event_type = event.get("type", "progress")
                event_data = json.dumps(event.get("data", {}))
                yield f"event: {event_type}\ndata: {event_data}\n\n"

            yield "event: done\ndata: {}\n\n"
        except ValueError as exc:
            logger.warning("Brick UI: Validation error: %s", exc)
            error_data = json.dumps({"error": str(exc)})
            yield f"event: error\ndata: {error_data}\n\n"
        except Exception as exc:
            logger.exception("Brick UI: Execution error: %s", exc)
            error_data = json.dumps({"error": str(exc)})
            yield f"event: error\ndata: {error_data}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@brick_ui_router.post(
    "/execute",
    summary="Execute brick (non-streaming)",
    response_model=BrickExecutionResponse,
)
async def execute_brick(
    http_request: Request,
    request: BrickExecutionRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
) -> BrickExecutionResponse:
    """Execute a brick with form-based parameters (non-streaming)."""
    username, groups = user_info
    auth_session_id = extract_auth_session_id(http_request)

    logger.info(
        "Brick UI: Non-streaming execution request for brick=%s, user=%s",
        request.brick_name,
        username,
    )

    runnable_config = build_runnable_config(auth_session_id, username, groups)

    try:
        result = await BrickExecutionService.execute(
            brick_name=request.brick_name,
            parameters=request.parameters,
            runnable_config=runnable_config,
        )
        return BrickExecutionResponse(
            status="completed",
            run_id=result.get("run_id"),
            result=result,
        )
    except ValueError as exc:
        logger.warning("Brick UI: Validation error: %s", exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Brick UI: Execution error: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@brick_ui_router.get(
    "/evals/session/{eval_session_id}",
    summary="Get eval session status",
)
async def get_evals_session(
    eval_session_id: str,
    _user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
) -> dict[str, Any]:
    """Return persisted state for an eval run (for refresh recovery)."""
    data = BrickExecutionService.get_evals_session(eval_session_id)
    if not data:
        raise HTTPException(status_code=404, detail="Eval session not found or expired")
    return data


@brick_ui_router.get(
    "/{brick_name}/config",
    summary="Get brick configuration",
    response_model=BrickConfigResponse,
)
async def get_brick_config(
    brick_name: str,
    http_request: Request,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
) -> BrickConfigResponse:
    """Fetch effective configuration for a brick."""
    username, groups = user_info
    auth_session_id = extract_auth_session_id(http_request)
    runnable_config = build_runnable_config(auth_session_id, username, groups)

    logger.info("Brick UI: Fetching config for brick=%s, user=%s", brick_name, username)

    try:
        config = await BrickExecutionService.get_brick_config(
            brick_name=brick_name,
            runnable_config=runnable_config,
            username=username,
        )
        return config
    except ValueError as exc:
        logger.warning("Brick UI: Config fetch error: %s", exc)
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Brick UI: Config fetch error: %s", exc)
        raise HTTPException(status_code=500, detail="Internal server error") from exc


@brick_ui_router.get(
    "/{brick_name}/options",
    summary="Get dynamic dropdown options",
    response_model=list[OptionItem],
)
async def get_brick_options(
    brick_name: str,
    field: str,
    http_request: Request,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
) -> list[OptionItem]:
    """Fetch dynamic dropdown options for a form field."""
    username, groups = user_info
    auth_session_id = extract_auth_session_id(http_request)
    runnable_config = build_runnable_config(auth_session_id, username, groups)

    logger.info(
        "Brick UI: Fetching options for brick=%s, field=%s, user=%s",
        brick_name,
        field,
        username,
    )

    try:
        options = await BrickExecutionService.get_options(
            brick_name=brick_name,
            field=field,
            runnable_config=runnable_config,
        )
        return [
            OptionItem(
                value=opt["value"],
                label=opt["label"],
                description=opt.get("description"),
            )
            for opt in options
        ]
    except ValueError as exc:
        logger.warning("Brick UI: Options error: %s", exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Brick UI: Options error: %s", exc)
        raise HTTPException(status_code=500, detail="Internal server error") from exc

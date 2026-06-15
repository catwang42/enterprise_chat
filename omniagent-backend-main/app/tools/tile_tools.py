"""
Tile Tools for LangGraph Agents

These tools allow agents to trigger chat responses from other tiles (specialized agents)
within the Analytics Portal. This enables orchestration patterns where one agent can
delegate tasks to specialized agents, as well as evaluation of tiles using the exact
same endpoint that frontend users access.

A "tile" is a complete agent configuration that includes:
- Agent type (e.g., insights_generation, finsight, marketmuse)
- LLM provider settings (openai, anthropic, google, azure_ai)
- Specific model selection (e.g., claude-3-5-sonnet, gpt-4)
- MCP server settings (enabled servers, ranking, tool selections)
- System prompts and context docs (loaded from database/YAML configs)
- Skills (modular instruction enhancements)
"""

import json
import logging

from langchain_core.tools import tool
from langchain_core.tools import InjectedToolArg
from typing import Annotated

from app.agents.config import LLMProvider
from app.agents.config.enums import EnterpriseGPTAnthropicModel
from app.agents.config.permissions import can_view_agent
from app.services.agent_service import agent_service
from app.services.model_defaults import (
    DEFAULT_LLM_PROVIDER,
    get_default_model_for_provider,
)
from app.routes.extended_thinking_selection import (
    DEFAULT_ENABLE_EXTENDED_THINKING,
    MAX_THINKING_BUDGET_TOKENS,
    MIN_THINKING_BUDGET_TOKENS,
)
from app.services.selection_service import (
    create_extended_thinking_service,
    create_model_service,
    create_temperature_service,
)
from app.storage.agent_mcp_repository import AgentMCPRepository
from app.storage.connection import get_session
from app.streaming.constants import DEFAULT_MAX_TOKENS, DEFAULT_THINKING_BUDGET_TOKENS
from langchain_core.runnables import RunnableConfig
from app.utils.constants import DEFAULT_TIMEOUT_SECONDS, DEFAULT_TEMPERATURE

logger = logging.getLogger(__name__)

# Default LLM configuration (using pre-defined enums)
DEFAULT_MODEL = get_default_model_for_provider(DEFAULT_LLM_PROVIDER)

# Temperature bounds (standard across the application)
MIN_TEMPERATURE = 0.0
MAX_TEMPERATURE = 2.0

# Available LLM providers
AVAILABLE_LLM_PROVIDERS = [provider.value for provider in LLMProvider]

# Available Anthropic models (commonly used)
AVAILABLE_ANTHROPIC_MODELS = [model.value for model in EnterpriseGPTAnthropicModel]

# Initialize services for configuration lookup
_model_service = create_model_service()
_temperature_service = create_temperature_service()
_extended_thinking_service = create_extended_thinking_service()


def _extract_text_from_event_content(content: object) -> str:
    """Extract plain text from ADK event content payloads."""
    if isinstance(content, str):
        return content

    if isinstance(content, dict):
        parts = content.get("parts", [])
        if isinstance(parts, list):
            text_parts: list[str] = []
            for part in parts:
                if isinstance(part, dict) and isinstance(part.get("text"), str):
                    text_parts.append(part["text"])
                elif isinstance(part, str):
                    text_parts.append(part)
            if text_parts:
                return "".join(text_parts)

    return ""


def _extract_message_from_raw_events(raw_events: object) -> str:
    """Recover the best available final message from raw stream events."""
    if not isinstance(raw_events, list):
        return ""

    # Prefer explicit final event
    for raw_event in reversed(raw_events):
        if not isinstance(raw_event, dict):
            continue
        if raw_event.get("final"):
            text = _extract_text_from_event_content(raw_event.get("content"))
            if text.strip():
                return text.strip()

    # Fall back to latest agent response
    for raw_event in reversed(raw_events):
        if not isinstance(raw_event, dict):
            continue
        if raw_event.get("type") == "agent_response":
            text = _extract_text_from_event_content(raw_event.get("content"))
            if text.strip():
                return text.strip()

    return ""


def _normalize_events_from_raw_events(raw_events: object) -> list[dict]:
    """Build a best-effort event list when consolidated events are empty."""
    if not isinstance(raw_events, list):
        return []

    normalized: list[dict] = []
    for idx, raw_event in enumerate(raw_events):
        if not isinstance(raw_event, dict):
            continue

        event_type = raw_event.get("type")
        if not event_type and raw_event.get("final"):
            event_type = "final"

        # Skip noise that isn't useful for tile orchestration/evals.
        if event_type in {"session_init", "token_count"}:
            continue
        if not event_type:
            continue

        normalized_event = {
            "type": event_type,
            "content": raw_event.get("content", {}),
            "timestamp": raw_event.get("timestamp", idx),
        }
        # Preserve error metadata so eval runners can distinguish transport/model failures
        # from valid assistant outputs.
        for key in ("notification_type", "error_type", "error_detail", "dismissible", "session_id"):
            if key in raw_event:
                normalized_event[key] = raw_event.get(key)

        normalized.append(normalized_event)

    return normalized


@tool
async def call_tile_chat(
    agent_type: str,
    user_input: str,
    session_id: str | None = None,
    user_id: str = "system",
    title: str | None = None,
    username: str | None = None,
    llm_provider: str = "anthropic",
    openai_model: str | None = None,
    anthropic_model: str | None = None,
    google_model: str | None = None,
    azure_ai_model: str | None = None,
    temperature: float = 0.0,
    enabled_mcps: str | None = None,
    mcp_ranking: str | None = None,
    tool_selections: str | None = None,
    selected_skills: str | None = None,
    timeout: int | None = None,
    max_tokens: int | None = DEFAULT_MAX_TOKENS,
    enable_extended_thinking: bool = False,
    thinking_budget_tokens: int | None = None,
    system_prompt_override: str | None = None,
    config: Annotated[RunnableConfig, InjectedToolArg] = None,
) -> str:
    """
    Call another tile (specialized agent) using the /api/agent/adk/chat endpoint.

    This tool makes an HTTP request to the same endpoint that the frontend uses when
    users interact with tiles. Authentication is handled automatically using the current
    request's session.

    **IMPORTANT - ALWAYS USE TILE CONFIGURATION:**
    Before calling this tool, you MUST first call `list_available_tiles` to get the
    tile's configuration, then populate these parameters using the returned config:

    From the tile config returned by list_available_tiles, map fields as follows:
    - agent_type: Use `name` from the tile (e.g., 'jarvis', 'finsight', 'marketmuse')
    - llm_provider: Use `model_config.effective_llm_provider`
    - anthropic_model: Use `model_config.effective_model` (when provider is 'anthropic')
    - openai_model: Use `model_config.effective_model` (when provider is 'openai')
    - google_model: Use `model_config.effective_model` (when provider is 'google')
    - azure_ai_model: Use `model_config.effective_model` (when provider is 'azure_ai')
    - temperature: Use `temperature_config.effective_temperature`
    - enabled_mcps: Use comma-separated `mcp_config.effective_enabled_mcps`
    - mcp_ranking: Use `mcp_config.mcp_ranking` as JSON string (if present)
    - tool_selections: Use `mcp_config.tool_selections` as JSON string (if present)
    - enable_extended_thinking: Use `extended_thinking_config.effective_enable_extended_thinking`
    - thinking_budget_tokens: Use `extended_thinking_config.effective_thinking_budget_tokens`

    Example workflow:
    1. Call list_available_tiles() to get tile configurations
    2. Find the desired tile (e.g., jarvis) in the response
    3. Extract config values and call this tool:
       call_tile_chat(
           agent_type="jarvis",
           user_input="What is the performance of McDonald's in Singapore?",
           llm_provider="anthropic",  # from model_config.effective_llm_provider
           anthropic_model="claude-3-5-sonnet-20241022",  # from model_config.effective_model
           temperature=0.0,  # from temperature_config.effective_temperature
           enabled_mcps="grab-data,midas,hubble",  # from mcp_config.effective_enabled_mcps
           enable_extended_thinking=False,  # from extended_thinking_config
           thinking_budget_tokens=10000  # from extended_thinking_config
       )

    Use cases:
    1. Delegating tasks to specialized tiles (e.g., calling finsight for financial analysis)
    2. Evaluating tile behavior using the production endpoint
    3. Orchestrating multi-tile workflows

    **Session Management (CRITICAL):**
    - For NEW conversation: Leave session_id empty. Response returns a new session_id.
    - To CONTINUE conversation: Pass the session_id from previous response.
    - ALWAYS save and reuse session_id for multi-turn conversations.

    Args:
        agent_type: The tile/agent name (e.g., 'insights_generation', 'finsight',
                   'marketmuse', 'cortana', 'jarvis', 'mi6'). Use lowercase with underscores.
                   Get this from list_available_tiles 'name' field. Supports both
                   hardcoded and dynamically created agents.
        user_input: The message/query to send to the tile.
        session_id: Optional session ID to continue an existing conversation.
                   Leave empty for new conversations. SAVE the returned session_id!
        user_id: User ID for session management. Defaults to 'system'.
        title: Optional title for the chat session. Defaults to the tile's app name.
        username: Optional username for user-specific credentials from vault.
        llm_provider: LLM provider. Get from list_available_tiles
                     'model_config.effective_llm_provider'. Options: 'openai', 'anthropic',
                     'google', 'azure_ai'.
        openai_model: OpenAI model name. Get from list_available_tiles
                     'model_config.effective_model' when llm_provider is 'openai'.
        anthropic_model: Anthropic model name. Get from list_available_tiles
                        'model_config.effective_model' when llm_provider is 'anthropic'.
        google_model: Google model name. Get from list_available_tiles
                     'model_config.effective_model' when llm_provider is 'google'.
        azure_ai_model: Azure AI model name. Get from list_available_tiles
                       'model_config.effective_model' when llm_provider is 'azure_ai'.
        temperature: Temperature value. Get from list_available_tiles
                    'temperature_config.effective_temperature'. Range: 0.0-2.0.
        enabled_mcps: Comma-separated MCP server IDs. Get from list_available_tiles
                     'mcp_config.effective_enabled_mcps' and join with commas
                     (e.g., 'grab-data,midas,hubble').
        mcp_ranking: JSON string of MCP ranking. Get from list_available_tiles
                    'mcp_config.mcp_ranking' and convert to JSON string if present.
        tool_selections: JSON string of tool selections. Get from list_available_tiles
                        'mcp_config.tool_selections' and convert to JSON string if present.
        selected_skills: Comma-separated skill IDs to inject (e.g., '113,114,115').
        timeout: Request timeout in seconds. Uses default if not specified.
        max_tokens: Maximum tokens for response. Uses default if not specified.
        enable_extended_thinking: Enable extended thinking. Get from list_available_tiles
                                 'extended_thinking_config.effective_enable_extended_thinking'.
        thinking_budget_tokens: Token budget for thinking. Get from list_available_tiles
                               'extended_thinking_config.effective_thinking_budget_tokens'.

    Returns:
        JSON string containing:
        - success: Boolean indicating if the call succeeded
        - message: The tile's final response message
        - session_id: Session ID for continuing the conversation (SAVE THIS!)
        - agent_type: The agent type that was called
        - events: List of all events in chronological order, each with:
            - type: Event type (tool_call, tool_response, thinking_block, agent_response, final)
            - content: Event content (tool name/args, tool result, thinking text, or message text)

    **Handling Events:**
    The events list contains the full execution trace of the tile's response. When processing
    the response, you should:
    1. Review the events in order to understand what the tile did (tools called, data retrieved)
    2. Extract the relevant information from tool_response events that directly answer the user's query
    3. Use the final message as the tile's synthesized answer, but supplement with specific
       data from tool responses when the user needs detailed information
    4. If the user asked for specific data points, look for them in tool_response events
       rather than relying solely on the final summarized message
    """
    try:
        # Extract user context from RunnableConfig (injected by LangGraph at invocation time)
        configurable = config.get("configurable", {}) if config else {}
        auth_session_id = configurable.get("auth_session_id")
        username = configurable.get("username", "")
        groups = configurable.get("groups", [])

        if not auth_session_id or not auth_session_id.strip():
            return json.dumps(
                {
                    "error": "No authentication session available. The request context does not have a valid session.",
                    "status_code": 401,
                    "hint": "Ensure the request was made with a valid auth-session cookie.",
                }
            )

        # Validate agent_type using agent_service (supports dynamic DB agents)
        agent_name = agent_type.lower()
        if not agent_service.exists(agent_name):
            available_agents = agent_service.get_all_agent_names()
            return json.dumps(
                {
                    "error": f"Invalid agent_type: '{agent_type}'. Available: {', '.join(available_agents)}"
                }
            )
        display_name = agent_service.get_display_name(agent_name) or agent_name
        if username and not can_view_agent(username, groups, agent_name):
            return json.dumps({
                "error": f"Access denied. You do not have permission to use '{display_name}'.",
                "status_code": 403,
            })
        app_name = agent_service.get_app_name(agent_name) or agent_name

        # Resolve llm_provider string to LLMProvider enum
        try:
            provider_enum = LLMProvider[llm_provider.upper()]
        except KeyError:
            return json.dumps(
                {
                    "error": f"Invalid llm_provider: '{llm_provider}'. Options: openai, anthropic, google, azure_ai"
                }
            )

        # Parse enabled_mcps (comma-separated string to list)
        mcp_list = None
        if enabled_mcps:
            mcp_list = [mcp.strip() for mcp in enabled_mcps.split(",") if mcp.strip()]

        # Parse mcp_ranking (JSON string to list of dicts)
        ranking_list = None
        if mcp_ranking:
            try:
                ranking_list = json.loads(mcp_ranking)
            except json.JSONDecodeError as e:
                return json.dumps(
                    {
                        "error": f'Invalid mcp_ranking JSON: {e}. Expected format: \'[{{"id":"grab-data","rank":1}}]\''
                    }
                )

        # Parse tool_selections (JSON string to dict)
        tool_selections_dict = None
        if tool_selections:
            try:
                tool_selections_dict = json.loads(tool_selections)
            except json.JSONDecodeError as e:
                return json.dumps(
                    {
                        "error": f'Invalid tool_selections JSON: {e}. Expected format: \'{{"midas":["search_metric"]}}\''
                    }
                )

        # Parse selected_skills (comma-separated string to list)
        skills_list = None
        if selected_skills:
            skills_list = [
                skill.strip() for skill in selected_skills.split(",") if skill.strip()
            ]

        # Build request payload matching ADKAgentChatRequest
        request_payload = {
            "user_input": user_input,
            "session_id": session_id or "",
            "user_id": user_id,
            "title": title or app_name,
            "username": username,
            "agent_type": agent_name,
            "llm_provider": provider_enum.value,
            "openai_model": openai_model,
            "anthropic_model": anthropic_model,
            "google_model": google_model,
            "azure_ai_model": azure_ai_model,
            "temperature": temperature,
            "enabled_mcps": mcp_list,
            "mcp_ranking": ranking_list,
            "tool_selections": tool_selections_dict,
            "selected_skills": skills_list,
            "timeout": timeout,
            "max_tokens": max_tokens,
            "enable_extended_thinking": enable_extended_thinking,
            "thinking_budget_tokens": thinking_budget_tokens,
            "system_prompt_override": system_prompt_override,
            "stream": False,  # Always non-streaming for tool calls
            "is_sub_agent": True,
            "parent_session_id": config.get("configurable", {}).get("thread_id") if config else None,
        }

        # Remove None values to use server defaults
        request_payload = {k: v for k, v in request_payload.items() if v is not None}

        logger.info(
            f"Calling tile: agent_type={agent_name}, session_id={session_id or 'new'}, "
            f"user_input={user_input[:80]}..."
        )

        # Make the API call with authentication cookie
        # In dev mode, disable SSL verification for self-signed certificates
        import httpx
        from app.core.config import app_config

        ssl_verify = not app_config.is_dev()
        async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT_SECONDS, verify=ssl_verify) as client:
            response = await client.post(
                f"{app_config.backend_url}/api/agent/adk/chat",
                json=request_payload,
                headers={"Content-Type": "application/json"},
                cookies={"auth-session": auth_session_id},
            )

            if response.status_code == 401:
                return json.dumps({
                    "error": "Authentication failed. Session may be expired.",
                    "status_code": 401,
                })

            if response.status_code == 403:
                return json.dumps({
                    "error": f"Access denied to tile '{display_name}'.",
                    "status_code": 403,
                    "hint": "User may not have permission to access this restricted tile.",
                })

            if response.status_code != 200:
                return json.dumps({
                    "error": f"Tile request failed with status {response.status_code}",
                    "status_code": response.status_code,
                    "detail": response.text[:500] if response.text else None,
                })

            # Parse response
            response_data = response.json()
            logger.info(f"Tile call response: {response_data}")

            # Extract session_id - this is CRITICAL for continued conversations
            returned_session_id = response_data.get("session_id", "")

            # Events are already processed by the endpoint - include them directly
            events = response_data.get("events", [])
            if not isinstance(events, list):
                events = []
            raw_events = response_data.get("raw_events", [])

            # Add final message as the last event if not empty
            final_message = response_data.get("message", "")
            if isinstance(final_message, str):
                final_message = final_message.strip()

            # Defensive fallback for non-streaming edge cases:
            # if consolidated events/message are empty, recover from raw_events.
            if (not final_message) or (not events):
                recovered_message = _extract_message_from_raw_events(raw_events)
                if recovered_message and not final_message:
                    final_message = recovered_message
                if not events:
                    events = _normalize_events_from_raw_events(raw_events)

            if final_message:
                has_final_event = any(
                    isinstance(event, dict) and event.get("type") == "final"
                    for event in events
                )
                if not has_final_event:
                    events.append({
                        "type": "final",
                        "content": final_message,
                    })

            result = {
                "success": True,
                "message": final_message,
                "session_id": returned_session_id,
                "agent_type": agent_name,
                "agent_display_name": display_name,
                "events": events,
                "raw_events": raw_events if isinstance(raw_events, list) else [],
                "hint": "To continue this conversation, pass the session_id in your next call.",
            }

            logger.info(
                f"Tile call completed: agent_type={agent_name}, session_id={returned_session_id}"
            )
            return json.dumps(result, indent=2)

    except Exception as e:
        error_detail = str(e) if str(e) else f"{type(e).__name__}: No additional details"
        logger.error(f"Error calling tile '{agent_type}': {type(e).__name__} - {error_detail}")
        return json.dumps({
            "error": f"Error calling tile '{agent_type}'",
            "exception_type": type(e).__name__,
            "detail": error_detail,
        })


@tool
async def list_available_tiles(
    config: Annotated[RunnableConfig, InjectedToolArg] = None,
) -> str:
    """
    List all available tiles with their full configuration details.

    Tiles are loaded dynamically from the database-backed agent registry, which includes
    both pre-configured and dynamically created agents.

    Returns comprehensive information about each tile. Each tile object contains:
    - name: The agent name identifier (use this as agent_type parameter in call_tile_chat)
    - display_name: Human-readable name for the tile
    - agent_name: Internal agent identifier
    - app_name: Application name for the tile
    - mcp_config: MCP server configuration
        - effective_enabled_mcps: List of currently enabled MCP server IDs
        - available_mcps: List of all MCP servers available for this tile
        - mcp_ranking: Optional ranking configuration (if locked)
        - tool_selections: Optional tool selections per MCP server (if locked)
        - is_locked: Whether MCP config is admin-locked
    - model_config: LLM model configuration
        - effective_llm_provider: Current LLM provider (openai, anthropic, google, azure_ai)
        - effective_model: Current model ID
        - is_locked: Whether model config is admin-locked
        - is_model_selection_open: Whether users can select different models
        - available_llm_providers: List of all available LLM providers
        - available_anthropic_models: List of available Anthropic model IDs
    - temperature_config: Temperature configuration
        - effective_temperature: Current temperature value
        - min_temperature: Minimum allowed temperature (0.0)
        - max_temperature: Maximum allowed temperature (2.0)
        - is_locked: Whether temperature is admin-locked
    - extended_thinking_config: Extended thinking configuration (Claude 4/3.7 only)
        - effective_enable_extended_thinking: Whether extended thinking is enabled
        - effective_thinking_budget_tokens: Token budget for thinking
        - min_thinking_budget_tokens: Minimum budget (1000)
        - max_thinking_budget_tokens: Maximum budget (100000)
        - is_locked: Whether extended thinking config is admin-locked

    The response also includes:
    - available_tiles: List of all tile objects
    - count: Total number of available tiles
    - usage: Guide for mapping tile config fields to call_tile_chat parameters

    Returns:
        JSON string with list of available tiles and their configurations.
    """
    try:
        tiles = []

        # Extract user identity from RunnableConfig for permission filtering
        configurable = config.get("configurable", {}) if config else {}
        username = configurable.get("username", "")
        groups = configurable.get("groups", [])

        # Get database session for querying locked configurations
        session_gen = get_session()
        session = next(session_gen)

        try:
            mcp_repo = AgentMCPRepository(session)

            for agent_name, app in agent_service.get_all_apps().items():
                try:
                    config_username = username if (username and app.is_user_specific()) else None

                    # Get default MCP configuration
                    default_enabled_mcps = list(app.get_enabled_mcp_servers())
                    available_mcps = list(app.get_available_mcp_servers())
                    # available_mcps = [s for s in available_mcps if s != "pdw-redshift"]

                    # Check for locked MCP configuration (user-specific when applicable)
                    mcp_config_data = mcp_repo.get_complete_configuration_for_agent(
                        agent_name, config_username
                    )
                    if mcp_config_data and mcp_config_data.get("is_locked"):
                        effective_mcps = mcp_config_data.get(
                            "mcp_servers", default_enabled_mcps
                        )
                        mcp_ranking_data = mcp_config_data.get("mcp_ranking")
                        tool_selections_data = mcp_config_data.get("tool_selections")
                        mcp_is_locked = True
                    else:
                        effective_mcps = default_enabled_mcps
                        mcp_ranking_data = None
                        tool_selections_data = None
                        mcp_is_locked = False

                    # Check for locked model configuration (user-specific when applicable)
                    model_config = _model_service.get_configuration(
                        session, agent_name, config_username
                    )
                    if model_config:
                        effective_llm_provider = model_config.model_provider
                        effective_model = model_config.model_id
                        model_is_locked = True
                    else:
                        effective_llm_provider = DEFAULT_LLM_PROVIDER
                        effective_model = DEFAULT_MODEL
                        model_is_locked = False

                    # Check if model selection is open for this agent
                    is_model_selection_open = app.is_model_selection_open()

                    # Check for locked temperature configuration (user-specific when applicable)
                    temp_config = _temperature_service.get_configuration(
                        session, agent_name, config_username
                    )
                    if temp_config:
                        effective_temperature = temp_config.temperature
                        temp_is_locked = True
                    else:
                        effective_temperature = DEFAULT_TEMPERATURE
                        temp_is_locked = False

                    # Check for locked extended thinking configuration
                    thinking_config = _extended_thinking_service.get_configuration(
                        session, agent_name, config_username
                    )
                    if thinking_config:
                        effective_extended_thinking = (
                            thinking_config.enable_extended_thinking
                        )
                        effective_thinking_budget = (
                            thinking_config.thinking_budget_tokens
                        )
                        thinking_is_locked = True
                    else:
                        effective_extended_thinking = DEFAULT_ENABLE_EXTENDED_THINKING
                        effective_thinking_budget = DEFAULT_THINKING_BUDGET_TOKENS
                        thinking_is_locked = False

                    tile_info = {
                        "name": agent_name,
                        "display_name": app.get_app_name(),
                        "agent_name": agent_name,
                        "app_name": app.get_app_name(),
                        "mcp_config": {
                            "effective_enabled_mcps": effective_mcps,
                            "available_mcps": available_mcps,
                            "mcp_ranking": mcp_ranking_data,
                            "tool_selections": tool_selections_data,
                            "is_locked": mcp_is_locked,
                        },
                        "model_config": {
                            "effective_llm_provider": effective_llm_provider,
                            "effective_model": effective_model,
                            "is_locked": model_is_locked,
                            "is_model_selection_open": is_model_selection_open,
                            "available_llm_providers": AVAILABLE_LLM_PROVIDERS,
                            "available_anthropic_models": AVAILABLE_ANTHROPIC_MODELS,
                        },
                        "temperature_config": {
                            "effective_temperature": effective_temperature,
                            "min_temperature": MIN_TEMPERATURE,
                            "max_temperature": MAX_TEMPERATURE,
                            "is_locked": temp_is_locked,
                        },
                        "extended_thinking_config": {
                            "effective_enable_extended_thinking": effective_extended_thinking,
                            "effective_thinking_budget_tokens": effective_thinking_budget,
                            "min_thinking_budget_tokens": MIN_THINKING_BUDGET_TOKENS,
                            "max_thinking_budget_tokens": MAX_THINKING_BUDGET_TOKENS,
                            "is_locked": thinking_is_locked,
                        },
                    }

                    # Filter by user access permissions
                    if username and not can_view_agent(username, groups, agent_name):
                        continue

                    tiles.append(tile_info)
                except (AttributeError, ValueError) as e:
                    logger.debug(f"Skipping agent {agent_name}: {e}")
                    continue
        finally:
            # Clean up database session
            try:
                next(session_gen)
            except StopIteration:
                pass

        return json.dumps(
            {
                "available_tiles": tiles,
                "count": len(tiles),
                "usage": {
                    "agent_type": "Use the 'name' field as the agent_type parameter",
                    "enabled_mcps": "Use comma-separated values from 'mcp_config.effective_enabled_mcps' or 'available_mcps'",
                    "mcp_ranking": 'Optional JSON string like \'[{"id":"grab-data","rank":1}]\'. Use mcp_config.mcp_ranking if locked.',
                    "tool_selections": "Optional JSON string. Use mcp_config.tool_selections if locked.",
                    "llm_provider": "Use model_config.effective_llm_provider or: openai, anthropic, google, azure_ai",
                    "temperature": "Use temperature_config.effective_temperature or value between min and max",
                    "session_id": "Leave empty for new conversation, or pass returned session_id to continue",
                },
            },
            indent=2,
        )

    except Exception as e:
        logger.error(f"Error listing available tiles: {e}")
        return json.dumps({"error": f"Error listing available tiles: {e!s}"})

"""
LangGraph MCP Agent with PostgreSQL Persistence

This agent uses langchain-mcp-adapters to connect to remote MCP servers and expose their tools to a LangGraph ReAct agent.
It uses AsyncPostgresSaver for persistent chat history and conversation state.

Usage:
    from app.agents.adk_agent import create_agent, LLMProvider, EnterpriseGPTAnthropicModel
    agent, client = await create_agent(
        username="user",
        agent_type=AgentType.INSIGHTS_GENERATION,
        llm_provider=LLMProvider.ANTHROPIC,
        anthropic_model=EnterpriseGPTAnthropicModel.CLAUDE_35_SONNET
    )
"""
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.agents.agent_utils import (
    DatabaseHelper,
    load_agent_instruction,
    setup_openai_api_key,
)
from app.agents.config import EnterpriseGPTAnthropicModel, LLMProvider
from app.agents.mcp_selector import (
    create_all_server_configs,
    filter_server_configs,
    filter_tools_by_user_selection,
    get_enabled_mcp_servers,
    log_connection_summary,
    log_token_status,
)
from app.agents.services.mcp_auth_service import MCPAuthService
from app.agents.services.mcp_connection_service import MCPConnectionService
from app.core.config import app_config
from app.llm.router import ModelRouter
from app.streaming.agent_config import (
    bind_system_message_to_llm,
    configure_agent_with_limits,
)
from app.streaming.constants import AGENT_DEFAULT_RECURSION_LIMIT
from app.streaming.stream_manager import create_react_agent
from app.tools.file_reader_tool import list_uploaded_files, read_uploaded_file
from app.tools.system_context_tool import create_user_specific_system_context_tools
from app.utils.constants import (
    DEFAULT_AZURE_AI_MODEL,
    DEFAULT_GOOGLE_MODEL,
    DEFAULT_OPENAI_MODEL,
    DEFAULT_TEMPERATURE,
)

logger = logging.getLogger(__name__)


async def _get_upstream_token_for_service(
    session_id: str | None,
    service_name: str,
    client_id: str
) -> str | None:
    """
    Generic function to get upstream token for any MCP service using OIDC JWT token extraction.

    This function follows the same pattern as model_selection.py and system_prompts.py:
    1. Get JWT token from Redis session store
    2. Verify the JWT token
    3. Return the verified token for MCP client authorization

    Args:
        session_id: Session ID from request cookies
        service_name: Name of the service (for logging purposes)
        client_id: Client ID to use for impersonation

    Returns:
        Valid JWT token string if available, None otherwise
    """
    logger.info(f"ADK Agent: Getting {service_name} token for session ID: {session_id}")

    if not session_id:
        logger.info(f"No session_id provided - {service_name} MCP client will use empty token")
        return None

    try:
        # Import here to avoid circular imports
        from app.routes.oidc import oidc_auth_manager

        # Get JWT token from Redis session store (same pattern as model_selection.py)
        id_token = oidc_auth_manager.session_store.get_session_token(session_id, "id_token")
        logger.info(f"ADK Agent: JWT token from session {session_id}: {'Found' if id_token else 'Not found'}")

        if not id_token:
            logger.warning(f"No JWT token found in session {session_id}")
            return None

        # Verify the JWT token with JWK rotation fallback
        from app.utils.jwt_utils import verify_token_with_jwk_fallback
        decoded_claims = await verify_token_with_jwk_fallback(id_token)
        logger.info(f"ADK Agent: JWT token verified successfully for {service_name} MCP client")
        logger.info(f"ADK Agent: Decoded JWT claims keys: {list(decoded_claims.keys())}")

        upstream_token_str = await oidc_auth_manager.impersonate_user(
            access_token=id_token,
            upstream_connector_id="dex",
            upstream_client_id=client_id,
            scopes=app_config.oidc_scopes.split(" "),
            add_aud_to_scopes=True,
        )

        return upstream_token_str

    except Exception:
        logger.exception("Error getting %s JWT token from session %s", service_name, session_id)
        return None




async def get_midas_upstream_token(session_id: str | None) -> str | None:
    """Get Midas-specific upstream token using OIDC JWT token extraction."""
    return await MCPAuthService.get_midas_token(session_id)


async def get_hubble_upstream_token(session_id: str | None) -> str | None:
    """Get hubble upstream token using OIDC JWT token extraction."""
    return await MCPAuthService.get_hubble_token(session_id)


async def get_superset_upstream_token(session_id: str | None) -> str | None:
    """Get superset upstream token using OIDC JWT token extraction."""
    return await MCPAuthService.get_superset_token(session_id)

async def get_glean_upstream_token(session_id: str | None) -> str | None:
    """Get Glean upstream token using OIDC JWT token extraction via Dex connector."""
    return await MCPAuthService.get_glean_token(session_id)


async def get_pdw_redshift_upstream_token(session_id: str | None) -> str | None:
    """Get PDW Redshift upstream token using OIDC JWT token extraction."""
    return await MCPAuthService.get_pdw_redshift_token(session_id)


async def get_slack_upstream_token(session_id: str | None) -> str | None:
    """Get Slack upstream token from session (OAuth user token)."""
    return await MCPAuthService.get_slack_token(session_id)


async def get_gitlab_mcp_upstream_token(session_id: str | None) -> str | None:
    """Get GitLab MCP upstream token from session, decrypting and auto-refreshing as needed."""
    token = await MCPAuthService.get_gitlab_mcp_token(session_id)
    if token:
        logger.info("✅ Found GitLab MCP token in session")
    else:
        logger.info("ℹ️ No GitLab MCP token found in session")
    return token


async def get_gws_upstream_token(session_id: str | None) -> str | None:
    """Get Google Workspace MCP token from session (OAuth user token)."""
    return await MCPAuthService.get_gws_token(session_id)


async def get_atlassian_upstream_token(session_id: str | None) -> str | None:
    """
    Get Atlassian upstream token (decrypts from Redis).
    """
    return await MCPAuthService.get_atlassian_token(session_id)


async def get_ring_upstream_token(session_id: str | None) -> str | None:
    """Get Ring upstream token using OIDC JWT token extraction."""
    return await MCPAuthService.get_ring_token(session_id)


async def try_connect_to_mcp_server(server_name: str, server_config: dict) -> tuple[Any | None, list]:
    """Try to connect to a single MCP server and get its tools."""
    return await MCPConnectionService.try_connect_to_mcp_server(server_name, server_config)


def _create_namespaced_tool(original_tool: Any, new_name: str, server_name: str) -> Any:
    """Create a namespaced copy of a tool to avoid name conflicts."""
    return MCPConnectionService.create_namespaced_tool(original_tool, new_name, server_name)


async def close_mcp_clients(clients: list) -> None:
    """Close multiple MCP clients properly."""
    await MCPConnectionService.close_mcp_clients(clients)


def get_llm(
    provider: LLMProvider = LLMProvider.OPENAI,
    openai_model: str = DEFAULT_OPENAI_MODEL,
    anthropic_model: str | None = EnterpriseGPTAnthropicModel.CLAUDE_35_SONNET.value,
    google_model: str | None = DEFAULT_GOOGLE_MODEL,
    azure_ai_model: str | None = DEFAULT_AZURE_AI_MODEL,
    temperature: float = DEFAULT_TEMPERATURE,
    timeout: int | None = 600,
    max_tokens: int | None = 50000,
    enable_extended_thinking: bool = False,
    thinking_budget_tokens: int | None = None,
    agent_name: str | None = None,
    use_non_tracking_gpt_key: bool = True
) -> Any:
    """Get the appropriate LLM using EnterpriseGPT Unified API via ModelRouter."""
    # TEMPORARILY DISABLE EXTENDED THINKING FOR MAINTENANCE
    if enable_extended_thinking:
        logger.info("Extended thinking was requested but is temporarily disabled for maintenance")
    enable_extended_thinking = False

    return ModelRouter.create_llm(
        provider=provider,
        openai_model=openai_model,
        anthropic_model=anthropic_model,
        google_model=google_model,
        azure_ai_model=azure_ai_model,
        temperature=temperature,
        timeout=timeout,
        max_tokens=max_tokens,
        enable_extended_thinking=enable_extended_thinking,
        thinking_budget_tokens=thinking_budget_tokens,
        agent_name=agent_name,
        use_non_tracking_gpt_key=use_non_tracking_gpt_key
    )


class MCPConnectionManager:
    """Manages MCP connections and tool setup."""


    @staticmethod
    async def setup_mcp_connections(enabled_mcps, agent_type, mcp_ranking, tool_selections, session_id):
        """Setup MCP connections and return tools and client manager."""
        logger.info("=== Starting selective MCP server connections ===")

        # Get enabled MCP servers and tokens
        enabled_mcp_servers = get_enabled_mcp_servers(enabled_mcps, agent_type, mcp_ranking, tool_selections)
        midas_token = await get_midas_upstream_token(session_id)
        hubble_token = await get_hubble_upstream_token(session_id)
        superset_token = await get_superset_upstream_token(session_id)
        pdw_redshift_token = await get_pdw_redshift_upstream_token(session_id)
        glean_token = await get_glean_upstream_token(session_id)
        atlassian_token = await get_atlassian_upstream_token(session_id)
        slack_token = await get_slack_upstream_token(session_id)
        gitlab_mcp_token = await get_gitlab_mcp_upstream_token(session_id)
        ring_token = await get_ring_upstream_token(session_id)
        gws_token = await get_gws_upstream_token(session_id)

        # Create and filter server configurations
        all_server_configs = create_all_server_configs(midas_token, hubble_token, superset_token, glean_token, pdw_redshift_token, atlassian_token, slack_token, gitlab_mcp_token, ring_token, gws_token)
        server_configs = filter_server_configs(all_server_configs, enabled_mcp_servers)
        log_token_status(enabled_mcp_servers, midas_token, hubble_token, superset_token, glean_token, pdw_redshift_token, atlassian_token, slack_token, ring_token, gitlab_mcp_token, gws_token)

        # Connect to servers
        all_mcp_tools, client_manager, successful_clients_count = await MCPConnectionManager.connect_to_mcp_servers(
            server_configs, tool_selections, enabled_mcps, enabled_mcp_servers, all_server_configs
        )
        return all_mcp_tools, client_manager, enabled_mcp_servers, successful_clients_count

    @staticmethod
    async def connect_to_mcp_servers(server_configs, tool_selections, enabled_mcps, enabled_mcp_servers, all_server_configs):
        """Connect to MCP servers and handle tool namespacing."""
        successful_clients = []
        all_mcp_tools = []
        connection_results = {}
        tool_name_registry = set()

        for server_name, server_config in server_configs.items():
            logger.info("Connecting to %s (enabled in sidebar)...", server_name)
            client, tools = await try_connect_to_mcp_server(server_name, server_config)

            if client and tools:
                successful_clients.append(client)
                namespaced_tools = MCPConnectionManager.process_server_tools(tools, server_name, tool_selections, tool_name_registry)
                all_mcp_tools.extend(namespaced_tools)

                connection_results[server_name] = f"✅ Connected ({len(namespaced_tools)}/{len(tools)} tools)"
                logger.info("✅ %s: Connected successfully with %d/%d tools", server_name, len(namespaced_tools), len(tools))
            else:
                connection_results[server_name] = "❌ Failed"
                logger.warning("❌ %s: Connection failed, continuing without this server", server_name)

        # Log overall connection summary
        log_connection_summary(enabled_mcps or [], enabled_mcp_servers, connection_results, all_server_configs, len(successful_clients))
        logger.info("Total MCP tools collected: %d", len(all_mcp_tools))

        # Create simple client manager
        class MultiMCPClientManager:
            def __init__(self, clients):
                self.clients = clients

            async def close(self):
                await close_mcp_clients(self.clients)

        client_manager = MultiMCPClientManager(successful_clients) if successful_clients else None
        return all_mcp_tools, client_manager, len(successful_clients)

    @staticmethod
    def process_server_tools(tools: list[Any], server_name: str, tool_selections: dict[str, list[str]] | None, tool_name_registry: set[str]) -> list[Any]:
        """Process tools from a server, applying filtering and namespacing."""
        filtered_tools = filter_tools_by_user_selection(tools, server_name, tool_selections)
        namespaced_tools = []

        for tool in filtered_tools:
            tool_name = getattr(tool, "name", "unknown")

            if tool_name in tool_name_registry:
                # Conflict detected - namespace this duplicate tool
                namespaced_name = f"{server_name}_{tool_name}"
                logger.warning("Tool name conflict: '%s' from %s -> '%s'", tool_name, server_name, namespaced_name)
                namespaced_tool = _create_namespaced_tool(tool, namespaced_name, server_name)
                namespaced_tools.append(namespaced_tool)
                tool_name_registry.add(namespaced_name)
            else:
                # No conflict - add as is
                namespaced_tools.append(tool)
                tool_name_registry.add(tool_name)
                logger.debug("Added tool: %s from %s", tool_name, server_name)

        return namespaced_tools

    @staticmethod
    def setup_local_tools(
        username: str | None,
        agent_type: str,
        selected_skills: list[str] | None = None,
        is_sub_agent: bool = False
    ) -> list[Any]:
        """Setup local tools including file reader, CSV tools, system context tools, and skills tools."""
        from app.tools.csv_tools import (
            filter_csv_by_column,
            get_csv_column_summary,
            get_csv_metadata,
            read_csv_chunk,
            validate_instrumentation_data,
        )
        from app.tools.eval_tools import (
            generate_eval_scorecard,
            get_dataset_id,
            run_brick_evaluation,
        )

        user_specific_context_tools = create_user_specific_system_context_tools(username, agent_type)

        # Core file tools
        file_tools = [read_uploaded_file, list_uploaded_files]

        # CSV processing tools (for handling large CSV files efficiently)
        csv_tools = [
            get_csv_metadata,
            read_csv_chunk,
            filter_csv_by_column,
            get_csv_column_summary,
            validate_instrumentation_data,
        ]

        eval_tools = [
            get_dataset_id,
            run_brick_evaluation,
            generate_eval_scorecard,
        ]

        from app.tools.compaction_retrieval_tool import retrieve_compacted_content

        all_tools = [*file_tools, *csv_tools, *user_specific_context_tools, *eval_tools, retrieve_compacted_content]

        # Add tile tools if feature is enabled and the agent is not a sub-agent
        # no-op change to fix merge conflict
        if app_config.feature_enable_tile_tools and not is_sub_agent:
            from app.tools.tile_tools import call_tile_chat, list_available_tiles
            all_tools.extend([list_available_tiles, call_tile_chat])

        # Add skill tools (Level 2 + Level 3) when the user has selected skills.
        # The SkillToolRegistry assembles the full tool set modularly — new skill
        # capabilities can be added by registering factories in
        # app/tools/skills/registry.py without touching this file.
        if selected_skills:
            from app.tools.skills import SkillToolRegistry

            skill_tools = SkillToolRegistry.get_skill_tools(selected_skills)
            all_tools.extend(skill_tools)
        else:
            logger.debug("No skills selected — skill tools not added (base capabilities only)")

        return all_tools

class AgentFactoryBuilder:
    """Handles the complex setup logic for creating agent factories."""

    def __init__(self, username: str | None, agent_type: str, session_id: str | None) -> None:
        self.username = username
        self.agent_type = agent_type
        self.session_id = session_id
        self.current_file_path = Path(__file__).resolve()

    async def setup_credentials(self) -> None:
        """Setup user credentials and API keys."""
        logger.info("Retrieving credentials for user: %s", self.username)
        credentials = await DatabaseHelper.get_user_credentials(self.username)
        setup_openai_api_key(credentials)

    async def setup_tools_and_connections(
        self,
        enabled_mcps: list[str] | None,
        mcp_ranking: list[dict] | None,
        tool_selections: dict[str, list[str]] | None,
        selected_skills: list[str] | None = None,
        is_sub_agent: bool = False
    ) -> tuple[list[Any], Any, list[str], int]:
        """Setup MCP connections and combine with local tools."""
        # Setup MCP connections and tools
        all_mcp_tools, client_manager, enabled_mcp_servers, successful_clients_count = await MCPConnectionManager.setup_mcp_connections(
            enabled_mcps, self.agent_type, mcp_ranking, tool_selections, self.session_id
        )

        # Setup local tools (includes skills tool if skills are selected)
        local_tools = MCPConnectionManager.setup_local_tools(self.username, self.agent_type, selected_skills, is_sub_agent)

        # Combine all tools
        tools = all_mcp_tools + local_tools
        logger.info("Final tool count: %d MCP + %d local = %d total", len(all_mcp_tools), len(local_tools), len(tools))

        # Log available tools
        if logger.isEnabledFor(logging.INFO):
            logger.info("Available tools:")
            for i, tool in enumerate(tools):
                tool_name = getattr(tool, "name", "unknown")
                if i < len(all_mcp_tools):
                    tool_source = "MCP"
                elif tool_name in ["refresh_system_context", "list_system_context_files"]:
                    tool_source = "System Context"
                else:
                    tool_source = "Local"
                logger.info("  %d. %s (%s)", i+1, tool_name, tool_source)

        return tools, client_manager, enabled_mcp_servers, successful_clients_count

    async def load_instructions(
        self,
        enabled_mcp_servers: list[str],
        mcp_ranking: list[dict] | None,
        tool_selections: dict[str, list[str]] | None,
        selected_skills: list[str] | None = None,
        app_type: str | None = None,
    ) -> str:
        """
        Load agent instructions from various sources.

        Args:
            enabled_mcp_servers: List of MCP server names to load instructions for
            mcp_ranking: Optional ranking info for MCPs
            tool_selections: Optional tool selections per MCP server
            selected_skills: Optional list of skill IDs to inject
            app_type: Optional application type

        Returns:
            Complete formatted agent instruction string
        """
        return await load_agent_instruction(
            self.current_file_path,
            self.username,
            self.agent_type,
            enabled_mcp_servers,
            self.session_id,
            mcp_ranking,
            tool_selections,
            selected_skills,
            app_type=app_type,
        )

    def create_agent_factory_function(
        self,
        tools: list[Any],
        instruction: str,
        successful_clients_count: int,
        all_mcp_tools: list[Any],
        local_tools: list[Any],
        enabled_mcp_servers: list[str]
    ) -> Callable:
        """Create the actual agent factory function."""
        def agent_factory(
            checkpointer: Any,
            llm_provider: LLMProvider = LLMProvider.ANTHROPIC,
            openai_model: str = DEFAULT_OPENAI_MODEL,
            anthropic_model: str | None = EnterpriseGPTAnthropicModel.CLAUDE_35_SONNET.value,
            google_model: str | None = DEFAULT_GOOGLE_MODEL,
            azure_ai_model: str | None = DEFAULT_AZURE_AI_MODEL,
            temperature: float = DEFAULT_TEMPERATURE,
            timeout: int | None = 600,
            max_tokens: int | None = 8000,
            enable_extended_thinking: bool = False,
            thinking_budget_tokens: int | None = None,
            use_non_tracking_gpt_key: bool = True
        ) -> Any:
            """Factory function that creates agents with specific model parameters."""
            provider_name = str(llm_provider)
            logger.info("Agent factory creating agent with %s model", provider_name)

            # Create and configure LLM
            try:
                llm = get_llm(
                    provider=llm_provider,
                    openai_model=openai_model,
                    anthropic_model=anthropic_model,
                    google_model=google_model,
                    azure_ai_model=azure_ai_model,
                    temperature=temperature,
                    timeout=timeout,
                    max_tokens=max_tokens,
                    enable_extended_thinking=enable_extended_thinking,
                    thinking_budget_tokens=thinking_budget_tokens,
                    agent_name=self.agent_type,
                    use_non_tracking_gpt_key=use_non_tracking_gpt_key
                )
            except Exception as e:
                logger.exception("Failed to create LLM with provider %s", llm_provider)
                error_msg = f"Failed to create LLM: {e}"
                raise ValueError(error_msg) from e

            # Configure LLM with instructions and thinking settings
            if instruction:
                llm = bind_system_message_to_llm(llm, instruction)

            llm._enable_extended_thinking = enable_extended_thinking
            if not enable_extended_thinking:
                logger.info("Structured output will be applied in call_model for thinking blocks")

            # Create agent
            if tools:
                agent = create_react_agent(llm, tools, state_modifier=instruction, checkpointer=checkpointer)
                agent = configure_agent_with_limits(agent, AGENT_DEFAULT_RECURSION_LIMIT)

                # Log success
                total_count = len(all_mcp_tools) + len(local_tools)
                logger.info("LangGraph Agent created with persistence using %s", provider_name)
                logger.info("Tool Summary: %d total (%d MCP from %d/%d servers + %d local + system context tools)",
                           total_count, len(all_mcp_tools), successful_clients_count, len(enabled_mcp_servers), len(local_tools))

                if successful_clients_count == len(enabled_mcp_servers):
                    logger.info("Full analytics capabilities available - all enabled MCP servers connected")
                elif successful_clients_count > 0:
                    logger.info("Partial analytics capabilities - some MCP servers failed")
                else:
                    logger.info("Limited capabilities - no MCP servers available, local tools only")

                logger.info("System context integration active - agents can access uploaded context files dynamically")
            else:
                logger.warning("Creating agent without tools (fallback mode)")
                agent = create_react_agent(llm, [], state_modifier=instruction, checkpointer=checkpointer)
                agent = configure_agent_with_limits(agent, AGENT_DEFAULT_RECURSION_LIMIT)
                logger.info("LangGraph Agent created with persistence using %s but without any tools", provider_name)

            return agent

        return agent_factory


async def create_agent_factory(
    username: str | None = None,
    agent_type: str = "insights_generation",
    llm_provider: LLMProvider = LLMProvider.OPENAI,  # noqa: ARG001
    openai_model: str = DEFAULT_OPENAI_MODEL,  # noqa: ARG001
    anthropic_model: str | None = EnterpriseGPTAnthropicModel.CLAUDE_35_SONNET.value,  # noqa: ARG001
    google_model: str | None = DEFAULT_GOOGLE_MODEL,  # noqa: ARG001
    azure_ai_model: str | None = DEFAULT_AZURE_AI_MODEL,  # noqa: ARG001
    temperature: float = DEFAULT_TEMPERATURE,  # noqa: ARG001
    timeout: int | None = 600,  # noqa: ARG001
    max_tokens: int | None = 8000,  # noqa: ARG001
    enable_extended_thinking: bool = False,  # noqa: ARG001
    thinking_budget_tokens: int | None = None,  # noqa: ARG001
    session_id: str | None = None,
    enabled_mcps: list[str] | None = None,
    mcp_ranking: list[dict] | None = None,
    tool_selections: dict[str, list[str]] | None = None,
    selected_skills: list[str] | None = None,
    app_type: str | None = None,
    is_sub_agent: bool = False,
    system_prompt_override: str | None = None,
) -> tuple[Any, Any]:
    """
    Creates a model-agnostic agent factory that can build agents with different models at runtime.

    Args:
        selected_skills: Optional list of skill IDs to inject into agent instructions

    Returns:
        agent_factory: Function that takes model parameters and checkpointer, returns compiled agent.
        client_manager: The MCP client manager for cleanup.
    """
    builder = AgentFactoryBuilder(username, agent_type, session_id)

    # Setup credentials
    await builder.setup_credentials()

    # Setup tools and connections (includes skills tool if skills selected)
    tools, client_manager, enabled_mcp_servers, successful_clients_count = (
        await builder.setup_tools_and_connections(enabled_mcps, mcp_ranking, tool_selections, selected_skills, is_sub_agent)
    )

    # Load instructions (with progressive disclosure for skills)
    instruction = await builder.load_instructions(
        enabled_mcp_servers, mcp_ranking, tool_selections, selected_skills, app_type=app_type
    )
    if system_prompt_override:
        instruction = system_prompt_override

    # Separate MCP and local tools for logging
    all_mcp_tools, local_tools = tools[:-2], tools[-2:]  # Assuming last 2 are always local tools

    # Create and return the factory function
    agent_factory = builder.create_agent_factory_function(
        tools, instruction, successful_clients_count, all_mcp_tools, local_tools, enabled_mcp_servers
    )

    # Attach metadata for token counting
    agent_factory._system_prompt = instruction  # noqa: SLF001
    agent_factory._tools = tools  # noqa: SLF001

    return agent_factory, client_manager


async def create_agent(
    username: str | None = None,
    agent_type: str = "insights_generation",
    llm_provider: LLMProvider = LLMProvider.OPENAI,
    openai_model: str = DEFAULT_OPENAI_MODEL,  # Use constant from config
    anthropic_model: str | None = EnterpriseGPTAnthropicModel.CLAUDE_35_SONNET.value,
    google_model: str | None = DEFAULT_GOOGLE_MODEL,  # Use constant from config
    azure_ai_model: str | None = DEFAULT_AZURE_AI_MODEL,  # Use constant from config
    temperature: float = DEFAULT_TEMPERATURE,  # Use constant from config
    timeout: int | None = 600,
    max_tokens: int | None = 8000,
    enable_extended_thinking: bool = False,
    thinking_budget_tokens: int | None = None,
    session_id: str | None = None,
    enabled_mcps: list[str] | None = None,
    mcp_ranking: list[dict] | None = None,
    use_non_tracking_gpt_key: bool = True,
    is_sub_agent: bool = False,
) -> tuple[Any, Any]:
    """
    Creates a LangGraph ReAct Agent equipped with tools from remote MCP Servers and persistence.

    Note: This function is kept for backward compatibility. New code should use create_agent_factory
    for better per-message model selection support.

    Note: This returns an uncompiled agent that needs to be compiled with a checkpointer when used.

    Args:
        username: Username to retrieve user-specific credentials from vault.
        agent_type: Type of agent to create, determining which MCP tools to enable.
        llm_provider: The LLM provider to use (OpenAI, Anthropic, Google, or Azure AI).
        openai_model: OpenAI model name (used when provider is OPENAI).
        anthropic_model: Anthropic model name (used when provider is ANTHROPIC).
        google_model: Google model name (used when provider is GOOGLE).
        azure_ai_model: Azure AI model name (used when provider is AZURE_AI).
        temperature: Temperature for the model.
        timeout: Request timeout in seconds.
        max_tokens: Maximum tokens for response (mainly for Anthropic).
        enable_extended_thinking: Whether to enable extended thinking for the model.
        thinking_budget_tokens: The budget in tokens for extended thinking.
        session_id: Session ID to retrieve JWT token for MCP client authorization.
        enabled_mcps: List of enabled MCP IDs from the sidebar (e.g., ['grab_data', 'midas', 'jarvis']).
                     If None, defaults to all available MCPs for backward compatibility.

    Returns:
        agent_builder: The agent builder function that takes a checkpointer and returns compiled agent.
        client: The MCP client for cleanup.
    """
    # Use the new factory-based approach for backward compatibility
    agent_factory, client_manager = await create_agent_factory(
        username=username,
        agent_type=agent_type,
        llm_provider=llm_provider,
        openai_model=openai_model,
        anthropic_model=anthropic_model,
        google_model=google_model,
        azure_ai_model=azure_ai_model,
        temperature=temperature,
        timeout=timeout,
        max_tokens=max_tokens,
        enable_extended_thinking=enable_extended_thinking,
        thinking_budget_tokens=thinking_budget_tokens,
        session_id=session_id,
        enabled_mcps=enabled_mcps,
        mcp_ranking=mcp_ranking,
        is_sub_agent=is_sub_agent
    )

    def agent_builder(checkpointer):
        """Legacy agent builder that uses fixed model parameters"""
        return agent_factory(
            checkpointer=checkpointer,
            llm_provider=llm_provider,
            openai_model=openai_model,
            anthropic_model=anthropic_model,
            google_model=google_model,
            azure_ai_model=azure_ai_model,
            temperature=temperature,
            timeout=timeout,
            max_tokens=max_tokens,
            enable_extended_thinking=enable_extended_thinking,
            thinking_budget_tokens=thinking_budget_tokens,
            use_non_tracking_gpt_key=use_non_tracking_gpt_key
        )

    return agent_builder, client_manager


async def close_agent_resources(client_manager: Any) -> None:
    """
    Close agent resources properly.

    Args:
        client_manager: The MCP client manager or single client to close
    """
    from app.agents.agent_utils import ToolsetManager

    if client_manager:
        try:
            # Check if it's our MultiMCPClientManager or a regular client
            if hasattr(client_manager, "clients"):
                # New MultiMCPClientManager - use its close method
                await client_manager.close()
            else:
                # Legacy single client (for backwards compatibility) - use safe_close_toolset
                await ToolsetManager.safe_close_toolset(client_manager)
        except Exception as e:
            logger.error(f"Error closing MCP client(s): {e}")

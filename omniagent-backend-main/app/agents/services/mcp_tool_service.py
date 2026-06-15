"""
MCP Tool Management Service

This service handles tool filtering, formatting, conflict resolution, and other
tool-related operations for MCP servers. It extracts tool management logic
from mcp_selector.py and adk_agent.py.
"""

import logging
import re
from typing import Any, Optional

from app.services.cache_service import RedisCache

logger = logging.getLogger(__name__)

# Cache TTL for MCP tool lists (1 hour = 3600 seconds)
MCP_TOOLS_CACHE_TTL_SECONDS = 3600

# Content sanitization limits for different content types
MAX_DISPLAY_NAME_LENGTH = 100
MAX_TOOL_NAME_LENGTH = 150
MAX_TOOL_DESCRIPTION_LENGTH = 2500
MAX_PARAM_NAME_LENGTH = 100
MAX_PARAM_TYPE_LENGTH = 50
MAX_PARAM_DESCRIPTION_LENGTH = 2000
DEFAULT_MAX_CONTENT_LENGTH = 10000


class MCPToolService:
    """Service for managing MCP tools including filtering, formatting, and conflict resolution."""

    @staticmethod
    def _sanitize_content(content: str, max_length: int = DEFAULT_MAX_CONTENT_LENGTH, allow_markdown: bool = False) -> str:
        """
        Sanitize content to prevent prompt injection attacks.

        Args:
            content: The content to sanitize
            max_length: Maximum allowed length for the content
            allow_markdown: Whether to allow basic markdown formatting

        Returns:
            Sanitized content safe for inclusion in prompts
        """
        if not isinstance(content, str):
            content = str(content)

        # Remove null bytes and control characters using shared utilities
        from app.utils.text_processing_utils import TextCleaner
        content = TextCleaner.remove_control_characters(content, keep_tabs=True, keep_newlines=True)

        # Truncate to prevent excessively long content
        if len(content) > max_length:
            content = content[:max_length] + "..."
            logger.warning(f"Content truncated to {max_length} characters for security")

        # Remove potential prompt injection patterns
        dangerous_patterns = [
            r"(?i)\b(ignore|disregard|forget|override)\s+(all\s+)?(previous\s+)?(instructions?|prompts?|rules?)\b",
            r"(?i)\bsystem\s*:",
            r"(?i)\bassistant\s*:",
            r"(?i)\bhuman\s*:",
            r"(?i)\buser\s*:",
            r"(?i)\b(act\s+as|pretend\s+to\s+be|role\s*play|you\s+are\s+now)\b",
            r"(?i)\b(jailbreak|escape|bypass)\b",
            r"(?i)\b(secret|confidential|classified)\s+(information|data|content)\b",
        ]

        for pattern in dangerous_patterns:
            content = re.sub(pattern, "[FILTERED]", content)

        # If markdown not allowed, escape markdown characters
        if not allow_markdown:
            markdown_chars = ["*", "_", "`", "#", ">", "|", "[", "]", "(", ")"]
            for char in markdown_chars:
                content = content.replace(char, f"\\{char}")
        else:
            # Even if markdown allowed, prevent header injection
            content = re.sub(r"^#+\s", "• ", content, flags=re.MULTILINE)
            # Prevent code block injection
            content = content.replace("```", "\\`\\`\\`")

        # Remove excessive whitespace and newlines using shared utilities
        content = TextCleaner.remove_excessive_whitespace(content, max_newlines=2, max_spaces=1)

        return content.strip()

    @staticmethod
    def filter_tools_by_user_selection(
        tools: list[Any],
        server_name: str,
        tool_selections: dict[str, list[str] | None] | None = None
    ) -> list[Any]:
        """
        Filter tools based on user's tool selections for a specific server.

        Args:
            tools: List of tool objects from the MCP server
            server_name: Name of the MCP server
            tool_selections: Dictionary mapping server names to lists of selected tool names.
                           Values can be:
                           - None (dict value): all tools available for that server
                           - []: no tools available for that server
                           - ["tool1", "tool2"]: only those specific tools

        Returns:
            Filtered list of tools based on user selections, or all tools if no selection specified
        """
        if not tool_selections:
            # No tool selection specified (None or empty dict {}), return all tools (backward compatibility)
            logger.warning(f"⚠️ FALLBACK: No tool_selections provided (value={tool_selections}), using all {len(tools)} tools from {server_name} (backward compatibility)")
            return tools

        if server_name not in tool_selections:
            # Server not in tool_selections means it's deactivated, return no tools
            logger.info(f"🔧 Server {server_name} not in tool_selections (deactivated), filtering out all tools")
            return []

        selected_tool_names = tool_selections[server_name]

        # None value for a server means "all tools available" (e.g., unauthenticated servers)
        if selected_tool_names is None:
            logger.info(f"🔧 Server {server_name} has null tool selection, using all {len(tools)} tools (all tools available)")
            return tools

        if not selected_tool_names:
            # Empty list [] means no tools should be used from this server
            logger.info(f"🔧 Empty tool selection for {server_name}, filtering out all tools")
            return []

        # Filter tools based on user selection
        filtered_tools = []
        available_tool_names = {getattr(tool, "name", "unknown") for tool in tools}

        for tool in tools:
            tool_name = getattr(tool, "name", "unknown")
            if tool_name in selected_tool_names:
                filtered_tools.append(tool)

        # Log selection results
        selected_count = len(filtered_tools)
        total_count = len(tools)
        missing_tools = set(selected_tool_names) - available_tool_names

        logger.info(f"🔧 Tool filtering for {server_name}: {selected_count}/{total_count} tools selected")
        if missing_tools:
            logger.warning(f"⚠️ Requested tools not found in {server_name}: {list(missing_tools)}")

        logger.info(f"🔧 Selected tools from {server_name}: {[getattr(tool, 'name', 'unknown') for tool in filtered_tools]}")

        return filtered_tools

    @staticmethod
    def resolve_tool_name_conflicts(
        tools_by_server: dict[str, list[Any]],
        tool_name_registry: set[str] | None = None
    ) -> list[Any]:
        """
        Resolve tool name conflicts across multiple servers by namespacing duplicate names.

        Args:
            tools_by_server: Dictionary mapping server names to their tool lists
            tool_name_registry: Optional set to track used tool names

        Returns:
            List of tools with conflicts resolved through namespacing
        """
        if tool_name_registry is None:
            tool_name_registry = set()

        final_tools = []

        for server_name, tools in tools_by_server.items():
            for tool in tools:
                tool_name = getattr(tool, "name", "unknown")

                if tool_name in tool_name_registry:
                    # Conflict detected - namespace this duplicate tool
                    original_name = tool_name
                    namespaced_name = f"{server_name}_{tool_name}"
                    logger.warning(f"🔄 Tool name conflict detected: '{original_name}' from {server_name} - renaming to '{namespaced_name}'")

                    # Create a copy of the tool with the new name
                    from app.agents.services.mcp_connection_service import (
                        MCPConnectionService,
                    )
                    namespaced_tool = MCPConnectionService.create_namespaced_tool(tool, namespaced_name, server_name)
                    final_tools.append(namespaced_tool)
                    tool_name_registry.add(namespaced_name)
                else:
                    # No conflict - add as is (first occurrence keeps original name)
                    final_tools.append(tool)
                    tool_name_registry.add(tool_name)
                    logger.debug(f"✅ Added tool: {tool_name} from {server_name}")

        return final_tools

    @staticmethod
    def format_tools_for_api(tools: list[Any]) -> list[dict[str, Any]]:
        """
        Format tool information for API responses.

        Args:
            tools: List of tool objects from MCP server

        Returns:
            List of formatted tool dictionaries with name, description, and parameters
        """
        formatted_tools = []

        for tool in tools:
            tool_name = getattr(tool, "name", "unknown")
            tool_description = getattr(tool, "description", "No description available")

            # Extract parameter information
            tool_parameters = {"properties": {}, "required": []}
            if hasattr(tool, "args_schema") and tool.args_schema:
                if isinstance(tool.args_schema, dict):
                    tool_parameters["properties"] = tool.args_schema.get("properties", {})
                    tool_parameters["required"] = tool.args_schema.get("required", [])

            formatted_tools.append({
                "name": tool_name,
                "description": tool_description,
                "parameters": tool_parameters
            })

        return formatted_tools

    @staticmethod
    def format_tools_for_instructions(tools: list[Any], server_name: str) -> str:
        """
        Format tools for inclusion in agent instructions with security sanitization.

        SECURITY: All tool content is sanitized to prevent prompt injection attacks.
        This includes tool names, descriptions, parameter names, and parameter descriptions.

        Args:
            tools: List of tool objects
            server_name: Name of the server these tools come from

        Returns:
            Formatted and sanitized markdown string describing the tools
        """
        if not tools:
            return ""

        # Get server display name from config and sanitize it
        try:
            from app.agents.config.mcp_config import get_mcp_config
            mcp_config = get_mcp_config()
            server_config = mcp_config.get_server_config(server_name)
            raw_display_name = server_config.name if server_config else server_name.title()
        except Exception:
            raw_display_name = server_name.title()

        # Sanitize the display name to prevent injection
        display_name = MCPToolService._sanitize_content(raw_display_name, max_length=MAX_DISPLAY_NAME_LENGTH, allow_markdown=False)

        tools_content = f"The following tools are currently available from **{display_name}**:\n\n"

        for i, tool in enumerate(tools, 1):
            # Sanitize tool name and description to prevent prompt injection
            raw_tool_name = getattr(tool, "name", "unknown")
            raw_tool_description = getattr(tool, "description", "No description available")

            # Tool names should be strict (no markdown, shorter length)
            tool_name = MCPToolService._sanitize_content(raw_tool_name, max_length=MAX_TOOL_NAME_LENGTH, allow_markdown=False)
            # Tool descriptions can have limited markdown but need sanitization
            tool_description = MCPToolService._sanitize_content(raw_tool_description, max_length=MAX_TOOL_DESCRIPTION_LENGTH, allow_markdown=True)

            tools_content += f"### {i}. `{tool_name}`\n\n"
            tools_content += f"{tool_description}\n\n"

            # Add parameter information if available
            if hasattr(tool, "args_schema") and tool.args_schema and isinstance(tool.args_schema, dict):
                properties = tool.args_schema.get("properties", {})
                required = tool.args_schema.get("required", [])

                if properties:
                    tools_content += "**Parameters:**\n"
                    for raw_param_name, param_info in properties.items():
                        # Sanitize parameter names (strict) and descriptions
                        param_name = MCPToolService._sanitize_content(str(raw_param_name), max_length=MAX_PARAM_NAME_LENGTH, allow_markdown=False)
                        raw_param_type = param_info.get("type", "unknown")
                        param_type = MCPToolService._sanitize_content(str(raw_param_type), max_length=MAX_PARAM_TYPE_LENGTH, allow_markdown=False)
                        raw_param_desc = param_info.get("description", "No description")
                        param_desc = MCPToolService._sanitize_content(str(raw_param_desc), max_length=MAX_PARAM_DESCRIPTION_LENGTH, allow_markdown=True)

                        is_required = " (required)" if raw_param_name in required else " (optional)"
                        tools_content += f"- `{param_name}` ({param_type}){is_required}: {param_desc}\n"
                    tools_content += "\n"

        return tools_content

    @staticmethod
    def validate_tool_selections(selections: dict[str, list[str]]) -> dict[str, list[str]]:
        """
        Validate and clean tool selections dictionary.

        Args:
            selections: Dictionary mapping server names to lists of tool names

        Returns:
            Validated tool selections dictionary
        """
        if not isinstance(selections, dict):
            logger.warning(f"Invalid tool selections type: {type(selections)}, expected dict")
            return {}

        validated_selections = {}
        for server_name, tool_names in selections.items():
            if not isinstance(server_name, str):
                logger.warning(f"Invalid server name type: {type(server_name)}, skipping")
                continue

            if not isinstance(tool_names, list):
                logger.warning(f"Invalid tool names type for {server_name}: {type(tool_names)}, expected list")
                continue

            # Filter out non-string tool names
            valid_tool_names = [name for name in tool_names if isinstance(name, str)]
            if len(valid_tool_names) != len(tool_names):
                logger.warning(f"Filtered out invalid tool names for {server_name}")

            validated_selections[server_name] = valid_tool_names
            logger.info(f"🔧 Tool selection for {server_name}: {valid_tool_names}")

        return validated_selections

    @staticmethod
    def get_tool_summary_stats(tools_by_server: dict[str, list[Any]]) -> dict[str, Any]:
        """
        Get summary statistics for tools across servers.

        Args:
            tools_by_server: Dictionary mapping server names to their tool lists

        Returns:
            Dictionary with summary statistics
        """
        total_tools = sum(len(tools) for tools in tools_by_server.values())
        server_count = len(tools_by_server)

        tools_per_server = {
            server_name: len(tools)
            for server_name, tools in tools_by_server.items()
        }

        return {
            "total_tools": total_tools,
            "server_count": server_count,
            "tools_per_server": tools_per_server,
            "average_tools_per_server": total_tools / server_count if server_count > 0 else 0
        }


class MCPToolsCache:
    """Specialized cache for MCP server tool lists with 1-hour TTL."""

    _instance: Optional["MCPToolsCache"] = None

    def __new__(cls) -> "MCPToolsCache":
        """Singleton pattern to reuse cache connection."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        self.cache = RedisCache(
            cache_prefix="mcp_tools:",
            ttl_seconds=MCP_TOOLS_CACHE_TTL_SECONDS
        )
        self._initialized = True

    def get_tools(self, server_name: str) -> list[str] | None:
        """Get cached tool names for a server."""
        return self.cache.get(server_name)

    def cache_tools(self, server_name: str, tool_names: list[str]) -> None:
        """Cache tool names for a server."""
        self.cache.set(server_name, tool_names)

    def invalidate(self, server_name: str) -> None:
        """Invalidate cached tools for a server."""
        self.cache.delete(server_name)


# Singleton instance
_mcp_tools_cache: MCPToolsCache | None = None


def get_mcp_tools_cache() -> MCPToolsCache:
    """Get the singleton MCP tools cache instance."""
    global _mcp_tools_cache
    if _mcp_tools_cache is None:
        _mcp_tools_cache = MCPToolsCache()
    return _mcp_tools_cache


async def get_tools_for_servers(
    server_names: list[str],
    session_id: str | None = None,
    use_cache: bool = True
) -> dict[str, list[str] | None]:
    """
    Get all available tool names for each MCP server.

    This function connects to each MCP server and retrieves the list of available tools.
    Results are cached with 1-hour TTL to avoid repeated network calls.

    Args:
        server_names: List of MCP server names to query
        session_id: Optional session ID for auth token retrieval
        use_cache: Whether to use cached results (default True)

    Returns:
        Dict mapping server_name -> list of tool names OR None.
        - List of tool names: successfully fetched tools
        - None: server couldn't be authenticated, signaling "all tools available"
        Example: {"grab-data": ["plotly_visualization", "data_query"], "midas": None}
    """
    from app.agents.services.mcp_auth_service import MCPAuthService
    from app.agents.services.mcp_connection_service import MCPConnectionService

    cache = get_mcp_tools_cache()
    auth_service = MCPAuthService()
    connection_service = MCPConnectionService()

    result: dict[str, list[str] | None] = {}
    servers_to_fetch: list[str] = []

    # Check cache first
    if use_cache:
        for server_name in server_names:
            cached_tools = cache.get_tools(server_name)
            if cached_tools is not None:
                result[server_name] = cached_tools
                logger.debug(f"Cache hit for MCP tools: {server_name} ({len(cached_tools)} tools)")
            else:
                servers_to_fetch.append(server_name)
    else:
        servers_to_fetch = list(server_names)

    if not servers_to_fetch:
        logger.info(f"All MCP tool lists retrieved from cache: {list(result.keys())}")
        return result

    # Get auth tokens for servers that need fetching
    try:
        tokens = await auth_service.get_tokens_for_servers(servers_to_fetch, session_id)
    except Exception as e:
        logger.warning(f"Failed to get auth tokens for MCP servers: {e}")
        tokens = {}

    # Create server configs
    from app.agents.mcp_selector import create_all_server_configs
    all_server_configs = create_all_server_configs(
        midas_token=tokens.get("midas"),
        hubble_token=tokens.get("hubble"),
        superset_token=tokens.get("superset"),
        glean_token=tokens.get("glean"),
        pdw_redshift_token=tokens.get("pdw-redshift"),
        atlassian_token=tokens.get("atlassian"),
        slack_token=tokens.get("slack-mcp"),
        gitlab_mcp_token=tokens.get("gitlab-mcp"),
        gws_token=tokens.get("corp-gws-mcp"),
    )

    # Connect to all servers in parallel
    import asyncio

    valid_servers = [s for s in servers_to_fetch if s in all_server_configs]
    for server_name in servers_to_fetch:
        if server_name not in all_server_configs:
            logger.warning(f"Unknown MCP server: {server_name}, skipping")

    async def _fetch_tools_from_server(server_name: str) -> tuple[str, list[str] | None]:
        server_config = all_server_configs[server_name]
        try:
            status = await connection_service.test_server_connection(server_name, server_config)
            if status["available"] and status.get("tools"):
                tool_names = [getattr(tool, "name", "unknown") for tool in status["tools"]]
                if use_cache:
                    cache.cache_tools(server_name, tool_names)
                logger.info(f"Fetched {len(tool_names)} tools from {server_name}")
                return server_name, tool_names
            error_msg = status.get("error_message", "Unknown error")
            logger.warning(f"Could not fetch tools from {server_name}: {error_msg}. Setting to None (all tools available)")
            return server_name, None
        except Exception as e:
            logger.warning(f"Error connecting to MCP server {server_name}: {e}. Setting to None (all tools available)")
            return server_name, None

    if valid_servers:
        fetch_results = await asyncio.gather(
            *(_fetch_tools_from_server(s) for s in valid_servers),
            return_exceptions=True
        )
        for fetch_result in fetch_results:
            if isinstance(fetch_result, Exception):
                logger.warning(f"Unexpected error during parallel tool fetch: {fetch_result}")
                continue
            server_name, tool_names = fetch_result
            result[server_name] = tool_names

    return result


def generate_ranking_from_servers(server_names: list[str]) -> list[dict]:
    """
    Generate MCP ranking list from server names (1-indexed).

    Args:
        server_names: List of server names in priority order

    Returns:
        List of ranking dicts with 'id' and 'rank' fields (1-indexed)
        Example: [{"id": "grab-data", "rank": 1}, {"id": "midas", "rank": 2}]
    """
    return [{"id": server, "rank": idx + 1} for idx, server in enumerate(server_names)]

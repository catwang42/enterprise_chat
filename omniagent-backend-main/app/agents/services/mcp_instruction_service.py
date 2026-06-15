"""
MCP Instruction Service

This service handles loading and generation of MCP-specific instructions for agents.
It extracts instruction logic from mcp_selector.py to provide a clean interface
for instruction management.
"""

import logging
from pathlib import Path
from typing import Any, Union

import aiofiles

from app.agents.config.mcp_config import get_mcp_config, validate_mcp_servers
from app.agents.services.mcp_auth_service import MCPAuthService
from app.agents.services.mcp_connection_service import MCPConnectionService
from app.agents.services.mcp_tool_service import MCPToolService

logger = logging.getLogger(__name__)


class MCPInstructionService:
    """Service for handling MCP instruction loading and generation."""

    def __init__(self):
        self.auth_service = MCPAuthService()
        self.connection_service = MCPConnectionService()
        self.tool_service = MCPToolService()

    async def load_mcp_instructions(
        self,
        config_dir_path: Path,
        mcp_servers: list[str],
        session_id: str | None = None,
        include_live_tools: bool = True,
        tool_selections: dict[str, list[str]] | None = None
    ) -> str:
        """
        Load MCP-specific instruction sections for the provided MCP servers.

        Args:
            config_dir_path: Path to the config directory containing individual MCP prompt files
            mcp_servers: List of MCP server names to load instructions for
            session_id: Session ID for authentication when connecting to MCP servers
            include_live_tools: Whether to connect to servers and include live tool information
            tool_selections: Optional dictionary mapping server names to lists of selected tool names

        Returns:
            String containing relevant MCP instruction sections with filtered tool information
        """
        if not mcp_servers:
            logger.warning("⚠️ FALLBACK: No MCP servers provided - skipping MCP instructions")
            return ""

        mcp_config = get_mcp_config()
        instruction_sections = []

        try:
            # Validate servers using mcp_config
            valid_servers, invalid_servers = validate_mcp_servers(mcp_servers)

            if invalid_servers:
                logger.warning(f"⚠️ Invalid MCP servers provided: {invalid_servers}")

            if not valid_servers:
                logger.warning("⚠️ No valid MCP servers provided")
                return ""

            logger.info(f"📋 Loading instructions for {len(valid_servers)} valid servers: {valid_servers}")

            # Get authentication tokens if we need to include live tools
            tokens = {}
            if include_live_tools:
                try:
                    tokens = await self.auth_service.get_tokens_for_servers(valid_servers, session_id)
                except Exception as e:
                    logger.warning(f"Failed to get auth tokens for live tools: {e}")
                    include_live_tools = False

            # Load instructions for each valid MCP server
            for server_id in valid_servers:
                server_config = mcp_config.get_server_config(server_id)
                if server_config:
                    # Load static instruction file
                    static_content = await self._load_static_instructions(config_dir_path, server_config, server_id)

                    # Add live tool information if requested and possible
                    live_tools_content = ""
                    if include_live_tools:
                        live_tools_content = await self._get_live_tools_content(
                            server_id, server_config, tokens, tool_selections
                        )

                    # Combine static content with live tools content
                    combined_content = static_content.strip()
                    if live_tools_content:
                        combined_content += f"\n\n## AVAILABLE TOOLS\n\n{live_tools_content}"

                    if combined_content:
                        instruction_sections.append(combined_content)

            # Always load general guidelines at the end
            general_content = await self._load_general_guidelines(config_dir_path, mcp_config)
            if general_content:
                instruction_sections.append(general_content)

            if instruction_sections:
                # Join all sections with separators
                result = "\n\n---\n\n".join(instruction_sections)
                logger.info(f"📋 Generated MCP instructions for {len(valid_servers)} servers: {valid_servers}")
                return result
            logger.warning("⚠️ No MCP instruction sections were successfully loaded")
            return ""

        except Exception as e:
            logger.error(f"❌ Unexpected error loading MCP instructions: {e}")
            import traceback
            logger.error(f"❌ Full error traceback: {traceback.format_exc()}")
            return ""

    async def _load_static_instructions(
        self, config_dir_path: Path, server_config, server_id: str
    ) -> str:
        """Load static instruction file for a server."""
        mcp_file_path = server_config.get_prompt_path(config_dir_path)
        try:
            async with aiofiles.open(mcp_file_path, encoding="utf-8") as f:
                content = await f.read()
            logger.info(f"✅ Loaded static MCP instructions for: {server_config.name} ({server_id})")
            return content
        except FileNotFoundError:
            logger.warning(f"❌ MCP prompt file not found: {mcp_file_path}")
            return ""
        except Exception as e:
            logger.error(f"❌ Error loading MCP file {mcp_file_path}: {e}")
            return ""

    async def _load_general_guidelines(self, config_dir_path: Path, mcp_config) -> str:
        """Load general MCP guidelines."""
        general_file_path = mcp_config.get_general_guidelines_path(config_dir_path)
        try:
            async with aiofiles.open(general_file_path, encoding="utf-8") as f:
                content = await f.read()
            logger.info("✅ Loaded general MCP guidelines")
            return content.strip()
        except FileNotFoundError:
            logger.warning(f"❌ General MCP guidelines file not found: {general_file_path}")
            return ""
        except Exception as e:
            logger.error(f"❌ Error loading general guidelines: {e}")
            return ""

    async def _get_live_tools_content(
        self,
        server_id: str,
        server_config,
        tokens: dict[str, str | None],
        tool_selections: dict[str, list[str]] | None = None
    ) -> str:
        """Get live tool information from an MCP server."""
        try:
            # Create server configuration for this specific server
            from app.agents.mcp_selector import create_all_server_configs

            # Get the specific tokens for this server
            server_token = tokens.get(server_id)

            # Create configs with proper token assignment
            token_map = {}
            if server_id == "midas":
                token_map["midas"] = server_token
                token_map["hubble"] = None
                token_map["superset"] = None
                token_map["glean"] = None
            elif server_id == "hubble":
                token_map["hubble"] = server_token
                token_map["midas"] = None
                token_map["superset"] = None
                token_map["glean"] = None
            elif server_id == "superset":
                token_map["superset"] = server_token
                token_map["midas"] = None
                token_map["hubble"] = None
                token_map["glean"] = None
            elif server_id == "glean":
                token_map["glean"] = server_token
                token_map["midas"] = None
                token_map["hubble"] = None
                token_map["superset"] = None
            elif server_id == "pdw-redshift":
                token_map["pdw-redshift"] = server_token
                token_map["midas"] = None
                token_map["hubble"] = None
                token_map["superset"] = None
                token_map["glean"] = None
            elif server_id == "atlassian":
                token_map["atlassian"] = server_token
                token_map["midas"] = None
                token_map["hubble"] = None
                token_map["superset"] = None
                token_map["glean"] = None
                token_map["pdw-redshift"] = None
            elif server_id == "slack-mcp":
                token_map["slack-mcp"] = server_token
                token_map["midas"] = None
                token_map["hubble"] = None
                token_map["superset"] = None
                token_map["glean"] = None
                token_map["pdw-redshift"] = None
            elif server_id == "gitlab-mcp":
                token_map["gitlab-mcp"] = server_token
                token_map["midas"] = None
                token_map["hubble"] = None
                token_map["superset"] = None
                token_map["glean"] = None
                token_map["pdw-redshift"] = None
            elif server_id == "corp-gws-mcp":
                token_map["corp-gws-mcp"] = server_token
                token_map["midas"] = None
                token_map["hubble"] = None
                token_map["superset"] = None
                token_map["glean"] = None
                token_map["pdw-redshift"] = None
            else:
                token_map["midas"] = None
                token_map["hubble"] = None
                token_map["superset"] = None
                token_map["glean"] = None
                token_map["pdw-redshift"] = None

            all_server_configs = create_all_server_configs(
                midas_token=token_map.get("midas"),
                hubble_token=token_map.get("hubble"),
                superset_token=token_map.get("superset"),
                glean_token=token_map.get("glean"),
                pdw_redshift_token=token_map.get("pdw-redshift"),
                atlassian_token=token_map.get("atlassian"),
                slack_token=token_map.get("slack-mcp"),
                gitlab_mcp_token=token_map.get("gitlab-mcp"),
                gws_token=token_map.get("corp-gws-mcp"),
            )

            if server_id not in all_server_configs:
                logger.warning(f"⚠️ Server config not found for {server_id}")
                return ""

            server_config_dict = all_server_configs[server_id]

            # Connect to the server and get tools
            client, tools = await self.connection_service.try_connect_to_mcp_server(server_id, server_config_dict)

            if not client or not tools:
                logger.warning(f"⚠️ Could not retrieve tools from {server_id}")
                return ""

            # Filter tools based on user selections
            filtered_tools = self.tool_service.filter_tools_by_user_selection(tools, server_id, tool_selections)

            if not filtered_tools:
                logger.info(f"📋 No tools selected for {server_id}, skipping tool instructions")
                return ""

            # Format tool information for instructions
            tools_content = self.tool_service.format_tools_for_instructions(filtered_tools, server_id)

            # Clean up the connection
            try:
                await self.connection_service.close_mcp_clients([client])
            except Exception as cleanup_error:
                logger.warning(f"Failed to cleanup connection for {server_id}: {cleanup_error}")

            logger.info(f"✅ Retrieved live tool information for {server_id}: {len(filtered_tools)}/{len(tools)} tools (filtered by user selection)")
            return tools_content

        except Exception as e:
            logger.warning(f"⚠️ Failed to get live tools for {server_id}: {e}")
            return ""

    async def load_available_mcp_instructions(
        self,
        config_dir_path: Path,
        enabled_mcp_servers: list[str],
        session_id: str | None = None,
        mcp_ranking: list | None = None,
        tool_selections: dict[str, list[str]] | None = None
    ) -> str:
        """
        Load MCP instructions only for enabled AND available servers with priority information.

        Args:
            config_dir_path: Path to the config directory containing MCP prompt files
            enabled_mcp_servers: List of enabled MCP server names from UI selection
            session_id: Session ID for authentication when checking MCP availability
            mcp_ranking: Ranking information for enabled MCPs as MCPRankingItem objects
            tool_selections: Optional dictionary mapping server names to selected tool names

        Returns:
            String containing MCP instructions only for available servers with filtered tools and priority guidance
        """
        if not enabled_mcp_servers:
            logger.warning("⚠️ FALLBACK: No MCP servers enabled - skipping MCP instructions")
            return ""

        try:
            # First validate servers using mcp_config
            valid_servers, invalid_servers = validate_mcp_servers(enabled_mcp_servers)
            logger.info(f"✅ Validated {len(valid_servers)} valid servers: {valid_servers}")
            if invalid_servers:
                logger.warning(f"⚠️ Invalid MCP servers provided: {invalid_servers}")

            if not valid_servers:
                logger.info("📋 No valid MCP servers to check availability for")
                return ""

            # Check availability of valid servers before loading instructions
            logger.info(f"🔍 Checking availability for {len(valid_servers)} MCP servers before loading instructions")
            availability_results = await self._check_servers_availability(valid_servers, session_id)

            # Filter to only available servers
            available_servers = [
                server_name for server_name, status in availability_results.items()
                if status.get("available", False)
            ]

            unavailable_servers = [
                server_name for server_name, status in availability_results.items()
                if not status.get("available", False)
            ]

            if unavailable_servers:
                logger.warning(f"⚠️ Excluding instructions for unavailable MCPs: {unavailable_servers}")

            if not available_servers:
                logger.warning("⚠️ No MCP servers are available - no MCP instructions will be loaded")
                return ""

            logger.info(f"✅ Loading instructions for {len(available_servers)} available MCPs: {available_servers}")

            # Load instructions for available servers with live tool information
            base_instructions = await self.load_mcp_instructions(
                config_dir_path, available_servers, session_id, include_live_tools=True, tool_selections=tool_selections
            )

            # Add ranking information to create priority-aware instructions
            if mcp_ranking and available_servers:
                priority_guidance = self._generate_priority_guidance(mcp_ranking, available_servers)
                if priority_guidance:
                    return base_instructions + priority_guidance

            return base_instructions

        except Exception as e:
            logger.error(f"❌ Unexpected error loading available MCP instructions: {e}")
            import traceback
            logger.error(f"❌ Full error traceback: {traceback.format_exc()}")
            return ""

    async def _check_servers_availability(
        self, server_names: list[str], session_id: str | None
    ) -> dict[str, dict]:
        """Check availability of MCP servers."""
        # Import here to avoid circular imports
        from app.agents.mcp_selector import check_mcp_servers_availability
        return await check_mcp_servers_availability(server_names, session_id)

    def _generate_priority_guidance(
        self, mcp_ranking: list[Union[dict, Any]], available_servers: list[str]
    ) -> str:
        """Generate priority guidance based on MCP ranking."""
        # Create a ranking lookup for available servers
        # Handle both dict and object formats for compatibility
        ranking_lookup = {}
        for item in mcp_ranking:
            # Support both dictionary and object formats
            if isinstance(item, dict):
                item_id = item.get("id")
                item_rank = item.get("rank")
            else:
                # Object format (for backward compatibility)
                item_id = getattr(item, "id", None)
                item_rank = getattr(item, "rank", None)

            if item_id and item_id in available_servers:
                ranking_lookup[item_id] = item_rank

        if not ranking_lookup:
            return ""

        # Sort available servers by rank (lower rank = higher priority)
        sorted_servers = sorted(available_servers, key=lambda s: ranking_lookup.get(s, 999))

        # Create priority guidance
        priority_guidance = "\n\n## TOOL PRIORITY GUIDANCE\n\n"
        priority_guidance += "Based on user preferences, when multiple tools can solve a task, prioritize them in this order:\n\n"

        for i, server_name in enumerate(sorted_servers, 1):
            rank = ranking_lookup.get(server_name, "N/A")
            # Get server display name from config
            try:
                mcp_config = get_mcp_config()
                server_config = mcp_config.get_server_config(server_name)
                display_name = server_config.name if server_config else server_name.title()
            except Exception:
                display_name = server_name.title()

            priority_guidance += f"{i}. **{display_name}** (rank #{rank}) - Use these tools when possible\n"

        priority_guidance += "\nThis ranking reflects user-configured preferences for tool selection. "
        priority_guidance += "Always choose the most appropriate tool for the task, but when multiple tools "
        priority_guidance += "can accomplish the same goal, prefer higher-priority tools.\n"

        return priority_guidance

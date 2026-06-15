# """
# Tile Configuration for Analytics Portal.

# ⚠️ DEPRECATED: This module is deprecated and will be removed in a future release.

# The system now uses YAML-based configuration. Please use the new modules:
# - app.agents.config.agent_type_compat for AgentType (backward compatible)
# - app.agents.config.enums for LLMProvider, EnterpriseGPTAnthropicModel
# - app.agents.config.permissions for permission functions
# - app.apps.chat.registry for chat app registry

# This file is kept ONLY for:
# 1. Emergency rollback capability
# 2. Historical reference
# 3. Safety during production verification

# The new AgentType in agent_type_compat.py delegates to YAML configs and does NOT
# use this file. All configuration now lives in /app/apps/chat/configs/*.yaml

# Migration completed: January 2026
# Planned removal: After 2 weeks of stable production
# """

# import os
# from enum import Enum
# from typing import Optional


# class LLMProvider(str, Enum):
#     """Supported LLM providers for the agent."""
#     OPENAI = "openai"
#     ANTHROPIC = "anthropic"
#     GOOGLE = "google"
#     AZURE_AI = "azure_ai"

#     def __str__(self) -> str:
#         return str(self.value)


# # Refer to full list of models here: https://public-api.enterprisegpt.managed.catwalk-k8s.stg-example.com/models
# class EnterpriseGPTAnthropicModel(str, Enum):
#     """Anthropic models available through EnterpriseGPT."""
#     CLAUDE_3_OPUS = "anthropic.claude-3-opus-20240229-v1:0"
#     CLAUDE_3_HAIKU = "anthropic.claude-3-haiku-20240307-v1:0"
#     CLAUDE_3_SONNET = "anthropic.claude-3-sonnet-20240229-v1:0"
#     CLAUDE_35_SONNET = "anthropic.claude-3-5-sonnet-20240620-v1:0"
#     CLAUDE_37_SONNET = "us.anthropic.claude-3-7-sonnet-20250219-v1:0"
#     CLAUDE_4_SONNET = "us.anthropic.claude-sonnet-4-20250514-v1:0"
#     CLAUDE_45_SONNET = "us.anthropic.claude-sonnet-4-5-20250929-v1:0"

#     def __str__(self) -> str:
#         return str(self.value)


# class AgentType(Enum):
#     """Available agent types based on frontend tile applications."""

#     INSIGHTS_GENERATION = "Insights Lab"
#     INSIGHTS_DATA_AGENT = "Insights powered by Data Agent"
#     RCA = "Root Cause Analysis"
#     GEO_POI = "Geo POI"
#     FINSIGHT = "Finsight"
#     COUNTRY_INSIGHTS = "Country Insights"
#     MEDALLION_ARCHITECTURE = "Medallion Architecture"
#     INSTRUMENTATION_VALIDATOR = "Instrumentation Validator"
#     STATSIG = "StatSig"
#     DATA_QUALITY_GENERATOR = "Data Quality Generator"
#     CONTEXTIQ = "ContextIQ"
#     CORTANA = "Cortana"
#     CORTANA_TEST = "Cortana Test"

#     def get_app_name(self) -> str:
#         """
#         Get the app name for this agent type.

#         Returns:
#             The app name string used for session filtering and UI display.
#         """
#         return self.value

#     def get_prompt_filename(self) -> str:
#         """
#         Get the prompt filename for this agent type.

#         Returns:
#             The markdown filename containing the agent's instruction prompt.
#         """
#         return _AGENT_CONFIG[self]["prompt_file"]

#     def get_agent_name(self) -> str:
#         """
#         Get the agent name identifier for this agent type.

#         Returns:
#             The agent name used for routing and system identification.
#         """
#         return _AGENT_CONFIG[self]["agent_name"]

#     def get_display_name(self) -> str:
#         """
#         Get the display name for this agent type.

#         Returns:
#             The human-readable display name for UIs.
#         """
#         return _AGENT_CONFIG[self]["display_name"]

#     def get_enabled_mcp_servers(self) -> set[str]:
#         """
#         Get the set of MCP server names that should be enabled for this agent type.

#         Returns:
#             Set of MCP server names to enable for this agent type.
#         """
#         return get_enabled_mcp_servers_for_agent_type(self)

#     def is_editable(self) -> bool:
#         """
#         Check if this agent type's system prompt is editable.

#         Returns:
#             True if the system prompt can be edited, False otherwise.
#         """
#         return _AGENT_CONFIG[self].get("editable", True)

#     def is_user_specific(self) -> bool:
#         """
#         Check if this agent is user-specific (each user has their own data).

#         Returns:
#             True if the agent is user-specific, False if it's global.
#         """
#         return _AGENT_CONFIG[self].get("user_specific", False)

#     def is_model_selection_open(self) -> bool:
#         """
#         Check if model selection is open to all users for this agent type.

#         Returns:
#             True if model selection is open to all users, False if restricted by roles.
#         """
#         return _AGENT_CONFIG[self].get("model_selection_open", False)

#     def is_hidden(self) -> bool:
#         """
#         Check if this agent type is hidden from regular users in system prompts.

#         Returns:
#             True if the agent is hidden, False otherwise.
#         """
#         return _AGENT_CONFIG[self].get("hidden", False)

#     def is_restricted(self) -> bool:
#         """
#         Check if this agent type has restricted access (blocked at API level).
        
#         Restricted agents cannot be accessed even with direct URLs.
#         Users without permission will get 403 errors when trying to chat.

#         Returns:
#             True if the agent is restricted (access control enforced), False otherwise.
#         """
#         return _AGENT_CONFIG[self].get("restricted", False)

#     @classmethod
#     def from_app_name(cls, app_name: str) -> "AgentType":
#         """
#         Get the AgentType from an app name.

#         Args:
#             app_name: The app name to look up

#         Returns:
#             The corresponding AgentType

#         Raises:
#             ValueError: If the app name is not found
#         """
#         for agent_type in cls:
#             if agent_type.value == app_name:
#                 return agent_type
#         raise ValueError(f"Unknown app name: {app_name}")

#     @classmethod
#     def from_agent_name(cls, agent_name: str) -> "AgentType":
#         """
#         Get the AgentType from an agent name.

#         Args:
#             agent_name: The agent name to look up

#         Returns:
#             The corresponding AgentType

#         Raises:
#             ValueError: If the agent name is not found
#         """
#         for agent_type in cls:
#             if _AGENT_CONFIG[agent_type]["agent_name"] == agent_name:
#                 return agent_type
#         raise ValueError(f"Unknown agent name: {agent_name}")

#     @classmethod
#     def get_app_name_for_type(cls, agent_type: "AgentType") -> str:
#         """
#         Get the app name for a given agent type.

#         Args:
#             agent_type: The agent type to get the app name for

#         Returns:
#             The app name string used for session filtering and UI display.
#         """
#         return agent_type.value


# # Central configuration for all agent types
# # This eliminates the need for multiple separate mapping dictionaries
# # Note: MCP server names must match the actual server names used in MCP connections
# _AGENT_CONFIG = {
#     AgentType.INSIGHTS_GENERATION: {
#         "prompt_file": "adk_agent_instructions.md",
#         "agent_name": "insights_generation",
#         "display_name": "Insights Lab",
#         "mcp_servers": {"grab-data", "hubble", "midas", "superset", "medallion", "glean"},
#         "editable": True,  # insights_generation system prompt is user-specific and editable by all
#         "user_specific": True,  # insights_generation is user-specific (each user has their own data)
#         "model_selection_open": True,  # Model selection is open to all users
#         "hidden": False,  # Visible to all users
#         # Redaction policy
#         "redact_conversation_message": False,
#     },
#     AgentType.INSIGHTS_DATA_AGENT: {
#         "prompt_file": "insights_data_agent_instructions.md",
#         "agent_name": "insights_data_agent",
#         "display_name": "Insights powered by Data Agent",
#         "mcp_servers": {"grab-data", "hubble", "midas", "superset", "medallion"},
#         "editable": True,  # insights_data_agent system prompt is user-specific and editable by all
#         "user_specific": True,  # insights_data_agent is user-specific (each user has their own data)
#         "model_selection_open": True,  # Model selection is open to all users
#         "hidden": True,  # Hidden from regular users in system prompts
#         # Redaction policy
#         "redact_conversation_message": False,
#     },
#     AgentType.RCA: {
#         "prompt_file": "rca_instructions.md",
#         "agent_name": "rca",
#         "display_name": "Root Cause Analysis",
#         "mcp_servers": {"grab-data", "midas", "superset", "medallion"},
#         "editable": True,
#         "model_selection_open": False,
#         "hidden": True,  # Hidden from regular users in system prompts
#         # Redaction policy
#         "redact_conversation_message": False,
#     },
#     AgentType.GEO_POI: {
#         "prompt_file": "geo_poi_instructions.md",
#         "agent_name": "geo_poi",
#         "display_name": "Geo POI Analysis",
#         "mcp_servers": {"grab-data", "hubble", "midas", "superset", "medallion"},
#         "editable": True,
#         "model_selection_open": False,
#         "hidden": True,  # Hidden from regular users in system prompts
#         # Redaction policy
#         "redact_conversation_message": False,
#     },
#     AgentType.FINSIGHT: {
#         "prompt_file": "finsight_instructions.md",
#         "agent_name": "finsight",
#         "display_name": "Finsight",
#         "mcp_servers": {"grab-data", "hubble", "midas", "superset", "medallion", "glean"},
#         "editable": True,
#         "model_selection_open": False,
#         "hidden": True,       # Hidden from dashboard (UI-level)
#         "restricted": True,   # API blocks unauthorized users (403 error)
#         # Redaction policy
#         "redact_conversation_message": True,
#     },
#     AgentType.COUNTRY_INSIGHTS: {
#         "prompt_file": "country_insights_instructions.md",
#         "agent_name": "country_insights",
#         "display_name": "Country Insights",
#         "mcp_servers": {"grab-data", "hubble", "midas", "superset", "medallion"},
#         "editable": True,
#         "model_selection_open": False,
#         "hidden": False,  # Visible to all users
#         # Redaction policy
#         "redact_conversation_message": False,
#     },
#     AgentType.MEDALLION_ARCHITECTURE: {
#         "prompt_file": "medallion_architecture_instructions.md",
#         "agent_name": "medallion_architecture",
#         "display_name": "Medallion Architecture",
#         "mcp_servers": {"grab-data", "hubble", "midas", "superset", "medallion"},
#         "editable": True,
#         "model_selection_open": False,
#         "hidden": False,  # Visible to all users
#         # Redaction policy
#         "redact_conversation_message": False,
#     },
#     AgentType.INSTRUMENTATION_VALIDATOR: {
#         "prompt_file": "instrumentation_validator_instructions.md",
#         "agent_name": "instrumentation_validator",
#         "display_name": "Instrumentation Validator",
#         "mcp_servers": {"grab-data", "hubble", "midas", "superset", "medallion"},
#         "editable": True,
#         "model_selection_open": False,
#         "hidden": False,  # Visible to all users
#         # Redaction policy
#         "redact_conversation_message": False,
#     },
#     AgentType.STATSIG: {
#         "prompt_file": "statsig_instructions.md",
#         "agent_name": "statsig",
#         "display_name": "StatSig",
#         "mcp_servers": {"grab-data", "hubble", "midas", "superset", "medallion"},
#         "editable": True,
#         "model_selection_open": False,
#         "hidden": False,  # Visible to all users
#         # Redaction policy
#         "redact_conversation_message": False,
#     },
#     AgentType.DATA_QUALITY_GENERATOR: {
#         "prompt_file": "data_quality_generator_instructions.md",
#         "agent_name": "data_quality_generator",
#         "display_name": "Data Quality Generator",
#         "mcp_servers": {"grab-data", "hubble", "midas"},
#         "editable": True,
#         "model_selection_open": False,
#         "hidden": True,  # Hidden from regular users in system prompts
#         # Redaction policy
#         "redact_conversation_message": False,
#     },
#     AgentType.CONTEXTIQ: {
#         "prompt_file": "contextiq_instructions.md",
#         "agent_name": "contextiq",
#         "display_name": "ContextIQ",
#         "mcp_servers": {"grab-data", "hubble", "midas", "superset", "medallion"},
#         "editable": True,
#         "model_selection_open": False,
#         "hidden": True,  # Hidden from regular users in system prompts
#         # Redaction policy
#         "redact_conversation_message": False,
#     },
#     AgentType.CORTANA: {
#         "prompt_file": "cortana_instructions.md",
#         "agent_name": "cortana",
#         "display_name": "Cortana",
#         "mcp_servers": {"grab-data", "hubble", "midas", "superset", "medallion", "cortana"},
#         "editable": True,
#         "model_selection_open": False,
#         "hidden": True,       # Hidden from dashboard (UI-level)
#         "restricted": True,   # API blocks unauthorized users (403 error)
#         # Redaction policy
#         "redact_conversation_message": True,
#     },
#     AgentType.CORTANA_TEST: {
#         "prompt_file": "cortana_test_instructions.md",
#         "agent_name": "cortana_test",
#         "display_name": "Cortana Test",
#         "mcp_servers": {"grab-data", "hubble", "midas", "superset", "medallion", "cortana"},
#         "editable": True,
#         "model_selection_open": False,
#         "hidden": True,       # Hidden from dashboard (UI-level)
#         "restricted": True,   # API blocks unauthorized users (403 error)
#         # Redaction policy
#         "redact_conversation_message": True,
#     },
# }


# # Hardcoded tile-specific admin usernames for quick temporary access (no role setup needed)
# # Maps agent_name to list of usernames who can view/edit that specific tile
# HARDCODED_TILE_ADMINS: dict[str, list[str]] = {
#     # Example: "rca": ["john.doe", "jane.smith"],
#     # Example: "geo_poi": ["alice.wong"],
#     "geo_poi": ["aishan.low"],
# }

# # User-only roles that can view/use tiles but cannot edit settings
# # These roles grant usage permissions (chat + view) but NOT admin permissions (edit, lock)
# # Maps OIDC group name to list of agent names the group can view/use
# USER_ONLY_ROLES: dict[str, list[str]] = {
#     "ti-plf-analytics-portal-cortana-user": ["cortana"],
#     "ti-plf-analytics-portal-finsight-user": ["finsight"],
# }

# # Global admin groups with full access to ALL tiles
# # Users in these groups automatically have admin access to all agents
# GLOBAL_ADMIN_GROUPS: list[str] = [
#     "ti-plf-analytics-portal-superadmin",
# ]

# # Tile-specific admin roles
# # Map OIDC groups/roles to specific agent permissions
# # NOTE: These grant admin access (edit/lock) to specific tiles only
# # For global admins, see GLOBAL_ADMIN_GROUPS above
# # For user-only roles, see USER_ONLY_ROLES above
# TILE_ADMIN_ROLES: dict[str, list[str]] = {
#     # Specialized roles - tile-specific admin access
#     "Engineering-rca-admin": ["rca"],
#     "Engineering-geo-poi-admin": ["geo_poi"],
#     "Engineering-country-insights-admin": ["country_insights"],
#     "Engineering-medallion-architecture-admin": ["medallion_architecture"],
#     "ti-plf-analytics-portal-instrumentation-validator-admin": ["instrumentation_validator"],
#     "ti-plf-analytics-portal-statsig-admin": ["statsig"],
#     "ti-plf-analytics-portal-contextiq-admin": ["contextiq"],
#     "ti-plf-analytics-portal-cortana-admin": ["cortana", "cortana_test"],
#     "ti-plf-analytics-portal-finsight-admin": ["finsight"],
# }

# # MCP server configuration constants
# # Fallback MCP servers when configuration fails
# FALLBACK_MCP_SERVERS: list[str] = ["grab-data", "hubble", "midas", "superset", "medallion"]

# # Default JWT groups fields to check for user permissions
# DEFAULT_JWT_GROUPS_FIELDS: list[str] = ["groups", "roles", "authorities", "memberOf"]


# def get_enabled_mcp_servers_for_agent_type(agent_type: AgentType) -> set[str]:
#     """
#     Get the set of MCP server names that should be enabled for a given agent type.

#     Args:
#         agent_type: The type of agent being created

#     Returns:
#         Set of MCP server names to enable
#     """
#     # Get base servers from central config
#     enabled_servers = _AGENT_CONFIG[agent_type]["mcp_servers"].copy()

#     # Add slack if explicitly enabled via environment variable
#     if os.environ.get("ENABLE_SLACK_MCP", "false").lower() == "true":
#         enabled_servers.add("slack")

#     return enabled_servers


# def _is_admin_role_for_agent(group: str, agent_name: str) -> bool:
#     """
#     Helper function to check if a group grants admin access (not just user access) to an agent.
    
#     A group grants admin access if:
#     1. The group is in TILE_ADMIN_ROLES for this agent, AND
#     2. The group is NOT in USER_ONLY_ROLES for this agent (or not in USER_ONLY_ROLES at all)
    
#     Args:
#         group: OIDC group name
#         agent_name: The agent name to check
    
#     Returns:
#         True if the group grants admin access to the agent, False otherwise
#     """
#     # Group must be in TILE_ADMIN_ROLES for this agent
#     if group not in TILE_ADMIN_ROLES or agent_name not in TILE_ADMIN_ROLES[group]:
#         return False
    
#     # If the group is also in USER_ONLY_ROLES for this agent, it's not admin
#     if group in USER_ONLY_ROLES and agent_name in USER_ONLY_ROLES.get(group, []):
#         return False
    
#     return True


# def get_accessible_agents_for_groups(groups: list[str]) -> set[str]:
#     """
#     Get the set of agent names that the given groups have permission to access.
    
#     NOTE: This returns ALL agents the groups have access to, including:
#     - All agents for global admins (from GLOBAL_ADMIN_GROUPS)
#     - Admin access (can edit/lock settings) from TILE_ADMIN_ROLES
#     - User-only access (can view/chat only) from USER_ONLY_ROLES
    
#     To check for admin-only access, use can_edit_agent() instead.

#     Args:
#         groups: List of OIDC groups/roles

#     Returns:
#         Set of agent names that can be accessed by these groups
#     """
#     accessible_agents = set()

#     # Check if user is global admin (access to ALL agents)
#     if any(group in GLOBAL_ADMIN_GROUPS for group in groups):
#         # Global admins get all agent types
#         from app.agents.config import AgentType
#         return {agent_type.get_agent_name() for agent_type in AgentType}

#     # Check tile-specific admin roles from TILE_ADMIN_ROLES
#     for group in groups:
#         if group in TILE_ADMIN_ROLES:
#             accessible_agents.update(TILE_ADMIN_ROLES[group])

#     # Also check user-only roles from USER_ONLY_ROLES
#     for group in groups:
#         if group in USER_ONLY_ROLES:
#             accessible_agents.update(USER_ONLY_ROLES[group])

#     return accessible_agents


# def can_edit_agent(groups: list[str], agent_name: str) -> bool:
#     """
#     Check if the given groups have permission to edit a specific agent.

#     Args:
#         groups: List of OIDC groups/roles
#         agent_name: The agent name to check

#     Returns:
#         True if the groups have permission to edit the agent, False otherwise
#     """
#     try:
#         agent_type = AgentType.from_agent_name(agent_name)

#         # Check if agent is editable at all
#         if not agent_type.is_editable():
#             return False

#         # Check if user is global admin (access to ALL agents)
#         if any(group in GLOBAL_ADMIN_GROUPS for group in groups):
#             return True

#         # Check if user has tile-specific admin access (not just user-only access)
#         for group in groups:
#             if _is_admin_role_for_agent(group, agent_name):
#                 return True

#         # User only has user-only access or no access at all
#         return False

#     except ValueError:
#         # Unknown agent
#         return False


# def should_redact_conversation_messages_for(agent_type: Optional[AgentType]) -> bool:
#     """
#     Determine whether conversation messages should be redacted for a given agent.

#     Args:
#         agent_type: The agent type enum, or None.

#     Returns:
#         True if the agent's config enables message redaction, else False.
#     """
#     if not isinstance(agent_type, AgentType):
#         return False
#     try:
#         return bool(_AGENT_CONFIG[agent_type].get("redact_conversation_message", False))
#     except Exception:
#         return False


# def get_default_mcp_servers() -> set[str]:
#     """
#     Get the default set of MCP server names for fallback scenarios.

#     Returns:
#         Set of default MCP server names
#     """
#     # Import here to avoid circular imports
#     from .mcp_config import get_mcp_config

#     # Get default enabled servers from centralized MCP configuration
#     mcp_config = get_mcp_config()
#     enabled_servers = mcp_config.get_default_enabled_servers()

#     # Add slack if explicitly enabled via environment variable
#     if os.environ.get("ENABLE_SLACK_MCP", "false").lower() == "true":
#         enabled_servers.add("slack")

#     return enabled_servers


# def is_tile_admin(username: str, groups: list[str], agent_name: str) -> bool:
#     """
#     Check if user is admin for a specific tile (not just a user).

#     Args:
#         username: Username to check
#         groups: List of OIDC groups/roles
#         agent_name: The agent name to check

#     Returns:
#         True if user is admin for this specific tile (hardcoded or OIDC group), False otherwise
#     """
#     # Check if user is global admin
#     if any(group in GLOBAL_ADMIN_GROUPS for group in groups):
#         return True

#     # Check hardcoded tile-specific admin usernames
#     if agent_name in HARDCODED_TILE_ADMINS and username in HARDCODED_TILE_ADMINS[agent_name]:
#         return True

#     # Check OIDC tile-specific admin groups (exclude user-only roles)
#     for group in groups:
#         if _is_admin_role_for_agent(group, agent_name):
#             return True

#     return False


# def can_view_agent(username: str, groups: list[str], agent_name: str) -> bool:
#     """
#     Check if user can view a specific agent in system prompts.

#     Args:
#         username: Username to check
#         groups: List of OIDC groups/roles
#         agent_name: The agent name to check

#     Returns:
#         True if user can view the agent, False otherwise
#     """
#     # Special case: Non-agent tiles that are always visible
#     # (external links and public features without agent backend)
#     non_agent_tiles = ["funnelytics", "compass", "chatreplay"]
#     if agent_name in non_agent_tiles:
#         return True  # Always visible to all users
    
#     try:
#         agent_type = AgentType.from_agent_name(agent_name)

#         # If agent is not hidden, everyone can view it
#         if not agent_type.is_hidden():
#             return True

#         # For hidden agents, check if user has any access (admin or user-only)
#         # 1. Check if user is a tile admin
#         if is_tile_admin(username, groups, agent_name):
#             return True
        
#         # 2. Check if user has user-only role access to this hidden agent
#         for group in groups:
#             if group in USER_ONLY_ROLES and agent_name in USER_ONLY_ROLES[group]:
#                 return True
        
#         return False

#     except ValueError:
#         # Unknown agent
#         return False


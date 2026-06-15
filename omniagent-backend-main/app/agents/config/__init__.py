"""
Configuration package for ADK agents.

This package provides modular configuration for agents with backward compatibility.
New code should import from the specific modules (enums, agent_type_compat, permissions)
but all exports remain available at the package level for compatibility.
"""

# New modular imports
from .enums import LLMProvider, EnterpriseGPTAnthropicModel
from .agent_type_compat import AgentType
from .permissions import (
    get_enabled_mcp_servers_for_agent_type,
    get_accessible_agents_for_groups,
    can_edit_agent,
    can_view_agent,
    is_tile_admin,
    should_redact_conversation_messages_for,
    can_change_model,
    can_change_temperature,
    get_default_mcp_servers,
    GLOBAL_ADMIN_GROUPS,
    HARDCODED_TILE_ADMINS,
    USER_ONLY_ROLES,
    TILE_ADMIN_ROLES,
)
from .mcp_config import (
    MCPConfiguration,
    MCPServerConfig,
    get_mcp_config,
    get_mcp_file_mapping,
    get_mcp_server_capabilities,
    validate_mcp_servers,
)
from .summarization_config import (
    get_summarization_prompt,
    format_summary_message,
    SUMMARY_MIN_TOKENS,
    SUMMARY_TOKEN_BUFFER,
    SUMMARY_MESSAGE_TRUNCATE_LENGTH,
)

__all__ = [
    # Core enums
    "AgentType",
    "EnterpriseGPTAnthropicModel",
    "LLMProvider",

    # MCP Configuration
    "MCPConfiguration",
    "MCPServerConfig",
    "get_mcp_config",
    "get_mcp_file_mapping",
    "get_mcp_server_capabilities",
    "validate_mcp_servers",

    # Summarization Configuration
    "get_summarization_prompt",
    "format_summary_message",
    "SUMMARY_MIN_TOKENS",
    "SUMMARY_TOKEN_BUFFER",
    "SUMMARY_MESSAGE_TRUNCATE_LENGTH",

    # Permission functions
    "get_enabled_mcp_servers_for_agent_type",
    "get_accessible_agents_for_groups",
    "can_edit_agent",
    "can_view_agent",
    "is_tile_admin",
    "should_redact_conversation_messages_for",
    "can_change_model",
    "can_change_temperature",
    "get_default_mcp_servers",

    # Permission constants
    "GLOBAL_ADMIN_GROUPS",
    "HARDCODED_TILE_ADMINS",
    "USER_ONLY_ROLES",
    "TILE_ADMIN_ROLES",
]

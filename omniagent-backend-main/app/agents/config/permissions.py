"""
Consolidated permissions logic for chat apps.

This module contains all permission-related functions extracted from tile_config.py
and adapted to use the new YAML-based configuration system via ChatAppRegistry.
"""

from typing import List, Optional, Set, Union
from app.agents.config import AgentType
from app.core.config import logger


# Global admin groups with full access to ALL tiles
GLOBAL_ADMIN_GROUPS: List[str] = [
    "ti-plf-analytics-portal-superadmin",
]

# Hardcoded tile-specific admin usernames for quick temporary access
HARDCODED_TILE_ADMINS = {
    "geo_poi": ["aishan.low"],
}

# User-only roles that can view/use tiles but cannot edit settings
# These roles grant usage permissions (chat + view) but NOT admin permissions (edit, lock)
# Maps OIDC group name to list of agent names the group can view/use
USER_ONLY_ROLES = {
    "ti-plf-analytics-portal-cortana-user": ["cortana"],
    "ti-plf-analytics-portal-finsight-user": ["finsight"],
    "ti-plf-analytics-portal-mi6-user": ["mi6"],
    "ti-plf-analytics-portal-findata-chimp-user": ["findata_chimp"],
    "ti-plf-analytics-portal-topx-impact-score-card-user": ["top40_scorecard"],
    "ti-plf-analytics-portal-topx-impact-score-card-initiative-owners": ["top40_scorecard"],
    "ti-plf-analytics-portal-contractlab-user": ["contractlab"],
}

# Tile-specific admin roles
# Map OIDC groups/roles to specific agent permissions
# NOTE: These grant admin access (edit/lock) to specific tiles only
TILE_ADMIN_ROLES = {
    "ti-plf-analytics-portal-marketmuse-admin": ["marketmuse"],
    "Engineering-geo-poi-admin": ["geo_poi"],
    "Engineering-country-insights-admin": ["country_insights"],
    "Engineering-medallion-architecture-admin": ["medallion_architecture"],
    "ti-plf-analytics-portal-instrumentation-validator-admin": ["instrumentation_validator"],
    "ti-plf-analytics-portal-statsig-admin": ["statsig"],
    "ti-plf-analytics-portal-contextiq-admin": ["contextiq"],
    "ti-plf-analytics-portal-cortana-admin": ["cortana", "cortana_test"],
    "ti-plf-analytics-portal-finsight-admin": ["finsight"],
    "ti-plf-analytics-portal-mi6-admin": ["mi6"],
    "ti-plf-analytics-portal-findata-chimp-admin": ["findata_chimp"],
    "ti-plf-analytics-portal-topx-impact-score-card-admin": ["top40_scorecard"],
    "ti-plf-analytics-portal-contractlab-admin": ["contractlab"],
    "ti-plf-analytics-portal-gfb-bi-hub-admin": ["gfb_bi_hub"],
    "ti-plf-analytics-portal-cx-self-serve-admin": ["cx_self_serve"],
    "ti-plf-analytics-portal-expedite-admin": ["expedite"],
    "ti-plf-analytics-portal-ace-insights-lab-admin": ["ace_insights_lab"],
    "ti-plf-analytics-portal-payment-insights-lab-admin": ["payment_insights_lab"],
}

# TopX Re-knew chat bot permissions
TOPX_CHAT_ADMIN_GROUPS = [
    "ti-plf-analytics-portal-superadmin",
    "ti-plf-analytics-portal-topx-impact-score-card-admin"
]

# All groups that can access the TopX dashboard (and therefore Re-knew chat)
TOPX_ALL_GROUPS = [
    "ti-plf-analytics-portal-superadmin",
    "ti-plf-analytics-portal-topx-impact-score-card-admin",
    "ti-plf-analytics-portal-topx-impact-score-card-user",
    "ti-plf-analytics-portal-topx-impact-score-card-initiative-owners",
]

# MCP server configuration constants
# Fallback MCP servers when configuration fails
FALLBACK_MCP_SERVERS: List[str] = ["grab-data", "hubble", "midas", "superset", "medallion"]

# Default JWT groups fields to check for user permissions
DEFAULT_JWT_GROUPS_FIELDS: List[str] = ["groups", "roles", "authorities", "memberOf"]


def _get_access_control(agent_name: str) -> Optional["AppAccessControl"]:
    """Get access control config from registry (DB/YAML-backed). Returns None if unavailable."""
    try:
        from app.apps.registry import portal_registry
        app = portal_registry.get_app(agent_name)
        if app and app._base_config and app._base_config.access_control:
            return app._base_config.access_control
    except Exception:
        pass
    return None


def can_access_topx_chat(username: str, groups: list[str]) -> bool:
    """
    Check if user can access TopX Re-knew chat bot.

    All TopX dashboard viewers (users, initiative owners, admins, superadmins) have access.

    Args:
        username: User's username
        groups: User's LDAP groups from JWT claims

    Returns:
        bool: True if user has access
    """
    user_groups = set(groups or [])
    allowed = bool(user_groups.intersection(TOPX_ALL_GROUPS))

    if not allowed:
        logger.info(f"TopX chat access denied for user '{username}'")

    return allowed


def can_admin_reknew(username: str, groups: list[str]) -> bool:
    """
    Check if user can access Re-knew admin configuration endpoints
    (system prompt, knowledge document management).

    Restricted to superadmins and TopX admins only.

    Args:
        username: User's username
        groups: User's LDAP groups from JWT claims

    Returns:
        bool: True if user has admin access
    """
    user_groups = set(groups or [])
    return bool(user_groups.intersection(TOPX_CHAT_ADMIN_GROUPS))


def get_enabled_mcp_servers_for_agent_type(agent_type) -> Set[str]:
    """
    Get the set of MCP server names for a given agent type.

    Args:
        agent_type: The AgentType enum

    Returns:
        Set of MCP server names to enable
    """
    from app.apps.registry import portal_registry

    agent_name = agent_type.get_agent_name() if hasattr(agent_type, 'get_agent_name') else str(agent_type)
    app = portal_registry.get_app(agent_name)
    if not app:
        return set()

    enabled_servers = app.get_enabled_mcp_servers()

    return enabled_servers


def get_available_mcp_servers_for_agent_type(agent_type) -> Set[str]:
    """
    Get the set of available (selectable) MCP server names for a given agent type.

    Args:
        agent_type: The AgentType enum

    Returns:
        Set of available MCP server names
    """
    from app.apps.registry import portal_registry

    agent_name = agent_type.get_agent_name() if hasattr(agent_type, 'get_agent_name') else str(agent_type)
    app = portal_registry.get_app(agent_name)
    if not app:
        return set()

    available_servers = app.get_available_mcp_servers()

    return available_servers


def _is_admin_role_for_agent(group: str, agent_name: str) -> bool:
    """
    Helper function to check if a group grants admin access to an agent.

    A group grants admin access if:
    1. The group is in TILE_ADMIN_ROLES for this agent, AND
    2. The group is NOT in USER_ONLY_ROLES for this agent

    Args:
        group: OIDC group name
        agent_name: The agent name to check

    Returns:
        True if the group grants admin access to the agent, False otherwise
    """
    ac = _get_access_control(agent_name)
    if ac:
        return group in ac.tile_admin_roles and group not in ac.user_only_roles

    # Fallback to hardcoded dicts when access control is not defined
    if group not in TILE_ADMIN_ROLES or agent_name not in TILE_ADMIN_ROLES[group]:
        return False
    if group in USER_ONLY_ROLES and agent_name in USER_ONLY_ROLES.get(group, []):
        return False
    return True


def get_accessible_agents_for_groups(groups: List[str]) -> Set[str]:
    """
    Get the set of agent names that the given groups have permission to access.

    NOTE: This returns ALL agents the groups have access to, including:
    - All agents for global admins
    - Admin access from TILE_ADMIN_ROLES
    - User-only access from USER_ONLY_ROLES

    Args:
        groups: List of OIDC groups/roles

    Returns:
        Set of agent names that can be accessed by these groups
    """
    from app.apps.registry import portal_registry

    accessible_agents = set()

    # Check if user is global admin (access to ALL agents)
    if any(group in GLOBAL_ADMIN_GROUPS for group in groups):
        return set(portal_registry.get_all_app_names())

    groups_set = set(groups)

    # Check DB/YAML-backed configs
    ac_decided = set()  # agents whose AC defined and granted access
    ac_defined = set()  # agents that have access control defined
    for app_name, app in portal_registry.get_all_apps().items():
        if app._base_config and app._base_config.access_control:
            ac = app._base_config.access_control
            ac_defined.add(app_name)
            if groups_set & set(ac.tile_admin_roles) or groups_set & set(ac.user_only_roles):
                ac_decided.add(app_name)

    # For agents with AC defined: AC decides
    accessible_agents.update(ac_decided)

    # For agents without AC: fallback to hardcoded dicts
    for group in groups:
        if group in TILE_ADMIN_ROLES:
            for agent in TILE_ADMIN_ROLES[group]:
                if agent not in ac_defined:
                    accessible_agents.add(agent)
        if group in USER_ONLY_ROLES:
            for agent in USER_ONLY_ROLES[group]:
                if agent not in ac_defined:
                    accessible_agents.add(agent)

    return accessible_agents


def can_edit_agent(groups: List[str], agent_name: str) -> bool:
    """
    Check if the given groups have permission to edit a specific agent.

    Args:
        groups: List of OIDC groups/roles
        agent_name: The agent name to check

    Returns:
        True if the groups have permission to edit the agent, False otherwise
    """
    from app.apps.registry import portal_registry

    app = portal_registry.get_app(agent_name)
    if not app:
        return False

    # Check if agent is editable at all
    if not app.is_editable():
        return False

    # Check if user is global admin
    if any(group in GLOBAL_ADMIN_GROUPS for group in groups):
        return True

    # Check tile-specific admin access
    for group in groups:
        if _is_admin_role_for_agent(group, agent_name):
            return True

    return False


def can_change_model(groups: List[str], agent_name: str) -> bool:
    """
    Check if the given groups have permission to change the model for a specific agent.

    Permission Model:
    - If model is NOT locked: Any user who can view the agent can change model
    - If model IS locked: Only admins can unlock/change

    Args:
        groups: List of OIDC groups/roles
        agent_name: The agent name to check

    Returns:
        True if the groups have permission to potentially change the model
    """
    from app.apps.registry import portal_registry

    app = portal_registry.get_app(agent_name)
    if not app:
        return False

    # Check if model selection is open to all users
    if app.is_model_selection_open():
        return True

    # For restricted agents, check if user has any access
    if app.is_restricted():
        # Check admin access
        if any(group in GLOBAL_ADMIN_GROUPS for group in groups):
            return True

        ac = _get_access_control(agent_name)
        if ac:
            return any(
                group in ac.tile_admin_roles or group in ac.user_only_roles
                for group in groups
            )

        # Fallback to hardcoded dicts when access control is not defined
        return any(
            (group in TILE_ADMIN_ROLES and agent_name in TILE_ADMIN_ROLES[group])
            or (group in USER_ONLY_ROLES and agent_name in USER_ONLY_ROLES[group])
            for group in groups
        )

    # For non-restricted agents, everyone can change unlocked settings
    return True


def can_change_temperature(groups: List[str], agent_name: str) -> bool:
    """
    Check if the given groups have permission to change the temperature for a specific agent.

    Args:
        groups: List of OIDC groups/roles
        agent_name: The agent name to check

    Returns:
        True if the groups have permission to change the temperature
    """
    # Temperature control uses the same permissions as model selection
    return can_change_model(groups, agent_name)


def is_tile_admin(username: str, groups: List[str], agent_name: str, exclude_global_admin: bool = False) -> bool:
    """
    Check if user is admin for a specific tile (not just a user).

    Args:
        username: Username to check
        groups: List of OIDC groups/roles
        agent_name: The agent name to check
        exclude_global_admin: Whether to exclude global admin from the check
    Returns:
        True if user is admin for this specific tile, False otherwise
    """
    # Check if user is global admin
    if not exclude_global_admin and any(group in GLOBAL_ADMIN_GROUPS for group in groups):
        return True

    ac = _get_access_control(agent_name)
    if ac:
        return username in ac.hardcoded_admins or any(
            group in ac.tile_admin_roles and group not in ac.user_only_roles
            for group in groups
        )

    # Fallback to hardcoded dicts when access control is not defined
    if agent_name in HARDCODED_TILE_ADMINS and username in HARDCODED_TILE_ADMINS[agent_name]:
        return True
    for group in groups:
        if _is_admin_role_for_agent(group, agent_name):
            return True
    return False


def can_view_agent(username: str, groups: List[str], agent_name: str) -> bool:
    """
    Check if user can view a specific agent.

    Args:
        username: Username to check
        groups: List of OIDC groups/roles
        agent_name: The agent name to check

    Returns:
        True if user can view the agent, False otherwise
    """
    from app.apps.registry import portal_registry

    # Special case: Non-agent tiles that are always visible
    non_agent_tiles = ["funnelytics", "compass", "chatreplay", "monte"]
    if agent_name in non_agent_tiles:
        return True

    app = portal_registry.get_app(agent_name)
    if not app:
        return False

    # If agent is not hidden, everyone can view it
    if not app.is_hidden():
        return True

    # For hidden agents, check if user has any access
    # 1. Check if user is a tile admin
    if is_tile_admin(username, groups, agent_name):
        return True

    # 2. Check if user has user-only role access
    ac = _get_access_control(agent_name)
    if ac:
        return any(group in ac.user_only_roles for group in groups)

    # Fallback to hardcoded dicts when access control is not defined
    return any(
        group in USER_ONLY_ROLES and agent_name in USER_ONLY_ROLES[group]
        for group in groups
    )


def should_redact_conversation_messages_for(agent_type_or_name: Optional[Union[AgentType, str]]) -> bool:
    """
    Determine whether conversation messages should be redacted for a given agent.

    Args:
        agent_type_or_name: The agent type enum, agent name string, or None

    Returns:
        True if the agent's config enables message redaction, else False
    """
    if not agent_type_or_name:
        return False

    try:
        from app.apps.registry import portal_registry

        # Handle both AgentType enum and string agent names
        if isinstance(agent_type_or_name, str):
            agent_name = agent_type_or_name
        else:
            agent_name = agent_type_or_name.get_agent_name()

        app = portal_registry.get_app(agent_name)
        return app.should_redact_messages() if app else False
    except Exception:
        return False


def get_default_mcp_servers() -> Set[str]:
    """
    Get the default set of MCP server names for fallback scenarios.

    Returns:
        Set of default MCP server names
    """
    # Import here to avoid circular imports
    from app.agents.config.mcp_config import get_mcp_config

    # Get default enabled servers from centralized MCP configuration
    mcp_config = get_mcp_config()
    enabled_servers = mcp_config.get_default_enabled_servers()

    return enabled_servers


def get_locked_model_for_agent(agent_name: str, username: str = None) -> Optional[dict[str, str]]:
    """
    Get the locked model configuration for a specific agent.

    Args:
        agent_name: The agent name to check
        username: Username for user-specific configurations

    Returns:
        Dict with model configuration if locked, None otherwise
    """
    try:
        from app.storage.agent_model_repository import AgentModelRepository
        from app.storage.connection import get_session

        # Use proper session management with cleanup
        session_gen = get_session()
        session = next(session_gen)
        try:
            model_repo = AgentModelRepository(session)
            locked_config = model_repo.get_configuration(agent_name, username)

            if locked_config:
                return {
                    "model_provider": locked_config.model_provider,
                    "model_name": locked_config.model_name,
                    "model_id": locked_config.model_id,
                    "locked_by": locked_config.locked_by,
                    "locked_at": locked_config.locked_at.isoformat()
                }
            return None
        finally:
            # Ensure session cleanup
            session.close()

    except Exception:
        # If database lookup fails, assume no locked model
        return None


def get_locked_extended_thinking_for_agent(agent_name: str, username: str = None) -> Optional[dict[str, any]]:
    """
    Get the locked extended thinking configuration for a specific agent.

    Args:
        agent_name: The agent name to check
        username: Username for user-specific configurations

    Returns:
        Dict with extended thinking configuration if locked, None otherwise
    """
    try:
        from app.storage.agent_extended_thinking_repository import (
            AgentExtendedThinkingRepository,
        )
        from app.storage.connection import get_session

        # Use proper session management with cleanup
        session_gen = get_session()
        session = next(session_gen)
        try:
            thinking_repo = AgentExtendedThinkingRepository(session)
            # Support for username depends on repository implementation
            # Currently using agent_name only as per current repository
            locked_config = thinking_repo.get_configuration(agent_name)

            if locked_config:
                return {
                    "enable_extended_thinking": locked_config.enable_extended_thinking,
                    "thinking_budget_tokens": locked_config.thinking_budget_tokens,
                    "locked_by": locked_config.locked_by,
                    "locked_at": locked_config.locked_at.isoformat()
                }
            return None
        finally:
            # Ensure session cleanup
            session.close()

    except Exception:
        # If database lookup fails, assume no locked extended thinking
        return None


def get_locked_temperature_for_agent(agent_name: str, username: str = None) -> Optional[dict[str, float]]:
    """
    Get the locked temperature configuration for a specific agent.

    Args:
        agent_name: The agent name to check
        username: Username for user-specific configurations

    Returns:
        Dict with temperature configuration if locked, None otherwise
    """
    try:
        from app.storage.agent_temperature_repository import AgentTemperatureRepository
        from app.storage.connection import get_session

        # Use proper session management with cleanup
        session_gen = get_session()
        session = next(session_gen)
        try:
            temp_repo = AgentTemperatureRepository(session)
            locked_config = temp_repo.get_configuration(agent_name, username)

            if locked_config:
                return {
                    "temperature": locked_config.temperature,
                    "locked_by": locked_config.locked_by,
                    "locked_at": locked_config.locked_at.isoformat()
                }
            return None
        finally:
            # Ensure session cleanup
            session.close()

    except Exception:
        # If database lookup fails, assume no locked temperature
        return None


def get_user_admin_tiles(groups: List[str]) -> List[str]:
    """
    Return sorted list of *restricted* tile names that the user is an admin of.

    Used to populate the tile dropdown in the Register Skill form.  Only
    restricted tiles are eligible — open tiles cannot own private skills.
    NOTE: Global admin groups are intentionally ignored for portal-skills.
    A user must have tile-specific admin group membership.
    """
    from app.apps.registry import portal_registry

    groups_set = set(groups)

    admin_tiles: set[str] = set()
    for app_name, app in portal_registry.get_all_apps().items():
        if not app.is_restricted():
            continue
        ac = _get_access_control(app_name)
        if ac:
            if groups_set & set(ac.tile_admin_roles):
                admin_tiles.add(app_name)
        else:
            for group in groups:
                if group in TILE_ADMIN_ROLES and app_name in TILE_ADMIN_ROLES[group]:
                    admin_tiles.add(app_name)

    return sorted(admin_tiles)


def get_user_accessible_tiles(groups: List[str]) -> List[str]:
    """
    Return sorted list of *restricted* tile names the user can ACCESS — either
    as admin or as a regular user.

    Used by the list endpoint to determine which private skills are visible.
    Insights Lab users automatically see skills from all tiles they belong to
    because we pass their full OIDC group list here with zero extra config.
    NOTE: Global admin groups are intentionally ignored for portal-skills.
    A user must have tile-specific admin/user group membership.
    """
    from app.apps.registry import portal_registry

    groups_set = set(groups)

    accessible: set[str] = set()
    for app_name, app in portal_registry.get_all_apps().items():
        if not app.is_restricted():
            continue
        ac = _get_access_control(app_name)
        if ac:
            if groups_set & set(ac.tile_admin_roles) or groups_set & set(ac.user_only_roles):
                accessible.add(app_name)
        else:
            for group in groups:
                in_admin = group in TILE_ADMIN_ROLES and app_name in TILE_ADMIN_ROLES[group]
                in_user = group in USER_ONLY_ROLES and app_name in USER_ONLY_ROLES[group]
                if in_admin or in_user:
                    accessible.add(app_name)

    return sorted(accessible)


def get_agent_config(agent_type) -> any:
    """
    Get the configuration for an agent type.

    Args:
        agent_type: The AgentType enum or agent name string

    Returns:
        An object with LLM configuration properties
    """
    from app.apps.registry import portal_registry
    from app.agents.config.enums import LLMProvider

    agent_name = agent_type.get_agent_name() if hasattr(agent_type, 'get_agent_name') else str(agent_type)
    app = portal_registry.get_app(agent_name)
    if not app:
        # Return a minimal default object if app not found
        class DefaultConfig:
            llm_provider = LLMProvider.ANTHROPIC
            anthropic_model = "anthropic.claude-3-5-sonnet-20240620-v1:0"
            temperature = 0.0
            instruction = ""
        return DefaultConfig()

    # Create a dynamic object that mimics LLMConfig
    class AgentConfigProxy:
        def __init__(self, app_instance):
            # Map LLM provider
            llm_provider_val = getattr(app_instance.config, "llm_provider", "anthropic")
            self.llm_provider = LLMProvider(llm_provider_val or "anthropic")
            
            # Set model names (check both config types)
            self.openai_model = getattr(app_instance.config, "openai_model", None)
            self.anthropic_model = getattr(app_instance.config, "anthropic_model", None)
            self.google_model = getattr(app_instance.config, "google_model", None)
            self.azure_ai_model = getattr(app_instance.config, "azure_ai_model", None)
            
            # Non-chat specific settings if available
            if hasattr(app_instance.config, "agent_settings") and app_instance.config.agent_settings:
                settings = app_instance.config.agent_settings
                self.openai_model = self.openai_model or settings.get("openai_model")
                self.anthropic_model = self.anthropic_model or settings.get("anthropic_model")
                self.google_model = self.google_model or settings.get("google_model")
                self.azure_ai_model = self.azure_ai_model or settings.get("azure_ai_model")
                self.temperature = settings.get("temperature", 0.0)
            else:
                self.temperature = getattr(app_instance.config, "temperature", 0.0) or 0.0
            
            # Other params
            self.instruction = app_instance.get_instructions()
            self.agent_name = app_instance.get_agent_name()

    return AgentConfigProxy(app)

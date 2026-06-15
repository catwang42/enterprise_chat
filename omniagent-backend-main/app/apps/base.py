"""
Base classes for all applications in Analytics Portal.

This module provides the abstract base class and common configuration models
that all applications (chat-based and non-chat) inherit from.
"""

import logging
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Set

from langchain_openai import ChatOpenAI
from pydantic import BaseModel

from app.agents.config import AgentType

logger = logging.getLogger(__name__)


class AppMetadata(BaseModel):
    """Metadata for all apps."""

    app_name: str
    description: Optional[str] = None
    version: str = "1.0"
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class AppFeatures(BaseModel):
    """Feature flags for all applications."""

    editable: bool = True
    user_specific: bool = False
    model_selection_open: bool = False
    hidden: bool = False
    restricted: bool = False


class AppSecurity(BaseModel):
    """Security configuration for all applications."""

    redact_conversation_message: bool = False


class AppAccessControl(BaseModel):
    """Access control configuration for all applications."""

    hardcoded_admins: List[str] = []
    user_only_roles: List[str] = []
    tile_admin_roles: List[str] = []


class UnifiedAppConfig(BaseModel):
    """
    Unified configuration model for all applications.

    This serves as the base for both chat and non-chat application
    configurations, ensuring consistent security and feature support.
    """

    app_name: str
    agent_name: Optional[str] = None
    agent_type_enum: Optional[str] = None
    slug: Optional[str] = None
    prompt_file: Optional[str] = None
    mcp_servers: List[str] = []
    available_mcp_servers: List[str] = []
    features: AppFeatures = AppFeatures()
    security: AppSecurity = AppSecurity()
    access_control: AppAccessControl = AppAccessControl()
    metadata: Optional[AppMetadata] = None

    def get_agent_type(self) -> Optional[AgentType]:
        """Get AgentType enum from string representation."""
        if not self.agent_type_enum:
            return None
        try:
            for at in AgentType:
                if at.name == self.agent_type_enum.upper():
                    return at
            return None
        except Exception:
            return None


class BaseAppRegistry(ABC):
    """
    Base registry for applications.

    Provides common functionality for loading and managing applications
    from configurations.
    """

    def __init__(self, app_type: str):
        """
        Initialize the registry.

        Args:
            app_type: The application type ('chat' or 'non_chat')
        """
        self.app_type = app_type
        self._apps: Dict[str, "BaseApp"] = {}
        self._enum_map: Dict[str, str] = {}  # enum_name -> app_name

    def register_app(self, app_name: str, app: "BaseApp"):
        """Register an application instance."""
        self._apps[app_name] = app
        # Try to extract enum from config if it exists
        base_config = getattr(app, "_base_config", None)
        if base_config and hasattr(base_config, "agent_type_enum"):
            enum_name = base_config.agent_type_enum
            if enum_name:
                self._enum_map[enum_name] = app_name
        logger.info(f"Registered {self.app_type} app: {app_name}")

    def get_app(self, app_name: str) -> Optional["BaseApp"]:
        """Get app by name."""
        return self._apps.get(app_name)

    def get_app_by_enum(self, enum_name: str) -> Optional["BaseApp"]:
        """Get app by AgentType enum name."""
        app_name = self._enum_map.get(enum_name)
        if app_name:
            return self._apps.get(app_name)
        return None

    def get_all_apps(self) -> Dict[str, "BaseApp"]:
        """Get all registered apps."""
        return self._apps.copy()

    def get_all_app_names(self) -> List[str]:
        """Get all application names."""
        return list(self._apps.keys())


class BaseApp(ABC):
    """
    Unified base class for all applications.

    This class provides the core interface and agent creation capabilities
    for all application types in the portal.
    """

    def __init__(self, metadata: AppMetadata):
        """
        Initialize the base app.

        Args:
            metadata: Application metadata
        """
        self.metadata = metadata
        self._default_agent_type: Optional[AgentType] = None
        self._base_config: Optional[UnifiedAppConfig] = None

    @abstractmethod
    def get_app_name(self) -> str:
        """
        Get the application name.

        Returns:
            The app name string
        """
        pass

    @abstractmethod
    def get_app_type(self) -> str:
        """
        Get the application type.

        Returns:
            The app type ('chat' or 'non_chat')
        """
        pass

    def get_prompt_directory(self) -> str:
        """
        Get the directory name where prompts for this app type are stored.

        Returns:
            Directory name (e.g., 'chat' or 'non_chat')
        """
        return self.get_app_type()

    def get_agent_name(self) -> str:
        """Get the agent name identifier."""
        if self._base_config and self._base_config.agent_name:
            return self._base_config.agent_name
        return self.get_app_name().lower().replace(" ", "_")

    def get_prompt_filename(self) -> Optional[str]:
        """Get the prompt filename."""
        if self._base_config and self._base_config.prompt_file:
            return self._base_config.prompt_file
        return None

    def get_enabled_mcp_servers(self) -> Set[str]:
        """Get the set of enabled MCP servers."""
        if self._base_config:
            return set(self._base_config.mcp_servers)
        return set()

    def get_available_mcp_servers(self) -> Set[str]:
        """Get the set of available MCP servers."""
        if self._base_config and self._base_config.available_mcp_servers:
            return set(self._base_config.available_mcp_servers)
        # Fallback to enabled servers if available list is not provided
        return self.get_enabled_mcp_servers()

    def is_editable(self) -> bool:
        """Check if system prompt is editable."""
        if self._base_config:
            return self._base_config.features.editable
        return True

    def is_user_specific(self) -> bool:
        """Check if agent is user-specific."""
        if self._base_config:
            return self._base_config.features.user_specific
        return False

    def is_model_selection_open(self) -> bool:
        """Check if model selection is open to all users."""
        if self._base_config:
            return self._base_config.features.model_selection_open
        return False

    def is_hidden(self) -> bool:
        """Check if agent is hidden from regular users."""
        if self._base_config:
            return self._base_config.features.hidden
        return False

    def is_restricted(self) -> bool:
        """Check if agent has restricted access."""
        if self._base_config:
            return self._base_config.features.restricted
        return False

    def should_redact_messages(self) -> bool:
        """Check if messages should be redacted."""
        if self._base_config:
            return self._base_config.security.redact_conversation_message
        return False

    async def create_agent_factory(
        self,
        username: Optional[str] = None,
        agent_type: Optional[str] = None,
        session_id: Optional[str] = None,
        enabled_mcps: Optional[list[str]] = None,
        mcp_ranking: Optional[list[dict]] = None,
        tool_selections: Optional[dict[str, list[str]]] = None,
    ) -> tuple[Any, Any]:
        """
        Create an agent factory for this app.

        Returns:
            Tuple of (agent_factory, client_manager)
        """
        from app.agents.adk_agent import create_agent_factory

        # Determine agent type (as string agent name)
        if agent_type is None:
            agent_type = self.get_agent_name()
            if not agent_type:
                agent_type = "insights_generation"

        # Use config defaults if not provided
        if enabled_mcps is None and self._base_config:
            enabled_mcps = self._base_config.mcp_servers

        logger.info(
            "Creating agent factory for %s (%s) with agent type %s",
            self.get_app_name(),
            self.get_app_type(),
            agent_type,
        )

        return await create_agent_factory(
            username=username,
            agent_type=agent_type,
            session_id=session_id,
            enabled_mcps=enabled_mcps,
            mcp_ranking=mcp_ranking,
            tool_selections=tool_selections,
            app_type=self.get_app_type(),
        )

    async def create_simple_llm(
        self,
        model: str = "azure/gpt-4o",
        temperature: float = 0.3,
        max_tokens: int = 2000,
        timeout: int = 120,
        use_non_tracking_gpt_key: bool = True,
    ) -> Optional[ChatOpenAI]:
        """Create a simple LLM client."""
        from app.core.config import app_config

        api_key = (
            app_config.enterprisegpt_private_api_key_non_tracking if use_non_tracking_gpt_key else app_config.enterprisegpt_private_api_key
        )
        base_url = (
            app_config.enterprisegpt_private_endpoint
        )

        if not api_key or not base_url:
            logger.warning("EnterpriseGPT not configured for %s", self.get_app_name())
            return None

        unified_base_url = base_url + "/unified/v1/"

        logger.info("Creating simple LLM with model: %s with non_tracking_flag: %s", model, use_non_tracking_gpt_key)

        return ChatOpenAI(
            model=model,
            api_key=api_key,
            base_url=unified_base_url,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=timeout,
        )

"""
Selection Service

Handles all agent configuration selection operations including permissions,
locks, and configuration management for temperature, model, and extended thinking.
"""

import logging
from typing import Any, Generic, Protocol, TypeVar

from sqlalchemy.orm import Session

from app.agents.config.permissions import can_edit_agent
from app.services.agent_service import agent_service

logger = logging.getLogger(__name__)

# Generic types for configurations
ConfigType = TypeVar("ConfigType")
RequestType = TypeVar("RequestType")
ResponseType = TypeVar("ResponseType")


class ConfigurationRepository(Protocol):
    """Protocol for configuration repositories."""

    def get_configuration(self, agent_name: str) -> Any | None:
        """Get configuration for an agent."""
        ...

    def upsert_configuration(self, agent_name: str, **kwargs) -> Any:
        """Create or update configuration."""
        ...

    def delete_configuration(self, agent_name: str) -> bool:
        """Delete configuration."""
        ...

    def list_all_configurations(self) -> list[Any]:
        """List all configurations."""
        ...


class PermissionChecker(Protocol):
    """Protocol for permission checking functions."""

    def __call__(self, groups: list[str], agent_name: str) -> bool:
        """Check if user has permission for the operation."""
        ...


class SelectionService(Generic[ConfigType, RequestType, ResponseType]):
    """
    Generic service for handling agent configuration selections.

    This service provides common operations for temperature, model, and extended thinking selections.
    """

    def __init__(
        self,
        repository_class: type,
        permission_checker: PermissionChecker,
        config_name: str,
        valid_range: tuple[float, float] | None = None
    ):
        """
        Initialize the selection service.

        Args:
            repository_class: Repository class for database operations
            permission_checker: Function to check user permissions
            config_name: Name of the configuration type (e.g., "temperature", "model")
            valid_range: Optional tuple of (min, max) for numeric validations
        """
        self.repository_class = repository_class
        self.permission_checker = permission_checker
        self.config_name = config_name
        self.valid_range = valid_range

    def validate_agent_name(self, agent_name: str) -> None:
        """Validate that agent name exists."""
        if not agent_service.exists(agent_name):
            from fastapi import HTTPException
            raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")

    def check_user_permissions(self, username: str, groups: list[str], agent_name: str) -> bool:
        """Check if user can change configuration for specific agent."""
        result = self.permission_checker(groups, agent_name)

        if result:
            logger.info(f"User '{username}' granted {self.config_name} control access to '{agent_name}'")
        else:
            logger.info(f"User '{username}' with groups {groups} denied {self.config_name} control access to '{agent_name}'")

        return result

    def check_edit_permissions(self, username: str, groups: list[str], agent_name: str) -> None:
        """Check if user has admin permissions to edit configuration."""
        if not can_edit_agent(groups, agent_name):
            from fastapi import HTTPException
            raise HTTPException(
                status_code=403,
                detail=f"User '{username}' does not have admin permission to configure {self.config_name} for '{agent_name}'"
            )

    def validate_numeric_range(self, value: float, field_name: str) -> None:
        """Validate that a numeric value is within the valid range."""
        if self.valid_range and not (self.valid_range[0] <= value <= self.valid_range[1]):
            from fastapi import HTTPException
            raise HTTPException(
                status_code=400,
                detail=f"{field_name} must be between {self.valid_range[0]} and {self.valid_range[1]}"
            )

    def get_configuration(self, session: Session, agent_name: str, username: str = None) -> Any | None:
        """Get configuration for a specific agent. For user-specific agents, username is required."""
        try:
            repository = self.repository_class(session)
            return repository.get_configuration(agent_name, username)
        except Exception as e:
            logger.error(f"Error fetching {self.config_name} configuration for '{agent_name}': {e}")
            return None

    def set_configuration(
        self,
        session: Session,
        agent_name: str,
        username: str,
        username_for_config: str = None,
        **config_data
    ) -> Any:
        """Set (create or update) configuration for a specific agent.
        
        Args:
            username: Username for locked_by field
            username_for_config: Username to use for user-specific configs (None for admin configs)
        """
        try:
            repository = self.repository_class(session)
            # Use username_for_config if provided, otherwise use username (backward compatibility)
            config_username = username_for_config if username_for_config is not None else username
            return repository.upsert_configuration(
                agent_name=agent_name,
                locked_by=username,
                username=config_username,
                **config_data
            )
        except Exception as e:
            logger.error(f"Error setting {self.config_name} configuration for '{agent_name}': {e}")
            from fastapi import HTTPException
            raise HTTPException(status_code=500, detail="Internal server error")

    def delete_configuration(self, session: Session, agent_name: str, username: str = None) -> bool:
        """Delete configuration for a specific agent. For user-specific agents, username is required."""
        try:
            repository = self.repository_class(session)
            return repository.delete_configuration(agent_name, username)
        except Exception as e:
            logger.error(f"Error deleting {self.config_name} configuration for '{agent_name}': {e}")
            from fastapi import HTTPException
            raise HTTPException(status_code=500, detail="Internal server error")

    def list_all_configurations(self, session: Session) -> list[Any]:
        """List all configurations."""
        try:
            repository = self.repository_class(session)
            return repository.list_all_configurations()
        except Exception as e:
            logger.error(f"Error listing {self.config_name} configurations: {e}")
            from fastapi import HTTPException
            raise HTTPException(status_code=500, detail="Internal server error")

    def has_any_admin_permission(self, groups: list[str]) -> bool:
        """Check if user has any admin permissions."""
        for app in agent_service.get_all_apps().values():
            if can_edit_agent(groups, app.get_agent_name()):
                return True
        return False


# Factory functions for specific selection types
def create_temperature_service():
    """Create a temperature selection service."""
    from app.agents.config.permissions import (
        can_change_model,  # Temperature uses same permissions as model
    )
    from app.storage.agent_temperature_repository import AgentTemperatureRepository

    return SelectionService(
        repository_class=AgentTemperatureRepository,
        permission_checker=can_change_model,
        config_name="temperature",
        valid_range=(0.0, 2.0)
    )


def create_model_service():
    """Create a model selection service."""
    from app.agents.config.permissions import can_change_model
    from app.storage.agent_model_repository import AgentModelRepository

    return SelectionService(
        repository_class=AgentModelRepository,
        permission_checker=can_change_model,
        config_name="model"
    )


def create_extended_thinking_service():
    """Create an extended thinking selection service."""
    from app.agents.config.permissions import (
        can_change_model,  # Extended thinking uses same permissions as model
    )
    from app.storage.agent_extended_thinking_repository import (
        AgentExtendedThinkingRepository,
    )

    return SelectionService(
        repository_class=AgentExtendedThinkingRepository,
        permission_checker=can_change_model,
        config_name="extended_thinking"
    )

import logging
from datetime import datetime
from typing import Optional

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session


from app.storage.models import AgentMCPConfiguration

logger = logging.getLogger(__name__)


class AgentMCPRepository:
    """Repository class for managing agent MCP server configurations in the database."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def _get_db_agent_name(self, agent_name: str, username: str = None) -> str:
        """Get the database agent name, handling user-specific agents."""
        if username:
            from app.services.agent_service import agent_service
            if agent_service.is_user_specific(agent_name):
                return f"{agent_name}_{username}"
        return agent_name

    def get_configuration(self, agent_name: str, username: str = None) -> Optional[AgentMCPConfiguration]:
        """Get MCP configuration by agent name. For user-specific agents, username is required."""
        try:
            db_agent_name = self._get_db_agent_name(agent_name, username)
            return (
                self.session.query(AgentMCPConfiguration)
                .filter(AgentMCPConfiguration.agent_name == db_agent_name)
                .first()
            )
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def _get_default_mcp_servers_for_agent(self, agent_name: str) -> list[str]:
        """Get default (available) MCP servers for an agent type."""
        try:
            from app.agents.config.permissions import get_available_mcp_servers_for_agent_type
            available_servers = get_available_mcp_servers_for_agent_type(agent_name)
            if available_servers:
                return list(available_servers)
            # If no servers found, log clearly so it's easy to debug
            logger.warning(
                f"get_available_mcp_servers_for_agent_type returned empty set for '{agent_name}'. "
                "Check that the agent is registered in portal_registry with available MCP servers."
            )
            return []
        except Exception as e:
            logger.error(f"Could not get default MCP servers for '{agent_name}': {e}", exc_info=True)
            return []

    def create_configuration(
        self,
        agent_name: str,
        mcp_servers: list[str],
        locked_by: str,
        mcp_ranking: Optional[list[dict]] = None,
        tool_selections: Optional[dict[str, list[str]]] = None,
        tool_ranking: Optional[dict[str, list[dict]]] = None,
        username: str = None
    ) -> AgentMCPConfiguration:
        """Create new agent MCP configuration."""
        db_agent_name = self._get_db_agent_name(agent_name, username)
        
        # Get default MCP servers for this agent type
        mcp_servers_default = self._get_default_mcp_servers_for_agent(agent_name)
        
        configuration = AgentMCPConfiguration(
            agent_name=db_agent_name,
            mcp_servers=mcp_servers,
            mcp_servers_default=mcp_servers_default,  # Store defaults at time of creation
            mcp_ranking=mcp_ranking,
            mcp_ranking_default=None,  # No default ranking
            tool_selections=tool_selections,
            tool_selections_default=None,  # No default tool selections
            tool_ranking=tool_ranking,
            is_locked=True,  # Default to locked when created via admin interface
            locked_by=locked_by,
            locked_at=datetime.utcnow(),
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )

        try:
            self.session.add(configuration)
            self.session.commit()
            return configuration
        except IntegrityError as e:
            self.session.rollback()
            msg = f"MCP configuration already exists for agent: {agent_name}"
            raise ValueError(msg) from e
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def update_configuration(
        self,
        agent_name: str,
        mcp_servers: list[str],
        locked_by: str,
        mcp_ranking: Optional[list[dict]] = None,
        tool_selections: Optional[dict[str, list[str]]] = None,
        tool_ranking: Optional[dict[str, list[dict]]] = None,
        username: str = None
    ) -> Optional[AgentMCPConfiguration]:
        """Update existing agent MCP configuration."""
        try:
            configuration = self.get_configuration(agent_name, username)
            if not configuration:
                return None

            configuration.mcp_servers = mcp_servers
            configuration.mcp_ranking = mcp_ranking
            configuration.tool_selections = tool_selections
            configuration.tool_ranking = tool_ranking
            configuration.is_locked = True  # Admin updates should always result in locked configuration
            configuration.locked_by = locked_by
            configuration.locked_at = datetime.utcnow()
            configuration.updated_at = datetime.utcnow()

            self.session.commit()
            return configuration
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def upsert_configuration(
        self,
        agent_name: str,
        mcp_servers: list[str],
        locked_by: str,
        mcp_ranking: Optional[list[dict]] = None,
        tool_selections: Optional[dict[str, list[str]]] = None,
        tool_ranking: Optional[dict[str, list[dict]]] = None,
        username: str = None
    ) -> AgentMCPConfiguration:
        """Create or update agent MCP configuration."""
        try:
            existing_configuration = self.get_configuration(agent_name, username)

            if existing_configuration:
                # Update existing configuration
                existing_configuration.mcp_servers = mcp_servers
                existing_configuration.mcp_ranking = mcp_ranking
                existing_configuration.tool_selections = tool_selections
                existing_configuration.tool_ranking = tool_ranking
                existing_configuration.is_locked = True  # Admin upserts should always result in locked configuration
                existing_configuration.locked_by = locked_by
                existing_configuration.locked_at = datetime.utcnow()
                existing_configuration.updated_at = datetime.utcnow()
                
                # Update defaults if they're not already set (for existing records)
                if not existing_configuration.mcp_servers_default:
                    existing_configuration.mcp_servers_default = self._get_default_mcp_servers_for_agent(agent_name)
                
                self.session.commit()
                return existing_configuration
            return self.create_configuration(agent_name, mcp_servers, locked_by, mcp_ranking, tool_selections, tool_ranking, username)
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def unlock_configuration(self, agent_name: str, username: str = None) -> bool:
        """Unlock agent MCP configuration (set is_locked to False)."""
        try:
            configuration = self.get_configuration(agent_name, username)
            if not configuration:
                return False

            if configuration.is_locked:
                configuration.is_locked = False
                configuration.updated_at = datetime.utcnow()
                self.session.commit()
                return True
            return False  # Already unlocked
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def delete_configuration(self, agent_name: str, username: str = None) -> bool:
        """Delete agent MCP configuration by agent name."""
        try:
            configuration = self.get_configuration(agent_name, username)
            if not configuration:
                return False

            self.session.delete(configuration)
            self.session.commit()
            return True
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def list_all_configurations(self) -> list[AgentMCPConfiguration]:
        """Get all agent MCP configurations."""
        try:
            return self.session.query(AgentMCPConfiguration).all()
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def exists(self, agent_name: str, username: str = None) -> bool:
        """Check if an MCP configuration exists for the given agent. For user-specific agents, username is required."""
        try:
            db_agent_name = self._get_db_agent_name(agent_name, username)
            return (
                self.session.query(AgentMCPConfiguration)
                .filter(AgentMCPConfiguration.agent_name == db_agent_name)
                .first()
            ) is not None
        except SQLAlchemyError:
            return False

    def get_configurations_by_admin(self, admin_username: str) -> list[AgentMCPConfiguration]:
        """Get all MCP configurations locked by a specific admin."""
        try:
            return (
                self.session.query(AgentMCPConfiguration)
                .filter(AgentMCPConfiguration.locked_by == admin_username)
                .all()
            )
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def get_locked_config_field(self, agent_name: str, field_name: str, username: str = None):
        """Get a specific field from locked configuration."""
        try:
            configuration = self.get_configuration(agent_name, username)
            if configuration and configuration.is_locked:
                return getattr(configuration, field_name, None)
            return None
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def get_default_config_field(self, agent_name: str, field_name: str, username: str = None):
        """Get a specific default configuration field for an agent."""
        try:
            configuration = self.get_configuration(agent_name, username)
            if configuration:
                return getattr(configuration, field_name, None)
            return None
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def get_locked_mcp_servers_for_agent(self, agent_name: str, username: str = None) -> Optional[list[str]]:
        """Get the locked MCP server list for a specific agent."""
        return self.get_locked_config_field(agent_name, "mcp_servers", username)

    def get_locked_mcp_ranking_for_agent(self, agent_name: str, username: str = None) -> Optional[list[dict]]:
        """Get the locked MCP ranking for a specific agent."""
        return self.get_locked_config_field(agent_name, "mcp_ranking", username)

    def get_locked_tool_selections_for_agent(self, agent_name: str, username: str = None) -> Optional[dict[str, list[str]]]:
        """Get the locked tool selections for a specific agent."""
        return self.get_locked_config_field(agent_name, "tool_selections", username)

    def get_locked_tool_ranking_for_agent(self, agent_name: str, username: str = None) -> Optional[dict[str, list[dict]]]:
        """Get the locked tool ranking for a specific agent."""
        return self.get_locked_config_field(agent_name, "tool_ranking", username)

    def get_default_mcp_servers_for_agent(self, agent_name: str, username: str = None) -> Optional[list[str]]:
        """Get the default MCP server list for a specific agent."""
        return self.get_default_config_field(agent_name, "mcp_servers_default", username)

    def get_default_mcp_ranking_for_agent(self, agent_name: str, username: str = None) -> Optional[list[dict]]:
        """Get the default MCP ranking for a specific agent."""
        return self.get_default_config_field(agent_name, "mcp_ranking_default", username)

    def get_default_tool_selections_for_agent(self, agent_name: str, username: str = None) -> Optional[dict[str, list[str]]]:
        """Get the default tool selections for a specific agent."""
        return self.get_default_config_field(agent_name, "tool_selections_default", username)

    def get_complete_configuration_for_agent(self, agent_name: str, username: str = None) -> Optional[dict]:
        """Get the complete configuration (servers, ranking, tools) for a specific agent (any config)."""
        try:
            configuration = self.get_configuration(agent_name, username)
            if configuration:
                # For user-specific agents, always use the base agent's current
                # available servers so new MCP servers propagate automatically.
                mcp_servers_default = configuration.mcp_servers_default
                if username:
                    current_defaults = self._get_default_mcp_servers_for_agent(agent_name)
                    if current_defaults:
                        mcp_servers_default = current_defaults

                return {
                    "mcp_servers": configuration.mcp_servers,
                    "mcp_ranking": configuration.mcp_ranking,
                    "tool_selections": configuration.tool_selections,
                    "tool_ranking": configuration.tool_ranking,
                    "is_locked": configuration.is_locked,
                    "locked_by": configuration.locked_by,
                    "locked_at": configuration.locked_at,
                    "mcp_servers_default": mcp_servers_default,
                    "mcp_ranking_default": configuration.mcp_ranking_default,
                    "tool_selections_default": configuration.tool_selections_default
                }
            return None
        except SQLAlchemyError:
            self.session.rollback()
            raise


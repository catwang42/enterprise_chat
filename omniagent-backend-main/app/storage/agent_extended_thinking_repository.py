from datetime import datetime
from typing import List, Optional

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.services.agent_service import agent_service
from app.storage.models import AgentExtendedThinkingConfiguration


class AgentExtendedThinkingRepository:
    """Repository class for managing agent extended thinking configurations in the database."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def _get_db_agent_name(self, agent_name: str, username: str = None) -> str:
        """Get the database agent name, handling user-specific agents."""
        if agent_service.is_user_specific(agent_name) and username:
            return f"{agent_name}_{username}"
        return agent_name

    def get_configuration(self, agent_name: str, username: str = None) -> Optional[AgentExtendedThinkingConfiguration]:
        """Get extended thinking configuration by agent name. For user-specific agents, username is required."""
        try:
            db_agent_name = self._get_db_agent_name(agent_name, username)
            return (
                self.session.query(AgentExtendedThinkingConfiguration)
                .filter(AgentExtendedThinkingConfiguration.agent_name == db_agent_name)
                .first()
            )
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def create_configuration(
        self,
        agent_name: str,
        enable_extended_thinking: bool,
        thinking_budget_tokens: int,
        locked_by: str,
        username: str = None
    ) -> AgentExtendedThinkingConfiguration:
        """Create new agent extended thinking configuration."""
        db_agent_name = self._get_db_agent_name(agent_name, username)
        configuration = AgentExtendedThinkingConfiguration(
            agent_name=db_agent_name,
            enable_extended_thinking=enable_extended_thinking,
            thinking_budget_tokens=thinking_budget_tokens,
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
            msg = f"Extended thinking configuration already exists for agent: {agent_name}"
            raise ValueError(msg) from e
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def update_configuration(
        self,
        agent_name: str,
        enable_extended_thinking: bool,
        thinking_budget_tokens: int,
        locked_by: str,
        username: str = None
    ) -> Optional[AgentExtendedThinkingConfiguration]:
        """Update existing agent extended thinking configuration."""
        try:
            configuration = self.get_configuration(agent_name, username)
            if not configuration:
                return None

            configuration.enable_extended_thinking = enable_extended_thinking
            configuration.thinking_budget_tokens = thinking_budget_tokens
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
        enable_extended_thinking: bool,
        thinking_budget_tokens: int,
        locked_by: str,
        username: str = None
    ) -> AgentExtendedThinkingConfiguration:
        """Create or update agent extended thinking configuration."""
        try:
            existing_configuration = self.get_configuration(agent_name, username)

            if existing_configuration:
                existing_configuration.enable_extended_thinking = enable_extended_thinking
                existing_configuration.thinking_budget_tokens = thinking_budget_tokens
                existing_configuration.locked_by = locked_by
                existing_configuration.locked_at = datetime.utcnow()
                existing_configuration.updated_at = datetime.utcnow()
                self.session.commit()
                return existing_configuration
            return self.create_configuration(agent_name, enable_extended_thinking, thinking_budget_tokens, locked_by, username)
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def delete_configuration(self, agent_name: str, username: str = None) -> bool:
        """Delete agent extended thinking configuration by agent name."""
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

    def list_all_configurations(self) -> List[AgentExtendedThinkingConfiguration]:
        """Get all agent extended thinking configurations."""
        try:
            return self.session.query(AgentExtendedThinkingConfiguration).all()
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def exists(self, agent_name: str, username: str = None) -> bool:
        """Check if an extended thinking configuration exists for the given agent. For user-specific agents, username is required."""
        try:
            db_agent_name = self._get_db_agent_name(agent_name, username)
            return (
                self.session.query(AgentExtendedThinkingConfiguration)
                .filter(AgentExtendedThinkingConfiguration.agent_name == db_agent_name)
                .first()
            ) is not None
        except SQLAlchemyError:
            return False

    def get_configurations_by_admin(self, admin_username: str) -> List[AgentExtendedThinkingConfiguration]:
        """Get all extended thinking configurations locked by a specific admin."""
        try:
            return (
                self.session.query(AgentExtendedThinkingConfiguration)
                .filter(AgentExtendedThinkingConfiguration.locked_by == admin_username)
                .all()
            )
        except SQLAlchemyError:
            self.session.rollback()
            raise

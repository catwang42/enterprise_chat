from datetime import datetime
from typing import List, Optional

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.storage.models import AgentTemperatureConfiguration


class AgentTemperatureRepository:
    """Repository class for managing agent temperature configurations in the database."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def _get_db_agent_name(self, agent_name: str, username: str = None) -> str:
        """Get the database agent name, handling user-specific agents."""
        from app.services.agent_service import agent_service
        if agent_service.is_user_specific(agent_name) and username:
            return f"{agent_name}_{username}"
        return agent_name

    def get_configuration(self, agent_name: str, username: str = None) -> Optional[AgentTemperatureConfiguration]:
        """Get temperature configuration by agent name. For user-specific agents, username is required."""
        try:
            db_agent_name = self._get_db_agent_name(agent_name, username)
            return (
                self.session.query(AgentTemperatureConfiguration)
                .filter(AgentTemperatureConfiguration.agent_name == db_agent_name)
                .first()
            )
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def create_configuration(
        self,
        agent_name: str,
        temperature: float,
        locked_by: str,
        username: str = None
    ) -> AgentTemperatureConfiguration:
        """Create new agent temperature configuration."""
        db_agent_name = self._get_db_agent_name(agent_name, username)
        configuration = AgentTemperatureConfiguration(
            agent_name=db_agent_name,
            temperature=temperature,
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
            msg = f"Temperature configuration already exists for agent: {agent_name}"
            raise ValueError(msg) from e
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def update_configuration(
        self,
        agent_name: str,
        temperature: float,
        locked_by: str,
        username: str = None
    ) -> Optional[AgentTemperatureConfiguration]:
        """Update existing agent temperature configuration."""
        try:
            configuration = self.get_configuration(agent_name, username)
            if not configuration:
                return None

            configuration.temperature = temperature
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
        temperature: float,
        locked_by: str,
        username: str = None
    ) -> AgentTemperatureConfiguration:
        """Create or update agent temperature configuration."""
        try:
            existing_configuration = self.get_configuration(agent_name, username)

            if existing_configuration:
                existing_configuration.temperature = temperature
                existing_configuration.locked_by = locked_by
                existing_configuration.locked_at = datetime.utcnow()
                existing_configuration.updated_at = datetime.utcnow()
                self.session.commit()
                return existing_configuration
            return self.create_configuration(agent_name, temperature, locked_by, username)
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def delete_configuration(self, agent_name: str, username: str = None) -> bool:
        """Delete agent temperature configuration by agent name."""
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

    def list_all_configurations(self) -> List[AgentTemperatureConfiguration]:
        """Get all agent temperature configurations."""
        try:
            return self.session.query(AgentTemperatureConfiguration).all()
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def exists(self, agent_name: str, username: str = None) -> bool:
        """Check if a temperature configuration exists for the given agent. For user-specific agents, username is required."""
        try:
            db_agent_name = self._get_db_agent_name(agent_name, username)
            return (
                self.session.query(AgentTemperatureConfiguration)
                .filter(AgentTemperatureConfiguration.agent_name == db_agent_name)
                .first()
            ) is not None
        except SQLAlchemyError:
            return False

    def get_configurations_by_admin(self, admin_username: str) -> List[AgentTemperatureConfiguration]:
        """Get all temperature configurations locked by a specific admin."""
        try:
            return (
                self.session.query(AgentTemperatureConfiguration)
                .filter(AgentTemperatureConfiguration.locked_by == admin_username)
                .all()
            )
        except SQLAlchemyError:
            self.session.rollback()
            raise


from datetime import datetime
from typing import List, Optional

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.services.agent_service import agent_service
from app.storage.models import SystemPromptOverride


class SystemPromptOverrideRepository:
    """Repository class for managing system prompt overrides in the database."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def _get_db_agent_name(self, agent_name: str, username: str = None) -> str:
        """Get the database agent name, handling user-specific agents."""
        if agent_service.is_user_specific(agent_name) and username:
            return f"{agent_name}_{username}"
        return agent_name

    def get_override(self, agent_name: str, username: str = None) -> Optional[SystemPromptOverride]:
        """Get system prompt override by agent name. For user-specific agents, username is required."""
        try:
            db_agent_name = self._get_db_agent_name(agent_name, username)
            return (
                self.session.query(SystemPromptOverride)
                .filter(SystemPromptOverride.agent_name == db_agent_name)
                .first()
            )
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def create_override(
        self,
        agent_name: str,
        content: str,
        username: str
    ) -> SystemPromptOverride:
        """Create new system prompt override."""
        db_agent_name = self._get_db_agent_name(agent_name, username)
        override = SystemPromptOverride(
            agent_name=db_agent_name,
            content=content,
            created_by=username,
            updated_by=username,
            created_at=datetime.utcnow(),  # noqa: DTZ003
            updated_at=datetime.utcnow(),  # noqa: DTZ003
        )

        try:
            self.session.add(override)
            self.session.commit()
            return override  # noqa: TRY300
        except IntegrityError as e:
            self.session.rollback()
            msg = f"System prompt override already exists for agent: {agent_name}"
            raise ValueError(msg) from e
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def update_override(
        self,
        agent_name: str,
        content: str,
        username: str
    ) -> Optional[SystemPromptOverride]:
        """Update existing system prompt override."""
        try:
            override = self.get_override(agent_name, username)
            if not override:
                return None

            override.content = content
            override.updated_by = username
            override.updated_at = datetime.utcnow()  # noqa: DTZ003

            self.session.commit()
            return override  # noqa: TRY300
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def upsert_override(
        self,
        agent_name: str,
        content: str,
        username: str
    ) -> SystemPromptOverride:
        """Create or update system prompt override."""
        # Check what db_agent_name will be used
        db_agent_name = self._get_db_agent_name(agent_name, username)

        try:
            existing_override = self.get_override(agent_name, username)

            if existing_override:
                existing_override.content = content
                existing_override.updated_by = username
                existing_override.updated_at = datetime.utcnow()  # noqa: DTZ003
                self.session.commit()
                return existing_override
            result = self.create_override(agent_name, content, username)
            return result
        except SQLAlchemyError:
            self.session.rollback()
            raise



    def list_all_overrides(self) -> List[SystemPromptOverride]:
        """Get all system prompt overrides."""
        try:
            return self.session.query(SystemPromptOverride).all()
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def exists(self, agent_name: str, username: str = None) -> bool:
        """Check if an override exists for the given agent. For user-specific agents, username is required."""
        try:
            db_agent_name = self._get_db_agent_name(agent_name, username)
            return (
                self.session.query(SystemPromptOverride)
                .filter(SystemPromptOverride.agent_name == db_agent_name)
                .first()
            ) is not None
        except SQLAlchemyError:
            return False

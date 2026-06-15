"""
Agent configuration resolver for summarization.

Handles loading agent config from database and resolving model overrides.
"""

import logging
from typing import Any

from app.services.agent_service import agent_service
from app.llm.router import ModelRouter
from app.services.summarization.types import AgentConfiguration

logger = logging.getLogger(__name__)


class ConfigResolver:
    """Resolves agent configuration for summarization."""

    @staticmethod
    def resolve(
        session_id: str,
        user_id: str,
        model_id: str | None = None
    ) -> Any:  # AgentConfiguration
        """
        Resolve complete agent configuration from database.

        Loads agent type and system prompt from database, then configures
        the model based on the provided model_id (for MANUAL) or uses
        existing config (for AUTO).

        Args:
            session_id: Session ID to look up
            user_id: User ID for system prompt override lookup
            model_id: Model ID to use (for MANUAL), None to use existing (for AUTO)

        Returns:
            AgentConfiguration with all necessary fields

        Raises:
            ValueError: If agent type cannot be resolved or configuration is invalid
        """
        from app.storage.connection import get_session

        for db in get_session():
            try:
                # 1. Load agent config from database
                agent_name, system_prompt = ConfigResolver._load_agent_config_from_db(
                    db, session_id, user_id
                )

                # 2. Resolve model configuration
                if model_id:
                    # MANUAL: Use provided model_id
                    logger.info(f"Using model: {model_id}")
                    llm_provider = ModelRouter.detect_provider_from_model_name(model_id)
                    openai_model, anthropic_model, google_model, azure_ai_model = \
                        ModelRouter.create_provider_model_config(llm_provider, model_id)
                    model_name = model_id
                else:
                    # AUTO: Load from session (would need to implement this path)
                    # For now, this is primarily for MANUAL trigger
                    raise ValueError("Auto-trigger config resolution not yet implemented in ConfigResolver")

                logger.info(
                    f"Resolved agent config: agent={agent_name}, "
                    f"provider={llm_provider.value}, model={model_name}"
                )

                return AgentConfiguration(
                    agent_name=agent_name,
                    model_name=model_name,
                    llm_provider=llm_provider,
                    openai_model=openai_model,
                    anthropic_model=anthropic_model,
                    google_model=google_model,
                    azure_ai_model=azure_ai_model,
                    system_prompt=system_prompt
                )

            finally:
                # get_session() handles closing via context manager
                pass

        # If we get here, get_session() didn't yield any session
        raise ValueError(f"Could not resolve agent configuration for session {session_id}")

    @staticmethod
    def _load_agent_config_from_db(
        db: Any,
        session_id: str,
        user_id: str
    ) -> tuple[str, str | None]:
        """
        Load agent configuration from database.

        Returns:
            Tuple of (agent_name, system_prompt)
        """
        from app.routes.system_prompts import get_effective_prompt_content
        from app.storage.models import ADKSession
        from app.storage.system_prompt_repository import SystemPromptOverrideRepository

        # Get ADKSession
        adk_session = db.query(ADKSession).filter(
            ADKSession.session_id == session_id
        ).first()

        if not adk_session:
            raise ValueError(f"Session not found: {session_id}")

        # Verify ownership
        if adk_session.user_id != user_id:
            raise ValueError(f"User {user_id} does not own session {session_id}")

        # Resolve agent name
        agent_type_str = adk_session.app if adk_session.app else adk_session.app_name
        # Try to resolve display name to agent name, fallback to using as-is
        agent_name = agent_service.get_agent_name_by_app_name(agent_type_str)
        if not agent_name:
            agent_name = agent_type_str

        # Load system prompt
        try:
            system_prompt, _ = get_effective_prompt_content(
                agent_name,
                SystemPromptOverrideRepository(db),
                user_id
            )
        except (ValueError, FileNotFoundError, OSError) as e:
            logger.warning(f"Could not load system prompt for {agent_name}: {e}")
            system_prompt = None

        return agent_name, system_prompt

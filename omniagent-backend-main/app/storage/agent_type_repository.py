"""Repository for AgentTypeDefinition CRUD operations."""

import logging
from datetime import datetime

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.storage.models import (
    AgentExtendedThinkingConfiguration,
    AgentMCPConfiguration,
    AgentModelConfiguration,
    AgentQuickAction,
    AgentSamplePrompt,
    AgentTemperatureConfiguration,
    AgentTypeDefinition,
    AgentWelcomeConfig,
    SystemPromptOverride,
    UserSkillSelection,
)

logger = logging.getLogger(__name__)


class AgentTypeDefinitionRepository:
    """Repository class for managing agent type definitions in the database."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_agent_name(self, agent_name: str) -> AgentTypeDefinition | None:
        """Get agent type definition by agent name."""
        try:
            return (
                self.session.query(AgentTypeDefinition)
                .filter(AgentTypeDefinition.agent_name == agent_name)
                .first()
            )
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def get_all(self, include_inactive: bool = False) -> list[AgentTypeDefinition]:
        """
        Get all agent type definitions.

        Args:
            include_inactive: If True, include soft-deleted agents

        Returns:
            List of agent type definitions
        """
        try:
            query = self.session.query(AgentTypeDefinition)
            if not include_inactive:
                query = query.filter(AgentTypeDefinition.is_active == True)  # noqa: E712
            return query.order_by(
                AgentTypeDefinition.display_order,
                AgentTypeDefinition.agent_name
            ).all()
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def create(
        self,
        agent_name: str,
        app_name: str,
        created_by: str,
        feature_editable: bool = True,
        feature_user_specific: bool = False,
        feature_model_selection_open: bool = False,
        feature_hidden: bool = False,
        feature_restricted: bool = False,
        security_redact_conversation_message: bool = False,
        hardcoded_admins: list[str] | None = None,
        user_only_roles: list[str] | None = None,
        tile_admin_roles: list[str] | None = None,
        home_description: str | None = None,
        agent_description: str | None = None,
        display_order: int = 0,
        categories: list[str] | None = None,
        icon_path: str | None = None,
        route_path: str | None = None,
        suggested_prompts: list[str] | None = None,
    ) -> AgentTypeDefinition:
        """
        Create a new agent type definition.

        Args:
            agent_name: Unique identifier for the agent
            app_name: Display name for the agent
            created_by: Username of the creator
            **kwargs: Optional feature flags and access control settings

        Returns:
            Created AgentTypeDefinition

        Raises:
            ValueError: If agent_name already exists
        """
        agent_type = AgentTypeDefinition(
            agent_name=agent_name,
            app_name=app_name,
            feature_editable=feature_editable,
            feature_user_specific=feature_user_specific,
            feature_model_selection_open=feature_model_selection_open,
            feature_hidden=feature_hidden,
            feature_restricted=feature_restricted,
            security_redact_conversation_message=security_redact_conversation_message,
            hardcoded_admins=hardcoded_admins or [],
            user_only_roles=user_only_roles or [],
            tile_admin_roles=tile_admin_roles or [],
            home_description=home_description,
            agent_description=agent_description,
            display_order=display_order,
            categories=categories or [],
            icon_path=icon_path,
            route_path=route_path,
            suggested_prompts=suggested_prompts or [],
            is_active=True,
            created_by=created_by,
            created_at=datetime.utcnow(),  # noqa: DTZ003
            updated_by=created_by,
            updated_at=datetime.utcnow(),  # noqa: DTZ003
        )

        try:
            self.session.add(agent_type)
            self.session.commit()
            return agent_type
        except IntegrityError as e:
            self.session.rollback()
            msg = f"Agent type definition already exists for agent: {agent_name}"
            raise ValueError(msg) from e
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def update(
        self,
        agent_name: str,
        updated_by: str,
        app_name: str | None = None,
        feature_editable: bool | None = None,
        feature_user_specific: bool | None = None,
        feature_model_selection_open: bool | None = None,
        feature_hidden: bool | None = None,
        feature_restricted: bool | None = None,
        security_redact_conversation_message: bool | None = None,
        hardcoded_admins: list[str] | None = None,
        user_only_roles: list[str] | None = None,
        tile_admin_roles: list[str] | None = None,
        home_description: str | None = None,
        agent_description: str | None = None,
        display_order: int | None = None,
        categories: list[str] | None = None,
        icon_path: str | None = None,
        route_path: str | None = None,
        suggested_prompts: list[str] | None = None,
    ) -> AgentTypeDefinition | None:
        """
        Update an existing agent type definition.

        Args:
            agent_name: Agent to update
            updated_by: Username of the updater
            **kwargs: Fields to update (None values are skipped)

        Returns:
            Updated AgentTypeDefinition or None if not found
        """
        try:
            agent_type = self.get_by_agent_name(agent_name)
            if not agent_type:
                return None

            # Update only provided fields
            if app_name is not None:
                agent_type.app_name = app_name
            if feature_editable is not None:
                agent_type.feature_editable = feature_editable
            if feature_user_specific is not None:
                agent_type.feature_user_specific = feature_user_specific
            if feature_model_selection_open is not None:
                agent_type.feature_model_selection_open = feature_model_selection_open
            if feature_hidden is not None:
                agent_type.feature_hidden = feature_hidden
            if feature_restricted is not None:
                agent_type.feature_restricted = feature_restricted
            if security_redact_conversation_message is not None:
                agent_type.security_redact_conversation_message = (
                    security_redact_conversation_message
                )
            if hardcoded_admins is not None:
                agent_type.hardcoded_admins = hardcoded_admins
            if user_only_roles is not None:
                agent_type.user_only_roles = user_only_roles
            if tile_admin_roles is not None:
                agent_type.tile_admin_roles = tile_admin_roles
            if home_description is not None:
                agent_type.home_description = home_description
            if agent_description is not None:
                agent_type.agent_description = agent_description
            if display_order is not None:
                agent_type.display_order = display_order
            if categories is not None:
                agent_type.categories = categories
            if icon_path is not None:
                agent_type.icon_path = icon_path
            if route_path is not None:
                agent_type.route_path = route_path
            if suggested_prompts is not None:
                agent_type.suggested_prompts = suggested_prompts

            agent_type.updated_by = updated_by
            agent_type.updated_at = datetime.utcnow()  # noqa: DTZ003

            self.session.commit()
            return agent_type
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def delete(
        self,
        agent_name: str,
        deleted_by: str,
        hard_delete: bool = False,
    ) -> tuple[bool, dict]:
        """
        Delete an agent type definition.

        Args:
            agent_name: Agent to delete
            deleted_by: Username of the deleter
            hard_delete: If True, permanently delete the agent AND all related
                        configurations atomically. If False, soft delete (mark inactive).

        Returns:
            Tuple of (success: bool, related_counts: dict)
            - For soft delete: (True, {}) on success, (False, {}) if not found
            - For hard delete: (True, related_counts) on success, (False, {}) if not found
        """
        try:
            agent_type = self.get_by_agent_name(agent_name)
            if not agent_type:
                return (False, {})

            if hard_delete:
                # Delete all related configurations first (same transaction)
                related_counts = self.delete_related_configurations(agent_name)
                # Then delete the agent type itself
                self.session.delete(agent_type)
                self.session.commit()
                return (True, related_counts)
            else:
                agent_type.is_active = False
                agent_type.updated_by = deleted_by
                agent_type.updated_at = datetime.utcnow()  # noqa: DTZ003
                self.session.commit()
                return (True, {})
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def exists(self, agent_name: str) -> bool:
        """Check if an agent type definition exists."""
        try:
            return (
                self.session.query(AgentTypeDefinition)
                .filter(AgentTypeDefinition.agent_name == agent_name)
                .first()
            ) is not None
        except SQLAlchemyError:
            return False

    def reactivate(
        self, agent_name: str, reactivated_by: str
    ) -> AgentTypeDefinition | None:
        """
        Reactivate a soft-deleted agent type.

        Args:
            agent_name: Agent to reactivate
            reactivated_by: Username of the user reactivating

        Returns:
            Reactivated AgentTypeDefinition or None if not found
        """
        try:
            agent_type = (
                self.session.query(AgentTypeDefinition)
                .filter(AgentTypeDefinition.agent_name == agent_name)
                .first()
            )
            if not agent_type:
                return None

            agent_type.is_active = True
            agent_type.updated_by = reactivated_by
            agent_type.updated_at = datetime.utcnow()  # noqa: DTZ003

            self.session.commit()
            return agent_type
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def get_active_agent_names(self) -> list[str]:
        """Get list of all active agent names."""
        try:
            results = (
                self.session.query(AgentTypeDefinition.agent_name)
                .filter(AgentTypeDefinition.is_active == True)  # noqa: E712
                .order_by(
                    AgentTypeDefinition.display_order,
                    AgentTypeDefinition.agent_name
                )
                .all()
            )
            return [r[0] for r in results]
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def delete_related_configurations(self, agent_name: str) -> dict:
        """
        Delete all related configurations for an agent.

        This handles both:
        - Exact agent_name matches (for non-user-specific agents)
        - Pattern matches like {agent_name}_{username} (for user-specific agents)

        Args:
            agent_name: The agent name to clean up

        Returns:
            Dictionary with counts of deleted records per table
        """
        deleted_counts = {
            "system_prompt_overrides": 0,
            "agent_mcp_configurations": 0,
            "agent_model_configurations": 0,
            "agent_temperature_configurations": 0,
            "agent_extended_thinking_configurations": 0,
            "user_skill_selections": 0,
            "agent_welcome_configs": 0,
            "agent_sample_prompts": 0,
            "agent_quick_actions": 0,
        }

        try:
            # Delete system prompt overrides (exact match + user-specific pattern)
            deleted_counts["system_prompt_overrides"] = (
                self.session.query(SystemPromptOverride)
                .filter(
                    (SystemPromptOverride.agent_name == agent_name) |
                    (SystemPromptOverride.agent_name.like(f"{agent_name}_%"))
                )
                .delete(synchronize_session=False)
            )

            # Delete MCP configurations
            deleted_counts["agent_mcp_configurations"] = (
                self.session.query(AgentMCPConfiguration)
                .filter(
                    (AgentMCPConfiguration.agent_name == agent_name) |
                    (AgentMCPConfiguration.agent_name.like(f"{agent_name}_%"))
                )
                .delete(synchronize_session=False)
            )

            # Delete model configurations
            deleted_counts["agent_model_configurations"] = (
                self.session.query(AgentModelConfiguration)
                .filter(
                    (AgentModelConfiguration.agent_name == agent_name) |
                    (AgentModelConfiguration.agent_name.like(f"{agent_name}_%"))
                )
                .delete(synchronize_session=False)
            )

            # Delete temperature configurations
            deleted_counts["agent_temperature_configurations"] = (
                self.session.query(AgentTemperatureConfiguration)
                .filter(
                    (AgentTemperatureConfiguration.agent_name == agent_name) |
                    (AgentTemperatureConfiguration.agent_name.like(f"{agent_name}_%"))
                )
                .delete(synchronize_session=False)
            )

            # Delete extended thinking configurations
            deleted_counts["agent_extended_thinking_configurations"] = (
                self.session.query(AgentExtendedThinkingConfiguration)
                .filter(
                    (AgentExtendedThinkingConfiguration.agent_name == agent_name) |
                    (AgentExtendedThinkingConfiguration.agent_name.like(f"{agent_name}_%"))
                )
                .delete(synchronize_session=False)
            )

            # Delete user skill selections
            deleted_counts["user_skill_selections"] = (
                self.session.query(UserSkillSelection)
                .filter(UserSkillSelection.agent_name == agent_name)
                .delete(synchronize_session=False)
            )

            # Delete welcome configs (Phase 4)
            deleted_counts["agent_welcome_configs"] = (
                self.session.query(AgentWelcomeConfig)
                .filter(AgentWelcomeConfig.agent_name == agent_name)
                .delete(synchronize_session=False)
            )

            # Delete sample prompts (Phase 4)
            deleted_counts["agent_sample_prompts"] = (
                self.session.query(AgentSamplePrompt)
                .filter(AgentSamplePrompt.agent_name == agent_name)
                .delete(synchronize_session=False)
            )

            # Delete quick actions (Phase 4)
            deleted_counts["agent_quick_actions"] = (
                self.session.query(AgentQuickAction)
                .filter(AgentQuickAction.agent_name == agent_name)
                .delete(synchronize_session=False)
            )

            # Note: We don't commit here - the caller should handle the transaction
            return deleted_counts
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def get_welcome_config(self, agent_name: str) -> AgentWelcomeConfig | None:
        """Get welcome configuration for an agent."""
        try:
            return (
                self.session.query(AgentWelcomeConfig)
                .filter(AgentWelcomeConfig.agent_name == agent_name)
                .first()
            )
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def update_welcome_config(
        self,
        agent_name: str,
        long_description: str | None = None,
        layout_variant: str | None = None,
        sample_prompts_title: str | None = None,
        custom_section_description: str | None = None,
        custom_section_button_label: str | None = None,
    ) -> AgentWelcomeConfig | None:
        """Update or create welcome configuration for an agent."""
        try:
            config = self.get_welcome_config(agent_name)
            if not config:
                config = AgentWelcomeConfig(agent_name=agent_name)
                self.session.add(config)

            if long_description is not None:
                config.long_description = long_description
            if layout_variant is not None:
                config.layout_variant = layout_variant
            if sample_prompts_title is not None:
                config.sample_prompts_title = sample_prompts_title
            if custom_section_description is not None:
                config.custom_section_description = custom_section_description
            if custom_section_button_label is not None:
                config.custom_section_button_label = custom_section_button_label

            config.updated_at = datetime.utcnow()  # noqa: DTZ003
            self.session.commit()
            return config
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def get_sample_prompts(self, agent_name: str) -> list[AgentSamplePrompt]:
        """Get sample prompts for an agent, ordered by display_order."""
        try:
            return (
                self.session.query(AgentSamplePrompt)
                .filter(AgentSamplePrompt.agent_name == agent_name)
                .order_by(AgentSamplePrompt.display_order)
                .all()
            )
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def get_quick_actions(self, agent_name: str) -> list[AgentQuickAction]:
        """Get quick actions for an agent, ordered by display_order."""
        try:
            return (
                self.session.query(AgentQuickAction)
                .filter(AgentQuickAction.agent_name == agent_name)
                .order_by(AgentQuickAction.display_order)
                .all()
            )
        except SQLAlchemyError:
            self.session.rollback()
            raise

    # ==================== Sample Prompt CRUD ====================

    def create_sample_prompt(
        self,
        agent_name: str,
        icon: str,
        text: str,
        description: str,
        display_order: int = 0,
        icon_image: str | None = None,
    ) -> AgentSamplePrompt:
        """Create a new sample prompt for an agent."""
        prompt = AgentSamplePrompt(
            agent_name=agent_name,
            icon=icon,
            text=text,
            description=description,
            display_order=display_order,
            icon_image=icon_image,
        )
        try:
            self.session.add(prompt)
            self.session.commit()
            return prompt
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def update_sample_prompt(
        self,
        prompt_id: int,
        icon: str | None = None,
        text: str | None = None,
        description: str | None = None,
        display_order: int | None = None,
        icon_image: str | None = None,
    ) -> AgentSamplePrompt | None:
        """Update an existing sample prompt."""
        try:
            prompt = self.session.query(AgentSamplePrompt).get(prompt_id)
            if not prompt:
                return None
            if icon is not None:
                prompt.icon = icon
            if text is not None:
                prompt.text = text
            if description is not None:
                prompt.description = description
            if display_order is not None:
                prompt.display_order = display_order
            if icon_image is not None:
                prompt.icon_image = icon_image
            self.session.commit()
            return prompt
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def delete_sample_prompt(self, prompt_id: int) -> bool:
        """Delete a sample prompt by ID."""
        try:
            prompt = self.session.query(AgentSamplePrompt).get(prompt_id)
            if not prompt:
                return False
            self.session.delete(prompt)
            self.session.commit()
            return True
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def replace_sample_prompts(
        self, agent_name: str, prompts: list[dict]
    ) -> list[AgentSamplePrompt]:
        """Replace all sample prompts for an agent (delete + bulk create)."""
        try:
            self.session.query(AgentSamplePrompt).filter(
                AgentSamplePrompt.agent_name == agent_name
            ).delete(synchronize_session=False)

            new_prompts = []
            for i, p in enumerate(prompts):
                prompt = AgentSamplePrompt(
                    agent_name=agent_name,
                    icon=p["icon"],
                    text=p["text"],
                    description=p["description"],
                    display_order=p.get("display_order", i),
                    icon_image=p.get("icon_image"),
                )
                self.session.add(prompt)
                new_prompts.append(prompt)

            self.session.commit()
            return new_prompts
        except SQLAlchemyError:
            self.session.rollback()
            raise

    # ==================== Quick Action CRUD ====================

    def create_quick_action(
        self,
        agent_name: str,
        label: str,
        action: str,
        icon: str | None = None,
        icon_image: str | None = None,
        action_type: str = "prefill",
        display_order: int = 0,
    ) -> AgentQuickAction:
        """Create a new quick action for an agent."""
        qa = AgentQuickAction(
            agent_name=agent_name,
            icon=icon,
            icon_image=icon_image,
            label=label,
            action=action,
            action_type=action_type,
            display_order=display_order,
        )
        try:
            self.session.add(qa)
            self.session.commit()
            return qa
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def update_quick_action(
        self,
        action_id: int,
        icon: str | None = None,
        icon_image: str | None = None,
        label: str | None = None,
        action: str | None = None,
        action_type: str | None = None,
        display_order: int | None = None,
    ) -> AgentQuickAction | None:
        """Update an existing quick action."""
        try:
            qa = self.session.query(AgentQuickAction).get(action_id)
            if not qa:
                return None
            if icon is not None:
                qa.icon = icon
            if icon_image is not None:
                qa.icon_image = icon_image
            if label is not None:
                qa.label = label
            if action is not None:
                qa.action = action
            if action_type is not None:
                qa.action_type = action_type
            if display_order is not None:
                qa.display_order = display_order
            self.session.commit()
            return qa
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def delete_quick_action(self, action_id: int) -> bool:
        """Delete a quick action by ID."""
        try:
            qa = self.session.query(AgentQuickAction).get(action_id)
            if not qa:
                return False
            self.session.delete(qa)
            self.session.commit()
            return True
        except SQLAlchemyError:
            self.session.rollback()
            raise

    def replace_quick_actions(
        self, agent_name: str, actions: list[dict]
    ) -> list[AgentQuickAction]:
        """Replace all quick actions for an agent (delete + bulk create)."""
        try:
            self.session.query(AgentQuickAction).filter(
                AgentQuickAction.agent_name == agent_name
            ).delete(synchronize_session=False)

            new_actions = []
            for i, a in enumerate(actions):
                qa = AgentQuickAction(
                    agent_name=agent_name,
                    icon=a.get("icon"),
                    icon_image=a.get("icon_image"),
                    label=a["label"],
                    action=a["action"],
                    action_type=a.get("action_type", "prefill"),
                    display_order=a.get("display_order", i),
                )
                self.session.add(qa)
                new_actions.append(qa)

            self.session.commit()
            return new_actions
        except SQLAlchemyError:
            self.session.rollback()
            raise

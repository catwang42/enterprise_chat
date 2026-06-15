"""Unit tests for agent type definitions repository and routes."""

from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest
from fastapi import status
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.server import app
from app.storage.agent_type_repository import AgentTypeDefinitionRepository
from app.storage.models import (
    AgentQuickAction,
    AgentSamplePrompt,
    AgentTypeDefinition,
    AgentWelcomeConfig,
)


# ==================== Shared Fixtures ====================


def _make_agent_type_mock(**overrides):
    """Create a sample AgentTypeDefinition mock with sensible defaults."""
    agent = MagicMock(spec=AgentTypeDefinition)
    defaults = {
        "id": 1,
        "agent_name": "test_agent",
        "app_name": "Test Agent",
        "feature_editable": True,
        "feature_user_specific": False,
        "feature_model_selection_open": False,
        "feature_hidden": False,
        "feature_restricted": False,
        "security_redact_conversation_message": False,
        "hardcoded_admins": [],
        "user_only_roles": [],
        "tile_admin_roles": [],
        "home_description": "Test home description",
        "agent_description": "Test agent description",
        "display_order": 0,
        "is_active": True,
        "icon_path": "/images/test_icon.png",
        "route_path": "/test-agent",
        "categories": ["all"],
        "suggested_prompts": ["Test prompt 1", "Test prompt 2"],
        "created_by": "test_user",
        "created_at": datetime(2024, 1, 1, 12, 0, 0),
        "updated_by": "test_user",
        "updated_at": datetime(2024, 1, 1, 12, 0, 0),
    }
    defaults.update(overrides)
    for k, v in defaults.items():
        setattr(agent, k, v)
    return agent


def _make_welcome_config_mock(**overrides):
    """Create a sample AgentWelcomeConfig mock."""
    config = MagicMock(spec=AgentWelcomeConfig)
    defaults = {
        "agent_name": "test_agent",
        "long_description": "A detailed welcome description.",
        "layout_variant": "grid",
        "sample_prompts_title": "Try these prompts:",
        "custom_section_description": None,
        "custom_section_button_label": None,
    }
    defaults.update(overrides)
    for k, v in defaults.items():
        setattr(config, k, v)
    return config


def _make_sample_prompt_mock(prompt_id=1, agent_name="test_agent", icon="📊",
                             text="Test prompt", description="Desc", display_order=1,
                             icon_image=None):
    prompt = MagicMock(spec=AgentSamplePrompt)
    prompt.id = prompt_id
    prompt.agent_name = agent_name
    prompt.icon = icon
    prompt.text = text
    prompt.description = description
    prompt.icon_image = icon_image
    prompt.display_order = display_order
    return prompt


def _make_quick_action_mock(action_id=1, agent_name="test_agent", icon="💡",
                            icon_image=None, label="Test Action", action="Do something",
                            action_type="prefill", display_order=1):
    qa = MagicMock(spec=AgentQuickAction)
    qa.id = action_id
    qa.agent_name = agent_name
    qa.icon = icon
    qa.icon_image = icon_image
    qa.label = label
    qa.action = action
    qa.action_type = action_type
    qa.display_order = display_order
    return qa


# ==================== Repository Tests ====================

class TestAgentTypeDefinitionRepository:
    """Test suite for AgentTypeDefinitionRepository."""

    @pytest.fixture
    def mock_session(self):
        """Create a mock database session."""
        return MagicMock()

    @pytest.fixture
    def repository(self, mock_session):
        """Create repository instance with mock session."""
        return AgentTypeDefinitionRepository(mock_session)

    @pytest.fixture
    def sample_agent_type(self):
        return _make_agent_type_mock()

    def test_get_by_agent_name_found(self, repository, mock_session, sample_agent_type):
        """Test getting an agent type by name when it exists."""
        mock_session.query.return_value.filter.return_value.first.return_value = (
            sample_agent_type
        )

        result = repository.get_by_agent_name("test_agent")

        assert result == sample_agent_type
        mock_session.query.assert_called_once()

    def test_get_by_agent_name_not_found(self, repository, mock_session):
        """Test getting an agent type by name when it doesn't exist."""
        mock_session.query.return_value.filter.return_value.first.return_value = None

        result = repository.get_by_agent_name("nonexistent_agent")

        assert result is None

    def test_get_by_agent_name_db_error(self, repository, mock_session):
        """Test handling database error in get_by_agent_name."""
        mock_session.query.side_effect = SQLAlchemyError("DB error")

        with pytest.raises(SQLAlchemyError):
            repository.get_by_agent_name("test_agent")

        mock_session.rollback.assert_called_once()

    def test_get_all_active_only(self, repository, mock_session, sample_agent_type):
        """Test getting all active agent types."""
        mock_query = MagicMock()
        mock_session.query.return_value = mock_query
        mock_query.filter.return_value = mock_query
        mock_query.order_by.return_value = mock_query
        mock_query.all.return_value = [sample_agent_type]

        result = repository.get_all(include_inactive=False)

        assert len(result) == 1
        assert result[0] == sample_agent_type
        mock_query.filter.assert_called_once()

    def test_get_all_include_inactive(self, repository, mock_session, sample_agent_type):
        """Test getting all agent types including inactive."""
        mock_query = MagicMock()
        mock_session.query.return_value = mock_query
        mock_query.order_by.return_value = mock_query
        mock_query.all.return_value = [sample_agent_type]

        result = repository.get_all(include_inactive=True)

        assert len(result) == 1
        mock_query.filter.assert_not_called()

    def test_create_success(self, repository, mock_session):
        """Test successfully creating an agent type."""
        result = repository.create(
            agent_name="new_agent",
            app_name="New Agent",
            created_by="test_user",
            feature_editable=True,
            feature_hidden=False,
        )

        mock_session.add.assert_called_once()
        mock_session.commit.assert_called_once()
        assert result is not None

    def test_create_with_all_fields(self, repository, mock_session):
        """Test creating an agent type with all fields including icon_path, route_path, suggested_prompts."""
        result = repository.create(
            agent_name="new_agent",
            app_name="New Agent",
            created_by="test_user",
            home_description="Home desc",
            agent_description="Agent desc",
            icon_path="/images/new_icon.png",
            route_path="/new-agent",
            suggested_prompts=["Prompt 1", "Prompt 2"],
            categories=["all", "analytics"],
        )

        mock_session.add.assert_called_once()
        mock_session.commit.assert_called_once()

        created = mock_session.add.call_args[0][0]
        assert created.icon_path == "/images/new_icon.png"
        assert created.route_path == "/new-agent"
        assert created.suggested_prompts == ["Prompt 1", "Prompt 2"]
        assert created.home_description == "Home desc"
        assert created.agent_description == "Agent desc"
        assert created.categories == ["all", "analytics"]

    def test_create_duplicate_raises_error(self, repository, mock_session):
        """Test creating duplicate agent raises ValueError."""
        mock_session.add.side_effect = IntegrityError(
            "duplicate", {}, Exception()
        )

        with pytest.raises(ValueError, match="already exists"):
            repository.create(
                agent_name="existing_agent",
                app_name="Existing Agent",
                created_by="test_user",
            )

        mock_session.rollback.assert_called_once()

    def test_update_success(self, repository, mock_session, sample_agent_type):
        """Test successfully updating an agent type."""
        mock_session.query.return_value.filter.return_value.first.return_value = (
            sample_agent_type
        )

        result = repository.update(
            agent_name="test_agent",
            updated_by="admin_user",
            app_name="Updated Agent Name",
        )

        assert result == sample_agent_type
        assert sample_agent_type.app_name == "Updated Agent Name"
        assert sample_agent_type.updated_by == "admin_user"
        mock_session.commit.assert_called_once()

    def test_update_with_frontend_fields(self, repository, mock_session, sample_agent_type):
        """Test updating icon_path, route_path, suggested_prompts."""
        mock_session.query.return_value.filter.return_value.first.return_value = (
            sample_agent_type
        )

        result = repository.update(
            agent_name="test_agent",
            updated_by="admin_user",
            icon_path="/images/updated_icon.png",
            route_path="/updated-agent",
            suggested_prompts=["New prompt"],
        )

        assert result == sample_agent_type
        assert sample_agent_type.icon_path == "/images/updated_icon.png"
        assert sample_agent_type.route_path == "/updated-agent"
        assert sample_agent_type.suggested_prompts == ["New prompt"]
        mock_session.commit.assert_called_once()

    def test_update_not_found(self, repository, mock_session):
        """Test updating non-existent agent returns None."""
        mock_session.query.return_value.filter.return_value.first.return_value = None

        result = repository.update(
            agent_name="nonexistent_agent",
            updated_by="admin_user",
            app_name="New Name",
        )

        assert result is None
        mock_session.commit.assert_not_called()

    def test_delete_soft_delete(self, repository, mock_session, sample_agent_type):
        """Test soft deleting an agent type."""
        mock_session.query.return_value.filter.return_value.first.return_value = (
            sample_agent_type
        )

        result, related_counts = repository.delete(
            agent_name="test_agent",
            deleted_by="admin_user",
            hard_delete=False,
        )

        assert result is True
        assert related_counts == {}
        assert sample_agent_type.is_active is False
        mock_session.delete.assert_not_called()
        mock_session.commit.assert_called_once()

    def test_delete_hard_delete(self, repository, mock_session, sample_agent_type):
        """Test hard deleting an agent type with cleanup."""
        mock_session.query.return_value.filter.return_value.first.return_value = (
            sample_agent_type
        )
        # Mock delete_related_configurations to return empty counts
        mock_session.query.return_value.filter.return_value.delete.return_value = 0

        result, related_counts = repository.delete(
            agent_name="test_agent",
            deleted_by="admin_user",
            hard_delete=True,
        )

        # Hard delete returns tuple (bool, dict)
        assert result is True
        assert isinstance(related_counts, dict)
        mock_session.delete.assert_called_once_with(sample_agent_type)
        mock_session.commit.assert_called_once()

    def test_delete_not_found(self, repository, mock_session):
        """Test deleting non-existent agent returns False."""
        mock_session.query.return_value.filter.return_value.first.return_value = None

        result, related_counts = repository.delete(
            agent_name="nonexistent_agent",
            deleted_by="admin_user",
        )

        assert result is False
        assert related_counts == {}
        mock_session.commit.assert_not_called()

    def test_exists_true(self, repository, mock_session, sample_agent_type):
        """Test exists returns True when agent exists."""
        mock_session.query.return_value.filter.return_value.first.return_value = (
            sample_agent_type
        )

        result = repository.exists("test_agent")

        assert result is True

    def test_exists_false(self, repository, mock_session):
        """Test exists returns False when agent doesn't exist."""
        mock_session.query.return_value.filter.return_value.first.return_value = None

        result = repository.exists("nonexistent_agent")

        assert result is False

    def test_reactivate_success(self, repository, mock_session, sample_agent_type):
        """Test reactivating a soft-deleted agent."""
        sample_agent_type.is_active = False
        mock_session.query.return_value.filter.return_value.first.return_value = (
            sample_agent_type
        )

        result = repository.reactivate("test_agent", reactivated_by="admin_user")

        assert result == sample_agent_type
        assert sample_agent_type.is_active is True
        assert sample_agent_type.updated_by == "admin_user"
        mock_session.commit.assert_called_once()

    def test_delete_related_configurations_success(self, repository, mock_session):
        """Test deleting all related configurations for an agent."""
        # Setup mock query chains for each table
        def mock_query_chain():
            mock_q = MagicMock()
            mock_q.filter.return_value = mock_q
            mock_q.delete.return_value = 1  # Return 1 deleted record
            return mock_q

        mock_session.query.side_effect = [
            mock_query_chain(),  # SystemPromptOverride
            mock_query_chain(),  # AgentMCPConfiguration
            mock_query_chain(),  # AgentModelConfiguration
            mock_query_chain(),  # AgentTemperatureConfiguration
            mock_query_chain(),  # AgentExtendedThinkingConfiguration
            mock_query_chain(),  # UserSkillSelection
            mock_query_chain(),  # AgentWelcomeConfig (Phase 4)
            mock_query_chain(),  # AgentSamplePrompt (Phase 4)
            mock_query_chain(),  # AgentQuickAction (Phase 4)
        ]

        result = repository.delete_related_configurations("test_agent")

        assert result["system_prompt_overrides"] == 1
        assert result["agent_mcp_configurations"] == 1
        assert result["agent_model_configurations"] == 1
        assert result["agent_temperature_configurations"] == 1
        assert result["agent_extended_thinking_configurations"] == 1
        assert result["user_skill_selections"] == 1
        assert result["agent_welcome_configs"] == 1
        assert result["agent_sample_prompts"] == 1
        assert result["agent_quick_actions"] == 1
        assert sum(result.values()) == 9

    def test_delete_related_configurations_no_records(self, repository, mock_session):
        """Test deleting related configurations when no records exist."""
        # Setup mock query chains returning 0 deleted
        def mock_query_chain():
            mock_q = MagicMock()
            mock_q.filter.return_value = mock_q
            mock_q.delete.return_value = 0  # Return 0 deleted records
            return mock_q

        mock_session.query.side_effect = [
            mock_query_chain() for _ in range(9)  # 9 tables now
        ]

        result = repository.delete_related_configurations("nonexistent_agent")

        assert sum(result.values()) == 0

    def test_delete_related_configurations_db_error(self, repository, mock_session):
        """Test handling database error in delete_related_configurations."""
        mock_session.query.side_effect = SQLAlchemyError("DB error")

        with pytest.raises(SQLAlchemyError):
            repository.delete_related_configurations("test_agent")

        mock_session.rollback.assert_called_once()


# ==================== API Route Tests ====================

class TestAgentTypesRoutes:
    """Test suite for agent types API routes."""

    @pytest.fixture
    def client(self):
        """Create test client."""
        return TestClient(app)

    @pytest.fixture
    def mock_user_info(self):
        """Mock user info for authenticated user."""
        return ("test_user", ["test_group"])

    @pytest.fixture
    def mock_superadmin_info(self):
        """Mock user info for superadmin user."""
        return ("admin_user", ["ti-plf-analytics-portal-superadmin"])

    @pytest.fixture
    def sample_agent_type_db(self):
        return _make_agent_type_mock()

    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    def test_list_agent_types_success(
        self,
        mock_repo_class,
        mock_get_user_info,
        client,
        mock_user_info,
        sample_agent_type_db,
    ):
        """Test listing agent types successfully."""
        mock_get_user_info.return_value = mock_user_info
        mock_repo = MagicMock()
        mock_repo.get_all.return_value = [sample_agent_type_db]
        mock_repo_class.return_value = mock_repo

        response = client.get("/api/agent-types")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert "agent_types" in data
        assert "total" in data
        assert data["total"] == 1
        assert data["agent_types"][0]["agent_name"] == "test_agent"

    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    @patch("app.routes.agent_types.SystemPromptOverrideRepository")
    @patch("app.routes.agent_types.AgentMCPRepository")
    def test_get_agent_type_success(
        self,
        mock_mcp_repo_class,
        mock_prompt_repo_class,
        mock_repo_class,
        mock_get_user_info,
        client,
        mock_user_info,
        sample_agent_type_db,
    ):
        """Test getting a single agent type successfully."""
        mock_get_user_info.return_value = mock_user_info

        mock_repo = MagicMock()
        mock_repo.get_by_agent_name.return_value = sample_agent_type_db
        mock_repo.get_welcome_config.return_value = None
        mock_repo.get_sample_prompts.return_value = []
        mock_repo.get_quick_actions.return_value = []
        mock_repo_class.return_value = mock_repo

        mock_prompt_repo = MagicMock()
        mock_prompt_repo.get_override.return_value = None
        mock_prompt_repo_class.return_value = mock_prompt_repo

        mock_mcp_repo = MagicMock()
        mock_mcp_repo.get_complete_configuration_for_agent.return_value = None
        mock_mcp_repo_class.return_value = mock_mcp_repo

        response = client.get("/api/agent-types/test_agent")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["agent_name"] == "test_agent"
        assert data["app_name"] == "Test Agent"
        assert data["home_description"] == "Test home description"
        assert data["agent_description"] == "Test agent description"
        assert data["icon_path"] == "/images/test_icon.png"
        assert data["route_path"] == "/test-agent"
        assert data["categories"] == ["all"]
        assert data["suggested_prompts"] == ["Test prompt 1", "Test prompt 2"]

    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    @patch("app.routes.agent_types.SystemPromptOverrideRepository")
    @patch("app.routes.agent_types.AgentMCPRepository")
    def test_get_agent_type_with_welcome_config(
        self,
        mock_mcp_repo_class,
        mock_prompt_repo_class,
        mock_repo_class,
        mock_get_user_info,
        client,
        mock_user_info,
        sample_agent_type_db,
    ):
        """Test getting an agent type with welcome config, sample prompts, and quick actions."""
        mock_get_user_info.return_value = mock_user_info

        welcome_config = _make_welcome_config_mock()
        sample_prompt = _make_sample_prompt_mock()
        quick_action = _make_quick_action_mock()

        mock_repo = MagicMock()
        mock_repo.get_by_agent_name.return_value = sample_agent_type_db
        mock_repo.get_welcome_config.return_value = welcome_config
        mock_repo.get_sample_prompts.return_value = [sample_prompt]
        mock_repo.get_quick_actions.return_value = [quick_action]
        mock_repo_class.return_value = mock_repo

        mock_prompt_repo = MagicMock()
        mock_prompt_repo.get_override.return_value = None
        mock_prompt_repo_class.return_value = mock_prompt_repo

        mock_mcp_repo = MagicMock()
        mock_mcp_repo.get_complete_configuration_for_agent.return_value = None
        mock_mcp_repo_class.return_value = mock_mcp_repo

        response = client.get("/api/agent-types/test_agent")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        wc = data["welcome_config"]
        assert wc is not None
        assert wc["long_description"] == "A detailed welcome description."
        assert wc["layout_variant"] == "grid"
        assert wc["sample_prompts_title"] == "Try these prompts:"
        assert len(wc["sample_prompts"]) == 1
        assert wc["sample_prompts"][0]["text"] == "Test prompt"
        assert len(wc["quick_actions"]) == 1
        assert wc["quick_actions"][0]["label"] == "Test Action"

    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    def test_get_agent_type_not_found(
        self,
        mock_repo_class,
        mock_get_user_info,
        client,
        mock_user_info,
    ):
        """Test getting a non-existent agent type returns 404."""
        mock_get_user_info.return_value = mock_user_info
        mock_repo = MagicMock()
        mock_repo.get_by_agent_name.return_value = None
        mock_repo_class.return_value = mock_repo

        response = client.get("/api/agent-types/nonexistent_agent")

        assert response.status_code == status.HTTP_404_NOT_FOUND

    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    def test_create_agent_type_requires_superadmin(
        self,
        mock_repo_class,
        mock_get_user_info,
        client,
        mock_user_info,
    ):
        """Test creating agent type requires superadmin access."""
        mock_get_user_info.return_value = mock_user_info  # Not a superadmin

        response = client.post(
            "/api/agent-types",
            json={
                "agent_name": "new_agent",
                "app_name": "New Agent",
            },
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN

    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    def test_create_agent_type_success(
        self,
        mock_repo_class,
        mock_get_user_info,
        client,
        mock_superadmin_info,
        sample_agent_type_db,
    ):
        """Test creating agent type successfully as superadmin."""
        mock_get_user_info.return_value = mock_superadmin_info
        mock_repo = MagicMock()
        mock_repo.exists.return_value = False
        mock_repo.create.return_value = sample_agent_type_db
        mock_repo_class.return_value = mock_repo

        response = client.post(
            "/api/agent-types",
            json={
                "agent_name": "new_agent",
                "app_name": "New Agent",
                "features": {
                    "editable": True,
                    "user_specific": False,
                    "model_selection_open": False,
                    "hidden": False,
                    "restricted": False,
                },
            },
        )

        assert response.status_code == status.HTTP_201_CREATED
        mock_repo.create.assert_called_once()

    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    def test_create_agent_type_with_all_fields(
        self,
        mock_repo_class,
        mock_get_user_info,
        client,
        mock_superadmin_info,
        sample_agent_type_db,
    ):
        """Test creating agent type with icon_path, route_path, suggested_prompts, welcome_config, sample_prompts, quick_actions."""
        mock_get_user_info.return_value = mock_superadmin_info
        mock_repo = MagicMock()
        mock_repo.exists.return_value = False
        mock_repo.create.return_value = sample_agent_type_db
        mock_repo.update_welcome_config.return_value = _make_welcome_config_mock()
        mock_repo.replace_sample_prompts.return_value = [_make_sample_prompt_mock()]
        mock_repo.replace_quick_actions.return_value = [_make_quick_action_mock()]
        mock_repo_class.return_value = mock_repo

        response = client.post(
            "/api/agent-types",
            json={
                "agent_name": "new_agent",
                "app_name": "New Agent",
                "icon_path": "/images/new_icon.png",
                "route_path": "/new-agent",
                "suggested_prompts": ["Prompt 1"],
                "home_description": "Home desc",
                "agent_description": "Agent desc",
                "welcome_config": {
                    "long_description": "A detailed welcome description.",
                    "layout_variant": "grid",
                    "sample_prompts_title": "Try these prompts:",
                },
                "sample_prompts": [
                    {"icon": "📊", "text": "Test prompt", "description": "Desc", "display_order": 1},
                ],
                "quick_actions": [
                    {"icon": "💡", "label": "Test Action", "action": "Do something", "action_type": "prefill", "display_order": 1},
                ],
            },
        )

        assert response.status_code == status.HTTP_201_CREATED
        data = response.json()

        # Verify create was called with frontend fields
        create_kwargs = mock_repo.create.call_args
        assert create_kwargs.kwargs["icon_path"] == "/images/new_icon.png"
        assert create_kwargs.kwargs["route_path"] == "/new-agent"
        assert create_kwargs.kwargs["suggested_prompts"] == ["Prompt 1"]

        # Verify welcome config was created
        mock_repo.update_welcome_config.assert_called_once()
        wc_kwargs = mock_repo.update_welcome_config.call_args.kwargs
        assert wc_kwargs["long_description"] == "A detailed welcome description."
        assert wc_kwargs["layout_variant"] == "grid"

        # Verify sample prompts were created
        mock_repo.replace_sample_prompts.assert_called_once()

        # Verify quick actions were created
        mock_repo.replace_quick_actions.assert_called_once()

        # Verify welcome config in response
        assert data["welcome_config"] is not None
        assert data["welcome_config"]["long_description"] == "A detailed welcome description."

    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    def test_create_agent_type_without_optional_fields(
        self,
        mock_repo_class,
        mock_get_user_info,
        client,
        mock_superadmin_info,
        sample_agent_type_db,
    ):
        """Test creating agent type without welcome_config, sample_prompts, or quick_actions."""
        mock_get_user_info.return_value = mock_superadmin_info
        mock_repo = MagicMock()
        mock_repo.exists.return_value = False
        mock_repo.create.return_value = sample_agent_type_db
        mock_repo_class.return_value = mock_repo

        response = client.post(
            "/api/agent-types",
            json={
                "agent_name": "minimal_agent",
                "app_name": "Minimal Agent",
            },
        )

        assert response.status_code == status.HTTP_201_CREATED
        # Verify optional fields were NOT called
        mock_repo.update_welcome_config.assert_not_called()
        mock_repo.replace_sample_prompts.assert_not_called()
        mock_repo.replace_quick_actions.assert_not_called()

    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    def test_create_agent_type_duplicate(
        self,
        mock_repo_class,
        mock_get_user_info,
        client,
        mock_superadmin_info,
    ):
        """Test creating duplicate agent type returns 409."""
        mock_get_user_info.return_value = mock_superadmin_info
        mock_repo = MagicMock()
        mock_repo.exists.return_value = True
        mock_repo_class.return_value = mock_repo

        response = client.post(
            "/api/agent-types",
            json={
                "agent_name": "existing_agent",
                "app_name": "Existing Agent",
            },
        )

        assert response.status_code == status.HTTP_409_CONFLICT

    @patch("app.routes.agent_types.get_current_user_info")
    def test_create_agent_type_invalid_name(
        self,
        mock_get_user_info,
        client,
        mock_superadmin_info,
    ):
        """Test creating agent with invalid name returns 422."""
        mock_get_user_info.return_value = mock_superadmin_info

        response = client.post(
            "/api/agent-types",
            json={
                "agent_name": "Invalid-Name!",  # Invalid pattern
                "app_name": "Test Agent",
            },
        )

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    def test_update_agent_type_requires_superadmin(
        self,
        mock_repo_class,
        mock_get_user_info,
        client,
        mock_user_info,
    ):
        """Test updating agent type requires superadmin access."""
        mock_get_user_info.return_value = mock_user_info  # Not a superadmin

        response = client.put(
            "/api/agent-types/test_agent",
            json={"app_name": "Updated Name"},
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN

    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    @patch("app.routes.agent_types.SystemPromptOverrideRepository")
    @patch("app.routes.agent_types.AgentMCPRepository")
    def test_update_agent_type_success(
        self,
        mock_mcp_repo_class,
        mock_prompt_repo_class,
        mock_repo_class,
        mock_get_user_info,
        client,
        mock_superadmin_info,
        sample_agent_type_db,
    ):
        """Test updating agent type successfully."""
        mock_get_user_info.return_value = mock_superadmin_info

        mock_repo = MagicMock()
        mock_repo.get_by_agent_name.return_value = sample_agent_type_db
        mock_repo.update.return_value = sample_agent_type_db
        mock_repo.get_welcome_config.return_value = None
        mock_repo_class.return_value = mock_repo

        mock_prompt_repo = MagicMock()
        mock_prompt_repo.get_override.return_value = None
        mock_prompt_repo_class.return_value = mock_prompt_repo

        mock_mcp_repo = MagicMock()
        mock_mcp_repo.get_complete_configuration_for_agent.return_value = None
        mock_mcp_repo_class.return_value = mock_mcp_repo

        response = client.put(
            "/api/agent-types/test_agent",
            json={"app_name": "Updated Name"},
        )

        assert response.status_code == status.HTTP_200_OK
        mock_repo.update.assert_called_once()

    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    @patch("app.routes.agent_types.SystemPromptOverrideRepository")
    @patch("app.routes.agent_types.AgentMCPRepository")
    def test_update_agent_type_with_frontend_fields(
        self,
        mock_mcp_repo_class,
        mock_prompt_repo_class,
        mock_repo_class,
        mock_get_user_info,
        client,
        mock_superadmin_info,
        sample_agent_type_db,
    ):
        """Test updating agent type with icon_path, route_path, suggested_prompts."""
        mock_get_user_info.return_value = mock_superadmin_info

        mock_repo = MagicMock()
        mock_repo.get_by_agent_name.return_value = sample_agent_type_db
        mock_repo.update.return_value = sample_agent_type_db
        mock_repo.get_welcome_config.return_value = None
        mock_repo_class.return_value = mock_repo

        mock_prompt_repo = MagicMock()
        mock_prompt_repo.get_override.return_value = None
        mock_prompt_repo_class.return_value = mock_prompt_repo

        mock_mcp_repo = MagicMock()
        mock_mcp_repo.get_complete_configuration_for_agent.return_value = None
        mock_mcp_repo_class.return_value = mock_mcp_repo

        response = client.put(
            "/api/agent-types/test_agent",
            json={
                "icon_path": "/images/updated_icon.png",
                "route_path": "/updated-agent",
                "suggested_prompts": ["New prompt"],
            },
        )

        assert response.status_code == status.HTTP_200_OK
        update_kwargs = mock_repo.update.call_args.kwargs
        assert update_kwargs["icon_path"] == "/images/updated_icon.png"
        assert update_kwargs["route_path"] == "/updated-agent"
        assert update_kwargs["suggested_prompts"] == ["New prompt"]

    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    @patch("app.routes.agent_types.SystemPromptOverrideRepository")
    @patch("app.routes.agent_types.AgentMCPRepository")
    def test_update_agent_type_with_welcome_config(
        self,
        mock_mcp_repo_class,
        mock_prompt_repo_class,
        mock_repo_class,
        mock_get_user_info,
        client,
        mock_superadmin_info,
        sample_agent_type_db,
    ):
        """Test updating agent type with welcome_config."""
        mock_get_user_info.return_value = mock_superadmin_info

        updated_wc = _make_welcome_config_mock(long_description="Updated welcome desc")

        mock_repo = MagicMock()
        mock_repo.get_by_agent_name.return_value = sample_agent_type_db
        mock_repo.update.return_value = sample_agent_type_db
        mock_repo.update_welcome_config.return_value = updated_wc
        mock_repo_class.return_value = mock_repo

        mock_prompt_repo = MagicMock()
        mock_prompt_repo.get_override.return_value = None
        mock_prompt_repo_class.return_value = mock_prompt_repo

        mock_mcp_repo = MagicMock()
        mock_mcp_repo.get_complete_configuration_for_agent.return_value = None
        mock_mcp_repo_class.return_value = mock_mcp_repo

        response = client.put(
            "/api/agent-types/test_agent",
            json={
                "welcome_config": {
                    "long_description": "Updated welcome desc",
                },
            },
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        mock_repo.update_welcome_config.assert_called_once()
        assert data["welcome_config"] is not None
        assert data["welcome_config"]["long_description"] == "Updated welcome desc"

    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    @patch("app.routes.agent_types.SystemPromptOverrideRepository")
    @patch("app.routes.agent_types.AgentMCPRepository")
    def test_update_agent_type_returns_existing_welcome_config(
        self,
        mock_mcp_repo_class,
        mock_prompt_repo_class,
        mock_repo_class,
        mock_get_user_info,
        client,
        mock_superadmin_info,
        sample_agent_type_db,
    ):
        """Test update returns existing welcome_config when not provided in body."""
        mock_get_user_info.return_value = mock_superadmin_info

        existing_wc = _make_welcome_config_mock()

        mock_repo = MagicMock()
        mock_repo.get_by_agent_name.return_value = sample_agent_type_db
        mock_repo.update.return_value = sample_agent_type_db
        mock_repo.get_welcome_config.return_value = existing_wc
        mock_repo_class.return_value = mock_repo

        mock_prompt_repo = MagicMock()
        mock_prompt_repo.get_override.return_value = None
        mock_prompt_repo_class.return_value = mock_prompt_repo

        mock_mcp_repo = MagicMock()
        mock_mcp_repo.get_complete_configuration_for_agent.return_value = None
        mock_mcp_repo_class.return_value = mock_mcp_repo

        response = client.put(
            "/api/agent-types/test_agent",
            json={"app_name": "Updated Name"},
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        # Should return existing welcome config even though not updated
        assert data["welcome_config"] is not None
        assert data["welcome_config"]["long_description"] == "A detailed welcome description."
        mock_repo.update_welcome_config.assert_not_called()

    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    def test_update_agent_type_not_found(
        self,
        mock_repo_class,
        mock_get_user_info,
        client,
        mock_superadmin_info,
    ):
        """Test updating non-existent agent type returns 404."""
        mock_get_user_info.return_value = mock_superadmin_info
        mock_repo = MagicMock()
        mock_repo.get_by_agent_name.return_value = None
        mock_repo_class.return_value = mock_repo

        response = client.put(
            "/api/agent-types/nonexistent_agent",
            json={"app_name": "Updated Name"},
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND

    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    def test_delete_agent_type_requires_superadmin(
        self,
        mock_repo_class,
        mock_get_user_info,
        client,
        mock_user_info,
    ):
        """Test deleting agent type requires superadmin access."""
        mock_get_user_info.return_value = mock_user_info  # Not a superadmin

        response = client.delete("/api/agent-types/test_agent")

        assert response.status_code == status.HTTP_403_FORBIDDEN

    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    def test_delete_agent_type_success(
        self,
        mock_repo_class,
        mock_get_user_info,
        client,
        mock_superadmin_info,
    ):
        """Test deleting agent type successfully (soft delete)."""
        mock_get_user_info.return_value = mock_superadmin_info
        mock_repo = MagicMock()
        # Soft delete returns tuple (True, {}) on success
        mock_repo.delete.return_value = (True, {})
        mock_repo_class.return_value = mock_repo

        response = client.delete("/api/agent-types/test_agent")

        assert response.status_code == status.HTTP_204_NO_CONTENT
        mock_repo.delete.assert_called_once()

    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    def test_delete_agent_type_not_found(
        self,
        mock_repo_class,
        mock_get_user_info,
        client,
        mock_superadmin_info,
    ):
        """Test deleting non-existent agent type returns 404."""
        mock_get_user_info.return_value = mock_superadmin_info
        mock_repo = MagicMock()
        # Soft delete returns tuple (False, {}) when agent not found
        mock_repo.delete.return_value = (False, {})
        mock_repo_class.return_value = mock_repo

        response = client.delete("/api/agent-types/nonexistent_agent")

        assert response.status_code == status.HTTP_404_NOT_FOUND

    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    def test_reactivate_agent_type_success(
        self,
        mock_repo_class,
        mock_get_user_info,
        client,
        mock_superadmin_info,
        sample_agent_type_db,
    ):
        """Test reactivating agent type successfully."""
        mock_get_user_info.return_value = mock_superadmin_info
        mock_repo = MagicMock()
        mock_repo.reactivate.return_value = sample_agent_type_db
        mock_repo_class.return_value = mock_repo

        response = client.post("/api/agent-types/test_agent/reactivate")

        assert response.status_code == status.HTTP_200_OK
        mock_repo.reactivate.assert_called_once()


# ==================== Export Conversations Tests ====================


class TestExportAgentConversations:
    """Test suite for GET /{agent_name}/export-conversations endpoint."""

    @pytest.fixture
    def mock_db(self):
        return MagicMock()

    @pytest.fixture
    def client(self, mock_db):
        from app.storage.connection import get_session
        app.dependency_overrides[get_session] = lambda: mock_db
        yield TestClient(app)
        app.dependency_overrides.pop(get_session, None)

    @pytest.fixture
    def mock_superadmin_info(self):
        return ("admin_user", ["ti-plf-analytics-portal-superadmin"])

    @pytest.fixture
    def mock_tile_admin_info(self):
        return ("tile_admin_user", ["tile-admin-group"])

    @pytest.fixture
    def mock_regular_user_info(self):
        return ("regular_user", ["regular_group"])

    def _make_session_mock(self, session_id="sess-1", app="test_agent",
                           app_name="Test Agent", user_id="user1",
                           parent_session_id=None):
        from app.storage.models import ADKSession
        s = MagicMock(spec=ADKSession)
        s.id = 1
        s.session_id = session_id
        s.app = app
        s.app_name = app_name
        s.user_id = user_id
        s.conversation_title = "Test conversation"
        s.cumulative_token_count = 100
        s.summarization_count = 0
        s.current_thread_id = None
        s.parent_session_id = parent_session_id
        s.created_at = datetime(2024, 1, 1, 12, 0, 0)
        s.last_update_time = datetime(2024, 1, 1, 12, 30, 0)
        return s

    def _make_message_mock(self, msg_id=1, session_id="sess-1", user_id="user1",
                           role="user", content="Hello", timestamp=1704110400.0):
        from app.storage.models import ConversationMessage
        m = MagicMock(spec=ConversationMessage)
        m.id = msg_id
        m.session_id = session_id
        m.user_id = user_id
        m.role = role
        m.content = content
        m.timestamp = timestamp
        m.token_count = 10
        m.message_type = "user" if role == "user" else "assistant"
        m.created_at = datetime(2024, 1, 1, 12, 0, 0)
        return m

    def _extract_json_from_zip(self, response_content):
        """Extract and parse JSON from a ZIP response."""
        import io
        import json
        import zipfile

        zf = zipfile.ZipFile(io.BytesIO(response_content))
        json_files = [n for n in zf.namelist() if n.endswith(".json")]
        assert len(json_files) == 1
        return json.loads(zf.read(json_files[0]))

    @patch("app.utils.conversation_utils.try_decrypt_content")
    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    def test_export_success_superadmin(
        self, mock_repo_class, mock_get_user_info,
        mock_decrypt, client, mock_db, mock_superadmin_info,
    ):
        """Test successful export by superadmin returns a ZIP containing JSON."""
        mock_get_user_info.return_value = mock_superadmin_info
        mock_repo = MagicMock()
        mock_repo.exists.return_value = True
        mock_repo_class.return_value = mock_repo

        session_mock = self._make_session_mock()
        msg_mock = self._make_message_mock()

        # First query: ADKSession by app
        parent_query = MagicMock()
        parent_query.filter.return_value = parent_query
        parent_query.all.return_value = [session_mock]

        # Second query: child sessions (none)
        child_query = MagicMock()
        child_query.filter.return_value = child_query
        child_query.all.return_value = []

        # Third query: messages
        msg_query = MagicMock()
        msg_query.filter.return_value = msg_query
        msg_query.order_by.return_value = msg_query
        msg_query.all.return_value = [msg_mock]

        mock_db.query.side_effect = [parent_query, child_query, msg_query]
        mock_decrypt.return_value = "Hello decrypted"

        response = client.get("/api/agent-types/test_agent/export-conversations")

        assert response.status_code == 200
        assert response.headers["content-type"] == "application/zip"
        assert "test_agent_conversations_" in response.headers["content-disposition"]
        assert response.headers["content-disposition"].endswith('.zip"')

        data = self._extract_json_from_zip(response.content)
        assert len(data) == 1
        assert data[0]["session_id"] == "sess-1"
        assert len(data[0]["messages"]) == 1
        assert data[0]["messages"][0]["content"] == "Hello decrypted"

    @patch("app.routes.agent_types.is_tile_admin")
    @patch("app.utils.conversation_utils.try_decrypt_content")
    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    def test_export_success_tile_admin(
        self, mock_repo_class, mock_get_user_info,
        mock_decrypt, mock_is_tile_admin, client, mock_db, mock_tile_admin_info,
    ):
        """Test successful export by tile admin."""
        mock_get_user_info.return_value = mock_tile_admin_info
        mock_is_tile_admin.return_value = True
        mock_repo = MagicMock()
        mock_repo.exists.return_value = True
        mock_repo_class.return_value = mock_repo

        parent_query = MagicMock()
        parent_query.filter.return_value = parent_query
        parent_query.all.return_value = []
        msg_query = MagicMock()
        msg_query.filter.return_value = msg_query
        msg_query.order_by.return_value = msg_query
        msg_query.all.return_value = []
        mock_db.query.side_effect = [parent_query, msg_query]

        response = client.get("/api/agent-types/test_agent/export-conversations")

        assert response.status_code == 200

    @patch("app.routes.agent_types.is_tile_admin")
    @patch("app.routes.agent_types.get_current_user_info")
    def test_export_forbidden_for_regular_user(
        self, mock_get_user_info, mock_is_tile_admin, client, mock_regular_user_info,
    ):
        """Test that regular users get 403."""
        mock_get_user_info.return_value = mock_regular_user_info
        mock_is_tile_admin.return_value = False

        response = client.get("/api/agent-types/test_agent/export-conversations")

        assert response.status_code == 403

    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    def test_export_agent_not_found(
        self, mock_repo_class, mock_get_user_info, client, mock_superadmin_info,
    ):
        """Test 404 when agent doesn't exist."""
        mock_get_user_info.return_value = mock_superadmin_info
        mock_repo = MagicMock()
        mock_repo.exists.return_value = False
        mock_repo_class.return_value = mock_repo

        response = client.get("/api/agent-types/nonexistent_agent/export-conversations")

        assert response.status_code == 404

    @patch("app.utils.conversation_utils.try_decrypt_content")
    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    def test_export_includes_sub_agent_sessions(
        self, mock_repo_class, mock_get_user_info,
        mock_decrypt, client, mock_db, mock_superadmin_info,
    ):
        """Test that sub-agent sessions (via parent_session_id) are included."""
        mock_get_user_info.return_value = mock_superadmin_info
        mock_repo = MagicMock()
        mock_repo.exists.return_value = True
        mock_repo_class.return_value = mock_repo

        parent_session = self._make_session_mock(session_id="parent-1")
        child_session = self._make_session_mock(
            session_id="child-1", parent_session_id="parent-1"
        )
        child_session.id = 2

        # Query 1: parent sessions by app
        q1 = MagicMock()
        q1.filter.return_value = q1
        q1.all.return_value = [parent_session]

        # Query 2: children of parent-1
        q2 = MagicMock()
        q2.filter.return_value = q2
        q2.all.return_value = [child_session]

        # Query 3: children of child-1 (none - stops recursion)
        q3 = MagicMock()
        q3.filter.return_value = q3
        q3.all.return_value = []

        # Query 4: messages
        q4 = MagicMock()
        q4.filter.return_value = q4
        q4.order_by.return_value = q4
        q4.all.return_value = []

        mock_db.query.side_effect = [q1, q2, q3, q4]
        mock_decrypt.return_value = "decrypted"

        response = client.get("/api/agent-types/test_agent/export-conversations")

        assert response.status_code == 200
        data = self._extract_json_from_zip(response.content)
        assert len(data) == 2  # parent + child sessions
        session_ids = {s["session_id"] for s in data}
        assert session_ids == {"parent-1", "child-1"}

    @patch("app.utils.conversation_utils.try_decrypt_content")
    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    def test_export_decrypts_messages(
        self, mock_repo_class, mock_get_user_info,
        mock_decrypt, client, mock_db, mock_superadmin_info,
    ):
        """Test that encrypted messages are decrypted in the export."""
        mock_get_user_info.return_value = mock_superadmin_info
        mock_repo = MagicMock()
        mock_repo.exists.return_value = True
        mock_repo_class.return_value = mock_repo

        encrypted_msg = self._make_message_mock(content='{"nonce":"abc","ciphertext":"xyz"}')

        q1 = MagicMock()
        q1.filter.return_value = q1
        q1.all.return_value = [self._make_session_mock()]
        q2 = MagicMock()
        q2.filter.return_value = q2
        q2.all.return_value = []
        q3 = MagicMock()
        q3.filter.return_value = q3
        q3.order_by.return_value = q3
        q3.all.return_value = [encrypted_msg]

        mock_db.query.side_effect = [q1, q2, q3]
        mock_decrypt.return_value = "Secret message revealed"

        response = client.get("/api/agent-types/test_agent/export-conversations")

        assert response.status_code == 200
        mock_decrypt.assert_called_once_with(
            '{"nonce":"abc","ciphertext":"xyz"}',
            "user1",
            context="export session sess-1",
        )
        data = self._extract_json_from_zip(response.content)
        assert data[0]["messages"][0]["content"] == "Secret message revealed"

    @patch("app.routes.agent_types.get_current_user_info")
    @patch("app.routes.agent_types.AgentTypeDefinitionRepository")
    def test_export_database_error(
        self, mock_repo_class, mock_get_user_info,
        client, mock_db, mock_superadmin_info,
    ):
        """Test that database errors return 500."""
        mock_get_user_info.return_value = mock_superadmin_info
        mock_repo = MagicMock()
        mock_repo.exists.return_value = True
        mock_repo_class.return_value = mock_repo

        mock_db.query.side_effect = SQLAlchemyError("DB error")

        response = client.get("/api/agent-types/test_agent/export-conversations")

        assert response.status_code == 500


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

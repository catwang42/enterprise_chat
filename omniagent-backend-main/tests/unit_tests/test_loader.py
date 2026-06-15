"""Unit tests for ConfigLoader database integration."""

from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.apps.base import UnifiedAppConfig
from app.apps.loader import ConfigLoader


class TestConfigLoaderDatabaseIntegration:
    """Test suite for ConfigLoader database-first loading."""

    @pytest.fixture
    def config_dir(self, tmp_path):
        """Create a temporary config directory."""
        config_dir = tmp_path / "configs"
        config_dir.mkdir()
        return config_dir

    @pytest.fixture
    def loader(self, config_dir):
        """Create a ConfigLoader instance with temp directory."""
        return ConfigLoader(config_dir=config_dir)

    @pytest.fixture
    def sample_db_record(self):
        """Create a sample AgentTypeDefinition mock."""
        record = MagicMock()
        record.id = 1
        record.agent_name = "test_db_agent"
        record.app_name = "Test DB Agent"
        record.feature_editable = True
        record.feature_user_specific = False
        record.feature_model_selection_open = True
        record.feature_hidden = False
        record.feature_restricted = False
        record.security_redact_conversation_message = False
        record.hardcoded_admins = ["admin@example.com"]
        record.user_only_roles = []
        record.tile_admin_roles = ["tile-admin"]
        record.description = "Test agent from database"
        record.display_order = 1
        record.is_active = True
        record.created_by = "system"
        record.created_at = datetime.utcnow()
        record.updated_by = "system"
        record.updated_at = datetime.utcnow()
        return record

    @pytest.fixture
    def sample_mcp_config(self):
        """Create a sample MCP configuration mock."""
        config = MagicMock()
        config.agent_name = "test_db_agent"
        config.mcp_servers = ["server1", "server2"]
        config.mcp_servers_default = ["server1", "server2", "server3"]
        config.mcp_ranking = None
        config.tool_selections = None
        return config

    def test_db_record_to_config_features(self, loader, sample_db_record):
        """Test that features are correctly extracted from database record."""
        config = loader._db_record_to_config(sample_db_record)

        assert config.features.editable is True
        assert config.features.user_specific is False
        assert config.features.model_selection_open is True
        assert config.features.hidden is False
        assert config.features.restricted is False

    def test_db_record_to_config_security(self, loader, sample_db_record):
        """Test that security settings are correctly extracted."""
        sample_db_record.security_redact_conversation_message = True

        config = loader._db_record_to_config(sample_db_record)

        assert config.security.redact_conversation_message is True

    def test_db_record_to_config_access_control(self, loader, sample_db_record):
        """Test that access control is correctly extracted."""
        config = loader._db_record_to_config(sample_db_record)

        assert config.access_control.hardcoded_admins == ["admin@example.com"]
        assert config.access_control.user_only_roles == []
        assert config.access_control.tile_admin_roles == ["tile-admin"]

    def test_db_record_to_config_null_access_control(self, loader, sample_db_record):
        """Test that null access control fields are converted to empty lists."""
        sample_db_record.hardcoded_admins = None
        sample_db_record.user_only_roles = None
        sample_db_record.tile_admin_roles = None

        config = loader._db_record_to_config(sample_db_record)

        assert config.access_control.hardcoded_admins == []
        assert config.access_control.user_only_roles == []
        assert config.access_control.tile_admin_roles == []

    def test_db_record_to_config_agent_name_convention(self, loader, sample_db_record):
        """Test that agent_type_enum is uppercase agent_name."""
        config = loader._db_record_to_config(sample_db_record)

        assert config.agent_name == "test_db_agent"
        assert config.agent_type_enum == "TEST_DB_AGENT"
        assert config.prompt_file == "test_db_agent_instructions.md"

    @patch("app.storage.connection.get_session")
    @patch("app.storage.agent_type_repository.AgentTypeDefinitionRepository")
    def test_load_configs_from_database_success(
        self, mock_repo_class, mock_get_session, loader, sample_db_record
    ):
        """Test successfully loading configs from database."""
        mock_session = MagicMock()
        mock_get_session.return_value = iter([mock_session])

        mock_repo = MagicMock()
        mock_repo.get_all.return_value = [sample_db_record]
        mock_repo_class.return_value = mock_repo

        with patch.object(loader, "_db_record_to_config") as mock_convert:
            mock_config = MagicMock(spec=UnifiedAppConfig)
            mock_convert.return_value = mock_config

            configs = loader._load_configs_from_database()

            assert len(configs) == 1
            assert "test_db_agent" in configs
            mock_repo.get_all.assert_called_once_with(include_inactive=False)
            mock_session.close.assert_called_once()

    def test_load_configs_from_database_error(self, loader):
        """Test graceful handling of database errors."""
        with patch(
            "app.storage.connection.get_session",
            side_effect=Exception("Database connection failed"),
        ):
            configs = loader._load_configs_from_database()

            assert configs == {}

    @patch("app.storage.connection.get_session")
    @patch("app.storage.agent_type_repository.AgentTypeDefinitionRepository")
    def test_load_configs_from_database_empty(
        self, mock_repo_class, mock_get_session, loader
    ):
        """Test loading when no configs exist in database."""
        mock_session = MagicMock()
        mock_get_session.return_value = iter([mock_session])

        mock_repo = MagicMock()
        mock_repo.get_all.return_value = []
        mock_repo_class.return_value = mock_repo

        configs = loader._load_configs_from_database()

        assert configs == {}

    @patch("app.storage.connection.get_session")
    @patch("app.storage.agent_mcp_repository.AgentMCPRepository")
    def test_enrich_with_mcp_configs_success(
        self, mock_mcp_repo_class, mock_get_session, loader, sample_mcp_config
    ):
        """Test enriching configs with MCP server data."""
        mock_session = MagicMock()
        mock_get_session.return_value = iter([mock_session])

        mock_mcp_repo = MagicMock()
        mock_mcp_repo.get_configuration.return_value = sample_mcp_config
        mock_mcp_repo_class.return_value = mock_mcp_repo

        # Create a config to enrich
        config = MagicMock(spec=UnifiedAppConfig)
        config.mcp_servers = []
        config.available_mcp_servers = []
        configs = {"test_db_agent": config}

        enriched = loader._enrich_with_mcp_configs(configs)

        assert enriched["test_db_agent"].mcp_servers == ["server1", "server2"]
        assert enriched["test_db_agent"].available_mcp_servers == [
            "server1",
            "server2",
            "server3",
        ]

    @patch("app.storage.connection.get_session")
    @patch("app.storage.agent_mcp_repository.AgentMCPRepository")
    def test_enrich_with_mcp_configs_no_config(
        self, mock_mcp_repo_class, mock_get_session, loader
    ):
        """Test enriching when no MCP config exists."""
        mock_session = MagicMock()
        mock_get_session.return_value = iter([mock_session])

        mock_mcp_repo = MagicMock()
        mock_mcp_repo.get_configuration.return_value = None
        mock_mcp_repo_class.return_value = mock_mcp_repo

        config = MagicMock(spec=UnifiedAppConfig)
        config.mcp_servers = ["original_server"]
        configs = {"test_agent": config}

        enriched = loader._enrich_with_mcp_configs(configs)

        # Should remain unchanged when no MCP config found
        assert enriched["test_agent"].mcp_servers == ["original_server"]

    def test_enrich_with_mcp_configs_error(self, loader):
        """Test graceful handling of MCP enrichment errors."""
        with patch(
            "app.storage.connection.get_session",
            side_effect=Exception("Database error"),
        ):
            config = MagicMock(spec=UnifiedAppConfig)
            configs = {"test_agent": config}

            enriched = loader._enrich_with_mcp_configs(configs)

            # Should return configs unchanged on error
            assert enriched == configs

    def test_load_all_chat_configs_database_precedence(self, loader):
        """Test that database configs take precedence over YAML."""
        yaml_config = MagicMock(spec=UnifiedAppConfig)
        yaml_config.app_name = "YAML Agent"

        db_config = MagicMock(spec=UnifiedAppConfig)
        db_config.app_name = "DB Agent"

        with (
            patch.object(
                loader, "_load_yaml_configs", return_value={"shared_agent": yaml_config}
            ),
            patch.object(
                loader,
                "_load_configs_from_database",
                return_value={"shared_agent": db_config},
            ),
            patch.object(loader, "_enrich_with_mcp_configs", side_effect=lambda x: x),
            patch.object(loader, "_should_load_from_database", return_value=True),
        ):
            configs = loader.load_all_chat_configs()

            # Database config should win
            assert configs["shared_agent"].app_name == "DB Agent"

    def test_load_all_chat_configs_merge_unique(self, loader):
        """Test that unique configs from both sources are included."""
        yaml_config = MagicMock(spec=UnifiedAppConfig)
        yaml_config.app_name = "YAML Only Agent"

        db_config = MagicMock(spec=UnifiedAppConfig)
        db_config.app_name = "DB Only Agent"

        with (
            patch.object(
                loader, "_load_yaml_configs", return_value={"yaml_agent": yaml_config}
            ),
            patch.object(
                loader,
                "_load_configs_from_database",
                return_value={"db_agent": db_config},
            ),
            patch.object(loader, "_enrich_with_mcp_configs", side_effect=lambda x: x),
            patch.object(loader, "_should_load_from_database", return_value=True),
        ):
            configs = loader.load_all_chat_configs()

            assert "yaml_agent" in configs
            assert "db_agent" in configs
            assert len(configs) == 2

    def test_load_all_chat_configs_yaml_fallback(self, loader):
        """Test that YAML configs are loaded when database fails."""
        yaml_config = MagicMock(spec=UnifiedAppConfig)
        yaml_config.app_name = "YAML Agent"

        with (
            patch.object(
                loader, "_load_yaml_configs", return_value={"yaml_agent": yaml_config}
            ),
            patch.object(loader, "_load_configs_from_database", return_value={}),
            patch.object(loader, "_enrich_with_mcp_configs", side_effect=lambda x: x),
        ):
            configs = loader.load_all_chat_configs()

            # Should still have YAML configs when DB returns empty
            assert "yaml_agent" in configs
            assert len(configs) == 1


class TestConfigLoaderYAMLFallback:
    """Test suite for YAML fallback behavior."""

    @pytest.fixture
    def config_dir(self, tmp_path):
        """Create a temporary config directory with YAML files."""
        config_dir = tmp_path / "configs"
        config_dir.mkdir()

        # Create a sample YAML config
        yaml_content = """
app_name: YAML Agent
agent_name: yaml_agent
agent_type_enum: YAML_AGENT
prompt_file: yaml_agent_instructions.md
mcp_servers: []
available_mcp_servers: []
features:
  editable: true
  user_specific: false
  model_selection_open: false
  hidden: false
  restricted: false
security:
  redact_conversation_message: false
access_control:
  hardcoded_admins: []
  user_only_roles: []
  tile_admin_roles: []
"""
        (config_dir / "yaml_agent.yaml").write_text(yaml_content)
        return config_dir

    @pytest.fixture
    def loader(self, config_dir):
        """Create a ConfigLoader instance with temp directory."""
        return ConfigLoader(config_dir=config_dir)

    def test_load_yaml_configs_directory(self, loader, config_dir):
        """Test loading YAML configs from directory."""
        # The _load_yaml_configs method relies on load_chat_app_config
        # which imports ChatAppConfig internally
        with patch.object(loader, "load_chat_app_config") as mock_load:
            mock_config = MagicMock(spec=UnifiedAppConfig)
            mock_load.return_value = mock_config

            configs = loader._load_yaml_configs()

            assert "yaml_agent" in configs
            mock_load.assert_called_once_with("yaml_agent")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

"""
Configuration loader for applications.

This module handles loading and validating YAML configuration files
for both chat-based and non-chat applications. It supports database-first
loading with YAML fallback for backward compatibility.
"""

import logging
import os
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

from app.apps.base import (
    AppAccessControl,
    AppFeatures,
    AppSecurity,
    UnifiedAppConfig,
)

if TYPE_CHECKING:
    from app.storage.models import AgentTypeDefinition

logger = logging.getLogger(__name__)


def _deep_merge(base: dict, override: dict) -> dict:
    """Recursively merge *override* into *base*, returning a new dict.

    Nested dicts are merged key-by-key; all other types are replaced by the
    override value.  Neither input dict is mutated.
    """
    result = dict(base)
    for key, val in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(val, dict):
            result[key] = _deep_merge(result[key], val)
        else:
            result[key] = val
    return result


class NonChatAppConfig(UnifiedAppConfig):
    """
    Configuration model for non-chat applications loaded from YAML.

    Non-chat apps with full agent support should use YAML configs to define
    agent settings, MCP servers, and prompts. This maintains uniformity
    with chat apps.
    """

    agent_settings: dict | None = None


class ConfigLoader:
    """
    Loads YAML configurations for applications.

    This class handles loading, parsing, and caching of YAML configuration
    files for both chat-based and non-chat applications.
    """

    def __init__(self, config_dir: Path, non_chat_config_dir: Path | None = None):
        """
        Initialize the config loader.

        Args:
            config_dir: Directory containing chat app YAML configuration files
            non_chat_config_dir: Optional directory for non-chat app configs
        """
        self.config_dir = config_dir
        self.non_chat_config_dir = non_chat_config_dir
        self._cache: dict[str, UnifiedAppConfig] = {}

    def _load_config_from_file(
        self,
        name: str,
        config_dir: Path,
        config_class: type[UnifiedAppConfig],
        log_prefix: str = "",
    ) -> UnifiedAppConfig | None:
        """Generic helper to load and cache configurations."""
        cache_key = f"{log_prefix}_{name}"
        if cache_key in self._cache:
            return self._cache[cache_key]

        yaml_file = config_dir / f"{name}.yaml"
        if not yaml_file.exists():
            # Use debug for non-chat as they might not have configs
            if log_prefix == "non_chat":
                logger.debug(f"{log_prefix} config file not found: {yaml_file}")
            else:
                logger.warning(f"Config file not found: {yaml_file}")
            return None

        try:
            with open(yaml_file) as f:
                data = yaml.safe_load(f)

            config = config_class(**data)
            self._cache[cache_key] = config
            logger.info(f"Loaded {log_prefix} config for {name}")
            return config
        except Exception as e:
            logger.error(f"Error loading {log_prefix} config for {name}: {e}")
            return None

    def load_chat_app_config(self, agent_name: str) -> UnifiedAppConfig | None:
        """Load chat app config by agent name."""
        from app.apps.chat.base import ChatAppConfig

        config = self._load_config_from_file(
            agent_name, self.config_dir, ChatAppConfig, log_prefix="chat"
        )
        return config

    def load_non_chat_app_config(self, app_name: str) -> NonChatAppConfig | None:
        """Load non-chat app config by app name.

        If APP_ENV is set (e.g. ``staging``, ``production``), also loads
        ``{app_name}.{env}.yaml`` and deep-merges its ``agent_settings`` on top
        of the base config.  Only ``agent_settings`` is merged; all other top-
        level fields (features, access_control, etc.) come from the base file.
        """
        if not self.non_chat_config_dir:
            return None
        config = self._load_config_from_file(
            app_name, self.non_chat_config_dir, NonChatAppConfig, log_prefix="non_chat"
        )
        if not isinstance(config, NonChatAppConfig):
            return None

        env = os.environ.get("APP_ENV", "").strip().lower()
        if env:
            override_file = self.non_chat_config_dir / f"{app_name}.{env}.yaml"
            if override_file.exists():
                try:
                    with open(override_file) as f:
                        override_data = yaml.safe_load(f) or {}
                    override_settings = override_data.get("agent_settings") or {}
                    if override_settings:
                        merged = _deep_merge(config.agent_settings or {}, override_settings)
                        config = config.model_copy(update={"agent_settings": merged})
                    logger.info("Loaded %s env override for %s", env, app_name)
                except Exception as e:
                    logger.warning("Failed to load %s env override for %s: %s", env, app_name, e)

        return config

    def load_all_chat_configs(self) -> dict[str, UnifiedAppConfig]:
        """
        Load all chat app configurations.

        Database takes precedence over YAML for duplicate agent names.
        This enables dynamically created agents while maintaining
        backward compatibility with YAML-based configs.
        """
        # 1. Load from YAML files first (baseline)
        yaml_configs = self._load_yaml_configs()

        # 2. Load from database (takes precedence) if feature flag enabled
        from app.core.config import app_config
        if app_config.feature_load_agent_types_from_db:
            db_configs = self._load_configs_from_database()
            merged = {**yaml_configs, **db_configs}
        else:
            logger.info(
                "Database loading disabled (feature_load_agent_types_from_db=0), using YAML only"
            )
            merged = yaml_configs

        # 3. Enrich with MCP configurations from database
        merged = self._enrich_with_mcp_configs(merged)

        return merged

    def _load_yaml_configs(self) -> dict[str, UnifiedAppConfig]:
        """Load chat app configurations from YAML files."""
        configs = {}
        if self.config_dir.exists():
            for yaml_file in self.config_dir.glob("*.yaml"):
                config = self.load_chat_app_config(yaml_file.stem)
                if config:
                    configs[yaml_file.stem] = config
        return configs


    def _load_configs_from_database(self) -> dict[str, UnifiedAppConfig]:
        """
        Load agent configs from database.

        Returns:
            Dictionary mapping agent_name to UnifiedAppConfig
        """
        from app.storage.agent_type_repository import AgentTypeDefinitionRepository
        from app.storage.connection import get_session

        configs = {}
        try:
            session_gen = get_session()
            session = next(session_gen)
            try:
                repo = AgentTypeDefinitionRepository(session)
                agent_types = repo.get_all(include_inactive=False)

                for agent_type in agent_types:
                    config = self._db_record_to_config(agent_type)
                    configs[agent_type.agent_name] = config
                    logger.debug(
                        "Loaded agent config from database: %s", agent_type.agent_name
                    )
            finally:
                session.close()
        except Exception as e:
            logger.warning("Failed to load configs from database: %s", e)

        if configs:
            logger.info("Loaded %d agent configs from database", len(configs))
        return configs

    def _db_record_to_config(
        self, db_record: "AgentTypeDefinition"
    ) -> UnifiedAppConfig:
        """
        Convert AgentTypeDefinition database record to UnifiedAppConfig.

        Args:
            db_record: AgentTypeDefinition model instance

        Returns:
            UnifiedAppConfig instance
        """
        from app.apps.chat.base import ChatAppConfig

        # Use the YAML config as the baseline for MCP server lists so that a DB
        # record for an agent that also has a YAML definition (e.g. insights_generation)
        # doesn't wipe out the curated available_mcp_servers list.  The enrichment
        # step (_enrich_with_mcp_configs) will still override these with DB values
        # when a valid (non-empty) mcp_servers_default exists.
        yaml_config = self.load_chat_app_config(db_record.agent_name)
        yaml_mcp_servers = yaml_config.mcp_servers if yaml_config else []
        yaml_available = yaml_config.available_mcp_servers if yaml_config else []

        return ChatAppConfig(
            app_name=db_record.app_name,
            agent_name=db_record.agent_name,
            agent_type_enum=db_record.agent_name.upper(),  # Convention: uppercase agent_name
            prompt_file=f"{db_record.agent_name}_instructions.md",
            mcp_servers=yaml_mcp_servers,  # Will be overridden by enrichment if DB has data
            available_mcp_servers=yaml_available,  # Will be overridden by enrichment if DB has data
            features=AppFeatures(
                editable=db_record.feature_editable,
                user_specific=db_record.feature_user_specific,
                model_selection_open=db_record.feature_model_selection_open,
                hidden=db_record.feature_hidden,
                restricted=db_record.feature_restricted,
            ),
            security=AppSecurity(
                redact_conversation_message=db_record.security_redact_conversation_message,
            ),
            access_control=AppAccessControl(
                hardcoded_admins=db_record.hardcoded_admins or [],
                user_only_roles=db_record.user_only_roles or [],
                tile_admin_roles=db_record.tile_admin_roles or [],
            ),
        )

    def _enrich_with_mcp_configs(
        self, configs: dict[str, UnifiedAppConfig]
    ) -> dict[str, UnifiedAppConfig]:
        """
        Enrich configs with MCP server data from database.

        Args:
            configs: Dictionary of agent configs to enrich

        Returns:
            Enriched configs dictionary
        """
        from app.storage.agent_mcp_repository import AgentMCPRepository
        from app.storage.connection import get_session

        try:
            session_gen = get_session()
            session = next(session_gen)
            try:
                repo = AgentMCPRepository(session)
                for agent_name, config in configs.items():
                    mcp_config = repo.get_configuration(agent_name)
                    if mcp_config:
                        config.mcp_servers = mcp_config.mcp_servers or []
                        # Never overwrite available_mcp_servers from DB.
                        # YAML is the source of truth for the selectable pool.
                        # DB mcp_servers_default is a stale snapshot from lock time
                        # and would hide newly added MCPs.
            finally:
                session.close()
        except Exception as e:
            logger.warning("Failed to enrich MCP configs from database: %s", e)

        return configs

    def load_all_non_chat_configs(self) -> dict[str, NonChatAppConfig]:
        """Load all non-chat app configurations."""
        configs = {}
        if self.non_chat_config_dir and self.non_chat_config_dir.exists():
            for yaml_file in self.non_chat_config_dir.glob("*.yaml"):
                config = self.load_non_chat_app_config(yaml_file.stem)
                if config:
                    configs[yaml_file.stem] = config
        return configs

    def reload_configs(self) -> None:
        """Reload all configurations from disk."""
        self._cache.clear()
        logger.info("Configuration cache cleared")

    def validate_config(self, config: UnifiedAppConfig) -> bool:
        """
        Validate app configuration.

        Args:
            config: UnifiedAppConfig to validate

        Returns:
            True if valid, False otherwise
        """
        # Check required fields
        if not config.app_name:
            logger.error("Missing app_name in config: %s", config)
            return False

        # Validate agent type if provided
        if config.agent_type_enum:
            agent_type = config.get_agent_type()
            if agent_type is None:
                logger.warning(
                    "Invalid agent_type_enum %s for app %s",
                    config.agent_type_enum,
                    config.app_name,
                )

        # Validate prompt file exists if provided
        if config.prompt_file:
            # Check non-chat prompts folder first
            non_chat_prompt_path = (
                Path(__file__).parent / "non_chat" / "prompts" / config.prompt_file
            )
            # Then check chat prompts folder
            chat_prompt_path = (
                Path(__file__).parent / "chat" / "prompts" / config.prompt_file
            )

            if not non_chat_prompt_path.exists() and not chat_prompt_path.exists():
                logger.error(
                    "Prompt file not found: %s for app %s",
                    config.prompt_file,
                    config.app_name,
                )
                return False

        return True



# Global loader instances
_CHAT_CONFIG_DIR = Path(__file__).parent / "chat" / "configs"
_NON_CHAT_CONFIG_DIR = Path(__file__).parent / "non_chat" / "configs"

# Main config loader (supports both chat and non-chat)
config_loader = ConfigLoader(
    config_dir=_CHAT_CONFIG_DIR,
    non_chat_config_dir=_NON_CHAT_CONFIG_DIR,
)

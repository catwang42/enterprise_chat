"""API routes for reading YAML-based agent configurations."""

import logging
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.apps.loader import ConfigLoader

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/yaml-configs", tags=["yaml-configs"])


# ==================== Pydantic Models ====================


class FeaturesModel(BaseModel):
    """Feature flags for an agent type."""
    editable: bool = True
    user_specific: bool = False
    model_selection_open: bool = False
    hidden: bool = False
    restricted: bool = False


class SecurityModel(BaseModel):
    """Security settings for an agent type."""
    redact_conversation_message: bool = False


class AccessControlModel(BaseModel):
    """Access control settings for an agent type."""
    hardcoded_admins: list[str] = []
    user_only_roles: list[str] = []
    tile_admin_roles: list[str] = []


class YamlConfigResponse(BaseModel):
    """Response model for a YAML-based agent config."""
    agent_name: str
    app_name: str
    config_type: str  # "chat" or "non_chat"
    agent_type_enum: str | None = None
    prompt_file: str | None = None
    mcp_servers: list[str] = []
    available_mcp_servers: list[str] = []
    features: FeaturesModel = FeaturesModel()
    security: SecurityModel = SecurityModel()
    access_control: AccessControlModel = AccessControlModel()


class YamlConfigListResponse(BaseModel):
    """Response model for listing YAML configs."""
    configs: list[YamlConfigResponse]
    total: int


# ==================== Helpers ====================


def _get_loader() -> ConfigLoader:
    """Create a ConfigLoader with both chat and non-chat config dirs."""
    apps_dir = Path(__file__).parent.parent / "apps"
    return ConfigLoader(
        config_dir=apps_dir / "chat" / "configs",
        non_chat_config_dir=apps_dir / "non_chat" / "configs",
    )


def _get_all_yaml_configs() -> dict[str, tuple[str, object]]:
    """Load all YAML configs (chat + non_chat).

    Returns dict mapping agent_name -> (config_type, config).
    """
    loader = _get_loader()
    configs = {}
    for name, config in loader._load_yaml_configs().items():
        configs[name] = ("chat", config)
    for name, config in loader.load_all_non_chat_configs().items():
        configs[name] = ("non_chat", config)
    return configs


def _build_response(agent_name: str, config_type: str, config) -> YamlConfigResponse:
    """Build YamlConfigResponse from a UnifiedAppConfig."""
    return YamlConfigResponse(
        agent_name=agent_name,
        app_name=config.app_name,
        config_type=config_type,
        agent_type_enum=config.agent_type_enum,
        prompt_file=getattr(config, "prompt_file", None),
        mcp_servers=config.mcp_servers,
        available_mcp_servers=getattr(config, "available_mcp_servers", []),
        features=FeaturesModel(
            editable=config.features.editable,
            user_specific=config.features.user_specific,
            model_selection_open=config.features.model_selection_open,
            hidden=config.features.hidden,
            restricted=config.features.restricted,
        ),
        security=SecurityModel(
            redact_conversation_message=config.security.redact_conversation_message,
        ),
        access_control=AccessControlModel(
            hardcoded_admins=config.access_control.hardcoded_admins,
            user_only_roles=config.access_control.user_only_roles,
            tile_admin_roles=config.access_control.tile_admin_roles,
        ),
    )


# ==================== API Endpoints ====================


@router.get("", description="List all agent configurations from YAML files (chat and non-chat). Returns raw YAML configs without database overrides or MCP enrichment.", response_model=YamlConfigListResponse)
async def list_yaml_configs():
    """
    List all agent configurations from YAML files (chat and non-chat).

    Returns raw YAML configs without database overrides or MCP enrichment.
    """
    try:
        all_configs = _get_all_yaml_configs()
        responses = [
            _build_response(name, config_type, config)
            for name, (config_type, config) in sorted(all_configs.items())
        ]
        return YamlConfigListResponse(configs=responses, total=len(responses))
    except Exception as e:
        logger.error(f"Error loading YAML configs: {e}")
        raise HTTPException(status_code=500, detail="Failed to load YAML configs")


@router.get("/{agent_name}", description="Get a specific agent's YAML configuration (chat or non-chat). Returns raw YAML config without database overrides or MCP enrichment.", response_model=YamlConfigResponse)
async def get_yaml_config(agent_name: str):
    """
    Get a specific agent's YAML configuration (chat or non-chat).

    Returns the raw YAML config without database overrides or MCP enrichment.
    """
    try:
        all_configs = _get_all_yaml_configs()
        entry = all_configs.get(agent_name)
        if not entry:
            raise HTTPException(
                status_code=404,
                detail=f"YAML config for '{agent_name}' not found",
            )
        config_type, config = entry
        return _build_response(agent_name, config_type, config)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error loading YAML config for {agent_name}: {e}")
        raise HTTPException(status_code=500, detail="Failed to load YAML config")

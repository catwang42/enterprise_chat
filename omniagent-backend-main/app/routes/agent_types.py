"""API routes for managing agent type definitions."""

import io
import json
import logging
import zipfile
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.agents.config.permissions import (
    DEFAULT_JWT_GROUPS_FIELDS,
    GLOBAL_ADMIN_GROUPS,
    is_tile_admin,
    should_redact_conversation_messages_for,
)
from app.apps.registry import portal_registry
from app.storage.agent_mcp_repository import AgentMCPRepository
from app.storage.agent_type_repository import AgentTypeDefinitionRepository
from app.storage.connection import get_session
from app.storage.system_prompt_repository import SystemPromptOverrideRepository

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/agent-types", tags=["agent-types"])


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
    hardcoded_admins: list[str] = Field(default_factory=list)
    user_only_roles: list[str] = Field(default_factory=list)
    tile_admin_roles: list[str] = Field(default_factory=list)


class SamplePromptModel(BaseModel):
    """Sample prompt for welcome screen."""
    icon: str
    text: str
    description: str
    icon_image: str | None = None


class QuickActionModel(BaseModel):
    """Quick action button for welcome screen."""
    icon: str | None = None
    icon_image: str | None = None
    label: str
    action: str
    action_type: str = "prefill"  # 'prefill', 'file_upload', 'external_link', 'glean_connect'


class CustomSectionModel(BaseModel):
    """Custom section configuration for welcome screen."""
    description: str
    button_label: str


class WelcomeConfigModel(BaseModel):
    """Welcome screen configuration for an agent."""
    long_description: str | None = None
    layout_variant: str = "grid"
    sample_prompts_title: str | None = None
    sample_prompts: list[SamplePromptModel] = Field(default_factory=list)
    quick_actions: list[QuickActionModel] = Field(default_factory=list)
    custom_section: CustomSectionModel | None = None


class WelcomeConfigUpdateRequest(BaseModel):
    """Request model for updating welcome screen configuration."""
    long_description: str | None = None
    layout_variant: str | None = None
    sample_prompts_title: str | None = None
    custom_section_description: str | None = None
    custom_section_button_label: str | None = None


class SamplePromptCreateRequest(BaseModel):
    """Request model for creating a sample prompt."""
    icon: str
    icon_image: str | None = None
    text: str
    description: str
    display_order: int = 0


class QuickActionCreateRequest(BaseModel):
    """Request model for creating a quick action."""
    icon: str | None = None
    icon_image: str | None = None
    label: str
    action: str
    action_type: str = "prefill"
    display_order: int = 0


class AgentTypeCreateRequest(BaseModel):
    """Request model for creating a new agent type."""
    agent_name: str = Field(
        ..., min_length=1, max_length=100, pattern=r"^[a-z][a-z0-9_]*$"
    )
    app_name: str = Field(..., min_length=1, max_length=255)
    prompt_content: str | None = None
    mcp_servers: list[str] | None = None
    available_mcp_servers: list[str] | None = None
    features: FeaturesModel = Field(default_factory=FeaturesModel)
    security: SecurityModel = Field(default_factory=SecurityModel)
    access_control: AccessControlModel = Field(default_factory=AccessControlModel)
    home_description: str | None = None
    agent_description: str | None = None
    display_order: int = 0
    categories: list[str] = Field(default_factory=list)
    icon_path: str | None = None
    route_path: str | None = None
    suggested_prompts: list[str] = Field(default_factory=list)
    welcome_config: WelcomeConfigUpdateRequest | None = None
    sample_prompts: list[SamplePromptCreateRequest] | None = None
    quick_actions: list[QuickActionCreateRequest] | None = None


class AgentTypeUpdateRequest(BaseModel):
    """Request model for updating an agent type."""
    app_name: str | None = Field(None, min_length=1, max_length=255)
    prompt_content: str | None = None
    mcp_servers: list[str] | None = None
    available_mcp_servers: list[str] | None = None
    features: FeaturesModel | None = None
    security: SecurityModel | None = None
    access_control: AccessControlModel | None = None
    home_description: str | None = None
    agent_description: str | None = None
    display_order: int | None = None
    categories: list[str] | None = None
    icon_path: str | None = None
    route_path: str | None = None
    suggested_prompts: list[str] | None = None
    welcome_config: WelcomeConfigUpdateRequest | None = None
    sample_prompts: list[SamplePromptCreateRequest] | None = None
    quick_actions: list[QuickActionCreateRequest] | None = None


class MCPConfigResponse(BaseModel):
    """MCP configuration response."""
    mcp_servers: list[str] | None = None
    mcp_servers_default: list[str] | None = None
    is_locked: bool = False
    locked_by: str | None = None


class AgentTypeResponse(BaseModel):
    """Response model for an agent type."""
    id: int
    agent_name: str
    app_name: str
    features: FeaturesModel
    security: SecurityModel
    access_control: AccessControlModel
    home_description: str | None = None
    agent_description: str | None = None
    display_order: int = 0
    is_active: bool = True
    prompt_content: str | None = None
    mcp_config: MCPConfigResponse | None = None
    # Frontend configuration (Phase 4)
    icon_path: str | None = None
    route_path: str | None = None
    categories: list[str] = Field(default_factory=list)
    suggested_prompts: list[str] = Field(default_factory=list)
    welcome_config: WelcomeConfigModel | None = None
    # Audit fields
    created_by: str
    created_at: str
    updated_by: str
    updated_at: str


class AgentTypeListResponse(BaseModel):
    """Response model for listing agent types."""
    agent_types: list[AgentTypeResponse]
    total: int


# ==================== Helper Functions ====================

async def extract_groups_from_request(request: Request) -> list[str]:
    """Extract groups/roles from session-based authentication."""
    session_id = request.cookies.get("auth-session")
    if not session_id:
        groups_header = request.headers.get("X-Groups", "")
        return groups_header.split(",") if groups_header else []

    try:
        from app.routes.oidc import oidc_auth_manager
        from app.utils.jwt_utils import verify_token_with_jwk_fallback

        id_token = oidc_auth_manager.session_store.get_session_token(
            session_id, "id_token"
        )
        if not id_token:
            return []

        decoded_claims = await verify_token_with_jwk_fallback(id_token)

        groups = []
        for groups_field in DEFAULT_JWT_GROUPS_FIELDS:
            groups_data = decoded_claims.get(groups_field, [])
            if groups_data:
                if isinstance(groups_data, list):
                    groups.extend(groups_data)
                elif isinstance(groups_data, str):
                    groups.append(groups_data)
                break

        return groups
    except Exception as e:
        logger.warning(f"Error extracting groups from session: {e}")
        return []


def get_username_from_request(request: Request) -> str:
    """Extract username from request."""
    from app.utils.jwt_utils import get_username_from_request as jwt_get_username
    return jwt_get_username(request)


async def get_current_user_info(request: Request) -> tuple[str, list[str]]:
    """Get current username and groups."""
    username = get_username_from_request(request)
    groups = await extract_groups_from_request(request)
    return (username, groups)


def is_superadmin(groups: list[str]) -> bool:
    """Check if user is a superadmin."""
    return any(group in GLOBAL_ADMIN_GROUPS for group in groups)


def require_superadmin(groups: list[str]) -> None:
    """Raise 403 if user is not a superadmin."""
    if not is_superadmin(groups):
        raise HTTPException(
            status_code=403,
            detail="Superadmin access required"
        )


def _build_agent_type_response(
    agent_type,
    prompt_content: str | None = None,
    mcp_config: dict | None = None,
    welcome_config_data: dict | None = None,
) -> AgentTypeResponse:
    """Build AgentTypeResponse from database model."""
    mcp_response = None
    if mcp_config:
        mcp_response = MCPConfigResponse(
            mcp_servers=mcp_config.get("mcp_servers"),
            mcp_servers_default=mcp_config.get("mcp_servers_default"),
            is_locked=mcp_config.get("is_locked", False),
            locked_by=mcp_config.get("locked_by"),
        )

    # Build welcome config if data is provided
    welcome_config = None
    if welcome_config_data:
        custom_section = None
        if welcome_config_data.get("custom_section_description"):
            custom_section = CustomSectionModel(
                description=welcome_config_data["custom_section_description"],
                button_label=welcome_config_data.get("custom_section_button_label", ""),
            )

        sample_prompts = [
            SamplePromptModel(
                icon=sp["icon"],
                text=sp["text"],
                description=sp["description"],
                icon_image=sp.get("icon_image"),
            )
            for sp in welcome_config_data.get("sample_prompts", [])
        ]

        quick_actions = [
            QuickActionModel(
                icon=qa.get("icon"),
                icon_image=qa.get("icon_image"),
                label=qa["label"],
                action=qa["action"],
                action_type=qa.get("action_type", "prefill"),
            )
            for qa in welcome_config_data.get("quick_actions", [])
        ]

        welcome_config = WelcomeConfigModel(
            long_description=welcome_config_data.get("long_description"),
            layout_variant=welcome_config_data.get("layout_variant", "grid"),
            sample_prompts_title=welcome_config_data.get("sample_prompts_title"),
            sample_prompts=sample_prompts,
            quick_actions=quick_actions,
            custom_section=custom_section,
        )

    return AgentTypeResponse(
        id=agent_type.id,
        agent_name=agent_type.agent_name,
        app_name=agent_type.app_name,
        features=FeaturesModel(
            editable=agent_type.feature_editable,
            user_specific=agent_type.feature_user_specific,
            model_selection_open=agent_type.feature_model_selection_open,
            hidden=agent_type.feature_hidden,
            restricted=agent_type.feature_restricted,
        ),
        security=SecurityModel(
            redact_conversation_message=agent_type.security_redact_conversation_message,
        ),
        access_control=AccessControlModel(
            hardcoded_admins=agent_type.hardcoded_admins or [],
            user_only_roles=agent_type.user_only_roles or [],
            tile_admin_roles=agent_type.tile_admin_roles or [],
        ),
        home_description=agent_type.home_description,
        agent_description=agent_type.agent_description,
        display_order=agent_type.display_order,
        is_active=agent_type.is_active,
        prompt_content=prompt_content,
        mcp_config=mcp_response,
        icon_path=agent_type.icon_path,
        route_path=agent_type.route_path,
        categories=agent_type.categories or [],
        suggested_prompts=agent_type.suggested_prompts or [],
        welcome_config=welcome_config,
        created_by=agent_type.created_by,
        created_at=agent_type.created_at.isoformat() if agent_type.created_at else "",
        updated_by=agent_type.updated_by,
        updated_at=agent_type.updated_at.isoformat() if agent_type.updated_at else "",
    )


# ==================== API Endpoints ====================

@router.get("", response_model=AgentTypeListResponse)
async def list_agent_types(
    request: Request,
    include_inactive: bool = False,
    db: Session = Depends(get_session),
):
    """
    List all agent types.

    Returns all active agent types by default. Superadmins can include inactive agents.
    """
    username, groups = await get_current_user_info(request)

    # Only superadmins can see inactive agents
    if include_inactive and not is_superadmin(groups):
        include_inactive = False

    try:
        repo = AgentTypeDefinitionRepository(db)
        agent_types = repo.get_all(include_inactive=include_inactive)

        responses = []
        for agent_type in agent_types:
            responses.append(_build_agent_type_response(agent_type))

        return AgentTypeListResponse(
            agent_types=responses,
            total=len(responses)
        )
    except SQLAlchemyError as e:
        logger.error(f"Database error listing agent types: {e}")
        raise HTTPException(status_code=500, detail="Database error")


class CategoriesResponse(BaseModel):
    """Response model for unique categories."""
    categories: list[str]


@router.get("/categories", response_model=CategoriesResponse)
async def list_categories(
    db: Session = Depends(get_session),
):
    """Get all unique categories across active agent types."""
    try:
        repo = AgentTypeDefinitionRepository(db)
        agent_types = repo.get_all(include_inactive=False)

        categories = set()
        for agent_type in agent_types:
            if agent_type.categories:
                for cat in agent_type.categories:
                    categories.add(cat)

        return CategoriesResponse(categories=sorted(categories))
    except SQLAlchemyError as e:
        logger.error(f"Database error listing categories: {e}")
        raise HTTPException(status_code=500, detail="Database error")


@router.get("/{agent_name}", response_model=AgentTypeResponse)
async def get_agent_type(
    agent_name: str,
    request: Request,
    db: Session = Depends(get_session),
):
    """
    Get a single agent type with all configuration.

    Joins data from agent_type_definitions, system_prompt_overrides,
    agent_mcp_configurations, and welcome config tables.
    """
    username, groups = await get_current_user_info(request)

    try:
        # Get core agent type definition
        repo = AgentTypeDefinitionRepository(db)
        agent_type = repo.get_by_agent_name(agent_name)

        if not agent_type:
            raise HTTPException(
                status_code=404, detail=f"Agent type '{agent_name}' not found"
            )

        # Check if agent is inactive (only superadmins can view)
        if not agent_type.is_active and not is_superadmin(groups):
            raise HTTPException(
                status_code=404, detail=f"Agent type '{agent_name}' not found"
            )

        # Get prompt content from system_prompt_overrides
        prompt_repo = SystemPromptOverrideRepository(db)
        prompt_override = prompt_repo.get_override(agent_name)
        prompt_content = prompt_override.content if prompt_override else None

        # Get MCP configuration
        mcp_repo = AgentMCPRepository(db)
        mcp_config = mcp_repo.get_complete_configuration_for_agent(agent_name)

        # Get welcome config data (Phase 4)
        welcome_config_data = None
        welcome_config = repo.get_welcome_config(agent_name)
        if welcome_config:
            sample_prompts = repo.get_sample_prompts(agent_name)
            quick_actions = repo.get_quick_actions(agent_name)

            welcome_config_data = {
                "long_description": welcome_config.long_description,
                "layout_variant": welcome_config.layout_variant or "grid",
                "sample_prompts_title": welcome_config.sample_prompts_title,
                "custom_section_description": welcome_config.custom_section_description,
                "custom_section_button_label": welcome_config.custom_section_button_label,
                "sample_prompts": [
                    {"icon": sp.icon, "text": sp.text, "description": sp.description, "icon_image": sp.icon_image}
                    for sp in sample_prompts
                ],
                "quick_actions": [
                    {
                        "icon": qa.icon,
                        "icon_image": qa.icon_image,
                        "label": qa.label,
                        "action": qa.action,
                        "action_type": qa.action_type,
                    }
                    for qa in quick_actions
                ],
            }

        return _build_agent_type_response(
            agent_type, prompt_content, mcp_config, welcome_config_data
        )

    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(f"Database error getting agent type {agent_name}: {e}")
        raise HTTPException(status_code=500, detail="Database error")


@router.post("", response_model=AgentTypeResponse, status_code=201)
async def create_agent_type(
    request: Request,
    body: AgentTypeCreateRequest,
    db: Session = Depends(get_session),
):
    """
    Create a new agent type.

    Creates entries in:
    - agent_type_definitions (core registry)
    - system_prompt_overrides (if prompt_content provided)
    - agent_mcp_configurations (if mcp_servers provided)

    Requires superadmin access.
    """
    username, groups = await get_current_user_info(request)
    require_superadmin(groups)

    try:
        # Check if agent already exists
        repo = AgentTypeDefinitionRepository(db)
        if repo.exists(body.agent_name):
            raise HTTPException(
                status_code=409,
                detail=f"Agent type '{body.agent_name}' already exists"
            )

        # Validate MCP servers if provided
        if body.mcp_servers or body.available_mcp_servers:
            from app.agents.config.mcp_config import get_mcp_config
            mcp_config = get_mcp_config()
            servers_a = set(body.mcp_servers or [])
            servers_b = set(body.available_mcp_servers or [])
            all_servers = servers_a | servers_b
            for server in all_servers:
                if not mcp_config.is_valid_server(server):
                    raise HTTPException(
                        status_code=400,
                        detail=f"Invalid MCP server: {server}"
                    )

        # Create core agent type definition
        agent_type = repo.create(
            agent_name=body.agent_name,
            app_name=body.app_name,
            created_by=username,
            feature_editable=body.features.editable,
            feature_user_specific=body.features.user_specific,
            feature_model_selection_open=body.features.model_selection_open,
            feature_hidden=body.features.hidden,
            feature_restricted=body.features.restricted,
            security_redact_conversation_message=body.security.redact_conversation_message,
            hardcoded_admins=body.access_control.hardcoded_admins,
            user_only_roles=body.access_control.user_only_roles,
            tile_admin_roles=body.access_control.tile_admin_roles,
            home_description=body.home_description,
            agent_description=body.agent_description,
            display_order=body.display_order,
            categories=body.categories,
            icon_path=body.icon_path,
            route_path=body.route_path,
            suggested_prompts=body.suggested_prompts,
        )

        prompt_content = None
        mcp_config_dict = None

        # Create prompt override if content provided
        if body.prompt_content:
            prompt_repo = SystemPromptOverrideRepository(db)
            prompt_repo.create_override(body.agent_name, body.prompt_content, username)
            prompt_content = body.prompt_content

        # Create MCP configuration if servers provided
        if body.mcp_servers:
            mcp_repo = AgentMCPRepository(db)
            mcp_config_obj = mcp_repo.create_configuration(
                agent_name=body.agent_name,
                mcp_servers=body.mcp_servers,
                locked_by=username,
            )
            # Update mcp_servers_default if available_mcp_servers provided
            if body.available_mcp_servers:
                mcp_config_obj.mcp_servers_default = body.available_mcp_servers

            # Enrich with tool_selections and mcp_ranking (both default and non-default columns)
            session_id = request.cookies.get("auth-session")
            try:
                from app.agents.services.mcp_tool_service import get_tools_for_servers, generate_ranking_from_servers

                # Fetch tools for all servers to populate tool_selections
                servers_for_tools = body.available_mcp_servers or body.mcp_servers
                fetched_tools = await get_tools_for_servers(servers_for_tools, session_id)
                if fetched_tools:
                    mcp_config_obj.tool_selections = fetched_tools
                    mcp_config_obj.tool_selections_default = fetched_tools
                    logger.info(f"Enriched tool_selections for '{body.agent_name}': {list(fetched_tools.keys())}")

                # Generate mcp_ranking from server order (1-indexed)
                ranking = generate_ranking_from_servers(servers_for_tools)
                mcp_config_obj.mcp_ranking = ranking
                mcp_config_obj.mcp_ranking_default = ranking
                logger.info(f"Generated mcp_ranking for '{body.agent_name}': {ranking}")

            except Exception as e:
                logger.warning(f"Failed to enrich MCP config during agent creation: {e}")
                # Continue without enrichment - fields will be populated on effective-config retrieval

            db.commit()

            mcp_config_dict = {
                "mcp_servers": mcp_config_obj.mcp_servers,
                "mcp_servers_default": mcp_config_obj.mcp_servers_default,
                "is_locked": mcp_config_obj.is_locked,
                "locked_by": mcp_config_obj.locked_by,
            }

        # Create welcome config if provided
        welcome_config_data = None
        if body.welcome_config:
            wc = repo.update_welcome_config(
                agent_name=body.agent_name,
                long_description=body.welcome_config.long_description,
                layout_variant=body.welcome_config.layout_variant,
                sample_prompts_title=body.welcome_config.sample_prompts_title,
                custom_section_description=body.welcome_config.custom_section_description,
                custom_section_button_label=body.welcome_config.custom_section_button_label,
            )
            if wc:
                welcome_config_data = {
                    "long_description": wc.long_description,
                    "layout_variant": wc.layout_variant or "grid",
                    "sample_prompts_title": wc.sample_prompts_title,
                    "custom_section_description": wc.custom_section_description,
                    "custom_section_button_label": wc.custom_section_button_label,
                }

        # Create sample prompts if provided
        if body.sample_prompts:
            repo.replace_sample_prompts(
                body.agent_name,
                [p.model_dump() for p in body.sample_prompts],
            )

        # Create quick actions if provided
        if body.quick_actions:
            repo.replace_quick_actions(
                body.agent_name,
                [a.model_dump() for a in body.quick_actions],
            )

        logger.info(f"Created agent type '{body.agent_name}' by {username}")
        portal_registry.reload_all()
        return _build_agent_type_response(
            agent_type, prompt_content, mcp_config_dict, welcome_config_data
        )

    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except SQLAlchemyError as e:
        logger.error(f"Database error creating agent type: {e}")
        raise HTTPException(status_code=500, detail="Database error")


@router.put("/{agent_name}", response_model=AgentTypeResponse)
async def update_agent_type(
    agent_name: str,
    request: Request,
    body: AgentTypeUpdateRequest,
    db: Session = Depends(get_session),
):
    """
    Update an existing agent type.

    Updates agent_type_definitions and optionally:
    - system_prompt_overrides (if prompt_content provided)
    - agent_mcp_configurations (if mcp_servers provided)

    Requires superadmin access.
    """
    username, groups = await get_current_user_info(request)
    require_superadmin(groups)

    try:
        repo = AgentTypeDefinitionRepository(db)
        existing = repo.get_by_agent_name(agent_name)

        if not existing:
            raise HTTPException(
                status_code=404, detail=f"Agent type '{agent_name}' not found"
            )

        # Validate MCP servers if provided
        if body.mcp_servers or body.available_mcp_servers:
            from app.agents.config.mcp_config import get_mcp_config
            mcp_config = get_mcp_config()
            servers_a = set(body.mcp_servers or [])
            servers_b = set(body.available_mcp_servers or [])
            all_servers = servers_a | servers_b
            for server in all_servers:
                if not mcp_config.is_valid_server(server):
                    raise HTTPException(
                        status_code=400,
                        detail=f"Invalid MCP server: {server}"
                    )

        # Prepare update kwargs
        update_kwargs = {"updated_by": username}
        if body.app_name is not None:
            update_kwargs["app_name"] = body.app_name
        if body.home_description is not None:
            update_kwargs["home_description"] = body.home_description
        if body.agent_description is not None:
            update_kwargs["agent_description"] = body.agent_description
        if body.display_order is not None:
            update_kwargs["display_order"] = body.display_order
        if body.categories is not None:
            update_kwargs["categories"] = body.categories
        if body.icon_path is not None:
            update_kwargs["icon_path"] = body.icon_path
        if body.route_path is not None:
            update_kwargs["route_path"] = body.route_path
        if body.suggested_prompts is not None:
            update_kwargs["suggested_prompts"] = body.suggested_prompts

        if body.features:
            update_kwargs["feature_editable"] = body.features.editable
            update_kwargs["feature_user_specific"] = body.features.user_specific
            feat = body.features
            update_kwargs["feature_model_selection_open"] = feat.model_selection_open
            update_kwargs["feature_hidden"] = body.features.hidden
            update_kwargs["feature_restricted"] = body.features.restricted

        if body.security:
            sec = body.security
            update_kwargs["security_redact_conversation_message"] = (
                sec.redact_conversation_message
            )

        if body.access_control:
            update_kwargs["hardcoded_admins"] = body.access_control.hardcoded_admins
            update_kwargs["user_only_roles"] = body.access_control.user_only_roles
            update_kwargs["tile_admin_roles"] = body.access_control.tile_admin_roles

        # Update core agent type
        agent_type = repo.update(agent_name, **update_kwargs)

        prompt_content = None
        mcp_config_dict = None

        # Update prompt if provided
        if body.prompt_content is not None:
            prompt_repo = SystemPromptOverrideRepository(db)
            prompt_repo.upsert_override(agent_name, body.prompt_content, username)
            prompt_content = body.prompt_content
        else:
            # Get existing prompt
            prompt_repo = SystemPromptOverrideRepository(db)
            prompt_override = prompt_repo.get_override(agent_name)
            prompt_content = prompt_override.content if prompt_override else None

        # Update MCP configuration if provided
        if body.mcp_servers is not None:
            mcp_repo = AgentMCPRepository(db)
            mcp_config_obj = mcp_repo.upsert_configuration(
                agent_name=agent_name,
                mcp_servers=body.mcp_servers,
                locked_by=username,
            )
            if body.available_mcp_servers:
                mcp_config_obj.mcp_servers_default = body.available_mcp_servers

            # Enrich with tool_selections and mcp_ranking (both default and non-default columns)
            session_id = request.cookies.get("auth-session")
            try:
                from app.agents.services.mcp_tool_service import get_tools_for_servers, generate_ranking_from_servers

                # Fetch tools for all servers to populate tool_selections
                servers_for_tools = body.available_mcp_servers or body.mcp_servers
                fetched_tools = await get_tools_for_servers(servers_for_tools, session_id)
                if fetched_tools:
                    mcp_config_obj.tool_selections = fetched_tools
                    mcp_config_obj.tool_selections_default = fetched_tools
                    logger.info(f"Enriched tool_selections for '{agent_name}': {list(fetched_tools.keys())}")

                # Generate mcp_ranking from server order (1-indexed)
                ranking = generate_ranking_from_servers(servers_for_tools)
                mcp_config_obj.mcp_ranking = ranking
                mcp_config_obj.mcp_ranking_default = ranking
                logger.info(f"Generated mcp_ranking for '{agent_name}': {ranking}")

            except Exception as e:
                logger.warning(f"Failed to enrich MCP config during agent update: {e}")
                # Continue without enrichment - fields will be populated on effective-config retrieval

            db.commit()

            mcp_config_dict = {
                "mcp_servers": mcp_config_obj.mcp_servers,
                "mcp_servers_default": mcp_config_obj.mcp_servers_default,
                "is_locked": mcp_config_obj.is_locked,
                "locked_by": mcp_config_obj.locked_by,
            }
        else:
            # Get existing MCP config
            mcp_repo = AgentMCPRepository(db)
            mcp_config_dict = mcp_repo.get_complete_configuration_for_agent(agent_name)

        # Update welcome config if provided
        welcome_config_data = None
        if body.welcome_config:
            wc = repo.update_welcome_config(
                agent_name=agent_name,
                long_description=body.welcome_config.long_description,
                layout_variant=body.welcome_config.layout_variant,
                sample_prompts_title=body.welcome_config.sample_prompts_title,
                custom_section_description=body.welcome_config.custom_section_description,
                custom_section_button_label=body.welcome_config.custom_section_button_label,
            )
            if wc:
                welcome_config_data = {
                    "long_description": wc.long_description,
                    "layout_variant": wc.layout_variant or "grid",
                    "sample_prompts_title": wc.sample_prompts_title,
                    "custom_section_description": wc.custom_section_description,
                    "custom_section_button_label": wc.custom_section_button_label,
                }
        else:
            # Get existing welcome config
            wc = repo.get_welcome_config(agent_name)
            if wc:
                welcome_config_data = {
                    "long_description": wc.long_description,
                    "layout_variant": wc.layout_variant or "grid",
                    "sample_prompts_title": wc.sample_prompts_title,
                    "custom_section_description": wc.custom_section_description,
                    "custom_section_button_label": wc.custom_section_button_label,
                }

        # Update sample prompts if provided
        if body.sample_prompts is not None:
            repo.replace_sample_prompts(
                agent_name, [p.model_dump() for p in body.sample_prompts]
            )

        # Update quick actions if provided
        if body.quick_actions is not None:
            repo.replace_quick_actions(
                agent_name, [a.model_dump() for a in body.quick_actions]
            )

        # Include sample prompts and quick actions in welcome config response
        if welcome_config_data is not None:
            sample_prompts = repo.get_sample_prompts(agent_name)
            quick_actions = repo.get_quick_actions(agent_name)
            welcome_config_data["sample_prompts"] = [
                {"icon": sp.icon, "text": sp.text, "description": sp.description, "icon_image": sp.icon_image}
                for sp in sample_prompts
            ]
            welcome_config_data["quick_actions"] = [
                {
                    "icon": qa.icon,
                    "icon_image": qa.icon_image,
                    "label": qa.label,
                    "action": qa.action,
                    "action_type": qa.action_type,
                }
                for qa in quick_actions
            ]

        logger.info(f"Updated agent type '{agent_name}' by {username}")
        portal_registry.reload_all()
        return _build_agent_type_response(
            agent_type, prompt_content, mcp_config_dict, welcome_config_data
        )

    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(f"Database error updating agent type {agent_name}: {e}")
        raise HTTPException(status_code=500, detail="Database error")


@router.delete("/{agent_name}", status_code=204)
async def delete_agent_type(
    agent_name: str,
    request: Request,
    hard_delete: bool = False,
    db: Session = Depends(get_session),
):
    """
    Delete an agent type (soft delete by default).

    For hard delete: Also removes all related configurations from:
    - system_prompt_overrides
    - agent_mcp_configurations
    - agent_model_configurations
    - agent_temperature_configurations
    - agent_extended_thinking_configurations
    - user_skill_selections

    Requires superadmin access.
    """
    username, groups = await get_current_user_info(request)
    require_superadmin(groups)

    try:
        repo = AgentTypeDefinitionRepository(db)
        result, related_counts = repo.delete(agent_name, deleted_by=username, hard_delete=hard_delete)

        # Handle not found
        if hard_delete and related_counts:
            if not result:
                raise HTTPException(
                    status_code=404, detail=f"Agent type '{agent_name}' not found"
                )
            # Log cleanup stats
            total_deleted = sum(related_counts.values())
            if total_deleted > 0:
                logger.info(
                    f"Cleaned up {total_deleted} related records for agent "
                    f"'{agent_name}': {related_counts}"
                )
            logger.info(f"Agent type '{agent_name}' hard deleted by {username}")
        else:
            if not result:
                raise HTTPException(
                    status_code=404, detail=f"Agent type '{agent_name}' not found"
                )
            logger.info(f"Agent type '{agent_name}' soft deleted by {username}")

        portal_registry.reload_all()

    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(f"Database error deleting agent type {agent_name}: {e}")
        raise HTTPException(status_code=500, detail="Database error")


@router.post("/{agent_name}/reactivate", response_model=AgentTypeResponse)
async def reactivate_agent_type(
    agent_name: str,
    request: Request,
    db: Session = Depends(get_session),
):
    """
    Reactivate a soft-deleted agent type.

    Requires superadmin access.
    """
    username, groups = await get_current_user_info(request)
    require_superadmin(groups)

    try:
        repo = AgentTypeDefinitionRepository(db)
        agent_type = repo.reactivate(agent_name, reactivated_by=username)

        if not agent_type:
            raise HTTPException(
                status_code=404, detail=f"Agent type '{agent_name}' not found"
            )

        logger.info(f"Reactivated agent type '{agent_name}' by {username}")
        portal_registry.reload_all()
        return _build_agent_type_response(agent_type)

    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(f"Database error reactivating agent type {agent_name}: {e}")
        raise HTTPException(status_code=500, detail="Database error")


# ==================== Sample Prompt Pydantic Models ====================

class SamplePromptUpdateRequest(BaseModel):
    """Request model for updating a sample prompt."""
    icon: str | None = None
    text: str | None = None
    description: str | None = None
    display_order: int | None = None


class SamplePromptResponse(BaseModel):
    """Response model for a sample prompt."""
    id: int
    agent_name: str
    icon: str
    text: str
    description: str
    icon_image: str | None = None
    display_order: int


class SamplePromptListResponse(BaseModel):
    """Response model for listing sample prompts."""
    sample_prompts: list[SamplePromptResponse]
    total: int


# ==================== Quick Action Pydantic Models ====================

class QuickActionUpdateRequest(BaseModel):
    """Request model for updating a quick action."""
    icon: str | None = None
    icon_image: str | None = None
    label: str | None = None
    action: str | None = None
    action_type: str | None = None
    display_order: int | None = None


class QuickActionResponse(BaseModel):
    """Response model for a quick action."""
    id: int
    agent_name: str
    icon: str | None = None
    icon_image: str | None = None
    label: str
    action: str
    action_type: str
    display_order: int


class QuickActionListResponse(BaseModel):
    """Response model for listing quick actions."""
    quick_actions: list[QuickActionResponse]
    total: int


# ==================== Sample Prompt Endpoints ====================

def _build_sample_prompt_response(prompt) -> SamplePromptResponse:
    return SamplePromptResponse(
        id=prompt.id,
        agent_name=prompt.agent_name,
        icon=prompt.icon,
        text=prompt.text,
        description=prompt.description,
        icon_image=prompt.icon_image,
        display_order=prompt.display_order,
    )


def _build_quick_action_response(qa) -> QuickActionResponse:
    return QuickActionResponse(
        id=qa.id,
        agent_name=qa.agent_name,
        icon=qa.icon,
        icon_image=qa.icon_image,
        label=qa.label,
        action=qa.action,
        action_type=qa.action_type,
        display_order=qa.display_order,
    )


@router.get(
    "/{agent_name}/sample-prompts", response_model=SamplePromptListResponse
)
async def list_sample_prompts(
    agent_name: str,
    db: Session = Depends(get_session),
):
    """List all sample prompts for an agent."""
    try:
        repo = AgentTypeDefinitionRepository(db)
        if not repo.exists(agent_name):
            raise HTTPException(
                status_code=404, detail=f"Agent type '{agent_name}' not found"
            )
        prompts = repo.get_sample_prompts(agent_name)
        return SamplePromptListResponse(
            sample_prompts=[_build_sample_prompt_response(p) for p in prompts],
            total=len(prompts),
        )
    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(f"Database error listing sample prompts for {agent_name}: {e}")
        raise HTTPException(status_code=500, detail="Database error")


@router.post(
    "/{agent_name}/sample-prompts",
    response_model=SamplePromptResponse,
    status_code=201,
)
async def create_sample_prompt(
    agent_name: str,
    body: SamplePromptCreateRequest,
    request: Request,
    db: Session = Depends(get_session),
):
    """Create a new sample prompt for an agent. Requires superadmin access."""
    username, groups = await get_current_user_info(request)
    require_superadmin(groups)

    try:
        repo = AgentTypeDefinitionRepository(db)
        if not repo.exists(agent_name):
            raise HTTPException(
                status_code=404, detail=f"Agent type '{agent_name}' not found"
            )
        prompt = repo.create_sample_prompt(
            agent_name=agent_name,
            icon=body.icon,
            text=body.text,
            description=body.description,
            display_order=body.display_order,
        )
        logger.info(f"Created sample prompt for '{agent_name}' by {username}")
        return _build_sample_prompt_response(prompt)
    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(f"Database error creating sample prompt for {agent_name}: {e}")
        raise HTTPException(status_code=500, detail="Database error")


@router.put(
    "/{agent_name}/sample-prompts/{prompt_id}",
    response_model=SamplePromptResponse,
)
async def update_sample_prompt(
    agent_name: str,
    prompt_id: int,
    body: SamplePromptUpdateRequest,
    request: Request,
    db: Session = Depends(get_session),
):
    """Update a sample prompt. Requires superadmin access."""
    username, groups = await get_current_user_info(request)
    require_superadmin(groups)

    try:
        repo = AgentTypeDefinitionRepository(db)
        prompt = repo.update_sample_prompt(
            prompt_id=prompt_id,
            icon=body.icon,
            text=body.text,
            description=body.description,
            display_order=body.display_order,
        )
        if not prompt:
            raise HTTPException(
                status_code=404, detail=f"Sample prompt {prompt_id} not found"
            )
        logger.info(
            f"Updated sample prompt {prompt_id} for '{agent_name}' by {username}"
        )
        return _build_sample_prompt_response(prompt)
    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(f"Database error updating sample prompt {prompt_id}: {e}")
        raise HTTPException(status_code=500, detail="Database error")


@router.delete("/{agent_name}/sample-prompts/{prompt_id}", status_code=204)
async def delete_sample_prompt(
    agent_name: str,
    prompt_id: int,
    request: Request,
    db: Session = Depends(get_session),
):
    """Delete a sample prompt. Requires superadmin access."""
    username, groups = await get_current_user_info(request)
    require_superadmin(groups)

    try:
        repo = AgentTypeDefinitionRepository(db)
        if not repo.delete_sample_prompt(prompt_id):
            raise HTTPException(
                status_code=404, detail=f"Sample prompt {prompt_id} not found"
            )
        logger.info(
            f"Deleted sample prompt {prompt_id} for '{agent_name}' by {username}"
        )
    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(f"Database error deleting sample prompt {prompt_id}: {e}")
        raise HTTPException(status_code=500, detail="Database error")


@router.put(
    "/{agent_name}/sample-prompts",
    response_model=SamplePromptListResponse,
)
async def replace_sample_prompts(
    agent_name: str,
    body: list[SamplePromptCreateRequest],
    request: Request,
    db: Session = Depends(get_session),
):
    """Replace all sample prompts for an agent. Requires superadmin access."""
    username, groups = await get_current_user_info(request)
    require_superadmin(groups)

    try:
        repo = AgentTypeDefinitionRepository(db)
        if not repo.exists(agent_name):
            raise HTTPException(
                status_code=404, detail=f"Agent type '{agent_name}' not found"
            )
        prompts = repo.replace_sample_prompts(
            agent_name, [p.model_dump() for p in body]
        )
        logger.info(
            f"Replaced {len(prompts)} sample prompts for '{agent_name}' by {username}"
        )
        return SamplePromptListResponse(
            sample_prompts=[_build_sample_prompt_response(p) for p in prompts],
            total=len(prompts),
        )
    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(f"Database error replacing sample prompts for {agent_name}: {e}")
        raise HTTPException(status_code=500, detail="Database error")


@router.post("/{agent_name}/sample-prompts/{prompt_id}/icon")
async def upload_sample_prompt_icon(
    agent_name: str,
    prompt_id: int,
    file: UploadFile,
    request: Request,
    db: Session = Depends(get_session),
):
    """Upload or replace an icon image for a sample prompt. Requires tile admin or superadmin access."""
    username, groups = await get_current_user_info(request)
    if not is_tile_admin(username, groups, agent_name) and not is_superadmin(groups):
        raise HTTPException(status_code=403, detail="Tile admin or superadmin access required")

    try:
        from app.services.sample_prompt_icon_service import SamplePromptIconService

        base_url = str(request.base_url).rstrip("/")
        result = await SamplePromptIconService.upload_icon(
            file, agent_name, prompt_id, username, db, base_url=base_url
        )
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to upload sample prompt icon for '{agent_name}' prompt {prompt_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to upload icon")


@router.delete("/{agent_name}/sample-prompts/{prompt_id}/icon", status_code=204)
async def delete_sample_prompt_icon(
    agent_name: str,
    prompt_id: int,
    request: Request,
    db: Session = Depends(get_session),
):
    """Delete a sample prompt's icon image. Requires tile admin or superadmin access."""
    username, groups = await get_current_user_info(request)
    if not is_tile_admin(username, groups, agent_name) and not is_superadmin(groups):
        raise HTTPException(status_code=403, detail="Tile admin or superadmin access required")

    try:
        from app.services.sample_prompt_icon_service import SamplePromptIconService

        SamplePromptIconService.delete_icon(prompt_id, username, db)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete sample prompt icon for '{agent_name}' prompt {prompt_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to delete icon")


# ==================== Quick Action Endpoints ====================

@router.get(
    "/{agent_name}/quick-actions", response_model=QuickActionListResponse
)
async def list_quick_actions(
    agent_name: str,
    db: Session = Depends(get_session),
):
    """List all quick actions for an agent."""
    try:
        repo = AgentTypeDefinitionRepository(db)
        if not repo.exists(agent_name):
            raise HTTPException(
                status_code=404, detail=f"Agent type '{agent_name}' not found"
            )
        actions = repo.get_quick_actions(agent_name)
        return QuickActionListResponse(
            quick_actions=[_build_quick_action_response(a) for a in actions],
            total=len(actions),
        )
    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(f"Database error listing quick actions for {agent_name}: {e}")
        raise HTTPException(status_code=500, detail="Database error")


@router.post(
    "/{agent_name}/quick-actions",
    response_model=QuickActionResponse,
    status_code=201,
)
async def create_quick_action(
    agent_name: str,
    body: QuickActionCreateRequest,
    request: Request,
    db: Session = Depends(get_session),
):
    """Create a new quick action for an agent. Requires superadmin access."""
    username, groups = await get_current_user_info(request)
    require_superadmin(groups)

    try:
        repo = AgentTypeDefinitionRepository(db)
        if not repo.exists(agent_name):
            raise HTTPException(
                status_code=404, detail=f"Agent type '{agent_name}' not found"
            )
        qa = repo.create_quick_action(
            agent_name=agent_name,
            icon=body.icon,
            icon_image=body.icon_image,
            label=body.label,
            action=body.action,
            action_type=body.action_type,
            display_order=body.display_order,
        )
        logger.info(f"Created quick action for '{agent_name}' by {username}")
        return _build_quick_action_response(qa)
    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(f"Database error creating quick action for {agent_name}: {e}")
        raise HTTPException(status_code=500, detail="Database error")


@router.put(
    "/{agent_name}/quick-actions/{action_id}",
    response_model=QuickActionResponse,
)
async def update_quick_action(
    agent_name: str,
    action_id: int,
    body: QuickActionUpdateRequest,
    request: Request,
    db: Session = Depends(get_session),
):
    """Update a quick action. Requires superadmin access."""
    username, groups = await get_current_user_info(request)
    require_superadmin(groups)

    try:
        repo = AgentTypeDefinitionRepository(db)
        qa = repo.update_quick_action(
            action_id=action_id,
            icon=body.icon,
            icon_image=body.icon_image,
            label=body.label,
            action=body.action,
            action_type=body.action_type,
            display_order=body.display_order,
        )
        if not qa:
            raise HTTPException(
                status_code=404, detail=f"Quick action {action_id} not found"
            )
        logger.info(
            f"Updated quick action {action_id} for '{agent_name}' by {username}"
        )
        return _build_quick_action_response(qa)
    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(f"Database error updating quick action {action_id}: {e}")
        raise HTTPException(status_code=500, detail="Database error")


@router.delete("/{agent_name}/quick-actions/{action_id}", status_code=204)
async def delete_quick_action(
    agent_name: str,
    action_id: int,
    request: Request,
    db: Session = Depends(get_session),
):
    """Delete a quick action. Requires superadmin access."""
    username, groups = await get_current_user_info(request)
    require_superadmin(groups)

    try:
        repo = AgentTypeDefinitionRepository(db)
        if not repo.delete_quick_action(action_id):
            raise HTTPException(
                status_code=404, detail=f"Quick action {action_id} not found"
            )
        logger.info(
            f"Deleted quick action {action_id} for '{agent_name}' by {username}"
        )
    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(f"Database error deleting quick action {action_id}: {e}")
        raise HTTPException(status_code=500, detail="Database error")


@router.put(
    "/{agent_name}/quick-actions",
    response_model=QuickActionListResponse,
)
async def replace_quick_actions(
    agent_name: str,
    body: list[QuickActionCreateRequest],
    request: Request,
    db: Session = Depends(get_session),
):
    """Replace all quick actions for an agent. Requires superadmin access."""
    username, groups = await get_current_user_info(request)
    require_superadmin(groups)

    try:
        repo = AgentTypeDefinitionRepository(db)
        if not repo.exists(agent_name):
            raise HTTPException(
                status_code=404, detail=f"Agent type '{agent_name}' not found"
            )
        actions = repo.replace_quick_actions(
            agent_name, [a.model_dump() for a in body]
        )
        logger.info(
            f"Replaced {len(actions)} quick actions for '{agent_name}' by {username}"
        )
        return QuickActionListResponse(
            quick_actions=[_build_quick_action_response(a) for a in actions],
            total=len(actions),
        )
    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(f"Database error replacing quick actions for {agent_name}: {e}")
        raise HTTPException(status_code=500, detail="Database error")


@router.post("/{agent_name}/quick-actions/{action_id}/icon")
async def upload_quick_action_icon(
    agent_name: str,
    action_id: int,
    file: UploadFile,
    request: Request,
    db: Session = Depends(get_session),
):
    """Upload or replace an icon image for a quick action. Requires tile admin or superadmin access."""
    username, groups = await get_current_user_info(request)
    if not is_tile_admin(username, groups, agent_name) and not is_superadmin(groups):
        raise HTTPException(status_code=403, detail="Tile admin or superadmin access required")

    try:
        from app.services.quick_action_icon_service import QuickActionIconService

        base_url = str(request.base_url).rstrip("/")
        result = await QuickActionIconService.upload_icon(
            file, agent_name, action_id, username, db, base_url=base_url
        )
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to upload quick action icon for '{agent_name}' action {action_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to upload icon")


@router.delete("/{agent_name}/quick-actions/{action_id}/icon", status_code=204)
async def delete_quick_action_icon(
    agent_name: str,
    action_id: int,
    request: Request,
    db: Session = Depends(get_session),
):
    """Delete a quick action's icon image. Requires tile admin or superadmin access."""
    username, groups = await get_current_user_info(request)
    if not is_tile_admin(username, groups, agent_name) and not is_superadmin(groups):
        raise HTTPException(status_code=403, detail="Tile admin or superadmin access required")

    try:
        from app.services.quick_action_icon_service import QuickActionIconService

        QuickActionIconService.delete_icon(action_id, username, db)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete quick action icon for '{agent_name}' action {action_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to delete icon")


# ==================== Export Endpoints ====================


@router.get("/{agent_name}/export-conversations")
async def export_agent_conversations(
    agent_name: str,
    request: Request,
    db: Session = Depends(get_session),
):
    """
    Export all conversation history for an agent type as a zipped JSON file.

    Returns a ZIP containing a single JSON file with sessions and their
    messages inline. Each session includes its messages (decrypted) ordered
    by timestamp.

    Includes sub-agent sessions (linked via parent_session_id).
    Requires superadmin or tile admin access for the agent.
    """
    username, groups = await get_current_user_info(request)
    # Only tile admins can export conversations for tiles that have sensitive data.
    exclude_global_admin = should_redact_conversation_messages_for(agent_name)
    logger.debug(f"exclude_global_admin: {exclude_global_admin}")
    if not is_tile_admin(username, groups, agent_name, exclude_global_admin=exclude_global_admin):
        raise HTTPException(status_code=403, detail="Tile admin or global admin access required")

    try:
        from app.storage.models import ADKSession, ConversationMessage as ConversationMessageModel
        from app.utils.conversation_utils import try_decrypt_content

        repo = AgentTypeDefinitionRepository(db)
        if not repo.exists(agent_name):
            raise HTTPException(
                status_code=404, detail=f"Agent type '{agent_name}' not found"
            )

        # Step 1: Get all sessions for this agent
        sessions = db.query(ADKSession).filter(ADKSession.app == agent_name).all()
        all_session_ids = {s.session_id for s in sessions}
        all_sessions = list(sessions)

        # Step 2: Recursively find sub-agent sessions via parent_session_id
        new_ids = set(all_session_ids)
        while new_ids:
            child_sessions = (
                db.query(ADKSession)
                .filter(ADKSession.parent_session_id.in_(new_ids))
                .all()
            )
            new_ids = set()
            for cs in child_sessions:
                if cs.session_id not in all_session_ids:
                    all_session_ids.add(cs.session_id)
                    all_sessions.append(cs)
                    new_ids.add(cs.session_id)

        # Step 3: Get all messages for collected sessions and decrypt
        messages_by_session = {}
        if all_session_ids:
            db_messages = (
                db.query(ConversationMessageModel)
                .filter(ConversationMessageModel.session_id.in_(all_session_ids))
                .order_by(
                    ConversationMessageModel.session_id,
                    ConversationMessageModel.timestamp,
                )
                .all()
            )
            for msg in db_messages:
                decrypted_content = try_decrypt_content(
                    msg.content, msg.user_id, context=f"export session {msg.session_id}"
                )
                messages_by_session.setdefault(msg.session_id, []).append({
                    "id": msg.id,
                    "session_id": msg.session_id,
                    "user_id": msg.user_id,
                    "role": msg.role,
                    "content": decrypted_content,
                    "timestamp": str(msg.timestamp) if msg.timestamp else None,
                    "token_count": msg.token_count,
                    "message_type": msg.message_type,
                    "created_at": str(msg.created_at) if msg.created_at else None,
                })

        # Step 4: Build JSON with sessions and their messages
        export_data = []
        for s in all_sessions:
            export_data.append({
                "id": s.id,
                "session_id": s.session_id,
                "app_name": s.app_name,
                "app": s.app,
                "user_id": s.user_id,
                "conversation_title": s.conversation_title,
                "cumulative_token_count": s.cumulative_token_count,
                "summarization_count": s.summarization_count,
                "current_thread_id": s.current_thread_id,
                "parent_session_id": s.parent_session_id,
                "created_at": str(s.created_at) if s.created_at else None,
                "last_update_time": str(s.last_update_time) if s.last_update_time else None,
                "messages": messages_by_session.get(s.session_id, []),
            })

        json_content = json.dumps(export_data, ensure_ascii=False, indent=2)
        date_str = datetime.utcnow().strftime("%Y%m%d")
        json_filename = f"{agent_name}_conversations_{date_str}.json"
        zip_filename = f"{agent_name}_conversations_{date_str}.zip"

        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(json_filename, json_content)
        zip_buffer.seek(0)

        return StreamingResponse(
            zip_buffer,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{zip_filename}"'},
        )

    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(f"Database error exporting conversations for {agent_name}: {e}")
        raise HTTPException(status_code=500, detail="Database error")


# ==================== Icon Upload Endpoints ====================


@router.post("/{agent_name}/icon")
async def upload_agent_icon(
    agent_name: str,
    file: UploadFile,
    request: Request,
    db: Session = Depends(get_session),
):
    """Upload or replace an agent's icon. Requires superadmin access."""
    username, groups = await get_current_user_info(request)
    require_superadmin(groups)

    try:
        from app.services.agent_icon_service import AgentIconService

        base_url = str(request.base_url).rstrip("/")
        result = await AgentIconService.upload_icon(file, agent_name, username, db, base_url=base_url)
        portal_registry.reload_all()
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to upload icon for '{agent_name}': {e}")
        raise HTTPException(status_code=500, detail="Failed to upload icon")


@router.delete("/{agent_name}/icon", status_code=204)
async def delete_agent_icon(
    agent_name: str,
    request: Request,
    db: Session = Depends(get_session),
):
    """Delete an agent's icon. Requires superadmin access."""
    username, groups = await get_current_user_info(request)
    require_superadmin(groups)

    try:
        from app.services.agent_icon_service import AgentIconService

        AgentIconService.delete_icon(agent_name, username, db)
        portal_registry.reload_all()
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete icon for '{agent_name}': {e}")
        raise HTTPException(status_code=500, detail="Failed to delete icon")



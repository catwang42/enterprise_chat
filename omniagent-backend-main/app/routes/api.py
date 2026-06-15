"""
FastAPI routes for the analytics portal API endpoints.

This module contains API routes for user authentication, conversation management,
agent interactions, and health checking.
"""

from fastapi import APIRouter

from app.routes.adk_agent import adk_agent_router, visualization_router
from app.routes.chat_data_agent import chat_data_agent_router
from app.routes.chat_replay_url import router as chat_replay_url_router
from app.routes.comms_compass import router as comms_compass_router
from app.routes.compass_url import router as compass_url_router
from app.routes.conversation import conversation_router
from app.routes.dashboard_tiles import router as dashboard_tiles_router
from app.routes.extended_thinking_selection import (
    router as extended_thinking_selection_router,
)
from app.routes.funnelytics import router as funnelytics_router
from app.routes.benchmark_url import router as benchmark_url_router
from app.routes.mcp import mcp_router
from app.routes.monte import router as monte_router
from app.routes.message_banner import router as message_banner_router
from app.routes.model_selection import router as model_selection_router
from app.routes.qualisight import router as qualisight_router
from app.routes.session import session_router
from app.routes.system_prompts import router as system_prompts_router
from app.routes.temperature_selection import router as temperature_selection_router
from app.routes.top40 import router as top40_router
from app.routes.unified_selection import router as unified_selection_router
from app.routes.user_files import router as user_files_router
from app.routes.user_rules import router as user_rules_router
from app.routes.vault import vault_router

# Create the API router
router = APIRouter()

# Include all sub-routers
router.include_router(router=adk_agent_router, tags=["ADK Agent"])
router.include_router(router=chat_data_agent_router, tags=["Data Agent"])
router.include_router(router=visualization_router, tags=["Visualization"])
router.include_router(router=session_router, tags=["Session"])
router.include_router(router=conversation_router, tags=["Conversation"])
router.include_router(router=vault_router, tags=["Vault"])
router.include_router(router=user_rules_router, tags=["User Rules"])
router.include_router(router=system_prompts_router, tags=["System Prompts"])
router.include_router(router=model_selection_router, tags=["Model Selection"])
router.include_router(router=temperature_selection_router, tags=["Temperature Selection"])
router.include_router(router=extended_thinking_selection_router, tags=["Extended Thinking Selection"])
router.include_router(router=unified_selection_router, tags=["Unified Selection"])
router.include_router(router=user_files_router, prefix="/user-files", tags=["User Files"])
router.include_router(router=mcp_router, tags=["MCP"])
router.include_router(router=funnelytics_router, tags=["Funnelytics"])
router.include_router(router=qualisight_router, tags=["QualiSight"])
router.include_router(router=top40_router, tags=["Top40"])
router.include_router(router=comms_compass_router, tags=["Comms Compass"])
router.include_router(router=compass_url_router, tags=["Compass URL"])
router.include_router(router=chat_replay_url_router, tags=["Chat Replay URL"])
router.include_router(router=benchmark_url_router, tags=["Enterprise Bench URL"])
router.include_router(router=message_banner_router, tags=["Message Banner"])
router.include_router(router=dashboard_tiles_router, tags=["Dashboard Tiles"])
router.include_router(router=monte_router, tags=["Monte"])

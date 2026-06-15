import asyncio
import os
import time
from pathlib import Path
from urllib.parse import urlsplit

import ddtrace
import toml
from datadog import initialize
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from llm_kit.middleware import DatadogMetricMiddleware
from llm_kit.util.otel.instrumentor import OTELInstrumentor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from starlette.middleware.sessions import SessionMiddleware

from app.agents.mcp_selector import mcp_router
from app.apps.non_chat.top40.scheduler import create_topx_scheduler_tasks
from app.core.config import app_config, logger
from app.routes.adk_agent import visualization_router
from app.routes.agent_icons import quick_action_icons_router, sample_prompt_icons_router
from app.routes.agent_icons import router as agent_icons_router
from app.routes.agent_types import router as agent_types_router
from app.routes.api import router
from app.routes.atlassian_oauth import router as atlassian_oauth_router
from app.routes.brick_ui import brick_ui_router
from app.routes.clear_glean_cache import router as clear_glean_cache_router
from app.routes.clear_pdw_redshift_cache import (
    router as clear_pdw_redshift_cache_router,
)
from app.routes.conversation import conversation_router
from app.routes.database_health import database_health_router
from app.routes.energon import router as energon_router
from app.routes.evals import evals_router
from app.routes.file_types import router as file_types_router
from app.routes.funnelytics import router as funnelytics_router
from app.routes.gitlab_mcp_oauth import router as gitlab_mcp_oauth_router
from app.routes.corp_gws_mcp_oauth import router as corp_gws_mcp_oauth_router
from app.routes.glean_oauth import router as glean_oauth_router
from app.routes.google_drive import router as google_drive_router
from app.routes.google_oauth import router as google_oauth_router
from app.routes.health_check import health_check_router
from app.routes.monte import router as monte_router
from app.routes.oidc import oidc_router
from app.routes.pdw_redshift_oauth import router as pdw_redshift_oauth_router
from app.routes.redis_health import redis_health_router
from app.routes.resource_health import resource_health_router
from app.routes.skills_registry import skills_registry_router
from app.routes.skills_selection import skills_selection_router
from app.routes.slack import slack_router, start_socket_mode
from app.routes.slack_auth import slack_auth_router
from app.routes.slack_mcp_oauth import router as slack_mcp_oauth_router
from app.routes.veritas import router as veritas_router
from app.routes.veritas_sources import router as veritas_sources_router
from app.routes.google_drive import router as google_drive_router
from app.routes.google_oauth import router as google_oauth_router
from app.routes.glean_oauth import router as glean_oauth_router
from app.routes.clear_glean_cache import router as clear_glean_cache_router
from app.routes.pdw_redshift_oauth import router as pdw_redshift_oauth_router
from app.routes.clear_pdw_redshift_cache import router as clear_pdw_redshift_cache_router
from app.routes.atlassian_oauth import router as atlassian_oauth_router
from app.routes.gitlab_mcp_oauth import router as gitlab_mcp_oauth_router
from app.routes.health_check import health_check_router
from app.routes.skills_registry import skills_registry_router
from app.routes.skills_selection import skills_selection_router
from app.routes.portal_skills import portal_skills_router
from app.routes.agent_icons import router as agent_icons_router, sample_prompt_icons_router, quick_action_icons_router
from app.routes.agent_types import router as agent_types_router
from app.routes.yaml_configs import router as yaml_configs_router
from app.storage.connection import engine, initialize_database_tables

# Global cleanup task handle
_cleanup_task: asyncio.Task | None = None
# Global TopX scheduler task handles (managed as a list)
_topx_tasks: list = []
# Global Slack Socket Mode task handle
_socket_mode_task: asyncio.Task | None = None
# Reaper for zombie chat turns (stuck at chat_status='running' after process death)
_chat_reaper_task: asyncio.Task | None = None


async def run_cleanup_cycle() -> dict:
    """Run one complete cleanup cycle every 12 hours."""
    start_time = time.time()
    cleanup_stats = {
        "cache_entries_removed": 0,
        "stale_sessions_removed": 0,
        "oidc_cache_cleared": False,
        "cycle_duration_seconds": 0
    }

    logger.info("🧹 Starting 12-hour cleanup cycle...")

    try:
        # 1. Cleanup expired extended thinking cache entries
        cleanup_stats["cache_entries_removed"] = await cleanup_extended_thinking_cache()

        # 2. Cleanup stale funnelytics query sessions
        cleanup_stats["stale_sessions_removed"] = await cleanup_stale_sessions()

        # 3. Cleanup OIDC caches
        cleanup_stats["oidc_cache_cleared"] = await cleanup_oidc_caches()

        # 4. Force garbage collection for HTTP connections
        import gc
        gc.collect()

    except Exception as e:
        logger.error(f"❌ Error during cleanup cycle: {e}")

    cleanup_stats["cycle_duration_seconds"] = round(time.time() - start_time, 2)
    logger.info(f"🧹 Cleanup cycle completed in {cleanup_stats['cycle_duration_seconds']}s: {cleanup_stats}")

    return cleanup_stats


async def cleanup_extended_thinking_cache() -> int:
    """Clean up expired extended thinking cache entries."""
    try:
        from app.streaming.extended_thinking import cleanup_cache, get_cache_stats

        before_stats = get_cache_stats()
        cleanup_cache()  # This removes expired entries
        after_stats = get_cache_stats()

        removed = before_stats["total_entries"] - after_stats["total_entries"]
        if removed > 0:
            logger.info(f"🧹 Removed {removed} expired extended thinking cache entries")
        return removed
    except Exception as e:
        logger.error(f"❌ Extended thinking cache cleanup failed: {e}")
        return 0


async def cleanup_stale_sessions() -> int:
    """Clean up stale funnelytics query sessions older than 4 hours."""
    try:
        from app.routes.funnelytics import active_queries

        current_time = time.time()
        # Remove sessions older than 4 hours (14400 seconds)
        stale_sessions = [
            sid for sid, data in active_queries.items()
            if current_time - data.get("timestamp", 0) > 14400
        ]

        for sid in stale_sessions:
            del active_queries[sid]

        if stale_sessions:
            logger.info(f"🧹 Removed {len(stale_sessions)} stale query sessions")
        return len(stale_sessions)
    except Exception as e:
        logger.error(f"❌ Stale session cleanup failed: {e}")
        return 0


async def cleanup_oidc_caches() -> bool:
    """Clean up OIDC auth manager caches older than 2 hours."""
    try:
        from app.routes.oidc import oidc_auth_manager

        # Clear cache entries older than 2 hours (7200 seconds)
        if hasattr(oidc_auth_manager, "_cache"):
            current_time = time.time()
            initial_count = len(oidc_auth_manager._cache)

            expired_keys = [
                key for key, (data, timestamp) in oidc_auth_manager._cache.items()
                if current_time - timestamp > 7200
            ]

            for key in expired_keys:
                del oidc_auth_manager._cache[key]

            if expired_keys:
                logger.info(f"🧹 Removed {len(expired_keys)} expired OIDC cache entries")

            return len(expired_keys) > 0
    except Exception as e:
        logger.error(f"❌ OIDC cache cleanup failed: {e}")
        return False


async def periodic_cleanup_loop():
    """Main cleanup loop that runs every 12 hours."""
    # Wait 12 hours = 43200 seconds
    cleanup_interval = 43200

    while True:
        try:
            # Wait 12 hours between cleanup cycles
            await asyncio.sleep(cleanup_interval)

            # Run the actual cleanup
            await run_cleanup_cycle()

        except asyncio.CancelledError:
            logger.info("🧹 Periodic cleanup task cancelled")
            break
        except Exception as e:
            logger.error(f"❌ Cleanup loop error: {e}")
            # Wait 1 hour before retry on error
            await asyncio.sleep(3600)





def get_app() -> FastAPI:
    project_metadata = toml.load("pyproject.toml")["tool"]["poetry"]
    logger.info("Starting FastAPI app")
    app = FastAPI(
        title=project_metadata["name"],
        version=project_metadata["version"],
        description=project_metadata["description"],
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
    )
    logger.info("Including router")
    app.include_router(router, prefix="/api")
    logger.info("Including visualization router")
    app.include_router(visualization_router, prefix="/api")
    logger.info("Including conversation router")
    app.include_router(conversation_router, prefix="/api")
    logger.info("Including health check router")
    app.include_router(health_check_router)
    logger.info(f"Including OIDC router for auth mode: {app_config.auth_mode}")
    app.include_router(oidc_router)
    logger.info("Including Google OAuth router")
    app.include_router(google_oauth_router)
    logger.info("Including Glean OAuth router")
    app.include_router(glean_oauth_router)
    logger.info("Including Glean cache clear router")
    app.include_router(clear_glean_cache_router)
    logger.info("Including Atlassian OAuth router")
    app.include_router(atlassian_oauth_router)

    app.include_router(gitlab_mcp_oauth_router)
    logger.info("Including Google Workspace MCP OAuth router")
    app.include_router(corp_gws_mcp_oauth_router)
    logger.info("Including PDW Redshift OAuth router")
    app.include_router(pdw_redshift_oauth_router)
    logger.info("Including PDW Redshift cache clear router")
    app.include_router(clear_pdw_redshift_cache_router)
    logger.info("Including Google Drive router")
    app.include_router(google_drive_router)
    logger.info("⚡ [Marketing AI - Energon] Including Energon router")
    app.include_router(energon_router, prefix="/api")
    logger.info("Including Funnelytics router")
    app.include_router(funnelytics_router)
    app.include_router(monte_router, prefix="/api")
    app.include_router(veritas_router, prefix="/api")
    app.include_router(veritas_sources_router, prefix="/api")
    logger.info("Including Redis Health router")
    app.include_router(redis_health_router, prefix="/api")
    logger.info("Including Database Health router")
    app.include_router(database_health_router, prefix="/api")
    logger.info("Including Resource Health router")
    app.include_router(resource_health_router, prefix="/api")
    logger.info("Including MCP router")
    app.include_router(mcp_router, prefix="/api")
    logger.info("Including Skills Registry router")
    app.include_router(skills_registry_router, prefix="/api")
    logger.info("Including Skills Selection router")
    app.include_router(skills_selection_router, prefix="/api")
    logger.info("Including Portal Skills router")
    app.include_router(portal_skills_router, prefix="/api")
    logger.info("Including File Types router")
    app.include_router(file_types_router)
    logger.info("Including Agent Types router")
    app.include_router(agent_types_router, prefix="/api")
    logger.info("Including YAML Configs router")
    app.include_router(yaml_configs_router, prefix="/api")
    logger.info("Including Agent Icons router")
    app.include_router(agent_icons_router, prefix="/api")
    logger.info("Including Sample Prompt Icons router")
    app.include_router(sample_prompt_icons_router, prefix="/api")
    logger.info("Including Quick Action Icons router")
    app.include_router(quick_action_icons_router, prefix="/api")
    logger.info("Including Evals router")
    app.include_router(evals_router, prefix="/api")
    logger.info("Including Brick UI router")
    app.include_router(brick_ui_router, prefix="/api")
    logger.info("Including Slack router")
    app.include_router(slack_router)
    logger.info("Including Slack Auth router")
    app.include_router(slack_auth_router)
    logger.info("Including Slack MCP OAuth router")
    app.include_router(slack_mcp_oauth_router)

    # Initialize database tables if they don't exist (needed for production deployment)
    initialization_success = initialize_database_tables()
    if not initialization_success:
        logger.warning("Database table initialization had issues, but continuing startup")

    # Configure CORS first (should be early in middleware stack)
    def _extract_origin(url: str) -> str:
        try:
            if not url:
                return ""
            parts = urlsplit(url)
            if not parts.scheme or not parts.netloc:
                return ""
            return f"{parts.scheme}://{parts.netloc}"
        except Exception:
            return ""

    allowed_origins = set()
    # Prefer explicit frontend URL if configured
    if getattr(app_config, "frontend_url", ""):
        origin = _extract_origin(app_config.frontend_url) or app_config.frontend_url
        if origin:
            allowed_origins.add(origin)
    # Fallback to auth login redirect base origin
    if app_config.auth_login_redirect:
        origin = _extract_origin(app_config.auth_login_redirect)
        if origin:
            allowed_origins.add(origin)
    # Common localhost origins for development
    if app_config.is_dev():
        allowed_origins.update({
            "https://localhost",
            "https://localhost:443",
            "https://127.0.0.1",
            "https://127.0.0.1:443",
            "https://omniagent-web.example.dev",
        })

    app.add_middleware(
        CORSMiddleware,
        allow_origins=sorted(o for o in allowed_origins if o),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Add session middleware for OAuth state management only
    # Uses a separate cookie name to avoid conflicts with JWT auth-token
    app.add_middleware(
        SessionMiddleware,
        secret_key=app_config.session_secret_key,
        https_only=not app_config.is_dev(),
        same_site="lax",
        session_cookie="oauth-session",  # Different from auth-token
    )

    logger.info("Adding Datadog metric middleware")
    # Add Datadog metric middleware for tracing the metrics for API endpoints
    app.add_middleware(DatadogMetricMiddleware)

    # Add the static plots directory
    static_plots_path = Path("app/static/plots").resolve()
    static_plots_path.mkdir(parents=True, exist_ok=True)
    # Ensure directory exists
    app.mount("/static/plots", StaticFiles(directory=static_plots_path), name="static_plots")


    # Add application lifecycle handlers for proper resource cleanup
    @app.on_event("startup")
    async def startup_event():
        """Application startup handler."""
        global _cleanup_task, _topx_tasks, _socket_mode_task, _chat_reaper_task

        # Start periodic cleanup task (only in production/staging/development for testing)
        if app_config.environment in ["dev", "stg", "prd"]:
            _cleanup_task = asyncio.create_task(periodic_cleanup_loop())
            logger.info("🧹 Periodic cleanup task started (runs every 12 hours)")

            # Start all TopX scheduler tasks (Midas refresh, snapshot, monthly refresh, reminders)
            _topx_tasks = create_topx_scheduler_tasks()
            logger.info("📊 [TopX] All scheduler tasks started (Midas refresh, snapshot, monthly refresh, reminders)")

            # Slack Socket Mode task
            _socket_mode_task = asyncio.create_task(start_socket_mode())
            logger.info("Slack Socket Mode task started")

            # Reaper for zombie chat turns
            from app.streaming.chat_reaper import chat_reaper_loop
            _chat_reaper_task = asyncio.create_task(chat_reaper_loop())
            logger.info("🧟 Chat reaper task started")
        else:
            logger.info("🧹 Periodic cleanup disabled in this environment")
            logger.info("📊 [TopX] All scheduler tasks disabled in this environment")

        logger.info("🚀 Application startup - database connection pool initialized")

    @app.on_event("shutdown")
    async def shutdown_event():
        """Application shutdown handler - cleanup resources to prevent memory leaks."""
        global _cleanup_task, _topx_tasks, _socket_mode_task, _chat_reaper_task
        logger.info("🛑 Application shutdown - cleaning up resources...")

        # Stop the chat reaper
        if _chat_reaper_task:
            _chat_reaper_task.cancel()
            try:
                await _chat_reaper_task
            except asyncio.CancelledError:
                pass
            logger.info("✅ Chat reaper task stopped")

        # Stop periodic cleanup task
        if _cleanup_task:
            _cleanup_task.cancel()
            try:
                await _cleanup_task
            except asyncio.CancelledError:
                pass
            logger.info("✅ Periodic cleanup task stopped")

        # Stop all TopX scheduler tasks
        for task in _topx_tasks:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        if _topx_tasks:
            logger.info("✅ [TopX] All scheduler tasks stopped")

        # Cancel any in-flight detached chat turns. Their CancelledError path
        # inside StreamingManager.create_event_stream persists partial output
        # and flips chat_status to 'cancelled'. Bounded by a total-wait
        # timeout so a wedged MCP close can't eat the k8s grace period —
        # if a task exceeds the budget, the reaper will flip its row to
        # 'cancelled' on the next replica's next tick.
        try:
            from app.streaming import chat_registry
            in_flight = chat_registry.all_chats()
            for chat in in_flight:
                chat.task.cancel()
            if in_flight:
                try:
                    await asyncio.wait_for(
                        asyncio.gather(
                            *[chat.task for chat in in_flight],
                            return_exceptions=True,
                        ),
                        timeout=10,
                    )
                    logger.info("✅ Cancelled %d in-flight chat turn(s)", len(in_flight))
                except asyncio.TimeoutError:
                    stuck = [c.session_id for c in in_flight if not c.task.done()]
                    logger.warning(
                        "⚠️ Shutdown timeout: %d chat turn(s) did not finish cancelling in 10s (sessions: %s); reaper will clean up",
                        len(stuck),
                        stuck,
                    )
        except Exception as e:
            logger.error("❌ Error cancelling in-flight chat turns: %s", e)

        # Stop Slack Socket Mode task (releases Redis leader lock immediately)
        if _socket_mode_task:
            _socket_mode_task.cancel()
            try:
                await _socket_mode_task
            except asyncio.CancelledError:
                pass
            logger.info("✅ Slack Socket Mode task stopped")

        try:
            # Dispose of database connection pool
            if engine:
                engine.dispose()
                logger.info("✅ Database connection pool disposed")
        except Exception as e:
            logger.error("❌ Error disposing database connection pool: %s", e)

        try:
            # Cleanup session Redis connections
            from app.utils.session_manager import cleanup_session_redis_connections
            cleanup_session_redis_connections()
            logger.info("✅ Session Redis connections cleaned up")
        except Exception as e:
            logger.error("❌ Error cleaning up session Redis connections: %s", e)

        # Note: llm-kit's OidcManager doesn't have a close() method
        # OIDC auth manager cleanup is handled by the underlying Redis connections

        try:
            # Cleanup global extended thinking cache
            from app.streaming.extended_thinking import clear_cache
            clear_cache()
            logger.info("✅ Global extended thinking cache cleared")
        except Exception as e:
            logger.error("❌ Error clearing global cache: %s", e)

        try:
            # Cleanup active queries in funnelytics
            from app.routes.funnelytics import active_queries
            query_count = len(active_queries)
            active_queries.clear()
            logger.info(f"✅ Cleared {query_count} active funnelytics queries")
        except Exception as e:
            logger.error("❌ Error clearing active queries: %s", e)

        # Note: Other Redis connections (cache_service.py) are handled by individual cache instances
        # via their destructors and explicit close() methods
        logger.info("✅ Application shutdown completed")

    # Note: LangGraph agent is exposed through custom routes in app/routes/adk_agent.py
    # This provides better control over session management, streaming, and error handling
    # compared to the standard LangServe endpoints.
    # The agent is available at: /api/agent/adk/chat
    logger.info("Returning FastAPI app")
    return app


logger.info("Getting FastAPI app")
app = get_app()


if app_config.otel_exporter_otlp_endpoint:
    exporter = OTLPSpanExporter(endpoint=app_config.otel_exporter_otlp_endpoint)
    instrumentor = OTELInstrumentor(
        exporter=exporter,
        excluded_urls=app_config.otel_excluded_endpoints.split(","),
        app_name="dev-analytics-portal" if app_config.environment == "dev" else None,
    )
    instrumentor.instrument_app(app=app, request=True)
logger.info("Received FastAPI app")
# Configure Datadog APM environment variables before patching
if app_config.dd_trace_enabled:
    logger.info("Configuring Datadog APM tracing")

    # Set environment variables for Datadog APM
    os.environ.setdefault("DD_SERVICE", app_config.dd_service)
    os.environ.setdefault("DD_ENV", app_config.dd_env or app_config.environment)
    os.environ.setdefault("DD_VERSION", app_config.dd_version)
    os.environ.setdefault("DD_LOGS_INJECTION", str(app_config.dd_logs_injection).lower())
    os.environ.setdefault("DD_TRACE_ENABLED", str(app_config.dd_trace_enabled).lower())

    # Configure additional APM settings
    os.environ.setdefault("DD_PROFILING_ENABLED", "true" if app_config.environment in ["stg", "prd"] else "false")
    os.environ.setdefault("DD_RUNTIME_METRICS_ENABLED", "true")

    # Enable Datadog APM tracing with comprehensive patching
    # Only patch modules that are available and have ddtrace integrations
    available_patches = {
        "fastapi": True,
        "requests": True,
        "redis": True,
        "sqlalchemy": True,
        "asyncio": True,
        "httpx": True
    }

    # Check if psycopg2 integration is available in ddtrace
    try:
        import ddtrace.contrib.psycopg2
        import psycopg2
        available_patches["psycopg2"] = True
        logger.info("psycopg2 ddtrace integration available - enabling patching")
    except ImportError:
        logger.info("psycopg2 ddtrace integration not available - skipping psycopg2 patching")

    # Check if psycopg integration is available in ddtrace (newer version)
    try:
        import ddtrace.contrib.psycopg
        import psycopg
        available_patches["psycopg"] = True
        logger.info("psycopg ddtrace integration available - enabling patching")
    except ImportError:
        logger.info("psycopg ddtrace integration not available - skipping psycopg patching")

    ddtrace.patch(**available_patches)
    logger.info(f"Datadog APM tracing enabled for service: {app_config.dd_service}, env: {app_config.dd_env or app_config.environment}")
else:
    logger.info("Datadog APM tracing disabled")
    ddtrace.patch(fastapi=True)  # Minimal patching for compatibility
# Enables for automatic tracing over endpoints' start-end
# for fined-grained tracing, manual tracing will be required

# Init statsd client
initialize(
    statsd_socket_path=app_config.dd_statsd_socket_path,
)
logger.info(f"Initialized statsd socket to client {app_config.dd_statsd_socket_path}")

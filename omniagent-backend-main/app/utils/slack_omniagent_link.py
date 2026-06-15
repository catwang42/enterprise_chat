"""OmniAgent deep-link helpers for Slack.

Internal to app/utils/ — only app/routes/slack.py and app/utils/slack_ui.py should
import the public helpers (build_omniagent_session_url, resolve_omniagent_tile_name).
"""

import logging

from app.services.agent_service import agent_service

logger = logging.getLogger(__name__)

def _omniagent_frontend_slug(agent_name: str) -> str:
    name = (agent_name or "").strip()
    if not name:
        return "insights"
    from app.apps.registry import portal_registry

    app_obj = portal_registry.get_app(name)
    if app_obj and app_obj._base_config and app_obj._base_config.slug:
        return app_obj._base_config.slug
    return name.replace("_", "-")


def build_omniagent_session_url(session_id: str, agent_type: str) -> str | None:
    """Return the OmniAgent deep-link URL for a session, or None if not configured."""
    from app.core.config import app_config

    frontend_url = app_config.frontend_url
    if not frontend_url or not session_id:
        return None
    slug = _omniagent_frontend_slug(agent_type)
    return f"{frontend_url.rstrip('/')}/{slug}?load_session={session_id}"


def resolve_omniagent_tile_name(agent_type: str) -> str:
    """Return the display name for a tile, used in OmniAgent link labels."""
    from app.apps.registry import portal_registry

    app_obj = portal_registry.get_app(agent_type)
    if app_obj:
        return app_obj.get_app_name()
    return agent_service.get_display_name(agent_type) or (
        "Insights Lab" if agent_type == "insights_generation" else agent_type
    )


def _omniagent_context_block(url: str, tile_name: str) -> dict:
    """Block Kit ``context`` block for the OmniAgent deep-link (smaller font in Slack)."""
    return {
        "type": "context",
        "elements": [{"type": "mrkdwn", "text": f"<{url}|View on OmniAgent - {tile_name}>"}],
    }


async def _post_omniagent_link(
    client,
    channel_id: str,
    user_id: str,
    thread_ts: str,
    session_id: str,
    *,
    agent_type: str = "insights_generation",
) -> None:
    """Post a visible deep-link to the OmniAgent session after a response (path matches the routed tile)."""
    url = build_omniagent_session_url(session_id, agent_type)
    if url is None:
        return
    tile_name = resolve_omniagent_tile_name(agent_type)
    try:
        await client.chat_postMessage(
            channel=channel_id,
            thread_ts=thread_ts,
            text=f"View on OmniAgent - {tile_name}: {url}",
            blocks=[_omniagent_context_block(url, tile_name)],
        )
    except Exception:
        logger.debug("Could not post OmniAgent deep-link for user %s", user_id)

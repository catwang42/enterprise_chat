"""
PDW Redshift OAuth Discovery and Client Registration
Follows RFC 8414 (Authorization Server Metadata) and supports static or dynamic client registration.
"""

import logging
from typing import Optional
import httpx

from app.core.config import app_config

logger = logging.getLogger(__name__)


async def discover_oauth_config(server_url: str) -> dict:
    """
    Discover OAuth configuration from PDW Redshift MCP server.
    
    Attempts standard OAuth discovery endpoints; falls back to documented defaults:
      - /authorize
      - /token
      - /register
    """
    discovery_paths = [
        "/.well-known/oauth-authorization-server",
        "/.well-known/openid-configuration",
    ]
    
    async with httpx.AsyncClient() as client:
        for path in discovery_paths:
            discovery_url = server_url.rstrip("/") + path
            try:
                logger.info(f"🔍 Attempting PDW Redshift OAuth discovery at: {discovery_url}")
                response = await client.get(discovery_url, timeout=10.0)
                if response.status_code == 200:
                    config = response.json()
                    # Normalize key names if present
                    auth_ep = config.get("authorization_endpoint") or config.get("authorize_endpoint")
                    token_ep = config.get("token_endpoint") or config.get("token")
                    reg_ep = config.get("registration_endpoint") or config.get("register_endpoint")
                    if auth_ep and token_ep:
                        logger.info(f"✅ PDW Redshift OAuth discovery successful at: {discovery_url}")
                        logger.info(f"   Authorization endpoint: {auth_ep}")
                        logger.info(f"   Token endpoint: {token_ep}")
                        if reg_ep:
                            logger.info(f"   Registration endpoint: {reg_ep}")
                        return {
                            "authorization_endpoint": auth_ep,
                            "token_endpoint": token_ep,
                            "registration_endpoint": reg_ep,
                        }
            except Exception as e:
                logger.debug(f"Discovery failed at {discovery_url}: {e}")
                continue
    
    # Fallback to documented endpoints
    base_url = server_url.rstrip("/")
    logger.warning("⚠️ PDW Redshift OAuth discovery failed, using default endpoints from documentation")
    logger.info(f"   Base URL: {base_url}")
    return {
        "authorization_endpoint": f"{base_url}/authorize",
        "token_endpoint": f"{base_url}/token",
        "registration_endpoint": f"{base_url}/register",
    }


async def register_client(
    registration_endpoint: str,
    client_name: str,
    redirect_uris: list[str],
) -> dict:
    """
    Register an OAuth client at PDW Redshift's /register endpoint.
    Registration may be performed once per environment and reused thereafter.
    """
    payload = {
        "client_name": client_name,
        "redirect_uris": redirect_uris,
        "grant_types": ["authorization_code"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
    }
    logger.info(f"📝 Attempting PDW Redshift client registration at: {registration_endpoint}")
    logger.info(f"   Client name: {client_name}")
    logger.info(f"   Redirect URIs: {redirect_uris}")
    async with httpx.AsyncClient() as client:
        response = await client.post(
            registration_endpoint,
            json=payload,
            headers={"Content-Type": "application/json"},
            timeout=30.0,
        )
        if response.status_code in (200, 201):
            data = response.json()
            logger.info("✅ PDW Redshift client registr ation successful")
            logger.info(f"   Client ID: {data.get('client_id')}")
            return data
        logger.error(f"❌ PDW Redshift client registration failed: {response.status_code}")
        logger.error(f"Response: {response.text}")
        response.raise_for_status()
        raise RuntimeError("Unreachable")


async def get_client_and_config(session_id: str, redirect_uri: str) -> tuple[str, dict]:
    """
    Resolve client_id and OAuth config for PDW Redshift.
    - Uses discovery to obtain endpoints
    - Prefers statically configured client_id
    - Caches discovered config in session store
    """
    from app.routes.oidc import oidc_auth_manager
    import json
    
    # Return cached config quickly if available
    cached_client_id = app_config.pdw_redshift_client_id
    cached_config_str = oidc_auth_manager.session_store.get_session_token(
        session_id,
        "pdw_redshift_oauth_config",
    )
    if cached_config_str and cached_client_id:
        oauth_config = json.loads(cached_config_str)
        logger.info("✅ Using cached PDW Redshift OAuth configuration")
        return cached_client_id, oauth_config
    
    # Discover endpoints
    oauth_config = await discover_oauth_config(app_config.mcp_pdw_redshift_url)
    
    # Cache the discovery result
    oidc_auth_manager.session_store.set_session_token(
        session_id,
        "pdw_redshift_oauth_config",
        json.dumps(oauth_config),
    )
    
    client_id = app_config.pdw_redshift_client_id
    if not client_id:
        logger.warning("⚠️ No pdw_redshift_client_id configured; dynamic registration may be required")
        # If desired, we could attempt dynamic registration here using oauth_config["registration_endpoint"]
    
    return client_id, oauth_config



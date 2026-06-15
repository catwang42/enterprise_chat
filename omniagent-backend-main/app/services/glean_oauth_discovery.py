"""
Glean OAuth Discovery and Dynamic Client Registration
Implements RFC 8414 (OAuth 2.0 Authorization Server Metadata) and RFC 7591 (Dynamic Client Registration)
"""

import logging
from typing import Optional
import httpx

from app.core.config import app_config

logger = logging.getLogger(__name__)


async def discover_oauth_config(server_url: str) -> dict:
    """
    Discover OAuth configuration from MCP server
    
    Follows RFC 8414 - OAuth 2.0 Authorization Server Metadata Discovery
    
    Args:
        server_url: MCP server URL (e.g., https://grab-prod-be.glean.com/mcp/default)
    
    Returns:
        OAuth server metadata dictionary
    
    Raises:
        httpx.HTTPError: If discovery fails
    """
    # Try standard OAuth discovery paths
    discovery_paths = [
        "/.well-known/oauth-authorization-server",
        "/oauth/.well-known/oauth-authorization-server",
        "/.well-known/openid-configuration",
    ]
    
    async with httpx.AsyncClient() as client:
        for path in discovery_paths:
            discovery_url = server_url.rstrip("/") + path
            try:
                logger.info(f"🔍 Attempting OAuth discovery at: {discovery_url}")
                response = await client.get(discovery_url, timeout=10.0)
                
                if response.status_code == 200:
                    config = response.json()
                    logger.info(f"✅ OAuth discovery successful at: {discovery_url}")
                    logger.info(f"   Authorization endpoint: {config.get('authorization_endpoint')}")
                    logger.info(f"   Token endpoint: {config.get('token_endpoint')}")
                    logger.info(f"   Registration endpoint: {config.get('registration_endpoint')}")
                    return config
                    
            except Exception as e:
                logger.debug(f"Discovery failed at {discovery_url}: {e}")
                continue
    
    # If discovery fails, construct endpoints from base URL (Glean pattern)
    # Remove /mcp/default suffix if present (use replace, not rstrip which removes characters!)
    base_url = server_url
    if base_url.endswith("/mcp/default"):
        base_url = base_url[:-len("/mcp/default")]
    base_url = base_url.rstrip("/")
    
    logger.warning(f"⚠️ OAuth discovery failed, using Glean default endpoints")
    logger.info(f"   Base URL: {base_url}")
    
    return {
        "authorization_endpoint": f"{base_url}/oauth/authorize",
        "token_endpoint": f"{base_url}/oauth/token",
        "registration_endpoint": f"{base_url}/oauth/register",  # May or may not exist
    }


async def register_dynamic_client(
    registration_endpoint: str,
    client_name: str,
    redirect_uris: list[str]
) -> dict:
    """
    Dynamically register an OAuth client
    
    Follows RFC 7591 - OAuth 2.0 Dynamic Client Registration Protocol
    
    Args:
        registration_endpoint: Client registration endpoint URL
        client_name: Human-readable client name
        redirect_uris: List of valid redirect URIs
    
    Returns:
        Client registration response containing client_id and metadata
    
    Raises:
        httpx.HTTPError: If registration fails
    """
    registration_request = {
        "client_name": client_name,
        "redirect_uris": redirect_uris,
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",  # PKCE only, no client secret
    }
    
    logger.info(f"📝 Attempting dynamic client registration at: {registration_endpoint}")
    logger.info(f"   Client name: {client_name}")
    logger.info(f"   Redirect URIs: {redirect_uris}")
    
    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(
                registration_endpoint,
                json=registration_request,
                headers={"Content-Type": "application/json"},
                timeout=30.0
            )
            
            if response.status_code in [200, 201]:
                client_info = response.json()
                logger.info(f"✅ Dynamic client registration successful!")
                logger.info(f"   Client ID: {client_info.get('client_id')}")
                return client_info
            else:
                logger.error(f"❌ Client registration failed: {response.status_code}")
                logger.error(f"Response: {response.text}")
                response.raise_for_status()
                
        except httpx.HTTPError as e:
            logger.error(f"❌ HTTP error during client registration: {e}")
            raise
        except Exception as e:
            logger.error(f"❌ Unexpected error during client registration: {e}")
            raise


async def get_or_register_client(session_id: str, redirect_uri: str) -> tuple[str, dict]:
    """
    Get existing client registration or create a new one
    
    Args:
        session_id: User session ID (for caching client info)
        redirect_uri: OAuth redirect URI
    
    Returns:
        Tuple of (client_id, oauth_config)
    """
    from app.routes.oidc import oidc_auth_manager
    import json
    
    # Check if we have cached client info for this session
    cached_client = oidc_auth_manager.session_store.get_session_token(
        session_id,
        "glean_oauth_client_id"
    )
    
    if cached_client:
        logger.info(f"✅ Using cached Glean OAuth client: {cached_client}")
        # Also get cached OAuth config
        cached_config_str = oidc_auth_manager.session_store.get_session_token(
            session_id,
            "glean_oauth_config"
        )
        if cached_config_str:
            oauth_config = json.loads(cached_config_str)
            return cached_client, oauth_config
    
    # Discover OAuth configuration
    oauth_config = await discover_oauth_config(app_config.mcp_glean_url)
    
    # Try dynamic client registration if endpoint is available
    if oauth_config.get("registration_endpoint"):
        try:
            client_info = await register_dynamic_client(
                registration_endpoint=oauth_config["registration_endpoint"],
                client_name=f"Analytics Portal {app_config.environment}",
                redirect_uris=[redirect_uri]
            )
            client_id = client_info["client_id"]
            
            # Cache the client ID and config
            oidc_auth_manager.session_store.set_session_token(
                session_id,
                "glean_oauth_client_id",
                client_id
            )
            oidc_auth_manager.session_store.set_session_token(
                session_id,
                "glean_oauth_config",
                json.dumps(oauth_config)
            )
            
            return client_id, oauth_config
            
        except Exception as e:
            logger.warning(f"⚠️ Dynamic client registration failed: {e}")
            logger.info("Falling back to static client ID")
    
    # Fallback: use static client ID (requires pre-registration)
    client_id = app_config.glean_client_id
    logger.info(f"Using static client ID: {client_id}")
    
    return client_id, oauth_config


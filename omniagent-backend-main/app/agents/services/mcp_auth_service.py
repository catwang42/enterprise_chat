"""
MCP Authentication Service

This service handles authentication for MCP servers that require JWT tokens.
It extracts authentication logic from adk_agent.py to provide a clean interface
for token retrieval and management.
"""

import logging

from app.core.config import app_config

logger = logging.getLogger(__name__)


class MCPAuthService:
    """Service for handling MCP server authentication."""

    @staticmethod
    async def get_upstream_token_for_service(
        session_id: str | None,
        service_name: str,
        client_id: str,
        additional_headers: dict[str, str] | None = None
    ) -> str | None:
        """
        Get upstream JWT token for a specific service.

        Args:
            session_id: Session ID to retrieve JWT token from
            service_name: Name of the service (for logging)
            client_id: Client ID for the upstream service

        Returns:
            JWT token string if successful, None otherwise
        """
        if not session_id:
            logger.warning(f"No session ID provided for {service_name} token retrieval")
            return None

        try:
            # Import here to avoid circular imports
            from app.routes.oidc import oidc_auth_manager

            # Get JWT token from Redis session store
            id_token = oidc_auth_manager.session_store.get_session_token(session_id, "id_token")

            if not id_token:
                logger.warning(f"No JWT token found in session {session_id}")
                return None

            # Verify the JWT token with JWK rotation fallback
            from app.utils.jwt_utils import verify_token_with_jwk_fallback
            decoded_claims = await verify_token_with_jwk_fallback(id_token)

            # Attempt token exchange
            upstream_token_str = await oidc_auth_manager.impersonate_user(
                access_token=id_token,
                upstream_connector_id="dex",
                upstream_client_id=client_id,
                scopes=app_config.oidc_scopes.split(" "),
                add_aud_to_scopes=True,
                additional_headers=additional_headers
            )

            if not upstream_token_str:
                logger.warning(f"⚠️ Token exchange failed for {service_name}")
            return upstream_token_str

        except Exception as e:
            logger.error(f"❌ Error getting {service_name} JWT token from session {session_id}: {e}", exc_info=True)
            # Log more details about the error
            if "401" in str(e) or "unauthorized" in str(e).lower():
                logger.error(f"MCP Auth: Unauthorized error - check if Dex connector for {service_name} (client_id={client_id}) is configured in OAuth")
            elif "403" in str(e) or "forbidden" in str(e).lower():
                logger.error(f"MCP Auth: Forbidden error - user may lack permissions for {service_name}")
            elif "404" in str(e) or "not found" in str(e).lower():
                logger.error(f"MCP Auth: Not found error - connector_id={client_id} may not exist in OAuth")
            return None

    @classmethod
    async def get_midas_token(cls, session_id: str | None) -> str | None:
        """
        Get Midas upstream JWT token.

        Args:
            session_id: Session ID to retrieve JWT token from

        Returns:
            Midas JWT token if successful, None otherwise
        """
        return await cls.get_upstream_token_for_service(
            session_id=session_id,
            service_name="Midas",
            client_id=app_config.midas_client_id
        )

    @classmethod
    async def get_hubble_token(cls, session_id: str | None) -> str | None:
        """
        Get Hubble upstream JWT token.

        Args:
            session_id: Session ID to retrieve JWT token from

        Returns:
            Hubble JWT token if successful, None otherwise
        """
        return await cls.get_upstream_token_for_service(
            session_id=session_id,
            service_name="Hubble",
            client_id=app_config.hubble_client_id
        )

    @classmethod
    async def get_superset_token(cls, session_id: str | None) -> str | None:
        """
        Get Superset upstream JWT token.

        Args:
            session_id: Session ID to retrieve JWT token from

        Returns:
            Superset JWT token if successful, None otherwise
        """
        return await cls.get_upstream_token_for_service(
            session_id=session_id,
            service_name="Superset",
            client_id=app_config.superset_client_id
        )

    @classmethod
    async def _get_encrypted_oauth_token(cls, session_id: str | None, token_key: str) -> str | None:
        """Retrieve and decrypt an encrypted OAuth token from session storage."""
        if not session_id:
            return None

        try:
            from app.utils.token_encryption_utils import retrieve_encrypted_token
            return retrieve_encrypted_token(session_id, token_key)
        except Exception as e:
            logger.error(f"Error getting {token_key} from session {session_id}: {e}", exc_info=True)
            return None

    @classmethod
    async def get_glean_token(cls, session_id: str | None) -> str | None:
        return await cls._get_encrypted_oauth_token(session_id, "glean_access_token")

    @classmethod
    async def get_atlassian_token(cls, session_id: str | None) -> str | None:
        return await cls._get_encrypted_oauth_token(session_id, "atlassian_access_token")

    @classmethod
    async def get_slack_token(cls, session_id: str | None) -> str | None:
        return await cls._get_encrypted_oauth_token(session_id, "slack_access_token")

    @classmethod
    async def get_gitlab_mcp_token(cls, session_id: str | None) -> str | None:
        """
        Get the GitLab MCP access token, transparently refreshing it when it is
        within 60 seconds of expiry or has already expired.
        """
        if not session_id:
            return None

        try:
            import time

            from app.routes.oidc import oidc_auth_manager

            expires_at_str = oidc_auth_manager.session_store.get_session_token(
                session_id, "gitlab_mcp_expires_at"
            )
            # Refresh when: token is expired/expiring OR expires_at is absent
            # (token pre-dates expiry tracking — age unknown, refresh proactively).
            should_refresh = (
                not expires_at_str
                or time.time() >= float(expires_at_str) - 60
            )
            if should_refresh:
                reason = "no expiry record" if not expires_at_str else "expiring soon"
                logger.info("GitLab MCP token has %s — attempting refresh", reason)
                refreshed = await cls._refresh_gitlab_mcp_token(session_id)
                if refreshed:
                    return refreshed
                logger.warning("Token refresh failed; falling back to stored token")

            return await cls._get_encrypted_oauth_token(session_id, "gitlab_mcp_access_token")

        except Exception as e:
            logger.error("Error getting GitLab MCP token: %s", e, exc_info=True)
            return None

    @classmethod
    async def _refresh_gitlab_mcp_token(cls, session_id: str) -> str | None:
        """
        Use the stored refresh token to obtain a new GitLab MCP access token and
        persist the updated token set back to the session store.
        """
        try:
            import time

            from app.core.gitlab_mcp_oauth_service import gitlab_mcp_oauth_service
            from app.routes.oidc import oidc_auth_manager
            from app.utils.token_encryption_utils import (
                retrieve_encrypted_token,
                store_encrypted_token,
            )

            refresh_token = retrieve_encrypted_token(session_id, "gitlab_mcp_refresh_token")
            client_id = oidc_auth_manager.session_store.get_session_token(
                session_id, "gitlab_mcp_client_id"
            )

            if not refresh_token or not client_id:
                logger.warning(
                    "Cannot refresh GitLab MCP token for session %s: "
                    "refresh_token=%s client_id=%s",
                    session_id,
                    bool(refresh_token),
                    bool(client_id),
                )
                return None

            token_data = await gitlab_mcp_oauth_service.refresh_access_token(
                refresh_token, client_id
            )

            new_access_token = token_data["access_token"]
            store_encrypted_token(session_id, "gitlab_mcp_access_token", new_access_token)

            if token_data.get("refresh_token"):
                store_encrypted_token(
                    session_id, "gitlab_mcp_refresh_token", token_data["refresh_token"]
                )

            expires_in = token_data.get("expires_in", 3600)
            oidc_auth_manager.session_store.set_session_token(
                session_id, "gitlab_mcp_expires_at", str(time.time() + expires_in)
            )

            logger.info(
                "Successfully refreshed GitLab MCP token for session %s (new expiry in %ss)",
                session_id,
                expires_in,
            )
            return new_access_token

        except Exception as e:
            logger.error("GitLab MCP token refresh failed: %s", e, exc_info=True)
            return None

    @classmethod
    async def get_gws_token(cls, session_id: str | None) -> str | None:
        """Get the corp-gws-mcp access token, auto-refreshing if within 60s of expiry."""
        if not session_id:
            return None
        try:
            import time
            from app.routes.oidc import oidc_auth_manager
            expires_at_str = oidc_auth_manager.session_store.get_session_token(
                session_id, "gws_expires_at"
            )
            should_refresh = not expires_at_str or time.time() >= float(expires_at_str) - 60
            if should_refresh:
                reason = "no expiry record" if not expires_at_str else "expiring soon"
                logger.info("corp-gws-mcp token has %s — attempting refresh", reason)
                refreshed = await cls._refresh_gws_mcp_token(session_id)
                if refreshed:
                    return refreshed
                logger.warning("corp-gws-mcp token refresh failed; falling back to stored token")
            return await cls._get_encrypted_oauth_token(session_id, "gws_access_token")
        except Exception as e:
            logger.error("Error getting corp-gws-mcp token: %s", e, exc_info=True)
            return None

    @classmethod
    async def _refresh_gws_mcp_token(cls, session_id: str) -> str | None:
        """Use stored refresh token to silently obtain a new corp-gws-mcp access token."""
        try:
            import time
            from app.routes.oidc import oidc_auth_manager
            from app.utils.token_encryption_utils import retrieve_encrypted_token, store_encrypted_token, cross_store_to_slack_session
            from app.core.corp_gws_mcp_oauth_service import corp_gws_mcp_oauth_service

            refresh_token = retrieve_encrypted_token(session_id, "gws_refresh_token")
            client_id = oidc_auth_manager.session_store.get_session_token(session_id, "gws_client_id")
            if not refresh_token or not client_id:
                logger.info("Cannot refresh corp-gws-mcp token: missing refresh_token or client_id")
                return None

            token_data = await corp_gws_mcp_oauth_service.refresh_access_token(refresh_token, client_id)
            if not token_data or "access_token" not in token_data:
                return None

            new_token = token_data["access_token"]
            expires_in = token_data.get("expires_in", 3600)
            store_encrypted_token(session_id, "gws_access_token", new_token)
            cross_store_to_slack_session(session_id, "gws_access_token", new_token)
            oidc_auth_manager.session_store.set_session_token(
                session_id, "gws_expires_at", str(time.time() + expires_in - 60)
            )
            if "refresh_token" in token_data:
                store_encrypted_token(session_id, "gws_refresh_token", token_data["refresh_token"])
            logger.info("Successfully refreshed corp-gws-mcp access token")
            return new_token
        except Exception as e:
            logger.error("Error refreshing corp-gws-mcp token: %s", e, exc_info=True)
            return None

    @classmethod
    async def get_pdw_redshift_token(cls, session_id: str | None) -> str | None:
        """
        Get PDW Redshift upstream JWT token.
        """
        return await cls.get_upstream_token_for_service(
            session_id=session_id,
            service_name="PDW Redshift",
            client_id=app_config.pdw_redshift_client_id,
            # additional_headers={
            #     "Traffic-From": "api-gateway"
            # }
        )


    @classmethod
    async def get_ring_token(cls, session_id: str | None) -> str | None:
        """
        Get Ring upstream JWT token.
        """
        return await cls.get_upstream_token_for_service(
            session_id=session_id,
            service_name="Ring",
            client_id=app_config.ring_client_id
        )


    @staticmethod
    async def _exchange_token(
        id_token: str,
        service_name: str,
        client_id: str,
    ) -> str | None:
        """Exchange a pre-fetched id_token for an upstream service token.

        Skips session lookup and JWT re-verification since the caller has
        already obtained and verified the token (e.g. via get_current_user_info).
        Only performs the impersonate_user token exchange.
        """
        try:
            from app.routes.oidc import oidc_auth_manager

            upstream_token_str = await oidc_auth_manager.impersonate_user(
                access_token=id_token,
                upstream_connector_id="dex",
                upstream_client_id=client_id,
                scopes=app_config.oidc_scopes.split(" "),
                add_aud_to_scopes=True,
            )

            if not upstream_token_str:
                logger.warning(f"⚠️ Token exchange failed for {service_name}")
            return upstream_token_str

        except Exception as e:
            logger.error(f"❌ Error exchanging token for {service_name}: {e}", exc_info=True)
            return None

    @classmethod
    async def get_tokens_for_servers(
        cls,
        server_names: list[str],
        session_id: str | None
    ) -> dict[str, str | None]:
        """
        Get authentication tokens for multiple servers in parallel.

        Optimized to fetch the id_token from Redis once and reuse it for all
        token-exchange servers, avoiding redundant session lookups and JWT
        re-verification per server.

        Args:
            server_names: List of server names to get tokens for
            session_id: Session ID to retrieve JWT tokens from

        Returns:
            Dictionary mapping server names to their tokens (None if not needed/failed)
        """
        import asyncio

        # Servers that need id_token → upstream token exchange
        token_exchange_client_ids = {
            "midas": app_config.midas_client_id,
            "hubble": app_config.hubble_client_id,
            "superset": app_config.superset_client_id,
            "pdw-redshift": app_config.pdw_redshift_client_id,
            "ring": app_config.ring_client_id,
        }

        # Servers that use encrypted OAuth tokens from session (just Redis lookups)
        oauth_token_fetchers = {
            "glean": cls.get_glean_token,
            "atlassian": cls.get_atlassian_token,
            "slack-mcp": cls.get_slack_token,
            "gitlab-mcp": cls.get_gitlab_mcp_token,
            "corp-gws-mcp": cls.get_gws_token,
        }

        tokens: dict[str, str | None] = {}
        exchange_servers = []
        oauth_servers = []

        for s in server_names:
            if s in token_exchange_client_ids:
                exchange_servers.append(s)
            elif s in oauth_token_fetchers:
                oauth_servers.append(s)
            else:
                tokens[s] = None

        # Fetch id_token once for all token-exchange servers
        id_token = None
        if exchange_servers and session_id:
            from app.utils.jwt_utils import safe_get_session_token
            id_token = safe_get_session_token(session_id, "id_token", max_retries=3)

        if not id_token:
            for s in exchange_servers:
                tokens[s] = None
            exchange_servers = []

        # Build parallel tasks
        async_tasks = []
        task_server_names = []

        for s in exchange_servers:
            async_tasks.append(
                cls._exchange_token(id_token, s, token_exchange_client_ids[s])
            )
            task_server_names.append(s)

        for s in oauth_servers:
            async_tasks.append(oauth_token_fetchers[s](session_id))
            task_server_names.append(s)

        if async_tasks:
            results = await asyncio.gather(*async_tasks, return_exceptions=True)
            for server_name, result in zip(task_server_names, results):
                if isinstance(result, Exception):
                    logger.warning(f"Failed to get token for {server_name}: {result}")
                    tokens[server_name] = None
                else:
                    tokens[server_name] = result

        return tokens

    @staticmethod
    def log_token_status(server_names: list[str], tokens: dict[str, str | None]) -> None:
        """
        Log the authentication token status for servers.

        Args:
            server_names: List of server names to check
            tokens: Dictionary mapping server names to their tokens
        """
        # Token status logging removed - minimal logging for production

    @staticmethod
    def create_auth_headers(server_name: str, token: str | None) -> dict[str, str]:
        """
        Create authentication headers for a server.

        Args:
            server_name: Name of the server
            token: Authentication token (can be None for servers that don't need auth)

        Returns:
            Dictionary of headers to include in requests
        """
        if not token:
            return {}

        # Most MCP servers use Bearer token authentication
        return {
            "Authorization": f"Bearer {token}"
        }

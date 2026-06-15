from typing import Optional

from authlib.integrations.starlette_client import OAuthError

from llm_kit.auth import OidcManager
from llm_kit.auth.errors import UnauthenticatedError

from app.core.config import logger

DEFAULT_HEADERS = {
    "Accept": "application/json",
    "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
}


class CustomOidcManager(OidcManager):


    async def impersonate_user(
        self,
        access_token: str = "",
        upstream_connector_id: str = "",
        upstream_client_id: str = "",
        scopes: Optional[list[str]] = None,
        *,
        add_aud_to_scopes: bool,
        additional_headers: Optional[dict[str, str]] = None,
    ) -> str:
        """
        Impersonate the user.

        Impersonate user using the provided access token
        and fetch an upstream access token.

        Args:
            access_token (str): The access token used for impersonation.
            upstream_connector_id (str): The ID of the upstream connector.
            upstream_client_id (str): The ID of the upstream client.
            scopes (Optional[List[str]]): The list of scopes for the upstream token.
            add_aud_to_scopes (bool): Whether to add the audience claim to the scopes.
            additional_headers (Optional[dict[str, str]]): Additional headers to add to the request.

        Returns:
            str: The upstream access token.

        Raises:
            UnauthenticatedError: If the access token is missing or invalid,
                                    or if the impersonation fails.

        """
        payload_headers = DEFAULT_HEADERS
        if additional_headers is not None:
            payload_headers.update(additional_headers)

        if access_token is None:
            raise UnauthenticatedError from None
        _ = await self.verify_token(id_token=access_token)

        # format scopes
        for index, scope in enumerate(scopes):
            # escape for any spaces to prevent faulty scope
            scopes[index] = "".join(scope.split())

        # append formatted upstream aud claim to scopes (required for Dex OIDC)
        if add_aud_to_scopes:
            scopes.append(f"audience:server:client_id:{upstream_client_id}")

        # format scopes into expected input structure: "scope1 scope2 scope3"
        formatted_scopes = " ".join(scopes)

        try:
            upstream_token = await self.oauth.dex.fetch_access_token(
                connector_id=upstream_connector_id,
                # ; token-exchange grant type
                grant_type="urn:ietf:params:oauth:grant-type:token-exchange",
                scope=formatted_scopes,
                requested_token_type="urn:ietf:params:oauth:token-type:access_token",  # noqa: S106; static param, safe to use
                subject_token=access_token,
                subject_token_type="urn:ietf:params:oauth:token-type:access_token",  # noqa: S106; static param, safe to use
                # general RFC-8693 spec compliant audience setting
                audience=upstream_client_id,
                headers=payload_headers
            )

            # logger.debug(f"MCP Auth: Upstream token: {upstream_token}")

            return upstream_token.get("access_token")
        except OAuthError:
            raise UnauthenticatedError from None
        except Exception as e:
            raise UnauthenticatedError from e

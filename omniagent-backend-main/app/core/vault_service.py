# COMMENTED OUT: Vault service endpoints - using environment variables instead
# """Vault service for reading secrets from HashiCorp Vault."""

# import os
# from pathlib import Path
# from typing import Any, Optional

# import boto3
# import hvac
# from pydantic import BaseModel

# from app.core.config import app_config, logger


# class VaultSecret(BaseModel):
#     """Model for Vault secret response."""

#     path: str
#     data: dict[str, Any]


# class VaultSecretsListResponse(BaseModel):
#     """Model for listing secrets response."""

#     mount_point: str
#     secrets: list[str]


# class VaultService:
#     """Service class for interacting with HashiCorp Vault using AWS IAM authentication."""

#     def __init__(self) -> None:
#         """Initialize Vault client with AWS IAM authentication."""
#         logger.info("[VaultService] Initializing Vault service...")

#         # Use app_config for Vault settings
#         self.vault_url = app_config.vault_url
#         self.mount_point = app_config.vault_mount_point
#         self.client: Optional[hvac.Client] = None
#         self._cached_token: Optional[str] = None

#         # AWS auth configuration
#         self.aws_auth_role = getattr(
#             app_config, "vault_aws_auth_role", None
#         ) or os.getenv("VAULT_AWS_AUTH_ROLE")
#         self.aws_auth_mount = getattr(
#             app_config, "vault_aws_auth_mount", "aws"
#         ) or os.getenv("VAULT_AWS_AUTH_MOUNT", "aws")

#         # Use app_config for environment detection instead of separate method
#         self.environment = self._get_environment_name()
#         self._set_aws_role_for_environment()

#         logger.info(
#             f"[VaultService] Initialized with AWS IAM authentication for {self.environment} environment"
#         )
#         logger.info(f"[VaultService] Vault URL: {self.vault_url}")
#         logger.info(f"[VaultService] Mount point: {self.mount_point}")
#         logger.info(f"[VaultService] AWS auth role: {self.aws_auth_role}")
#         logger.info(f"[VaultService] AWS auth mount: {self.aws_auth_mount}")

#     def _get_environment_name(self) -> str:
#         """
#         Get the current environment name using app_config.

#         Returns:
#             'production' if in production environment
#             'staging' if in staging environment
#             'development' if in development/local environment
#         """
#         if app_config.is_prod():
#             logger.info("[VaultService] Detected production environment")
#             return "production"
#         elif app_config.is_stg():
#             logger.info("[VaultService] Detected staging environment")
#             return "staging"
#         elif app_config.is_dev():
#             logger.info("[VaultService] Detected development environment")
#             return "development"
#         else:
#             # Fallback - log warning and default to staging
#             logger.warning(
#                 f"[VaultService] Unknown environment '{app_config.environment}', defaulting to staging"
#             )
#             return "staging"

#     def _is_running_in_kubernetes(self) -> bool:
#         """Check if running in Kubernetes environment."""
#         k8s_token_path = Path("/var/run/secrets/kubernetes.io/serviceaccount/token")
#         is_k8s = k8s_token_path.exists()
#         logger.debug(f"[VaultService] Kubernetes detection: {is_k8s} (token path: {k8s_token_path})")
#         return is_k8s

#     def _set_aws_role_for_environment(self) -> None:
#         """Set the appropriate AWS role based on environment."""
#         if not self.aws_auth_role:
#             # Set default role based on environment - dev/local uses staging role
#             if self.environment == "production":
#                 self.aws_auth_role = (
#                     "analytics-portal--analytics-portal--analytics-portal"
#                 )
#                 logger.info(f"[VaultService] Using production AWS role: {self.aws_auth_role}")
#             else:
#                 # Both staging and development use staging role
#                 self.aws_auth_role = (
#                     "analytics-portal--analytics-portal--analytics-portal"
#                 )
#                 logger.info(
#                     f"[VaultService] Using staging AWS role: {self.aws_auth_role} for {self.environment} environment"
#                 )
#         else:
#             logger.info(
#                 f"[VaultService] Using configured AWS role: {self.aws_auth_role} for {self.environment} environment"
#             )

#     def _authenticate_with_aws_iam(self) -> str:
#         """
#         Authenticate with Vault using AWS IAM auth method.

#         Returns:
#             Vault token

#         Raises:
#             ValueError: If authentication fails
#         """
#         try:
#             logger.info(
#                 f"[VaultService] Authenticating with Vault using AWS IAM auth method"
#             )
#             logger.info(f"[VaultService] AWS auth role: {self.aws_auth_role}")
#             logger.info(f"[VaultService] AWS auth mount: {self.aws_auth_mount}")
#             logger.info(f"[VaultService] Vault URL: {self.vault_url}")

#             # Create a temporary client for authentication
#             temp_client = hvac.Client(url=self.vault_url)
#             logger.debug(f"[VaultService] Created temporary Vault client")

#             # Use boto3 session to get AWS credentials
#             session = boto3.Session()
#             credentials = session.get_credentials()

#             if not credentials:
#                 # Provide helpful error message for local development
#                 if self.environment == "development":
#                     msg = "[VaultService] No AWS credentials available for local development. Please configure AWS CLI or environment variables."
#                 elif self._is_running_in_kubernetes():
#                     msg = (
#                         f"[VaultService] No AWS credentials available in Kubernetes environment. "
#                         f"Ensure IAM Role for Service Account (IRSA) is properly configured. "
#                         f"Expected IAM role: {self.aws_auth_role}"
#                     )
#                 else:
#                     msg = f"[VaultService] No AWS credentials available in {self.environment} environment"
#                 logger.error(msg)
#                 raise ValueError(msg)

#             # Log credential details (safely)
#             has_session_token = credentials.token is not None
#             logger.info(
#                 f"[VaultService] Using AWS credentials - Access Key: {credentials.access_key[:8]}... "
#                 f"(Kubernetes: {self._is_running_in_kubernetes()}, Session Token: {has_session_token})"
#             )

#             # Authenticate using AWS IAM auth method
#             logger.debug(f"[VaultService] Calling Vault AWS IAM login...")
#             auth_response = temp_client.auth.aws.iam_login(
#                 access_key=credentials.access_key,
#                 secret_key=credentials.secret_key,
#                 session_token=credentials.token,  # This will be None if not using temporary credentials
#                 role=self.aws_auth_role,
#                 mount_point=self.aws_auth_mount,
#             )

#             if not auth_response or "auth" not in auth_response:
#                 msg = "[VaultService] AWS IAM authentication failed: no auth response from Vault"
#                 logger.error(msg)
#                 raise ValueError(msg)

#             token = auth_response["auth"]["client_token"]
#             lease_duration = auth_response["auth"].get("lease_duration", "unknown")
#             logger.info(f"[VaultService] Successfully authenticated with Vault using AWS IAM auth")
#             logger.info(f"[VaultService] Token lease duration: {lease_duration} seconds")
#             return token

#         except Exception as e:
#             logger.error(f"[VaultService] AWS IAM authentication failed: {e}")
#             logger.error(f"[VaultService] Environment: {self.environment}")
#             logger.error(f"[VaultService] Kubernetes: {self._is_running_in_kubernetes()}")
#             msg = f"AWS IAM authentication failed: {e}"
#             raise ValueError(msg) from e

#     def _get_vault_token(self) -> str:
#         """
#         Get a Vault token using AWS IAM authentication.

#         Returns:
#             Vault token string

#         Raises:
#             ValueError: If authentication fails
#         """
#         # Return cached token if available and client is authenticated
#         if self._cached_token and self.client and self.client.is_authenticated():
#             logger.debug("[VaultService] Using cached Vault token")
#             return self._cached_token

#         logger.info("[VaultService] Cached token not available or invalid, getting new token...")

#         # Always use AWS IAM authentication
#         token = self._authenticate_with_aws_iam()

#         # Cache the token
#         self._cached_token = token
#         logger.debug("[VaultService] Cached new Vault token")
#         return token

#     def _get_client(self) -> hvac.Client:
#         """Get or create Vault client with AWS IAM authentication."""
#         if self.client is None or not self.client.is_authenticated():
#             try:
#                 logger.info("[VaultService] Client not available or not authenticated, creating new client...")

#                 # Get token using AWS IAM auth method
#                 token = self._get_vault_token()

#                 # Create client with token
#                 logger.debug("[VaultService] Creating Vault client with token...")
#                 self.client = hvac.Client(url=self.vault_url, token=token)

#                 if not self.client.is_authenticated():
#                     msg = "[VaultService] Failed to authenticate with Vault using AWS IAM - token invalid"
#                     logger.error(msg)
#                     raise ValueError(msg)

#                 logger.info(
#                     f"[VaultService] Successfully authenticated with Vault at {self.vault_url} using AWS IAM"
#                 )

#             except Exception as e:
#                 # Clear cached token on authentication failure
#                 logger.error(f"[VaultService] Authentication failed, clearing cached token: {e}")
#                 self._cached_token = None
#                 self.client = None
#                 raise
#         else:
#             logger.debug("[VaultService] Using existing authenticated client")

#         return self.client

#     def list_secrets(
#         self, path: str = "", mount_point: Optional[str] = None
#     ) -> VaultSecretsListResponse:
#         """
#         List secrets in a given path.

#         Args:
#             path: Path within the mount to list secrets from
#             mount_point: Vault mount point (defaults to configured mount)

#         Returns:
#             VaultSecretsListResponse with list of secret names

#         Raises:
#             ValueError: If authentication fails or insufficient permissions
#             Exception: For other Vault API errors
#         """
#         mount = mount_point or self.mount_point

#         try:
#             logger.info(f"[VaultService] Listing secrets in mount '{mount}' at path '{path}'")
#             client = self._get_client()

#             # Use KV v1 API for listing
#             logger.debug(f"[VaultService] Calling Vault API to list secrets...")
#             response = client.secrets.kv.v1.list_secrets(path=path, mount_point=mount)

#             if response and "data" in response and "keys" in response["data"]:
#                 secrets = response["data"]["keys"]
#                 logger.info(f"[VaultService] Found {len(secrets)} secrets in {mount}/{path}")
#                 logger.debug(f"[VaultService] Secrets: {secrets}")
#                 return VaultSecretsListResponse(mount_point=mount, secrets=secrets)
#             logger.info(f"[VaultService] No secrets found in {mount}/{path}")
#             return VaultSecretsListResponse(mount_point=mount, secrets=[])

#         except hvac.exceptions.Forbidden as e:
#             logger.error(f"[VaultService] Permission denied listing secrets in {mount}/{path}: {e}")
#             logger.error(f"[VaultService] Environment: {self.environment}, AWS Role: {self.aws_auth_role}")
#             msg = f"Permission denied for path '{mount}/{path}'"
#             raise ValueError(msg) from e
#         except Exception as e:
#             logger.error(f"[VaultService] Error listing secrets in {mount}/{path}: {e}")
#             logger.error(f"[VaultService] Environment: {self.environment}")
#             raise

#     def read_secret(self, path: str, mount_point: Optional[str] = None) -> VaultSecret:
#         """
#         Read a secret from Vault.

#         Args:
#             path: Path to the secret
#             mount_point: Vault mount point (defaults to configured mount)

#         Returns:
#             VaultSecret with the secret data

#         Raises:
#             ValueError: If authentication fails, insufficient permissions, or secret not found
#             Exception: For other Vault API errors
#         """
#         mount = mount_point or self.mount_point

#         try:
#             logger.info(f"[VaultService] Reading secret from {mount}/{path}")
#             client = self._get_client()

#             # Use KV v1 API for reading
#             logger.debug(f"[VaultService] Calling Vault API to read secret...")
#             response = client.secrets.kv.v1.read_secret(path=path, mount_point=mount)

#             if response and "data" in response:
#                 secret_data = response["data"]
#                 logger.info(f"[VaultService] Successfully read secret from {mount}/{path}")
#                 logger.debug(f"[VaultService] Secret contains {len(secret_data)} keys: {list(secret_data.keys())}")
#                 return VaultSecret(path=f"{mount}/{path}", data=secret_data)
#             logger.warning(f"[VaultService] No data found at {mount}/{path}")
#             msg = f"No data found at path '{mount}/{path}'"
#             raise ValueError(msg)

#         except hvac.exceptions.Forbidden as e:
#             logger.error(f"[VaultService] Permission denied reading secret {mount}/{path}: {e}")
#             logger.error(f"[VaultService] Environment: {self.environment}, AWS Role: {self.aws_auth_role}")
#             msg = f"Permission denied for path '{mount}/{path}'"
#             raise ValueError(msg) from e
#         except hvac.exceptions.InvalidPath as e:
#             logger.error(f"[VaultService] Invalid path {mount}/{path}: {e}")
#             msg = f"Invalid path: '{mount}/{path}'"
#             raise ValueError(msg) from e
#         except Exception as e:
#             logger.error(f"[VaultService] Error reading secret {mount}/{path}: {e}")
#             logger.error(f"[VaultService] Environment: {self.environment}")
#             raise

#     def get_secret_value(
#         self, path: str, key: str, mount_point: Optional[str] = None
#     ) -> str:
#         """
#         Get a specific key value from a secret.

#         Args:
#             path: Path to the secret
#             key: Key within the secret to retrieve
#             mount_point: Vault mount point (defaults to configured mount)

#         Returns:
#             String value of the specified key

#         Raises:
#             ValueError: If secret or key not found, or authentication/permission issues
#         """
#         secret = self.read_secret(path, mount_point)

#         if key not in secret.data:
#             msg = f"Key '{key}' not found in secret at '{secret.path}'"
#             raise ValueError(msg)

#         return str(secret.data[key])

#     def write_secret(
#         self, path: str, key: str, value: str, mount_point: Optional[str] = None
#     ) -> VaultSecret:
#         """
#         Write a key-value pair to a secret in Vault.
#         For existing secrets, this will add/update the key while preserving other keys.

#         Args:
#             path: Path to the secret within the mount
#             key: Key name to set
#             value: Value to set
#             mount_point: Vault mount point (defaults to configured mount)

#         Returns:
#             VaultSecret with the updated secret data

#         Raises:
#             ValueError: If authentication fails or insufficient permissions
#             Exception: For other Vault API errors
#         """
#         mount = mount_point or self.mount_point

#         try:
#             client = self._get_client()

#             # First, try to read existing secret to preserve other keys
#             existing_data = {}
#             try:
#                 existing_secret = self.read_secret(path, mount_point)
#                 existing_data = existing_secret.data.copy()
#                 logger.info(
#                     f"Found existing secret at {mount}/{path}, will update key '{key}'"
#                 )
#             except ValueError:
#                 # Secret doesn't exist, start with empty data
#                 logger.info(f"Creating new secret at {mount}/{path}")

#             # Update the data with the new key-value pair
#             existing_data[key] = value

#             logger.info(f"Writing secret to {mount}/{path} with key '{key}'")

#             # Use KV v1 API for writing
#             client.secrets.kv.v1.create_or_update_secret(
#                 path=path, secret=existing_data, mount_point=mount
#             )

#             logger.info(f"Successfully wrote secret to {mount}/{path}")

#             # Return the updated secret
#             return VaultSecret(path=f"{mount}/{path}", data=existing_data)

#         except hvac.exceptions.Forbidden as e:
#             logger.error(f"Permission denied writing secret to {mount}/{path}: {e}")
#             msg = f"Permission denied for path '{mount}/{path}'"
#             raise ValueError(msg) from e
#         except Exception as e:
#             logger.error(f"Error writing secret to {mount}/{path}: {e}")
#             raise

#     def write_secret_data(
#         self, path: str, data: dict[str, str], mount_point: Optional[str] = None
#     ) -> VaultSecret:
#         """
#         Write multiple key-value pairs to a secret in Vault.
#         This will completely replace the secret's data.

#         Args:
#             path: Path to the secret within the mount
#             data: Dictionary of key-value pairs to write
#             mount_point: Vault mount point (defaults to configured mount)

#         Returns:
#             VaultSecret with the written secret data

#         Raises:
#             ValueError: If authentication fails or insufficient permissions
#             Exception: For other Vault API errors
#         """
#         mount = mount_point or self.mount_point

#         try:
#             client = self._get_client()

#             logger.info(f"Writing secret data to {mount}/{path} with {len(data)} keys")

#             # Use KV v1 API for writing
#             client.secrets.kv.v1.create_or_update_secret(
#                 path=path, secret=data, mount_point=mount
#             )

#             logger.info(f"Successfully wrote secret data to {mount}/{path}")

#             # Return the written secret
#             return VaultSecret(path=f"{mount}/{path}", data=data)

#         except hvac.exceptions.Forbidden as e:
#             logger.error(
#                 f"Permission denied writing secret data to {mount}/{path}: {e}"
#             )
#             msg = f"Permission denied for path '{mount}/{path}'"
#             raise ValueError(msg) from e
#         except Exception as e:
#             logger.error(f"Error writing secret data to {mount}/{path}: {e}")
#             raise

#     def delete_secret(self, path: str, mount_point: Optional[str] = None) -> bool:
#         """
#         Delete a secret from Vault.

#         Args:
#             path: Path to the secret within the mount
#             mount_point: Vault mount point (defaults to configured mount)

#         Returns:
#             True if the secret was successfully deleted

#         Raises:
#             ValueError: If authentication fails, insufficient permissions, or secret not found
#             Exception: For other Vault API errors
#         """
#         mount = mount_point or self.mount_point

#         try:
#             client = self._get_client()

#             # First check if the secret exists
#             try:
#                 self.read_secret(path, mount_point)
#                 logger.info(
#                     f"Secret exists at {mount}/{path}, proceeding with deletion"
#                 )
#             except ValueError as e:
#                 if "not found" in str(e).lower() or "invalid path" in str(e).lower():
#                     logger.warning(f"Secret not found at {mount}/{path}")
#                     msg = f"Secret not found at path '{mount}/{path}'"
#                     raise ValueError(msg) from e
#                 # Re-raise permission or other errors
#                 raise

#             logger.info(f"Deleting secret from {mount}/{path}")

#             # Use KV v1 API for deletion
#             client.secrets.kv.v1.delete_secret(path=path, mount_point=mount)

#             logger.info(f"Successfully deleted secret from {mount}/{path}")
#             return True

#         except hvac.exceptions.Forbidden as e:
#             logger.error(f"Permission denied deleting secret from {mount}/{path}: {e}")
#             msg = f"Permission denied for path '{mount}/{path}'"
#             raise ValueError(msg) from e
#         except hvac.exceptions.InvalidPath as e:
#             logger.error(f"Invalid path {mount}/{path}: {e}")
#             msg = f"Invalid path: '{mount}/{path}'"
#             raise ValueError(msg) from e
#         except Exception as e:
#             logger.error(f"Error deleting secret from {mount}/{path}: {e}")
#             raise

#     def health_check(self) -> dict[str, Any]:
#         """
#         Check Vault service health and authentication status.

#         Returns:
#             Dictionary with health status information

#         Raises:
#             ValueError: If authentication fails or vault is not accessible
#             Exception: For other Vault API errors
#         """
#         try:
#             client = self._get_client()

#             # Verify client is authenticated
#             if not client.is_authenticated():
#                 msg = "Vault client is not authenticated"
#                 raise ValueError(msg)

#             logger.info("Vault health check successful")

#             return {
#                 "status": "healthy",
#                 "vault_url": self.vault_url,
#                 "mount_point": self.mount_point,
#                 "authenticated": True,
#                 "auth_method": "aws_iam",
#                 "environment": self.environment,
#                 "aws_auth_role": self.aws_auth_role,
#             }

#         except Exception as e:
#             logger.error(f"Vault health check failed: {e}")
#             raise


# # Global instance of VaultService
# vault_service = VaultService()

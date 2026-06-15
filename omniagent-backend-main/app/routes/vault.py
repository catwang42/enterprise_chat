"""FastAPI routes for Vault operations."""

import os
from typing import Annotated, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.core.config import logger, app_config

vault_router = APIRouter()


def _get_environment_mount_point() -> str:
    """
    Get the appropriate Vault mount point based on the current environment.

    Returns:
        str: The environment-specific mount point ('dev', 'stg', or 'prd')
    """
    logger.debug(f"Determining mount point for environment: {app_config.environment}")
    
    if app_config.is_prod():
        logger.info("Using 'prd' mount point for production environment")
        return "prd"
    elif app_config.is_stg():
        logger.info("Using 'stg' mount point for staging environment")
        return "stg"
    elif app_config.is_dev():
        logger.info("Using 'dev' mount point for development environment")
        return "dev"
    else:
        # Fallback to staging if environment can't be determined
        logger.warning(f"Unknown environment '{app_config.environment}', defaulting to 'stg' mount point")
        return "stg"


class WriteSecretRequest(BaseModel):
    """Model for writing a single key-value pair to a secret."""

    extended_path: str = Field(
        ...,
        description="Extended path after 'service/analytics-portal/' (e.g., 'aaaa/credentials')",
    )
    key: str = Field(..., description="Key name to set in the secret")
    value: str = Field(..., description="Value to set for the key")
    mount_point: Optional[str] = Field(
        None, description="Vault mount point (defaults to current environment: 'dev', 'stg', or 'prd')"
    )


class WriteSecretDataRequest(BaseModel):
    """Model for writing multiple key-value pairs to a secret."""

    extended_path: str = Field(
        ...,
        description="Extended path after 'service/analytics-portal/' (e.g., 'aaaa/credentials')",
    )
    data: dict[str, str] = Field(
        ..., description="Dictionary of key-value pairs to write"
    )
    mount_point: Optional[str] = Field(
        None, description="Vault mount point (defaults to current environment: 'dev', 'stg', or 'prd')"
    )


# class WriteSecretResponse(BaseModel):
#     """Model for write secret response."""

#     success: bool
#     path: str
#     message: str
#     secret: VaultSecret


class DeleteSecretRequest(BaseModel):
    """Model for deleting a secret."""

    extended_path: str = Field(
        ...,
        description="Extended path after 'service/analytics-portal/' (e.g., 'aaaa/credentials')",
    )
    mount_point: Optional[str] = Field(
        None, description="Vault mount point (defaults to current environment: 'dev', 'stg', or 'prd')"
    )


class DeleteSecretResponse(BaseModel):
    """Model for delete secret response."""

    success: bool
    path: str
    message: str


class CheckSecretExistenceRequest(BaseModel):
    """Model for checking secret existence."""

    extended_path: str = Field(
        ...,
        description="Extended path after 'service/analytics-portal/' (e.g., 'user_credentials/{hash}/openai')",
    )
    key: str = Field(..., description="Key name to check for existence")
    mount_point: Optional[str] = Field(
        None, description="Vault mount point (defaults to current environment: 'dev', 'stg', or 'prd')"
    )


class CheckSecretExistenceResponse(BaseModel):
    """Model for secret existence check response."""

    exists: bool
    path: str
    key: str
    message: str
    # New fields for fallback support
    has_fallback: bool = False
    fallback_source: Optional[str] = None
    fallback_message: Optional[str] = None


def _check_environment_fallback(
    token_type: str,
) -> tuple[bool, Optional[str], Optional[str]]:
    """
    Check if an environment variable fallback exists for the given token type.

    Args:
        token_type: The type of token to check (e.g., 'openai_token', 'enterprisegpt_token')

    Returns:
        Tuple of (has_fallback, env_var_name, fallback_message)
    """
    logger.debug(f"Checking environment fallback for token type: {token_type}")
    
    # Map token keys to environment variable names based on production/staging YAML
    token_env_mapping = {
        "openai_token": "OPENAI_API_KEY",
        "enterprisegpt_token": "ENTERPRISEGPT_API_KEY",
        "hubble_token": "HUBBLE_TOKEN",
        "midas_jwt": "MIDAS_API_JWT",
        "jarvis_token": "JARVIS_TOKEN",
    }

    env_var_name = token_env_mapping.get(token_type)
    if not env_var_name:
        logger.warning(f"No environment variable mapping found for token type: {token_type}")
        return False, None, None

    # Check if environment variable exists and has a non-empty value
    env_value = os.getenv(env_var_name)
    if env_value and env_value.strip():
        logger.info(f"Environment variable {env_var_name} is available for token type {token_type}")
        return True, env_var_name, f"Available as environment variable {env_var_name}"

    logger.debug(f"Environment variable {env_var_name} is not set or empty for token type {token_type}")
    return False, env_var_name, f"Environment variable {env_var_name} not set"


@vault_router.get(
    "/vault/secret/value-with-fallback",
    summary="Get Token Value with Environment Fallback",
    description="Get a token value from environment variables. Uses config-based environment variables as primary source.",
)
async def get_secret_value_with_fallback(
    extended_path: Annotated[
        str,
        Query(
            description="Extended path after 'service/analytics-portal/' (e.g., 'user_credentials/{hash}/openai')"
        ),
    ] = ...,
    key: Annotated[str, Query(description="Key name to retrieve")] = ...,
    mount_point: Annotated[
        Optional[str], Query(description="Vault mount point (defaults to current environment: 'dev', 'stg', or 'prd')")
    ] = None,
) -> dict:
    """Get a token value from environment variables (config-based)."""
    logger.info(f"Starting get_secret_value_with_fallback request - extended_path: '{extended_path}', key: '{key}', mount_point: '{mount_point}'")
    
    try:
        # Construct the full path: service/analytics-portal/{extended_path}
        full_path = f"service/analytics-portal/{extended_path.strip('/')}"
        logger.debug(f"Constructed full path: {full_path}")

        logger.info(
            f"API request to get secret value with fallback - path: '{full_path}', key: '{key}', mount: '{mount_point}'"
        )

        # # COMMENTED OUT: First try to get from vault
        # try:
        #     value = vault_service.get_secret_value(
        #         path=full_path, key=key, mount_point=mount_point
        #     )
        #     logger.info(f"Successfully retrieved key '{key}' from vault")
        #     return {
        #         "path": f"{mount_point or vault_service.mount_point}/{full_path}",
        #         "key": key,
        #         "value": value,
        #         "source": "vault",
        #         "message": "Retrieved from vault",
        #     }
        # except ValueError as e:
        #     # If vault fails, try fallback
        #     if "not found" in str(e).lower() or "invalid path" in str(e).lower():
        #         logger.info(
        #             f"Secret not found in vault, trying fallback for key '{key}'"
        #         )

        # Check for environment variable fallback
        logger.debug(f"Checking environment variable fallback for key: {key}")
        has_fallback, env_var_name, fallback_message = (
            _check_environment_fallback(key)
        )

        if has_fallback and env_var_name:
            env_value = os.getenv(env_var_name)
            if env_value and env_value.strip():
                logger.info(
                    f"Using environment variable '{env_var_name}' for key '{key}'"
                )
                result = {
                    "path": f"{mount_point or _get_environment_mount_point()}/{full_path}",
                    "key": key,
                    "value": env_value,
                    "source": "environment",
                    "fallback_env_var": env_var_name,
                    "message": f"Retrieved from environment variable {env_var_name}",
                }
                logger.debug(f"Successfully retrieved environment variable value for key '{key}'")
                return result

        # No fallback available
        logger.error(f"No environment variable available for key '{key}'. Available env vars: {list(os.environ.keys())[:10]}...")
        logger.error(f"Fallback check results - has_fallback: {has_fallback}, env_var_name: {env_var_name}, fallback_message: {fallback_message}")
        raise HTTPException(
            status_code=404,
            detail=f"No environment variable available for key '{key}'",
        )

        #     # Permission or other vault error
        #     raise HTTPException(status_code=403, detail=str(e)) from e

    except ValueError as e:
        logger.error(f"Client error getting secret value with fallback: {e}")
        if "permission denied" in str(e).lower():
            raise HTTPException(status_code=403, detail=str(e)) from e
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Server error getting secret value with fallback: {e}")
        logger.exception("Detailed error traceback for get_secret_value_with_fallback")
        raise HTTPException(status_code=500, detail="Internal server error") from e


# COMMENTED OUT: Vault service endpoints - using environment variables instead
# @vault_router.get(
#     "/vault/secrets",
#     response_model=VaultSecretsListResponse,
#     summary="List Vault Secrets",
#     description="List all secrets in a Vault mount point at the specified path.",
# )
# async def list_vault_secrets(
#     path: Annotated[
#         str, Query(description="Path within the mount to list secrets from")
#     ] = "",
#     mount_point: Annotated[
#         Optional[str], Query(description="Vault mount point (defaults to 'stg')")
#     ] = None,
# ) -> VaultSecretsListResponse:
#     """List secrets in a Vault mount point."""
#     try:
#         logger.info(
#             f"API request to list secrets - path: '{path}', mount: '{mount_point}'"
#         )
#         result = vault_service.list_secrets(path=path, mount_point=mount_point)
#         logger.info(f"Successfully listed {len(result.secrets)} secrets")
#         return result
#     except ValueError as e:
#         logger.error(f"Client error listing secrets: {e}")
#         raise HTTPException(status_code=403, detail=str(e)) from e
#     except Exception as e:
#         logger.error(f"Server error listing secrets: {e}")
#         raise HTTPException(status_code=500, detail="Internal server error") from e


# COMMENTED OUT: Read vault secret endpoint - using environment variables instead
# @vault_router.get(
#     "/vault/secret",
#     summary="Read Vault Secret",
#     description="Read a specific secret from Vault.",
# )
# async def read_vault_secret(
#     path: Annotated[
#         str, Query(description="Path to the secret within the mount")
#     ] = ...,
#     mount_point: Annotated[
#         Optional[str], Query(description="Vault mount point (defaults to 'stg')")
#     ] = None,
# ) -> VaultSecret:
#     """Read a specific secret from Vault."""
#     try:
#         logger.info(
#             f"API request to read secret - path: '{path}', mount: '{mount_point}'"
#         )
#         return vault_service.read_secret(path=path, mount_point=mount_point)
#     except ValueError as e:
#         logger.error(f"Client error reading secret: {e}")
#         # Check if it's a permission or not found error
#         if "permission denied" in str(e).lower():
#             raise HTTPException(status_code=403, detail=str(e)) from e
#         if "not found" in str(e).lower() or "invalid path" in str(e).lower():
#             raise HTTPException(status_code=404, detail=str(e)) from e
#         raise HTTPException(status_code=400, detail=str(e)) from e
#     except Exception as e:
#         logger.error(f"Server error reading secret: {e}")
#         raise HTTPException(status_code=500, detail="Internal server error") from e


# COMMENTED OUT: Get vault secret value endpoint - using environment variables instead
# @vault_router.get(
#     "/vault/secret/value",
#     summary="Get Vault Secret Value",
#     description="Get a specific key value from a Vault secret.",
# )
# async def get_vault_secret_value(
#     path: Annotated[
#         str, Query(description="Path to the secret within the mount")
#     ] = ...,
#     key: Annotated[str, Query(description="Key within the secret to retrieve")] = ...,
#     mount_point: Annotated[
#         Optional[str], Query(description="Vault mount point (defaults to 'stg')")
#     ] = None,
# ) -> dict:
#     """Get a specific key value from a Vault secret."""
#     try:
#         logger.info(
#             f"API request to get secret value - path: '{path}', key: '{key}', mount: '{mount_point}'"
#         )
#         value = vault_service.get_secret_value(
#             path=path, key=key, mount_point=mount_point
#         )
#         logger.info(f"Successfully retrieved key '{key}' from secret")
#         return {
#             "path": f"{mount_point or vault_service.mount_point}/{path}",
#             "key": key,
#             "value": value,
#         }
#     except ValueError as e:
#         logger.error(f"Client error getting secret value: {e}")
#         if "permission denied" in str(e).lower():
#             raise HTTPException(status_code=403, detail=str(e)) from e
#         if "not found" in str(e).lower() or "invalid path" in str(e).lower():
#             raise HTTPException(status_code=404, detail=str(e)) from e
#         raise HTTPException(status_code=400, detail=str(e)) from e
#     except Exception as e:
#         logger.error(f"Server error getting secret value: {e}")
#         raise HTTPException(status_code=500, detail="Internal server error") from e


@vault_router.get(
    "/vault/health",
    summary="Environment Variables Health Check",
    description="Check if required environment variables are available.",
)
async def vault_health_check() -> dict:
    """Check Vault service health."""
    logger.info("Starting environment variables health check")
    
    try:
        # # COMMENTED OUT: Vault service health check
        # result = vault_service.health_check()
        # logger.info("Vault health check successful")
        # return result

        # Check environment variables availability instead
        logger.debug("Checking environment variables availability")
        env_status = {}
        token_mapping = {
            "openai_token": "OPENAI_API_KEY",
            "enterprisegpt_token": "ENTERPRISEGPT_API_KEY",
            "hubble_token": "HUBBLE_TOKEN",
            "midas_jwt": "MIDAS_API_JWT",
            "jarvis_token": "JARVIS_TOKEN",
        }

        available_count = 0
        total_count = len(token_mapping)
        logger.debug(f"Checking {total_count} environment variables")

        for token_key, env_var in token_mapping.items():
            env_value = os.getenv(env_var)
            is_available = bool(env_value and env_value.strip())
            env_status[token_key] = {
                "env_var": env_var,
                "available": is_available,
                "value_length": len(env_value) if env_value else 0
            }
            if is_available:
                available_count += 1
            
            logger.debug(f"Environment variable {env_var} ({'available' if is_available else 'not available'})")

        logger.info(f"Environment variables health check: {available_count}/{total_count} available")

        # Debug information for staging issues
        logger.debug("Gathering debug information for health check")
        debug_info = {
            "environment": os.getenv("ENVIRONMENT", "unknown"),
            "secret_ini_path": os.getenv("SECRET_INI_PATH", "not_set"),
            "secret_ini_exists": False,
            "kubernetes_env": os.path.exists("/var/run/secrets/kubernetes.io/serviceaccount/token"),
            "aws_role_arn": os.getenv("AWS_ROLE_ARN", "not_set"),
        }

        # Check if secret.ini file exists
        secret_ini_path = os.getenv("SECRET_INI_PATH")
        logger.debug(f"SECRET_INI_PATH environment variable: {secret_ini_path}")
        
        if secret_ini_path:
            import os.path
            debug_info["secret_ini_exists"] = os.path.exists(secret_ini_path)
            logger.debug(f"secret.ini file exists: {debug_info['secret_ini_exists']}")
            
            if debug_info["secret_ini_exists"]:
                try:
                    with open(secret_ini_path, 'r') as f:
                        content = f.read()
                        debug_info["secret_ini_size"] = len(content)
                        logger.debug(f"secret.ini file size: {debug_info['secret_ini_size']} bytes")
                except Exception as e:
                    debug_info["secret_ini_read_error"] = str(e)
                    logger.error(f"Error reading secret.ini file: {e}")

        result = {
            "status": "healthy" if available_count > 0 else "warning",
            "auth_method": "environment_variables",
            "environment_variables": env_status,
            "summary": f"{available_count}/{total_count} environment variables available",
            "message": "Using environment variables for secret management",
            "debug": debug_info
        }
        
        logger.info(f"Health check completed with status: {result['status']}")
        return result

    except ValueError as e:
        logger.error(f"Vault health check failed: {e}")
        raise HTTPException(
            status_code=503, detail=f"Vault service unavailable: {e}"
        ) from e
    except Exception as e:
        logger.error(f"Vault health check error: {e}")
        logger.exception("Detailed error traceback for vault_health_check")
        raise HTTPException(status_code=500, detail="Internal server error") from e


@vault_router.get(
    "/vault/secret/exists",
    summary="Check Token Existence",
    description="Check if a specific token exists in vault without returning the actual value. Secure endpoint for frontend availability checks with fallback support.",
)
async def check_secret_existence(
    extended_path: Annotated[
        str,
        Query(
            description="Extended path after 'service/analytics-portal/' (e.g., 'user_credentials/{hash}/openai')"
        ),
    ] = ...,
    key: Annotated[str, Query(description="Key name to check for existence")] = ...,
    mount_point: Annotated[
        Optional[str], Query(description="Vault mount point (defaults to current environment: 'dev', 'stg', or 'prd')")
    ] = None,
) -> CheckSecretExistenceResponse:
    """Check if a token exists in vault without exposing the actual value, with environment variable fallback support."""
    logger.info(f"Starting check_secret_existence request - extended_path: '{extended_path}', key: '{key}', mount_point: '{mount_point}'")
    
    try:
        # Construct the full path: service/analytics-portal/{extended_path}
        full_path = f"service/analytics-portal/{extended_path.strip('/')}"
        logger.debug(f"Constructed full path: {full_path}")

        logger.info(
            f"API request to check token existence - path: '{full_path}', key: '{key}', mount: '{mount_point}'"
        )

        # Check for environment variable fallback first
        logger.debug(f"Checking environment variable fallback for key: {key}")
        has_fallback, fallback_source, fallback_message = _check_environment_fallback(
            key
        )
        logger.debug(f"Fallback check results - has_fallback: {has_fallback}, source: {fallback_source}")

        # # COMMENTED OUT: Try to read the secret to check existence
        # try:
        #     secret = vault_service.read_secret(path=full_path, mount_point=mount_point)

        #     # Check if the specific key exists in the secret and has a non-empty value
        #     if key in secret.data:
        #         value = secret.data[key]
        #         # Consider empty, None, or whitespace-only values as non-existent
        #         if value and str(value).strip():
        #             logger.info(f"Token '{key}' exists in vault")
        #             return CheckSecretExistenceResponse(
        #                 exists=True,
        #                 path=secret.path,
        #                 key=key,
        #                 message="Token exists in vault",
        #                 has_fallback=has_fallback,
        #                 fallback_source=fallback_source,
        #                 fallback_message=fallback_message,
        #             )
        #         logger.info(f"Token '{key}' exists in vault but is empty")
        #         return CheckSecretExistenceResponse(
        #             exists=False,
        #             path=secret.path,
        #             key=key,
        #             message="Token exists but is empty",
        #             has_fallback=has_fallback,
        #             fallback_source=fallback_source,
        #             fallback_message=fallback_message,
        #         )
        #     logger.info(f"Token '{key}' not found in vault")
        #     return CheckSecretExistenceResponse(
        #         exists=False,
        #         path=secret.path,
        #         key=key,
        #         message="Token key not found in secret",
        #         has_fallback=has_fallback,
        #         fallback_source=fallback_source,
        #         fallback_message=fallback_message,
        #     )
        # except ValueError as e:
        #     # Secret doesn't exist or not accessible - check for fallback
        #     mount = mount_point or vault_service.mount_point
        #     secret_path = f"{mount}/{full_path}"

        #     if "not found" in str(e).lower() or "invalid path" in str(e).lower():
        #         logger.info(f"Secret not found at {secret_path}, checking fallback")

        # Check if environment variable exists and has a value
        mount = mount_point or _get_environment_mount_point()
        secret_path = f"{mount}/{full_path}"
        logger.debug(f"Using mount point: {mount}, secret path: {secret_path}")

        if has_fallback and fallback_source:
            logger.debug(f"Checking environment variable: {fallback_source}")
            env_value = os.getenv(fallback_source)
            if env_value and env_value.strip():
                logger.info(f"Token '{key}' exists in environment variable '{fallback_source}' (length: {len(env_value)})")
                result = CheckSecretExistenceResponse(
                    exists=True,
                    path=secret_path,
                    key=key,
                    message="Token exists in environment variable",
                    has_fallback=True,
                    fallback_source=fallback_source,
                    fallback_message=fallback_message,
                )
                logger.debug(f"Returning positive existence check for key '{key}'")
                return result
            logger.info(f"Token '{key}' environment variable '{fallback_source}' is empty or not set")
            result = CheckSecretExistenceResponse(
                exists=False,
                path=secret_path,
                key=key,
                message="Token environment variable is empty or not set",
                has_fallback=True,
                fallback_source=fallback_source,
                fallback_message=fallback_message,
            )
            logger.debug(f"Returning negative existence check for key '{key}' - env var empty")
            return result
        
        logger.info(f"No environment variable mapping available for token '{key}'")
        result = CheckSecretExistenceResponse(
            exists=False,
            path=secret_path,
            key=key,
            message="No environment variable mapping available for this token",
            has_fallback=False,
            fallback_source=fallback_source,
            fallback_message=fallback_message,
        )
        logger.debug(f"Returning negative existence check for key '{key}' - no mapping")
        return result

        #     # Permission or other error
        #     raise HTTPException(status_code=403, detail=str(e)) from e

    except ValueError as e:
        logger.error(f"Client error checking token existence: {e}")
        if "permission denied" in str(e).lower():
            raise HTTPException(status_code=403, detail=str(e)) from e
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Server error checking token existence: {e}")
        # Add debug information to the error response
        debug_info = {
            "environment": os.getenv("ENVIRONMENT", "unknown"),
            "secret_ini_path": os.getenv("SECRET_INI_PATH", "not_set"),
            "error_type": type(e).__name__,
            "error_message": str(e)
        }
        logger.error(f"Debug info for token existence error: {debug_info}")
        logger.exception("Detailed error traceback for check_secret_existence")
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error - Environment: {debug_info['environment']}, Error: {str(e)}"
        ) from e


# COMMENTED OUT: Write vault secret endpoint - using environment variables instead
# @vault_router.post(
#     "/vault/secret",
#     summary="Write Single Key-Value to Analytics Portal Secret",
#     description="Write a single key-value pair to a secret in stg/service/analytics-portal/{extended_path}. If the secret exists, the key will be added/updated while preserving other keys.",
# )
# async def write_vault_secret(request: WriteSecretRequest) -> WriteSecretResponse:
#     """Write a single key-value pair to a Vault secret in the analytics-portal path."""
#     try:
#         # Construct the full path: service/analytics-portal/{extended_path}
#         full_path = f"service/analytics-portal/{request.extended_path.strip('/')}"

#         logger.info(
#             f"API request to write secret - path: '{full_path}', key: '{request.key}', mount: '{request.mount_point}'"
#         )

#         # Write the secret
#         result = vault_service.write_secret(
#             path=full_path,
#             key=request.key,
#             value=request.value,
#             mount_point=request.mount_point,
#         )

#         logger.info(f"Successfully wrote key '{request.key}' to secret {result.path}")

#         return WriteSecretResponse(
#             success=True,
#             path=result.path,
#             message=f"Successfully wrote key '{request.key}' to secret",
#             secret=result,
#         )

#     except ValueError as e:
#         logger.error(f"Client error writing secret: {e}")
#         if "permission denied" in str(e).lower():
#             raise HTTPException(status_code=403, detail=str(e)) from e
#         raise HTTPException(status_code=400, detail=str(e)) from e
#     except Exception as e:
#         logger.error(f"Server error writing secret: {e}")
#         raise HTTPException(status_code=500, detail="Internal server error") from e


# COMMENTED OUT: Write vault secret data endpoint - using environment variables instead
# @vault_router.post(
#     "/vault/secret/data",
#     summary="Write Multiple Key-Values to Analytics Portal Secret",
#     description="Write multiple key-value pairs to a secret in stg/service/analytics-portal/{extended_path}. This will completely replace the secret's data.",
# )
# async def write_vault_secret_data(
#     request: WriteSecretDataRequest,
# ) -> WriteSecretResponse:
#     """Write multiple key-value pairs to a Vault secret in the analytics-portal path."""
#     try:
#         # Construct the full path: service/analytics-portal/{extended_path}
#         full_path = f"service/analytics-portal/{request.extended_path.strip('/')}"

#         logger.info(
#             f"API request to write secret data - path: '{full_path}', keys: {list(request.data.keys())}, mount: '{request.mount_point}'"
#         )

#         # Write the secret data
#         result = vault_service.write_secret_data(
#             path=full_path, data=request.data, mount_point=request.mount_point
#         )

#         logger.info(
#             f"Successfully wrote {len(request.data)} keys to secret {result.path}"
#         )

#         return WriteSecretResponse(
#             success=True,
#             path=result.path,
#             message=f"Successfully wrote {len(request.data)} keys to secret",
#             secret=result,
#         )

#     except ValueError as e:
#         logger.error(f"Client error writing secret data: {e}")
#         if "permission denied" in str(e).lower():
#             raise HTTPException(status_code=403, detail=str(e)) from e
#         raise HTTPException(status_code=400, detail=str(e)) from e
#     except Exception as e:
#         logger.error(f"Server error writing secret data: {e}")
#         raise HTTPException(status_code=500, detail="Internal server error") from e


# COMMENTED OUT: Delete vault secret endpoint - using environment variables instead
# @vault_router.delete(
#     "/vault/secret",
#     summary="Delete Analytics Portal Secret",
#     description="Delete a secret from stg/service/analytics-portal/{extended_path}. This will completely remove the secret and all its data.",
# )
# async def delete_vault_secret(request: DeleteSecretRequest) -> DeleteSecretResponse:
#     """Delete a Vault secret in the analytics-portal path."""
#     try:
#         # Construct the full path: service/analytics-portal/{extended_path}
#         full_path = f"service/analytics-portal/{request.extended_path.strip('/')}"

#         logger.info(
#             f"API request to delete secret - path: '{full_path}', mount: '{request.mount_point}'"
#         )

#         # Delete the secret
#         vault_service.delete_secret(path=full_path, mount_point=request.mount_point)

#         mount = request.mount_point or vault_service.mount_point
#         secret_path = f"{mount}/{full_path}"

#         logger.info(f"Successfully deleted secret from {secret_path}")

#         return DeleteSecretResponse(
#             success=True,
#             path=secret_path,
#             message=f"Successfully deleted secret from {secret_path}",
#         )

#     except ValueError as e:
#         logger.error(f"Client error deleting secret: {e}")
#         if "permission denied" in str(e).lower():
#             raise HTTPException(status_code=403, detail=str(e)) from e
#         if "not found" in str(e).lower() or "invalid path" in str(e).lower():
#             raise HTTPException(status_code=404, detail=str(e)) from e
#         raise HTTPException(status_code=400, detail=str(e)) from e
#     except Exception as e:
#         logger.error(f"Server error deleting secret: {e}")
#         raise HTTPException(status_code=500, detail="Internal server error") from e

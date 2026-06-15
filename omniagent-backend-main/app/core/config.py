import logging
import os
from pathlib import Path

from llm_kit.config.parser import parse_config
from llm_kit.util.log import Logger
from pydantic import model_validator
from pydantic_settings import BaseSettings

# Use standard logging initially, as the custom logger isn't set up yet
std_logger = logging.getLogger(__name__)


class Environment:
    DEV = "dev"
    STG = "stg"
    PROD = "prd"
    PROD_ALT = "prod"


class AppConfig(BaseSettings):
    environment: str = Environment.DEV

    # MCP Server
    mcp_server_url: str = ""
    mcp_midas_url: str = ""  # Added for Midas MCP server URL
    mcp_hubble_url: str = ""
    hubble_graphql_url: str = ""
    mcp_superset_url: str = ""
    mcp_medallion_url: str = ""
    mcp_pdw_redshift_url: str = ""
    mcp_cortana_url: str = ""
    mcp_ace_context_url: str = ""  # ACE Context MCP server URL
    mcp_atlassian_url: str = ""  # Atlassian Rovo MCP server URL
    mcp_ring_url: str = ""  # Ring Ads Campaign Planning MCP server URL

    # Database
    postgres_db_user: str = ""
    postgres_db_password: str = ""
    postgres_db_host: str = ""
    postgres_db_port: int = 0
    postgres_db_name: str = ""
    postgres_max_overflow: int = 0  # Read from .ini files
    postgres_pool_size: int = 0     # Read from .ini files
    postgres_pool_timeout: int = 0  # Read from .ini files
    postgres_pool_recycle: int = 0  # Read from .ini files

    # EnterpriseGPT
    enterprisegpt_endpoint: str = ""
    enterprisegpt_api_key: str = ""
    enterprisegpt_private_endpoint: str = ""
    enterprisegpt_private_api_key: str = ""
    enterprisegpt_private_api_key_non_tracking: str = ""
    enterprisegpt_openai_api_version: str = ""

    hubble_token: str = ""
    jarvis_token: str = ""
    midas_api_jwt: str = ""
    jumpcloud_password: str = ""
    openai_api_key: str = ""
    openai_api_base: str = ""
    slack_bot_token: str = ""
    slack_app_token: str = ""
    slack_signing_secret: str = ""
    slack_client_id: str = ""
    slack_client_secret: str = ""
    topx_slack_bot_token: str = ""

    # Vault settings
    vault_url: str = ""
    vault_mount_point: str = ""

    # Vault AWS authentication
    vault_aws_auth_role: str = ""
    vault_aws_auth_mount: str = "aws"

    # LangSmith / LangChain
    langchain_endpoint: str = ""
    langchain_api_key: str = ""
    langchain_project: str = ""
    langchain_tracing_v2: str = ""
    langchain_tracing_sampling_rate: str = ""

    # OTel settings (defaults)
    otel_python_logging_auto_instrumentation_enabled: str = ""
    otel_exporter_otlp_endpoint: str = "127.0.0.1:4317"
    otel_excluded_endpoints: str = ""

    # Logging: DEBUG, INFO, WARNING, ERROR, EXCEPTION
    log_level: str = ""

    # OIDC settings
    oidc_provider_wellknown_endpoint: str = ""
    oidc_client_id: str = ""
    oidc_client_secret: str = ""
    oidc_scopes: str = ""

    # MIDAS config
    midas_client_id: str = ""
    midas_maneki_url: str = ""
    midas_api_prefix: str = ""  # e.g. /maneki for Maneki

    # Hubble
    hubble_client_id: str = ""

    # Superset
    superset_client_id: str = ""

    # PDW Redshift
    pdw_redshift_client_id: str = ""
    pdw_redshift_oauth_redirect_uri: str = ""

    # Glean (OAuth with PKCE - uses dynamic client registration)
    glean_client_id: str = ""
    mcp_glean_url: str = ""  # Base URL for both MCP and OAuth endpoints
    mcp_registry_url: str = ""  # MCP Skills Registry base URL
    glean_oauth_redirect_uri: str = ""  # OAuth callback URL

    # Atlassian Rovo MCP (OAuth)
    atlassian_client_id: str = ""
    atlassian_oauth_redirect_uri: str = ""  # OAuth callback URL

    # GitLab MCP (OAuth 2.1 with PKCE and dynamic client registration)
    mcp_gitlab_url: str = ""  # Base URL of the mcp-gitlab server
    gitlab_mcp_oauth_redirect_uri: str = ""  # OAuth callback URL

    # GitLab service account (used by portal-skills marketplace import)
    gitlab_base_url: str = "https://gitlab.example.net"
    gitlab_access_token: str = ""

    # Slack MCP (OAuth - confidential client with client_secret)
    slack_client_id: str = ""
    slack_client_secret: str = ""
    slack_oauth_redirect_uri: str = ""  # OAuth callback URL


    # Ring MCP
    ring_client_id: str = ""

    # Data Agent (DataGPT)
    datagpt_client_id: str = ""
    datagpt_api_url: str = ""

    # EvalsHub
    evalshub_api_key: str = ""
    evalshub_base_url: str = ""
    evalshub_console_url: str = ""
    evalshub_agent_identifier: str = ""

    # Session settings
    session_secret_key: str = ""
    chat_encryption_key: str = ""  # Base64-encoded 256-bit master key for message encryption
    mcp_encryption_key: str = ""  # Base64-encoded 256-bit key for MCP OAuth token encryption

    # Datadog settings
    dd_statsd_socket_path: str = ""

    # Datadog APM (Backend tracing)
    dd_service: str = "analytics-portal"
    dd_env: str = ""
    dd_version: str = "1.0.0"
    dd_trace_enabled: bool = True
    dd_logs_injection: bool = True

    # Redis settings
    redis_host: str = ""
    redis_port: int = 0            # Read from .ini files
    redis_max_connections: int = 0  # Read from .ini files
    redis_connection_timeout: int = 0  # Read from .ini files
    redis_oidc_max_connections: int = 0  # Read from .ini files (if configured)
    redis_use_cluster: bool = False  # Read from .ini files
    # Redis connection fine-tuning (read from .ini files)
    redis_health_check_interval: int = 0
    redis_tcp_keepidle: int = 0
    redis_tcp_keepintvl: int = 0
    redis_tcp_keepcnt: int = 0
    redis_scan_count: int = 0
    redis_max_scan_keys: int = 0
    redis_default_max_connections: int = 0
    redis_default_timeout: int = 0
    redis_min_socket_timeout: int = 0
    # Cache-specific settings (read from .ini files)
    cache_default_ttl_seconds: int = 0
    cache_unified_lock_ttl_seconds: int = 0

    # Auth settings
    auth_mode: str = ""

    # Scribe/Unfold-be API configuration
    scribe_endpoint: str = ""
    scribe_app_token: str = ""
    auth_login_redirect: str = ""
    oidc_callback_url: str = ""

    # S3 Configuration for visualization storage
    s3_bucket_path: str = ""
    s3_region: str = ""

    # AWS S3 Configuration
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_session_token: str = ""
    aws_default_region: str = ""

    # Google OAuth Configuration
    google_oauth_client_id: str = ""
    google_oauth_client_secret: str = ""
    google_oauth_redirect_uri: str = ""
    google_oauth_scopes: str = ""

    # Google Workspace MCP (corp-gws-mcp) — MCP OAuth 2.1 / JumpCloud SSO
    # No client_id/secret needed — dynamic client registration handles this per session
    mcp_corp_gws_url: str = ""  # Base URL of the corp-gws-mcp server

    # Agent Support Compass external navigation
    agent_support_compass_url: str = ""

    # Chat Replay external navigation
    chat_replay_url: str = ""

    # Enterprise Bench external navigation
    benchmark_url: str = ""

    # Frontend URL for generating links (omniagent-web)
    frontend_url: str = ""

    # Backend URL for generating links (omniagent-web)
    backend_url: str = ""

    # Conversation Summarization Settings
    # MUST be set in configs/dev.ini (or stg.ini/prd.ini) - no defaults
    summarization_threshold: float
    summarization_warning_threshold: float
    summarization_critical_threshold: float

    # Summarization Service Settings
    summary_temperature: float
    summary_timeout: int
    summary_compression_ratio_target: float

    # Tool result compaction
    tool_result_compaction_threshold: int = 500  # Chars above which tool results are compacted

    # File upload limits and storage thresholds
    file_max_size_mb: int = 100                 # Hard cap for all uploads (MB)
    file_storage_threshold_mb: int = 5          # Files >= this go to S3 instead of DB (MB)

    # Embedding configuration (pgvector)
    embedding_dimension: int = 1536             # text-embedding-3-small output dimension

    # Feature flags
    feature_use_message_encryption: int = 0  # 1 to enable message encryption, 0 to enable redaction
    feature_enable_tile_tools: int = 0  # 1 to enable tile tools, 0 to disable tile tools
    feature_load_agent_types_from_db: int = 1  # 1 to load agent types from database, 0 for YAML only
    feature_slack_tile_llm_routing: int = 0  # 1 to enable LLM-based tile routing for Slack new threads

    # Slack tile routing models (no defaults — must be set in config files)
    slack_tile_routing_primary_model: str = ""
    slack_tile_routing_fallback_model: str = ""

    @model_validator(mode="after")
    def _validate_slack_routing_models(self) -> "AppConfig":
        primary = self.slack_tile_routing_primary_model
        fallback = self.slack_tile_routing_fallback_model
        if self.feature_slack_tile_llm_routing:
            if not primary:
                raise ValueError(
                    "slack_tile_routing_primary_model must be set when "
                    "FEATURE_SLACK_TILE_LLM_ROUTING is non-zero"
                )
            if not fallback:
                raise ValueError(
                    "slack_tile_routing_fallback_model must be set when "
                    "FEATURE_SLACK_TILE_LLM_ROUTING is non-zero"
                )
        if primary and fallback and primary == fallback:
            raise ValueError(
                f"slack_tile_routing_primary_model and slack_tile_routing_fallback_model "
                f"must differ; both are set to '{primary}'"
            )
        return self

    @model_validator(mode="after")
    def _warn_missing_hubble_graphql_config(self) -> "AppConfig":
        if not self.hubble_token:
            std_logger.warning(
                "[Config] HUBBLE_TOKEN is not set — Hubble GraphQL features "
                "(schema search, table listing, column fetch) will fail. "
                "Set HUBBLE_TOKEN in secret.ini (use a service-account PAT for stg/prd)."
            )
        if not self.hubble_graphql_url:
            std_logger.warning(
                "[Config] HUBBLE_GRAPHQL_URL is not set — add it to your env ini file "
                "(dev.ini / stg.ini / prd.ini)."
            )
        return self

    def set_environment_variables(self) -> None:
        """Set environment variables from config."""
        std_logger.info("[Config] Setting environment variables from AppConfig...")

        # Setting environment variables required for LangSmith

        os.environ["LANGCHAIN_ENDPOINT"] = self.langchain_endpoint

        os.environ["LANGCHAIN_API_KEY"] = self.langchain_api_key

        os.environ["LANGCHAIN_PROJECT"] = self.langchain_project

        os.environ["LANGCHAIN_TRACING_V2"] = self.langchain_tracing_v2

        os.environ["ENTERPRISEGPT_API_KEY"] = self.enterprisegpt_api_key

        os.environ["HUBBLE_TOKEN"] = self.hubble_token

        os.environ["JARVIS_TOKEN"] = self.jarvis_token

        os.environ["JUMPCLOUD_PASSWORD"] = self.jumpcloud_password

        os.environ["MIDAS_API_JWT"] = self.midas_api_jwt
        os.environ["MIDAS_MANEKI_URL"] = self.midas_maneki_url
        os.environ["MIDAS_API_PREFIX"] = self.midas_api_prefix

        os.environ["OPENAI_API_KEY"] = self.openai_api_key

        os.environ["OPENAI_API_BASE"] = self.openai_api_base

        os.environ["VAULT_URL"] = self.vault_url

        os.environ["VAULT_MOUNT_POINT"] = self.vault_mount_point

        os.environ["SLACK_BOT_TOKEN"] = self.slack_bot_token
        os.environ["SLACK_APP_TOKEN"] = self.slack_app_token
        os.environ["SLACK_SIGNING_SECRET"] = self.slack_signing_secret

        os.environ["TOPX_SLACK_BOT_TOKEN"] = self.topx_slack_bot_token

        os.environ["LANGCHAIN_TRACING_SAMPLING_RATE"] = (
            self.langchain_tracing_sampling_rate
        )  # https://docs.smith.langchain.com/how_to_guides/tracing/sample_traces

        os.environ["OTEL_PYTHON_LOGGING_AUTO_INSTRUMENTATION_ENABLED"] = (
            self.otel_python_logging_auto_instrumentation_enabled
        )

        os.environ["OTEL_EXPORTER_OTLP_ENDPOINT"] = self.otel_exporter_otlp_endpoint

        os.environ["MCP_SERVER_URL"] = self.mcp_server_url
        os.environ["MCP_MIDAS_URL"] = self.mcp_midas_url
        os.environ["MCP_HUBBLE_URL"] = self.mcp_hubble_url
        os.environ["MCP_SUPERSET_URL"] = self.mcp_superset_url
        os.environ["MCP_MEDALLION_URL"] = self.mcp_medallion_url
        os.environ["MCP_GLEAN_URL"] = self.mcp_glean_url
        os.environ["MCP_PDW_REDSHIFT_URL"] = self.mcp_pdw_redshift_url
        os.environ["MCP_ACE_CONTEXT_URL"] = self.mcp_ace_context_url
        os.environ["MCP_ATLASSIAN_URL"] = self.mcp_atlassian_url
        os.environ["MCP_RING_URL"] = self.mcp_ring_url
        os.environ["MCP_CORP_GWS_URL"] = self.mcp_corp_gws_url
        os.environ["MCP_REGISTRY_URL"] = self.mcp_registry_url
        os.environ["GLEAN_OAUTH_REDIRECT_URI"] = self.glean_oauth_redirect_uri
        os.environ["PDW_REDSHIFT_OAUTH_REDIRECT_URI"] = self.pdw_redshift_oauth_redirect_uri
        os.environ["ATLASSIAN_OAUTH_REDIRECT_URI"] = self.atlassian_oauth_redirect_uri
        os.environ["SLACK_OAUTH_REDIRECT_URI"] = self.slack_oauth_redirect_uri

        # S3 configuration for visualization storage
        os.environ["S3_BUCKET_PATH"] = self.s3_bucket_path
        os.environ["S3_REGION"] = self.s3_region

        # Scribe endpoint
        os.environ["SCRIBE_ENDPOINT"] = self.scribe_endpoint
        os.environ["SCRIBE_APP_TOKEN"] = self.scribe_app_token

        # EvalsHub
        if self.evalshub_api_key:
            os.environ["EVALSHUB_API_KEY"] = self.evalshub_api_key
        os.environ["EVALSHUB_AGENT_IDENTIFIER"] = self.evalshub_agent_identifier
        os.environ["EVALSHUB_BASE_URL"] = self.evalshub_base_url
        os.environ["EVALSHUB_CONSOLE_URL"] = self.evalshub_console_url

        std_logger.info("[Config] Finished setting environment variables.")

    def is_dev(self) -> bool:
        return self.environment == Environment.DEV

    def is_stg(self) -> bool:
        return self.environment == Environment.STG

    def is_prod(self) -> bool:
        return self.environment == Environment.PROD or self.environment == Environment.PROD_ALT

    def get_frontend_url(self) -> str:
        """Get the frontend URL for the current environment."""

        # Use auth_login_redirect
        auth_login_redirect = self.auth_login_redirect
        if auth_login_redirect:
            # Extract base URL from auth_login_redirect (remove /dashboard suffix)
            base_url = auth_login_redirect.rstrip("/")
            base_url = base_url.removesuffix("/dashboard")
            return base_url



# initialize the app config
std_logger.info("[Config] Determining configuration paths...")
environment = os.environ.get("ENVIRONMENT", Environment.DEV)
config_path = Path(f"configs/{environment}.ini")
secret_ini_path = Path(os.environ.get("SECRET_INI_PATH", "configs/secret.ini"))
std_logger.info("[Config] Environment: %s, Config: %s, Secret: %s", environment, config_path, secret_ini_path)

# Validate config files exist
if not config_path.exists():
    std_logger.error("[Config] CRITICAL: Config file not found: %s", config_path)
    raise FileNotFoundError(f"Config file not found: {config_path}")
if not secret_ini_path.exists():
    std_logger.error("[Config] CRITICAL: Secret file not found: %s", secret_ini_path)
    raise FileNotFoundError(f"Secret file not found: {secret_ini_path}")

std_logger.info("[Config] Parsing configuration files...")
try:
    app_config_raw = parse_config(
        config_path=str(config_path),
        secret_path=str(secret_ini_path),
    )
    std_logger.info("[Config] Configuration files parsed successfully")
except Exception as e:
    std_logger.error("[Config] CRITICAL: Config parsing failed: %s", e)
    raise

std_logger.info("[Config] Initializing AppConfig model...")
try:
    app_config = AppConfig(**app_config_raw)
    std_logger.info("[Config] AppConfig initialized for environment: %s", app_config.environment)
except Exception as e:
    std_logger.error("[Config] CRITICAL: AppConfig initialization failed: %s", e)
    raise

std_logger.info("[Config] Setting environment variables based on parsed config...")
app_config.set_environment_variables()
std_logger.info("[Config] Environment variables set.")

# Set frontend URL for sharing functionality
app_config.frontend_url = app_config.get_frontend_url()
std_logger.info(f"[Config] Frontend URL set to: {app_config.frontend_url}")


std_logger.info("[Config] Determining log level...")
log_level_name = app_config.log_level.upper()
log_level = (
    getattr(logging, log_level_name)
    if hasattr(logging, log_level_name)
    else logging.INFO
)
std_logger.info("[Config] Log level determined as: %s", logging.getLevelName(log_level))

std_logger.info("[Config] Initializing custom logger...")
# Now initialize your custom logger
logger = Logger("app", log_level)
std_logger.info("[Config] Custom logger initialized.")

# Configure Python's root logger with intelligent filtering
# Strategy: Root logger at INFO, our app.* loggers at DEBUG, suppress noisy libraries
root_logger = logging.getLogger()
root_logger.setLevel(logging.INFO)  # Default to INFO, not DEBUG

# Only add handler if not already present (avoid duplicates)
if not any(isinstance(h, logging.StreamHandler) for h in root_logger.handlers):
    console_handler = logging.StreamHandler()
    console_handler.setLevel(log_level)  # Handler respects config level

    # Use a clear format with timestamp, level, and logger name
    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

# Enable DEBUG level for our app.* modules when LOG_LEVEL=DEBUG
if log_level == logging.DEBUG:
    app_logger = logging.getLogger("app")
    app_logger.setLevel(logging.DEBUG)
    std_logger.info("[Config] App logger set to DEBUG level")

# Suppress verbose third-party libraries
# These libraries generate excessive logs at DEBUG/INFO levels
noisy_loggers = [
    "httpx",           # HTTP client - connection pool logs
    "httpcore",        # httpx dependency
    "urllib3",         # HTTP library - SSL warnings, connections
    "sqlalchemy",      # Database ORM - query traces, pool logs
    "redis",           # Redis client - connection attempts
    "langchain",       # LangChain - agent execution traces
    "langgraph",       # LangGraph - graph execution
    "boto3",           # AWS SDK
    "botocore",        # boto3 dependency
    "asyncio",         # Asyncio internals
    "s3transfer",      # boto3 S3 operations
    "datadog",         # Datadog client
    "ddtrace",         # Datadog tracing
    "google",          # Google API clients
    "googleapiclient", # Google API client library
    "uvicorn.access",  # Uvicorn access logs (keep uvicorn.error)
]

for logger_name in noisy_loggers:
    logging.getLogger(logger_name).setLevel(logging.WARNING)

std_logger.info("[Config] Root logger configured with third-party filtering")
std_logger.info("[Config] Suppressed %d noisy third-party loggers", len(noisy_loggers))

std_logger.info("[Config] Logger configuration complete")

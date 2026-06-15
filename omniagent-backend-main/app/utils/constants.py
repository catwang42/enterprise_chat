"""
Shared constants for the analytics portal application.
"""

# Text Processing
MIN_TEXT_CONTENT_LENGTH = 10

# HTTP Status Codes
HTTP_TOO_MANY_REQUESTS = 429
HTTP_BAD_REQUEST = 400

# LangGraph Conversation Management
LANGGRAPH_MAX_MESSAGES = 150  # Much higher before triggering summarization

# Default Model Names (used across multiple components)
DEFAULT_OPENAI_MODEL = "gpt-4o"
DEFAULT_GOOGLE_MODEL = "google/gemini-1.5-flash"
DEFAULT_AZURE_AI_MODEL = "azure_ai/deepseek-r1"

# Default Model Configuration
DEFAULT_TEMPERATURE = 0.0  # Deterministic by default
DEFAULT_MAX_TOKENS = 500000
DEFAULT_TIMEOUT_SECONDS = 1200

# File Processing Defaults
DEFAULT_FILE_READ_MAX_ROWS = 1000
DEFAULT_FILE_CLEANUP_DAYS = 30
DEFAULT_SESSION_LIMIT = 50

# Redis Connection Defaults
DEFAULT_REDIS_MAX_CONNECTIONS = 200  # Default max connections per pool
DEFAULT_REDIS_SOCKET_CONNECT_TIMEOUT = 5  # Connection timeout in seconds
DEFAULT_REDIS_SOCKET_TIMEOUT = 10  # Socket timeout in seconds
DEFAULT_REDIS_HEALTH_CHECK_INTERVAL = 30  # Health check interval in seconds

# Redis Connection Pool Allocation (to prevent pool exhaustion)
# Total available connections are divided between services to prevent competition
REDIS_SESSION_POOL_SIZE = 80    # Session storage pool (40% of total)
REDIS_CACHE_POOL_SIZE = 60      # Cache service pool (30% of total)
REDIS_OIDC_POOL_SIZE = 60       # OIDC manager pool (30% of total)
# Total: 200 connections allocated across services

# Session Management Constants
SESSION_TTL_SECONDS = 86400     # 24 hours - standardized across all session components
SESSION_DATA_TTL_SECONDS = 86400  # Same as session TTL to prevent partial state loss

# Cache TTL Safety Constants
MIN_CACHE_TTL_SECONDS = 10      # Minimum cache TTL to prevent Redis thrashing
DEFAULT_CACHE_TTL_SECONDS = 300 # Fallback cache TTL (5 minutes) - never allow infinite cache

# Database Connection Pool Constants
DEFAULT_DB_POOL_SIZE = 200      # Base connection pool size
DEFAULT_DB_MAX_OVERFLOW = 50    # Additional connections when pool is full (total 250)
DEFAULT_DB_POOL_TIMEOUT = 30    # Seconds to wait for connection
DEFAULT_DB_POOL_RECYCLE = 3600  # Seconds before recreating connections (1 hour)

# Note: Tool call and thinking markers moved to app.streaming.constants

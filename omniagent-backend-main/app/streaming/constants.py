"""
Streaming-specific constants for real-time processing and event handling.
"""

from typing import ClassVar

# Timeout Configuration for Streaming
TOOL_CALL_TIMEOUT = 600  # 10 minutes per tool call for complex operations
OVERALL_TIMEOUT = 3600   # 1 hour total conversation for extended sessions
LAST_ACTIVITY_TIMEOUT = 1200  # 20 minutes since last activity

# Graceful Timeout Handling
GRACEFUL_TIMEOUT_WARNING = 3300  # 55 minutes - warn before hitting overall timeout
GRACEFUL_RESPONSE_TIME = 300     # 5 minutes - time allowed for graceful response after timeout events

# Content Preview Limits for Events
CONTENT_PREVIEW_LENGTH = 5000  # Increased for better visibility in extended conversations
TOOL_ARGS_PREVIEW_LENGTH = 5000  # More detail for complex tool arguments
MESSAGE_PREVIEW_LENGTH = 10000  # Much longer message previews

# Tool Call Markers for Serialization
TOOL_CALLS_START_MARKER = "__TOOL_CALLS__"
TOOL_CALLS_END_MARKER = "__TOOL_CALLS__"

# Native Thinking Support (ChatAnthropic with thinking parameter)
# No special markers needed - content comes structured from the API

# Event Types
EVENT_TYPE_SESSION_INIT = "session_init"
EVENT_TYPE_THINKING = "thinking"
EVENT_TYPE_CONTENT = "content"
EVENT_TYPE_TOOL_CALL = "tool_call"
EVENT_TYPE_TOOL_RESULT = "tool_result"
EVENT_TYPE_ERROR = "error"
EVENT_TYPE_TIMEOUT = "timeout"
EVENT_TYPE_FINAL_RESPONSE = "final_response"

# Streaming States
STREAMING_STATE_IDLE = "idle"
STREAMING_STATE_THINKING = "thinking"
STREAMING_STATE_PROCESSING = "processing"
STREAMING_STATE_TOOL_CALLING = "tool_calling"
STREAMING_STATE_COMPLETED = "completed"
STREAMING_STATE_ERROR = "error"
STREAMING_STATE_CANCELLED = "cancelled"

# EnterpriseGPT Custom LLM Defaults
ENTERPRISEGPT_DEFAULT_MAX_TOKENS = 400000  # Near-original capacity for complex text analysis
ENTERPRISEGPT_DEFAULT_THINKING_BUDGET = 200000  # Substantial thinking budget for deep reasoning
ENTERPRISEGPT_DEFAULT_TEMPERATURE = 1.0  # Required temperature for thinking mode
ENTERPRISEGPT_DEFAULT_ENDPOINT = "https://public-api.enterprisegpt.managed.catwalk-k8s.stg-example.com/aws/v1/messages"  # Default to staging for dev/stg

# Extended Thinking Configuration
EXTENDED_THINKING_INPUT_CHAR_THRESHOLD = 800000  # ~400K tokens estimated with images
EXTENDED_THINKING_FALLBACK_MAX_TOKENS = 12000  # Reasonable fallback for image analysis
EXTENDED_THINKING_IMAGE_MAX_TOKENS = 16000  # Dedicated limit for image + extended thinking scenarios
EXTENDED_THINKING_IMAGE_BUDGET = 8000  # Thinking budget when images are present

# Agent Configuration Defaults
AGENT_DEFAULT_RECURSION_LIMIT = 10000  # Default recursion limit for LangGraph agents
AGENT_MAX_TOOL_CALLS_WARNING = 10000   # Warn when approaching tool call limit

# Request Configuration Defaults
DEFAULT_REQUEST_TIMEOUT = 180  # Default timeout for agent requests in seconds
DEFAULT_MAX_TOKENS = 8000  # Default maximum tokens for agent responses
DEFAULT_THINKING_BUDGET_TOKENS = 5000  # Default thinking budget for extended thinking

# Model Temperature Defaults
DEFAULT_TEMPERATURE_DETERMINISTIC = 0.0  # For deterministic responses
DEFAULT_TEMPERATURE_THINKING = 1.0  # Required for thinking mode


# ===================================
# Streaming Configuration Class
# ===================================


# ===================================
# Unified Streaming Configuration
# ===================================

class StreamingConfig:
    """Centralized configuration for all streaming operations.

    This class serves as the single source of truth for all configuration
    constants used across the streaming module to eliminate duplication.
    """

    # ===================
    # BUFFER AND CONTENT LIMITS
    # ===================

    EMERGENCY_BUFFER_LIMIT = 2000
    DEBUG_PREVIEW_LENGTH = 300

    # Content length thresholds for different boundary types
    MIN_CONTENT_LENGTHS: ClassVar[dict[str, int]] = {
        "sentence": 10, "paragraph": 5, "linebreak": 15, "comma": 25,
        "space": 40, "meaningful": 20, "tool_result": 50
    }

    # Preview length limits for different content types
    PREVIEW_LENGTHS: ClassVar[dict[str, int]] = {
        "content": 100, "safety_net": 300, "processed": 200
    }

    # ===================
    # TABLE DETECTION
    # ===================

    TABLE_DETECTION: ClassVar[dict[str, int]] = {
        "min_pipe_count": 1, "min_line_length": 5,
        "pipe_tolerance": 1, "min_lines": 2
    }

    # ===================
    # TIMESTAMP MANAGEMENT
    # ===================

    # Unified timestamp configuration for all streaming operations
    TIMESTAMPS: ClassVar[dict[str, float]] = {
        "thinking_offset": 0.1,
        "base_increment": 0.05,
        "final_response_base": 0.15,
        "final_response_increment": 0.05,
        "notification_offset": 0.25,
        "summary_offset": 0.2
    }

    # ===================
    # AI PROCESSING CONFIGURATION
    # ===================

    # Unified AI processing limits and configuration
    AI_PROCESSING: ClassVar[dict[str, int | float]] = {
        "max_tokens_summary": 500,
        "summary_timeout": 30,
        "summary_temperature": 0.3,
        "max_content_for_doc": 2000
    }

    # ===================
    # EVENT MANAGEMENT
    # ===================

    # Event type constants
    EVENT_TYPES: ClassVar[dict[str, str]] = {
        "agent_response": "agent_response", "tool_call": "tool_call", "tool_response": "tool_response",
        "thinking_block": "thinking_block", "thinking_stream": "thinking_stream", "structured_output": "structured_output"
    }

    # Standard messages for different scenarios
    MESSAGES: ClassVar[dict[str, str]] = {
        "timeout": "[Request timed out]",
        "timeout_with_reason": "[Request timed out: {reason}]",
        "cancelled": "[Response was cancelled by user]",
        "processing_error": "Processing error occurred"
    }

    # ===================
    # ERROR HANDLING CONFIGURATION
    # ===================

    # Error type mapping for consistent error handling
    # Note: ValidationException is handled separately in errors.py to distinguish between
    # different types (orphaned tool calls vs input too long)
    ERROR_TYPE_MAPPING: ClassVar[dict[str, str]] = {
        "timeout": "api_timeout", "token": "token_limit", "limit": "token_limit",
        "network": "network_error", "connection": "network_error", "rate": "rate_limit",
        "input is too long": "conversation_too_long"
    }

    # Keywords for detecting recursion errors
    RECURSION_KEYWORDS: ClassVar[list[str]] = ["recursion limit", "graphrecursionerror"]

    # ===================
    # CONTENT PROCESSING
    # ===================

    # S3 content indicators for detection
    S3_INDICATORS: ClassVar[list[str]] = ["<img", "![Plot]("]

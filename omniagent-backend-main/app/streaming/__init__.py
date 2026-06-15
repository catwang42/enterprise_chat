"""
Streaming utilities package for real-time LangGraph event processing.

This package provides organized streaming functionality including:
- Event creation and conversion
- Tool call monitoring and handling
- Thinking content processing
- Error handling for streaming operations
- Core state management
"""

# Core streaming state
# Constants
# Agent configuration
from .agent_config import (
    bind_system_message_to_llm,
    configure_agent_with_limits,
    enhance_system_instructions,
    get_checkpointer_context,
    get_recursion_limit_config,
    setup_agent_config,
)
from .constants import (
    DEFAULT_MAX_TOKENS,
    DEFAULT_REQUEST_TIMEOUT,
    DEFAULT_THINKING_BUDGET_TOKENS,
    StreamingConfig,
)

# Content processing & S3 handling
from .content_processing import (
    ContentProcessor,
    StreamingThinkingParser,
    StructuredOutputHandler,
)

# Error handling
from .errors import (
    ErrorHandler,
    create_error_event,
    create_server_error_fallback_message,
    create_service_error_event,
    create_timeout_error_event,
    create_tool_timeout_event,
    create_unsupported_tools_error_event,
    handle_http_error,
    is_unsupported_tool_error,
)

# Event handling
from .events import (
    EventFactory,
    EventProcessor,
    FinalResponseProcessor,
    ResponseEventProcessor,
    SessionLogger,
    StreamingUtils,
    StreamProcessor,
    StructuredOutputProcessor,
    ThinkingEventProcessor,
    check_api_failure,
    check_extended_thinking_feedback,
    convert_langgraph_event_to_adk,
    process_streaming_event,
)

# Cache management
# Custom LLM implementations
from .extended_thinking import CacheManager, EnterpriseGPTChatAnthropic

# State Management (consolidated from core.py and orchestration.py)
from .state_management import (
    CancellationContext,
    CancellationHandler,
    EventStreamState,
    StateManager,
    check_and_create_extended_thinking_feedback,
    create_user_message,
    finalize_stream_processing,
    handle_cancellation,
    handle_main_streaming_loop,
    process_conversation_state_and_messages,
    reset_visualization_state,
)

# Storage & Database operations
from .storage import (
    ConversationManager,
    ConversationProcessor,
    DatabaseManager,
    ErrorStorageManager,
    StorageManager,
    handle_final_cleanup,
)

# Stream Management
from .stream_manager import (
    AgentDebugger,
    AgentWorkflow,
    ConsolidatedStreamResponse,
    StreamEvent,
    StreamingManager,
    create_react_agent,
)

# Thinking processing
from .thinking import (
    StreamingThinkingAnalyzer,
    ThinkingAnalysisEngine,
    ThinkingContentProcessor,
    ThinkingProcessor,
    generate_fallback_thinking,
    process_structured_thinking_content,
    process_thinking_content,
)

# Tool call management (consolidated from monitoring.py and tools.py)
from .tool_management import (
    GoogleToolTransformer,
    ToolCallMonitor,
    ToolCallSerializer,
    ToolEventHandlers,
    ToolFormatConverter,
    ToolManager,
    check_and_yield_timeouts,
)

# Visualization Service
from .visualization import VisualizationManager, VisualizationService

__all__ = [
    # Constants
    "DEFAULT_MAX_TOKENS",
    "DEFAULT_REQUEST_TIMEOUT",
    "DEFAULT_THINKING_BUDGET_TOKENS",
    "AgentDebugger",
    "AgentWorkflow",
    "CacheManager",
    "CancellationContext",
    "CancellationHandler",
    "ConsolidatedStreamResponse",
    "ContentProcessor",
    "ConversationManager",
    "ConversationProcessor",
    "DatabaseManager",
    "ErrorHandler",
    "ErrorStorageManager",
    "EventFactory",
    "EventProcessor",
    "EventStreamState",
    "EventStreamState",
    "FinalResponseProcessor",
    "GoogleToolTransformer",
    "EnterpriseGPTChatAnthropic",
    "ResponseEventProcessor",
    "StateManager",
    "StorageManager",
    "StreamEvent",
    "StreamProcessor",
    "StreamingConfig",
    "StreamingManager",
    "StreamingThinkingAnalyzer",
    "StreamingThinkingParser",
    "StreamingUtils",
    "StructuredOutputHandler",
    "StructuredOutputProcessor",
    "ThinkingAnalysisEngine",
    "ThinkingContentProcessor",
    "ThinkingEventProcessor",
    "ThinkingProcessor",
    "ToolCallMonitor",
    "ToolCallSerializer",
    "ToolEventHandlers",
    "ToolFormatConverter",
    "ToolManager",
    "VisualizationManager",
    "VisualizationService",
    "bind_system_message_to_llm",
    "check_and_create_extended_thinking_feedback",
    "check_and_yield_timeouts",
    "check_api_failure",
    "check_extended_thinking_feedback",
    "configure_agent_with_limits",
    "convert_langgraph_event_to_adk",
    "create_error_event",
    "create_react_agent",
    "create_server_error_fallback_message",
    "create_service_error_event",
    "create_timeout_error_event",
    "create_tool_timeout_event",
    "create_unsupported_tools_error_event",
    "create_user_message",
    "enhance_system_instructions",
    "finalize_stream_processing",
    "generate_fallback_thinking",
    "get_checkpointer_context",
    "get_recursion_limit_config",
    "handle_cancellation",
    "handle_final_cleanup",
    "handle_http_error",
    "handle_main_streaming_loop",
    "is_unsupported_tool_error",
    "process_conversation_state_and_messages",
    "process_streaming_event",
    "process_structured_thinking_content",
    "process_thinking_content",
    "reset_visualization_state",
    "run_langgraph_agent",
    "setup_agent_config",
]

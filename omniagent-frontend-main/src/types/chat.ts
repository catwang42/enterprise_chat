import React from 'react';

// ============== UNIFIED TYPE ALIASES ==============

// Common React state setters to reduce verbosity
export type SetFileAttachments = React.Dispatch<
  React.SetStateAction<FileAttachment[]>
>;
export type SetBoolean = React.Dispatch<React.SetStateAction<boolean>>;
export type SetString = React.Dispatch<React.SetStateAction<string>>;
export type SetNumber = React.Dispatch<React.SetStateAction<number>>;

// ============== CORE TYPES ==============

export interface FileAttachment {
  type: 'file' | 'image' | 'drive';
  name: string;
  content: string; // Base64 for files/images, URL/ID for drive files
  size?: string;
  mimeType?: string;
}

export interface RankableElement {
  id: string;
  name: string;
  icon: JSX.Element;
  enabled: boolean;
  rank: number;
  description?: string;
}

export interface RankedMCPSelection {
  id: string;
  rank: number;
}

// Tool selections map: null value means "all tools from server"
export type ToolSelectionsMap = Record<string, string[] | null>;

/** One row from `/api/conversations/history` (and shared-conversation) `messages` array. */
export interface ConversationHistoryMessage {
  role: string;
  content: string;
  /** Unix seconds (number) or ISO string, depending on API version */
  timestamp?: number | string;
  formatted_time?: string;
  token_count?: number;
  message_type?: string;
  /**
   * Set only for slack_thread_context messages: the speaker's display name (or UID
   * as fallback). Absent on all other message types.
   */
  sender?: string;
  /**
   * true → invoker's own pre-bot message (render on the right)
   * false → another participant's message (render on the left)
   * null → legacy row before is_invoker was written; fall back to role === 'user'
   * undefined → non-slack message; field absent in JSON
   */
  is_invoker?: boolean | null;
}

// Conversation history response from backend API
export interface ConversationHistoryResponse {
  session_id: string;
  messages: ConversationHistoryMessage[];
  total_messages: number;
  total_tokens: number | null; // Total tokens (messages + overhead, approximation)
  summarization_count: number | null; // Number of summarizations (accurate from DB)
  // Per-session token metadata — NULL for fresh or pre-deploy sessions.
  latest_actual_input_tokens?: number | null;
  latest_actual_output_tokens?: number | null;
  latest_system_tokens?: number | null;
  latest_tools_tokens?: number | null;
}

export enum AgentType {
  INSIGHTS_GENERATION = 'Insights Lab',
  INSIGHTS_DATA_AGENT = 'Insights powered by Data Agent',
  MARKETMUSE = 'MarketMuse',
  GEO_POI = 'Geo POI',
  FINSIGHT = 'Finsight',
  COUNTRY_INSIGHTS = 'Country Insights',
  FUNNELYTICS = 'Funnelytics',
  MEDALLION_ARCHITECTURE = 'Medallion Architecture',
  INSTRUMENTATION_VALIDATOR = 'Instrumentation Validator',
  STATSIG = 'StatSig',
  DATA_QUALITY_GENERATOR = 'Data Quality Generator',
  CONTEXTIQ = 'ContextIQ',
  CORTANA = 'Cortana',
  CORTANA_TEST = 'Cortana Test',
  MI6 = 'MI6',
  FINDATA_CHIMP = 'FinData Chimp',
  JARVIS = 'Jarvis',
  JARVIS_THAILAND = 'Jarvis Thailand',
  TOP40_SCORECARD = 'TopX',
  CONTRACTLAB = 'ContractLab',
  GFB_BI_HUB = 'GFB BI Hub',
  CX_SELF_SERVE = 'CX Self Serve',
  EXPEDITE = 'Expedite',
  ACE_INSIGHTS_LAB = 'ACE Insights Lab',
  CORTANA_DEV_1 = 'Cortana Dev 1',
  CORTANA_DEV_2 = 'Cortana Dev 2',
  CORTANA_DEV_3 = 'Cortana Dev 3',
  SNOOPY = 'Snoop-y',
  MARKET_INSIGHTS_HUNTING_FARMING = 'Market Insights - Hunting & Farming',
  FULFILMENT_ANALYTICS = 'Fulfilment Analytics',
  FULFILMENT_AGENT = 'Fulfilment Agent',
  EVALS_AGENT = 'Evals Agent',
  CAMPAIGN_PULSE = 'CampaignPulse',
  LENDING_INSIGHTS_LAB = 'Lending Insights Lab',
  PAYMENT_INSIGHTS_LAB = 'Payment Insights Lab',
}

export interface ModelSelection {
  llm_provider: 'openai' | 'anthropic' | 'google' | 'azure_ai';
  openai_model?: string;
  anthropic_model?: string;
  google_model?: string;
  azure_ai_model?: string;
  enable_extended_thinking?: boolean;
  thinking_budget_tokens?: number;
  // Optional temperature to control model creativity (0.0-2.0)
  temperature?: number;
}

export interface ModelConfiguration {
  agent_name: string;
  model_provider: string;
  model_name: string;
  model_id: string;
  locked_by: string;
  locked_at: string;
  is_locked?: boolean; // User-level lock status
}

export interface ModelSelectionPermission {
  can_change_model: boolean;
  username: string;
  locked_model?: ModelConfiguration;
}

// ============== MCP PERMISSION AND LOCK TYPES ==============

export interface MCPConfiguration {
  agent_name: string;
  mcp_servers: string[];
  mcp_ranking?: Array<{ id: string; rank: number }>;
  tool_selections?: ToolSelectionsMap;
  tool_ranking?: Record<string, Array<{ id: string; rank: number }>>;
  locked_by: string;
  locked_at: string;
  is_locked?: boolean; // User-level lock status
}

export interface MCPSelectionPermission {
  can_change_mcp: boolean;
  username: string;
  locked_configuration?: MCPConfiguration;
}

export interface MCPPermission {
  can_access_servers: Record<string, boolean>;
  available_servers: string[];
  username: string;
}

export interface MCPServerStatus {
  server_name: string;
  available: boolean;
  error_message?: string;
  tools?: Array<{
    name: string;
    description: string;
    parameters: {
      properties: Record<string, any>;
      required: string[];
    };
  }>;
}

export interface SetMCPConfigurationRequest {
  mcp_servers: string[];
  mcp_ranking?: Array<{ id: string; rank: number }>;
  tool_selections?: ToolSelectionsMap;
  tool_ranking?: Record<string, Array<{ id: string; rank: number }>>;
  is_admin_config?: boolean;
}

export interface MCPConfigurationResponse {
  success: boolean;
  message: string;
  configuration?: MCPConfiguration;
}

export interface EffectiveMCPConfiguration {
  agent_name: string;
  effective_mcp_configuration: {
    mcp_servers?: string[];
    mcp_ranking?: Array<{ id: string; rank: number }>;
    tool_selections?: ToolSelectionsMap;
    tool_ranking?: Record<string, Array<{ id: string; rank: number }>>;
    is_locked: boolean;
    locked_by?: string;
    locked_at?: string;
    user_selectable?: boolean;
    available_servers?: string[];
    mcp_servers_default?: string[];
    mcp_ranking_default?: Array<{ id: string; rank: number }>;
    tool_selections_default?: ToolSelectionsMap;
  };
  user_can_change: boolean;
  message: string;
}

// ============== TOOL METADATA TYPES ==============

export interface ToolExecutionMetadata {
  tool_name: string;
  args: Record<string, any>;
  execution_time_ms: number;
  status: 'success' | 'error';
  result_type: string;
  result_length: number;
  timestamp: number;
  // Error-specific fields
  error_type?: string;
  error_message?: string;
  stack_trace?: string;
}

export interface ToolCallData {
  tool: string;
  args: Record<string, any>;
  status?: string;
  metadata?: ToolExecutionMetadata;
}

export interface ToolResponseData {
  tool: string;
  result: any;
  status?: string;
  metadata?: ToolExecutionMetadata;
}

// ============== MESSAGE TYPES ==============

export interface MessageVote {
  upvoted: boolean;
  downvoted: boolean;
}

export interface Message {
  text: string;
  isUser: boolean;
  timestamp: Date;
  attachments?: FileAttachment[];
  vote?: MessageVote;
  isThinking?: boolean; // For real-time thinking content display
  isNotification?: boolean; // For system notifications
  notificationType?: 'success' | 'info' | 'warning' | 'error'; // Notification styling
  dismissible?: boolean; // Whether notification can be dismissed
  isStreaming?: boolean; // For progressive streaming display
  token_count?: number | null; // Token count for this message (null for older messages)
  cumulative_token_count?: number; // Cumulative token count from backend (authoritative)
  system_tokens?: number; // System prompt tokens separately
  tools_tokens?: number; // Tools overhead tokens separately
  summarization_count?: number; // Number of times conversation has been summarized
  visualizationTitle?: string; // Title extracted from paired tool call for visualizations
  toolResponse?: {
    // Structured tool response data (from live events)
    tool: string;
    result: any;
    status?: string;
    metadata?: any;
  };
  /**
   * Only set for slack_thread_context rows where is_invoker === false (other
   * participant). ChatBox uses this for initials avatar and label instead of the bot.
   */
  sender?: string;
}

// ============== EVENT PROCESSING TYPES ==============

export interface ChatEventCallbacks {
  onSessionId?: (sessionId: string) => void;
  onMessage?: (message: Message) => void;
  onToolCall?: (message: Message) => void;
  onToolResponse?: (message: Message) => void;
  onInterrupted?: () => void;
  onTokenCountUpdate?: (tokenData: {
    cumulativeTokenCount: number;
    systemTokens?: number;
    toolsTokens?: number;
    summarizationCount?: number;
    latestActualInputTokens?: number;
    latestActualOutputTokens?: number;
  }) => void;
  onSummarizationStart?: (message: Message) => void;
  onSummarizationResult?: (message: Message) => void;
}

// ============== RE-EXPORTS FROM SPLIT MODULES ==============
// Note: These will be imported from the split modules

// From processors/MessageProcessor.ts
export {
  MessageTypeDetector,
  TextProcessor,
  ThinkingProcessor,
} from '../processors/MessageProcessor';

// From utils/chat/ToolUtils.ts
export { ToolProcessor } from '../utils/chat/ToolUtils';

// From utils/chat/ChatUtils.ts
export {
  EnvironmentUtils,
  StateUtils,
  ErrorHandler,
  formatTime,
  formatFileSize,
  convertSandboxPathToBackendUrl,
} from '../utils/chat/ChatUtils';

// From utils/chat/ComponentUtils.ts
export { MessageStyler, VoteHandler } from '../utils/chat/ComponentUtils';

// From utils/chat/FileValidation.ts
export {
  SUPPORTED_FILE_TYPES,
  getSupportedExtensions,
  isFileTypeSupported,
  getUnsupportedFiles,
  showUnsupportedFileError,
} from '../utils/chat/FileValidation';

// From utils/chat/ModelUtils.ts
export {
  getMaxTemperatureForProvider,
  convertToModelSelection,
} from '../utils/chat/ModelUtils';

// From processors/EventProcessor.ts
export {
  processStreamingEvents,
  reconstructMessagesFromEvents,
  reconstructMessagesFromHistoryFormat,
  processToolCallEvent,
  processToolResponseEvent,
} from '../processors/EventProcessor';

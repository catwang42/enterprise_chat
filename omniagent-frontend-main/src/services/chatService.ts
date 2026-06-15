/* eslint-disable no-restricted-syntax */
import {
  FileAttachment,
  Message,
  AgentType,
  ModelSelection,
  ModelSelectionPermission,
  MCPPermission,
  MCPSelectionPermission,
  MCPConfiguration,
  MCPConfigurationResponse,
  SetMCPConfigurationRequest,
  EffectiveMCPConfiguration,
  processStreamingEvents,
  MCPServerStatus,
  ChatEventCallbacks,
  EnvironmentUtils,
  ToolSelectionsMap,
} from '@src/types/chat';
import { getBaseHostname, getBaseUrl } from '@helpers/utilsHelper';
import { clearSessionId } from '@utils/auth';

// Helper to build multimodal request parts from attachments
function buildMultimodalParts(
  attachments: FileAttachment[],
  text: string,
): any[] {
  const parts = [];
  for (const att of attachments) {
    if (att.type === 'image' || att.type === 'file') {
      parts.push({
        type: att.type,
        data: att.content,
        mime_type:
          att.mimeType ||
          (att.type === 'image' ? 'image/jpeg' : 'application/octet-stream'),
        name: att.name,
      });
    } else if (att.type === 'drive') {
      parts.push({
        type: 'drive',
        data: att.content,
        mime_type: att.mimeType || 'application/octet-stream',
        name: att.name,
      });
    }
  }
  if (text && text.trim().length > 0) {
    parts.push({ type: 'text', data: text });
  }
  return parts;
}

// Helper to build request body with model selection
function buildRequestBodyWithModel(
  baseBody: any,
  modelSelection?: ModelSelection,
): any {
  return {
    ...baseBody,
    ...(modelSelection && {
      llm_provider: modelSelection.llm_provider,
      openai_model: modelSelection.openai_model,
      anthropic_model: modelSelection.anthropic_model,
      google_model: modelSelection.google_model,
      azure_ai_model: modelSelection.azure_ai_model,
      enable_extended_thinking: modelSelection.enable_extended_thinking,
      thinking_budget_tokens: modelSelection.thinking_budget_tokens,
      temperature: modelSelection.temperature,
    }),
    stream: true,
  };
}

// Helper to build complete request body for multimodal input
export function buildMultimodalRequestBody(params: ChatRequestParams): any {
  const {
    text,
    attachments,
    sessionId,
    userId,
    title,
    isFirstMessage,
    agentType,
    agentName,
    modelSelection,
    mcpSelection,
    mcpRanking,
    toolSelections,
  } = params;

  const parts = buildMultimodalParts(attachments, text);
  const baseBody = {
    user_input: JSON.stringify(parts),
    session_id: sessionId,
    user_id: userId,
    username: userId,
    title: isFirstMessage ? text : title,
    agent_type: agentName || agentType,
    ...(mcpSelection && { enabled_mcps: mcpSelection }),
    ...(mcpRanking && { mcp_ranking: mcpRanking }),
    ...(toolSelections && { tool_selections: toolSelections }),
  };

  return buildRequestBodyWithModel(baseBody, modelSelection);
}

// Helper to build complete request body for text-only input
export function buildTextRequestBody(params: ChatRequestParams): any {
  const {
    text,
    sessionId,
    userId,
    title,
    isFirstMessage,
    agentType,
    agentName,
    modelSelection,
    mcpSelection,
    mcpRanking,
    toolSelections,
  } = params;

  const baseBody = {
    user_input: JSON.stringify([{ type: 'text', data: text }]),
    session_id: sessionId,
    user_id: userId,
    username: userId,
    title: isFirstMessage ? text : title,
    agent_type: agentName || agentType,
    ...(mcpSelection && { enabled_mcps: mcpSelection }),
    ...(mcpRanking && { mcp_ranking: mcpRanking }),
    ...(toolSelections && { tool_selections: toolSelections }),
  };

  return buildRequestBodyWithModel(baseBody, modelSelection);
}

// Helper to create request options
function createRequestOptions(abortSignal?: AbortSignal): RequestInit {
  return {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include' as RequestCredentials,
    ...(abortSignal && { signal: abortSignal }),
  };
}

// Helper to check if request has attachments
function hasAttachments(attachments: FileAttachment[]): boolean {
  return attachments.some(
    (att) =>
      att.type === 'file' || att.type === 'image' || att.type === 'drive',
  );
}

// Helper to check if agent is Data Agent
function isDataAgent(agentType?: AgentType): boolean {
  return agentType === AgentType.INSIGHTS_DATA_AGENT;
}

// Helper to build minimal request body for Data Agent endpoint
// Data Agent only accepts: user_input, session_id, user_id
export function buildDataAgentRequestBody(params: ChatRequestParams): any {
  const { text, attachments, sessionId, userId } = params;

  // Build user_input (same format as other endpoints)
  const userInput = hasAttachments(attachments)
    ? JSON.stringify(buildMultimodalParts(attachments, text))
    : JSON.stringify([{ type: 'text', data: text }]);

  return {
    user_input: userInput,
    ...(sessionId && { session_id: sessionId }),
    ...(userId && { user_id: userId }),
  };
}

export interface ChatRequestParams {
  text: string;
  attachments: FileAttachment[];
  sessionId: string;
  userId: string;
  title: string;
  isFirstMessage: boolean;
  agentType?: AgentType;
  agentName?: string;
  modelSelection?: ModelSelection;
  mcpSelection?: string[]; // List of enabled MCP IDs from the sidebar
  mcpRanking?: { id: string; rank: number }[]; // Ranking information for enabled MCPs
  toolSelections?: ToolSelectionsMap; // Tool selections for each MCP server (null value means "all tools")
  abortSignal?: AbortSignal;
  stream?: boolean;
}

export async function sendChatMessage(
  params: ChatRequestParams,
  callbacks: ChatEventCallbacks = {},
): Promise<void> {
  const { text, attachments, agentType, abortSignal } = params;
  const routeEndpoint = getBaseUrl();

  try {
    // Determine endpoint and request body based on agent type
    const isDataAgentRequest = isDataAgent(agentType);
    const endpoint = isDataAgentRequest
      ? `${routeEndpoint}/api/agent/adk/chat-data-agent`
      : `${routeEndpoint}/api/agent/adk/chat`;

    // Build request body based on agent type
    const requestBody = isDataAgentRequest
      ? buildDataAgentRequestBody(params)
      : hasAttachments(attachments)
        ? buildMultimodalRequestBody(params)
        : buildTextRequestBody(params);

    // For multimodal requests, extend the signal timeout to 120 s to accommodate
    // S3 upload + OCR time on the backend. Merge with any user-supplied abort signal.
    let effectiveSignal = abortSignal;
    if (!isDataAgentRequest && hasAttachments(attachments)) {
      const timeoutSignal = AbortSignal.timeout(120_000);
      effectiveSignal = abortSignal
        ? AbortSignal.any([abortSignal, timeoutSignal])
        : timeoutSignal;
    }

    // Make the API request
    const requestOptions = createRequestOptions(effectiveSignal);
    const response = await fetch(endpoint, {
      ...requestOptions,
      body: JSON.stringify(requestBody),
    });

    // Handle response errors
    if (!response.ok) {
      const errorData = await response.json();
      if (response.status === 401 && errorData.authenticated === false) {
        clearSessionId();
        window.location.href = `/login?redirectTo=${encodeURIComponent(window.location.pathname)}`;
        return;
      }
      throw new Error(
        `HTTP error! status: ${response.status}, details: ${JSON.stringify(errorData)}`,
      );
    }
    if (!response.body) throw new Error('No response body');

    // Process the streaming response using unified processor with resource management
    const reader = response.body.getReader();
    const decoder = new TextDecoder();

    try {
      await processStreamingEvents(reader, decoder, callbacks, abortSignal);
    } catch (error) {
      // Ensure reader cleanup on any error
      try {
        await reader.cancel();
      } catch (cleanupError) {
        console.warn('Error during stream reader cleanup:', cleanupError);
      }
      throw error;
    }
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      console.log('Chat request was aborted');
      callbacks.onInterrupted?.();
      return;
    }
    throw error;
  }
}

export interface ChatStatus {
  session_id: string;
  chat_status: 'running' | 'complete' | 'error' | 'cancelled' | null;
  chat_started_at: string | null;
  chat_ended_at: string | null;
  in_registry: boolean;
}

export async function getChatStatus(sessionId: string): Promise<ChatStatus> {
  const res = await fetch(
    `${getBaseUrl()}/api/agent/adk/chat/${encodeURIComponent(sessionId)}/status`,
    { credentials: 'include' },
  );
  if (!res.ok) {
    throw new Error(`getChatStatus failed: ${res.status}`);
  }
  return res.json();
}

export async function cancelChat(
  sessionId: string,
): Promise<{ session_id: string; found: boolean; remote_pending?: boolean }> {
  const res = await fetch(
    `${getBaseUrl()}/api/agent/adk/chat/${encodeURIComponent(sessionId)}/cancel`,
    { method: 'POST', credentials: 'include' },
  );
  if (!res.ok) {
    throw new Error(`cancelChat failed: ${res.status}`);
  }
  return res.json();
}

/**
 * Attach to the live event stream of an already-running chat turn.
 *
 * Returns 'attached' when the stream closes cleanly (CHAT_DONE sentinel) —
 * the caller should then refresh persisted history. Returns 'not-found' when
 * no run is active on the pod that served the request (404); the caller
 * should fall back to polling /status and reloading on terminal state.
 * Throws on other HTTP or network errors.
 */
export async function attachChatStream(
  sessionId: string,
  callbacks: ChatEventCallbacks,
  abortSignal?: AbortSignal,
): Promise<'attached' | 'not-found'> {
  const res = await fetch(
    `${getBaseUrl()}/api/agent/adk/chat/${encodeURIComponent(sessionId)}/stream`,
    {
      credentials: 'include',
      ...(abortSignal && { signal: abortSignal }),
    },
  );
  if (res.status === 404) {
    return 'not-found';
  }
  if (!res.ok) {
    throw new Error(`attachChatStream failed: ${res.status}`);
  }
  if (!res.body) {
    throw new Error('No response body');
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  try {
    await processStreamingEvents(reader, decoder, callbacks, abortSignal);
  } finally {
    try {
      await reader.cancel();
    } catch {
      /* ignore */
    }
  }
  return 'attached';
}

// Helper to get route endpoint
function getRouteEndpoint(): string {
  return getBaseUrl();
}

// Helper to make authenticated API request
async function makeAuthenticatedRequest(
  url: string,
  options: RequestInit = {},
): Promise<Response> {
  return fetch(url, {
    credentials: 'include',
    ...options,
  });
}

// Helper to handle API response with logging
async function handleApiResponse<T>(
  response: Response,
  operationName: string,
  url: string,
): Promise<T | null> {
  if (response.ok) {
    const data = await response.json();
    console.log(`${operationName} received:`, data);
    // For effective config, log the lock status specifically
    if (
      operationName.includes('Effective MCP configuration') ||
      operationName.includes('effective')
    ) {
      const effectiveMcpConfig = (data as any)?.effective_mcp_configuration;
      console.log(
        `[handleApiResponse] ${operationName} - Full effective_mcp_configuration:`,
        effectiveMcpConfig,
      );
      console.log(`[handleApiResponse] ${operationName} - Lock status:`, {
        is_locked: effectiveMcpConfig?.is_locked,
        locked_by: effectiveMcpConfig?.locked_by,
        locked_at: effectiveMcpConfig?.locked_at,
        mcp_servers: effectiveMcpConfig?.mcp_servers,
        user_can_change: (data as any)?.user_can_change,
      });
    }
    return data;
  }
  console.error(
    `Error ${operationName.toLowerCase()}:`,
    response.status,
    response.statusText,
  );
  return null;
}

// Helper to handle API errors for configuration operations
async function handleConfigurationApiResponse(
  response: Response,
  operationName: string,
): Promise<MCPConfigurationResponse | null> {
  if (response.ok) {
    const result = await response.json();
    console.log(`${operationName} successfully:`, result);
    return result;
  }
  console.error(
    `Error ${operationName.toLowerCase()}:`,
    response.status,
    response.statusText,
  );
  const errorData = await response.json().catch(() => ({}));
  return {
    success: false,
    message:
      errorData.detail || `HTTP ${response.status}: ${response.statusText}`,
  };
}

/**
 * Fetch model selection permissions for a specific agent
 */
export async function getModelSelectionPermissions(
  agentName: string,
): Promise<ModelSelectionPermission | null> {
  try {
    const routeEndpoint = getRouteEndpoint();
    const url = `${routeEndpoint}/api/model-selection/permissions/${agentName}`;
    console.log('Fetching model selection permissions from:', url);

    const response = await makeAuthenticatedRequest(url, { method: 'GET' });
    return handleApiResponse<ModelSelectionPermission>(
      response,
      'Model selection permissions',
      url,
    );
  } catch (error) {
    console.error('Error fetching model selection permissions:', error);
    return null;
  }
}

/**
 * Get the effective model configuration for a specific agent (including locks)
 */
export async function getEffectiveModelConfiguration(
  agentName: string,
): Promise<any> {
  try {
    const routeEndpoint = getRouteEndpoint();
    const url = `${routeEndpoint}/api/model-selection/effective-model/${agentName}`;
    console.log('Fetching effective model configuration from:', url);

    const response = await makeAuthenticatedRequest(url, { method: 'GET' });
    return handleApiResponse(response, 'Effective model configuration', url);
  } catch (error) {
    console.error('Error fetching effective model configuration:', error);
    return null;
  }
}

/**
 * Fetch extended thinking selection permissions for a specific agent
 */
export async function getExtendedThinkingSelectionPermissions(
  agentName: string,
): Promise<any> {
  try {
    const routeEndpoint = getRouteEndpoint();
    const url = `${routeEndpoint}/api/extended-thinking-selection/permissions/${agentName}`;
    console.log('Fetching extended thinking selection permissions from:', url);

    const response = await makeAuthenticatedRequest(url, { method: 'GET' });
    return handleApiResponse(
      response,
      'Extended thinking selection permissions',
      url,
    );
  } catch (error) {
    console.error(
      'Error fetching extended thinking selection permissions:',
      error,
    );
    return null;
  }
}

/**
 * Get the effective extended thinking configuration for a specific agent (including locks)
 */
export async function getEffectiveExtendedThinkingConfiguration(
  agentName: string,
): Promise<any> {
  try {
    const routeEndpoint = getRouteEndpoint();
    const url = `${routeEndpoint}/api/extended-thinking-selection/effective-extended-thinking/${agentName}`;
    console.log(
      'Fetching effective extended thinking configuration from:',
      url,
    );

    const response = await makeAuthenticatedRequest(url, { method: 'GET' });
    return handleApiResponse(
      response,
      'Effective extended thinking configuration',
      url,
    );
  } catch (error) {
    console.error(
      'Error fetching effective extended thinking configuration:',
      error,
    );
    return null;
  }
}

// ============== MCP PERMISSION AND LOCK API METHODS ==============

/**
 * Get user permissions for MCP server access
 */
export async function getMCPPermissions(): Promise<MCPPermission | null> {
  try {
    const routeEndpoint = getRouteEndpoint();
    const url = `${routeEndpoint}/api/mcp/permissions`;
    console.log('Fetching MCP permissions from:', url);

    const response = await makeAuthenticatedRequest(url, { method: 'GET' });
    return handleApiResponse<MCPPermission>(response, 'MCP permissions', url);
  } catch (error) {
    console.error('Error fetching MCP permissions:', error);
    return null;
  }
}

/**
 * Get MCP selection permissions for a specific agent
 */
export async function getMCPSelectionPermissions(
  agentName: string,
): Promise<MCPSelectionPermission | null> {
  try {
    const routeEndpoint = getRouteEndpoint();
    const url = `${routeEndpoint}/api/mcp/config/permissions/${agentName}`;
    console.log('Fetching MCP selection permissions from:', url);

    const response = await makeAuthenticatedRequest(url, { method: 'GET' });
    return handleApiResponse<MCPSelectionPermission>(
      response,
      'MCP selection permissions',
      url,
    );
  } catch (error) {
    console.error('Error fetching MCP selection permissions:', error);
    return null;
  }
}

/**
 * Get locked MCP configuration for a specific agent
 */
export async function getMCPConfiguration(
  agentName: string,
): Promise<MCPConfiguration | null> {
  try {
    const routeEndpoint = getRouteEndpoint();
    const url = `${routeEndpoint}/api/mcp/config/${agentName}`;
    console.log('Fetching MCP configuration from:', url);

    const response = await makeAuthenticatedRequest(url, { method: 'GET' });

    if (response.ok) {
      const config = await response.json();
      console.log('MCP configuration received:', config);
      return config;
    }
    if (response.status === 404) {
      // No configuration found - this is normal
      console.log('No MCP configuration found for agent:', agentName);
      return null;
    }
    console.error(
      'Error fetching MCP configuration:',
      response.status,
      response.statusText,
    );
    return null;
  } catch (error) {
    console.error('Error fetching MCP configuration:', error);
    return null;
  }
}

/**
 * Set MCP configuration for a specific agent (admin only)
 */
export async function setMCPConfiguration(
  agentName: string,
  configuration: SetMCPConfigurationRequest,
): Promise<MCPConfigurationResponse | null> {
  try {
    const routeEndpoint = getRouteEndpoint();
    const url = `${routeEndpoint}/api/mcp/config/${agentName}`;
    console.log('Setting MCP configuration for:', agentName, configuration);

    const response = await makeAuthenticatedRequest(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(configuration),
    });

    return handleConfigurationApiResponse(response, 'MCP configuration set');
  } catch (error) {
    console.error('Error setting MCP configuration:', error);
    return {
      success: false,
      message:
        error instanceof Error ? error.message : 'Unknown error occurred',
    };
  }
}

/**
 * Delete MCP configuration for a specific agent (admin only)
 */
export async function deleteMCPConfiguration(
  agentName: string,
): Promise<MCPConfigurationResponse | null> {
  try {
    const routeEndpoint = getRouteEndpoint();
    const url = `${routeEndpoint}/api/mcp/config/${agentName}`;
    console.log('Deleting MCP configuration for:', agentName);

    const response = await makeAuthenticatedRequest(url, { method: 'DELETE' });
    return handleConfigurationApiResponse(
      response,
      'MCP configuration deleted',
    );
  } catch (error) {
    console.error('Error deleting MCP configuration:', error);
    return {
      success: false,
      message:
        error instanceof Error ? error.message : 'Unknown error occurred',
    };
  }
}

/**
 * Get effective MCP configuration for a specific agent (including locks and permissions)
 */
export async function getEffectiveMCPConfiguration(
  agentName: string,
): Promise<EffectiveMCPConfiguration | null> {
  try {
    const routeEndpoint = getRouteEndpoint();
    const url = `${routeEndpoint}/api/mcp/effective-config/${agentName}`;
    console.log('Fetching effective MCP configuration from:', url);

    const response = await makeAuthenticatedRequest(url, { method: 'GET' });
    return handleApiResponse<EffectiveMCPConfiguration>(
      response,
      'Effective MCP configuration',
      url,
    );
  } catch (error) {
    console.error('Error fetching effective MCP configuration:', error);
    return null;
  }
}

/**
 * Get all MCP configurations (admin only)
 */
export async function getAllMCPConfigurations(): Promise<
  MCPConfiguration[] | null
> {
  try {
    const routeEndpoint = getRouteEndpoint();
    const url = `${routeEndpoint}/api/mcp/config`;
    console.log('Fetching all MCP configurations from:', url);

    const response = await makeAuthenticatedRequest(url, { method: 'GET' });
    return handleApiResponse<MCPConfiguration[]>(
      response,
      'All MCP configurations',
      url,
    );
  } catch (error) {
    console.error('Error fetching all MCP configurations:', error);
    return null;
  }
}

/**
 * Check MCP server availability with permissions
 */
export async function checkMCPServerAvailability(
  serverNames: string[],
): Promise<Record<string, MCPServerStatus> | null> {
  try {
    const routeEndpoint = getRouteEndpoint();
    const url = `${routeEndpoint}/api/mcp/check-availability`;
    console.log('Checking MCP server availability for:', serverNames);

    const response = await makeAuthenticatedRequest(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(serverNames),
    });

    return handleApiResponse<Record<string, MCPServerStatus>>(
      response,
      'MCP server availability',
      url,
    );
  } catch (error) {
    console.error('Error checking MCP server availability:', error);
    return null;
  }
}

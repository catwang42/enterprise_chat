/**
 * MCP User Lock Service
 * Handles user-specific MCP and Model configuration locks for Insights Lab
 *
 * User-level locks allow individual users to save and persist their preferences
 * across sessions. This is different from admin locks which apply to all users.
 */

import { getBaseUrl } from '@helpers/utilsHelper';
import { ToolSelectionsMap } from '@src/types/chat';

// ============== TYPE DEFINITIONS ==============

export interface UserMCPConfiguration {
  agent_name: string;
  mcp_servers: string[];
  mcp_ranking?: Array<{ id: string; rank: number }>;
  tool_selections?: ToolSelectionsMap;
  is_locked: boolean;
  locked_by: string;
  locked_at: string;
}

export interface UserModelConfiguration {
  agent_name: string;
  model_provider: string;
  model_name: string;
  model_id: string;
  is_locked: boolean;
  locked_by: string;
  locked_at: string;
}

export interface EffectiveUserMCPConfiguration {
  agent_name: string;
  effective_mcp_configuration: {
    mcp_servers?: string[];
    mcp_ranking?: Array<{ id: string; rank: number }>;
    tool_selections?: ToolSelectionsMap;
    mcp_servers_default?: string[];
    mcp_ranking_default?: Array<{ id: string; rank: number }>;
    tool_selections_default?: ToolSelectionsMap;
    is_locked: boolean;
    locked_by?: string;
    locked_at?: string;
  };
  user_can_change: boolean;
  message: string;
}

export interface EffectiveUserModelConfiguration {
  agent_name: string;
  effective_model_configuration: {
    model_provider: string;
    model_name: string;
    model_id: string;
    // Note: Backend doesn't have is_locked column - lock status is determined by locked_by
    // If locked_by exists, it's locked. If locked_by is null/empty, it's unlocked.
    locked_by?: string;
    locked_at?: string;
  };
  user_can_change: boolean;
  message: string;
}

export interface SaveMCPPreferencesRequest {
  mcp_servers: string[];
  mcp_ranking?: Array<{ id: string; rank: number }>;
  tool_selections?: ToolSelectionsMap;
}

export interface SaveModelPreferenceRequest {
  model_provider: string;
  model_name: string;
  model_id: string;
}

export interface UserTemperatureConfiguration {
  agent_name: string;
  temperature: number;
  is_locked: boolean;
  locked_by: string;
  locked_at: string;
}

export interface EffectiveUserTemperatureConfiguration {
  agent_name: string;
  effective_temperature: {
    temperature: number;
    locked_by?: string;
    locked_at?: string;
  };
  user_can_change: boolean;
  message: string;
}

export interface SaveTemperaturePreferenceRequest {
  temperature: number;
}

export interface ApiResponse {
  success: boolean;
  message: string;
  configuration?: UserMCPConfiguration | UserModelConfiguration | UserTemperatureConfiguration;
}

// ============== HELPER FUNCTIONS ==============

/**
 * Helper to make authenticated API requests
 */
async function makeAuthenticatedRequest(
  url: string,
  options: RequestInit = {}
): Promise<Response> {
  return fetch(url, {
    credentials: 'include',
    ...options,
  });
}

/**
 * Helper to handle API responses
 */
async function handleApiResponse<T>(
  response: Response,
  operationName: string
): Promise<T | null> {
  if (response.ok) {
    const data = await response.json();
    return data;
  }

  if (response.status === 404) {
    // No configuration found - this is normal for first-time users
    return null;
  }

  console.error(
    `[mcpUserLockService] ${operationName} failed:`,
    response.status,
    response.statusText
  );

  try {
    const errorData = await response.json();
    console.error(`[mcpUserLockService] Error details:`, errorData);
  } catch {
    // Error response may not be JSON
  }

  return null;
}

// ============== MCP USER LOCK API METHODS ==============

/**
 * Get user's saved MCP configuration
 * This fetches the user-specific configuration if one exists
 *
 * @param agentName - Agent name (e.g., 'insights_generation')
 * @returns User's MCP configuration or null if none exists
 */
export async function getUserMCPConfig(
  agentName: string
): Promise<UserMCPConfiguration | null> {
  try {
    const baseUrl = getBaseUrl();
    const url = `${baseUrl}/api/mcp/config/${agentName}`;

    const response = await makeAuthenticatedRequest(url, { method: 'GET' });
    return handleApiResponse<UserMCPConfiguration>(response, 'Get user MCP config');
  } catch (error) {
    console.error('[mcpUserLockService] Error fetching user MCP config:', error);
    return null;
  }
}

/**
 * Get effective MCP configuration for user
 * This returns the configuration that will be used (user config or admin config or default)
 *
 * @param agentName - Agent name (e.g., 'insights_generation')
 * @returns Effective MCP configuration
 */
export async function getEffectiveUserMCPConfig(
  agentName: string
): Promise<EffectiveUserMCPConfiguration | null> {
  try {
    const baseUrl = getBaseUrl();
    const url = `${baseUrl}/api/mcp/effective-config/${agentName}`;

    const response = await makeAuthenticatedRequest(url, { method: 'GET' });
    return handleApiResponse<EffectiveUserMCPConfiguration>(
      response,
      'Get effective MCP config'
    );
  } catch (error) {
    console.error('[mcpUserLockService] Error fetching effective MCP config:', error);
    return null;
  }
}

/**
 * Save user's MCP preferences (creates or updates user-specific lock)
 * Backend automatically uses the authenticated username for user-specific agents
 *
 * @param agentName - Agent name (e.g., 'insights_generation')
 * @param preferences - MCP servers, ranking, and tool selections to save
 * @returns API response with success status
 */
export async function saveUserMCPPreferences(
  agentName: string,
  preferences: SaveMCPPreferencesRequest
): Promise<ApiResponse> {
  try {
    const baseUrl = getBaseUrl();
    const url = `${baseUrl}/api/mcp/config/${agentName}`;

    const response = await makeAuthenticatedRequest(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(preferences),
    });

    if (response.ok) {
      const result = await response.json();
      return {
        success: true,
        message: 'MCP preferences saved successfully',
        configuration: result.configuration || result,
      };
    }

    const errorData = await response.json().catch(() => ({}));
    return {
      success: false,
      message: errorData.detail || `HTTP ${response.status}: ${response.statusText}`,
    };
  } catch (error) {
    console.error('[mcpUserLockService] Error saving MCP preferences:', error);
    return {
      success: false,
      message: error instanceof Error ? error.message : 'Unknown error occurred',
    };
  }
}

/**
 * Unlock user's MCP preferences
 * Sets is_locked=false but keeps the configuration data
 * Users can re-lock with the same settings later
 *
 * @param agentName - Agent name (e.g., 'insights_generation')
 * @returns API response with success status
 */
export async function unlockUserMCPPreferences(
  agentName: string
): Promise<ApiResponse> {
  try {
    const baseUrl = getBaseUrl();
    const url = `${baseUrl}/api/mcp/config/${agentName}/unlock`;

    const response = await makeAuthenticatedRequest(url, {
      method: 'POST',
    });

    if (response.ok) {
      const result = await response.json();
      return {
        success: true,
        message: 'MCP preferences unlocked successfully',
      };
    }

    // Handle 404 - endpoint might not be deployed yet
    if (response.status === 404) {
      console.warn('[mcpUserLockService] Unlock endpoint returned 404. Backend may not be deployed yet.');
      return {
        success: false,
        message: 'Unlock endpoint not found (404). Please ensure backend is updated and deployed.',
      };
    }

    const errorData = await response.json().catch(() => ({}));
    return {
      success: false,
      message: errorData.detail || `HTTP ${response.status}: ${response.statusText}`,
    };
  } catch (error) {
    console.error('[mcpUserLockService] Error unlocking MCP preferences:', error);
    return {
      success: false,
      message: error instanceof Error ? error.message : 'Unknown error occurred',
    };
  }
}

// ============== MODEL USER LOCK API METHODS ==============

/**
 * Get user's saved model configuration
 *
 * @param agentName - Agent name (e.g., 'insights_generation')
 * @returns User's model configuration or null if none exists
 */
export async function getUserModelConfig(
  agentName: string
): Promise<UserModelConfiguration | null> {
  try {
    const baseUrl = getBaseUrl();
    const url = `${baseUrl}/api/model-selection/config/${agentName}`;

    const response = await makeAuthenticatedRequest(url, { method: 'GET' });
    return handleApiResponse<UserModelConfiguration>(response, 'Get user model config');
  } catch (error) {
    console.error('[mcpUserLockService] Error fetching user model config:', error);
    return null;
  }
}

/**
 * Get effective model configuration for user
 *
 * @param agentName - Agent name (e.g., 'insights_generation')
 * @returns Effective model configuration
 */
export async function getEffectiveUserModelConfig(
  agentName: string
): Promise<EffectiveUserModelConfiguration | null> {
  try {
    const baseUrl = getBaseUrl();
    const url = `${baseUrl}/api/model-selection/effective-model/${agentName}`;

    const response = await makeAuthenticatedRequest(url, { method: 'GET' });

    if (!response.ok) {
      if (response.status === 404) {
        // No configuration found - this is normal for first-time users
        return null;
      }

      const errorText = await response.text().catch(() => 'Unable to read error');
      console.error(`[mcpUserLockService] API error fetching effective model config:`, {
        status: response.status,
        statusText: response.statusText,
        body: errorText,
      });
      return null;
    }

    const result = await response.json();

    // Validate response structure
    if (!result) {
      return null;
    }

    // Backend may return either "effective_model_configuration" or "effective_model"
    // Handle both field names for compatibility
    const effectiveConfig = result.effective_model_configuration || result.effective_model;

    if (!effectiveConfig) {
      // Try to handle flat response structure
      if (result.model_provider || result.model_name || result.model_id) {
        return {
          agent_name: agentName,
          effective_model_configuration: {
            model_provider: result.model_provider || '',
            model_name: result.model_name || '',
            model_id: result.model_id || '',
            locked_by: result.locked_by,
            locked_at: result.locked_at,
          },
          user_can_change: result.user_can_change ?? true,
          message: result.message || '',
        };
      }
      return null;
    }

    // locked_by might be at top level or inside effective_model
    const lockedBy = effectiveConfig.locked_by || result.locked_by;
    const lockedAt = effectiveConfig.locked_at || result.locked_at;

    const normalizedResult: EffectiveUserModelConfiguration = {
      agent_name: result.agent_name || agentName,
      effective_model_configuration: {
        model_provider: effectiveConfig.model_provider || '',
        model_name: effectiveConfig.model_name || '',
        model_id: effectiveConfig.model_id || '',
        locked_by: lockedBy,
        locked_at: lockedAt,
      },
      user_can_change: result.user_can_change ?? true,
      message: result.message || '',
    };

    return normalizedResult;
  } catch (error) {
    console.error('[mcpUserLockService] Error fetching effective model config:', error);
    if (error instanceof Error) {
      console.error('[mcpUserLockService] Error details:', {
        message: error.message,
        stack: error.stack,
      });
    }
    return null;
  }
}

/**
 * Save user's model preference (creates or updates user-specific lock)
 *
 * @param agentName - Agent name (e.g., 'insights_generation')
 * @param preference - Model provider, name, and ID to save
 * @returns API response with success status
 */
export async function saveUserModelPreference(
  agentName: string,
  preference: SaveModelPreferenceRequest
): Promise<ApiResponse> {
  try {
    const baseUrl = getBaseUrl();
    const url = `${baseUrl}/api/model-selection/config/${agentName}`;

    const response = await makeAuthenticatedRequest(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(preference),
    });

    if (response.ok) {
      const result = await response.json();
      return {
        success: true,
        message: 'Model preference saved successfully',
        configuration: result.configuration || result,
      };
    }

    const errorData = await response.json().catch(() => ({}));
    return {
      success: false,
      message: errorData.detail || `HTTP ${response.status}: ${response.statusText}`,
    };
  } catch (error) {
    console.error('[mcpUserLockService] Error saving model preference:', error);
    return {
      success: false,
      message: error instanceof Error ? error.message : 'Unknown error occurred',
    };
  }
}

/**
 * Unlock user's model preference
 * For user-specific agents (Insights Lab), uses DELETE to remove user config
 * Backend automatically uses authenticated username for user-specific agents
 *
 * @param agentName - Agent name (e.g., 'insights_generation')
 * @returns API response with success status
 */
export async function unlockUserModelPreference(
  agentName: string
): Promise<ApiResponse> {
  try {
    const baseUrl = getBaseUrl();
    // For user-specific agents, DELETE removes the user config (unlocks)
    const url = `${baseUrl}/api/model-selection/config/${agentName}`;

    const response = await makeAuthenticatedRequest(url, {
      method: 'DELETE',
    });

    if (response.ok) {
      // Handle both JSON and empty responses
      let result;
      const contentType = response.headers.get('content-type');
      if (contentType && contentType.includes('application/json')) {
        try {
          result = await response.json();
        } catch {
          // Response might be empty JSON
          result = {};
        }
      } else {
        // No content or non-JSON response is also OK for DELETE
        result = {};
      }

      return {
        success: true,
        message: 'Model preference unlocked successfully',
      };
    }

    // Handle error response
    let errorData: { detail?: string; message?: string } = {};
    try {
      const text = await response.text();
      if (text) {
        errorData = JSON.parse(text);
      }
    } catch {
      // Error response might not be JSON
    }

    return {
      success: false,
      message: errorData.detail || errorData.message || `HTTP ${response.status}: ${response.statusText}`,
    };
  } catch (error) {
    console.error('[mcpUserLockService] Error unlocking model preference:', error);
    return {
      success: false,
      message: error instanceof Error ? error.message : 'Unknown error occurred',
    };
  }
}

// ============== TEMPERATURE USER LOCK API METHODS ==============

/**
 * Get effective temperature configuration for user
 *
 * @param agentName - Agent name (e.g., 'insights_generation')
 * @returns Effective temperature configuration
 */
export async function getEffectiveUserTemperatureConfig(
  agentName: string
): Promise<EffectiveUserTemperatureConfiguration | null> {
  try {
    const baseUrl = getBaseUrl();
    const url = `${baseUrl}/api/temperature-selection/effective-temperature/${agentName}`;

    const response = await makeAuthenticatedRequest(url, { method: 'GET' });

    if (!response.ok) {
      if (response.status === 404) {
        // No configuration found - this is normal for first-time users
        return null;
      }

      const errorText = await response.text().catch(() => 'Unable to read error');
      console.error(`[mcpUserLockService] API error fetching effective temperature config:`, {
        status: response.status,
        statusText: response.statusText,
        body: errorText,
      });
      return null;
    }

    const result = await response.json();

    // Validate response structure
    if (!result) {
      return null;
    }

    // Backend may return either "effective_temperature_configuration" or "effective_temperature"
    const effectiveConfig = result.effective_temperature_configuration || result.effective_temperature;

    if (!effectiveConfig) {
      // Try to handle flat response structure
      if (result.temperature !== undefined) {
        return {
          agent_name: agentName,
          effective_temperature: {
            temperature: result.temperature,
            locked_by: result.locked_by,
            locked_at: result.locked_at,
          },
          user_can_change: result.user_can_change ?? true,
          message: result.message || '',
        };
      }
      return null;
    }

    // locked_by might be at top level or inside effective_temperature
    const lockedBy = effectiveConfig.locked_by || result.locked_by;
    const lockedAt = effectiveConfig.locked_at || result.locked_at;

    const normalizedResult: EffectiveUserTemperatureConfiguration = {
      agent_name: result.agent_name || agentName,
      effective_temperature: {
        temperature: effectiveConfig.temperature ?? 0.7,
        locked_by: lockedBy,
        locked_at: lockedAt,
      },
      user_can_change: result.user_can_change ?? true,
      message: result.message || '',
    };

    return normalizedResult;
  } catch (error) {
    console.error('[mcpUserLockService] Error fetching effective temperature config:', error);
    if (error instanceof Error) {
      console.error('[mcpUserLockService] Error details:', {
        message: error.message,
        stack: error.stack,
      });
    }
    return null;
  }
}

/**
 * Save user's temperature preference (creates or updates user-specific lock)
 *
 * @param agentName - Agent name (e.g., 'insights_generation')
 * @param preference - Temperature value to save
 * @returns API response with success status
 */
export async function saveUserTemperaturePreference(
  agentName: string,
  preference: SaveTemperaturePreferenceRequest
): Promise<ApiResponse> {
  try {
    const baseUrl = getBaseUrl();
    const url = `${baseUrl}/api/temperature-selection/config/${agentName}`;

    const response = await makeAuthenticatedRequest(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(preference),
    });

    if (response.ok) {
      const result = await response.json();
      return {
        success: true,
        message: 'Temperature preference saved successfully',
        configuration: result.configuration || result,
      };
    }

    const errorData: { detail?: string; message?: string } = await response.json().catch(() => ({}));
    return {
      success: false,
      message: errorData.detail || errorData.message || `HTTP ${response.status}: ${response.statusText}`,
    };
  } catch (error) {
    console.error('[mcpUserLockService] Error saving temperature preference:', error);
    return {
      success: false,
      message: error instanceof Error ? error.message : 'Unknown error occurred',
    };
  }
}

/**
 * Unlock user's temperature preference
 * For user-specific agents (Insights Lab), uses DELETE to remove user config
 * Backend automatically uses authenticated username for user-specific agents
 *
 * @param agentName - Agent name (e.g., 'insights_generation')
 * @returns API response with success status
 */
export async function unlockUserTemperaturePreference(
  agentName: string
): Promise<ApiResponse> {
  try {
    const baseUrl = getBaseUrl();
    // For user-specific agents, DELETE removes the user config (unlocks)
    const url = `${baseUrl}/api/temperature-selection/config/${agentName}`;

    const response = await makeAuthenticatedRequest(url, {
      method: 'DELETE',
    });

    if (response.ok) {
      // Handle both JSON and empty responses
      let result;
      const contentType = response.headers.get('content-type');
      if (contentType && contentType.includes('application/json')) {
        try {
          result = await response.json();
        } catch {
          // Response might be empty JSON
          result = {};
        }
      } else {
        // No content or non-JSON response is also OK for DELETE
        result = {};
      }

      return {
        success: true,
        message: 'Temperature preference unlocked successfully',
      };
    }

    // Handle error response
    let errorData: { detail?: string; message?: string } = {};
    try {
      const text = await response.text();
      if (text) {
        errorData = JSON.parse(text);
      }
    } catch {
      // Error response might not be JSON
    }

    return {
      success: false,
      message: errorData.detail || errorData.message || `HTTP ${response.status}: ${response.statusText}`,
    };
  } catch (error) {
    console.error('[mcpUserLockService] Error unlocking temperature preference:', error);
    return {
      success: false,
      message: error instanceof Error ? error.message : 'Unknown error occurred',
    };
  }
}

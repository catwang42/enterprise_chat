/**
 * Unified Lock Service
 *
 * Handles locking/unlocking of all three selection types (model, temperature, extended thinking)
 * with a single backend operation for better user experience and atomicity.
 */

import { getBaseUrl } from '@helpers/utilsHelper';

export interface UnifiedLockStatus {
  model_locked: boolean;
  temperature_locked: boolean;
  extended_thinking_locked: boolean;
  any_locked: boolean;
  all_locked: boolean;
  // Locked by information
  model_locked_by?: string;
  temperature_locked_by?: string;
  extended_thinking_locked_by?: string;
}

export interface UnifiedLockRequest {
  model_provider: string;
  model_name: string;
  model_id: string;
  temperature: number;
  enable_extended_thinking: boolean;
  thinking_budget_tokens: number;
}

export interface UnifiedLockResponse {
  success: boolean;
  message: string;
  status?: UnifiedLockStatus;
  errors?: string[];
}

export class UnifiedLockService {
  private static routeEndpoint = getBaseUrl();

  /**
   * Check the current lock status for all three selection types
   */
  static async getLockStatus(agentName: string): Promise<UnifiedLockStatus> {
    try {
      const response = await fetch(`${this.routeEndpoint}/api/unified-selection/status/${agentName}`, {
        credentials: 'include'
      });

      if (response.ok) {
        return await response.json();
      }
        console.error('Failed to get unified lock status:', response.status);
        return {
          model_locked: false,
          temperature_locked: false,
          extended_thinking_locked: false,
          any_locked: false,
          all_locked: false
        };

    } catch (error) {
      console.error('Error getting unified lock status:', error);
      return {
        model_locked: false,
        temperature_locked: false,
        extended_thinking_locked: false,
        any_locked: false,
        all_locked: false
      };
    }
  }

  /**
   * Check if user has admin permissions (can lock/unlock configurations)
   */
  static async checkAdminPermissions(agentName: string): Promise<boolean> {
    try {
      // Check if user can access the configuration endpoints (admin only)
      const response = await fetch(`${this.routeEndpoint}/api/model-selection/config`, {
        credentials: 'include'
      });
      return response.ok;
    } catch (error) {
      console.error('Error checking admin permissions:', error);
      return false;
    }
  }

    /**
   * Lock all three configurations with current values
   */
  static async lockAll(
    agentName: string,
    configuration: UnifiedLockRequest
  ): Promise<UnifiedLockResponse> {
    console.log('🔒 Locking all configurations:', { agentName, configuration });

    try {
      const response = await fetch(`${this.routeEndpoint}/api/unified-selection/lock/${agentName}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify(configuration)
      });

      const result: UnifiedLockResponse = await response.json();

      if (response.ok && result.success) {
        console.log('✅ All configurations locked successfully');
      } else {
        console.error('❌ Lock operation failed:', result.message, result.errors);
      }

      return result;
    } catch (error) {
      console.error('❌ Error in lock operation:', error);
      return {
        success: false,
        message: `Network error: ${error instanceof Error ? error.message : 'Unknown error'}`,
        errors: [error instanceof Error ? error.message : 'Unknown error']
      };
    }
  }

  /**
   * Unlock all three configurations
   */
  static async unlockAll(agentName: string): Promise<UnifiedLockResponse> {
    console.log('🔓 Unlocking all configurations for agent:', agentName);

    try {
      const response = await fetch(`${this.routeEndpoint}/api/unified-selection/unlock/${agentName}`, {
        method: 'DELETE',
        credentials: 'include'
      });

      const result: UnifiedLockResponse = await response.json();

      if (response.ok && result.success) {
        console.log('✅ All configurations unlocked successfully');
      } else {
        console.error('❌ Unlock operation failed:', result.message, result.errors);
      }

      return result;
    } catch (error) {
      console.error('❌ Error in unlock operation:', error);
      return {
        success: false,
        message: `Network error: ${error instanceof Error ? error.message : 'Unknown error'}`,
        errors: [error instanceof Error ? error.message : 'Unknown error']
      };
    }
  }

    /**
   * Get a summary of locked configurations
   */
  static getLockSummary(lockStatus: UnifiedLockStatus): string {
    const locked = [];
    if (lockStatus.model_locked) locked.push('Model');
    if (lockStatus.temperature_locked) locked.push('Temperature');
    if (lockStatus.extended_thinking_locked) locked.push('Extended Thinking');

    if (locked.length === 0) return 'No configurations locked';
    if (locked.length === 3) return 'All configurations locked';
    return `${locked.join(', ')} locked`;
  }
}

/**
 * Skills Lock Service
 * Handles user-specific skills configuration locks
 *
 * Follows the pattern from mcpUserLockService but uses apiHelper (axios)
 */

import apiHelper from '@helpers/apiHelper';
import type { LockSkillsResponse } from '@src/types/skills';

/**
 * Lock user's skills configuration
 * POST /api/mcp-registry/user-skills/{agentName}/lock
 *
 * @param agentName - Agent name (e.g., 'insights_generation')
 * @param skillIds - Array of skill IDs to lock with
 * @returns API response with success status
 */
export async function lockUserSkills(
  agentName: string,
  skillIds: string[],
): Promise<LockSkillsResponse> {
  try {
    console.log(
      `[skillsLockService] Locking skills for ${agentName}:`,
      skillIds,
    );

    const response = await apiHelper.post(
      `/api/mcp-registry/user-skills/${agentName}/lock`,
      { skill_ids: skillIds },
    );

    if (response.data?.success) {
      console.log(
        `[skillsLockService] Skills locked successfully for ${agentName}`,
      );
      return {
        success: true,
        message: 'Skills locked successfully',
        configuration: response.data,
      };
    }

    console.warn(`[skillsLockService] Lock failed:`, response.data);
    return {
      success: false,
      message: response.data?.message || 'Failed to lock skills',
    };
  } catch (error: any) {
    console.error('[skillsLockService] Error locking skills:', error);
    return {
      success: false,
      message:
        error.response?.data?.detail ||
        error.message ||
        'Unknown error occurred',
    };
  }
}

/**
 * Unlock user's skills configuration
 * POST /api/mcp-registry/user-skills/{agentName}/unlock
 *
 * @param agentName - Agent name (e.g., 'insights_generation')
 * @returns API response with success status
 */
export async function unlockUserSkills(
  agentName: string,
): Promise<LockSkillsResponse> {
  try {
    console.log(`[skillsLockService] Unlocking skills for ${agentName}`);

    const response = await apiHelper.post(
      `/api/mcp-registry/user-skills/${agentName}/unlock`,
    );

    if (response.data?.success) {
      console.log(
        `[skillsLockService] Skills unlocked successfully for ${agentName}`,
      );
      return {
        success: true,
        message: 'Skills unlocked successfully',
      };
    }

    console.warn(`[skillsLockService] Unlock failed:`, response.data);
    return {
      success: false,
      message: response.data?.message || 'Failed to unlock skills',
    };
  } catch (error: any) {
    console.error('[skillsLockService] Error unlocking skills:', error);
    return {
      success: false,
      message:
        error.response?.data?.detail ||
        error.message ||
        'Unknown error occurred',
    };
  }
}

/**
 * Skills Lock Types
 * Type definitions for skills lock functionality
 */

export interface SkillLockStatus {
  is_locked: boolean;
  locked_by?: string;
  locked_at?: string;
  is_global: boolean;
  config_source?: string;
}

export interface UserSkillsResponse {
  success: boolean;
  agent_name: string;
  skill_ids: string[];
  is_locked: boolean;
  locked_by?: string;
  locked_at?: string;
  is_global: boolean;
  config_source?: string;
}

export interface LockSkillsResponse {
  success: boolean;
  message: string;
  configuration?: UserSkillsResponse;
}

/**
 * Portal Skills Service
 *
 * API calls for the private portal skill registry (/api/portal-skills/*).
 * Portal skills are prefixed "portal:{id}" so they can coexist with public
 * registry skill IDs in UserSkillSelection.
 */

import apiHelper from '@helpers/apiHelper';

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export interface PortalSkill {
  /** Always "portal:{numeric_id}" */
  id: string;
  name: string;
  description: string;
  gitlab_project_id: string;
  /** Human-readable path, e.g. "analytics/edw-skills-store". Used to build GitLab web URLs. */
  gitlab_project_path?: string;
  gitlab_file_path: string;
  /** Default branch name, e.g. "main". Used to build GitLab web URLs. */
  gitlab_default_branch?: string;
  file_content?: string;
  created_by: string;
  author?: string;
  tags?: string[];
  status: string;
  /** Restricted tile this skill belongs to. NULL = legacy (owner-only). */
  tile_name?: string | null;
  /** True when current user is tile admin for this skill. */
  can_manage?: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface TileOption {
  name: string;
  label: string;
}

export interface MarketplaceImportRequest {
  gitlab_project_id: string;
  tile_name?: string | null;
}

export interface RegisterSkillRequest {
  name: string;
  description: string;
  gitlab_project_id: string;
  gitlab_file_path: string;
  tile_name: string;
  author: string;
  tags?: string[];
}

export interface UpdateSkillRequest {
  name?: string;
  description?: string;
  author?: string;
  tags?: string[];
}

export interface ImportResult {
  success: boolean;
  created: number;
  updated: number;
  deleted: number;
  total_synced: number;
}

export interface SkillFile {
  path: string;
  name: string;
}

// ---------------------------------------------------------------------------
// API calls
// ---------------------------------------------------------------------------

const BASE = '/api/portal-skills';

export const portalSkillsService = {
  /**
   * Return restricted tiles the current user is an admin of.
   * Used to populate the tile dropdown in the Register Skill form.
   */
  async listAdminTiles(): Promise<TileOption[]> {
    const res = await apiHelper.get(`${BASE}/tiles`);
    return res.data.data;
  },

  /**
   * Bulk import via .claude-plugin/marketplace.json from a GitLab project.
   */
  async importMarketplace(
    body: MarketplaceImportRequest,
  ): Promise<ImportResult> {
    const res = await apiHelper.post(`${BASE}/marketplace/import`, body);
    return res.data;
  },

  /**
   * Register a single skill by pointing to a SKILL.md in a GitLab repo.
   */
  async registerSkill(body: RegisterSkillRequest): Promise<PortalSkill> {
    const res = await apiHelper.post(`${BASE}/`, body);
    return res.data.data;
  },

  /**
   * List portal skills accessible to the current user.
   */
  async listSkills(params?: {
    limit?: number;
    offset?: number;
  }): Promise<{ data: PortalSkill[]; total: number }> {
    const res = await apiHelper.get(`${BASE}/`, { params });
    return res.data;
  },

  /** Get full skill detail including SKILL.md content. */
  async getSkill(skillId: number): Promise<PortalSkill> {
    const res = await apiHelper.get(`${BASE}/${skillId}`);
    return res.data.data;
  },

  /** Update skill metadata fields. */
  async updateSkill(
    skillId: number,
    body: UpdateSkillRequest,
  ): Promise<PortalSkill> {
    const res = await apiHelper.put(`${BASE}/${skillId}`, body);
    return res.data.data;
  },

  /** Re-pull SKILL.md from GitLab and update the cached content. */
  async refreshSkill(
    skillId: number,
    agentName?: string,
  ): Promise<PortalSkill> {
    const res = await apiHelper.put(
      `${BASE}/${skillId}/refresh`,
      {},
      {
        params: agentName ? { agent_name: agentName } : undefined,
      },
    );
    return res.data.data;
  },

  /** Soft-delete a portal skill. */
  async deleteSkill(skillId: number, agentName?: string): Promise<void> {
    await apiHelper.delete(`${BASE}/${skillId}`, {
      params: agentName ? { agent_name: agentName } : undefined,
    });
  },

  /** List all files in the skill's GitLab directory. */
  async listSkillFiles(skillId: number): Promise<SkillFile[]> {
    const res = await apiHelper.get(`${BASE}/${skillId}/files`);
    return res.data.data;
  },

  /** Fetch raw content of a specific file in the skill's GitLab project. */
  async getSkillFileContent(
    skillId: number,
    filePath: string,
  ): Promise<string> {
    const res = await apiHelper.get(`${BASE}/${skillId}/files/content`, {
      params: { file_path: filePath },
    });
    return res.data.data.content;
  },
};

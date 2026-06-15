'use client';

import React, { useState, useEffect, useMemo } from 'react';
import { HiLightningBolt } from 'react-icons/hi';
import SkillsModal, { Skill } from '@src/components/SkillsModal';
import apiHelper from '@helpers/apiHelper';
import {
  lockUserSkills,
  unlockUserSkills,
} from '@src/services/skillsLockService';
import { portalSkillsService } from '@src/services/portalSkillsService';
import { agentTypeService } from '@src/services/agentTypeService';
import type { SkillLockStatus } from '@src/types/skills';

interface SkillsButtonProps {
  className?: string;
  agentName?: string;
  collapsed?: boolean; // If true, render in vertical collapsed mode for sidebar
}

const normalizeSkillIds = (skillIds: unknown): string[] => {
  if (!Array.isArray(skillIds)) {
    return [];
  }

  return Array.from(
    new Set(
      skillIds.map((id) => String(id).trim()).filter((id) => id.length > 0),
    ),
  );
};

const buildSkillFingerprint = (skill: Skill): string => {
  const normalizedTags = (skill.tags || [])
    .map((tag) => tag.trim().toLowerCase())
    .sort()
    .join('|');
  return `${skill.name.trim().toLowerCase()}::${skill.description.trim().toLowerCase()}::${normalizedTags}`;
};

const dedupeSkills = (skills: Skill[]): Skill[] => {
  const result = skills.reduce(
    (acc, skill) => {
      const normalizedId = String(skill.id).trim();
      if (!normalizedId) {
        return acc;
      }

      const normalizedSkill: Skill = {
        ...skill,
        id: normalizedId,
        name: skill.name?.trim() || normalizedId,
        description: skill.description?.trim() || 'No description available',
        tags: (skill.tags || []).map((tag) => tag.trim()),
      };

      if (acc.uniqueById.has(normalizedId)) {
        return acc;
      }

      const fingerprint = buildSkillFingerprint(normalizedSkill);
      if (acc.seenFingerprints.has(fingerprint)) {
        return acc;
      }

      acc.seenFingerprints.add(fingerprint);
      acc.uniqueById.set(normalizedId, normalizedSkill);
      return acc;
    },
    {
      uniqueById: new Map<string, Skill>(),
      seenFingerprints: new Set<string>(),
    },
  );

  return Array.from(result.uniqueById.values());
};

// Helper function to categorize skills based on tags
function categorizeSkill(tags?: string[]): string {
  if (!tags || tags.length === 0) return 'General';

  // Use first tag as category, capitalize it
  return tags[0].charAt(0).toUpperCase() + tags[0].slice(1);
}

export default function SkillsButton({
  className = '',
  agentName = 'insights-lab',
  collapsed = false,
}: SkillsButtonProps) {
  // Determine if skills are read-only based on agent type and permissions
  // Insights Lab: user-specific (everyone can edit their own)
  // Other agents: admin-controlled (only admins can edit, others view-only)
  const isUserSpecificAgent =
    agentName === 'insights_generation' || agentName === 'insights-lab';

  const [isModalOpen, setIsModalOpen] = useState(false);
  const [selectedSkillIds, setSelectedSkillIds] = useState<string[]>([]);
  const [availableSkills, setAvailableSkills] = useState<Skill[]>([]);
  const [accessiblePortalSkillIds, setAccessiblePortalSkillIds] = useState<
    string[]
  >([]);
  const [showPrivateSkillsTabs, setShowPrivateSkillsTabs] = useState<boolean>(
    agentName === 'insights_generation' || agentName === 'insights-lab',
  );
  const [isLoading, setIsLoading] = useState(false);
  const [isAdmin, setIsAdmin] = useState(false);
  const [permissionsLoaded, setPermissionsLoaded] = useState(false);
  const [lockStatus, setLockStatus] = useState<SkillLockStatus>({
    is_locked: false,
    locked_by: undefined,
    locked_at: undefined,
    is_global: !isUserSpecificAgent,
    config_source: undefined,
  });
  const [isLocking, setIsLocking] = useState(false);

  const isReadOnly = !isUserSpecificAgent && !isAdmin;

  // Load available skills, user selections, and permissions on mount
  useEffect(() => {
    loadAvailableSkills();
    loadSelectedSkills();
    loadUserPermissions();
  }, [agentName]);

  // Show Private/Register tabs only for restricted tiles or Insights Lab/insights_generation.
  useEffect(() => {
    let cancelled = false;
    const insightsAgent =
      agentName === 'insights_generation' || agentName === 'insights-lab';

    if (insightsAgent) {
      setShowPrivateSkillsTabs(true);
    } else if (!agentName) {
      setShowPrivateSkillsTabs(false);
    } else {
      agentTypeService
        .getYamlConfig(agentName)
        .then((cfg) => {
          if (!cancelled) {
            setShowPrivateSkillsTabs(!!cfg?.features?.restricted);
          }
        })
        .catch(() => {
          if (!cancelled) {
            setShowPrivateSkillsTabs(false);
          }
        });
    }

    return () => {
      cancelled = true;
    };
  }, [agentName]);

  // Load available skills: merges public (MCP registry) + private (portal) skills
  const loadAvailableSkills = async () => {
    console.log(
      '[SkillsButton] Starting to load available skills (public + portal)...',
    );

    const [publicResult, portalResult] = await Promise.allSettled([
      // Public skills from MCP registry
      apiHelper.get('/api/mcp-registry/skills/all/metadata'),
      // Private portal skills accessible to current user
      portalSkillsService.listSkills({ limit: 200 }),
    ]);

    const publicSkills: Skill[] = [];
    if (publicResult.status === 'fulfilled') {
      const response = publicResult.value;
      if (response.data?.success && response.data?.data) {
        response.data.data.forEach((skill: Skill) => {
          publicSkills.push({
            id: String(skill.id).trim(),
            name: skill.name,
            description: skill.description || 'No description available',
            category: categorizeSkill(skill.tags),
            tags: skill.tags || [],
            updated_at: skill.updated_at,
            author: skill.author,
            version: skill.version,
          });
        });
        console.log(
          `[SkillsButton] ✅ Loaded ${publicSkills.length} public skills`,
        );
      }
    } else {
      console.warn(
        '[SkillsButton] ⚠️ Failed to load public skills:',
        publicResult.reason,
      );
    }

    const portalSkills: Skill[] = [];
    if (portalResult.status === 'fulfilled') {
      portalResult.value.data.forEach((skill: Skill) => {
        portalSkills.push({
          id: skill.id, // already "portal:{id}"
          name: skill.name,
          description: skill.description || 'No description available',
          // Surface as a distinct category so users can identify private skills
          category: 'Private',
          tags: skill.tags || [],
          updated_at: skill.updated_at,
          author: skill.author,
        });
      });
      setAccessiblePortalSkillIds(portalSkills.map((skill) => skill.id));
      console.log(
        `[SkillsButton] ✅ Loaded ${portalSkills.length} portal (private) skills`,
      );
    } else {
      setAccessiblePortalSkillIds([]);
      console.warn(
        '[SkillsButton] ⚠️ Failed to load portal skills:',
        portalResult.reason,
      );
    }

    // Portal skills are displayed exclusively in the Private Skills tab (PrivateSkillsPanel
    // fetches them directly). Only public registry skills go into availableSkills.
    const merged = dedupeSkills([...publicSkills]);
    setAvailableSkills(merged);
  };

  // Load user's selected skills from backend
  const loadSelectedSkills = async () => {
    setIsLoading(true);
    try {
      const response = await apiHelper.get(
        `/api/mcp-registry/user-skills/${agentName}`,
      );

      if (response.data?.success && response.data?.skill_ids) {
        setSelectedSkillIds(normalizeSkillIds(response.data.skill_ids));

        // Extract lock status from response
        setLockStatus({
          is_locked: response.data.is_locked || false,
          locked_by: response.data.locked_by,
          locked_at: response.data.locked_at,
          is_global: response.data.is_global ?? !isUserSpecificAgent,
          config_source: response.data.config_source,
        });

        console.log(
          `Loaded ${response.data.skill_ids.length} selected skills for agent ${agentName}`,
          `Lock status: ${response.data.is_locked ? 'LOCKED' : 'UNLOCKED'}${response.data.locked_by ? ` by ${response.data.locked_by}` : ''}`,
        );
      }
    } catch (error) {
      console.error('Error loading selected skills:', error);
      // Fallback to empty selection on error
      setSelectedSkillIds([]);
    } finally {
      setIsLoading(false);
    }
  };

  // Load user permissions (admin status) from backend
  const loadUserPermissions = async () => {
    try {
      const response = await apiHelper.get(
        `/api/mcp-registry/permissions/${agentName}`,
      );

      if (response.data?.success) {
        setIsAdmin(response.data.is_admin || false);
        setPermissionsLoaded(true);
        console.log(
          `[SkillsButton] User admin status for ${agentName}: ${response.data.is_admin}`,
        );
      }
    } catch (error) {
      console.error('[SkillsButton] Error loading user permissions:', error);
      // Default to non-admin on error
      setIsAdmin(false);
      setPermissionsLoaded(true);
    }
  };

  // Lock skills configuration
  const handleLockSkills = async (currentSelectedIds: string[]) => {
    if (!agentName) return;

    setIsLocking(true);
    try {
      console.log(
        `[SkillsButton] Locking skills with current selection:`,
        normalizeSkillIds(currentSelectedIds),
      );
      const result = await lockUserSkills(
        agentName,
        normalizeSkillIds(currentSelectedIds),
      );

      if (result.success) {
        // Update local state immediately with the locked selection
        setSelectedSkillIds(normalizeSkillIds(currentSelectedIds));
        // Reload skills to get updated lock status from backend
        await loadSelectedSkills();
      } else {
        alert(`Failed to lock skills: ${result.message}`);
      }
    } catch (error: any) {
      console.error('Error locking skills:', error);
      alert(`Error: ${error?.message || 'Unknown error occurred'}`);
    } finally {
      setIsLocking(false);
    }
  };

  // Unlock skills configuration
  const handleUnlockSkills = async () => {
    if (!agentName) return;

    setIsLocking(true);
    try {
      const result = await unlockUserSkills(agentName);

      if (result.success) {
        // Reload skills to get updated lock status
        await loadSelectedSkills();
      } else {
        alert(`Failed to unlock skills: ${result.message}`);
      }
    } catch (error: any) {
      console.error('Error unlocking skills:', error);
      alert(`Error: ${error?.message || 'Unknown error occurred'}`);
    } finally {
      setIsLocking(false);
    }
  };

  // Save selected skills to backend
  const handleSaveSkills = async (newSelectedIds: string[]) => {
    try {
      const normalizedIds = normalizeSkillIds(newSelectedIds);

      console.log('[SkillsButton] Saving skills:', {
        agent_name: agentName,
        skill_ids: normalizedIds,
        is_global: !isUserSpecificAgent,
      });

      const response = await apiHelper.post('/api/mcp-registry/user-skills', {
        agent_name: agentName,
        skill_ids: normalizedIds,
        is_global: !isUserSpecificAgent, // Global for admin agents, user-specific for Insights Lab
      });

      if (response.data?.success) {
        setSelectedSkillIds(normalizedIds);
        console.log(
          `Skills saved successfully for agent ${agentName}:`,
          normalizedIds,
        );
      } else {
        throw new Error('Failed to save skills');
      }
    } catch (error: any) {
      console.error('Error saving skills:', error);

      // Check for 403 (locked configuration)
      if (error.response?.status === 403) {
        const lockerName = lockStatus.locked_by || 'administrator';
        throw new Error(
          `Skills configuration is locked by ${lockerName}. Please unlock the configuration before making changes.`,
        );
      }

      throw error;
    }
  };

  // Count only currently valid selections:
  // - public IDs that still exist in availableSkills
  // - private IDs that are currently accessible from portal-skills endpoint
  const selectedCount = useMemo(() => {
    const publicIdSet = new Set(
      availableSkills.map((skill) => String(skill.id).trim()),
    );
    const portalIdSet = new Set(
      accessiblePortalSkillIds.map((id) => String(id).trim()),
    );

    return selectedSkillIds
      .map((id) => String(id).trim())
      .filter((id) => {
        if (!id) return false;
        if (id.startsWith('portal:')) return portalIdSet.has(id);
        return publicIdSet.has(id);
      }).length;
  }, [selectedSkillIds, availableSkills, accessiblePortalSkillIds]);

  // Collapsed vertical mode for sidebar
  if (collapsed) {
    return (
      <>
        <div
          className="relative flex items-center justify-center cursor-pointer hover:bg-gray-50/95 dark:hover:bg-gray-700/95 transition-all duration-200 ease-in-out rounded-lg w-10 h-20"
          onClick={() => setIsModalOpen(true)}
          title={
            selectedCount > 0
              ? `${selectedCount} skill${selectedCount !== 1 ? 's' : ''} enabled`
              : 'Configure skills'
          }
        >
          {/* Badge for selected count - positioned at top center */}
          {selectedCount > 0 && (
            <div className="absolute top-0 left-1/2 transform -translate-x-1/2 -translate-y-1/2 z-20">
              <span
                className="flex items-center justify-center min-w-[20px] h-5 px-1.5 rounded-full text-white text-xs font-bold shadow-lg"
                style={{ backgroundColor: '#00B14F' }}
              >
                {selectedCount}
              </span>
            </div>
          )}
          <span className="text-xs font-bold text-gray-800 dark:text-gray-200 tracking-tight whitespace-nowrap transform -rotate-90 origin-center">
            Skills
          </span>
        </div>

        <SkillsModal
          isOpen={isModalOpen}
          onClose={() => setIsModalOpen(false)}
          availableSkills={availableSkills}
          selectedSkillIds={selectedSkillIds}
          onSave={handleSaveSkills}
          isLoading={isLoading}
          isReadOnly={isReadOnly || lockStatus.is_locked}
          readOnlyMessage={
            lockStatus.is_locked
              ? `Skills are locked by ${lockStatus.locked_by || 'administrator'}. Unlock to make changes.`
              : isReadOnly
                ? `These skills are configured by administrators for ${agentName}. Contact your admin to request changes.`
                : undefined
          }
          lockStatus={lockStatus}
          onLock={handleLockSkills}
          onUnlock={handleUnlockSkills}
          isLocking={isLocking}
          canLock={isUserSpecificAgent || isAdmin}
          agentName={agentName}
          showPrivateSkillsTabs={showPrivateSkillsTabs}
        />
      </>
    );
  }

  // Regular horizontal mode
  return (
    <>
      <button
        onClick={() => setIsModalOpen(true)}
        className={`relative group flex items-center space-x-2 px-3 py-2 rounded-lg transition-all duration-200 ${className} ${
          selectedCount > 0
            ? 'text-white hover:shadow-md shadow-sm'
            : 'bg-gray-100 dark:bg-gray-700 text-gray-700 dark:text-gray-300 hover:bg-gray-200 dark:hover:bg-gray-600'
        }`}
        style={
          selectedCount > 0
            ? {
                background:
                  'linear-gradient(135deg, rgba(0, 177, 79, 0.1) 0%, rgba(0, 177, 79, 0.05) 100%)',
                color: '#00B14F',
              }
            : {}
        }
        title={
          selectedCount > 0
            ? `${selectedCount} skill${selectedCount !== 1 ? 's' : ''} enabled`
            : 'Configure skills'
        }
      >
        <HiLightningBolt className="w-5 h-5" />
        <span className="text-sm font-medium hidden sm:inline">Skills</span>

        {/* Badge for selected count */}
        {selectedCount > 0 && (
          <span
            className="flex items-center justify-center min-w-[20px] h-5 px-1.5 rounded-full text-white text-xs font-bold shadow-lg"
            style={{ backgroundColor: '#00B14F' }}
          >
            {selectedCount}
          </span>
        )}

        {/* Pulse animation when skills are active */}
        {selectedCount > 0 && (
          <span className="absolute -top-1 -right-1 flex h-3 w-3">
            <span
              className="animate-ping absolute inline-flex h-full w-full rounded-full opacity-75"
              style={{ backgroundColor: 'rgba(0, 177, 79, 0.4)' }}
            ></span>
            <span
              className="relative inline-flex rounded-full h-3 w-3"
              style={{ backgroundColor: '#00B14F' }}
            ></span>
          </span>
        )}
      </button>

      <SkillsModal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        availableSkills={availableSkills}
        selectedSkillIds={selectedSkillIds}
        onSave={handleSaveSkills}
        isLoading={isLoading}
        isReadOnly={isReadOnly || lockStatus.is_locked}
        readOnlyMessage={
          lockStatus.is_locked
            ? `Skills are locked by ${lockStatus.locked_by || 'administrator'}. Unlock to make changes.`
            : isReadOnly
              ? `These skills are configured by administrators for ${agentName}. Contact your admin to request changes.`
              : undefined
        }
        lockStatus={lockStatus}
        onLock={handleLockSkills}
        onUnlock={handleUnlockSkills}
        isLocking={isLocking}
        canLock={isUserSpecificAgent || isAdmin}
        agentName={agentName}
        showPrivateSkillsTabs={showPrivateSkillsTabs}
      />
    </>
  );
}

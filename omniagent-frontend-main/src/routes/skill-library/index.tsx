'use client';

import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  HiLightningBolt,
  HiRefresh,
  HiTrash,
  HiPlus,
  HiCloudDownload,
} from 'react-icons/hi';
import {
  type ImportResult,
  type MarketplaceImportRequest,
  type PortalSkill,
  type RegisterSkillRequest,
  portalSkillsService,
} from '@src/services/portalSkillsService';

export const SKILL_LIBRARY_PATH = '/skill-library';

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function parsePortalId(prefixedId: string): number {
  return parseInt(prefixedId.replace('portal:', ''), 10);
}

function TileTag({ tileName }: { tileName?: string | null }) {
  if (!tileName)
    return <span className="text-xs text-gray-400 italic">Unscoped</span>;
  return (
    <span className="text-xs bg-blue-100 dark:bg-blue-900 text-blue-700 dark:text-blue-300 px-1.5 py-0.5 rounded">
      {tileName}
    </span>
  );
}

// ---------------------------------------------------------------------------
// Modals
// ---------------------------------------------------------------------------

interface ImportModalProps {
  onClose: () => void;
  onSuccess: (result: ImportResult) => void;
}

function MarketplaceImportModal({ onClose, onSuccess }: ImportModalProps) {
  const [projectId, setProjectId] = useState('');
  const [tileName, setTileName] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleImport = async () => {
    if (!projectId.trim()) {
      setError('GitLab project ID is required');
      return;
    }
    setError('');
    setLoading(true);
    try {
      const body: MarketplaceImportRequest = {
        gitlab_project_id: projectId.trim(),
        tile_name: tileName.trim() || undefined,
      };
      const result = await portalSkillsService.importMarketplace(body);
      onSuccess(result);
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Import failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <div className="bg-white dark:bg-gray-800 rounded-xl shadow-2xl w-full max-w-lg mx-4 p-6">
        <h2 className="text-lg font-semibold text-gray-900 dark:text-white mb-4 flex items-center gap-2">
          <HiCloudDownload className="w-5 h-5 text-green-500" />
          Import from Marketplace
        </h2>
        <p className="text-sm text-gray-500 dark:text-gray-400 mb-4">
          Reads{' '}
          <code className="bg-gray-100 dark:bg-gray-700 px-1 rounded">
            .claude-plugin/marketplace.json
          </code>{' '}
          from the GitLab project and syncs all skill directories.
        </p>

        <div className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
              GitLab Project ID or Path <span className="text-red-500">*</span>
            </label>
            <input
              type="text"
              value={projectId}
              onChange={(e) => setProjectId(e.target.value)}
              placeholder="e.g. org/skills-store or 12345"
              className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm focus:outline-none focus:ring-2 focus:ring-green-500"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
              Tile Name{' '}
              <span className="text-xs text-gray-400">
                (optional, e.g. mi6)
              </span>
            </label>
            <input
              type="text"
              value={tileName}
              onChange={(e) => setTileName(e.target.value)}
              placeholder="e.g. mi6"
              className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm focus:outline-none focus:ring-2 focus:ring-green-500"
            />
          </div>

          {error && <p className="text-sm text-red-500">{error}</p>}
        </div>

        <div className="mt-6 flex justify-end gap-3">
          <button
            onClick={onClose}
            className="px-4 py-2 text-sm text-gray-600 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-lg"
          >
            Cancel
          </button>
          <button
            onClick={handleImport}
            disabled={loading}
            className="px-4 py-2 text-sm font-medium text-white rounded-lg disabled:opacity-50"
            style={{ backgroundColor: '#00B14F' }}
          >
            {loading ? 'Importing…' : 'Import Skills'}
          </button>
        </div>
      </div>
    </div>
  );
}

interface RegisterModalProps {
  onClose: () => void;
  onSuccess: () => void;
}

function RegisterSkillModal({ onClose, onSuccess }: RegisterModalProps) {
  const [form, setForm] = useState<Partial<RegisterSkillRequest>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const set =
    (k: keyof RegisterSkillRequest) =>
    (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
      setForm((f) => ({ ...f, [k]: e.target.value }));

  const handleRegister = async () => {
    if (
      !form.name ||
      !form.description ||
      !form.gitlab_project_id ||
      !form.gitlab_file_path ||
      !form.tile_name ||
      !form.author?.trim()
    ) {
      setError(
        'Name, description, project ID, file path, tile name, and author are required',
      );
      return;
    }
    setError('');
    setLoading(true);
    try {
      await portalSkillsService.registerSkill({
        ...form,
        name: form.name!,
        description: form.description!,
        gitlab_project_id: form.gitlab_project_id!,
        gitlab_file_path: form.gitlab_file_path!,
        tile_name: form.tile_name!,
        author: form.author.trim(),
        tags: form.tags,
      });
      onSuccess();
    } catch (err: any) {
      setError(
        err?.response?.data?.detail || err?.message || 'Registration failed',
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <div className="bg-white dark:bg-gray-800 rounded-xl shadow-2xl w-full max-w-lg mx-4 p-6 max-h-[90vh] overflow-y-auto">
        <h2 className="text-lg font-semibold text-gray-900 dark:text-white mb-4 flex items-center gap-2">
          <HiPlus className="w-5 h-5 text-green-500" />
          Register Single Skill
        </h2>

        <div className="space-y-4">
          {(
            [
              {
                key: 'name',
                label: 'Skill Name',
                placeholder: 'e.g. GMV Analysis',
                required: true,
              },
              {
                key: 'tile_name',
                label: 'Tile Name',
                placeholder: 'e.g. mi6',
                required: true,
              },
              {
                key: 'gitlab_project_id',
                label: 'GitLab Project ID or Path',
                placeholder: 'e.g. org/skills-store',
                required: true,
              },
              {
                key: 'gitlab_file_path',
                label: 'File Path to SKILL.md',
                placeholder: 'e.g. skills/gmv-analysis/SKILL.md',
                required: true,
              },
              {
                key: 'author',
                label: 'Author LDAP',
                placeholder: 'e.g. alice.tan',
                required: true,
              },
            ] as const
          ).map(({ key, label, placeholder, required }) => (
            <div key={key}>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                {label} {required && <span className="text-red-500">*</span>}
              </label>
              <input
                type="text"
                value={(form as any)[key] || ''}
                onChange={set(key as any)}
                placeholder={placeholder}
                className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm focus:outline-none focus:ring-2 focus:ring-green-500"
              />
            </div>
          ))}

          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
              Description <span className="text-red-500">*</span>
            </label>
            <textarea
              value={form.description || ''}
              onChange={set('description')}
              rows={2}
              placeholder="Brief description of what this skill does"
              className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm focus:outline-none focus:ring-2 focus:ring-green-500 resize-none"
            />
          </div>

          {error && <p className="text-sm text-red-500">{error}</p>}
        </div>

        <div className="mt-6 flex justify-end gap-3">
          <button
            onClick={onClose}
            className="px-4 py-2 text-sm text-gray-600 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-lg"
          >
            Cancel
          </button>
          <button
            onClick={handleRegister}
            disabled={loading}
            className="px-4 py-2 text-sm font-medium text-white rounded-lg disabled:opacity-50"
            style={{ backgroundColor: '#00B14F' }}
          >
            {loading ? 'Registering…' : 'Register Skill'}
          </button>
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main page
// ---------------------------------------------------------------------------

export default function SkillLibraryPage() {
  const [skills, setSkills] = useState<PortalSkill[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [toast, setToast] = useState<{
    type: 'success' | 'error';
    msg: string;
  } | null>(null);

  const [showImport, setShowImport] = useState(false);
  const [showRegister, setShowRegister] = useState(false);

  const [searchQuery, setSearchQuery] = useState('');
  const [offset, setOffset] = useState(0);
  const pageSize = 20;

  const showToast = (type: 'success' | 'error', msg: string) => {
    setToast({ type, msg });
    setTimeout(() => setToast(null), 4000);
  };

  const loadSkills = useCallback(async () => {
    setLoading(true);
    try {
      const res = await portalSkillsService.listSkills({
        limit: pageSize,
        offset,
      });
      setSkills(res.data);
      setTotal(res.total);
    } catch {
      showToast('error', 'Failed to load skills');
    } finally {
      setLoading(false);
    }
  }, [offset]);

  useEffect(() => {
    loadSkills();
  }, [loadSkills]);

  const filteredSkills = skills.filter(
    (s) =>
      s.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
      s.description.toLowerCase().includes(searchQuery.toLowerCase()) ||
      (s.tags || []).some((t) =>
        t.toLowerCase().includes(searchQuery.toLowerCase()),
      ),
  );

  const handleRefresh = async (skill: PortalSkill) => {
    try {
      await portalSkillsService.refreshSkill(parsePortalId(skill.id));
      showToast('success', `"${skill.name}" refreshed from GitLab`);
      loadSkills();
    } catch (err: any) {
      showToast('error', err?.response?.data?.detail || 'Refresh failed');
    }
  };

  const handleDelete = async (skill: PortalSkill) => {
    if (!window.confirm(`Delete "${skill.name}"? This cannot be undone.`))
      return;
    try {
      await portalSkillsService.deleteSkill(parsePortalId(skill.id));
      showToast('success', `"${skill.name}" deleted`);
      loadSkills();
    } catch (err: any) {
      showToast('error', err?.response?.data?.detail || 'Delete failed');
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900">
      {/* Header */}
      <div className="bg-white dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700 px-6 py-4">
        <div className="max-w-6xl mx-auto flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div
              className="w-9 h-9 rounded-lg flex items-center justify-center"
              style={{ backgroundColor: 'rgba(0,177,79,0.1)' }}
            >
              <HiLightningBolt
                className="w-5 h-5"
                style={{ color: '#00B14F' }}
              />
            </div>
            <div>
              <h1 className="text-xl font-semibold text-gray-900 dark:text-white">
                Skill Library
              </h1>
              <p className="text-xs text-gray-500 dark:text-gray-400">
                Private skills for restricted agents · {total} skill
                {total !== 1 ? 's' : ''}
              </p>
            </div>
          </div>

          <div className="flex gap-2">
            <button
              onClick={() => setShowImport(true)}
              className="flex items-center gap-2 px-3 py-2 text-sm border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-700 rounded-lg"
            >
              <HiCloudDownload className="w-4 h-4" />
              Import Marketplace
            </button>
            <button
              onClick={() => setShowRegister(true)}
              className="flex items-center gap-2 px-3 py-2 text-sm font-medium text-white rounded-lg"
              style={{ backgroundColor: '#00B14F' }}
            >
              <HiPlus className="w-4 h-4" />
              Register Skill
            </button>
          </div>
        </div>
      </div>

      {/* Content */}
      <div className="max-w-6xl mx-auto px-6 py-6">
        {/* Search */}
        <div className="mb-4">
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search by name, description, or tag…"
            className="w-full max-w-md px-4 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm focus:outline-none focus:ring-2"
            style={{ '--tw-ring-color': '#00B14F' } as any}
          />
        </div>

        {/* Skills table */}
        {loading ? (
          <div className="flex items-center justify-center py-16">
            <div className="animate-spin w-8 h-8 border-2 border-green-500 border-t-transparent rounded-full" />
          </div>
        ) : filteredSkills.length === 0 ? (
          <div className="text-center py-16 text-gray-400 dark:text-gray-500">
            <HiLightningBolt className="w-12 h-12 mx-auto mb-3 opacity-30" />
            <p className="text-lg font-medium">No private skills yet</p>
            <p className="text-sm mt-1">
              Register a skill from GitLab or import a marketplace to get
              started.
            </p>
          </div>
        ) : (
          <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700 overflow-hidden">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-gray-50 dark:bg-gray-700 border-b border-gray-200 dark:border-gray-600">
                  <th className="text-left px-4 py-3 font-medium text-gray-600 dark:text-gray-300">
                    Skill
                  </th>
                  <th className="text-left px-4 py-3 font-medium text-gray-600 dark:text-gray-300 w-40">
                    Tile
                  </th>
                  <th className="text-left px-4 py-3 font-medium text-gray-600 dark:text-gray-300 w-32">
                    Owner
                  </th>
                  <th className="text-right px-4 py-3 font-medium text-gray-600 dark:text-gray-300 w-32">
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
                {filteredSkills.map((skill) => (
                  <tr
                    key={skill.id}
                    className="hover:bg-gray-50 dark:hover:bg-gray-700/50 transition-colors"
                  >
                    <td className="px-4 py-3">
                      <div className="font-medium text-gray-900 dark:text-white">
                        {skill.name}
                      </div>
                      <div className="text-xs text-gray-500 dark:text-gray-400 mt-0.5 line-clamp-1">
                        {skill.description}
                      </div>
                      {(skill.tags || []).length > 0 && (
                        <div className="flex flex-wrap gap-1 mt-1">
                          {(skill.tags || []).slice(0, 3).map((tag) => (
                            <span
                              key={tag}
                              className="text-xs bg-gray-100 dark:bg-gray-700 text-gray-600 dark:text-gray-300 px-1.5 py-0.5 rounded"
                            >
                              {tag}
                            </span>
                          ))}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3 align-top">
                      <TileTag tileName={skill.tile_name} />
                    </td>
                    <td className="px-4 py-3 align-top">
                      <span className="text-xs text-gray-500 dark:text-gray-400">
                        {skill.created_by}
                      </span>
                    </td>
                    <td className="px-4 py-3 align-top">
                      <div className="flex items-center justify-end gap-1">
                        <button
                          onClick={() => handleRefresh(skill)}
                          title="Refresh from GitLab"
                          className="p-1.5 rounded hover:bg-gray-100 dark:hover:bg-gray-700 text-gray-500 transition-colors"
                        >
                          <HiRefresh className="w-4 h-4" />
                        </button>
                        {skill.can_manage && (
                          <button
                            onClick={() => handleDelete(skill)}
                            title="Delete skill"
                            className="p-1.5 rounded hover:bg-red-50 dark:hover:bg-red-900/30 text-red-500 transition-colors"
                          >
                            <HiTrash className="w-4 h-4" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>

            {/* Pagination */}
            {total > pageSize && (
              <div className="px-4 py-3 border-t border-gray-100 dark:border-gray-700 flex items-center justify-between">
                <span className="text-xs text-gray-500">
                  Showing {offset + 1}–{Math.min(offset + pageSize, total)} of{' '}
                  {total}
                </span>
                <div className="flex gap-2">
                  <button
                    disabled={offset === 0}
                    onClick={() => setOffset(Math.max(0, offset - pageSize))}
                    className="px-3 py-1 text-xs border rounded disabled:opacity-40"
                  >
                    Previous
                  </button>
                  <button
                    disabled={offset + pageSize >= total}
                    onClick={() => setOffset(offset + pageSize)}
                    className="px-3 py-1 text-xs border rounded disabled:opacity-40"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Toast */}
      {toast && (
        <div
          className={`fixed bottom-6 right-6 px-4 py-3 rounded-lg text-white text-sm shadow-lg z-50 ${
            toast.type === 'success' ? 'bg-green-600' : 'bg-red-600'
          }`}
        >
          {toast.msg}
        </div>
      )}

      {/* Modals */}
      {showImport && (
        <MarketplaceImportModal
          onClose={() => setShowImport(false)}
          onSuccess={(result) => {
            setShowImport(false);
            showToast(
              'success',
              `Sync complete — ${result.created} created, ${result.updated} updated, ${result.deleted} removed`,
            );
            loadSkills();
          }}
        />
      )}

      {showRegister && (
        <RegisterSkillModal
          onClose={() => setShowRegister(false)}
          onSuccess={() => {
            setShowRegister(false);
            showToast('success', 'Skill registered successfully');
            loadSkills();
          }}
        />
      )}
    </div>
  );
}

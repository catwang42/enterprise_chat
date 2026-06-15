'use client';

/**
 * RegisterSkillTab
 *
 * Full-tab form for registering a single private skill from GitLab.
 * Skills are scoped to a restricted tile — the caller must be a tile admin.
 * The tile dropdown is populated from the backend based on the user's OIDC groups.
 */

import React, { useEffect, useState } from 'react';
import { HiPlus } from 'react-icons/hi';
import {
  type RegisterSkillRequest,
  type TileOption,
  portalSkillsService,
} from '@src/services/portalSkillsService';

interface RegisterSkillTabProps {
  /** Agent name of the tile the modal was opened from. Pre-selects tile if eligible. */
  agentName?: string;
  onSuccess: () => void;
}

const INPUT =
  'w-full px-3 py-2.5 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-sm text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-green-500/50 placeholder-gray-400 transition-colors';
const LABEL =
  'block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1.5';
const REQUIRED = <span className="text-red-400 ml-0.5">*</span>;

export default function RegisterSkillTab({
  agentName,
  onSuccess,
}: RegisterSkillTabProps) {
  const [tiles, setTiles] = useState<TileOption[]>([]);
  const [tilesLoading, setTilesLoading] = useState(true);
  const [tilesError, setTilesError] = useState('');

  const [form, setForm] = useState<Partial<RegisterSkillRequest>>({});
  const [tagsInput, setTagsInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState(false);

  // Load eligible tiles on mount
  useEffect(() => {
    setTilesLoading(true);
    portalSkillsService
      .listAdminTiles()
      .then((data) => {
        setTiles(data);
        // Auto-select if the current agent is an eligible tile
        if (agentName && data.some((t) => t.name === agentName)) {
          setForm((f) => ({ ...f, tile_name: agentName }));
        } else if (data.length === 1) {
          setForm((f) => ({ ...f, tile_name: data[0].name }));
        }
      })
      .catch(() =>
        setTilesError('Could not load eligible tiles. Check your permissions.'),
      )
      .finally(() => setTilesLoading(false));
  }, [agentName]);

  const set =
    (k: keyof RegisterSkillRequest) =>
    (
      e: React.ChangeEvent<
        HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement
      >,
    ) =>
      setForm((f) => ({ ...f, [k]: e.target.value }));

  const toList = (s: string): string[] | undefined =>
    s.trim()
      ? s
          .split(',')
          .map((v) => v.trim())
          .filter(Boolean)
      : undefined;

  const handleRegister = async () => {
    if (
      !form.name ||
      !form.description ||
      !form.gitlab_project_id ||
      !form.gitlab_file_path ||
      !form.author?.trim()
    ) {
      setError(
        'Skill Name, Description, GitLab Project ID, GitLab File Path, and Author are required.',
      );
      return;
    }
    if (!form.tile_name) {
      setError('Please select a tile to scope this skill to.');
      return;
    }
    setError('');
    setLoading(true);
    try {
      await portalSkillsService.registerSkill({
        name: form.name!,
        description: form.description!,
        gitlab_project_id: form.gitlab_project_id!,
        gitlab_file_path: form.gitlab_file_path!,
        tile_name: form.tile_name!,
        author: form.author.trim(),
        tags: toList(tagsInput),
      });
      setSuccess(true);
    } catch (err: any) {
      setError(
        err?.response?.data?.detail || err?.message || 'Registration failed',
      );
    } finally {
      setLoading(false);
    }
  };

  const handleReset = () => {
    setForm({});
    setTagsInput('');
    setError('');
    setSuccess(false);
  };

  if (success) {
    return (
      <div className="flex-1 flex flex-col items-center justify-center gap-4 px-8 py-12">
        <div
          className="w-14 h-14 rounded-full flex items-center justify-center shadow-lg"
          style={{ backgroundColor: '#00B14F' }}
        >
          <span className="text-white text-2xl font-bold">✓</span>
        </div>
        <p className="text-base font-semibold text-gray-900 dark:text-white text-center">
          Skill registered successfully!
        </p>
        <p className="text-sm text-gray-500 dark:text-gray-400 text-center">
          Switch to the <strong>Private Skills</strong> tab to see it.
        </p>
        <div className="flex gap-3 mt-2">
          <button
            onClick={handleReset}
            className="px-5 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded-lg text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
          >
            Register Another
          </button>
          <button
            onClick={onSuccess}
            className="px-5 py-2 text-sm font-semibold text-white rounded-lg transition-all hover:opacity-90"
            style={{ backgroundColor: '#00B14F' }}
          >
            View Private Skills →
          </button>
        </div>
      </div>
    );
  }

  // No tiles available
  if (!tilesLoading && tiles.length === 0 && !tilesError) {
    return (
      <div className="flex-1 flex flex-col items-center justify-center gap-3 px-8 py-16 text-center">
        <div className="w-12 h-12 rounded-full bg-gray-100 dark:bg-gray-700 flex items-center justify-center">
          <span className="text-2xl">🔒</span>
        </div>
        <p className="text-sm font-semibold text-gray-700 dark:text-gray-200">
          No eligible tiles
        </p>
        <p className="text-xs text-gray-500 dark:text-gray-400 max-w-xs">
          You must be an admin of a restricted tile to register private skills.
          Contact your tile admin or the portal team for access.
        </p>
      </div>
    );
  }

  return (
    <div className="flex flex-col flex-1 min-h-0">
      {/* Scrollable form body */}
      <div className="flex-1 overflow-y-auto">
        <div className="max-w-3xl mx-auto px-8 py-6 space-y-5">
          {/* Tile selector (required — determines access) */}
          <div>
            <label className={LABEL}>Tile {REQUIRED}</label>
            {tilesLoading ? (
              <div className="h-10 rounded-lg bg-gray-100 dark:bg-gray-700 animate-pulse" />
            ) : tilesError ? (
              <p className="text-xs text-red-500 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg px-3 py-2">
                {tilesError}
              </p>
            ) : (
              <select
                value={form.tile_name || ''}
                onChange={set('tile_name')}
                className={INPUT}
                disabled={tiles.length === 1}
              >
                <option value="" disabled>
                  Select a restricted tile…
                </option>
                {tiles.map((t) => (
                  <option key={t.name} value={t.name}>
                    {t.label}
                  </option>
                ))}
              </select>
            )}
            <p className="mt-1 text-[10px] text-gray-400 dark:text-gray-500">
              Skills are scoped to this tile. Only tile admins and users can
              view and use them.
            </p>
          </div>

          {/* Skill Name */}
          <div>
            <label className={LABEL}>Skill Name {REQUIRED}</label>
            <input
              type="text"
              value={form.name || ''}
              onChange={set('name')}
              placeholder="e.g. GMV Analysis"
              className={INPUT}
            />
          </div>

          {/* Description */}
          <div>
            <label className={LABEL}>Description {REQUIRED}</label>
            <textarea
              value={form.description || ''}
              onChange={set('description')}
              rows={3}
              placeholder="What does this skill do? Provide a clear summary so agents can understand when to use it."
              className={`${INPUT} resize-none`}
            />
          </div>

          {/* GitLab Project ID + GitLab File Path */}
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className={LABEL}>GitLab Project ID {REQUIRED}</label>
              <input
                type="text"
                value={form.gitlab_project_id || ''}
                onChange={set('gitlab_project_id')}
                placeholder="e.g. 12345"
                className={INPUT}
              />
            </div>
            <div>
              <label className={LABEL}>GitLab File Path {REQUIRED}</label>
              <input
                type="text"
                value={form.gitlab_file_path || ''}
                onChange={set('gitlab_file_path')}
                placeholder="e.g. skills/gmv/SKILL.md"
                className={INPUT}
              />
            </div>
          </div>

          {/* Author (required) */}
          <div>
            <label className={LABEL}>Author {REQUIRED}</label>
            <input
              type="text"
              value={form.author || ''}
              onChange={set('author')}
              placeholder="e.g. alice.tan"
              className={INPUT}
            />
          </div>

          {/* Optional divider */}
          <div className="flex items-center gap-3 pt-1">
            <div className="flex-1 h-px bg-gray-200 dark:bg-gray-700" />
            <span className="text-[10px] font-semibold uppercase tracking-widest text-gray-400 dark:text-gray-500">
              Optional
            </span>
            <div className="flex-1 h-px bg-gray-200 dark:bg-gray-700" />
          </div>

          {/* Tags (optional) */}
          <div>
            <label className={LABEL}>Tags</label>
            <input
              type="text"
              value={tagsInput}
              onChange={(e) => setTagsInput(e.target.value)}
              placeholder="comma-separated, e.g. analytics, gmv"
              className={INPUT}
            />
          </div>

          {error && (
            <p className="text-sm text-red-500 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg px-3 py-2">
              {error}
            </p>
          )}
        </div>
      </div>

      {/* Sticky footer */}
      <div className="flex-shrink-0 border-t border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-800/50 px-8 py-4">
        <div className="max-w-3xl mx-auto">
          <button
            onClick={handleRegister}
            disabled={loading || tilesLoading || tiles.length === 0}
            className="w-full py-3 text-sm font-semibold text-white rounded-lg transition-all hover:opacity-90 disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-2 shadow-sm"
            style={{ backgroundColor: '#00B14F' }}
          >
            <HiPlus className="w-4 h-4" />
            {loading ? 'Registering…' : 'Register Skill'}
          </button>
        </div>
      </div>
    </div>
  );
}

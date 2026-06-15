'use client';

/**
 * PrivateSkillsPanel
 *
 * Shown in the "Private Skills" tab of SkillsModal.
 * Layout mirrors the public skills tab exactly — same pill count, same search bar,
 * same 3-column card grid with checkbox selection.
 * Cards also surface management actions (permissions, refresh, delete) in their footer.
 */

import React, { useCallback, useEffect, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import rehypeRaw from 'rehype-raw';
import {
  HiCheck,
  HiChevronLeft,
  HiExternalLink,
  HiInformationCircle,
  HiLockClosed,
  HiRefresh,
  HiSearch,
  HiTag,
  HiTrash,
} from 'react-icons/hi';
import type { SkillLockStatus } from '@src/types/skills';
import {
  type PortalSkill,
  type SkillFile,
  portalSkillsService,
} from '@src/services/portalSkillsService';

// ---------------------------------------------------------------------------
// Types / props
// ---------------------------------------------------------------------------

interface PrivateSkillsPanelProps {
  agentName?: string;
  selectedIds: string[];
  onToggle: (id: string) => void;
  isReadOnly?: boolean;
  lockStatus?: SkillLockStatus;
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function parsePortalId(prefixedId: string): number {
  return parseInt(prefixedId.replace('portal:', ''), 10);
}

// ---------------------------------------------------------------------------
// Shared display components
// ---------------------------------------------------------------------------

const Pill = ({
  text,
  color = 'green',
}: {
  text: string;
  color?: 'green' | 'blue' | 'purple' | 'gray';
}) => {
  const cls: Record<string, string> = {
    green: 'bg-grab-green/10 text-grab-green border-grab-green/20',
    blue: 'bg-blue-50 dark:bg-blue-900/30 text-blue-600 dark:text-blue-400 border-blue-200 dark:border-blue-700',
    purple:
      'bg-purple-50 dark:bg-purple-900/30 text-purple-600 dark:text-purple-400 border-purple-200 dark:border-purple-700',
    gray: 'bg-gray-100 dark:bg-gray-700 text-gray-600 dark:text-gray-300 border-gray-200 dark:border-gray-600',
  };
  return (
    <span
      className={`inline-flex items-center gap-1 px-2 py-0.5 text-[10px] font-medium rounded border ${cls[color]}`}
    >
      {text}
    </span>
  );
};

const MetaRow = ({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) => (
  <div className="flex items-start gap-3 px-4 py-2.5 border-b border-gray-100 dark:border-gray-700/40 last:border-0">
    <span className="shrink-0 w-28 text-[12px] font-medium text-gray-500 dark:text-gray-400 leading-5">
      {label}
    </span>
    <span className="flex-1 text-[12px] text-gray-800 dark:text-gray-200 min-w-0 leading-5">
      {children}
    </span>
  </div>
);

function SectionHeader({
  title,
  badge,
  action,
}: {
  title: string;
  badge?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex items-center gap-2 mb-2">
      <h4 className="text-[10.5px] font-semibold uppercase tracking-widest text-gray-400 dark:text-gray-500 shrink-0">
        {title}
      </h4>
      {badge && (
        <span className="text-[10px] font-medium text-gray-400 dark:text-gray-500 bg-gray-100 dark:bg-gray-700/80 px-1.5 py-0.5 rounded-full border border-gray-200 dark:border-gray-600 shrink-0">
          {badge}
        </span>
      )}
      <div className="flex-1 h-px bg-gray-100 dark:bg-gray-700/60" />
      {action}
    </div>
  );
}

/** Renders markdown content with proper formatting */
function MarkdownContent({ content }: { content: string }) {
  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      rehypePlugins={[rehypeRaw]}
      components={{
        h1: ({ children }) => (
          <h1 className="text-lg font-bold text-gray-900 dark:text-white mt-5 mb-2 first:mt-0 pb-1 border-b border-gray-200 dark:border-gray-700">
            {children}
          </h1>
        ),
        h2: ({ children }) => (
          <h2 className="text-base font-semibold text-gray-800 dark:text-gray-100 mt-4 mb-2 first:mt-0">
            {children}
          </h2>
        ),
        h3: ({ children }) => (
          <h3 className="text-sm font-semibold text-gray-800 dark:text-gray-200 mt-3 mb-1.5 first:mt-0">
            {children}
          </h3>
        ),
        h4: ({ children }) => (
          <h4 className="text-xs font-semibold text-gray-700 dark:text-gray-300 mt-2 mb-1 uppercase tracking-wide first:mt-0">
            {children}
          </h4>
        ),
        p: ({ children }) => (
          <p className="text-sm text-gray-700 dark:text-gray-300 leading-relaxed mb-3 last:mb-0">
            {children}
          </p>
        ),
        ul: ({ children }) => (
          <ul className="list-disc list-outside pl-5 mb-3 space-y-1 text-sm text-gray-700 dark:text-gray-300">
            {children}
          </ul>
        ),
        ol: ({ children }) => (
          <ol className="list-decimal list-outside pl-5 mb-3 space-y-1 text-sm text-gray-700 dark:text-gray-300">
            {children}
          </ol>
        ),
        li: ({ children }) => <li className="leading-relaxed">{children}</li>,
        code: ({ className, children, ...props }) => {
          const isBlock = className?.startsWith('language-');
          return isBlock ? (
            <code
              className={`block text-xs font-mono text-gray-800 dark:text-gray-200 bg-gray-50 dark:bg-gray-900/80 rounded px-3 py-2 overflow-x-auto leading-relaxed ${className ?? ''}`}
              {...props}
            >
              {children}
            </code>
          ) : (
            <code
              className="text-[12px] font-mono text-grab-green dark:text-grab-green bg-grab-green/8 dark:bg-grab-green/10 px-1.5 py-0.5 rounded"
              {...props}
            >
              {children}
            </code>
          );
        },
        pre: ({ children }) => (
          <pre className="mb-3 rounded-lg overflow-hidden border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-900/80">
            {children}
          </pre>
        ),
        blockquote: ({ children }) => (
          <blockquote className="border-l-4 border-grab-green/40 pl-4 my-3 text-sm text-gray-600 dark:text-gray-400 italic">
            {children}
          </blockquote>
        ),
        a: ({ href, children }) => (
          <a
            href={href}
            target="_blank"
            rel="noopener noreferrer"
            className="text-blue-600 dark:text-blue-400 hover:underline"
          >
            {children}
          </a>
        ),
        strong: ({ children }) => (
          <strong className="font-semibold text-gray-900 dark:text-white">
            {children}
          </strong>
        ),
        em: ({ children }) => (
          <em className="italic text-gray-700 dark:text-gray-300">
            {children}
          </em>
        ),
        hr: () => <hr className="my-4 border-gray-200 dark:border-gray-700" />,
        table: ({ children }) => (
          <div className="overflow-x-auto mb-3">
            <table className="min-w-full text-xs border-collapse border border-gray-200 dark:border-gray-700 rounded">
              {children}
            </table>
          </div>
        ),
        th: ({ children }) => (
          <th className="border border-gray-200 dark:border-gray-700 bg-gray-100 dark:bg-gray-800 px-3 py-1.5 text-left font-semibold text-gray-700 dark:text-gray-300">
            {children}
          </th>
        ),
        td: ({ children }) => (
          <td className="border border-gray-200 dark:border-gray-700 px-3 py-1.5 text-gray-700 dark:text-gray-300">
            {children}
          </td>
        ),
      }}
    >
      {content}
    </ReactMarkdown>
  );
}

/** Strips YAML frontmatter (---...---) from SKILL.md content for display */
function stripFrontmatter(content: string): string {
  return content.replace(/^---[\s\S]*?---\n?/, '').trim();
}

// ---------------------------------------------------------------------------
// File extension → badge colour / label helpers
// ---------------------------------------------------------------------------

const EXT_META: Record<string, { label: string; color: string }> = {
  py: {
    label: 'py',
    color: 'bg-blue-100 dark:bg-blue-900/40 text-blue-600 dark:text-blue-300',
  },
  sh: {
    label: 'sh',
    color:
      'bg-orange-100 dark:bg-orange-900/40 text-orange-600 dark:text-orange-300',
  },
  js: {
    label: 'js',
    color:
      'bg-yellow-100 dark:bg-yellow-900/40 text-yellow-600 dark:text-yellow-300',
  },
  ts: {
    label: 'ts',
    color: 'bg-blue-100 dark:bg-blue-900/40 text-blue-700 dark:text-blue-300',
  },
  sql: {
    label: 'sql',
    color:
      'bg-purple-100 dark:bg-purple-900/40 text-purple-600 dark:text-purple-300',
  },
  md: {
    label: 'md',
    color: 'bg-gray-100 dark:bg-gray-700 text-gray-500 dark:text-gray-400',
  },
  txt: {
    label: 'txt',
    color: 'bg-gray-100 dark:bg-gray-700 text-gray-500 dark:text-gray-400',
  },
  json: {
    label: 'json',
    color:
      'bg-green-100 dark:bg-green-900/40 text-green-600 dark:text-green-300',
  },
  yaml: {
    label: 'yaml',
    color:
      'bg-green-100 dark:bg-green-900/40 text-green-600 dark:text-green-300',
  },
  yml: {
    label: 'yml',
    color:
      'bg-green-100 dark:bg-green-900/40 text-green-600 dark:text-green-300',
  },
  r: {
    label: 'r',
    color: 'bg-blue-100 dark:bg-blue-900/40 text-blue-600 dark:text-blue-300',
  },
  go: {
    label: 'go',
    color: 'bg-cyan-100 dark:bg-cyan-900/40 text-cyan-600 dark:text-cyan-300',
  },
};

function extOf(filename: string): string {
  const parts = filename.split('.');
  return parts.length > 1 ? parts[parts.length - 1].toLowerCase() : '';
}

function ExtBadge({ filename }: { filename: string }) {
  const ext = extOf(filename);
  const meta = EXT_META[ext] ?? {
    label: ext || 'file',
    color: 'bg-gray-100 dark:bg-gray-700 text-gray-500 dark:text-gray-400',
  };
  return (
    <span
      className={`shrink-0 text-[10px] font-mono font-medium px-1.5 py-0.5 rounded ${meta.color}`}
    >
      {meta.label}
    </span>
  );
}

// ---------------------------------------------------------------------------
// Expandable file row with lazy content fetching
// ---------------------------------------------------------------------------

function FileRow({ file, skillId }: { file: SkillFile; skillId: number }) {
  const [open, setOpen] = useState(false);
  const [content, setContent] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [copied, setCopied] = useState(false);

  const toggle = async () => {
    if (!open && content === null) {
      setLoading(true);
      try {
        const text = await portalSkillsService.getSkillFileContent(
          skillId,
          file.path,
        );
        setContent(text);
      } catch {
        setContent('(Could not load file content)');
      } finally {
        setLoading(false);
      }
    }
    setOpen((v) => !v);
  };

  const handleCopy = (e: React.MouseEvent) => {
    e.stopPropagation();
    if (!content) return;
    navigator.clipboard.writeText(content);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="border-b border-gray-100 dark:border-gray-700/60 last:border-0">
      {/* Row header — click to expand */}
      <button
        onClick={toggle}
        className="w-full flex items-center gap-3 px-4 py-2.5 bg-gray-50/50 dark:bg-gray-900/30 hover:bg-gray-100 dark:hover:bg-gray-700/40 transition-colors text-left"
      >
        <ExtBadge filename={file.name} />
        <code className="flex-1 text-xs text-gray-700 dark:text-gray-300 font-mono truncate">
          {file.path}
        </code>
        {loading ? (
          <div className="shrink-0 w-3.5 h-3.5 border-2 border-grab-green border-t-transparent rounded-full animate-spin" />
        ) : (
          <HiChevronLeft
            className={`shrink-0 w-3.5 h-3.5 text-gray-400 transition-transform duration-150 ${open ? '-rotate-90' : 'rotate-180'}`}
          />
        )}
      </button>

      {/* Expanded content */}
      {open && content !== null && (
        <div className="bg-white dark:bg-gray-900">
          <div className="flex items-center justify-end px-4 py-1.5 border-b border-gray-100 dark:border-gray-700/60 bg-gray-50 dark:bg-gray-800/60">
            <button
              onClick={handleCopy}
              className="text-[11px] text-gray-400 hover:text-gray-600 dark:hover:text-gray-200 transition-colors"
            >
              {copied ? '✓ Copied' : 'Copy'}
            </button>
          </div>
          {extOf(file.name) === 'md' ? (
            <div className="p-5 max-h-80 overflow-y-auto prose-sm">
              <MarkdownContent content={content} />
            </div>
          ) : (
            <pre className="text-xs text-gray-800 dark:text-gray-200 leading-relaxed p-4 whitespace-pre-wrap font-mono overflow-x-auto max-h-64">
              {content}
            </pre>
          )}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Inline detail view — replaces the grid when ℹ is clicked. No overlay/portal needed.
// ---------------------------------------------------------------------------

function SkillDetailView({
  skill: initialSkill,
  onBack,
}: {
  skill: PortalSkill;
  onBack: () => void;
}) {
  const [skill, setSkill] = useState<PortalSkill>(initialSkill);
  const [contentLoading, setContentLoading] = useState(
    !initialSkill.file_content,
  );
  const [files, setFiles] = useState<SkillFile[] | null>(null);
  const [filesLoading, setFilesLoading] = useState(true);
  const [copied, setCopied] = useState(false);

  const numericId = parsePortalId(initialSkill.id);

  // Fetch full SKILL.md content if not already in the list payload
  useEffect(() => {
    if (initialSkill.file_content) return;
    setContentLoading(true);
    portalSkillsService
      .getSkill(numericId)
      .then((full) => setSkill(full))
      .catch(() => {})
      .finally(() => setContentLoading(false));
  }, [numericId, initialSkill.file_content]);

  // Fetch real directory file listing from GitLab
  useEffect(() => {
    setFilesLoading(true);
    portalSkillsService
      .listSkillFiles(numericId)
      .then((f) => setFiles(f))
      .catch(() => setFiles([]))
      .finally(() => setFilesLoading(false));
  }, [numericId]);

  // Use the human-readable project path (e.g. "analytics/edw-skills-store") and the
  // actual default branch (e.g. "main") — numeric IDs and HEAD do not work on this instance.
  const gitlabProjectPart =
    skill.gitlab_project_path || skill.gitlab_project_id;
  const gitlabBranch = skill.gitlab_default_branch || 'main';
  const gitlabUrl = skill.gitlab_file_path
    ? `https://gitlab.example.net/${gitlabProjectPart}/-/blob/${gitlabBranch}/${skill.gitlab_file_path}`
    : null;

  const displayContent = skill.file_content
    ? stripFrontmatter(skill.file_content)
    : null;

  const handleCopy = () => {
    if (!displayContent) return;
    navigator.clipboard.writeText(displayContent);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="flex flex-col flex-1 min-h-0">
      {/* Back bar */}
      <div className="flex items-center gap-3 px-4 py-2.5 border-b border-gray-200 dark:border-gray-700 flex-shrink-0 bg-gray-50 dark:bg-gray-800/50">
        <button
          onClick={onBack}
          className="flex items-center gap-1 px-2.5 py-1.5 rounded-md text-xs font-medium text-gray-600 dark:text-gray-300 bg-white dark:bg-gray-700 border border-gray-200 dark:border-gray-600 hover:bg-gray-50 dark:hover:bg-gray-600 hover:border-gray-300 dark:hover:border-gray-500 transition-all shadow-sm"
        >
          <HiChevronLeft className="w-3.5 h-3.5" />
          Back
        </button>
        <div className="w-px h-4 bg-gray-300 dark:bg-gray-600" />
        <h3 className="text-sm font-semibold text-gray-900 dark:text-white truncate">
          {skill.name}
        </h3>
        {skill.status && <Pill text={skill.status} color="gray" />}
      </div>

      {/* Scrollable detail content */}
      <div className="flex-1 overflow-y-auto px-6 py-4 space-y-4 min-h-0">
        {/* Description + tags */}
        <div>
          <p className="text-sm text-gray-600 dark:text-gray-300 leading-relaxed">
            {skill.description}
          </p>
          {skill.tags && skill.tags.length > 0 && (
            <div className="flex flex-wrap gap-1.5 mt-2">
              {skill.tags.map((tag) => (
                <Pill key={tag} text={tag} color="green" />
              ))}
            </div>
          )}
        </div>

        {/* Skill Info */}
        <div>
          <SectionHeader title="Skill Info" />
          <div className="rounded-lg border border-gray-200 dark:border-gray-700 overflow-hidden bg-white dark:bg-gray-900/20">
            <MetaRow label="GitLab Project ID">
              <span className="font-mono">
                {skill.gitlab_project_id || '—'}
              </span>
            </MetaRow>
            <MetaRow label="File Path">
              <code className="font-mono break-all">
                {skill.gitlab_file_path || '—'}
              </code>
            </MetaRow>
            {gitlabUrl && (
              <MetaRow label="GitLab URL">
                <a
                  href={gitlabUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 text-blue-600 dark:text-blue-400 hover:underline"
                >
                  View File in GitLab <HiExternalLink className="w-3 h-3" />
                </a>
              </MetaRow>
            )}
            <MetaRow label="Author">
              {skill.author || skill.created_by || '—'}
            </MetaRow>
            <MetaRow label="Created">
              {skill.created_at
                ? new Date(skill.created_at).toLocaleString()
                : '—'}
            </MetaRow>
            <MetaRow label="Last Updated">
              {skill.updated_at
                ? new Date(skill.updated_at).toLocaleString()
                : '—'}
            </MetaRow>
          </div>
        </div>

        {/* Permissions */}
        <div>
          <SectionHeader title="Access" />
          <div className="rounded-lg border border-gray-200 dark:border-gray-700 overflow-hidden bg-white dark:bg-gray-900/20">
            <MetaRow label="Tile">
              {skill.tile_name ? (
                <Pill
                  text={skill.tile_name
                    .replace(/_/g, ' ')
                    .replace(/\b\w/g, (c) => c.toUpperCase())}
                  color="blue"
                />
              ) : (
                <span className="italic text-[12px] text-gray-400">
                  owner only (unscoped)
                </span>
              )}
            </MetaRow>
            <MetaRow label="Visibility">
              {skill.tile_name ? (
                <span>
                  All admins and users of the{' '}
                  <strong className="font-semibold">{skill.tile_name}</strong>{' '}
                  tile
                </span>
              ) : (
                <span className="italic text-gray-400">
                  visible to owner only
                </span>
              )}
            </MetaRow>
            <MetaRow label="Registered by">{skill.created_by}</MetaRow>
          </div>
        </div>

        {/* Files — real directory listing from GitLab */}
        <div>
          <SectionHeader
            title="Files"
            badge={
              filesLoading
                ? '…'
                : files !== null
                  ? String(files.length)
                  : undefined
            }
          />
          {filesLoading ? (
            <div className="flex items-center justify-center py-6">
              <div className="animate-spin w-5 h-5 border-2 border-grab-green border-t-transparent rounded-full" />
            </div>
          ) : !files || files.length === 0 ? (
            <div className="rounded-xl border border-dashed border-gray-300 dark:border-gray-600 py-6 text-center">
              <p className="text-xs text-gray-400">
                No files found in this skill's directory.
              </p>
            </div>
          ) : (
            <div className="rounded-xl border border-gray-200 dark:border-gray-700 overflow-hidden divide-y divide-gray-100 dark:divide-gray-700/60">
              {files.map((file) => (
                <FileRow key={file.path} file={file} skillId={numericId} />
              ))}
            </div>
          )}
        </div>

        {/* SKILL.md content */}
        <div>
          <SectionHeader
            title="Skill Content"
            action={
              displayContent ? (
                <button
                  onClick={handleCopy}
                  className="text-[11px] text-gray-400 hover:text-gray-600 dark:hover:text-gray-200 transition-colors flex items-center gap-1"
                >
                  {copied ? '✓ Copied' : 'Copy'}
                </button>
              ) : undefined
            }
          />
          <div className="flex items-center gap-2 mb-3">
            <span className="text-[10px] font-mono font-medium text-gray-400 dark:text-gray-500 bg-gray-100 dark:bg-gray-800 border border-gray-200 dark:border-gray-700 px-2 py-0.5 rounded">
              SKILL.md
            </span>
          </div>
          {contentLoading ? (
            <div className="flex items-center justify-center py-8">
              <div className="animate-spin w-6 h-6 border-2 border-grab-green border-t-transparent rounded-full" />
            </div>
          ) : displayContent ? (
            <div className="rounded-xl border border-gray-200 dark:border-gray-700 overflow-hidden bg-white dark:bg-gray-900/40">
              <div className="p-5">
                <MarkdownContent content={displayContent} />
              </div>
            </div>
          ) : (
            <div className="rounded-xl border border-dashed border-gray-300 dark:border-gray-600 py-8 text-center">
              <p className="text-xs text-gray-400">
                Skill content not available. Try refreshing from GitLab.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Skill card — mirrors public skill card styling
// ---------------------------------------------------------------------------

function PrivateSkillCard({
  skill,
  isSelected,
  disabled,
  isLocked,
  lockedBy,
  onToggle,
  onInfo,
  onRefresh,
  onDelete,
  canDelete,
  actionsDisabled,
}: {
  skill: PortalSkill;
  isSelected: boolean;
  disabled: boolean;
  isLocked: boolean;
  lockedBy?: string;
  onToggle: () => void;
  onInfo: () => void;
  onRefresh: () => void;
  onDelete: () => void;
  canDelete: boolean;
  actionsDisabled: boolean;
}) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div
      className={`relative rounded-lg border-2 transition-all duration-200 text-left group ${
        isSelected
          ? 'border-grab-green bg-grab-green/5 shadow-sm'
          : 'border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 hover:border-grab-green/50 hover:shadow-md'
      }`}
    >
      {/* Main clickable area */}
      <button
        onClick={onToggle}
        disabled={disabled}
        className={`w-full p-4 text-left ${disabled ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer'}`}
      >
        {/* Checkbox + lock badge */}
        <div className="absolute top-3 right-3 flex items-center gap-2">
          {isLocked && isSelected && (
            <span
              className="inline-flex items-center px-1.5 py-0.5 text-xs font-medium rounded-md bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-300 border border-orange-200 dark:border-orange-700"
              title={`Locked by ${lockedBy || 'administrator'}`}
            >
              <HiLockClosed className="w-3 h-3" />
            </span>
          )}
          <div
            className={`w-5 h-5 rounded border-2 transition-all duration-200 flex items-center justify-center ${
              isSelected
                ? 'bg-grab-green border-grab-green'
                : 'bg-white dark:bg-gray-700 border-gray-300 dark:border-gray-600 group-hover:border-grab-green'
            }`}
          >
            {isSelected && <HiCheck className="w-3.5 h-3.5 text-white" />}
          </div>
        </div>

        {/* Content */}
        <div className="pr-8">
          <h4 className="font-semibold text-sm text-gray-900 dark:text-white mb-1 line-clamp-2">
            {skill.name}
          </h4>

          <p
            className={`text-xs text-gray-600 dark:text-gray-400 mb-1 leading-relaxed ${!expanded ? 'line-clamp-2' : ''}`}
          >
            {skill.description}
          </p>

          {skill.description && skill.description.length > 80 && (
            <span
              onClick={(e) => {
                e.stopPropagation();
                setExpanded((v) => !v);
              }}
              className="text-xs text-blue-600 dark:text-blue-400 hover:underline mb-2 cursor-pointer inline-block"
            >
              {expanded ? 'Show less' : 'Show more'}
            </span>
          )}

          {/* Tags */}
          {skill.tags && skill.tags.length > 0 && (
            <div className="flex flex-wrap gap-1.5 mb-2">
              {skill.tags.slice(0, 3).map((tag, idx) => (
                <span
                  key={idx}
                  className="inline-flex items-center gap-1 px-2 py-0.5 text-[10px] font-medium rounded bg-grab-green/10 text-grab-green border border-grab-green/20"
                >
                  <HiTag className="w-2.5 h-2.5" />
                  {tag}
                </span>
              ))}
              {skill.tags.length > 3 && (
                <span
                  className="px-2 py-0.5 text-[10px] font-medium text-gray-500 dark:text-gray-400 cursor-help"
                  title={skill.tags.slice(3).join(', ')}
                >
                  +{skill.tags.length - 3} more
                </span>
              )}
            </div>
          )}

          {/* Metadata row */}
          <div className="flex items-center gap-3 text-[10px] text-gray-500 dark:text-gray-400 mt-2 pt-2 border-t border-gray-100 dark:border-gray-700">
            {skill.updated_at && (
              <span>
                Updated {new Date(skill.updated_at).toLocaleDateString()}
              </span>
            )}
            {skill.author && (
              <span className="truncate">by {skill.author}</span>
            )}
          </div>
        </div>
      </button>

      {/* Management action row */}
      <div className="flex items-center justify-end gap-0.5 px-3 pb-2 -mt-1">
        <button
          onClick={(e) => {
            e.stopPropagation();
            onInfo();
          }}
          title="View skill details"
          className="p-1.5 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-700 text-gray-400 hover:text-gray-600 dark:hover:text-gray-300 transition-colors"
        >
          <HiInformationCircle className="w-3.5 h-3.5" />
        </button>
        <button
          onClick={(e) => {
            e.stopPropagation();
            onRefresh();
          }}
          title={
            actionsDisabled ? 'Locked - cannot refresh' : 'Refresh from GitLab'
          }
          disabled={actionsDisabled}
          className={`p-1.5 rounded-lg transition-colors ${
            actionsDisabled
              ? 'text-gray-300 dark:text-gray-600 cursor-not-allowed'
              : 'hover:bg-gray-100 dark:hover:bg-gray-700 text-gray-300 hover:text-gray-500 dark:text-gray-500 dark:hover:text-gray-300'
          }`}
        >
          <HiRefresh className="w-3.5 h-3.5" />
        </button>
        {canDelete && (
          <button
            onClick={(e) => {
              e.stopPropagation();
              onDelete();
            }}
            title={actionsDisabled ? 'Locked - cannot delete' : 'Delete'}
            disabled={actionsDisabled}
            className={`p-1.5 rounded-lg transition-colors ${
              actionsDisabled
                ? 'text-gray-300 dark:text-gray-600 cursor-not-allowed'
                : 'hover:bg-red-50 dark:hover:bg-red-900/30 text-red-300 hover:text-red-500 dark:text-red-500 dark:hover:text-red-300'
            }`}
          >
            <HiTrash className="w-3.5 h-3.5" />
          </button>
        )}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main panel
// ---------------------------------------------------------------------------

export default function PrivateSkillsPanel({
  agentName,
  selectedIds,
  onToggle,
  isReadOnly = false,
  lockStatus,
}: PrivateSkillsPanelProps) {
  const [skills, setSkills] = useState<PortalSkill[]>([]);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState('');
  const [toast, setToast] = useState<{
    type: 'success' | 'error';
    msg: string;
  } | null>(null);
  const [detailSkill, setDetailSkill] = useState<PortalSkill | null>(null);

  const showToast = (type: 'success' | 'error', msg: string) => {
    setToast({ type, msg });
    setTimeout(() => setToast(null), 3500);
  };

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await portalSkillsService.listSkills({ limit: 100 });
      setSkills(res.data);
    } catch {
      showToast('error', 'Failed to load private skills');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const filtered = skills.filter(
    (s) =>
      s.name.toLowerCase().includes(search.toLowerCase()) ||
      s.description.toLowerCase().includes(search.toLowerCase()) ||
      (s.tags ?? []).some((t) =>
        t.toLowerCase().includes(search.toLowerCase()),
      ),
  );

  const selectedSkills = filtered.filter((s) => selectedIds.includes(s.id));
  const unselectedSkills = filtered.filter((s) => !selectedIds.includes(s.id));
  const isDisabled = isReadOnly || !!lockStatus?.is_locked;

  const handleRefresh = async (skill: PortalSkill) => {
    if (isDisabled) {
      showToast(
        'error',
        'Skills are locked. Unlock first to refresh private skills.',
      );
      return;
    }
    try {
      await portalSkillsService.refreshSkill(
        parsePortalId(skill.id),
        agentName,
      );
      showToast('success', `"${skill.name}" refreshed from GitLab`);
      load();
    } catch (err: any) {
      showToast('error', err?.response?.data?.detail || 'Refresh failed');
    }
  };

  const handleDelete = async (skill: PortalSkill) => {
    if (isDisabled) {
      showToast(
        'error',
        'Skills are locked. Unlock first to delete private skills.',
      );
      return;
    }
    if (!skill.can_manage) {
      showToast('error', 'Only tile admins can delete this skill');
      return;
    }
    if (!window.confirm(`Delete "${skill.name}"? This cannot be undone.`))
      return;
    try {
      await portalSkillsService.deleteSkill(parsePortalId(skill.id), agentName);
      showToast('success', `"${skill.name}" deleted`);
      load();
    } catch (err: any) {
      showToast('error', err?.response?.data?.detail || 'Delete failed');
    }
  };

  // Inline detail view — no overlays, just replace the grid
  if (detailSkill) {
    return (
      <SkillDetailView
        skill={detailSkill}
        onBack={() => setDetailSkill(null)}
      />
    );
  }

  return (
    <div className="flex flex-col flex-1 min-h-0 relative">
      {/* Search bar — mirrors public skills bar */}
      <div className="px-6 py-4 border-b border-gray-200 dark:border-gray-700 flex-shrink-0 bg-gray-50 dark:bg-gray-800/50">
        {/* Count pill */}
        <div className="flex justify-center mb-3">
          <div className="px-4 py-1.5 rounded-full bg-grab-green/10 border border-grab-green/20">
            <span className="text-sm font-semibold text-grab-green">
              {skills.length} Private Skill{skills.length !== 1 ? 's' : ''}{' '}
              Available
            </span>
          </div>
        </div>

        {/* Search input */}
        <div className="relative">
          <HiSearch className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-400" />
          <input
            type="text"
            placeholder="Search by name, description, or tags..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full pl-10 pr-4 py-2.5 rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-white placeholder-gray-500 dark:placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-grab-green focus:border-transparent transition-all"
          />
        </div>
      </div>

      {/* Skills content */}
      <div className="flex-1 overflow-y-auto px-6 py-4 min-h-0">
        {loading ? (
          <div className="flex items-center justify-center py-12">
            <div className="animate-spin w-8 h-8 border-4 border-grab-green border-t-transparent rounded-full" />
          </div>
        ) : filtered.length === 0 ? (
          <div className="text-center py-12">
            <div className="w-16 h-16 mx-auto mb-4 rounded-full bg-gray-100 dark:bg-gray-700 flex items-center justify-center">
              <HiSearch className="w-8 h-8 text-gray-400" />
            </div>
            <p className="text-gray-500 dark:text-gray-400 font-medium">
              {search ? 'No skills match your search' : 'No private skills yet'}
            </p>
            {search ? (
              <button
                onClick={() => setSearch('')}
                className="mt-3 text-sm text-grab-green hover:underline"
              >
                Clear search
              </button>
            ) : (
              <p className="mt-2 text-xs text-gray-400 dark:text-gray-500">
                Use the <strong>Register Skill</strong> tab to add private
                skills.
              </p>
            )}
          </div>
        ) : (
          <div className="space-y-6">
            {/* Selected Skills section */}
            {selectedSkills.length > 0 && (
              <div>
                <div className="flex items-center gap-3 mb-4">
                  <h3 className="text-sm font-bold text-gray-900 dark:text-white uppercase tracking-wide">
                    Selected Skills
                  </h3>
                  <div className="flex-1 h-px bg-gray-200 dark:bg-gray-700" />
                  <span className="text-xs font-medium text-grab-green bg-grab-green/10 px-2 py-1 rounded">
                    {selectedSkills.length}{' '}
                    {selectedSkills.length === 1 ? 'skill' : 'skills'}
                  </span>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                  {selectedSkills.map((skill) => (
                    <PrivateSkillCard
                      key={skill.id}
                      skill={skill}
                      isSelected
                      disabled={isDisabled}
                      isLocked={!!lockStatus?.is_locked}
                      lockedBy={lockStatus?.locked_by}
                      onToggle={() => onToggle(skill.id)}
                      onInfo={() => setDetailSkill(skill)}
                      onRefresh={() => handleRefresh(skill)}
                      onDelete={() => handleDelete(skill)}
                      canDelete={!!skill.can_manage}
                      actionsDisabled={isDisabled}
                    />
                  ))}
                </div>
              </div>
            )}

            {/* Dashed separator */}
            {selectedSkills.length > 0 && unselectedSkills.length > 0 && (
              <div className="relative py-4">
                <div className="absolute inset-0 flex items-center">
                  <div className="w-full border-t-2 border-dashed border-gray-300 dark:border-gray-600" />
                </div>
                <div className="relative flex justify-center">
                  <span className="px-4 bg-white dark:bg-gray-800 text-xs font-medium text-gray-500 dark:text-gray-400 uppercase tracking-wider">
                    All Skills
                  </span>
                </div>
              </div>
            )}

            {/* Unselected skills */}
            {unselectedSkills.length > 0 && (
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                {unselectedSkills.map((skill) => (
                  <PrivateSkillCard
                    key={skill.id}
                    skill={skill}
                    isSelected={false}
                    disabled={isDisabled}
                    isLocked={!!lockStatus?.is_locked}
                    lockedBy={lockStatus?.locked_by}
                    onToggle={() => onToggle(skill.id)}
                    onInfo={() => setDetailSkill(skill)}
                    onRefresh={() => handleRefresh(skill)}
                    onDelete={() => handleDelete(skill)}
                    canDelete={!!skill.can_manage}
                    actionsDisabled={isDisabled}
                  />
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Toast */}
      {toast && (
        <div
          className={`absolute bottom-4 left-1/2 -translate-x-1/2 px-4 py-2 rounded-lg text-white text-xs shadow-lg z-20 ${
            toast.type === 'success' ? 'bg-green-600' : 'bg-red-600'
          }`}
        >
          {toast.msg}
        </div>
      )}
    </div>
  );
}

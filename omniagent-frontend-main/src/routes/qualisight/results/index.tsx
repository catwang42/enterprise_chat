import { useState, useEffect, useCallback } from 'react';
import { useParams, useNavigate, useLocation } from 'react-router-dom';
import {
  ArrowDownTrayIcon,
  CheckCircleIcon,
  ExclamationCircleIcon,
  ArrowPathIcon,
  ChevronDownIcon,
  ChevronRightIcon,
  TagIcon,
  BookmarkIcon,
  XMarkIcon,
  StarIcon,
  ShareIcon,
  ClipboardDocumentIcon,
  LanguageIcon,
  ArrowTopRightOnSquareIcon,
} from '@heroicons/react/24/outline';
import { StarIcon as StarSolidIcon } from '@heroicons/react/24/solid';
import { getBaseUrl } from '@helpers/utilsHelper';
import { QUALISIGHT_PATH } from '..';
import {
  BackendAnalysis,
  getQualiSightApiPath,
  toUiAnalysis,
} from '../api';
import { QualiSightHeader } from '../components/QualiSightHeader';

export const QUALISIGHT_RESULTS_PATH = `${QUALISIGHT_PATH}/results`;

// ─── Types ────────────────────────────────────────────────────────────────────

interface Analysis {
  analysis_id: string;
  name: string;
  status: string;
  analysis_method: string;
  total_messages: number | null;
  total_clusters: number | null;
  total_topics: number | null;
  processing_time: number | null;
  created_at: string;
  description: string | null;
  key_insights?: string | string[] | null;
  tags?: string[] | null;
  is_favorite?: boolean;
  is_owner?: boolean;
}

interface SampleMessage {
  message?: string;
  text?: string; // clustering backend uses 'text'
  translated_message?: string | null;
  booking_code?: string;
  feedback_source?: string;
  country?: string;
  city?: string;
}

interface ClusterInfo {
  cluster_id: number;
  label: string;
  size: number;
  description?: string;
  insight?: string;
  top_tokens?: string[];
  sample_messages: (string | SampleMessage)[];
}

interface ClusterResults {
  analysis_id: string;
  total_messages: number;
  total_clusters: number;
  clusters: ClusterInfo[];
}

interface TopicInfo {
  topic_id: number;
  title: string;
  summary: string;
  message_count_estimate: number;
  sample_messages: (string | SampleMessage)[];
}

interface TopicResults {
  analysis_id: string;
  total_messages: number;
  total_topics: number;
  topics: TopicInfo[];
}

// ─── Helpers ──────────────────────────────────────────────────────────────────

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
}

function formatDuration(seconds: number | null): string {
  if (!seconds) return 'N/A';
  if (seconds < 60) return `${Math.round(seconds)}s`;
  const mins = Math.floor(seconds / 60);
  const secs = Math.round(seconds % 60);
  return secs > 0 ? `${mins}m ${secs}s` : `${mins}m`;
}

function extractMessageText(msg: string | SampleMessage): string {
  if (typeof msg === 'string') return msg;
  return msg.message ?? msg.text ?? '';
}

function extractBookingCode(msg: string | SampleMessage): string | null {
  if (typeof msg === 'string') return null;
  return msg.booking_code ?? null;
}

function normalizeSampleMessage(
  msg: string | SampleMessage,
): SampleMessage & { message: string } {
  if (typeof msg === 'string') return { message: msg };
  const text = msg.message ?? msg.text ?? '';
  return { message: text, ...msg };
}

function escapeHtml(value: string): string {
  return value
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function formatRichInsightsMarkup(raw: string): string {
  const trimmed = raw.trim();
  if (!trimmed) return '';

  // Keep fully structured HTML as-is.
  if (/<\s*(ul|ol|li)\b/i.test(trimmed)) {
    return trimmed;
  }

  // Convert lightweight HTML/plain text blocks into line-oriented text for normalization.
  const normalizedText = trimmed
    .replace(/<\s*br\s*\/?>/gi, '\n')
    .replace(/<\s*\/\s*p\s*>/gi, '\n')
    .replace(/<\s*\/\s*h[1-6]\s*>/gi, '\n')
    .replace(/<[^>]+>/g, '')
    .replace(/\n{3,}/g, '\n\n')
    .trim();

  const knownHeadings = new Set([
    'main themes identified',
    'service insights',
    'key operational findings',
    'actionable recommendations',
  ]);

  const lines = normalizedText
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean);

  const htmlParts: string[] = [];
  let activeList: 'ul' | 'ol' | null = null;
  let currentSection = '';
  const closeList = () => {
    if (activeList) {
      htmlParts.push(`</${activeList}>`);
      activeList = null;
    }
  };

  lines.forEach((line) => {
    const normalized = line.toLowerCase().replace(/:$/, '');
    if (knownHeadings.has(normalized)) {
      closeList();
      currentSection = normalized;
      htmlParts.push(`<h3>${escapeHtml(line.replace(/:$/, ''))}</h3>`);
      return;
    }

    const unorderedMatch = line.match(/^(?:[-*•])\s+(.+)$/);
    const orderedMatch = line.match(/^\d+\.\s+(.+)$/);
    const dashBulletMatch = line.match(/^([A-Za-z][A-Za-z0-9\s/&-]{2,80})\s-\s(.+)$/);
    const keyValueMatch = line.match(/^([A-Za-z][A-Za-z0-9\s/&-]{2,80}):\s+(.+)$/);
    const looksLikeThemeMetric =
      /\(\d+\s+messages?\)/i.test(line) || /-\s*\d+(\.\d+)?%/.test(line);
    const shouldForceBulletBySection =
      (currentSection === 'key operational findings' ||
        currentSection === 'actionable recommendations') &&
      line.length > 6;
    const shouldTreatAsBullet =
      Boolean(unorderedMatch || dashBulletMatch || orderedMatch) ||
      (currentSection === 'main themes identified' && looksLikeThemeMetric) ||
      shouldForceBulletBySection ||
      Boolean(keyValueMatch);

    if (orderedMatch) {
      if (activeList !== 'ol') {
        closeList();
        activeList = 'ol';
        htmlParts.push('<ol>');
      }
      htmlParts.push(`<li>${escapeHtml(orderedMatch[1].trim())}</li>`);
      return;
    }

    if (shouldTreatAsBullet) {
      if (activeList !== 'ul') {
        closeList();
        activeList = 'ul';
        htmlParts.push('<ul>');
      }
      const liText = unorderedMatch
        ? unorderedMatch[1].trim()
        : dashBulletMatch
          ? `<strong>${escapeHtml(dashBulletMatch[1].trim())}</strong>: ${escapeHtml(dashBulletMatch[2].trim())}`
          : keyValueMatch
            ? `<strong>${escapeHtml(keyValueMatch[1].trim())}</strong>: ${escapeHtml(keyValueMatch[2].trim())}`
            : escapeHtml(line);
      htmlParts.push(`<li>${liText}</li>`);
      return;
    }

    closeList();
    htmlParts.push(`<p>${escapeHtml(line)}</p>`);
  });

  closeList();
  return htmlParts.join('\n');
}

type InsightBlock =
  | { type: 'heading'; text: string }
  | { type: 'paragraph'; text: string }
  | { type: 'ul'; items: string[] }
  | { type: 'ol'; items: string[] };

interface InsightSection {
  heading: string | null;
  blocks: InsightBlock[];
}

function renderInsightListItem(item: string) {
  const keyValueMatch = item.match(/^([^:]{2,120}):\s*(.+)$/);
  if (!keyValueMatch) return <span>{item}</span>;
  return (
    <span>
      <span className="font-semibold text-gray-800 dark:text-gray-100">
        {keyValueMatch[1].trim()}:
      </span>
      <span className="text-gray-700 dark:text-gray-300">
        {' '}
        {keyValueMatch[2].trim()}
      </span>
    </span>
  );
}

function parseInsightBlocks(raw: string): InsightBlock[] {
  const trimmed = raw.trim();
  if (!trimmed) return [];

  const knownHeadings = new Set([
    'main themes identified',
    'service insights',
    'key operational findings',
    'actionable recommendations',
  ]);

  let normalizedText = trimmed
    .replace(/<\s*br\s*\/?>/gi, '\n')
    .replace(/<\s*\/\s*p\s*>/gi, '\n')
    .replace(/<\s*\/\s*h[1-6]\s*>/gi, '\n')
    .replace(/<[^>]+>/g, '')
    .replace(/\r\n/g, '\n');

  // Ensure section headings become standalone lines even when model returns compact text.
  [
    'Main Themes Identified',
    'Service Insights',
    'Key Operational Findings',
    'Actionable Recommendations',
  ].forEach((heading) => {
    const escaped = heading.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    normalizedText = normalizedText.replace(
      new RegExp(`\\s*${escaped}\\s*`, 'gi'),
      `\n${heading}\n`,
    );
  });

  normalizedText = normalizedText
    .replace(/\n{3,}/g, '\n\n')
    .trim();

  const lines = normalizedText
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean);

  const blocks: InsightBlock[] = [];
  let currentSection = '';
  let sectionLineCount = 0;

  const pushListItem = (listType: 'ul' | 'ol', item: string) => {
    const last = blocks[blocks.length - 1];
    if (last?.type === listType) {
      last.items.push(item);
      return;
    }
    blocks.push({ type: listType, items: [item] });
  };

  lines.forEach((line) => {
    const normalized = line.toLowerCase().replace(/:$/, '');
    if (knownHeadings.has(normalized)) {
      currentSection = normalized;
      sectionLineCount = 0;
      blocks.push({ type: 'heading', text: line.replace(/:$/, '') });
      return;
    }

    sectionLineCount += 1;
    const unorderedMatch = line.match(/^(?:[-*•])\s+(.+)$/);
    const orderedMatch = line.match(/^\d+\.\s+(.+)$/);
    const dashBulletMatch = line.match(/^([A-Za-z][A-Za-z0-9\s/&-]{2,80})\s-\s(.+)$/);
    const keyValueMatch = line.match(/^([A-Za-z][A-Za-z0-9\s/&-]{2,80}):\s+(.+)$/);
    const containsMetric = /\d+(\.\d+)?%/.test(line) || /\(\d+\s+messages?\)/i.test(line);

    if (orderedMatch) {
      pushListItem('ol', orderedMatch[1].trim());
      return;
    }
    if (unorderedMatch) {
      pushListItem('ul', unorderedMatch[1].trim());
      return;
    }
    if (dashBulletMatch) {
      pushListItem('ul', `${dashBulletMatch[1].trim()}: ${dashBulletMatch[2].trim()}`);
      return;
    }
    if (keyValueMatch) {
      pushListItem('ul', `${keyValueMatch[1].trim()}: ${keyValueMatch[2].trim()}`);
      return;
    }

    // Force list-style formatting for sections that should read as bullets.
    if (
      currentSection === 'key operational findings' ||
      currentSection === 'actionable recommendations' ||
      (currentSection === 'main themes identified' && sectionLineCount > 1 && containsMetric)
    ) {
      pushListItem('ul', line);
      return;
    }

    blocks.push({ type: 'paragraph', text: line });
  });

  return blocks;
}

function groupInsightBlocksBySection(blocks: InsightBlock[]): InsightSection[] {
  if (!blocks.length) return [];
  const sections: InsightSection[] = [];
  let currentSection: InsightSection = { heading: null, blocks: [] };

  blocks.forEach((block) => {
    if (block.type === 'heading') {
      if (currentSection.heading || currentSection.blocks.length > 0) {
        sections.push(currentSection);
      }
      currentSection = { heading: block.text, blocks: [] };
      return;
    }
    currentSection.blocks.push(block);
  });

  if (currentSection.heading || currentSection.blocks.length > 0) {
    sections.push(currentSection);
  }
  return sections;
}

// ─── Sub-components ───────────────────────────────────────────────────────────

function MetaBadge({
  label,
  value,
  accent,
}: {
  label: string;
  value: string | number;
  accent?: boolean;
}) {
  return (
    <div className="flex flex-col items-center px-4 py-3 rounded-lg bg-gray-50 dark:bg-gray-700/50 min-w-[80px]">
      <p
        className={`text-xl font-bold ${accent ? 'text-green-600' : 'text-gray-900 dark:text-white'}`}
      >
        {value}
      </p>
      <p className="text-xs text-gray-500 dark:text-gray-400 text-center">
        {label}
      </p>
    </div>
  );
}

function MessageChip({ msg }: { msg: string | SampleMessage }) {
  const message = normalizeSampleMessage(msg);
  if (!message.message) return null;
  return (
    <div className="rounded-2xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 p-3 shadow-sm">
      <div className="flex items-start gap-2">
        <div className="flex-1 min-w-0 rounded-xl border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-900/30 p-3">
        <p className="text-sm text-gray-800 dark:text-gray-200 leading-relaxed break-words">
          {message.message}
        </p>
        {message.translated_message && (
          <p className="text-sm text-green-700 dark:text-green-300 mt-3 pt-3 border-t border-gray-200 dark:border-gray-700 break-words">
            {message.translated_message}
          </p>
        )}
        </div>
      </div>
      {(message.booking_code || message.city || message.country) && (
        <div className="mt-3 flex items-center gap-2 flex-wrap">
          {message.booking_code && (
            <a
              href={`https://phoenix.example.com/bookings/${encodeURIComponent(message.booking_code)}`}
              target="_blank"
              rel="noreferrer"
              className="text-sm px-3 py-1 rounded-full border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 text-gray-700 dark:text-gray-200 font-semibold hover:underline"
            >
              {message.booking_code}
            </a>
          )}
          {(message.city || message.country) && (
            <span className="text-xs px-2.5 py-1 rounded-full bg-gray-100 dark:bg-gray-700 text-gray-700 dark:text-gray-200">
              {[message.city, message.country].filter(Boolean).join(', ')}
            </span>
          )}
        </div>
      )}
    </div>
  );
}

// ─── Main Component ───────────────────────────────────────────────────────────

interface SharedLocationState {
  fromShared?: boolean;
  shareToken?: string;
  prefetchedAnalysis?: BackendAnalysis & { shared_info?: Record<string, unknown> };
  sharedInfo?: Record<string, unknown>;
}

export default function QualiSightResultsPage() {
  const { analysisId } = useParams<{ analysisId: string }>();
  const navigate = useNavigate();
  const location = useLocation();
  const baseUrl = getBaseUrl();
  const qualisightPath = getQualiSightApiPath(baseUrl);
  const locationState = location.state as SharedLocationState | undefined;

  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [clusterResults, setClusterResults] = useState<ClusterResults | null>(
    null,
  );
  const [topicResults, setTopicResults] = useState<TopicResults | null>(null);
  const [selectedClusterIndex, setSelectedClusterIndex] = useState(0);
  const [selectedTopicIndex, setSelectedTopicIndex] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);

  // Share state
  const [shareUrl, setShareUrl] = useState<string | null>(null);
  const [shareCopied, setShareCopied] = useState(false);
  const [sharing, setSharing] = useState(false);
  const [shareError, setShareError] = useState<string | null>(null);

  // Save dialog state
  const [saveOpen, setSaveOpen] = useState(false);
  const [saveName, setSaveName] = useState('');
  const [saveDescription, setSaveDescription] = useState('');
  const [saveTags, setSaveTags] = useState<string[]>([]);
  const [saveTagInput, setSaveTagInput] = useState('');
  const [saveIsFavorite, setSaveIsFavorite] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saveSuccess, setSaveSuccess] = useState(false);

  // Sample messages translation (clustering + thematic)
  const [sampleMessagesTranslatedOverrides, setSampleMessagesTranslatedOverrides] =
    useState<Record<string, string>>({});
  const [sampleMessagesTranslating, setSampleMessagesTranslating] =
    useState(false);

  const handleTranslateSampleMessages = useCallback(
    async (messages: (string | SampleMessage)[], prefix: string) => {
      const normalized = messages.map((m) => normalizeSampleMessage(m));
      const untranslated: { index: number; text: string }[] = [];
      normalized.forEach((m, i) => {
        const key = `${prefix}-${i}`;
        const hasTranslation =
          m.translated_message || sampleMessagesTranslatedOverrides[key];
        if (m.message && !hasTranslation) {
          untranslated.push({ index: i, text: m.message });
        }
      });
      if (untranslated.length === 0) return;
      setSampleMessagesTranslating(true);
      try {
        const res = await fetch(`${qualisightPath}/translate-messages-batch`, {
          method: 'POST',
          credentials: 'include',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            messages: untranslated.map((u) => u.text),
          }),
        });
        if (!res.ok) throw new Error('Translation failed');
        const data = (await res.json()) as { translated_messages?: string[] };
        const translated = data.translated_messages || [];
        setSampleMessagesTranslatedOverrides((prev) => {
          const next = { ...prev };
          untranslated.forEach((u, j) => {
            next[`${prefix}-${u.index}`] = translated[j] ?? u.text;
          });
          return next;
        });
      } finally {
        setSampleMessagesTranslating(false);
      }
    },
    [qualisightPath, sampleMessagesTranslatedOverrides],
  );

  const load = useCallback(async () => {
    if (!analysisId) return;
    setLoading(true);
    setError(null);
    setClusterResults(null);
    setTopicResults(null);
    setSelectedClusterIndex(0);
    setSelectedTopicIndex(0);
    try {
      let analysisData: BackendAnalysis;

      if (locationState?.prefetchedAnalysis) {
        analysisData = locationState.prefetchedAnalysis;
      } else {
        const analysisRes = await fetch(`${qualisightPath}/analyses/${analysisId}`, {
          credentials: 'include',
        });
        if (!analysisRes.ok) throw new Error('Analysis not found');
        analysisData = await analysisRes.json();
      }
      const normalizedAnalysis = toUiAnalysis(analysisData);
      const results = analysisData.results as Record<string, unknown>;
      const nestedInsights = (results?.insights ??
        null) as
        | { overall_insights?: unknown; key_insights?: unknown; summary_insights?: unknown }
        | null;
      const rawInsights =
        (nestedInsights?.key_insights as unknown) ??
        (nestedInsights?.overall_insights as unknown) ??
        (nestedInsights?.summary_insights as unknown) ??
        (results?.key_insights as unknown) ??
        (results?.summary_insights as unknown) ??
        null;
      const keyInsights = Array.isArray(rawInsights)
        ? rawInsights
            .filter((item): item is string => typeof item === 'string')
            .map((item) => item.trim())
            .filter(Boolean)
        : typeof rawInsights === 'string'
          ? rawInsights
          : null;
      setAnalysis({ ...normalizedAnalysis, key_insights: keyInsights });

      const clustering = results?.clustering as { clusters?: ClusterInfo[] } | undefined;
      const themeFrequency = results?.theme_frequency as { top_themes?: TopicInfo[] } | undefined;

      if (
        normalizedAnalysis.status === 'COMPLETED' &&
        normalizedAnalysis.analysis_method === 'CLUSTERING'
      ) {
        if (locationState?.prefetchedAnalysis && clustering?.clusters) {
          const clusters = clustering.clusters.map((cluster) => ({
            ...cluster,
            sample_messages:
              cluster.sample_messages ??
              (cluster as ClusterInfo & { representative_messages?: (string | SampleMessage)[] })
                .representative_messages ??
              [],
          }));
          const sortedClusters = [...clusters].sort(
            (a, b) => (b.size ?? 0) - (a.size ?? 0),
          );
          setClusterResults({
            analysis_id: analysisId,
            total_messages: analysisData.filtered_records_count ?? 0,
            total_clusters: sortedClusters.length,
            clusters: sortedClusters,
          });
          setSelectedClusterIndex(0);
        } else {
          const clustersRes = await fetch(
            `${qualisightPath}/analyses/${analysisId}/clusters`,
            { credentials: 'include' },
          );
          if (clustersRes.ok) {
            const payload = await clustersRes.json();
            const clusters = ((payload.clusters as ClusterInfo[]) ?? []).map(
              (cluster) => ({
                ...cluster,
                sample_messages:
                  cluster.sample_messages ??
                  (
                    cluster as ClusterInfo & {
                      representative_messages?: (string | SampleMessage)[];
                    }
                  ).representative_messages ??
                  [],
              }),
            );
            const sortedClusters = [...clusters].sort(
              (a, b) => (b.size ?? 0) - (a.size ?? 0),
            );
            setClusterResults({
              ...payload,
              clusters: sortedClusters,
            });
            setSelectedClusterIndex(0);
          }
        }
      } else if (
        normalizedAnalysis.status === 'COMPLETED' &&
        normalizedAnalysis.analysis_method === 'THEMATIC'
      ) {
        if (locationState?.prefetchedAnalysis && themeFrequency?.top_themes) {
          const rawThemes = themeFrequency.top_themes as Array<{ theme?: string; title?: string; count?: number; summary?: string; sample_messages?: unknown[] }>;
          const topics = rawThemes.map((t, i) => ({
            topic_id: i + 1,
            title: t.title ?? t.theme ?? `Topic ${i + 1}`,
            summary: (t as TopicInfo).summary ?? '',
            message_count_estimate: (t as TopicInfo).message_count_estimate ?? t.count ?? 0,
            sample_messages: (t as TopicInfo).sample_messages ?? t.sample_messages ?? [],
          }));
          setTopicResults({
            analysis_id: analysisId,
            total_messages: analysisData.filtered_records_count ?? 0,
            total_topics: topics.length,
            topics,
          });
          setSelectedTopicIndex(0);
        } else {
          const topicsRes = await fetch(
            `${qualisightPath}/analyses/${analysisId}/topics`,
            { credentials: 'include' },
          );
          if (topicsRes.ok) {
            setTopicResults(await topicsRes.json());
            setSelectedTopicIndex(0);
          }
        }
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, [analysisId, qualisightPath, locationState?.prefetchedAnalysis]);

  useEffect(() => {
    load();
  }, [load]);

  const handleExport = async () => {
    if (!analysisId) return;
    setExporting(true);
    try {
      const res = await fetch(`${qualisightPath}/analyses/${analysisId}/export`, {
        credentials: 'include',
      });
      if (!res.ok) throw new Error('Export failed');
      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `analysis_${analysisId}.csv`;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch {
      alert('Failed to export. Please try again.');
    } finally {
      setExporting(false);
    }
  };

  const handleShare = async () => {
    if (!analysisId || !analysis?.is_owner) return;
    setSharing(true);
    setShareError(null);
    try {
      const res = await fetch(`${qualisightPath}/share-analysis`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ analysis_id: analysisId }),
      });
      if (!res.ok) throw new Error('Failed to create share link');
      const data = await res.json();
      const url = data.share_url ?? `${window.location.origin}${QUALISIGHT_PATH}/shared/${data.share_token}`;
      setShareUrl(url);
    } catch (e) {
      setShareError((e as Error).message);
    } finally {
      setSharing(false);
    }
  };

  const handleCopyShareUrl = async () => {
    if (!shareUrl) return;
    try {
      await navigator.clipboard.writeText(shareUrl);
      setShareCopied(true);
      setTimeout(() => setShareCopied(false), 2000);
    } catch {
      setShareError('Failed to copy to clipboard');
    }
  };

  const openSaveDialog = () => {
    setSaveName(analysis?.name ?? '');
    setSaveDescription(analysis?.description ?? '');
    setSaveTags([]);
    setSaveTagInput('');
    setSaveIsFavorite(false);
    setSaveError(null);
    setSaveSuccess(false);
    setSaveOpen(true);
  };

  const handleSave = async () => {
    if (!analysisId || !saveName.trim()) return;
    setSaving(true);
    setSaveError(null);
    try {
      const res = await fetch(`${qualisightPath}/analyses/${analysisId}/save`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({
          name: saveName.trim(),
          description: saveDescription.trim() || null,
          tags: saveTags,
          is_favorite: saveIsFavorite,
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error((err as { detail?: string }).detail || 'Failed to save');
      }
      setSaveSuccess(true);
      setAnalysis((prev) => prev ? { ...prev, name: saveName.trim(), description: saveDescription.trim() || null } : prev);
      setTimeout(() => setSaveOpen(false), 1200);
    } catch (e) {
      setSaveError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const handleAddTag = () => {
    const tag = saveTagInput.trim();
    if (tag && !saveTags.includes(tag)) {
      setSaveTags((prev) => [...prev, tag]);
    }
    setSaveTagInput('');
  };

  // ── Render ─────────────────────────────────────────────────────────────────

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-900 flex items-center justify-center">
        <div className="flex flex-col items-center gap-3">
          <ArrowPathIcon className="w-8 h-8 text-green-500 animate-spin" />
          <p className="text-sm text-gray-500 dark:text-gray-400">
            Loading results…
          </p>
        </div>
      </div>
    );
  }

  if (error || !analysis) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-900 flex items-center justify-center">
        <div className="flex flex-col items-center gap-3 text-center max-w-sm">
          <ExclamationCircleIcon className="w-10 h-10 text-red-400" />
          <p className="text-base font-semibold text-gray-800 dark:text-gray-200">
            Could not load results
          </p>
          <p className="text-sm text-gray-500 dark:text-gray-400">
            {error ?? 'Unknown error'}
          </p>
          <button
            onClick={() =>
              navigate(`${QUALISIGHT_PATH}/my-analyses`, { replace: false })
            }
            className="mt-2 text-sm text-green-600 hover:underline"
          >
            ← Back to My Analyses
          </button>
        </div>
      </div>
    );
  }

  const methodLabel =
    analysis.analysis_method === 'CLUSTERING' ? 'Clustering' : 'Thematic';
  const methodColor =
    analysis.analysis_method === 'CLUSTERING'
      ? 'bg-blue-100 dark:bg-blue-900/30 text-blue-700 dark:text-blue-300'
      : 'bg-purple-100 dark:bg-purple-900/30 text-purple-700 dark:text-purple-300';

  const resultCount =
    analysis.analysis_method === 'CLUSTERING'
      ? analysis.total_clusters
      : analysis.total_topics;
  const selectedCluster =
    clusterResults?.clusters?.[selectedClusterIndex] ?? null;
  const selectedTopic = topicResults?.topics?.[selectedTopicIndex] ?? null;
  // Use sum of cluster sizes for percentages so they add up to 100%.
  // (cluster sizes exclude noise; total_messages may include noise)
  const clusterTotalMessages =
    clusterResults?.clusters.reduce((sum, c) => sum + (c.size ?? 0), 0) ??
    clusterResults?.total_messages ??
    0;
  const largestClusterSize =
    clusterResults?.clusters.reduce((max, c) => Math.max(max, c.size ?? 0), 0) ??
    0;
  // Use sum of topic counts for percentages so they add up to 100%.
  // (topic counts may not equal total_messages when LLM estimates or theme_frequency token counts are used)
  const topicTotalMessages =
    topicResults?.topics.reduce((sum, t) => sum + (t.message_count_estimate ?? 0), 0) ??
    topicResults?.total_messages ??
    0;
  const largestTopicSize =
    topicResults?.topics.reduce(
      (max, t) => Math.max(max, t.message_count_estimate ?? 0),
      0,
    ) ?? 0;
  const richInsights =
    typeof analysis.key_insights === 'string'
      ? analysis.key_insights.trim()
      : '';
  const formattedRichInsights = richInsights
    ? formatRichInsightsMarkup(richInsights)
    : '';
  const richInsightBlocks = richInsights
    ? parseInsightBlocks(formattedRichInsights || richInsights)
    : [];
  const richInsightSections = groupInsightBlocksBySection(richInsightBlocks);
  const listedInsights =
    Array.isArray(analysis.key_insights) && analysis.key_insights.length > 0
      ? analysis.key_insights
      : [];
  const fallbackInsights: string[] = [];
  if (analysis.status === 'COMPLETED') {
    if (analysis.total_messages) {
      fallbackInsights.push(
        `Processed ${analysis.total_messages.toLocaleString()} feedback messages.`,
      );
    }
    if (analysis.analysis_method === 'CLUSTERING' && clusterResults) {
      const top = clusterResults.clusters?.[0];
      fallbackInsights.push(
        `Identified ${clusterResults.total_clusters.toLocaleString()} clusters from the dataset.`,
      );
      if (top) {
        const pct =
          clusterTotalMessages > 0
            ? Math.round(((top.size ?? 0) / clusterTotalMessages) * 100)
            : 0;
        fallbackInsights.push(
          `Largest cluster is "${top.label}" with ${(top.size ?? 0).toLocaleString()} messages (${pct}%).`,
        );
      }
    }
    if (analysis.analysis_method === 'THEMATIC' && topicResults) {
      const topTopic = topicResults.topics?.[0];
      fallbackInsights.push(
        `Identified ${topicResults.total_topics.toLocaleString()} major topics.`,
      );
      if (topTopic) {
        const pct =
          topicTotalMessages > 0
            ? Math.round(
                ((topTopic.message_count_estimate ?? 0) / topicTotalMessages) *
                  100,
              )
            : 0;
        fallbackInsights.push(
          `Top topic "${topTopic.title}" has ${(topTopic.message_count_estimate ?? 0).toLocaleString()} messages (${pct}%).`,
        );
      }
    }
  }
  const shouldShowInsights =
    analysis.status === 'COMPLETED' &&
    (Boolean(richInsights) || listedInsights.length > 0 || fallbackInsights.length > 0);
  const clusterBarColors = [
    '#0ea5a4', // teal
    '#22c55e', // green
    '#f59e0b', // amber
    '#8b5cf6', // violet
    '#ef4444', // red
    '#06b6d4', // cyan
    '#84cc16', // lime
    '#f97316', // orange
    '#ec4899', // pink
    '#6366f1', // indigo
  ];
  const visibleClusterSampleMessages = (selectedCluster?.sample_messages ?? []).slice(0, 20);
  const visibleTopicSampleMessages = (selectedTopic?.sample_messages ?? []).slice(0, 20);

  return (
    <div className="min-h-screen w-full bg-gray-50 dark:bg-gray-900 overflow-y-auto">
      <div className="w-full px-6 py-8">
        {/* ── QualiSight header with My Analyses */}
        <QualiSightHeader />

        {/* ── Analysis details */}
        <div className="flex items-start justify-between mb-6">
          <div className="flex items-start gap-3">
            <div>
              <div className="flex items-center gap-2 flex-wrap mb-1">
                <h1 className="text-xl font-bold text-gray-900 dark:text-white">
                  {analysis.name}
                </h1>
                <span
                  className={`px-2.5 py-0.5 rounded-full text-xs font-semibold ${methodColor}`}
                >
                  {methodLabel}
                </span>
                {analysis.status === 'COMPLETED' && (
                  <span className="flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-green-100 dark:bg-green-900/30 text-green-700 dark:text-green-300">
                    <CheckCircleIcon className="w-3.5 h-3.5" />
                    Completed
                  </span>
                )}
              </div>
              {analysis.description && (
                <p className="text-sm text-gray-500 dark:text-gray-400">
                  {analysis.description}
                </p>
              )}
              <p className="text-xs text-gray-400 mt-1">
                {formatDate(analysis.created_at)}
                {analysis.processing_time
                  ? ` · Processed in ${formatDuration(analysis.processing_time)}`
                  : ''}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 flex-shrink-0">
            <button
              onClick={openSaveDialog}
              disabled={analysis.status !== 'COMPLETED'}
              className="flex items-center gap-1.5 px-3 py-2 border border-green-500 text-green-600 dark:text-green-400 rounded-lg text-sm font-medium hover:bg-green-50 dark:hover:bg-green-900/20 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
            >
              <BookmarkIcon className="w-4 h-4" />
              Save
            </button>
            <button
              onClick={handleExport}
              disabled={exporting || analysis.status !== 'COMPLETED'}
              className="flex items-center gap-1.5 px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg text-sm text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
            >
              {exporting ? (
                <ArrowPathIcon className="w-4 h-4 animate-spin" />
              ) : (
                <ArrowDownTrayIcon className="w-4 h-4" />
              )}
              Export CSV
            </button>
            {analysis.is_owner && (
              shareUrl ? (
                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    readOnly
                    value={shareUrl}
                    className="flex-1 min-w-0 px-3 py-2 text-sm rounded-lg border border-gray-300 dark:border-gray-600 bg-gray-50 dark:bg-gray-800 text-gray-700 dark:text-gray-300"
                  />
                  <button
                    type="button"
                    onClick={handleCopyShareUrl}
                    className="flex items-center gap-1.5 px-3 py-2 border border-green-500 text-green-600 dark:text-green-400 rounded-lg text-sm font-medium hover:bg-green-50 dark:hover:bg-green-900/20 transition-colors"
                  >
                    {shareCopied ? (
                      <CheckCircleIcon className="w-4 h-4" />
                    ) : (
                      <ClipboardDocumentIcon className="w-4 h-4" />
                    )}
                    {shareCopied ? 'Copied!' : 'Copy'}
                  </button>
                  <button
                    type="button"
                    onClick={() => setShareUrl(null)}
                    className="p-2 text-gray-400 hover:text-gray-600 dark:hover:text-gray-200"
                  >
                    <XMarkIcon className="w-4 h-4" />
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={handleShare}
                  disabled={sharing || analysis.status !== 'COMPLETED'}
                  className="flex items-center gap-1.5 px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg text-sm text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
                >
                  {sharing ? (
                    <ArrowPathIcon className="w-4 h-4 animate-spin" />
                  ) : (
                    <ShareIcon className="w-4 h-4" />
                  )}
                  Share
                </button>
              )
            )}
          </div>
        </div>
        {shareError && (
          <p className="text-sm text-amber-600 dark:text-amber-400 mb-2">
            {shareError}
          </p>
        )}

        {/* ── Summary stats */}
        <div className="flex flex-wrap gap-3 mb-6">
          <MetaBadge
            label="Total Messages"
            value={(analysis.total_messages ?? 0).toLocaleString()}
          />
          <MetaBadge
            label={
              analysis.analysis_method === 'CLUSTERING' ? 'Clusters' : 'Topics'
            }
            value={resultCount ?? 0}
            accent
          />
          {analysis.processing_time && (
            <MetaBadge
              label="Processing Time"
              value={formatDuration(analysis.processing_time)}
            />
          )}
        </div>

        {/* ── Key insights */}
        {shouldShowInsights && (
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-200 dark:border-gray-700 p-5 mb-6">
            <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100 mb-3">
              Key Insights
            </h2>
            {richInsights ? (
              <div className="text-sm leading-relaxed text-gray-700 dark:text-gray-300 space-y-2">
                {richInsightSections.map((section, sectionIdx) => (
                  <div
                    key={`insight-section-${sectionIdx}`}
                    className={sectionIdx > 0 ? 'border-t border-gray-200 dark:border-gray-700 pt-4 mt-4' : ''}
                  >
                    {section.heading && (
                      <h3 className="text-sm font-semibold text-gray-900 dark:text-gray-100 mb-2">
                        {section.heading}
                      </h3>
                    )}
                    <div className="space-y-2">
                      {section.blocks.map((block, blockIdx) => {
                        if (block.type === 'paragraph') {
                          return (
                            <p key={`insight-paragraph-${sectionIdx}-${blockIdx}`}>
                              {block.text}
                            </p>
                          );
                        }
                        if (block.type === 'ol') {
                          return (
                            <ol
                              key={`insight-ol-${sectionIdx}-${blockIdx}`}
                              className="list-decimal pl-10 space-y-1.5"
                            >
                              {block.items.map((item, itemIdx) => (
                                <li key={`insight-ol-${sectionIdx}-${blockIdx}-${itemIdx}`}>
                                  {renderInsightListItem(item)}
                                </li>
                              ))}
                            </ol>
                          );
                        }
                        if (block.type === 'ul') {
                          return (
                            <ul
                              key={`insight-ul-${sectionIdx}-${blockIdx}`}
                              className="list-disc pl-10 space-y-1.5"
                            >
                              {block.items.map((item, itemIdx) => (
                                <li key={`insight-ul-${sectionIdx}-${blockIdx}-${itemIdx}`}>
                                  {renderInsightListItem(item)}
                                </li>
                              ))}
                            </ul>
                          );
                        }
                        return (
                          <p key={`insight-block-${sectionIdx}-${blockIdx}`}>
                            {block.text}
                          </p>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="space-y-2">
                {(listedInsights.length > 0 ? listedInsights : fallbackInsights).map(
                  (item, idx) => (
                    <div
                      key={`${idx}-${item.slice(0, 24)}`}
                      className="flex items-start gap-2 text-sm text-gray-700 dark:text-gray-300"
                    >
                      <CheckCircleIcon className="w-4 h-4 text-green-500 mt-0.5 flex-shrink-0" />
                      <p>{item}</p>
                    </div>
                  ),
                )}
              </div>
            )}
          </div>
        )}

        {/* ── Results: Clustering */}
        {analysis.analysis_method === 'CLUSTERING' && clusterResults && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-200 dark:border-gray-700 p-4">
              <div className="flex items-start justify-between gap-3 mb-4">
                <div>
                  <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100 mb-1">
                    Cluster Distribution
                  </h2>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Click on a cluster to explore sample messages and details
                  </p>
                </div>
                <a
                  href={`${QUALISIGHT_PATH}/results/${analysis.analysis_id}/visualization`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex items-center gap-1.5 px-3 py-2 rounded-lg border border-green-300 dark:border-green-600 bg-green-50 dark:bg-green-900/30 text-green-700 dark:text-green-300 text-sm font-medium hover:bg-green-100 dark:hover:bg-green-900/50 transition-colors flex-shrink-0"
                >
                  <ArrowTopRightOnSquareIcon className="w-4 h-4" />
                  Launch Interactive Clusters
                </a>
              </div>
              <div className="space-y-2">
                {clusterResults.clusters.map((cluster, index) => {
                  const percentage =
                    clusterTotalMessages > 0
                      ? Math.round(((cluster.size ?? 0) / clusterTotalMessages) * 100)
                      : 0;
                  const barPercentage =
                    largestClusterSize > 0
                      ? Math.round(((cluster.size ?? 0) / largestClusterSize) * 100)
                      : 0;
                  const selected = selectedClusterIndex === index;
                  const barColor = clusterBarColors[index % clusterBarColors.length];
                  return (
                    <button
                      key={`${cluster.cluster_id}-${index}`}
                      type="button"
                      onClick={() => setSelectedClusterIndex(index)}
                      className={`w-full text-left rounded-xl border p-3 transition-all ${
                        selected
                          ? 'border-blue-400 bg-blue-50 dark:bg-blue-900/20 shadow-sm'
                          : 'border-gray-200 dark:border-gray-700 hover:border-gray-300 dark:hover:border-gray-600 hover:bg-gray-50/60 dark:hover:bg-gray-700/20'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-3">
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-2">
                            <span className="text-[11px] font-semibold px-1.5 py-0.5 rounded bg-gray-100 dark:bg-gray-700 text-gray-600 dark:text-gray-300">
                              {index + 1}
                            </span>
                            <p className="text-sm font-semibold text-gray-900 dark:text-gray-100 truncate">
                              {cluster.label || `Cluster ${cluster.cluster_id}`}
                            </p>
                          </div>
                          <p className="text-[11px] text-gray-400 mt-0.5">
                            {(cluster.size ?? 0).toLocaleString()} messages
                          </p>
                          {cluster.description && (
                            <p className="text-xs text-gray-500 dark:text-gray-400 truncate mt-1">
                              {cluster.description}
                            </p>
                          )}
                          <div className="h-2 rounded-full bg-gray-200 dark:bg-gray-700 mt-2 overflow-hidden">
                            <div
                              className="h-full transition-all duration-500"
                              style={{
                                width:
                                  cluster.size && barPercentage > 0
                                    ? `${Math.max(barPercentage, 4)}%`
                                    : '0%',
                                backgroundColor: barColor,
                              }}
                            />
                          </div>
                        </div>
                        <div className="flex items-center gap-2 flex-shrink-0">
                          <span className="text-sm font-bold text-gray-700 dark:text-gray-200">
                            {percentage}%
                          </span>
                        </div>
                        <ChevronRightIcon className="w-4 h-4 text-gray-400 flex-shrink-0" />
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-200 dark:border-gray-700 p-4">
              <div className="flex items-center justify-between gap-3 mb-1">
                <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100">
                  Sample Messages
                </h2>
                {selectedCluster && visibleClusterSampleMessages.length > 0 && (
                  <button
                    type="button"
                    onClick={() =>
                      handleTranslateSampleMessages(
                        visibleClusterSampleMessages,
                        `cluster-${selectedClusterIndex}`,
                      )
                    }
                    disabled={sampleMessagesTranslating}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-blue-300 dark:border-blue-600 bg-blue-50 dark:bg-blue-900/40 text-blue-700 dark:text-blue-200 text-sm font-medium hover:bg-blue-100 dark:hover:bg-blue-900/60 disabled:opacity-50 transition-colors"
                  >
                    {sampleMessagesTranslating ? (
                      <ArrowPathIcon className="w-4 h-4 animate-spin" />
                    ) : (
                      <LanguageIcon className="w-4 h-4" />
                    )}
                    {sampleMessagesTranslating ? 'Translating...' : 'Translate'}
                  </button>
                )}
              </div>
              {selectedCluster?.label && (
                <p className="text-xs text-gray-500 dark:text-gray-400 mb-3">
                  {selectedCluster.label}
                </p>
              )}
              {selectedCluster ? (
                <>
                  <div className="flex gap-3 mb-4">
                    <div className="rounded-lg bg-gray-50 dark:bg-gray-700/40 px-3 py-2">
                      <p className="text-lg font-bold text-blue-600 dark:text-blue-400">
                        {(selectedCluster.size ?? 0).toLocaleString()}
                      </p>
                      <p className="text-[11px] text-gray-500 dark:text-gray-400">
                        Messages
                      </p>
                    </div>
                    <div className="rounded-lg bg-gray-50 dark:bg-gray-700/40 px-3 py-2">
                      <p className="text-lg font-bold text-blue-600 dark:text-blue-400">
                        {clusterTotalMessages > 0
                          ? Math.round(
                              ((selectedCluster.size ?? 0) / clusterTotalMessages) *
                                100,
                            )
                          : 0}
                        %
                      </p>
                      <p className="text-[11px] text-gray-500 dark:text-gray-400">
                        Of Total
                      </p>
                    </div>
                  </div>
                  {(selectedCluster.insight || selectedCluster.description) && (
                    <div className="rounded-lg border border-blue-100 dark:border-blue-900/40 bg-blue-50/60 dark:bg-blue-900/20 px-3 py-2 mb-3">
                      <p className="text-[11px] font-semibold text-blue-700 dark:text-blue-300 uppercase tracking-wide mb-1">
                        Cluster Insight
                      </p>
                      <p className="text-xs text-blue-800 dark:text-blue-200 leading-relaxed">
                        {selectedCluster.insight || selectedCluster.description}
                      </p>
                    </div>
                  )}
                  <div className="mb-2">
                    <p className="text-xs font-medium text-gray-500 dark:text-gray-400">
                      Sample Messages
                    </p>
                  </div>
                  <div className="space-y-2 max-h-[36rem] overflow-y-auto pr-1">
                    {visibleClusterSampleMessages.map((msg, i) => {
                      const m = normalizeSampleMessage(msg);
                      const key = `cluster-${selectedClusterIndex}-${i}`;
                      const translatedOverride =
                        sampleMessagesTranslatedOverrides[key];
                      const augmented = {
                        ...m,
                        translated_message:
                          translatedOverride ?? m.translated_message ?? null,
                      };
                      return <MessageChip key={i} msg={augmented} />;
                    })}
                  </div>
                </>
              ) : (
                <p className="text-sm text-gray-500 dark:text-gray-400">
                  No cluster selected.
                </p>
              )}
            </div>
          </div>
        )}

        {/* ── Results: Thematic (layout aligned with Clustering) */}
        {analysis.analysis_method === 'THEMATIC' && topicResults && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-200 dark:border-gray-700 p-4">
              <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100 mb-1">
                Topic Distribution
              </h2>
              <p className="text-xs text-gray-500 dark:text-gray-400 mb-4">
                Click on a topic to explore sample messages and details
              </p>
              <div className="space-y-2">
                {topicResults.topics.map((topic, index) => {
                  const count = topic.message_count_estimate ?? 0;
                  const percentage =
                    topicTotalMessages > 0
                      ? Math.round((count / topicTotalMessages) * 100)
                      : 0;
                  const barPercentage =
                    largestTopicSize > 0
                      ? Math.round((count / largestTopicSize) * 100)
                      : 0;
                  const selected = selectedTopicIndex === index;
                  const barColor = clusterBarColors[index % clusterBarColors.length];
                  return (
                    <button
                      key={`${topic.topic_id}-${index}`}
                      type="button"
                      onClick={() => setSelectedTopicIndex(index)}
                      className={`w-full text-left rounded-xl border p-3 transition-all ${
                        selected
                          ? 'border-blue-400 bg-blue-50 dark:bg-blue-900/20 shadow-sm'
                          : 'border-gray-200 dark:border-gray-700 hover:border-gray-300 dark:hover:border-gray-600 hover:bg-gray-50/60 dark:hover:bg-gray-700/20'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-3">
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-2">
                            <span className="text-[11px] font-semibold px-1.5 py-0.5 rounded bg-gray-100 dark:bg-gray-700 text-gray-600 dark:text-gray-300">
                              {index + 1}
                            </span>
                            <p className="text-sm font-semibold text-gray-900 dark:text-gray-100 truncate">
                              {topic.title}
                            </p>
                          </div>
                          <p className="text-[11px] text-gray-400 mt-0.5">
                            {count.toLocaleString()} messages
                          </p>
                          {topic.summary && (
                            <p className="text-xs text-gray-500 dark:text-gray-400 truncate mt-1">
                              {topic.summary}
                            </p>
                          )}
                          <div className="h-2 rounded-full bg-gray-200 dark:bg-gray-700 mt-2 overflow-hidden">
                            <div
                              className="h-full transition-all duration-500"
                              style={{
                                width:
                                  count > 0 && barPercentage > 0
                                    ? `${Math.max(barPercentage, 4)}%`
                                    : '0%',
                                backgroundColor: barColor,
                              }}
                            />
                          </div>
                        </div>
                        <div className="flex items-center gap-2 flex-shrink-0">
                          <span className="text-sm font-bold text-gray-700 dark:text-gray-200">
                            {percentage}%
                          </span>
                        </div>
                        <ChevronRightIcon className="w-4 h-4 text-gray-400 flex-shrink-0" />
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-200 dark:border-gray-700 p-4">
              <div className="flex items-center justify-between gap-3 mb-1">
                <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100">
                  Sample Messages
                </h2>
                {selectedTopic && visibleTopicSampleMessages.length > 0 && (
                  <button
                    type="button"
                    onClick={() =>
                      handleTranslateSampleMessages(
                        visibleTopicSampleMessages,
                        `topic-${selectedTopicIndex}`,
                      )
                    }
                    disabled={sampleMessagesTranslating}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-blue-300 dark:border-blue-600 bg-blue-50 dark:bg-blue-900/40 text-blue-700 dark:text-blue-200 text-sm font-medium hover:bg-blue-100 dark:hover:bg-blue-900/60 disabled:opacity-50 transition-colors"
                  >
                    {sampleMessagesTranslating ? (
                      <ArrowPathIcon className="w-4 h-4 animate-spin" />
                    ) : (
                      <LanguageIcon className="w-4 h-4" />
                    )}
                    {sampleMessagesTranslating ? 'Translating...' : 'Translate'}
                  </button>
                )}
              </div>
              {selectedTopic?.title && (
                <p className="text-xs text-gray-500 dark:text-gray-400 mb-3">
                  {selectedTopic.title}
                </p>
              )}
              {selectedTopic ? (
                <>
                  <div className="flex gap-3 mb-4">
                    <div className="rounded-lg bg-gray-50 dark:bg-gray-700/40 px-3 py-2">
                      <p className="text-lg font-bold text-blue-600 dark:text-blue-400">
                        {(selectedTopic.message_count_estimate ?? 0).toLocaleString()}
                      </p>
                      <p className="text-[11px] text-gray-500 dark:text-gray-400">
                        Messages
                      </p>
                    </div>
                    <div className="rounded-lg bg-gray-50 dark:bg-gray-700/40 px-3 py-2">
                      <p className="text-lg font-bold text-blue-600 dark:text-blue-400">
                        {topicTotalMessages > 0
                          ? Math.round(
                              ((selectedTopic.message_count_estimate ?? 0) /
                                topicTotalMessages) *
                                100,
                            )
                          : 0}
                        %
                      </p>
                      <p className="text-[11px] text-gray-500 dark:text-gray-400">
                        Of Total
                      </p>
                    </div>
                  </div>
                  {selectedTopic.summary && (
                    <div className="rounded-lg border border-blue-100 dark:border-blue-900/40 bg-blue-50/60 dark:bg-blue-900/20 px-3 py-2 mb-3">
                      <p className="text-[11px] font-semibold text-blue-700 dark:text-blue-300 uppercase tracking-wide mb-1">
                        Topic Summary
                      </p>
                      <p className="text-xs text-blue-800 dark:text-blue-200 leading-relaxed">
                        {selectedTopic.summary}
                      </p>
                    </div>
                  )}
                  <div className="mb-2">
                    <p className="text-xs font-medium text-gray-500 dark:text-gray-400">
                      Sample Messages
                    </p>
                  </div>
                  <div className="space-y-2 max-h-[36rem] overflow-y-auto pr-1">
                    {visibleTopicSampleMessages.map((msg, i) => {
                      const m = normalizeSampleMessage(msg);
                      const key = `topic-${selectedTopicIndex}-${i}`;
                      const translatedOverride =
                        sampleMessagesTranslatedOverrides[key];
                      const augmented = {
                        ...m,
                        translated_message:
                          translatedOverride ?? m.translated_message ?? null,
                      };
                      return <MessageChip key={i} msg={augmented} />;
                    })}
                  </div>
                </>
              ) : (
                <p className="text-sm text-gray-500 dark:text-gray-400">
                  No topic selected.
                </p>
              )}
            </div>
          </div>
        )}

        {/* ── Not yet completed */}
        {analysis.status !== 'COMPLETED' && (
          <div className="flex flex-col items-center justify-center py-16 text-center">
            <ExclamationCircleIcon className="w-10 h-10 text-amber-400 mb-3" />
            <p className="text-base font-semibold text-gray-800 dark:text-gray-200">
              Results not available yet
            </p>
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
              Status: <span className="font-medium">{analysis.status}</span>
            </p>
            <button
              onClick={load}
              className="mt-4 flex items-center gap-1.5 text-sm text-green-600 hover:underline"
            >
              <ArrowPathIcon className="w-4 h-4" />
              Refresh
            </button>
          </div>
        )}
      </div>

      {/* ── Save Analysis Modal ───────────────────────────────────────────────── */}
      {saveOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <button
            type="button"
            aria-label="Close"
            className="absolute inset-0 bg-black/40"
            onClick={() => setSaveOpen(false)}
          />
          <div className="relative bg-white dark:bg-gray-800 rounded-xl shadow-2xl w-full max-w-md p-6 z-10">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-base font-semibold text-gray-900 dark:text-gray-100">
                Save Analysis
              </h3>
              <button
                type="button"
                onClick={() => setSaveOpen(false)}
                className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-200"
              >
                <XMarkIcon className="w-5 h-5" />
              </button>
            </div>

            <div className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                  Name *
                </label>
                <input
                  type="text"
                  value={saveName}
                  onChange={(e) => setSaveName(e.target.value)}
                  placeholder="Analysis name"
                  className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-green-500"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                  Description
                </label>
                <textarea
                  value={saveDescription}
                  onChange={(e) => setSaveDescription(e.target.value)}
                  rows={2}
                  placeholder="Optional description"
                  className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-green-500 resize-none"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                  Tags
                </label>
                <div className="flex gap-2 mb-2 flex-wrap">
                  {saveTags.map((tag) => (
                    <span
                      key={tag}
                      className="flex items-center gap-1 px-2 py-0.5 rounded-full bg-blue-100 dark:bg-blue-900/30 text-blue-700 dark:text-blue-300 text-xs"
                    >
                      {tag}
                      <button
                        type="button"
                        onClick={() => setSaveTags((prev) => prev.filter((t) => t !== tag))}
                        className="hover:text-blue-900 dark:hover:text-blue-100"
                      >
                        <XMarkIcon className="w-3 h-3" />
                      </button>
                    </span>
                  ))}
                </div>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={saveTagInput}
                    onChange={(e) => setSaveTagInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault();
                        handleAddTag();
                      }
                    }}
                    placeholder="Add tag and press Enter"
                    className="flex-1 rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-green-500"
                  />
                  <button
                    type="button"
                    onClick={handleAddTag}
                    className="px-3 py-1.5 rounded-lg border border-gray-300 dark:border-gray-600 text-sm text-gray-600 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-700"
                  >
                    Add
                  </button>
                </div>
              </div>

              <div>
                <button
                  type="button"
                  onClick={() => setSaveIsFavorite((v) => !v)}
                  className={`flex items-center gap-2 text-sm font-medium transition-colors ${
                    saveIsFavorite
                      ? 'text-yellow-600 dark:text-yellow-400'
                      : 'text-gray-500 dark:text-gray-400 hover:text-yellow-500'
                  }`}
                >
                  {saveIsFavorite ? (
                    <StarSolidIcon className="w-5 h-5 text-yellow-500" />
                  ) : (
                    <StarIcon className="w-5 h-5" />
                  )}
                  {saveIsFavorite ? 'Favorited' : 'Mark as Favorite'}
                </button>
              </div>

              {saveError && (
                <p className="text-xs text-red-600 dark:text-red-400">{saveError}</p>
              )}
              {saveSuccess && (
                <p className="text-xs text-green-600 dark:text-green-400 flex items-center gap-1">
                  <CheckCircleIcon className="w-4 h-4" />
                  Saved successfully!
                </p>
              )}
            </div>

            <div className="flex justify-end gap-2 mt-5">
              <button
                type="button"
                onClick={() => setSaveOpen(false)}
                className="px-4 py-2 rounded-lg border border-gray-300 dark:border-gray-600 text-sm text-gray-600 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-700"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleSave}
                disabled={saving || !saveName.trim()}
                className="px-4 py-2 rounded-lg bg-green-600 hover:bg-green-700 disabled:opacity-50 disabled:cursor-not-allowed text-white text-sm font-medium transition-colors"
              >
                {saving ? 'Saving…' : 'Save'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

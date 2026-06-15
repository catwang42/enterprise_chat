import { FC, Fragment, useState, useRef, useEffect, useMemo, useCallback } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useReportingCycle } from '@hooks/useReportingCycle';
import type { MonthlyActual } from '../top40Types';
import { top40Service } from '@services/top40Service';
import type { MidasDimension, DimensionFilters } from '@services/top40Service';
import { extractMidasMetricId } from '../midasUtils';
import { FiExternalLink, FiEdit2, FiCheck, FiX, FiFilter, FiArrowUp, FiArrowDown, FiTrendingUp, FiTrendingDown, FiMinus, FiClock, FiLayers, FiRotateCcw, FiToggleLeft } from 'react-icons/fi';
import { DimensionsModal } from './DimensionsModal';
import { FieldHistoryModal } from './FieldHistoryModal';
import { CellNoteModal } from './CellNoteModal';
import { MetricNoteIndicator } from './MetricNoteIndicator';

export type { MonthlyActual };

/**
 * Normalise a single all-caps word to Title Case; leave mixed-case words untouched.
 * "PAX" → "Pax", "TRANSPORT" → "Transport", "Food" → "Food", "E-commerce" → "E-commerce"
 */
function normaliseWord(w: string): string {
  return w === w.toUpperCase() && w.length > 1
    ? w.charAt(0) + w.slice(1).toLowerCase()
    : w;
}

/**
 * Parses a manually-entered actualFormatted string into dimension entries for MoM computation.
 * Handles newline- or comma-separated "Label: value[%]" lines.
 * e.g. "Android: 20.9%\niOS: 17.6%" → [{label:"Android", rawValue:20.9, formatted:"20.9%"}, ...]
 * Returns null if any line doesn't match — treats the string as plain text.
 */
function parseFormattedAsDimensions(formatted: string): { label: string; rawValue: number; formatted: string }[] | null {
  if (!formatted) return null;

  // First try: newline/comma-separated lines, each matching "Label: value[%]"
  const lines = formatted.split(/[\n,]/).map(l => l.trim()).filter(Boolean);
  if (lines.length >= 2) {
    const entries: { label: string; rawValue: number; formatted: string }[] = [];
    const allMatch = lines.every(line => {
      const m = line.match(/^(.+?):\s*(-?\d+(?:\.\d+)?)\s*(%?)$/);
      if (!m) return false;
      const [, label, numStr, pct] = m;
      entries.push({ label: label.trim(), rawValue: parseFloat(numStr), formatted: pct ? `${numStr}%` : numStr });
      return true;
    });
    if (allMatch && entries.length >= 2) return entries;
  }

  // Fallback: global regex scan — handles space-separated dims like "Android: 20.9% iOS: 17.6%"
  const re = /([A-Za-z][A-Za-z0-9 ]*?):\s*(-?\d+(?:\.\d+)?)\s*(%?)/g;
  const fallback = (formatted.match(re) ?? []).map(token => {
    const m = token.match(/^([A-Za-z][A-Za-z0-9 ]*?):\s*(-?\d+(?:\.\d+)?)\s*(%?)$/);
    if (!m) return null;
    const [, label, numStr, pct] = m;
    return { label: label.trim(), rawValue: parseFloat(numStr), formatted: pct ? `${numStr}%` : numStr };
  }).filter((e): e is { label: string; rawValue: number; formatted: string } => e !== null);
  return fallback.length >= 2 ? fallback : null;
}

/**
 * Group a flat dimensionActuals array by the first word of each label.
 * { label: "PAX Food", ... } → group "Pax", row "Food"
 * { label: "Mobility",  ... } → group "" (no prefix), row "Mobility"
 * Groups and rows are sorted alphabetically.
 */
function groupDimensionActuals(dims: { label: string; rawValue: number; formatted: string }[]) {
  const groups: Map<string, { header: string; rows: { suffix: string; formatted: string; rawValue: number }[] }> = new Map();
  dims.forEach(d => {
    const parts = d.label.trim().split(/\s+/);
    const hasGroup = parts.length > 1;
    const header = hasGroup ? normaliseWord(parts[0]) : '';
    const suffix = hasGroup ? parts.slice(1).map(normaliseWord).join(' ') : normaliseWord(d.label);
    const key = header || '__flat__';
    if (!groups.has(key)) groups.set(key, { header, rows: [] });
    groups.get(key)!.rows.push({ suffix, formatted: d.formatted, rawValue: d.rawValue });
  });

  // Sort rows within each group alphabetically by suffix
  groups.forEach(group => {
    group.rows.sort((a, b) => a.suffix.localeCompare(b.suffix));
  });

  // Sort groups alphabetically by header (empty header/"__flat__" goes last)
  return [...groups.values()].sort((a, b) => {
    if (!a.header && !b.header) return 0;
    if (!a.header) return 1;
    if (!b.header) return -1;
    return a.header.localeCompare(b.header);
  });
}

/**
 * Safely unwrap `midasDimensions` — absent when no dimensions have been configured.
 */
function normaliseMidasDimensions(raw: MetricDetail['midasDimensions']): {
  dimensions: MidasDimension[];
  dimensionFilters: DimensionFilters;
} {
  if (!raw) return { dimensions: [], dimensionFilters: {} };
  return {
    dimensions: raw.dimensions ?? [],
    dimensionFilters: raw.dimensionFilters ?? {},
  };
}

/** Format a YYYY-MM period string as "Feb'26" style label */
function formatHistoricalPeriod(period: string): string {
  const [y, m] = period.split('-');
  const date = new Date(Number(y), Number(m) - 1, 1);
  const mon = date.toLocaleString('en-US', { month: 'short' });
  return `${mon}'${String(y).slice(2)}`;
}

/** Format ISO timestamp as relative time (e.g. "25m ago", "5h ago") */
function formatRelativeTime(isoString: string | null | undefined): string {
  if (!isoString) return '';
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return '';
  const now = new Date();
  const diffMs = now.getTime() - date.getTime();
  const diffMins = Math.floor(diffMs / 60000);
  const diffHours = Math.floor(diffMs / 3600000);
  const diffDays = Math.floor(diffMs / 86400000);

  if (diffMins < 1) return 'just now';
  if (diffMins < 60) return `${diffMins}m ago`;
  if (diffHours < 24) return `${diffHours}h ago`;
  if (diffDays < 7) return `${diffDays}d ago`;
  return `${Math.floor(diffDays / 7)}w ago`;
}

/** Format ISO timestamp for tooltip display (e.g. "23 Feb 2026, 14:30 SGT") */
function formatFullDateTime(isoString: string | null | undefined): string {
  if (!isoString) return 'Unknown';
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return 'Unknown';
  return `${date.toLocaleString('en-SG', {
    timeZone: 'Asia/Singapore',
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })  } SGT`;
}

/** Get updated_at from metric (handles snake_case and camelCase from API) */
function getUpdatedAt(sm: { updated_at?: string; updatedAt?: string; lastUpdated?: string }): string | undefined {
  return sm.updated_at ?? sm.updatedAt ?? sm.lastUpdated;
}

export interface MetricDetail {
  name: string;
  baseline: string;
  target: string;
  expectedJan26: string;
  actualsJan26: string;
  midasMetricUrl?: string;
  unit?: 'number' | 'percentage' | 'currency' | 'duration' | 'text';
  isLive?: boolean;
  lastUpdated?: string;
  /** From DB updated_at - when this metric value was last updated (ISO string) */
  updated_at?: string;
  updatedAt?: string;
  /** Revision tracking fields */
  originalBaseline?: string;
  originalTarget?: string;
  baselineRevisedAt?: string;
  targetRevisedAt?: string;
  metricId?: number;
  /** Monthly breakdown data — populated once backend Phase 1 is deployed */
  monthlyActuals?: MonthlyActual[];
  aggregationType?: 'latest' | 'cumulative_sum' | 'average';
  hasMidasMetric?: boolean;
  /**
   * Multi-dimensional Midas config. The metric's `midasMetricUrl` is the base URL;
   * `dimensions` lists dimension keys for the backend to group by;
   * `dimensionFilters` restricts any key to a specific value (e.g. { vertical: "EnterpriseMart" }).
   */
  midasDimensions?: {
    dimensions: { key: string; displayOrder: number }[];
    dimensionFilters?: Record<string, string>;
  };
  /** Secondary Midas URL (only set if allowMultipleMidasUrls is true) */
  midasSecondaryUrl?: string;
  /** Flag to allow multiple Midas URLs for this metric */
  allowMultipleMidasUrls?: boolean;
  /**
   * Per-URL Midas dimension config when multiple URLs are enabled
   * Stores separate dimension configs for primary and secondary URLs
   */
  midasDimensionsPerUrl?: {
    primary?: {
      dimensions: { key: string; displayOrder: number }[];
      dimensionFilters?: Record<string, string>;
    };
    secondary?: {
      dimensions: { key: string; displayOrder: number }[];
      dimensionFilters?: Record<string, string>;
    };
  };
}

export interface Metric {
  id: number;
  initiative: string;
  tfLead: string;
  spillover: string;
  initiativePhase: string;
  pm: string;
  pa: string;
  /** Email address of PA for Slack notifications */
  paEmail?: string;
  successMetrics: MetricDetail[];
  /** null means monthly reset has occurred — PA has not yet filled this field */
  impactHealthFlag: 'Achieved' | 'On Track' | 'At Risk' | 'Impact WIP' | 'Not Launched' | null;
  /**
   * Health flag from the most recent snapshot taken during the month before lastCompletePeriod.
   * Used by the "Original Targets" digest view to show pre-revision status for initiatives
   * that have had their target revised in the current display period.
   * null if no qualifying snapshot exists (e.g. first month of a new cycle).
   */
  previousImpactHealthFlag?: 'Achieved' | 'On Track' | 'At Risk' | 'Impact WIP' | 'Not Launched' | null;
  impactSummary: string | null;
  /** AOP classification for current year — set by admin */
  aopImpact?: 'AOP Critical' | 'AOP Relevant' | 'No AOP Impact' | null;
  /** AOP classification for future years (next year onwards) — set by admin */
  aopFutureImpact?: 'AOP Critical' | 'AOP Relevant' | 'No AOP Impact' | null;
  /** Which AOP verticals this initiative impacts (shared across all years) */
  aopVerticals?: string[];
  /** Impact tracking state — hidden by default */
  impactTrackingState?: 'Active' | 'Discontinued' | 'Hold';
}

interface MetricsTableProps {
  metrics: Metric[];
  allMetrics: Metric[];
  onUpdateMetric?: (id: number, field: 'impactHealthFlag' | 'impactSummary', value: string) => void;
  onUpdateSuccessMetric?: (initiativeId: number, metricName: string, field: 'baseline' | 'target' | 'midasMetricUrl' | 'name' | 'expectedJan26' | 'expectedValue' | 'actualValue', value: string, metricId?: number) => void;
  onUpdateInitiative?: (id: number, field: 'initiative' | 'tfLead' | 'spillover' | 'initiativePhase' | 'pm' | 'pa' | 'impactTrackingState', value: string) => void;
  onUpdateUnitType?: (initiativeId: number, metricName: string, unitType: NonNullable<MetricDetail['unit']>, metricId?: number) => void;
  initiativeFilter: string;
  setInitiativeFilter: (value: string) => void;
  tfLeadFilter: string;
  setTfLeadFilter: (value: string) => void;
  successMetricFilter: string;
  setSuccessMetricFilter: (value: string) => void;
  initiativePhaseFilter: string;
  setInitiativePhaseFilter: (value: string) => void;
  impactHealthFilter: string;
  setImpactHealthFilter: (value: string) => void;
  sortConfig: { key: keyof Metric; direction: 'asc' | 'desc' } | null;
  onSort: (key: keyof Metric) => void;
  showHiddenColumns?: boolean;
  canEdit?: boolean;
  /** Grants access to admin-only actions: manual actuals editing, dimension management */
  isAdmin?: boolean;
  /** When false (View Mode), hides all edit icons for clean presentations. When true (Edit Mode), shows edit icons. */
  editMode?: boolean;
  midasUrlFilter: 'all' | 'has_midas' | 'no_midas';
  setMidasUrlFilter: (value: 'all' | 'has_midas' | 'no_midas') => void;
  /** Indicates if the admin modal is open, used to lower table header z-index */
  isAdminModalOpen?: boolean;
  /** Indicates if viewing a historical snapshot (read-only mode) */
  isHistoricalView?: boolean;
}

// ─── Dynamic Impact Summary ───────────────────────────────────────────────────
// Measures the <td> height via ResizeObserver and shows proportionally more
// text when the row is tall (e.g. many success metrics stacked in other cells).
interface DynamicImpactSummaryProps {
  text: string;
  isExpanded: boolean;
  onToggle: () => void;
  showEditBtn: boolean;
  onStartEdit: () => void;
  showHistoryBtn: boolean;
  onHistory: () => void;
  emptyNode: React.ReactNode;
}

const DynamicImpactSummary: FC<DynamicImpactSummaryProps> = ({
  text, isExpanded, onToggle, showEditBtn, onStartEdit, showHistoryBtn, onHistory, emptyNode,
}) => {
  const wrapperRef = useRef<HTMLDivElement>(null);
  const [previewLen, setPreviewLen] = useState(200);

  useEffect(() => {
    const el = wrapperRef.current;
    const td = el?.closest('td');
    if (!td) return undefined;
    // 18px per line (0.75rem font × 1.5 line-height), ~50 chars per line at this column width
    const update = () => setPreviewLen(Math.max(200, Math.floor(td.offsetHeight / 18) * 50));
    update();
    const ro = new ResizeObserver(update);
    ro.observe(td);
    return () => ro.disconnect();
  }, []);

  const isEmpty = text.trim().length === 0;
  const isLong = text.length > previewLen;

  return (
    <div ref={wrapperRef} className="flex flex-col gap-1">
      {isEmpty ? emptyNode : (
        <p className="text-xs leading-relaxed text-gray-700 dark:text-gray-200 whitespace-pre-wrap break-words">
          {isLong && !isExpanded ? `${text.slice(0, previewLen)}…` : text}
        </p>
      )}
      <div className="flex items-center gap-2 mt-0.5">
        {isLong && (
          <button
            onClick={onToggle}
            className="text-[10px] text-blue-600 dark:text-blue-400 hover:underline"
          >
            {isExpanded ? 'Show less' : 'View more...'}
          </button>
        )}
        {!isEmpty && showEditBtn && (
          <button
            onClick={onStartEdit}
            className="p-1 text-gray-400 hover:text-blue-600 dark:hover:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-900/30 rounded opacity-0 group-hover:opacity-100 transition-opacity"
            title="Edit summary"
          >
            <FiEdit2 className="h-3 w-3" />
          </button>
        )}
        {showHistoryBtn && (
          <button
            onClick={onHistory}
            className="p-1 text-gray-400 hover:text-purple-600 dark:hover:text-purple-400 hover:bg-purple-50 dark:hover:bg-purple-900/30 rounded opacity-0 group-hover:opacity-100 transition-opacity"
            title="View change history (Admin only)"
          >
            <FiRotateCcw className="h-3 w-3" />
          </button>
        )}
      </div>
    </div>
  );
};

export const MetricsTable: FC<MetricsTableProps> = ({
  metrics,
  allMetrics,
  onUpdateMetric,
  onUpdateSuccessMetric,
  onUpdateInitiative,
  onUpdateUnitType,
  initiativeFilter,
  setInitiativeFilter,
  tfLeadFilter,
  setTfLeadFilter,
  successMetricFilter,
  setSuccessMetricFilter,
  initiativePhaseFilter,
  setInitiativePhaseFilter,
  impactHealthFilter,
  setImpactHealthFilter,
  sortConfig,
  onSort,
  showHiddenColumns = false,
  canEdit = false,
  isAdmin = false,
  editMode = true,
  midasUrlFilter,
  setMidasUrlFilter,
  isAdminModalOpen = false,
  isHistoricalView = false,
}) => {
  const queryClient = useQueryClient();
  const { cycle, lastCompletePeriodLabel } = useReportingCycle();

  // Compute the period immediately before lastCompletePeriod for MoM trend.
  const prevPeriod = useMemo(() => {
    const [year, month] = cycle.lastCompletePeriod.split('-').map(Number);
    const prevMonth = month === 1 ? 12 : month - 1;
    const prevYear = month === 1 ? year - 1 : year;
    return `${prevYear}-${String(prevMonth).padStart(2, '0')}`;
  }, [cycle.lastCompletePeriod]);

  // Toggle for showing historical actuals columns — controlled by the "+" button in the Actuals header.
  const [showHistoricalActuals, setShowHistoricalActuals] = useState(false);

  // Hide Expected column for now - will bring back when needed
  const hideExpectedColumn = true;

  // Track expanded cells for long text (initiative, success metric, targets)
  const [expandedCells, setExpandedCells] = useState<Set<string>>(new Set());
  const toggleCellExpansion = (cellKey: string) => {
    setExpandedCells(prev => {
      const next = new Set(prev);
      if (next.has(cellKey)) {
        next.delete(cellKey);
      } else {
        next.add(cellKey);
      }
      return next;
    });
  };

  // Unit type picker state — tracks which metric cell's picker is open
  const [unitPickerKey, setUnitPickerKey] = useState<string | null>(null); // `${initiativeId}-${metricId}`

  // Dimensions modal state — for admin multi-dimension Midas config
  const [dimensionsModal, setDimensionsModal] = useState<{
    initiativeId: number;
    metricId: number;
    metricName: string;
    midasMetricUrl?: string;
    midasSecondaryUrl?: string;
    allowMultipleMidasUrls?: boolean;
    initialDimensions?: MidasDimension[];
    initialDimensionFilters?: DimensionFilters;
    midasDimensionsPerUrl?: {
      primary?: {
        dimensions: { key: string; displayOrder: number }[];
        dimensionFilters?: Record<string, string>;
      };
      secondary?: {
        dimensions: { key: string; displayOrder: number }[];
        dimensionFilters?: Record<string, string>;
      };
    };
  } | null>(null);

  // History modal state — for viewing change history (admin only)
  const [historyModal, setHistoryModal] = useState<{
    fieldType: 'initiative' | 'metric' | 'actual';
    initiativeId: number;
    metricId?: number;
    period?: string;
    fieldName: string;
    fieldLabel: string;
  } | null>(null);

  // Cell note modal state — for viewing/adding/editing cell notes
  const [noteModal, setNoteModal] = useState<{
    initiativeId: number;
    metricId: number;
    fieldName: string; // 'name', 'baseline', or 'target'
    fieldLabel: string;
  } | null>(null);

  // State for dual URL editing when multiple Midas URLs are enabled
  const [primaryUrlEditValue, setPrimaryUrlEditValue] = useState('');
  const [secondaryUrlEditValue, setSecondaryUrlEditValue] = useState('');

  // State for toggling multiple Midas URLs
  const [toggleConfirmDialog, setToggleConfirmDialog] = useState<{ metricId: number; initiativeId: number; newValue: boolean; metricName: string } | null>(null);
  const [isTogglingMidas, setIsTogglingMidas] = useState(false);
  // Track optimistic toggles locally so badge appears immediately
  const [optimisticToggles, setOptimisticToggles] = useState<Map<number, boolean>>(new Map());

  // midasUrlFilter is controlled by the parent (index.tsx) so the count badge stays in sync.

  // Collect all historical periods from monthlyActuals (all periods except the latest complete month).
  // These become hidden columns revealed by "Show Hidden Columns".
  const historicalPeriods = useMemo(() => {
    const periods = new Set<string>();
    metrics.forEach(metric => {
      metric.successMetrics?.forEach(sm => {
        (sm.monthlyActuals ?? []).forEach(entry => {
          if (entry.period && entry.period !== cycle.lastCompletePeriod) {
            periods.add(entry.period);
          }
        });
      });
    });
    return [...periods].sort(); // chronological order oldest → newest
  }, [metrics, cycle.lastCompletePeriod]);

  const visibleMetrics = useMemo(() => {
    if (midasUrlFilter === 'all') return metrics;
    return metrics.filter(metric =>
      midasUrlFilter === 'has_midas'
        ? (metric.successMetrics ?? []).some(sm => sm.midasMetricUrl?.startsWith('https://'))
        : (metric.successMetrics ?? []).every(sm => !sm.midasMetricUrl?.startsWith('https://'))
    );
  }, [metrics, midasUrlFilter]);

  const [editingCell, setEditingCell] = useState<{ id: number; field: 'impactHealthFlag' | 'impactSummary' } | null>(null);
  const [editValue, setEditValue] = useState('');
  // Track which impact summaries are expanded (show full text)
  const [expandedSummaries, setExpandedSummaries] = useState<Set<number>>(new Set());
  // State for editing success metric fields (baseline, target, midasMetricUrl, name, expectedJan26)
  const [editingMetricCell, setEditingMetricCell] = useState<{
    initiativeId: number;
    metricName: string;
    metricId?: number;
    field: 'baseline' | 'target' | 'midasMetricUrl' | 'midasUrls' | 'name' | 'expectedJan26' | 'expectedValue' | 'actualValue';
    originalValue: string;
  } | null>(null);
  const [metricEditValue, setMetricEditValue] = useState('');
  // State for editing initiative-level fields
  const [editingInitiativeCell, setEditingInitiativeCell] = useState<{
    id: number;
    field: 'initiative' | 'tfLead' | 'spillover' | 'initiativePhase' | 'pm' | 'pa' | 'impactTrackingState';
    originalValue: string;
  } | null>(null);
  const [initiativeEditValue, setInitiativeEditValue] = useState('');
  const [openFilter, setOpenFilter] = useState<string | null>(null);
  const [filterSearch, setFilterSearch] = useState('');
  const filterRefs = useRef<{ [key: string]: HTMLDivElement | null }>({});

  // Frozen actuals timestamps — keyed by `${initiativeId}_${metricName}`.
  // Updated ONLY when the actuals value (actualsJan26) changes, not when the user
  // edits baseline / target / expected. This prevents those saves from bumping
  // the "last refreshed" clock shown next to actuals.
  // Must be useState (not useRef) so that seeding on first load triggers a re-render.
  const [actualsTimestamps, setActualsTimestamps] = useState<Map<string, string>>(new Map());
  const prevActualsRef = useRef<Map<string, string | number | null | undefined>>(new Map());

  useEffect(() => {
    let changed = false;
    const next = new Map(actualsTimestamps);
    metrics.forEach(m => {
      m.successMetrics?.forEach(sm => {
        const key = `${m.id}_${sm.name}`;
        const prevActuals = prevActualsRef.current.get(key);
        const latestActualEntry = sm.monthlyActuals?.find(a => a.period === cycle.lastCompletePeriod);
        const latestActualValue = latestActualEntry?.actualFormatted;
        // Prefer the timestamp from the current period's monthlyActuals entry (most accurate).
        // Fall back to the metric-level updated_at only if that entry has no timestamp.
        const ts = latestActualEntry?.updatedAt || getUpdatedAt(sm);
        // Seed on first encounter, or refresh only when the actuals value itself changed
        if (ts && (!next.has(key) || prevActuals !== latestActualValue)) {
          next.set(key, ts);
          changed = true;
        }
        prevActualsRef.current.set(key, latestActualValue);
      });
    });
    if (changed) setActualsTimestamps(next);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [metrics]);

  // Clear all editing states when switching from edit mode to view mode
  useEffect(() => {
    if (!editMode) {
      setEditingCell(null);
      setEditingMetricCell(null);
      setEditingInitiativeCell(null);
      setEditValue('');
      setMetricEditValue('');
      setInitiativeEditValue('');
    }
  }, [editMode]);

  // Close filter dropdown when clicking outside
  // IMPORTANT: This useEffect must be before any early returns to follow React Rules of Hooks
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (openFilter && filterRefs.current[openFilter]) {
        const filterElement = filterRefs.current[openFilter];
        if (filterElement && !filterElement.contains(event.target as Node)) {
          setOpenFilter(null);
          setFilterSearch('');
        }
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [openFilter]);

  // Safety check: Don't render if data is invalid (moved after hooks to follow React Rules of Hooks)
  if (!metrics || !Array.isArray(metrics)) {
    return <div className="text-center py-8 text-gray-500">Loading metrics...</div>;
  }

  if (!allMetrics || !Array.isArray(allMetrics)) {
    return <div className="text-center py-8 text-gray-500">Loading data...</div>;
  }

  const startEditing = (id: number, field: 'impactHealthFlag' | 'impactSummary', currentValue: string) => {
    setEditingCell({ id, field });
    setEditValue(currentValue);
  };

  const saveEdit = () => {
    if (editingCell && onUpdateMetric) {
      onUpdateMetric(editingCell.id, editingCell.field, editValue);
      setEditingCell(null);
      setEditValue('');
    }
  };

  const cancelEdit = () => {
    setEditingCell(null);
    setEditValue('');
  };

  // Functions for editing success metric fields (baseline, target, midasMetricUrl, name, expectedJan26)
  const startMetricEditing = (initiativeId: number, metricName: string, field: 'baseline' | 'target' | 'midasMetricUrl' | 'midasUrls' | 'name' | 'expectedJan26' | 'expectedValue' | 'actualValue', currentValue: string, metricId?: number, secondaryUrl?: string) => {
    setEditingMetricCell({ initiativeId, metricName, metricId, field, originalValue: currentValue || '' });
    if (field === 'midasUrls') {
      setPrimaryUrlEditValue(currentValue || '');
      setSecondaryUrlEditValue(secondaryUrl || '');
    } else {
      setMetricEditValue(currentValue || '');
    }
  };

  const saveMetricEdit = async () => {
    if (editingMetricCell) {
      if (editingMetricCell.field === 'midasUrls' && editingMetricCell.metricId) {
        // Handle dual URL save via API
        try {
          await top40Service.updateMidasUrls(
            editingMetricCell.initiativeId,
            editingMetricCell.metricId,
            {
              primaryUrl: primaryUrlEditValue,
              secondaryUrl: secondaryUrlEditValue,
            }
          );

          // Optimistically update cache with the secondary URL we just saved
          queryClient.setQueryData(['top40-initiatives'], (oldData: any) => {
            if (!oldData?.initiatives) return oldData;
            return {
              ...oldData,
              initiatives: oldData.initiatives.map((init: any) =>
                init.id === editingMetricCell.initiativeId
                  ? {
                      ...init,
                      successMetrics: init.successMetrics.map((sm: any) =>
                        sm.metricId === editingMetricCell.metricId
                          ? {
                              ...sm,
                              midasMetricUrl: primaryUrlEditValue,
                              midasSecondaryUrl: secondaryUrlEditValue,
                            }
                          : sm
                      ),
                    }
                  : init
              ),
            };
          });

          // Then invalidate to refetch fresh data
          queryClient.invalidateQueries({ queryKey: ['top40-initiatives'] });

          setEditingMetricCell(null);
          setPrimaryUrlEditValue('');
          setSecondaryUrlEditValue('');
        } catch (error) {
          // Error updating Midas URLs
        }
      } else if (onUpdateSuccessMetric && editingMetricCell.field !== 'midasUrls') {
        // Only call API if the value actually changed
        if (metricEditValue !== editingMetricCell.originalValue) {
          onUpdateSuccessMetric(editingMetricCell.initiativeId, editingMetricCell.metricName, editingMetricCell.field as 'baseline' | 'target' | 'midasMetricUrl' | 'name' | 'expectedJan26' | 'expectedValue' | 'actualValue', metricEditValue, editingMetricCell.metricId);
        }
        // Blur before clearing state so focus doesn't jump to <body> and scroll to top
        (document.activeElement as HTMLElement | null)?.blur();
        const savedScrollY = window.scrollY;
        setEditingMetricCell(null);
        setMetricEditValue('');
        requestAnimationFrame(() => window.scrollTo({ top: savedScrollY, behavior: 'instant' as ScrollBehavior }));
      }
    }
  };

  const cancelMetricEdit = () => {
    (document.activeElement as HTMLElement | null)?.blur();
    const savedScrollY = window.scrollY;
    setEditingMetricCell(null);
    setMetricEditValue('');
    setPrimaryUrlEditValue('');
    setSecondaryUrlEditValue('');
    requestAnimationFrame(() => window.scrollTo({ top: savedScrollY, behavior: 'instant' as ScrollBehavior }));
  };

  // Functions for editing initiative-level fields
  const startInitiativeEditing = (id: number, field: 'initiative' | 'tfLead' | 'spillover' | 'initiativePhase' | 'pm' | 'pa' | 'impactTrackingState', currentValue: string) => {
    setEditingInitiativeCell({ id, field, originalValue: currentValue || '' });
    setInitiativeEditValue(currentValue || '');
  };

  const saveInitiativeEdit = () => {
    if (editingInitiativeCell && onUpdateInitiative) {
      if (initiativeEditValue !== editingInitiativeCell.originalValue) {
        onUpdateInitiative(editingInitiativeCell.id, editingInitiativeCell.field, initiativeEditValue);
      }
      (document.activeElement as HTMLElement | null)?.blur();
      const savedScrollY = window.scrollY;
      setEditingInitiativeCell(null);
      setInitiativeEditValue('');
      requestAnimationFrame(() => window.scrollTo({ top: savedScrollY, behavior: 'instant' as ScrollBehavior }));
    }
  };

  const cancelInitiativeEdit = () => {
    (document.activeElement as HTMLElement | null)?.blur();
    const savedScrollY = window.scrollY;
    setEditingInitiativeCell(null);
    setInitiativeEditValue('');
    requestAnimationFrame(() => window.scrollTo({ top: savedScrollY, behavior: 'instant' as ScrollBehavior }));
  };

  // Handler to toggle allow multiple Midas URLs
  const handleToggleMultipleMidasUrls = (initiativeId: number, metricId: number) => {
    // Find the specific metric within the specific initiative
    const initiative = metrics.find(m => m.id === initiativeId);
    if (!initiative) return;

    const currentMetric = initiative.successMetrics.find(sm => sm.metricId === metricId);
    if (!currentMetric) return;

    const newValue = !currentMetric.allowMultipleMidasUrls;
    setToggleConfirmDialog({
      metricId,
      initiativeId,
      newValue,
      metricName: currentMetric.name,
    });
  };

  const confirmToggleMidas = async () => {
    if (!toggleConfirmDialog) return;
    setIsTogglingMidas(true);

    try {
      // Optimistic update: store in local state for immediate UI update
      const updatedToggles = new Map(optimisticToggles);
      updatedToggles.set(toggleConfirmDialog.metricId, toggleConfirmDialog.newValue);
      setOptimisticToggles(updatedToggles);

      // Also update queryClient cache with optimistic state
      const optimisticMetrics = metrics.map(m => {
        if (m.id === toggleConfirmDialog.initiativeId) {
          return {
            ...m,
            successMetrics: m.successMetrics.map(sm => {
              if (sm.metricId === toggleConfirmDialog.metricId) {
                return {
                  ...sm,
                  allowMultipleMidasUrls: toggleConfirmDialog.newValue,
                };
              }
              return sm;
            }),
          };
        }
        return m;
      });

      // Update queryClient cache with optimistic state immediately
      queryClient.setQueryData(['top40-initiatives'], optimisticMetrics);

      // Make the API call
      const updatedInitiative = await top40Service.updateMidasConfig(toggleConfirmDialog.initiativeId, toggleConfirmDialog.metricId, {
        allowMultipleMidasUrls: toggleConfirmDialog.newValue,
      });

      // If backend returned updated metric, update cache immediately
      if (updatedInitiative) {
        const currentInitiatives = queryClient.getQueryData<any[]>(['top40-initiatives']) || [];
        const updatedInitiatives = currentInitiatives.map(init =>
          init.id === updatedInitiative.id ? updatedInitiative : init
        );
        queryClient.setQueryData(['top40-initiatives'], updatedInitiatives);
        // Only clear the specific metric's optimistic toggle
        const updatedToggles = new Map(optimisticToggles);
        updatedToggles.delete(toggleConfirmDialog.metricId);
        setOptimisticToggles(updatedToggles);
      } else {
        // Backend didn't return data, so do a full refetch to ensure consistency
        queryClient.invalidateQueries({ queryKey: ['top40-initiatives'] });
      }

      setToggleConfirmDialog(null);
    } catch (error) {
      // Revert optimistic update on error
      const updatedToggles = new Map(optimisticToggles);
      updatedToggles.delete(toggleConfirmDialog.metricId);
      setOptimisticToggles(updatedToggles);
      // Also revert in queryClient
      queryClient.invalidateQueries({ queryKey: ['top40-initiatives'] });
    } finally {
      setIsTogglingMidas(false);
    }
  };

  const toggleFilter = (columnName: string) => {
    setOpenFilter(openFilter === columnName ? null : columnName);
    setFilterSearch('');
  };

  const hasActiveFilter = (filterValue: string, defaultValue: string = '') => {
    return filterValue !== defaultValue;
  };

  /**
   * Smart decimal formatter:
   * - Standard values: 2 decimal places (e.g., 20.20, 0.91)
   * - Small values where 2dp loses non-zero information: extend until
   *   2 non-zero digits are visible (e.g., 0.014, 0.000031)
   */
  const smartToFixed = (value: number): string => {
    if (!Number.isFinite(value) || value === 0) return '0';
    const twoDP = value.toFixed(2);
    const decimalPart = twoDP.split('.')[1] ?? '';
    const leadingZeros = decimalPart.match(/^0*/)?.[0].length ?? 0;
    const nonZeroDigits = decimalPart.slice(leadingZeros);
    // If standard 2dp gives ≥ 2 non-zero digits (or the integer part is ≥ 1), it's enough
    if (nonZeroDigits.length >= 2 || Math.abs(value) >= 1) return twoDP;
    // Extend precision to capture 2 non-zero decimal digits
    const magnitude = Math.floor(Math.log10(Math.abs(value)));
    return value.toFixed(Math.max(2, -magnitude + 1));
  };

  /**
   * Format raw numbers from API based on unit type.
   * Uses smartToFixed so very small values don't collapse to "0.00".
   */
  const formatMetricValue = (value: string | number, unit?: 'number' | 'percentage' | 'currency' | 'duration' | 'text'): string => {
    if (!value || value === 'N/A' || value === 'TBD' || value === 'NA') {
      return String(value || 'N/A');
    }

    // Text metrics are free-form strings — skip all numeric parsing and return as-is.
    if (unit === 'text') return String(value);

    // Free-form text descriptions contain letters or parentheses (e.g. "$54.6M (Dec '25) strong lift",
    // "0.82% uplift", "NA (due to launch)"). Return verbatim regardless of unit so that a metric
    // whose baseline/target is descriptive text is never mangled even when unit is set to 'currency'.
    if (typeof value === 'string' && /[a-zA-Z(]/.test(value)) return value;

    // Already formatted (contains unit symbols) — return as-is for non-currency types.
    // For currency we must NOT bail out here: backend often sends pre-formatted strings
    // like "$750,335,880.38" that need to be re-parsed and abbreviated to "$750.34M".
    if (typeof value === 'string' && /[%$,]/.test(value) && unit !== 'currency') {
      return value;
    }

    // Strip currency symbols and thousand-separators before parsing so that
    // strings like "$750,335,880.38" become the number 750335880.38.
    const rawString = typeof value === 'string' ? value.replace(/[$,]/g, '') : String(value);
    const numValue = typeof value === 'number' ? value : parseFloat(rawString);

    if (Number.isNaN(numValue)) {
      return String(value);
    }

    switch (unit) {
      case 'percentage': {
        // Backend sends decimal (e.g. 0.9101), multiply by 100 only if value < 1
        const pct = numValue < 1 ? numValue * 100 : numValue;
        return `${smartToFixed(pct)}%`;
      }

      case 'currency':
        if (numValue >= 1_000_000_000) return `$${smartToFixed(numValue / 1_000_000_000)}B`;
        if (numValue >= 1_000_000)     return `$${smartToFixed(numValue / 1_000_000)}M`;
        if (numValue >= 1_000)         return `$${numValue.toLocaleString('en-US', { maximumFractionDigits: 0 })}`;
        return `$${smartToFixed(numValue)}`;

      case 'duration':
        if (numValue < 1000) return `${numValue.toFixed(0)}ms`;
        if (numValue < 60000) return `${(numValue / 1000).toFixed(1)}s`;
        return `${(numValue / 60000).toFixed(1)}min`;

      case 'number':
      default:
        if (numValue >= 1_000_000_000) return `${smartToFixed(numValue / 1_000_000_000)}B`;
        if (numValue >= 1_000_000)     return `${smartToFixed(numValue / 1_000_000)}M`;
        if (numValue >= 1_000)         return `${numValue.toLocaleString('en-US', { maximumFractionDigits: 0 })}`;
        return smartToFixed(numValue);
    }
  };

  /**
   * Ensure an actualFormatted / expectedFormatted string is properly formatted.
   * If the backend stored a raw decimal (no unit symbols, plain number), re-format
   * it using formatMetricValue + the metric's unit. This fixes cases where Jan'26
   * was stored as "90.11%" but Feb'26 was stored as the raw decimal "0.910152".
   */
  const ensureFormatted = (formatted: string, rawValue: number | null | undefined, unit: MetricDetail['unit']): string => {
    // When rawValue is a finite number, always compute from it — this is the source of truth.
    // This prevents stale actual_formatted strings (e.g. from scripts that update actual_value
    // but forget to update actual_formatted) from showing wrong values after a hard refresh.
    if (rawValue != null && Number.isFinite(rawValue)) {
      const computed = formatMetricValue(rawValue, unit);
      if (computed) return computed;
    }
    // Fallback: use the pre-formatted string from the backend
    if (!formatted) return formatted;
    // Already abbreviated (has M, B, K) — nothing more to do
    if (/[KMB]/.test(formatted)) return formatted;
    // Already formatted with non-currency symbols — return as-is
    if (unit !== 'currency' && (/[%$,]/.test(formatted) || /[a-zA-Z]/.test(formatted))) return formatted;
    // Currency strings like "$620,430,960.72" must be abbreviated even in the fallback path
    const num = parseFloat(formatted.replace(/[$,]/g, ''));
    if (!Number.isNaN(num)) return formatMetricValue(num, unit);
    return formatted;
  };

  const getUniqueValues = (field: keyof Metric) => {
    // Safety check: ensure allMetrics is valid
    if (!allMetrics || !Array.isArray(allMetrics) || allMetrics.length === 0) {
      return [];
    }

    if (field === 'successMetrics') {
      // For success metrics, extract all metric names from the array
      const allMetricNames = allMetrics
        .filter(m => m && Array.isArray(m.successMetrics))
        .flatMap(m => m.successMetrics)
        .filter(sm => sm && sm.name)
        .map(sm => sm.name);
      return Array.from(new Set(allMetricNames)).sort();
    }

    const values = allMetrics
      .filter(m => m && m[field] !== undefined && m[field] !== null)
      .map(m => String(m[field]));
    return Array.from(new Set(values)).sort();
  };

  const getSortIcon = (columnKey: keyof Metric) => {
    if (!sortConfig || sortConfig.key !== columnKey) {
      return <div className="w-3 h-3" />;
    }
    return sortConfig.direction === 'asc' ? (
      <FiArrowUp className="h-3 w-3" />
    ) : (
      <FiArrowDown className="h-3 w-3" />
    );
  };

  const getStatusBadge = (status: Metric['impactHealthFlag']) => {
    // null = monthly reset occurred, PA has not yet filled this field
    if (status === null) {
      return (
        <span
          style={{ backgroundColor: '#f8fafc', color: '#94a3b8', border: '1px dashed #cbd5e1' }}
          className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium"
          title="Monthly reset — please fill in the Impact Health Flag for this period"
        >
          <span>✏️</span>
          To be updated
        </span>
      );
    }

    // Inline styles guarantee rendering regardless of Tailwind JIT compilation.
    const statusConfig: Record<string, { bg: string; text: string; border: string; icon: string }> = {
      Achieved:       { bg: '#dcfce7', text: '#15803d', border: '#86efac', icon: '🏆' },
      'On Track':     { bg: '#d1fae5', text: '#047857', border: '#6ee7b7', icon: '✓' },
      'At Risk':      { bg: '#fef3c7', text: '#b45309', border: '#fcd34d', icon: '!' },
      'Impact WIP':   { bg: '#ffedd5', text: '#c2410c', border: '#fdba74', icon: '?' },
      'Not Launched': { bg: '#f3f4f6', text: '#6b7280', border: '#d1d5db', icon: '⊙' },
    };

    const c = statusConfig[status] ?? { bg: '#f3f4f6', text: '#6b7280', border: '#d1d5db', icon: '•' };
    return (
      <span
        style={{ backgroundColor: c.bg, color: c.text, border: `1px solid ${c.border}` }}
        className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium"
      >
        <span>{c.icon}</span>
        {status}
      </span>
    );
  };

  // Filter dropdown with checkboxes
  const renderTextFilterDropdown = (
    columnKey: string,
    currentFilter: string,
    setFilter: (value: string) => void,
    field: keyof Metric
  ) => {
    const uniqueValues = getUniqueValues(field);
    const filteredValues = filterSearch
      ? uniqueValues.filter(v => v.toLowerCase().includes(filterSearch.toLowerCase()))
      : uniqueValues;

    return (
      <div className="t40-filter-popup absolute top-full left-0 mt-1 bg-white dark:bg-slate-800 border border-gray-300 dark:border-gray-600 rounded-lg shadow-xl z-20 w-80">
        <div className="p-3 border-b border-gray-200 dark:border-gray-700">
          <input
            type="text"
            placeholder="Search values..."
            value={filterSearch}
            onChange={(e) => setFilterSearch(e.target.value)}
            className="w-full px-3 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-slate-700 text-gray-900 dark:text-white placeholder-gray-500 dark:placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-blue-500"
            autoFocus
          />
        </div>
        <div className="max-h-64 overflow-y-auto p-2">
          <label className="flex items-center gap-2 px-2 py-1.5 hover:bg-gray-50 dark:hover:bg-slate-700 rounded cursor-pointer">
            <input
              type="radio"
              checked={currentFilter === ''}
              onChange={() => setFilter('')}
              className="rounded text-blue-600 focus:ring-blue-500"
            />
            <span className="text-sm text-gray-700 dark:text-gray-200 font-medium">(Show All)</span>
          </label>
          {filteredValues.map((value) => (
            <label key={value} className="flex items-center gap-2 px-2 py-1.5 hover:bg-gray-50 dark:hover:bg-slate-700 rounded cursor-pointer">
              <input
                type="radio"
                checked={currentFilter === value}
                onChange={() => setFilter(value)}
                className="rounded text-blue-600 focus:ring-blue-500"
              />
              <span className="text-sm text-gray-700 dark:text-gray-200">{value}</span>
            </label>
          ))}
        </div>
        <div className="t40-fp-divider p-2 border-t border-gray-200 dark:border-gray-700 flex justify-between">
          <button
            onClick={() => {
              setFilter('');
              setOpenFilter(null);
              setFilterSearch('');
            }}
            className="t40-fp-clear text-xs px-3 py-1.5 rounded"
          >
            Clear
          </button>
          <button
            onClick={() => {
              setOpenFilter(null);
              setFilterSearch('');
            }}
            className="t40-fp-apply text-xs px-3 py-1.5 rounded"
          >
            Apply
          </button>
        </div>
      </div>
    );
  };

  const renderStatusFilterDropdown = () => {
    const statuses = [
      { value: 'Achieved', icon: '🏆' },
      { value: 'On Track', icon: '✓' },
      { value: 'At Risk', icon: '!' },
      { value: 'Impact WIP', icon: '?' },
      { value: 'Not Launched', icon: '⊙' },
    ];

    return (
      <div className="t40-filter-popup absolute top-full left-0 mt-1 bg-white dark:bg-slate-800 border border-gray-300 dark:border-gray-600 rounded-lg shadow-xl z-20 w-64">
        <div className="p-2">
          <label className="t40-fp-row flex items-center gap-2 px-2 py-1.5 rounded cursor-pointer">
            <input
              type="radio"
              checked={impactHealthFilter === 'all'}
              onChange={() => setImpactHealthFilter('all')}
              className="rounded text-blue-600 focus:ring-blue-500"
            />
            <span className="text-sm font-medium">(Show All)</span>
          </label>
          {statuses.map((status) => (
            <label key={status.value} className="t40-fp-row flex items-center gap-2 px-2 py-1.5 rounded cursor-pointer">
              <input
                type="radio"
                checked={impactHealthFilter === status.value}
                onChange={() => setImpactHealthFilter(status.value)}
                className="rounded text-blue-600 focus:ring-blue-500"
              />
              <span className="text-sm">{status.icon} {status.value}</span>
            </label>
          ))}
        </div>
        <div className="t40-fp-divider p-2 border-t flex justify-between">
          <button
            onClick={() => {
              setImpactHealthFilter('all');
              setOpenFilter(null);
            }}
            className="t40-fp-clear text-xs px-3 py-1.5 rounded"
          >
            Clear
          </button>
          <button
            onClick={() => setOpenFilter(null)}
            className="t40-fp-apply text-xs px-3 py-1.5 rounded"
          >
            Apply
          </button>
        </div>
      </div>
    );
  };

  return (
    <>
      <div className="border border-gray-200 dark:border-gray-700 rounded-lg flex flex-col flex-1 min-h-0 min-w-0">
      {/* Scoped styles — guarantees header + stripe colors compile independently of Tailwind JIT */}
      <style>{`
        .t40-thead { background-color: #334155 !important; }
        .dark .t40-thead { background-color: #0f172a !important; }
        .t40-thead th { color: #f1f5f9 !important; border-color: #475569 !important; }
        .t40-thead button { color: #f1f5f9 !important; }
        .t40-thead button:hover { color: #bfdbfe !important; }
        /* Filter popup — light mode */
        .t40-filter-popup { background-color: #ffffff !important; border-color: #d1d5db !important; color: #111827 !important; }
        .t40-filter-popup * { color: #111827 !important; }
        .t40-filter-popup .t40-fp-clear { background-color: #f3f4f6 !important; color: #374151 !important; }
        .t40-filter-popup .t40-fp-clear:hover { background-color: #e5e7eb !important; }
        .t40-filter-popup .t40-fp-apply { background-color: #2563eb !important; color: #ffffff !important; }
        .t40-filter-popup .t40-fp-apply:hover { background-color: #1d4ed8 !important; }
        .t40-filter-popup .t40-fp-row:hover { background-color: #f9fafb !important; }
        /* Filter popup — dark mode */
        .dark .t40-filter-popup { background-color: #1e293b !important; border-color: #475569 !important; color: #f1f5f9 !important; }
        .dark .t40-filter-popup * { color: #f1f5f9 !important; }
        .dark .t40-filter-popup .t40-fp-clear { background-color: #334155 !important; color: #cbd5e1 !important; }
        .dark .t40-filter-popup .t40-fp-clear:hover { background-color: #475569 !important; }
        .dark .t40-filter-popup .t40-fp-apply { background-color: #2563eb !important; color: #ffffff !important; }
        .dark .t40-filter-popup .t40-fp-row:hover { background-color: #334155 !important; }
        .dark .t40-filter-popup .t40-fp-divider { border-color: #334155 !important; }
        .dark .t40-filter-popup input[type="text"] { background-color: #0f172a !important; border-color: #475569 !important; color: #f1f5f9 !important; }
        .t40-stripe { background-color: rgba(219, 234, 254, 0.45) !important; }
        .dark .t40-stripe { background-color: rgba(51, 65, 85, 0.55) !important; }
        .t40-stripe:hover { background-color: rgba(199, 220, 254, 0.6) !important; }
        .dark .t40-stripe:hover { background-color: rgba(71, 85, 105, 0.7) !important; }
        .t40-row:hover { background-color: rgba(239, 246, 255, 0.7) !important; }
        .dark .t40-row:hover { background-color: rgba(51, 65, 85, 0.5) !important; }
        /* Compact table — reduce all cell padding globally */
        .t40-table th { padding: 8px 10px !important; }
        .t40-table td { padding: 5px 10px !important; font-size: 0.875rem !important; font-weight: 400 !important; color: #111827 !important; }
        .dark .t40-table td { color: #f3f4f6 !important; }
        /* Impact Summary column absorbs remaining horizontal space */
        .t40-impact-summary { width: auto !important; }
        /* Sticky header — guaranteed even when Tailwind JIT misses the classes */
        .t40-thead { position: sticky !important; top: 0 !important; }
        /* Editable column tint — warm ivory signals "user-editable data" */
        .t40-editable-col { background-color: rgba(255, 251, 230, 0.75) !important; }
        .dark .t40-editable-col { background-color: rgba(120, 90, 0, 0.12) !important; }
        .t40-stripe .t40-editable-col { background-color: rgba(255, 245, 200, 0.65) !important; }
        .dark .t40-stripe .t40-editable-col { background-color: rgba(120, 90, 0, 0.18) !important; }
        /* Editable column header accent — amber top border */
        .t40-th-editable { border-top: 3px solid rgba(251, 191, 36, 0.85) !important; }
        /* De-emphasised columns (Initiatives, Success Metrics, Baseline, Target, hidden cols) */
        /* Slightly smaller font + muted colour so Actuals gets visual priority */
        .t40-table td.t40-muted-col { font-size: 12.5px !important; color: #1f2937 !important; font-weight: 400 !important; }
        .dark .t40-table td.t40-muted-col { color: #f3f4f6 !important; }
      `}</style>
      {/*
        width:0 + minWidth:100% is the correct CSS pattern to make overflow-x:auto actually work.
        A plain block div expands to match its content width, so overflow-x:auto becomes a no-op.
        width:0 prevents that expansion; minWidth:100% floors the div at the parent's width.
        The table then overflows this bounded wrapper and the wrapper scrolls — not the page.
      */}
      <div style={{ overflowX: 'auto', overflowY: 'auto', flex: 1, width: 0, minWidth: '100%', minHeight: 0 }}>
        <table className="t40-table divide-y divide-gray-200 dark:divide-gray-700" style={{
          tableLayout: 'fixed',
          width: '100%',
          minWidth: 1135
            + (showHiddenColumns ? 690 + 690 : 0) /* extra 690 preserves Impact Summary width when hidden cols shown */
            + (showHistoricalActuals ? historicalPeriods.length * 110 : 0),
        }}>
          <colgroup>
            <col style={{ width: 150 }} />
            {showHiddenColumns && <col style={{ width: 110 }} />}
            {showHiddenColumns && <col style={{ width: 100 }} />}
            {showHiddenColumns && <col style={{ width: 100 }} />}
            {showHiddenColumns && <col style={{ width: 140 }} />}
            {showHiddenColumns && <col style={{ width: 120 }} />}
            {showHiddenColumns && <col style={{ width: 120 }} />}
            <col style={{ width: 140 }} />
            <col style={{ width: 95 }} />
            <col style={{ width: 105 }} />
            {!hideExpectedColumn && <col style={{ width: 95 }} />}
            {showHistoricalActuals && historicalPeriods.map(p => <col key={p} style={{ width: 110 }} />)}
            <col style={{ width: 125 }} />
            <col style={{ width: 90 }} />
            <col style={{ width: 130 }} />
            <col />
          </colgroup>
          <thead className={`t40-thead sticky top-0 ${isAdminModalOpen ? 'z-0' : 'z-40'}`}>
            <tr>
              <th style={{ minWidth: 150, width: 150, maxWidth: 150 }} className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider border-r border-gray-300 dark:border-gray-600 t40-th-editable">
                <div className="flex items-center justify-between gap-2">
                  <button
                    onClick={() => onSort('initiative')}
                    className="flex items-center gap-1 text-slate-100 hover:text-blue-200"
                  >
                    <span>Initiatives</span>
                    {getSortIcon('initiative')}
                  </button>
                  <div className="relative" ref={(el) => { filterRefs.current.initiative = el; }}>
                    <button
                      onClick={() => toggleFilter('initiative')}
                      className={`p-1 rounded hover:bg-slate-600 dark:hover:bg-slate-600 ${
                        hasActiveFilter(initiativeFilter) ? 'text-blue-300' : 'text-slate-400'
                      }`}
                      title="Filter"
                    >
                      <FiFilter className="h-3.5 w-3.5" />
                    </button>
                    {openFilter === 'initiative' && renderTextFilterDropdown('initiative', initiativeFilter, setInitiativeFilter, 'initiative')}
                  </div>
                </div>
              </th>
              {/* TF Lead — hidden by default, shown via show-hidden toggle */}
              {showHiddenColumns && (
                <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider min-w-[110px] border-r border-gray-300 dark:border-gray-600 t40-th-editable">
                  <div className="flex items-center justify-between gap-2">
                    <button
                      onClick={() => onSort('tfLead')}
                      className="flex items-center gap-1 text-slate-100 hover:text-blue-200"
                    >
                      <span>TF Lead</span>
                      {getSortIcon('tfLead')}
                    </button>
                    <div className="relative" ref={(el) => { filterRefs.current.tfLead = el; }}>
                      <button
                        onClick={() => toggleFilter('tfLead')}
                        className={`p-1 rounded hover:bg-slate-600 dark:hover:bg-slate-600 ${
                          hasActiveFilter(tfLeadFilter) ? 'text-blue-300' : 'text-slate-400'
                        }`}
                        title="Filter"
                      >
                        <FiFilter className="h-3.5 w-3.5" />
                      </button>
                      {openFilter === 'tfLead' && renderTextFilterDropdown('tfLead', tfLeadFilter, setTfLeadFilter, 'tfLead')}
                    </div>
                  </div>
                </th>
              )}
              {/* Spillover + Initiative Phase — hidden by default, shown via show-hidden toggle */}
              {showHiddenColumns && (
                <>
                  <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider min-w-[100px] border-r border-gray-300 dark:border-gray-600 t40-th-editable">
                    <button
                      onClick={() => onSort('spillover')}
                      className="flex items-center gap-1 text-slate-100 hover:text-blue-200"
                    >
                      <span>Spillover</span>
                      {getSortIcon('spillover')}
                    </button>
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider min-w-[100px] border-r border-gray-300 dark:border-gray-600 t40-th-editable">
                    <button
                      onClick={() => onSort('impactTrackingState')}
                      className="flex items-center gap-1 text-slate-100 hover:text-blue-200"
                    >
                      <span>Impact Tracking State</span>
                      {getSortIcon('impactTrackingState')}
                    </button>
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider min-w-[140px] border-r border-gray-300 dark:border-gray-600 t40-th-editable">
                    <div className="flex items-center justify-between gap-2">
                      <button
                        onClick={() => onSort('initiativePhase')}
                        className="flex items-center gap-1 text-slate-100 hover:text-blue-200"
                      >
                        <span>Initiative Phase</span>
                        {getSortIcon('initiativePhase')}
                      </button>
                      <div className="relative" ref={(el) => { filterRefs.current.initiativePhase = el; }}>
                        <button
                          onClick={() => toggleFilter('initiativePhase')}
                          className={`p-1 rounded hover:bg-slate-600 dark:hover:bg-slate-600 ${
                            hasActiveFilter(initiativePhaseFilter) ? 'text-blue-300' : 'text-slate-400'
                          }`}
                          title="Filter"
                        >
                          <FiFilter className="h-3.5 w-3.5" />
                        </button>
                        {openFilter === 'initiativePhase' && renderTextFilterDropdown('initiativePhase', initiativePhaseFilter, setInitiativePhaseFilter, 'initiativePhase')}
                      </div>
                    </div>
                  </th>
                </>
              )}
              {showHiddenColumns && (
                <>
                  <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider min-w-[120px] border-r border-gray-300 dark:border-gray-600 t40-th-editable">
                    <button
                      onClick={() => onSort('pm')}
                      className="flex items-center gap-1 text-slate-100 hover:text-blue-200"
                    >
                      <span>PM</span>
                      {getSortIcon('pm')}
                    </button>
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider min-w-[120px] border-r border-gray-300 dark:border-gray-600 t40-th-editable">
                    <button
                      onClick={() => onSort('pa')}
                      className="flex items-center gap-1 text-slate-100 hover:text-blue-200"
                    >
                      <span>PA</span>
                      {getSortIcon('pa')}
                    </button>
                  </th>
                </>
              )}
              <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider min-w-[140px] border-r border-gray-300 dark:border-gray-600 t40-th-editable">
                <div className="flex items-center justify-between gap-2">
                  <button
                    onClick={() => onSort('successMetrics')}
                    className="flex items-center gap-1 text-slate-100 hover:text-blue-200"
                  >
                    <span>Success metric(s) (P0)</span>
                    {getSortIcon('successMetrics')}
                  </button>
                  <div className="relative" ref={(el) => { filterRefs.current.successMetric = el; }}>
                    <button
                      onClick={() => toggleFilter('successMetric')}
                      className={`p-1 rounded hover:bg-slate-600 dark:hover:bg-slate-600 ${
                        hasActiveFilter(successMetricFilter) ? 'text-blue-300' : 'text-slate-400'
                      }`}
                      title="Filter"
                    >
                      <FiFilter className="h-3.5 w-3.5" />
                    </button>
                    {openFilter === 'successMetric' && renderTextFilterDropdown('successMetric', successMetricFilter, setSuccessMetricFilter, 'successMetrics')}
                  </div>
                </div>
              </th>
              <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider min-w-[95px] border-r border-gray-300 dark:border-gray-600 t40-th-editable">
                <span>{cycle.baselineLabel}</span>
              </th>
              <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider min-w-[105px] border-r border-gray-300 dark:border-gray-600 t40-th-editable">
                <div>
                  <a
                    href="https://docs.google.com/spreadsheets/d/19TdLlBy4okHA4UxWSJafL5P8w6aNHgRcguzQp9Jp0lY/edit?gid=0#gid=0"
                    target="_blank"
                    rel="noopener noreferrer"
                    title={`View ${cycle.targetLabel} GSheet`}
                    onClick={e => e.stopPropagation()}
                    className="hover:underline"
                    style={{ color: 'inherit' }}
                  >
                    Target(s) - realistic
                  </a>
                  <div className="text-[10px] font-normal normal-case text-blue-300 mt-0.5">{cycle.targetLabel} ↗</div>
                </div>
              </th>
              {/* Expected column hidden for now - will bring back when needed */}
              {!hideExpectedColumn && (
                <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider min-w-[95px] border-r border-gray-300 dark:border-gray-600 t40-th-editable">
                  <span>Expected {lastCompletePeriodLabel}</span>
                </th>
              )}
              {/* Historical actuals columns — appear LEFT of current month's Actuals when expanded */}
              {showHistoricalActuals && historicalPeriods.map(period => (
                <th key={period} className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider min-w-[110px] border-r border-gray-300 dark:border-gray-600" style={{ background: '#1e3a5f' }}>
                  <span>Actuals {formatHistoricalPeriod(period)}</span>
                </th>
              ))}
              <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider min-w-[125px] border-r border-gray-300 dark:border-gray-600">
                <div className="flex flex-col gap-1">
                  <div className="flex items-center gap-1">
                    <span>Actuals {lastCompletePeriodLabel}</span>
                    <span className="normal-case text-[9px] font-normal text-slate-400 tracking-normal" style={{ textTransform: 'none' }}>+ MoM</span>
                  </div>
                  {historicalPeriods.length > 0 && (
                    <button
                      onClick={() => setShowHistoricalActuals(v => !v)}
                      className="inline-flex items-center gap-1 self-start px-1.5 py-0.5 rounded text-[10px] font-medium normal-case tracking-normal border transition-colors"
                      style={showHistoricalActuals
                        ? { background: '#1e3a5f', borderColor: '#3b82f6', color: '#93c5fd' }
                        : { background: 'transparent', borderColor: '#475569', color: '#94a3b8' }
                      }
                      title={showHistoricalActuals ? 'Hide prior month actuals' : 'Show prior month actuals'}
                    >
                      {showHistoricalActuals ? '▶ Hide history' : '◀ Prior months'}
                    </button>
                  )}
                </div>
              </th>
              <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider min-w-[90px] border-r border-gray-300 dark:border-gray-600">
                <div className="flex items-center justify-between gap-2">
                  <span>Midas URL</span>
                  <div className="relative" ref={(el) => { filterRefs.current.midasUrl = el; }}>
                    <button
                      onClick={() => toggleFilter('midasUrl')}
                      className={`p-1 rounded hover:bg-slate-600 ${midasUrlFilter !== 'all' ? 'text-blue-300' : 'text-slate-400'}`}
                      title="Filter by Midas URL"
                    >
                      <FiFilter className="h-3.5 w-3.5" />
                    </button>
                    {openFilter === 'midasUrl' && (
                      <div className="t40-filter-popup absolute top-full right-0 mt-1 bg-white dark:bg-slate-800 border border-gray-300 dark:border-gray-600 rounded-lg shadow-xl z-20 w-52">
                        <div className="p-2">
                          {([
                            { value: 'all',       label: 'All metrics' },
                            { value: 'has_midas', label: 'Has Midas URL' },
                            { value: 'no_midas',  label: 'No Midas URL' },
                          ] as const).map(opt => (
                            <label key={opt.value} className="t40-fp-row flex items-center gap-2 px-2 py-1.5 rounded cursor-pointer">
                              <input
                                type="radio"
                                checked={midasUrlFilter === opt.value}
                                onChange={() => { setMidasUrlFilter(opt.value); setOpenFilter(null); }}
                                className="rounded text-blue-600 focus:ring-blue-500"
                              />
                              <span className="text-sm">{opt.label}</span>
                            </label>
                          ))}
                        </div>
                        {midasUrlFilter !== 'all' && (
                          <div className="t40-fp-divider p-2 border-t flex justify-between">
                            <button
                              onClick={() => { setMidasUrlFilter('all'); setOpenFilter(null); }}
                              className="t40-fp-clear text-xs px-3 py-1.5 rounded"
                            >
                              Clear
                            </button>
                            <button
                              onClick={() => setOpenFilter(null)}
                              className="t40-fp-apply text-xs px-3 py-1.5 rounded"
                            >
                              Apply
                            </button>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              </th>
              <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider min-w-[130px] border-r border-gray-300 dark:border-gray-600">
                <div className="flex items-center justify-between gap-2">
                  <button
                    onClick={() => onSort('impactHealthFlag')}
                    className="flex items-center gap-1 text-slate-100 hover:text-blue-200"
                  >
                    <div>
                      <div>Impact Health Flag</div>
                      <div className="text-[10px] font-normal normal-case text-slate-300 mt-0.5">✏️ To be updated manually</div>
                    </div>
                    {getSortIcon('impactHealthFlag')}
                  </button>
                  <div className="relative" ref={(el) => { filterRefs.current.impactHealth = el; }}>
                    <button
                      onClick={() => toggleFilter('impactHealth')}
                      className={`p-1 rounded hover:bg-slate-600 dark:hover:bg-slate-600 ${
                        hasActiveFilter(impactHealthFilter, 'all') ? 'text-blue-300' : 'text-slate-400'
                      }`}
                      title="Filter"
                    >
                      <FiFilter className="h-3.5 w-3.5" />
                    </button>
                    {openFilter === 'impactHealth' && renderStatusFilterDropdown()}
                  </div>
                </div>
              </th>
              <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider min-w-[300px] border-r border-gray-300 dark:border-gray-600 t40-th-editable">
                <button
                  onClick={() => onSort('impactSummary')}
                  className="flex items-center gap-1 text-slate-100 hover:text-blue-200"
                >
                  <span>Impact Summary</span>
                  {getSortIcon('impactSummary')}
                </button>
                <div className="text-[10px] font-normal normal-case text-slate-300 mt-0.5" style={{ textTransform: 'none' }}>✏️ To be updated manually</div>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-200 dark:divide-gray-700">
            {visibleMetrics.flatMap((metric, metricIndex) => {
              // Ensure successMetrics is always an array (API may return undefined or malformed)
              const successMetrics = Array.isArray(metric.successMetrics) ? metric.successMetrics : [];
              return successMetrics.map((sm, smIdx) => {
                // Derive latest complete period's actuals/expected from monthlyActuals.
                // No fallback — if the period has no data yet, display blank.
                const latestActual = sm.monthlyActuals?.find(a => a.period === cycle.lastCompletePeriod);
                const prevActual   = sm.monthlyActuals?.find(a => a.period === prevPeriod);
                // Fallback: parse actualFormatted as dimension entries when dimension_actuals
                // wasn't persisted (e.g. saved before backend support was added).
                const latestDims = latestActual?.dimensionActuals?.length
                  ? latestActual.dimensionActuals
                  : parseFormattedAsDimensions(latestActual?.actualFormatted ?? '');
                const prevDimsFallback = prevActual?.dimensionActuals?.length
                  ? prevActual.dimensionActuals
                  : parseFormattedAsDimensions(prevActual?.actualFormatted ?? '');
                const latestActualFormatted   = ensureFormatted(latestActual?.actualFormatted   ?? '', latestActual?.actualValue,   sm.unit);
                const latestExpectedFormatted = ensureFormatted(latestActual?.expectedFormatted ?? '', latestActual?.expectedValue, sm.unit);
                // Direction-aware MoM: if target < baseline, improvement means going lower.
                // For dimensional metrics sm.baseline/target are formatted strings like
                // "Pax Food: 14.51 Mobility: 2.89…" — parseFloat would return NaN, so extract
                // the first numeric value from the string instead.
                const _firstNum = (s: string | null | undefined): number => {
                  const m = s?.match(/-?\d+\.?\d*/);
                  return m ? parseFloat(m[0]) : NaN;
                };
                const _baselineNum = _firstNum(sm.baseline);
                const _targetNum   = _firstNum(sm.target);
                const lowerIsBetter = !Number.isNaN(_baselineNum) && !Number.isNaN(_targetNum) && _baselineNum !== _targetNum
                  ? _targetNum < _baselineNum
                  : false;
                return (<Fragment key={`${metric.id}-${smIdx}`}>
                <tr
                  className={`group ${metricIndex % 2 === 0 ? 't40-row' : 't40-stripe'}`}
                >
                  {/* Only show initiative details in first row */}
                  {smIdx === 0 ? (
                    <>
                      {/* Initiative - editable */}
                      <td rowSpan={successMetrics.length} style={{ minWidth: 150, width: 150, maxWidth: 150 }} className="px-4 py-3 text-sm font-medium text-gray-900 dark:text-gray-100 border-r border-gray-200 dark:border-gray-700 t40-editable-col t40-muted-col whitespace-normal break-words">
                        {editingInitiativeCell?.id === metric.id && editingInitiativeCell?.field === 'initiative' ? (
                          <div className="flex flex-col gap-2">
                            <input
                              type="text"
                              value={initiativeEditValue}
                              onChange={(e) => setInitiativeEditValue(e.target.value)}
                              className="w-full px-2 py-1 text-xs border border-blue-500 rounded bg-white dark:bg-slate-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500"
                              autoFocus
                              onKeyDown={(e) => {
                                if (e.key === 'Enter') saveInitiativeEdit();
                                if (e.key === 'Escape') cancelInitiativeEdit();
                              }}
                            />
                            <div className="flex items-center gap-1">
                              <button onClick={saveInitiativeEdit} className="p-1 text-green-600 dark:text-green-400 hover:bg-green-50 dark:hover:bg-green-900/30 rounded" title="Save">
                                <FiCheck className="h-4 w-4" />
                              </button>
                              <button onClick={cancelInitiativeEdit} className="p-1 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/30 rounded" title="Cancel">
                                <FiX className="h-4 w-4" />
                              </button>
                            </div>
                          </div>
                        ) : (
                          (() => {
                            const cellKey = `initiative-${metric.id}`;
                            const isExpanded = expandedCells.has(cellKey);
                            const text = metric.initiative || '';
                            const isLong = text.length > 60;
                            return (
                              <div className="space-y-1">
                                <div className="flex items-start gap-1">
                                  <span className={isLong && !isExpanded ? 'line-clamp-2' : ''}>{text}</span>
                                  {onUpdateInitiative && editMode && (
                                    <button
                                      onClick={() => startInitiativeEditing(metric.id, 'initiative', metric.initiative)}
                                      className="p-1 text-gray-400 hover:text-blue-600 dark:hover:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-900/30 rounded opacity-0 group-hover:opacity-100 transition-opacity flex-shrink-0"
                                      title="Edit initiative"
                                    >
                                      <FiEdit2 className="h-3 w-3" />
                                    </button>
                                  )}
                                </div>
                                {isLong && (
                                  <button
                                    onClick={() => toggleCellExpansion(cellKey)}
                                    className="text-xs text-blue-600 dark:text-blue-400 hover:underline"
                                  >
                                    {isExpanded ? 'Show less' : 'Show more'}
                                  </button>
                                )}
                              </div>
                            );
                          })()
                        )}
                      </td>
                      {/* TF Lead — hidden by default, shown with Team toggle */}
                      {showHiddenColumns && <td rowSpan={successMetrics.length} className="px-4 py-3 text-sm text-gray-700 dark:text-gray-200 border-r border-gray-200 dark:border-gray-700 t40-editable-col t40-muted-col">
                        {editingInitiativeCell?.id === metric.id && editingInitiativeCell?.field === 'tfLead' ? (
                          <div className="flex flex-col gap-2">
                            <input
                              type="text"
                              value={initiativeEditValue}
                              onChange={(e) => setInitiativeEditValue(e.target.value)}
                              className="w-full px-2 py-1 text-xs border border-blue-500 rounded bg-white dark:bg-slate-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500"
                              autoFocus
                              onKeyDown={(e) => {
                                if (e.key === 'Enter') saveInitiativeEdit();
                                if (e.key === 'Escape') cancelInitiativeEdit();
                              }}
                            />
                            <div className="flex items-center gap-1">
                              <button onClick={saveInitiativeEdit} className="p-1 text-green-600 dark:text-green-400 hover:bg-green-50 dark:hover:bg-green-900/30 rounded" title="Save">
                                <FiCheck className="h-4 w-4" />
                              </button>
                              <button onClick={cancelInitiativeEdit} className="p-1 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/30 rounded" title="Cancel">
                                <FiX className="h-4 w-4" />
                              </button>
                            </div>
                          </div>
                        ) : (
                          <div className="flex items-center gap-1">
                            <span>{metric.tfLead}</span>
                            {onUpdateInitiative && editMode && (
                              <button
                                onClick={() => startInitiativeEditing(metric.id, 'tfLead', metric.tfLead)}
                                className="p-1 text-gray-400 hover:text-blue-600 dark:hover:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-900/30 rounded opacity-0 group-hover:opacity-100 transition-opacity"
                                title="Edit TF Lead"
                              >
                                <FiEdit2 className="h-3 w-3" />
                              </button>
                            )}
                          </div>
                        )}
                      </td>}{/* end TF Lead showHiddenColumns */}
                      {/* Spillover + Initiative Phase — hidden by default */}
                      {showHiddenColumns && (
                        <>
                      <td rowSpan={successMetrics.length} className="px-4 py-3 text-sm text-gray-700 dark:text-gray-200 border-r border-gray-200 dark:border-gray-700 t40-editable-col t40-muted-col">
                        {editingInitiativeCell?.id === metric.id && editingInitiativeCell?.field === 'spillover' ? (
                          <div className="flex flex-col gap-2">
                            <select
                              value={initiativeEditValue}
                              onChange={(e) => setInitiativeEditValue(e.target.value)}
                              className="w-full px-2 py-1 text-xs border border-blue-500 rounded bg-white dark:bg-slate-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500"
                              autoFocus
                            >
                              <option value="Yes">Yes</option>
                              <option value="No">No</option>
                            </select>
                            <div className="flex items-center gap-1">
                              <button onClick={saveInitiativeEdit} className="p-1 text-green-600 dark:text-green-400 hover:bg-green-50 dark:hover:bg-green-900/30 rounded" title="Save">
                                <FiCheck className="h-4 w-4" />
                              </button>
                              <button onClick={cancelInitiativeEdit} className="p-1 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/30 rounded" title="Cancel (Esc)">
                                <FiX className="h-4 w-4" />
                              </button>
                            </div>
                          </div>
                        ) : (
                          <div className="flex items-center gap-1">
                            <span>{metric.spillover}</span>
                            {onUpdateInitiative && editMode && (
                              <button
                                onClick={() => startInitiativeEditing(metric.id, 'spillover', metric.spillover)}
                                className="p-1 text-gray-400 hover:text-blue-600 dark:hover:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-900/30 rounded opacity-0 group-hover:opacity-100 transition-opacity"
                                title="Edit spillover"
                              >
                                <FiEdit2 className="h-3 w-3" />
                              </button>
                            )}
                          </div>
                        )}
                      </td>
                      {/* Impact Tracking State - editable with dropdown */}
                      <td rowSpan={successMetrics.length} className="px-4 py-3 text-sm text-gray-700 dark:text-gray-200 border-r border-gray-200 dark:border-gray-700 t40-editable-col t40-muted-col">
                        {editingInitiativeCell?.id === metric.id && editingInitiativeCell?.field === 'impactTrackingState' ? (
                          <div className="flex flex-col gap-2">
                            <select
                              value={initiativeEditValue}
                              onChange={(e) => setInitiativeEditValue(e.target.value)}
                              className="w-full px-2 py-1 text-xs border border-blue-500 rounded bg-white dark:bg-slate-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500"
                              autoFocus
                              onKeyDown={(e) => {
                                if (e.key === 'Enter') saveInitiativeEdit();
                                if (e.key === 'Escape') cancelInitiativeEdit();
                              }}
                            >
                              <option value="Active">Active</option>
                              <option value="Discontinued">Discontinued</option>
                              <option value="Hold">Hold</option>
                            </select>
                            <div className="flex items-center gap-1">
                              <button onClick={saveInitiativeEdit} className="p-1 text-green-600 dark:text-green-400 hover:bg-green-50 dark:hover:bg-green-900/30 rounded" title="Save">
                                <FiCheck className="h-4 w-4" />
                              </button>
                              <button onClick={cancelInitiativeEdit} className="p-1 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/30 rounded" title="Cancel">
                                <FiX className="h-4 w-4" />
                              </button>
                            </div>
                          </div>
                        ) : (
                          <div className="flex items-center gap-1">
                            <span className={
                              metric.impactTrackingState === 'Active' ? 'text-green-600 dark:text-green-400' :
                              metric.impactTrackingState === 'Discontinued' ? 'text-red-600 dark:text-red-400' :
                              metric.impactTrackingState === 'Hold' ? 'text-amber-600 dark:text-amber-400' :
                              ''
                            }>
                              {metric.impactTrackingState || 'Active'}
                            </span>
                            {onUpdateInitiative && editMode && (
                              <button
                                onClick={() => startInitiativeEditing(metric.id, 'impactTrackingState', metric.impactTrackingState || 'Active')}
                                className="p-1 text-gray-400 hover:text-blue-600 dark:hover:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-900/30 rounded opacity-0 group-hover:opacity-100 transition-opacity"
                                title="Edit Impact Tracking State"
                              >
                                <FiEdit2 className="h-3 w-3" />
                              </button>
                            )}
                          </div>
                        )}
                      </td>
                      {/* Initiative Phase — dropdown */}
                      <td rowSpan={successMetrics.length} className="px-4 py-3 text-sm text-gray-700 dark:text-gray-200 border-r border-gray-200 dark:border-gray-700 t40-editable-col t40-muted-col">
                        {editingInitiativeCell?.id === metric.id && editingInitiativeCell?.field === 'initiativePhase' ? (
                          <div className="flex flex-col gap-2">
                            <select
                              value={initiativeEditValue}
                              onChange={(e) => setInitiativeEditValue(e.target.value)}
                              className="w-full px-2 py-1 text-xs border border-blue-500 rounded bg-white dark:bg-slate-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500"
                              autoFocus
                            >
                              <option value="In Ideation">Ideation</option>
                              <option value="In Execution">Execution</option>
                              <option value="In Experimentation">Experimentation</option>
                              <option value="In Rollout">In Rollout</option>
                              <option value="Rolled Out">Rolled Out</option>
                              <option value="Dropped-Off">Dropped-Off</option>
                            </select>
                            <div className="flex items-center gap-1">
                              <button onClick={saveInitiativeEdit} className="p-1 text-green-600 dark:text-green-400 hover:bg-green-50 dark:hover:bg-green-900/30 rounded" title="Save">
                                <FiCheck className="h-4 w-4" />
                              </button>
                              <button onClick={cancelInitiativeEdit} className="p-1 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/30 rounded" title="Cancel (Esc)">
                                <FiX className="h-4 w-4" />
                              </button>
                            </div>
                          </div>
                        ) : (
                          <div className="flex items-center gap-1">
                            <span>{metric.initiativePhase}</span>
                            {onUpdateInitiative && editMode && (
                              <button
                                onClick={() => startInitiativeEditing(metric.id, 'initiativePhase', metric.initiativePhase)}
                                className="p-1 text-gray-400 hover:text-blue-600 dark:hover:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-900/30 rounded opacity-0 group-hover:opacity-100 transition-opacity"
                                title="Edit phase"
                              >
                                <FiEdit2 className="h-3 w-3" />
                              </button>
                            )}
                          </div>
                        )}
                      </td>
                        </>
                      )}{/* end showHiddenColumns pipeline */}
                      {showHiddenColumns && (
                        <>
                          {/* PM - editable */}
                          <td rowSpan={successMetrics.length} className="px-4 py-3 text-sm text-gray-700 dark:text-gray-200 border-r border-gray-200 dark:border-gray-700 t40-editable-col t40-muted-col">
                            {editingInitiativeCell?.id === metric.id && editingInitiativeCell?.field === 'pm' ? (
                              <div className="flex flex-col gap-2">
                                <input
                                  type="text"
                                  value={initiativeEditValue}
                                  onChange={(e) => setInitiativeEditValue(e.target.value)}
                                  className="w-full px-2 py-1 text-xs border border-blue-500 rounded bg-white dark:bg-slate-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500"
                                  autoFocus
                                  onKeyDown={(e) => {
                                    if (e.key === 'Enter') saveInitiativeEdit();
                                    if (e.key === 'Escape') cancelInitiativeEdit();
                                  }}
                                />
                                <div className="flex items-center gap-1">
                                  <button onClick={saveInitiativeEdit} className="p-1 text-green-600 dark:text-green-400 hover:bg-green-50 dark:hover:bg-green-900/30 rounded" title="Save">
                                    <FiCheck className="h-4 w-4" />
                                  </button>
                                  <button onClick={cancelInitiativeEdit} className="p-1 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/30 rounded" title="Cancel">
                                    <FiX className="h-4 w-4" />
                                  </button>
                                </div>
                              </div>
                            ) : (
                              <div className="flex items-center gap-1">
                                <span>{metric.pm}</span>
                                {onUpdateInitiative && editMode && (
                                  <button
                                    onClick={() => startInitiativeEditing(metric.id, 'pm', metric.pm)}
                                    className="p-1 text-gray-400 hover:text-blue-600 dark:hover:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-900/30 rounded opacity-0 group-hover:opacity-100 transition-opacity"
                                    title="Edit PM"
                                  >
                                    <FiEdit2 className="h-3 w-3" />
                                  </button>
                                )}
                              </div>
                            )}
                          </td>
                          {/* PA - editable */}
                          <td rowSpan={successMetrics.length} className="px-4 py-3 text-sm text-gray-700 dark:text-gray-200 border-r border-gray-200 dark:border-gray-700 t40-editable-col t40-muted-col">
                            {editingInitiativeCell?.id === metric.id && editingInitiativeCell?.field === 'pa' ? (
                              <div className="flex flex-col gap-2">
                                <input
                                  type="text"
                                  value={initiativeEditValue}
                                  onChange={(e) => setInitiativeEditValue(e.target.value)}
                                  className="w-full px-2 py-1 text-xs border border-blue-500 rounded bg-white dark:bg-slate-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500"
                                  autoFocus
                                  onKeyDown={(e) => {
                                    if (e.key === 'Enter') saveInitiativeEdit();
                                    if (e.key === 'Escape') cancelInitiativeEdit();
                                  }}
                                />
                                <div className="flex items-center gap-1">
                                  <button onClick={saveInitiativeEdit} className="p-1 text-green-600 dark:text-green-400 hover:bg-green-50 dark:hover:bg-green-900/30 rounded" title="Save">
                                    <FiCheck className="h-4 w-4" />
                                  </button>
                                  <button onClick={cancelInitiativeEdit} className="p-1 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/30 rounded" title="Cancel">
                                    <FiX className="h-4 w-4" />
                                  </button>
                                </div>
                              </div>
                            ) : (
                              <div className="flex items-center gap-1">
                                <span>{metric.pa}</span>
                                {onUpdateInitiative && editMode && (
                                  <button
                                    onClick={() => startInitiativeEditing(metric.id, 'pa', metric.pa)}
                                    className="p-1 text-gray-400 hover:text-blue-600 dark:hover:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-900/30 rounded opacity-0 group-hover:opacity-100 transition-opacity"
                                    title="Edit PA"
                                  >
                                    <FiEdit2 className="h-3 w-3" />
                                  </button>
                                )}
                              </div>
                            )}
                          </td>
                        </>
                      )}
                    </>
                  ) : null}

                  {/* Success metric columns - one row per metric */}
                  {/* Success Metric Name - editable */}
                  <td className="relative px-4 py-3 text-sm text-gray-700 dark:text-gray-200 border-r border-gray-200 dark:border-gray-700 t40-editable-col t40-muted-col">
                    {/* Note indicator - positioned absolutely in cell corner */}
                    {sm.metricId && (
                      <MetricNoteIndicator
                        initiativeId={metric.id}
                        metricId={sm.metricId}
                        fieldName="name"
                        fieldLabel="Success Metric Name"
                        isAdmin={isAdmin}
                        onOpenModal={() => setNoteModal({
                          initiativeId: metric.id,
                          metricId: sm.metricId!,
                          fieldName: 'name',
                          fieldLabel: 'Success Metric Name',
                        })}
                      />
                    )}
                    {editingMetricCell?.initiativeId === metric.id && editingMetricCell?.metricName === sm.name && editingMetricCell?.field === 'name' ? (
                      <div className="flex flex-col gap-2">
                        <input
                          type="text"
                          value={metricEditValue}
                          onChange={(e) => setMetricEditValue(e.target.value)}
                          className="w-full px-2 py-1 text-xs border border-blue-500 rounded bg-white dark:bg-slate-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500"
                          autoFocus
                          onKeyDown={(e) => {
                            if (e.key === 'Enter') saveMetricEdit();
                            if (e.key === 'Escape') cancelMetricEdit();
                          }}
                        />
                        <div className="flex items-center gap-1">
                          <button onClick={saveMetricEdit} className="p-1 text-green-600 dark:text-green-400 hover:bg-green-50 dark:hover:bg-green-900/30 rounded" title="Save">
                            <FiCheck className="h-4 w-4" />
                          </button>
                          <button onClick={cancelMetricEdit} className="p-1 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/30 rounded" title="Cancel">
                            <FiX className="h-4 w-4" />
                          </button>
                        </div>
                      </div>
                    ) : (
                      (() => {
                        const cellKey = `metric-${metric.id}-${sm.metricId ?? sm.name}`;
                        const isExpanded = expandedCells.has(cellKey);
                        const text = sm.name || '';
                        const isLong = text.length > 80;
                        return (
                          <div className="space-y-1">
                            <div className="flex items-start gap-1 flex-wrap">
                              <span className={isLong && !isExpanded ? 'line-clamp-2' : ''}>{text}</span>
                              {onUpdateSuccessMetric && editMode && (
                                <button
                                  onClick={() => startMetricEditing(metric.id, sm.name, 'name', sm.name, sm.metricId)}
                                  className="p-1 text-gray-400 hover:text-blue-600 dark:hover:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-900/30 rounded opacity-0 group-hover:opacity-100 transition-opacity flex-shrink-0"
                                  title="Edit metric name"
                                >
                                  <FiEdit2 className="h-3 w-3" />
                                </button>
                              )}
                              {isAdmin && sm.metricId && (
                                <button
                                  onClick={() => setHistoryModal({
                                    fieldType: 'metric',
                                    initiativeId: metric.id,
                                    metricId: sm.metricId,
                                    fieldName: 'name',
                                    fieldLabel: 'Success Metric Name',
                                  })}
                                  className="p-1 text-gray-400 hover:text-purple-600 dark:hover:text-purple-400 hover:bg-purple-50 dark:hover:bg-purple-900/30 rounded opacity-0 group-hover:opacity-100 transition-opacity flex-shrink-0"
                                  title="View change history (Admin only)"
                                >
                                  <FiRotateCcw className="h-3 w-3" />
                                </button>
                              )}
                            </div>
                            {isLong && (
                              <button
                                onClick={() => toggleCellExpansion(cellKey)}
                                className="text-xs text-blue-600 dark:text-blue-400 hover:underline"
                              >
                                {isExpanded ? 'Show less' : 'Show more'}
                              </button>
                            )}
                            {/* Unit type pill — always visible; clickable for admins */}
                            {(() => {
                          const pickerKey = `${metric.id}-${sm.metricId ?? sm.name}`;
                          const UNIT_OPTIONS: { value: NonNullable<MetricDetail['unit']>; label: string; symbol: string }[] = [
                            { value: 'percentage', label: 'Percentage', symbol: '%' },
                            { value: 'number',     label: 'Number',     symbol: '#' },
                            { value: 'currency',   label: 'Currency',   symbol: '$' },
                            { value: 'duration',   label: 'Duration',   symbol: '⏱' },
                            { value: 'text',       label: 'Text',       symbol: 'T' },
                          ];
                          const current = UNIT_OPTIONS.find(o => o.value === sm.unit);
                          const pillLabel = current?.symbol ?? '?';
                          const colorMap: Record<string, string> = {
                            percentage: 'bg-blue-50 dark:bg-blue-900/30 text-blue-600 dark:text-blue-300 border-blue-200 dark:border-blue-700',
                            number:     'bg-gray-50 dark:bg-gray-800/40 text-gray-500 dark:text-gray-400 border-gray-200 dark:border-gray-600',
                            currency:   'bg-green-50 dark:bg-green-900/30 text-green-600 dark:text-green-400 border-green-200 dark:border-green-700',
                            duration:   'bg-purple-50 dark:bg-purple-900/30 text-purple-600 dark:text-purple-400 border-purple-200 dark:border-purple-700',
                            text:       'bg-orange-50 dark:bg-orange-900/30 text-orange-600 dark:text-orange-400 border-orange-200 dark:border-orange-700',
                          };
                          const pillColor = sm.unit ? (colorMap[sm.unit] ?? colorMap.number) : 'bg-gray-50 dark:bg-gray-800/40 text-gray-400 border-gray-200 dark:border-gray-600 opacity-50';
                          return (
                            <div className="relative inline-block">
                              <span
                                title={onUpdateUnitType ? `Unit type: ${current?.label ?? 'unset'} — click to change` : `Unit type: ${current?.label ?? 'unset'}`}
                                onClick={() => onUpdateUnitType && setUnitPickerKey(unitPickerKey === pickerKey ? null : pickerKey)}
                                className={`inline-flex items-center px-1 py-0 rounded text-[9px] font-bold border leading-4 select-none ${pillColor} ${onUpdateUnitType ? 'cursor-pointer hover:ring-1 hover:ring-blue-400' : ''}`}
                              >
                                {pillLabel}
                              </span>
                              {unitPickerKey === pickerKey && onUpdateUnitType && (
                                <div className="absolute left-0 top-full mt-1 w-36 bg-white dark:bg-slate-800 border border-gray-200 dark:border-slate-600 rounded-lg shadow-lg z-50 py-1 overflow-hidden">
                                  <div className="px-3 py-1 border-b border-gray-100 dark:border-slate-700">
                                    <span className="text-[9px] font-semibold text-gray-400 uppercase tracking-wider">Unit Type</span>
                                  </div>
                                  {UNIT_OPTIONS.map(opt => (
                                    <button
                                      key={opt.value}
                                      onClick={() => {
                                        setUnitPickerKey(null);
                                        onUpdateUnitType(metric.id, sm.name, opt.value, sm.metricId);
                                      }}
                                      className={`w-full flex items-center gap-2 px-3 py-1.5 text-xs transition-colors ${
                                        sm.unit === opt.value
                                          ? 'bg-blue-50 dark:bg-blue-900/30 text-blue-700 dark:text-blue-300 font-medium'
                                          : 'text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-slate-700'
                                      }`}
                                    >
                                      <span className="font-mono w-4 text-center">{opt.symbol}</span>
                                      {opt.label}
                                    </button>
                                  ))}
                                </div>
                              )}
                            </div>
                          );
                        })()}
                          </div>
                        );
                      })()
                    )}
                  </td>
                  {/* Baseline - editable with strikethrough on change */}
                  <td className="relative px-4 py-3 text-sm text-gray-700 dark:text-gray-200 border-r border-gray-200 dark:border-gray-700 t40-editable-col t40-muted-col">
                    {/* Note indicator - positioned absolutely in cell corner */}
                    {sm.metricId && (
                      <MetricNoteIndicator
                        initiativeId={metric.id}
                        metricId={sm.metricId}
                        fieldName="baseline"
                        fieldLabel="Baseline"
                        isAdmin={isAdmin}
                        onOpenModal={() => setNoteModal({
                          initiativeId: metric.id,
                          metricId: sm.metricId!,
                          fieldName: 'baseline',
                          fieldLabel: 'Baseline',
                        })}
                      />
                    )}
                    {editingMetricCell?.initiativeId === metric.id && editingMetricCell?.metricName === sm.name && editingMetricCell?.field === 'baseline' ? (
                      <div className="flex flex-col gap-2">
                        {editingMetricCell.originalValue && metricEditValue !== editingMetricCell.originalValue && (
                          <span style={{ textDecoration: 'line-through', color: '#9ca3af' }} className="text-xs">{formatMetricValue(editingMetricCell.originalValue, sm.unit)}</span>
                        )}
                        <textarea
                          rows={3}
                          value={metricEditValue}
                          onChange={(e) => setMetricEditValue(e.target.value)}
                          className="w-full px-2 py-1 text-xs border border-blue-500 rounded bg-white dark:bg-slate-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500 resize-y"
                          autoFocus
                          onKeyDown={(e) => {
                            if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) saveMetricEdit();
                            if (e.key === 'Escape') cancelMetricEdit();
                          }}
                        />
                        <div className="flex items-center gap-1">
                          <button onClick={saveMetricEdit} className="p-1 text-green-600 dark:text-green-400 hover:bg-green-50 dark:hover:bg-green-900/30 rounded" title="Save (Cmd+Enter)">
                            <FiCheck className="h-4 w-4" />
                          </button>
                          <button onClick={cancelMetricEdit} className="p-1 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/30 rounded" title="Cancel">
                            <FiX className="h-4 w-4" />
                          </button>
                        </div>
                      </div>
                    ) : (
                      <div className="flex items-start gap-1 flex-wrap">
                        {sm.originalBaseline && sm.originalBaseline !== sm.baseline ? (
                          <span className="inline-flex items-baseline gap-1 min-w-0 flex-wrap">
                            <span style={{ textDecoration: 'line-through', color: '#9ca3af' }} className="text-xs whitespace-pre-line break-words">{formatMetricValue(sm.originalBaseline, sm.unit)}</span>
                            <span style={{ whiteSpace: 'pre-line' }} className="text-orange-600 dark:text-orange-400 font-medium">{formatMetricValue(sm.baseline, sm.unit)}</span>
                          </span>
                        ) : (
                          <span style={{ whiteSpace: 'pre-line' }}>{formatMetricValue(sm.baseline, sm.unit)}</span>
                        )}
                        {sm.originalBaseline && sm.originalBaseline !== sm.baseline && (
                          <span className="inline-flex items-center px-1.5 py-0.5 text-[9px] font-medium text-orange-700 dark:text-orange-300 bg-orange-50 dark:bg-orange-900/20 rounded flex-shrink-0">
                            REVISED
                          </span>
                        )}
                        {onUpdateSuccessMetric && editMode && (
                          <button
                            onClick={() => startMetricEditing(metric.id, sm.name, 'baseline', sm.baseline, sm.metricId)}
                            className="p-1 text-gray-400 hover:text-blue-600 dark:hover:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-900/30 rounded opacity-0 group-hover:opacity-100 transition-opacity"
                            title="Edit baseline"
                          >
                            <FiEdit2 className="h-3 w-3" />
                          </button>
                        )}
                        {isAdmin && sm.metricId && (
                          <button
                            onClick={() => setHistoryModal({
                              fieldType: 'metric',
                              initiativeId: metric.id,
                              metricId: sm.metricId,
                              fieldName: 'baseline',
                              fieldLabel: 'Baseline',
                            })}
                            className="p-1 text-gray-400 hover:text-purple-600 dark:hover:text-purple-400 hover:bg-purple-50 dark:hover:bg-purple-900/30 rounded opacity-0 group-hover:opacity-100 transition-opacity"
                            title="View change history (Admin only)"
                          >
                            <FiRotateCcw className="h-3 w-3" />
                          </button>
                        )}
                      </div>
                    )}
                  </td>
                  {/* Target - editable with strikethrough on change */}
                  <td className="relative px-4 py-3 text-sm text-gray-700 dark:text-gray-200 border-r border-gray-200 dark:border-gray-700 t40-editable-col t40-muted-col">
                    {/* Note indicator - positioned absolutely in cell corner */}
                    {sm.metricId && (
                      <MetricNoteIndicator
                        initiativeId={metric.id}
                        metricId={sm.metricId}
                        fieldName="target"
                        fieldLabel="Target"
                        isAdmin={isAdmin}
                        onOpenModal={() => setNoteModal({
                          initiativeId: metric.id,
                          metricId: sm.metricId!,
                          fieldName: 'target',
                          fieldLabel: 'Target',
                        })}
                      />
                    )}
                    {editingMetricCell?.initiativeId === metric.id && editingMetricCell?.metricName === sm.name && editingMetricCell?.field === 'target' ? (
                      <div className="flex flex-col gap-2">
                        {editingMetricCell.originalValue && metricEditValue !== editingMetricCell.originalValue && (
                          <span style={{ textDecoration: 'line-through', color: '#9ca3af' }} className="text-xs">{formatMetricValue(editingMetricCell.originalValue, sm.unit)}</span>
                        )}
                        <textarea
                          rows={3}
                          value={metricEditValue}
                          onChange={(e) => setMetricEditValue(e.target.value)}
                          className="w-full px-2 py-1 text-xs border border-blue-500 rounded bg-white dark:bg-slate-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500 resize-y"
                          autoFocus
                          onKeyDown={(e) => {
                            if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) saveMetricEdit();
                            if (e.key === 'Escape') cancelMetricEdit();
                          }}
                        />
                        <div className="flex items-center gap-1">
                          <button onClick={saveMetricEdit} className="p-1 text-green-600 dark:text-green-400 hover:bg-green-50 dark:hover:bg-green-900/30 rounded" title="Save (Cmd+Enter)">
                            <FiCheck className="h-4 w-4" />
                          </button>
                          <button onClick={cancelMetricEdit} className="p-1 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/30 rounded" title="Cancel">
                            <FiX className="h-4 w-4" />
                          </button>
                        </div>
                      </div>
                    ) : (
                      (() => {
                        const cellKey = `target-${metric.id}-${sm.metricId ?? sm.name}`;
                        const isExpanded = expandedCells.has(cellKey);
                        const text = formatMetricValue(sm.target, sm.unit) || '';
                        const isLong = text.length > 60;
                        return (
                          <div className="space-y-1">
                            <div className="flex items-start gap-1 flex-wrap">
                              {sm.originalTarget && sm.originalTarget !== sm.target ? (
                                /* Pair the strikethrough + revised value in one inline unit so they
                                   always sit on the same baseline. The outer flex-wrap can only
                                   break AFTER this group (e.g. to push the REVISED badge down),
                                   never between the original and the new value. */
                                <span className="inline-flex items-baseline gap-1 min-w-0 flex-wrap">
                                  <span style={{ textDecoration: 'line-through', color: '#9ca3af' }} className="text-xs whitespace-pre-line break-words">{formatMetricValue(sm.originalTarget, sm.unit)}</span>
                                  <span className={`text-orange-600 dark:text-orange-400 font-medium whitespace-pre-line break-words ${isLong && !isExpanded ? 'line-clamp-2' : ''}`}>{text}</span>
                                </span>
                              ) : (
                                <span className={`whitespace-pre-line break-words ${isLong && !isExpanded ? 'line-clamp-2' : ''}`}>{text}</span>
                              )}
                              {sm.originalTarget && sm.originalTarget !== sm.target && (
                                <span className="inline-flex items-center px-1.5 py-0.5 text-[9px] font-medium text-orange-700 dark:text-orange-300 bg-orange-50 dark:bg-orange-900/20 rounded flex-shrink-0">
                                  REVISED
                                </span>
                              )}
                              {onUpdateSuccessMetric && editMode && (
                                <button
                                  onClick={() => startMetricEditing(metric.id, sm.name, 'target', sm.target, sm.metricId)}
                                  className="p-1 text-gray-400 hover:text-blue-600 dark:hover:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-900/30 rounded opacity-0 group-hover:opacity-100 transition-opacity flex-shrink-0"
                                  title="Edit target"
                                >
                                  <FiEdit2 className="h-3 w-3" />
                                </button>
                              )}
                              {isAdmin && sm.metricId && (
                                <button
                                  onClick={() => setHistoryModal({
                                    fieldType: 'metric',
                                    initiativeId: metric.id,
                                    metricId: sm.metricId,
                                    fieldName: 'target',
                                    fieldLabel: 'Target',
                                  })}
                                  className="p-1 text-gray-400 hover:text-purple-600 dark:hover:text-purple-400 hover:bg-purple-50 dark:hover:bg-purple-900/30 rounded opacity-0 group-hover:opacity-100 transition-opacity flex-shrink-0"
                                  title="View change history (Admin only)"
                                >
                                  <FiRotateCcw className="h-3 w-3" />
                                </button>
                              )}
                            </div>
                            {isLong && (
                              <button
                                onClick={() => toggleCellExpansion(cellKey)}
                                className="text-xs text-blue-600 dark:text-blue-400 hover:underline"
                              >
                                {isExpanded ? 'Show less' : 'Show more'}
                              </button>
                            )}
                          </div>
                        );
                      })()
                    )}
                  </td>
                  {/* Expected value - editable. Sends { expectedValue: number|null, period } to backend. */}
                  {!hideExpectedColumn && (
                  <td className="px-4 py-3 text-sm text-gray-700 dark:text-gray-200 border-r border-gray-200 dark:border-gray-700 t40-editable-col">
                    {editingMetricCell?.initiativeId === metric.id && editingMetricCell?.metricName === sm.name && editingMetricCell?.field === 'expectedValue' ? (
                      <div className="flex flex-col gap-1">
                        {editingMetricCell.originalValue && metricEditValue !== editingMetricCell.originalValue && (
                          <span style={{ textDecoration: 'line-through', color: '#9ca3af' }} className="text-xs">
                            {editingMetricCell.originalValue}
                          </span>
                        )}
                        <input
                          type="text"
                          value={metricEditValue}
                          onChange={(e) => setMetricEditValue(e.target.value)}
                          placeholder="e.g. 2.50, 23.5%, NA, TBD"
                          className="w-full px-2 py-1 text-xs border border-blue-500 rounded bg-white dark:bg-slate-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500 min-w-0"
                          autoFocus
                          onKeyDown={(e) => {
                            if (e.key === 'Enter') saveMetricEdit();
                            if (e.key === 'Escape') cancelMetricEdit();
                          }}
                        />
                        <div className="flex items-center gap-1">
                          <button onClick={saveMetricEdit} className="p-1 text-green-600 dark:text-green-400 hover:bg-green-50 dark:hover:bg-green-900/30 rounded" title="Save">
                            <FiCheck className="h-4 w-4" />
                          </button>
                          <button onClick={cancelMetricEdit} className="p-1 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/30 rounded" title="Cancel (Esc)">
                            <FiX className="h-4 w-4" />
                          </button>
                        </div>
                        <span className="text-[10px] text-gray-400 dark:text-gray-500">Leave blank to clear</span>
                      </div>
                    ) : (
                      <div className="flex items-start gap-1">
                        {latestExpectedFormatted ? (
                          <span style={{ whiteSpace: 'pre-line' }}>{latestExpectedFormatted}</span>
                        ) : (
                          <span className="text-xs italic text-gray-400 dark:text-gray-500">Yet to be updated</span>
                        )}
                        {onUpdateSuccessMetric && editMode && (
                          <button
                            onClick={() => startMetricEditing(
                              metric.id,
                              sm.name,
                              'expectedValue',
                              // Show the raw numeric value so the user edits "2.10" not "2.10%"
                              latestActual?.expectedValue != null
                                ? String(latestActual.expectedValue)
                                : latestExpectedFormatted.replace(/[%$,\s]/g, '') || '',
                              sm.metricId,
                            )}
                            className="p-1 text-gray-400 hover:text-blue-600 dark:hover:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-900/30 rounded opacity-0 group-hover:opacity-100 transition-opacity"
                            title="Edit expected value"
                          >
                            <FiEdit2 className="h-3 w-3" />
                          </button>
                        )}
                      </div>
                    )}
                  </td>
                  )}
                  {/* Historical actuals — appear LEFT of current month's Actuals when expanded */}
                  {showHistoricalActuals && historicalPeriods.map(period => {
                    const entry = sm.monthlyActuals?.find(a => a.period === period);
                    // Compute the period immediately before this historical column for MoM
                    const [hy, hm] = period.split('-').map(Number);
                    const pp = hm === 1 ? `${hy - 1}-12` : `${hy}-${String(hm - 1).padStart(2, '0')}`;
                    const prevEntry = sm.monthlyActuals?.find(a => a.period === pp);
                    return (
                      <td key={period} className="px-4 py-3 text-sm text-gray-500 dark:text-gray-400 border-r border-gray-200 dark:border-gray-700">
                        {entry?.dimensionActualsPerUrl?.primary || entry?.dimensionActualsPerUrl?.secondary ? (
                          /* ── Multiple URLs with per-URL dimensions ── */
                          <div className="flex flex-col gap-2.5" style={{ fontSize: '11px', lineHeight: '1.5' }}>
                            {/* Primary URL actuals */}
                            {entry.dimensionActualsPerUrl?.primary && (
                              <div className="flex flex-col gap-1">
                                <div className="font-semibold text-gray-500 dark:text-gray-400 text-[10px]">
                                  {sm.midasMetricUrl ? extractMidasMetricId(sm.midasMetricUrl) : 'Primary'}
                                </div>
                                {groupDimensionActuals(entry.dimensionActualsPerUrl.primary).map(({ header, rows }) => {
                                  const prevDims = prevEntry?.dimensionActualsPerUrl?.primary;
                                  return (
                                    <div key={header || 'flat'} className="ml-1">
                                      {header && (
                                        <div className="font-semibold text-gray-500 dark:text-gray-400" style={{ fontSize: '10px', letterSpacing: '0.03em' }}>
                                          {header}
                                        </div>
                                      )}
                                      <div className={header ? 'ml-1' : ''}>
                                        {rows.map(({ suffix, formatted, rawValue }) => {
                                          const prevDim = prevDims?.find(p => {
                                            const pp2 = p.label.trim().split(/\s+/);
                                            const ps = (pp2.length > 1 ? pp2.slice(1) : pp2).map(normaliseWord).join(' ');
                                            return ps === suffix;
                                          });
                                          const isPctMetric = sm.unit === 'percentage' || formatted?.endsWith('%');
                                          const normPct = (v: number) => v < 1 ? v * 100 : v;
                                          const delta = prevDim
                                            ? isPctMetric
                                              ? normPct(rawValue) - normPct(prevDim.rawValue)
                                              : prevDim.rawValue !== 0
                                                ? ((rawValue - prevDim.rawValue) / Math.abs(prevDim.rawValue)) * 100
                                                : null
                                            : null;
                                          const isPos = delta != null && delta > 0;
                                          const isNeg = delta != null && delta < 0;
                                          const isGood = lowerIsBetter ? isNeg : isPos;
                                          const isBad  = lowerIsBetter ? isPos : isNeg;
                                          return (
                                            <div key={suffix} className="flex items-baseline gap-1">
                                              <span>{suffix}: {formatted}</span>
                                              {delta != null && (
                                                <span className={`text-[9px] font-medium flex-shrink-0 ${isGood ? 'text-green-600 dark:text-green-400' : isBad ? 'text-red-500 dark:text-red-400' : 'text-gray-400'}`}>
                                                  {isGood && <FiTrendingUp className="inline h-2 w-2 mr-px" />}
                                                  {isBad && <FiTrendingDown className="inline h-2 w-2 mr-px" />}
                                                  {isPos && '+'}{delta.toFixed(1)}{isPctMetric ? 'pp' : '%'}
                                                </span>
                                              )}
                                            </div>
                                          );
                                        })}
                                      </div>
                                    </div>
                                  );
                                })}
                              </div>
                            )}
                            {/* Secondary URL actuals */}
                            {entry.dimensionActualsPerUrl?.secondary && (
                              <div className="flex flex-col gap-1">
                                <div className="font-semibold text-gray-500 dark:text-gray-400 text-[10px]">
                                  {sm.midasSecondaryUrl ? extractMidasMetricId(sm.midasSecondaryUrl) : 'Secondary'}
                                </div>
                                {groupDimensionActuals(entry.dimensionActualsPerUrl.secondary).map(({ header, rows }) => {
                                  const prevDims = prevEntry?.dimensionActualsPerUrl?.secondary;
                                  return (
                                    <div key={header || 'flat'} className="ml-1">
                                      {header && (
                                        <div className="font-semibold text-gray-500 dark:text-gray-400" style={{ fontSize: '10px', letterSpacing: '0.03em' }}>
                                          {header}
                                        </div>
                                      )}
                                      <div className={header ? 'ml-1' : ''}>
                                        {rows.map(({ suffix, formatted, rawValue }) => {
                                          const prevDim = prevDims?.find(p => {
                                            const pp2 = p.label.trim().split(/\s+/);
                                            const ps = (pp2.length > 1 ? pp2.slice(1) : pp2).map(normaliseWord).join(' ');
                                            return ps === suffix;
                                          });
                                          const isPctMetric = sm.unit === 'percentage' || formatted?.endsWith('%');
                                          const normPct = (v: number) => v < 1 ? v * 100 : v;
                                          const delta = prevDim
                                            ? isPctMetric
                                              ? normPct(rawValue) - normPct(prevDim.rawValue)
                                              : prevDim.rawValue !== 0
                                                ? ((rawValue - prevDim.rawValue) / Math.abs(prevDim.rawValue)) * 100
                                                : null
                                            : null;
                                          const isPos = delta != null && delta > 0;
                                          const isNeg = delta != null && delta < 0;
                                          const isGood = lowerIsBetter ? isNeg : isPos;
                                          const isBad  = lowerIsBetter ? isPos : isNeg;
                                          return (
                                            <div key={suffix} className="flex items-baseline gap-1">
                                              <span>{suffix}: {formatted}</span>
                                              {delta != null && (
                                                <span className={`text-[9px] font-medium flex-shrink-0 ${isGood ? 'text-green-600 dark:text-green-400' : isBad ? 'text-red-500 dark:text-red-400' : 'text-gray-400'}`}>
                                                  {isGood && <FiTrendingUp className="inline h-2 w-2 mr-px" />}
                                                  {isBad && <FiTrendingDown className="inline h-2 w-2 mr-px" />}
                                                  {isPos && '+'}{delta.toFixed(1)}{isPctMetric ? 'pp' : '%'}
                                                </span>
                                              )}
                                            </div>
                                          );
                                        })}
                                      </div>
                                    </div>
                                  );
                                })}
                              </div>
                            )}
                          </div>
                        ) : entry?.dimensionActuals?.length ? (
                          /* ── Single URL with dimensions ── */
                          <div className="flex flex-col gap-1.5" style={{ fontSize: '11px', lineHeight: '1.5' }}>
                            {groupDimensionActuals(entry.dimensionActuals).map(({ header, rows }) => {
                              const prevDims = prevEntry?.dimensionActuals;
                              return (
                                <div key={header || 'flat'}>
                                  {header && (
                                    <div className="font-semibold text-gray-500 dark:text-gray-400" style={{ fontSize: '10px', letterSpacing: '0.03em' }}>
                                      {header}
                                    </div>
                                  )}
                                  <div className={header ? 'ml-1' : ''}>
                                    {rows.map(({ suffix, formatted, rawValue }) => {
                                      const prevDim = prevDims?.find(p => {
                                        const pp2 = p.label.trim().split(/\s+/);
                                        const ps = (pp2.length > 1 ? pp2.slice(1) : pp2).map(normaliseWord).join(' ');
                                        return ps === suffix;
                                      });
                                      const isPctMetric = sm.unit === 'percentage' || formatted?.endsWith('%');
                                      const normPct = (v: number) => v < 1 ? v * 100 : v;
                                      const delta = prevDim
                                        ? isPctMetric
                                          ? normPct(rawValue) - normPct(prevDim.rawValue)
                                          : prevDim.rawValue !== 0
                                            ? ((rawValue - prevDim.rawValue) / Math.abs(prevDim.rawValue)) * 100
                                            : null
                                        : null;
                                      const isPos = delta != null && delta > 0;
                                      const isNeg = delta != null && delta < 0;
                                      const isGood = lowerIsBetter ? isNeg : isPos;
                                      const isBad  = lowerIsBetter ? isPos : isNeg;
                                      return (
                                        <div key={suffix} className="flex items-baseline gap-1">
                                          <span>{suffix}: {formatted}</span>
                                          {delta != null && (
                                            <span className={`text-[9px] font-medium flex-shrink-0 ${isGood ? 'text-green-600 dark:text-green-400' : isBad ? 'text-red-500 dark:text-red-400' : 'text-gray-400'}`}>
                                              {isGood && <FiTrendingUp className="inline h-2 w-2 mr-px" />}
                                              {isBad && <FiTrendingDown className="inline h-2 w-2 mr-px" />}
                                              {isPos && '+'}{delta.toFixed(1)}{isPctMetric ? 'pp' : '%'}
                                            </span>
                                          )}
                                        </div>
                                      );
                                    })}
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                        ) : entry ? (
                          <div className="flex flex-col gap-0.5">
                            <span>{ensureFormatted(entry.actualFormatted, entry.actualValue, sm.unit) || '—'}</span>
                            {(() => {
                              const pv = prevEntry?.actualValue;
                              const cv = entry.actualValue;
                              if (pv == null || cv == null) return null;
                              const isPctMetric = sm.unit === 'percentage';
                              const normPct = (v: number) => v < 1 ? v * 100 : v;
                              const trend = isPctMetric
                                ? normPct(cv) - normPct(pv)
                                : pv === 0 ? null : ((cv - pv) / Math.abs(pv)) * 100;
                              if (trend == null) return null;
                              const isPos = trend > 0;
                              const isNeg = trend < 0;
                              const isGood = lowerIsBetter ? isNeg : isPos;
                              const isBad  = lowerIsBetter ? isPos : isNeg;
                              return (
                                <div className="flex items-center gap-0.5" style={{ opacity: 0.65 }}>
                                  {isGood && <FiTrendingUp className="h-2.5 w-2.5 text-green-600 dark:text-green-400" />}
                                  {isBad && <FiTrendingDown className="h-2.5 w-2.5 text-red-500 dark:text-red-400" />}
                                  {!isGood && !isBad && <FiMinus className="h-2.5 w-2.5 text-gray-400" />}
                                  <span className={`text-[10px] font-medium ${
                                    isGood ? 'text-green-600 dark:text-green-400' :
                                    isBad  ? 'text-red-500 dark:text-red-400' :
                                    'text-gray-500 dark:text-gray-400'
                                  }`}>
                                    {isPos && '+'}{trend.toFixed(1)}{isPctMetric ? 'pp' : '%'}
                                  </span>
                                  <span className="text-[9px] text-gray-400 dark:text-gray-500">MoM</span>
                                </div>
                              );
                            })()}
                          </div>
                        ) : '—'}
                      </td>
                    );
                  })}
                  {/* Actuals — value + MoM trend (inline, secondary) + timestamp */}
                  {/* Manual edit: only when no Midas source is configured; available to admins and initiative owners */}
                  <td className="px-4 py-3 text-sm text-gray-700 dark:text-gray-200 border-r border-gray-200 dark:border-gray-700">
                    {canEdit && !sm.midasMetricUrl?.startsWith('https://') && !normaliseMidasDimensions(sm.midasDimensions).dimensions.length &&
                     editingMetricCell?.initiativeId === metric.id && editingMetricCell?.metricName === sm.name && editingMetricCell?.field === 'actualValue' ? (
                      <div className="flex flex-col gap-2">
                        <input
                          type="text"
                          value={metricEditValue}
                          onChange={(e) => setMetricEditValue(e.target.value)}
                          placeholder="e.g. 2.50, 23.5%, NA, TBD"
                          className="w-full px-2 py-1 text-xs border border-blue-500 rounded bg-white dark:bg-slate-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500 min-w-0"
                          autoFocus
                          onKeyDown={(e) => {
                            if (e.key === 'Enter') saveMetricEdit();
                            if (e.key === 'Escape') cancelMetricEdit();
                          }}
                        />
                        <div className="flex items-center gap-1">
                          <button onClick={saveMetricEdit} className="p-1 text-green-600 dark:text-green-400 hover:bg-green-50 dark:hover:bg-green-900/30 rounded" title="Save">
                            <FiCheck className="h-4 w-4" />
                          </button>
                          <button onClick={cancelMetricEdit} className="p-1 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/30 rounded" title="Cancel (Esc)">
                            <FiX className="h-4 w-4" />
                          </button>
                        </div>
                        <span className="text-[10px] text-gray-400 dark:text-gray-500">Leave it blank to clear</span>
                      </div>
                    ) : latestActual?.dimensionActualsPerUrl?.primary || latestActual?.dimensionActualsPerUrl?.secondary ? (
                      /* ── Multiple URLs with per-URL dimensions ── */
                      <div className="flex flex-col gap-2.5" style={{ fontSize: '11px', lineHeight: '1.5' }}>
                        {/* Primary URL actuals */}
                        {latestActual.dimensionActualsPerUrl?.primary && (
                          <div className="flex flex-col gap-1">
                            <div className="font-semibold text-gray-600 dark:text-gray-300 text-[10px]">
                              {sm.midasMetricUrl ? extractMidasMetricId(sm.midasMetricUrl) : 'Primary'}
                            </div>
                            {groupDimensionActuals(latestActual.dimensionActualsPerUrl.primary).map(({ header, rows }) => {
                              const prevDims = prevActual?.dimensionActualsPerUrl?.primary;
                              return (
                                <div key={header || 'flat'} className="ml-1">
                                  {header && (
                                    <div className="font-semibold text-gray-600 dark:text-gray-300" style={{ fontSize: '10px', letterSpacing: '0.03em' }}>
                                      {header}
                                    </div>
                                  )}
                                  <div className={header ? 'ml-1' : ''}>
                                    {rows.map(({ suffix, formatted, rawValue }) => {
                                      const prevDim = prevDims?.find(p => {
                                        const pp = p.label.trim().split(/\s+/);
                                        const ps = (pp.length > 1 ? pp.slice(1) : pp).map(normaliseWord).join(' ');
                                        return ps === suffix;
                                      });
                                      const isPctMetric = sm.unit === 'percentage' || formatted?.endsWith('%');
                                      const normPct = (v: number) => v < 1 ? v * 100 : v;
                                      const delta = prevDim
                                        ? isPctMetric
                                          ? normPct(rawValue) - normPct(prevDim.rawValue)
                                          : prevDim.rawValue !== 0
                                            ? ((rawValue - prevDim.rawValue) / Math.abs(prevDim.rawValue)) * 100
                                            : null
                                        : null;
                                      const isPos = delta != null && delta > 0;
                                      const isNeg = delta != null && delta < 0;
                                      const isGood = lowerIsBetter ? isNeg : isPos;
                                      const isBad  = lowerIsBetter ? isPos : isNeg;
                                      return (
                                        <div key={suffix} className="flex items-baseline gap-1">
                                          <span className="text-gray-700 dark:text-gray-200">{suffix}: {formatted}</span>
                                          {delta != null && (
                                            <span className={`text-[9px] font-medium flex-shrink-0 ${
                                              isGood ? 'text-green-600 dark:text-green-400' :
                                              isBad  ? 'text-red-500 dark:text-red-400' :
                                              'text-gray-400'
                                            }`}>
                                              {isGood && <FiTrendingUp className="inline h-2 w-2 mr-px" />}
                                              {isBad && <FiTrendingDown className="inline h-2 w-2 mr-px" />}
                                              {isPos && '+'}{delta.toFixed(1)}{isPctMetric ? 'pp' : '%'}
                                            </span>
                                          )}
                                        </div>
                                      );
                                    })}
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                        )}
                        {/* Secondary URL actuals */}
                        {latestActual.dimensionActualsPerUrl?.secondary && (
                          <div className="flex flex-col gap-1">
                            <div className="font-semibold text-gray-600 dark:text-gray-300 text-[10px]">
                              {sm.midasSecondaryUrl ? extractMidasMetricId(sm.midasSecondaryUrl) : 'Secondary'}
                            </div>
                            {groupDimensionActuals(latestActual.dimensionActualsPerUrl.secondary).map(({ header, rows }) => {
                              const prevDims = prevActual?.dimensionActualsPerUrl?.secondary;
                              return (
                                <div key={header || 'flat'} className="ml-1">
                                  {header && (
                                    <div className="font-semibold text-gray-600 dark:text-gray-300" style={{ fontSize: '10px', letterSpacing: '0.03em' }}>
                                      {header}
                                    </div>
                                  )}
                                  <div className={header ? 'ml-1' : ''}>
                                    {rows.map(({ suffix, formatted, rawValue }) => {
                                      const prevDim = prevDims?.find(p => {
                                        const pp = p.label.trim().split(/\s+/);
                                        const ps = (pp.length > 1 ? pp.slice(1) : pp).map(normaliseWord).join(' ');
                                        return ps === suffix;
                                      });
                                      const isPctMetric = sm.unit === 'percentage' || formatted?.endsWith('%');
                                      const normPct = (v: number) => v < 1 ? v * 100 : v;
                                      const delta = prevDim
                                        ? isPctMetric
                                          ? normPct(rawValue) - normPct(prevDim.rawValue)
                                          : prevDim.rawValue !== 0
                                            ? ((rawValue - prevDim.rawValue) / Math.abs(prevDim.rawValue)) * 100
                                            : null
                                        : null;
                                      const isPos = delta != null && delta > 0;
                                      const isNeg = delta != null && delta < 0;
                                      const isGood = lowerIsBetter ? isNeg : isPos;
                                      const isBad  = lowerIsBetter ? isPos : isNeg;
                                      return (
                                        <div key={suffix} className="flex items-baseline gap-1">
                                          <span className="text-gray-700 dark:text-gray-200">{suffix}: {formatted}</span>
                                          {delta != null && (
                                            <span className={`text-[9px] font-medium flex-shrink-0 ${
                                              isGood ? 'text-green-600 dark:text-green-400' :
                                              isBad  ? 'text-red-500 dark:text-red-400' :
                                              'text-gray-400'
                                            }`}>
                                              {isGood && <FiTrendingUp className="inline h-2 w-2 mr-px" />}
                                              {isBad && <FiTrendingDown className="inline h-2 w-2 mr-px" />}
                                              {isPos && '+'}{delta.toFixed(1)}{isPctMetric ? 'pp' : '%'}
                                            </span>
                                          )}
                                        </div>
                                      );
                                    })}
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                        )}
                        {/* Timestamp */}
                        {(() => {
                          const frozenTs = actualsTimestamps.get(`${metric.id}_${sm.name}`);
                          return frozenTs ? (
                            <span className="inline-flex items-center gap-0.5 text-[9px] text-gray-400 dark:text-gray-500 cursor-help" title={`Actuals last refreshed: ${formatFullDateTime(frozenTs)}`}>
                              <FiClock className="h-2.5 w-2.5" />
                              <span>{formatRelativeTime(frozenTs)}</span>
                            </span>
                          ) : null;
                        })()}
                      </div>
                    ) : latestDims?.length ? (
                      /* ── Single URL Multi-dimension: grouped display with inline MoM ── */
                      <div className="flex flex-col gap-1.5" style={{ fontSize: '11px', lineHeight: '1.5' }}>
                        {groupDimensionActuals(latestDims).map(({ header, rows }) => {
                          const prevDims = prevDimsFallback;
                          return (
                            <div key={header || 'flat'}>
                              {header && (
                                <div className="font-semibold text-gray-600 dark:text-gray-300" style={{ fontSize: '10px', letterSpacing: '0.03em' }}>
                                  {header}
                                </div>
                              )}
                              <div className={header ? 'ml-1' : ''}>
                                {rows.map(({ suffix, formatted, rawValue }) => {
                                  const prevDim = prevDims?.find(p => {
                                    const pp = p.label.trim().split(/\s+/);
                                    const ps = (pp.length > 1 ? pp.slice(1) : pp).map(normaliseWord).join(' ');
                                    return ps === suffix;
                                  });
                                  // Treat as percentage if unit is set OR if the dim values themselves carry a % sign
                                  const isPctMetric = sm.unit === 'percentage' || formatted?.endsWith('%');
                                  const normPct = (v: number) => v < 1 ? v * 100 : v;
                                  const delta = prevDim
                                    ? isPctMetric
                                      ? normPct(rawValue) - normPct(prevDim.rawValue)
                                      : prevDim.rawValue !== 0
                                        ? ((rawValue - prevDim.rawValue) / Math.abs(prevDim.rawValue)) * 100
                                        : null
                                    : null;
                                  const isPos = delta != null && delta > 0;
                                  const isNeg = delta != null && delta < 0;
                                  const isGood = lowerIsBetter ? isNeg : isPos;
                                  const isBad  = lowerIsBetter ? isPos : isNeg;
                                  return (
                                    <div key={suffix} className="flex items-baseline gap-1">
                                      <span className="text-gray-700 dark:text-gray-200">{suffix}: {formatted}</span>
                                      {delta != null && (
                                        <span className={`text-[9px] font-medium flex-shrink-0 ${
                                          isGood ? 'text-green-600 dark:text-green-400' :
                                          isBad  ? 'text-red-500 dark:text-red-400' :
                                          'text-gray-400'
                                        }`}>
                                          {isGood && <FiTrendingUp className="inline h-2 w-2 mr-px" />}
                                          {isBad && <FiTrendingDown className="inline h-2 w-2 mr-px" />}
                                          {isPos && '+'}{delta.toFixed(1)}{isPctMetric ? 'pp' : '%'}
                                        </span>
                                      )}
                                    </div>
                                  );
                                })}
                              </div>
                            </div>
                          );
                        })}
                        {/* Edit button + Timestamp for manually-entered multi-dim actuals */}
                        <div className="flex items-center gap-1">
                          {canEdit && editMode && !sm.midasMetricUrl?.startsWith('https://') && !normaliseMidasDimensions(sm.midasDimensions).dimensions.length && (
                            <button
                              onClick={() => startMetricEditing(
                                metric.id, sm.name, 'actualValue',
                                latestActual?.actualFormatted ?? '',
                                sm.metricId,
                              )}
                              className="p-0.5 text-blue-500 hover:text-blue-600 dark:text-blue-400 dark:hover:text-blue-300 rounded transition-colors"
                              title="Edit actual value"
                            >
                              <FiEdit2 className="h-3 w-3" />
                            </button>
                          )}
                          {(() => {
                            const frozenTs = actualsTimestamps.get(`${metric.id}_${sm.name}`);
                            return frozenTs ? (
                              <span className="inline-flex items-center gap-0.5 text-[9px] text-gray-400 dark:text-gray-500 cursor-help" title={`Actuals last refreshed: ${formatFullDateTime(frozenTs)}`}>
                                <FiClock className="h-2.5 w-2.5" />
                                <span>{formatRelativeTime(frozenTs)}</span>
                              </span>
                            ) : null;
                          })()}
                        </div>
                      </div>
                    ) : latestActualFormatted ? (
                      <div className="flex flex-col gap-0.5">
                        <div className="flex items-center gap-1.5">
                          <span className="font-medium">{latestActualFormatted}</span>
                          {canEdit && editMode && !sm.midasMetricUrl?.startsWith('https://') && !normaliseMidasDimensions(sm.midasDimensions).dimensions.length && (
                            <button
                              onClick={() => startMetricEditing(
                                metric.id, sm.name, 'actualValue',
                                latestActual?.actualValue != null ? String(latestActual.actualValue) : '',
                                sm.metricId,
                              )}
                              className="p-0.5 text-blue-500 hover:text-blue-600 dark:text-blue-400 dark:hover:text-blue-300 rounded transition-colors"
                              title="Edit actual value"
                            >
                              <FiEdit2 className="h-3 w-3" />
                            </button>
                          )}
                          {isAdmin && sm.metricId && (
                            <button
                              onClick={() => setHistoryModal({
                                fieldType: 'actual',
                                initiativeId: metric.id,
                                metricId: sm.metricId,
                                period: cycle.lastCompletePeriod,
                                fieldName: 'actual_value',
                                fieldLabel: 'Actuals',
                              })}
                              className="p-0.5 text-gray-400 hover:text-purple-600 dark:hover:text-purple-400 hover:bg-purple-50 dark:hover:bg-purple-900/30 rounded transition-colors"
                              title="View change history (Admin only)"
                            >
                              <FiRotateCcw className="h-3 w-3" />
                            </button>
                          )}
                          {(() => {
                            const frozenTs = actualsTimestamps.get(`${metric.id}_${sm.name}`);
                            return frozenTs ? (
                              <span
                                className="inline-flex items-center gap-0.5 text-[10px] text-gray-500 dark:text-gray-400 cursor-help"
                                title={`Actuals last refreshed: ${formatFullDateTime(frozenTs)}`}
                              >
                                <FiClock className="h-3 w-3" />
                                <span>{formatRelativeTime(frozenTs)}</span>
                              </span>
                            ) : null;
                          })()}
                        </div>
                        {/* MoM trend — single-value only (per-dimension MoM is rendered inline above) */}
                        {(() => {
                          // ── Path A: already rendered inline in the grouped block above ──────────────────
                          if (latestDims && latestDims.length > 0) return null;

                          // ── Path B: single-value MoM ───────────────────
                          const pv = prevActual?.actualValue;
                          const cv = latestActual?.actualValue;
                          if (pv == null || cv == null) return null;
                          const isPctMetric = sm.unit === 'percentage';
                          const normPct = (v: number) => v < 1 ? v * 100 : v;
                          const trend = isPctMetric
                            ? normPct(cv) - normPct(pv)
                            : pv === 0 ? null : ((cv - pv) / Math.abs(pv)) * 100;
                          if (trend == null) return null;
                          const isPos = trend > 0;
                          const isNeg = trend < 0;
                          const isGood = lowerIsBetter ? isNeg : isPos;
                          const isBad  = lowerIsBetter ? isPos : isNeg;
                          return (
                            <div className="flex items-center gap-0.5" style={{ opacity: 0.65 }}>
                              {isGood && <FiTrendingUp className="h-2.5 w-2.5 text-green-600 dark:text-green-400" />}
                              {isBad && <FiTrendingDown className="h-2.5 w-2.5 text-red-500 dark:text-red-400" />}
                              {!isGood && !isBad && <FiMinus className="h-2.5 w-2.5 text-gray-400" />}
                              <span className={`text-[10px] font-medium ${
                                isGood ? 'text-green-600 dark:text-green-400' :
                                isBad  ? 'text-red-500 dark:text-red-400' :
                                'text-gray-500 dark:text-gray-400'
                              }`}>
                                {isPos && '+'}{trend.toFixed(1)}{isPctMetric ? 'pp' : '%'}
                              </span>
                              <span className="text-[9px] text-gray-400 dark:text-gray-500">MoM</span>
                            </div>
                          );
                        })()}
                      </div>
                    ) : (
                      <div className="flex items-center gap-1">
                        <span className="text-xs italic text-gray-400 dark:text-gray-500">Yet to be updated</span>
                        {canEdit && editMode && !sm.midasMetricUrl?.startsWith('https://') && !normaliseMidasDimensions(sm.midasDimensions).dimensions.length && (
                          <button
                            onClick={() => startMetricEditing(metric.id, sm.name, 'actualValue', '', sm.metricId)}
                            className="p-0.5 text-blue-500 hover:text-blue-600 dark:text-blue-400 dark:hover:text-blue-300 rounded transition-colors"
                            title="Enter actual value"
                          >
                            <FiEdit2 className="h-3 w-3" />
                          </button>
                        )}
                        {isAdmin && sm.metricId && (
                          <button
                            onClick={() => setHistoryModal({
                              fieldType: 'actual',
                              initiativeId: metric.id,
                              metricId: sm.metricId,
                              period: cycle.lastCompletePeriod,
                              fieldName: 'actual_value',
                              fieldLabel: 'Actuals',
                            })}
                            className="p-0.5 text-gray-400 hover:text-purple-600 dark:hover:text-purple-400 hover:bg-purple-50 dark:hover:bg-purple-900/30 rounded transition-colors"
                            title="View change history (Admin only)"
                          >
                            <FiRotateCcw className="h-3 w-3" />
                          </button>
                        )}
                      </div>
                    )}
                  </td>

                  {/* Midas URL — per-metric row */}
                  <td className="px-4 py-3 text-sm border-r border-gray-200 dark:border-gray-700">
                    {(() => {
                      const { dimensions: smDims, dimensionFilters: smFilters } = normaliseMidasDimensions(sm.midasDimensions);
                      const activeFilters = Object.entries(smFilters);
                      return smDims.length > 0 ? (
                        editingMetricCell?.initiativeId === metric.id && editingMetricCell?.metricName === sm.name && editingMetricCell?.field === 'midasUrls' ? (
                          <div className="flex flex-col gap-2">
                            <div>
                              <label className="text-xs font-medium text-gray-700 dark:text-gray-300 block mb-1">Primary Midas URL</label>
                              <input
                                type="text"
                                value={primaryUrlEditValue}
                                onChange={(e) => setPrimaryUrlEditValue(e.target.value)}
                                placeholder="https://metrics.example.com/metrics/..."
                                className="w-full px-2 py-1 text-xs border border-blue-500 rounded bg-white dark:bg-slate-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500 min-w-0"
                                autoFocus
                              />
                            </div>
                            <div>
                              <label className="text-xs font-medium text-gray-700 dark:text-gray-300 block mb-1">Secondary Midas URL</label>
                              <input
                                type="text"
                                value={secondaryUrlEditValue}
                                onChange={(e) => setSecondaryUrlEditValue(e.target.value)}
                                placeholder="https://metrics.example.com/metrics/..."
                                className="w-full px-2 py-1 text-xs border border-blue-500 rounded bg-white dark:bg-slate-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500 min-w-0"
                                onKeyDown={(e) => {
                                  if (e.key === 'Enter') saveMetricEdit();
                                  if (e.key === 'Escape') cancelMetricEdit();
                                }}
                              />
                            </div>
                            <div className="flex items-center gap-1">
                              <button onClick={saveMetricEdit} className="p-1 text-green-600 dark:text-green-400 hover:bg-green-50 dark:hover:bg-green-900/30 rounded" title="Save">
                                <FiCheck className="h-4 w-4" />
                              </button>
                              <button onClick={cancelMetricEdit} className="p-1 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/30 rounded" title="Cancel">
                                <FiX className="h-4 w-4" />
                              </button>
                            </div>
                          </div>
                        ) : editingMetricCell?.initiativeId === metric.id && editingMetricCell?.metricName === sm.name && editingMetricCell?.field === 'midasMetricUrl' ? (
                          <div className="flex flex-col gap-2">
                            <input
                              type="text"
                              value={metricEditValue}
                              onChange={(e) => setMetricEditValue(e.target.value)}
                              placeholder="https://metrics.example.com/metrics/..."
                              className="w-full px-2 py-1 text-xs border border-blue-500 rounded bg-white dark:bg-slate-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500 min-w-0"
                              autoFocus
                              onKeyDown={(e) => {
                                if (e.key === 'Enter') saveMetricEdit();
                                if (e.key === 'Escape') cancelMetricEdit();
                              }}
                            />
                            <div className="flex items-center gap-1">
                              <button onClick={saveMetricEdit} className="p-1 text-green-600 dark:text-green-400 hover:bg-green-50 dark:hover:bg-green-900/30 rounded" title="Save">
                                <FiCheck className="h-4 w-4" />
                              </button>
                              <button onClick={cancelMetricEdit} className="p-1 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/30 rounded" title="Cancel">
                                <FiX className="h-4 w-4" />
                              </button>
                            </div>
                          </div>
                        ) : (
                          /* Multi-dimensional — show Midas URLs; dim config accessible via pencil on hover */
                          <div className="flex flex-col gap-1">
                        {/* Show both URLs if multiple URLs enabled, otherwise just primary */}
                        {sm.allowMultipleMidasUrls || (sm.metricId && optimisticToggles.get(sm.metricId)) ? (
                          <>
                            {/* Multiple URLs mode - show both */}
                            <div className="flex items-center gap-0.5">
                              {sm.midasMetricUrl?.startsWith('https://') ? (
                                <a
                                  href={sm.midasMetricUrl}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="inline-flex items-center gap-0.5 text-[11px] text-blue-600 dark:text-blue-400 hover:text-blue-800 dark:hover:text-blue-200 hover:underline transition-colors w-fit"
                                  title={[
                                    'View live metric in Midas URL 1',
                                    `Dimensions: ${smDims.map(d => d.key).join(', ')}`,
                                    ...activeFilters.map(([k, v]) => `Filter: ${k} = ${Array.isArray(v) ? v.join(', ') : v}`),
                                  ].join('\n')}
                                >
                                  <span>Midas URL 1</span>
                                  <FiExternalLink className="h-2.5 w-2.5 flex-shrink-0" />
                                </a>
                              ) : (
                                <span className="text-[11px] text-gray-400 dark:text-gray-500 italic">No Midas URL 1</span>
                              )}
                            </div>
                            <div className="flex items-center gap-0.5">
                              {sm.midasSecondaryUrl?.startsWith('https://') ? (
                                <a
                                  href={sm.midasSecondaryUrl}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="inline-flex items-center gap-0.5 text-[11px] text-purple-600 dark:text-purple-400 hover:text-purple-800 dark:hover:text-purple-200 hover:underline transition-colors w-fit"
                                  title={[
                                    'View live metric in Midas URL 2',
                                    `Dimensions: ${smDims.map(d => d.key).join(', ')}`,
                                    ...activeFilters.map(([k, v]) => `Filter: ${k} = ${Array.isArray(v) ? v.join(', ') : v}`),
                                  ].join('\n')}
                                >
                                  <span>Midas URL 2</span>
                                  <FiExternalLink className="h-2.5 w-2.5 flex-shrink-0" />
                                </a>
                              ) : (
                                <span className="text-[11px] text-gray-400 dark:text-gray-500 italic">No Midas URL 2</span>
                              )}
                            </div>
                            {/* Small dot indicating dimensions are configured */}
                            <span
                              className="h-1.5 w-1.5 rounded-full bg-indigo-400 dark:bg-indigo-500 flex-shrink-0"
                              title={`${smDims.length} dimension${smDims.length === 1 ? '' : 's'} configured${activeFilters.length > 0 ? ` · ${activeFilters.length} filter${activeFilters.length === 1 ? '' : 's'}` : ''}`}
                            />
                          </>
                        ) : (
                          <div className="flex items-center gap-0.5">
                            {sm.midasMetricUrl?.startsWith('https://') ? (
                              <a
                                href={sm.midasMetricUrl}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="inline-flex items-center gap-0.5 text-[11px] text-blue-600 dark:text-blue-400 hover:text-blue-800 dark:hover:text-blue-200 hover:underline transition-colors"
                                title={[
                                  'View live metric in Midas',
                                  `Dimensions: ${smDims.map(d => d.key).join(', ')}`,
                                  ...activeFilters.map(([k, v]) => `Filter: ${k} = ${Array.isArray(v) ? v.join(', ') : v}`),
                                ].join('\n')}
                              >
                                <span>Midas</span>
                                <FiExternalLink className="h-2.5 w-2.5 flex-shrink-0" />
                              </a>
                            ) : (
                              <span className="inline-flex items-center gap-0.5 text-[11px] text-blue-600 dark:text-blue-400">
                                <FiExternalLink className="h-2.5 w-2.5 flex-shrink-0" />
                                <span>Midas</span>
                              </span>
                            )}
                            {/* Small dot indicating dimensions are configured */}
                            <span
                              className="h-1.5 w-1.5 rounded-full bg-indigo-400 dark:bg-indigo-500 flex-shrink-0"
                              title={`${smDims.length} dimension${smDims.length === 1 ? '' : 's'} configured${activeFilters.length > 0 ? ` · ${activeFilters.length} filter${activeFilters.length === 1 ? '' : 's'}` : ''}`}
                            />
                          </div>
                        )}
                        {/* Edit buttons on hover */}
                        <div className="flex flex-col gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                          {onUpdateSuccessMetric && editMode && (
                            <>
                              <button
                                onClick={() => {
                                  const isMultiUrl = sm.allowMultipleMidasUrls || (sm.metricId && optimisticToggles.get(sm.metricId));
                                  if (isMultiUrl) {
                                    startMetricEditing(metric.id, sm.name, 'midasUrls', sm.midasMetricUrl || '', sm.metricId, sm.midasSecondaryUrl || '');
                                  } else {
                                    startMetricEditing(metric.id, sm.name, 'midasMetricUrl', sm.midasMetricUrl || '', sm.metricId);
                                  }
                                }}
                                className="p-0.5 text-gray-400 hover:text-blue-600 dark:hover:text-blue-400 rounded w-fit"
                                title={sm.allowMultipleMidasUrls || (sm.metricId && optimisticToggles.get(sm.metricId)) ? 'Edit Midas URLs' : 'Edit Midas URL'}
                              >
                                <FiEdit2 className="h-2.5 w-2.5" />
                              </button>
                              <button
                                onClick={() => setDimensionsModal({
                                  initiativeId: metric.id,
                                  metricId: sm.metricId!,
                                  metricName: sm.name,
                                  midasMetricUrl: sm.midasMetricUrl ?? undefined,
                                  midasSecondaryUrl: sm.midasSecondaryUrl ?? undefined,
                                  allowMultipleMidasUrls: sm.allowMultipleMidasUrls ?? false,
                                  initialDimensions: smDims,
                                  initialDimensionFilters: smFilters,
                                  midasDimensionsPerUrl: sm.midasDimensionsPerUrl,
                                })}
                                className="p-0.5 text-gray-400 hover:text-purple-600 dark:hover:text-purple-400 rounded w-fit"
                                title={`Edit dimensions (${smDims.length} configured)`}
                              >
                                <FiLayers className="h-2.5 w-2.5" />
                              </button>
                            </>
                          )}
                          {isAdmin && editMode && sm.metricId && (
                            <button
                              onClick={() => handleToggleMultipleMidasUrls(metric.id, sm.metricId!)}
                              className="p-0.5 text-gray-400 hover:text-indigo-600 dark:hover:text-indigo-400 rounded w-fit"
                              title={sm.allowMultipleMidasUrls ? 'Disable multiple Midas URLs' : 'Enable multiple Midas URLs'}
                            >
                              <FiToggleLeft className="h-2.5 w-2.5" />
                            </button>
                          )}
                        </div>
                      </div>
                        )
                      ) : editingMetricCell?.initiativeId === metric.id && editingMetricCell?.metricName === sm.name && editingMetricCell?.field === 'midasUrls' ? (
                      <div className="flex flex-col gap-2">
                        <div>
                          <label className="text-xs font-medium text-gray-700 dark:text-gray-300 block mb-1">Primary Midas URL</label>
                          <input
                            type="text"
                            value={primaryUrlEditValue}
                            onChange={(e) => setPrimaryUrlEditValue(e.target.value)}
                            placeholder="https://metrics.example.com/metrics/..."
                            className="w-full px-2 py-1 text-xs border border-blue-500 rounded bg-white dark:bg-slate-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500 min-w-0"
                            autoFocus
                          />
                        </div>
                        <div>
                          <label className="text-xs font-medium text-gray-700 dark:text-gray-300 block mb-1">Secondary Midas URL</label>
                          <input
                            type="text"
                            value={secondaryUrlEditValue}
                            onChange={(e) => setSecondaryUrlEditValue(e.target.value)}
                            placeholder="https://metrics.example.com/metrics/..."
                            className="w-full px-2 py-1 text-xs border border-blue-500 rounded bg-white dark:bg-slate-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500 min-w-0"
                            onKeyDown={(e) => {
                              if (e.key === 'Enter') saveMetricEdit();
                              if (e.key === 'Escape') cancelMetricEdit();
                            }}
                          />
                        </div>
                        <div className="flex items-center gap-1">
                          <button onClick={saveMetricEdit} className="p-1 text-green-600 dark:text-green-400 hover:bg-green-50 dark:hover:bg-green-900/30 rounded" title="Save">
                            <FiCheck className="h-4 w-4" />
                          </button>
                          <button onClick={cancelMetricEdit} className="p-1 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/30 rounded" title="Cancel">
                            <FiX className="h-4 w-4" />
                          </button>
                        </div>
                      </div>
                    ) : editingMetricCell?.initiativeId === metric.id && editingMetricCell?.metricName === sm.name && editingMetricCell?.field === 'midasMetricUrl' ? (
                      <div className="flex flex-col gap-2">
                        <input
                          type="text"
                          value={metricEditValue}
                          onChange={(e) => setMetricEditValue(e.target.value)}
                          placeholder="https://metrics.example.com/metrics/..."
                          className="w-full px-2 py-1 text-xs border border-blue-500 rounded bg-white dark:bg-slate-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500 min-w-0"
                          autoFocus
                          onKeyDown={(e) => {
                            if (e.key === 'Enter') saveMetricEdit();
                            if (e.key === 'Escape') cancelMetricEdit();
                          }}
                        />
                        <div className="flex items-center gap-1">
                          <button onClick={saveMetricEdit} className="p-1 text-green-600 dark:text-green-400 hover:bg-green-50 dark:hover:bg-green-900/30 rounded" title="Save">
                            <FiCheck className="h-4 w-4" />
                          </button>
                          <button onClick={cancelMetricEdit} className="p-1 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/30 rounded" title="Cancel">
                            <FiX className="h-4 w-4" />
                          </button>
                        </div>
                      </div>
                    ) : sm.midasMetricUrl?.startsWith('https://') || sm.allowMultipleMidasUrls || (sm.metricId && optimisticToggles.get(sm.metricId)) ? (
                      <div className="flex flex-col gap-1">
                        {/* Single URL mode (old representation) */}
                        {!sm.allowMultipleMidasUrls && !(sm.metricId && optimisticToggles.get(sm.metricId)) && sm.midasMetricUrl?.startsWith('https://') ? (
                          <div className="flex items-center gap-0.5">
                            {sm.midasMetricUrl?.startsWith('https://') ? (
                              <a
                                href={sm.midasMetricUrl}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="inline-flex items-center gap-0.5 text-[11px] text-blue-600 dark:text-blue-400 hover:text-blue-800 dark:hover:text-blue-200 hover:underline transition-colors w-fit"
                                title="View live metric in Midas"
                              >
                                <span>Midas</span>
                                <FiExternalLink className="h-2.5 w-2.5 flex-shrink-0" />
                              </a>
                            ) : (
                              <span className="text-[11px] text-gray-400 dark:text-gray-500 italic">No URL configured</span>
                            )}
                          </div>
                        ) : (
                          <>
                            {/* Multiple URLs mode - show both */}
                            <div className="flex items-center gap-0.5">
                              {sm.midasMetricUrl?.startsWith('https://') ? (
                                <a
                                  href={sm.midasMetricUrl}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="inline-flex items-center gap-0.5 text-[11px] text-blue-600 dark:text-blue-400 hover:text-blue-800 dark:hover:text-blue-200 hover:underline transition-colors w-fit"
                                  title="View live metric in Midas URL 1"
                                >
                                  <span>Midas URL 1</span>
                                  <FiExternalLink className="h-2.5 w-2.5 flex-shrink-0" />
                                </a>
                              ) : (
                                <span className="text-[11px] text-gray-400 dark:text-gray-500 italic">No Midas URL 1</span>
                              )}
                            </div>
                            <div className="flex items-center gap-0.5">
                              {sm.midasSecondaryUrl?.startsWith('https://') ? (
                                <a
                                  href={sm.midasSecondaryUrl}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="inline-flex items-center gap-0.5 text-[11px] text-purple-600 dark:text-purple-400 hover:text-purple-800 dark:hover:text-purple-200 hover:underline transition-colors w-fit"
                                  title="View live metric in Midas URL 2"
                                >
                                  <span>Midas URL 2</span>
                                  <FiExternalLink className="h-2.5 w-2.5 flex-shrink-0" />
                                </a>
                              ) : (
                                <span className="text-[11px] text-gray-400 dark:text-gray-500 italic">No Midas URL 2</span>
                              )}
                            </div>
                          </>
                        )}
                        {/* Edit buttons on hover */}
                        <div className="flex flex-col gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                          {onUpdateSuccessMetric && editMode && (
                            <>
                              <button
                                onClick={() => {
                                  const isMultiUrl = sm.allowMultipleMidasUrls || (sm.metricId && optimisticToggles.get(sm.metricId));
                                  if (isMultiUrl) {
                                    startMetricEditing(metric.id, sm.name, 'midasUrls', sm.midasMetricUrl || '', sm.metricId, sm.midasSecondaryUrl || '');
                                  } else {
                                    startMetricEditing(metric.id, sm.name, 'midasMetricUrl', sm.midasMetricUrl || '', sm.metricId);
                                  }
                                }}
                                className="p-0.5 text-gray-400 hover:text-blue-600 dark:hover:text-blue-400 rounded w-fit"
                                title={sm.allowMultipleMidasUrls || (sm.metricId && optimisticToggles.get(sm.metricId)) ? 'Edit Midas URLs' : 'Edit Midas URL'}
                              >
                                <FiEdit2 className="h-2.5 w-2.5" />
                              </button>
                              <button
                                onClick={() => setDimensionsModal({
                                  initiativeId: metric.id,
                                  metricId: sm.metricId!,
                                  metricName: sm.name,
                                  midasMetricUrl: sm.midasMetricUrl ?? undefined,
                                  midasSecondaryUrl: sm.midasSecondaryUrl ?? undefined,
                                  allowMultipleMidasUrls: sm.allowMultipleMidasUrls ?? false,
                                  initialDimensions: [],
                                  midasDimensionsPerUrl: sm.midasDimensionsPerUrl,
                                })}
                                className="p-0.5 text-gray-400 hover:text-purple-600 dark:hover:text-purple-400 rounded w-fit"
                                title="Convert to multi-dimensional metric"
                              >
                                <FiLayers className="h-2.5 w-2.5" />
                              </button>
                            </>
                          )}
                          {isAdmin && editMode && sm.metricId && (
                            <button
                              onClick={() => handleToggleMultipleMidasUrls(metric.id, sm.metricId!)}
                              className="p-0.5 text-gray-400 hover:text-indigo-600 dark:hover:text-indigo-400 rounded w-fit"
                              title={sm.allowMultipleMidasUrls ? 'Disable multiple Midas URLs' : 'Enable multiple Midas URLs'}
                            >
                              <FiToggleLeft className="h-2.5 w-2.5" />
                            </button>
                          )}
                        </div>
                        {isAdmin && sm.metricId && (
                          <button
                            onClick={() => setHistoryModal({
                              fieldType: 'metric',
                              initiativeId: metric.id,
                              metricId: sm.metricId,
                              fieldName: 'midas_metric_url',
                              fieldLabel: 'Midas URL',
                            })}
                            className="p-0.5 text-gray-400 hover:text-purple-600 dark:hover:text-purple-400 rounded w-fit opacity-0 group-hover:opacity-100 transition-opacity"
                            title="View change history (Admin only)"
                          >
                            <FiClock className="h-2.5 w-2.5" />
                          </button>
                        )}
                      </div>
                    ) : onUpdateSuccessMetric && editMode ? (
                      <div className="flex flex-col gap-1">
                        <div className="flex items-center gap-1.5">
                          <button
                            onClick={() => startMetricEditing(metric.id, sm.name, 'midasMetricUrl', '', sm.metricId)}
                            className="inline-flex items-center gap-1 text-[10px] text-gray-400 dark:text-gray-500 hover:text-blue-600 dark:hover:text-blue-400 opacity-0 group-hover:opacity-100 transition-opacity w-fit"
                            title="Link a Midas metric URL"
                          >
                            <FiExternalLink className="h-2.5 w-2.5" />
                            <span>+ Link Midas</span>
                          </button>
                          {(sm.allowMultipleMidasUrls || (sm.metricId && optimisticToggles.get(sm.metricId))) && (
                            <span className="inline-flex items-center px-1.5 py-0.5 text-[8px] font-bold bg-indigo-100 dark:bg-indigo-900/40 text-indigo-700 dark:text-indigo-300 rounded-full whitespace-nowrap">
                              ⚡ Multi
                            </span>
                          )}
                        </div>
                        {isAdmin && sm.metricId && (
                          <button
                            onClick={() => handleToggleMultipleMidasUrls(metric.id, sm.metricId!)}
                            className="p-0.5 text-gray-400 hover:text-indigo-600 dark:hover:text-indigo-400 rounded opacity-0 group-hover:opacity-100 transition-opacity w-fit"
                            title={sm.allowMultipleMidasUrls ? 'Disable multiple Midas URLs' : 'Enable multiple Midas URLs'}
                          >
                            <FiToggleLeft className="h-2.5 w-2.5" />
                          </button>
                        )}
                      </div>
                    ) : null;
                    })()}
                  </td>
                  {/* Impact columns — only show in first row */}
                  {smIdx === 0 ? (
                    <>
                      <td rowSpan={successMetrics.length} className="px-4 py-3 text-sm border-r border-gray-200 dark:border-gray-700 overflow-hidden">
                        {editingCell?.id === metric.id && editingCell?.field === 'impactHealthFlag' ? (
                          <div className="flex flex-col gap-2">
                            <select
                              value={editValue}
                              onChange={(e) => setEditValue(e.target.value)}
                              className="w-full px-2 py-1 text-xs border border-blue-500 rounded bg-white dark:bg-slate-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500"
                              autoFocus
                            >
                              <option value="Achieved">Achieved</option>
                              <option value="On Track">On Track</option>
                              <option value="At Risk">At Risk</option>
                              <option value="Impact WIP">Impact WIP</option>
                              <option value="Not Launched">Not Launched</option>
                            </select>
                            <div className="flex items-center gap-1">
                              <button onClick={saveEdit} className="p-1 text-green-600 dark:text-green-400 hover:bg-green-50 dark:hover:bg-green-900/30 rounded" title="Save">
                                <FiCheck className="h-4 w-4" />
                              </button>
                              <button onClick={cancelEdit} className="p-1 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/30 rounded" title="Cancel (Esc)">
                                <FiX className="h-4 w-4" />
                              </button>
                            </div>
                          </div>
                        ) : (
                          <div className="flex items-center gap-2">
                            {getStatusBadge(metric.impactHealthFlag)}
                            {onUpdateMetric && editMode && (
                              <button
                                onClick={() => startEditing(metric.id, 'impactHealthFlag', metric.impactHealthFlag ?? 'Impact WIP')}
                                className="p-1 text-gray-400 hover:text-blue-600 dark:hover:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-900/30 rounded opacity-0 group-hover:opacity-100 transition-opacity"
                                title="Edit status"
                              >
                                <FiEdit2 className="h-3 w-3" />
                              </button>
                            )}
                            {isAdmin && (
                              <button
                                onClick={() => setHistoryModal({
                                  fieldType: 'initiative',
                                  initiativeId: metric.id,
                                  fieldName: 'impact_health_flag',
                                  fieldLabel: 'Impact Health Flag',
                                })}
                                className="p-1 text-gray-400 hover:text-purple-600 dark:hover:text-purple-400 hover:bg-purple-50 dark:hover:bg-purple-900/30 rounded opacity-0 group-hover:opacity-100 transition-opacity"
                                title="View change history (Admin only)"
                              >
                                <FiRotateCcw className="h-3 w-3" />
                              </button>
                            )}
                          </div>
                        )}
                      </td>
                      <td rowSpan={successMetrics.length} className="px-4 py-3 text-sm text-gray-700 dark:text-gray-200 border-r border-gray-200 dark:border-gray-700" style={{ width: '100%', minWidth: '300px' }}>
                        {editingCell?.id === metric.id && editingCell?.field === 'impactSummary' ? (
                          /* Larger textarea for editing long summaries */
                          <div className="flex flex-col gap-2">
                            <textarea
                              value={editValue}
                              onChange={(e) => setEditValue(e.target.value)}
                              rows={6}
                              className="w-full px-2 py-1.5 text-xs border border-blue-500 rounded bg-white dark:bg-slate-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500 resize-y min-h-[100px]"
                              autoFocus
                              onKeyDown={(e) => {
                                if (e.key === 'Enter' && e.ctrlKey) saveEdit();
                                if (e.key === 'Escape') cancelEdit();
                              }}
                              placeholder="Enter impact summary..."
                            />
                            <div className="flex items-center gap-2">
                              <span className="text-[10px] text-gray-400">Ctrl+Enter to save, Esc to cancel</span>
                              <div className="flex-1" />
                              <button onClick={saveEdit} className="p-1 text-green-600 dark:text-green-400 hover:bg-green-50 dark:hover:bg-green-900/30 rounded" title="Save">
                                <FiCheck className="h-4 w-4" />
                              </button>
                              <button onClick={cancelEdit} className="p-1 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/30 rounded" title="Cancel (Esc)">
                                <FiX className="h-4 w-4" />
                              </button>
                            </div>
                          </div>
                        ) : (
                          <DynamicImpactSummary
                            text={metric.impactSummary ?? ''}
                            isExpanded={expandedSummaries.has(metric.id)}
                            onToggle={() => setExpandedSummaries(prev => {
                              const next = new Set(prev);
                              if (prev.has(metric.id)) next.delete(metric.id); else next.add(metric.id);
                              return next;
                            })}
                            showEditBtn={!!(onUpdateMetric && editMode)}
                            onStartEdit={() => startEditing(metric.id, 'impactSummary', metric.impactSummary ?? '')}
                            showHistoryBtn={isAdmin}
                            onHistory={() => setHistoryModal({
                              fieldType: 'initiative',
                              initiativeId: metric.id,
                              fieldName: 'impact_summary',
                              fieldLabel: 'Impact Summary',
                            })}
                            emptyNode={
                              <div
                                className={`text-xs leading-relaxed italic ${(onUpdateMetric && editMode) ? 'cursor-pointer transition-colors' : ''}`}
                                style={{ color: '#c1c9d4' }}
                                onClick={(onUpdateMetric && editMode) ? () => startEditing(metric.id, 'impactSummary', '') : undefined}
                                title={(onUpdateMetric && editMode) ? 'Click to add an impact summary' : undefined}
                              >
                                <p className="font-medium not-italic mb-1.5" style={{ color: '#c1c9d4' }}>Provide concise context covering:</p>
                                <p className="mt-1"><span className="font-medium not-italic">Achieved / On Track:</span> provide the high level updates and way forward to meet EOY target.</p>
                                <p className="mt-1.5"><span className="font-medium not-italic">At Risk:</span></p>
                                <p className="pl-4 mt-0.5">• <span className="not-italic font-medium">Reason for gaps:</span> Key barriers (e.g., dependency delays, reprioritization, slower adoption)</p>
                                <p className="pl-4 mt-0.5">• <span className="not-italic font-medium">Recovery actions:</span> Planned or ongoing steps to close the gap before year-end</p>
                                <p className="pl-4 mt-0.5">• <span className="not-italic font-medium">EOY outlook:</span> Is achieving ≥80% of the target still feasible?</p>
                                <p className="mt-1.5"><span className="font-medium not-italic">Impact WIP:</span> Provide timelines on impact availability</p>
                                <p className="mt-1"><span className="font-medium not-italic">Not Launched:</span> Provide timelines on product rollout and impact realisation kick-off</p>
                              </div>
                            }
                          />
                        )}
                      </td>
                    </>
                  ) : null}
                </tr>
                </Fragment>
              );});
            })}
          </tbody>
        </table>
      </div>
    </div>

    {/* DimensionsModal — admin multi-dimensional Midas configuration */}
    {dimensionsModal && (
      <DimensionsModal
        open={!!dimensionsModal}
        onClose={() => setDimensionsModal(null)}
        initiativeId={dimensionsModal.initiativeId}
        metricId={dimensionsModal.metricId}
        metricName={dimensionsModal.metricName}
        midasMetricUrl={dimensionsModal.midasMetricUrl}
        midasSecondaryUrl={dimensionsModal.midasSecondaryUrl}
        allowMultipleMidasUrls={dimensionsModal.allowMultipleMidasUrls}
        initialDimensions={dimensionsModal.initialDimensions}
        initialDimensionFilters={dimensionsModal.initialDimensionFilters}
        midasDimensionsPerUrl={dimensionsModal.midasDimensionsPerUrl}
      />
    )}

    {/* History Modal — Admin only */}
    {historyModal && (
      <FieldHistoryModal
        isOpen={!!historyModal}
        onClose={() => setHistoryModal(null)}
        fieldType={historyModal.fieldType}
        initiativeId={historyModal.initiativeId}
        metricId={historyModal.metricId}
        period={historyModal.period}
        fieldName={historyModal.fieldName}
        fieldLabel={historyModal.fieldLabel}
      />
    )}

    {/* Cell Note Modal — All users can view, admins can edit (except in historical view) */}
    {noteModal && (
      <CellNoteModal
        isOpen={!!noteModal}
        onClose={() => setNoteModal(null)}
        initiativeId={noteModal.initiativeId}
        metricId={noteModal.metricId}
        fieldName={noteModal.fieldName}
        fieldLabel={noteModal.fieldLabel}
        isAdmin={isAdmin && !isHistoricalView}
      />
    )}


    {toggleConfirmDialog && (
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 dark:bg-black/70">
        <div className="bg-white dark:bg-slate-800 rounded-lg shadow-lg p-6 max-w-md w-full mx-4">
          <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-3">
            {toggleConfirmDialog.newValue ? 'Enable' : 'Disable'} Multiple Midas URLs
          </h3>
          <p className="text-sm text-gray-600 dark:text-gray-300 mb-4">
            Are you sure you want to <strong>{toggleConfirmDialog.newValue ? 'enable' : 'disable'}</strong> multiple Midas URLs for <strong>"{toggleConfirmDialog.metricName}"</strong>?
          </p>
          {toggleConfirmDialog.newValue && (
            <p className="text-sm text-blue-600 dark:text-blue-400 bg-blue-50 dark:bg-blue-900/20 p-3 rounded mb-4">
              ℹ️ Once enabled, initiative owners will be able to add and manage a secondary Midas URL for this metric.
            </p>
          )}
          <div className="flex gap-3 justify-end">
            <button
              onClick={() => setToggleConfirmDialog(null)}
              disabled={isTogglingMidas}
              className="px-4 py-2 text-sm font-medium border border-gray-300 dark:border-gray-600 rounded-lg text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-slate-700 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              Cancel
            </button>
            <button
              onClick={confirmToggleMidas}
              disabled={isTogglingMidas}
              className={`px-4 py-2 text-sm font-medium rounded-lg text-white ${
                toggleConfirmDialog.newValue
                  ? 'bg-green-600 hover:bg-green-700 dark:bg-green-700 dark:hover:bg-green-600'
                  : 'bg-red-600 hover:bg-red-700 dark:bg-red-700 dark:hover:bg-red-600'
              } disabled:opacity-50 disabled:cursor-not-allowed`}
            >
              {isTogglingMidas ? 'Processing...' : (toggleConfirmDialog.newValue ? 'Enable' : 'Disable')}
            </button>
          </div>
        </div>
      </div>
    )}
  </>
  );
};

import { FC, useState, useCallback, useRef, useEffect, useMemo } from 'react';
import { getBaseUrl } from '@helpers/utilsHelper';
import { createPortal } from 'react-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { FiX, FiCamera, FiPlusCircle, FiClock, FiList, FiLoader, FiCheck, FiEdit2, FiBarChart2, FiSettings, FiUserCheck, FiExternalLink, FiBell, FiAlertCircle, FiSend, FiChevronDown, FiRefreshCw, FiTrash2, FiPlus, FiBook } from 'react-icons/fi';
import { message } from '@duxton-web/ui';
import {
  top40Service,
  CreateCycleRequest,
  SnapshotSummary,
  ReportingCycle,
  MomStatEntry,
  DataProgressEntry,
  transformInitiative,
  normalizeTimestamp,
  NotificationTemplate,
  ReknewSystemPrompt,
  ReknewDocument,
} from '@services/top40Service';
import type { Metric } from './MetricsTable';
import { useReportingCycle } from '@hooks/useReportingCycle';
import { MonthlyRefreshAlert } from './MonthlyRefreshAlert';
import { TemplateEditor } from './TemplateEditor';

const HALF_YEAR_OPTIONS = [
  { label: 'H1 2026 (Jan–Jun 2026)', half: 'H1' as const, year: 2026, startMonth: '2026-01', endMonth: '2026-06' },
  { label: 'H2 2026 (Jul–Dec 2026)', half: 'H2' as const, year: 2026, startMonth: '2026-07', endMonth: '2026-12' },
  { label: 'H1 2027 (Jan–Jun 2027)', half: 'H1' as const, year: 2027, startMonth: '2027-01', endMonth: '2027-06' },
];

const AOP_VERTICALS = ['ACE', 'Ads', 'Ecomm/Mart', 'Express', 'GFin', 'Mobility', 'Others'];

/** Get AOP years based on reporting cycle. Returns [currentYear, nextYear] */
function getAopYears(cycle: ReportingCycle | null): [number, number] {
  const currentYear = cycle?.year ?? new Date().getFullYear();
  return [currentYear, currentYear + 1];
}

const FLAG_COLORS: Record<string, string> = {
  Achieved:       '#16a34a',
  'On Track':     '#059669',
  'At Risk':      '#d97706',
  'Target Missed': '#dc2626',
  'Impact WIP':   '#ea580c',
  'Not Launched': '#9ca3af',
  'Not Filled':   '#e2e8f0',
};

const snapshotTypeLabel: Record<SnapshotSummary['snapshotType'], string> = {
  biweekly_2nd: '2nd (Monthly reset)',
  biweekly_16th: '16th (Mid-month)',
  monthly_28th: '28th (Month close)',
  manual: 'Manual',
};

function formatSnapshotDate(dateStr: string): string {
  const normalized = normalizeTimestamp(dateStr);

  // Check if this is a date-only string (YYYY-MM-DD) without time
  const isDateOnly = /^\d{4}-\d{2}-\d{2}$/.test(normalized);

  if (isDateOnly) {
    // For date-only strings, interpret as Singapore timezone to avoid UTC midnight -> 8AM issue
    const [year, month, day] = normalized.split('-').map(Number);
    const date = new Date(year, month - 1, day, 0, 0, 0);

    if (Number.isNaN(date.getTime())) {
      console.warn('Invalid snapshot date:', dateStr);
      return 'Invalid Date';
    }

    return `${date.toLocaleString('en-SG', {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    })  } SGT`;
  }

  // For full timestamps, parse normally with timezone
  const date = new Date(normalized);

  if (Number.isNaN(date.getTime())) {
    console.warn('Invalid snapshot date after normalization:', dateStr);
    return 'Invalid Date';
  }

  return `${date.toLocaleString('en-SG', {
    timeZone: 'Asia/Singapore',
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })} SGT`;
}

function formatPeriodLabel(period: string | undefined | null): string {
  if (!period || !period.includes('-')) return period ?? '—';
  const [y, m] = period.split('-');
  const date = new Date(Number(y), Number(m) - 1, 1);
  return date.toLocaleString('en-US', { month: 'short', year: '2-digit' });
}

function formatPeriodFull(period: string | undefined | null): string {
  if (!period || !period.includes('-')) return period ?? '—';
  const [y, m] = period.split('-');
  const date = new Date(Number(y), Number(m) - 1, 1);
  return date.toLocaleString('en-US', { month: 'long', year: 'numeric' });
}

// ─── Tabs ───────────────────────────────────────────────────────────────────

type Tab = 'snapshots' | 'mom-health' | 'data-progress' | 'deadlines' | 'aop-config' | 'cycles' | 'configure-reknew';

interface TabConfig {
  id: Tab;
  label: string;
  icon: React.ReactNode;
}

const TABS: TabConfig[] = [
  { id: 'snapshots', label: 'Overview', icon: <FiList className="h-4 w-4" /> },
  { id: 'mom-health', label: 'Health Status', icon: <FiBarChart2 className="h-4 w-4" /> },
  { id: 'data-progress', label: 'Compliance', icon: <FiUserCheck className="h-4 w-4" /> },
  { id: 'deadlines', label: 'Notifications', icon: <FiBell className="h-4 w-4" /> },
  { id: 'aop-config', label: 'AOP Config', icon: <FiSettings className="h-4 w-4" /> },
  { id: 'cycles', label: 'Reporting Cycles', icon: <FiClock className="h-4 w-4" /> },
  { id: 'configure-reknew', label: 'Configure Re-knew', icon: <img src="/images/ask-re-knew_bot_icon.png" alt="" className="h-4 w-4 rounded-full" /> },
];

// ─── AOP Flags Table ─────────────────────────────────────────────────────────

const AopFlagsTable: FC = () => {
  const queryClient = useQueryClient();
  const { cycle } = useReportingCycle();
  const [currentYear, nextYear] = getAopYears(cycle);

  const [editingVerticalsId, setEditingVerticalsId] = useState<number | null>(null);
  const [editVerticals, setEditVerticals] = useState<string[]>([]);
  const [togglingId, setTogglingId] = useState<number | null>(null);
  const [togglingFutureId, setTogglingFutureId] = useState<number | null>(null);
  const [savingVerticalsId, setSavingVerticalsId] = useState<number | null>(null);

  const { data: initiatives = [], isLoading } = useQuery<Metric[]>({
    queryKey: ['top40-initiatives-aop'],
    queryFn: async () => {
      const json = await top40Service.fetchInitiatives();
      return (json as any[]).map(transformInitiative);
    },
  });

  // Set current year AOP impact level
  const toggleAopMutation = useMutation({
    mutationFn: ({ id, newValue }: { id: number; newValue: 'AOP Critical' | 'AOP Relevant' | 'No AOP Impact' }) =>
      top40Service.updateInitiative(id, { aopImpact: newValue }),
    onMutate: async ({ id, newValue }) => {
      await queryClient.cancelQueries({ queryKey: ['top40-initiatives-aop'] });
      const previousInitiatives = queryClient.getQueryData<Metric[]>(['top40-initiatives-aop']);
      queryClient.setQueryData<Metric[]>(['top40-initiatives-aop'], (prev = []) =>
        prev.map(i => i.id === id ? { ...i, aopImpact: newValue } : i)
      );
      return { previousInitiatives };
    },
    onError: (err, _variables, context) => {
      if (context?.previousInitiatives) {
        queryClient.setQueryData(['top40-initiatives-aop'], context.previousInitiatives);
      }
      message.error(err instanceof Error ? err.message : 'Failed to update AOP flag');
    },
    onSuccess: (response, { id }) => {
      if (response?.data) {
        const updatedInitiative = transformInitiative(response.data);
        queryClient.setQueryData<Metric[]>(['top40-initiatives-aop'], (prev = []) =>
          prev.map(i => i.id === id ? updatedInitiative : i)
        );
        queryClient.invalidateQueries({ queryKey: ['top40-initiatives'] });
      } else {
        queryClient.invalidateQueries({ queryKey: ['top40-initiatives-aop'] });
        queryClient.invalidateQueries({ queryKey: ['top40-initiatives'] });
      }
    },
  });

  // Set future years AOP impact level
  const toggleAopFutureMutation = useMutation({
    mutationFn: ({ id, newValue }: { id: number; newValue: 'AOP Critical' | 'AOP Relevant' | 'No AOP Impact' }) =>
      top40Service.updateInitiative(id, { aopFutureImpact: newValue }),
    onMutate: async ({ id, newValue }) => {
      await queryClient.cancelQueries({ queryKey: ['top40-initiatives-aop'] });
      const previousInitiatives = queryClient.getQueryData<Metric[]>(['top40-initiatives-aop']);
      queryClient.setQueryData<Metric[]>(['top40-initiatives-aop'], (prev = []) =>
        prev.map(i => i.id === id ? { ...i, aopFutureImpact: newValue } : i)
      );
      return { previousInitiatives };
    },
    onError: (err, _variables, context) => {
      if (context?.previousInitiatives) {
        queryClient.setQueryData(['top40-initiatives-aop'], context.previousInitiatives);
      }
      message.error(err instanceof Error ? err.message : 'Failed to update AOP future flag');
    },
    onSuccess: (response, { id }) => {
      if (response?.data) {
        const updatedInitiative = transformInitiative(response.data);
        queryClient.setQueryData<Metric[]>(['top40-initiatives-aop'], (prev = []) =>
          prev.map(i => i.id === id ? updatedInitiative : i)
        );
        queryClient.invalidateQueries({ queryKey: ['top40-initiatives'] });
      } else {
        queryClient.invalidateQueries({ queryKey: ['top40-initiatives-aop'] });
        queryClient.invalidateQueries({ queryKey: ['top40-initiatives'] });
      }
    },
  });

  const setAopImpact = useCallback((m: Metric, newValue: 'AOP Critical' | 'AOP Relevant' | 'No AOP Impact') => {
    setTogglingId(m.id);
    toggleAopMutation.mutate({ id: m.id, newValue }, {
      onSettled: () => setTogglingId(null),
    });
  }, [toggleAopMutation]);

  const setAopFutureImpact = useCallback((m: Metric, newValue: 'AOP Critical' | 'AOP Relevant' | 'No AOP Impact') => {
    setTogglingFutureId(m.id);
    toggleAopFutureMutation.mutate({ id: m.id, newValue }, {
      onSettled: () => setTogglingFutureId(null),
    });
  }, [toggleAopFutureMutation]);

  // Save verticals mutation (shared for both years)
  const saveVerticalsMutation = useMutation({
    mutationFn: ({ id, verticals }: { id: number; verticals: string[] }) =>
      top40Service.updateInitiative(id, { aopVerticals: verticals }),
    onMutate: async ({ id, verticals }) => {
      await queryClient.cancelQueries({ queryKey: ['top40-initiatives-aop'] });
      const previousInitiatives = queryClient.getQueryData<Metric[]>(['top40-initiatives-aop']);
      queryClient.setQueryData<Metric[]>(['top40-initiatives-aop'], (prev = []) =>
        prev.map(i => i.id === id ? { ...i, aopVerticals: verticals } : i)
      );
      return { previousInitiatives };
    },
    onError: (err, _variables, context) => {
      if (context?.previousInitiatives) {
        queryClient.setQueryData(['top40-initiatives-aop'], context.previousInitiatives);
      }
      message.error(err instanceof Error ? err.message : 'Failed to update verticals');
    },
    onSuccess: (response, { id }) => {
      if (response?.data) {
        const updatedInitiative = transformInitiative(response.data);
        queryClient.setQueryData<Metric[]>(['top40-initiatives-aop'], (prev = []) =>
          prev.map(i => i.id === id ? updatedInitiative : i)
        );
        queryClient.invalidateQueries({ queryKey: ['top40-initiatives'] });
        message.success(`Verticals updated for "${updatedInitiative.initiative}"`);
      } else {
        queryClient.invalidateQueries({ queryKey: ['top40-initiatives-aop'] });
        queryClient.invalidateQueries({ queryKey: ['top40-initiatives'] });
      }
      setEditingVerticalsId(null);
    },
  });

  const openVerticalsEdit = useCallback((m: Metric) => {
    setEditingVerticalsId(m.id);
    setEditVerticals(m.aopVerticals ?? []);
  }, []);

  const cancelVerticalsEdit = useCallback(() => {
    setEditingVerticalsId(null);
    setEditVerticals([]);
  }, []);

  const saveVerticals = useCallback((m: Metric) => {
    setSavingVerticalsId(m.id);
    saveVerticalsMutation.mutate({ id: m.id, verticals: editVerticals }, {
      onSettled: () => setSavingVerticalsId(null),
    });
  }, [editVerticals, saveVerticalsMutation]);

  if (isLoading) return <p className="text-sm text-gray-400 italic">Loading initiatives…</p>;

  return (
    <div className="overflow-x-auto">
      <table className="text-sm border-collapse" style={{ tableLayout: 'fixed', width: '100%' }}>
        <thead>
          <tr className="border-b border-gray-200 dark:border-slate-700">
            <th className="text-left py-2 px-3 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide" style={{ width: '35%' }}>Initiative</th>
            <th className="text-left py-2 px-3 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide" style={{ width: '13%' }}>AOP {currentYear}</th>
            <th className="text-left py-2 px-3 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide" style={{ width: '13%' }}>AOP {nextYear}+</th>
            <th className="text-left py-2 px-3 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide" style={{ width: '39%' }}>Business Vertical</th>
          </tr>
        </thead>
        <tbody>
          {initiatives.map(m => (
            <tr key={m.id} className="border-b border-gray-100 dark:border-slate-700/50 hover:bg-gray-50 dark:hover:bg-slate-700/30">
                <td className="py-2.5 px-3 text-gray-800 dark:text-gray-200 truncate" title={m.initiative}>
                  {m.initiative}
                </td>
                <td className="py-2.5 px-3">
                  {togglingId === m.id ? (
                    <span className="text-xs text-gray-400 italic">Saving…</span>
                  ) : (
                    <select
                      value={m.aopImpact ?? 'No AOP Impact'}
                      onChange={(e) => setAopImpact(m, e.target.value as 'AOP Critical' | 'AOP Relevant' | 'No AOP Impact')}
                      className="text-xs border border-gray-200 dark:border-slate-600 rounded px-2 py-1 bg-white dark:bg-slate-700 text-gray-700 dark:text-gray-200 focus:outline-none focus:ring-1 focus:ring-indigo-500 w-full"
                    >
                      <option value="AOP Critical">Critical</option>
                      <option value="AOP Relevant">Relevant</option>
                      <option value="No AOP Impact">No Impact</option>
                    </select>
                  )}
                </td>
                <td className="py-2.5 px-3">
                  {togglingFutureId === m.id ? (
                    <span className="text-xs text-gray-400 italic">Saving…</span>
                  ) : (
                    <select
                      value={m.aopFutureImpact ?? 'No AOP Impact'}
                      onChange={(e) => setAopFutureImpact(m, e.target.value as 'AOP Critical' | 'AOP Relevant' | 'No AOP Impact')}
                      className="text-xs border border-gray-200 dark:border-slate-600 rounded px-2 py-1 bg-white dark:bg-slate-700 text-gray-700 dark:text-gray-200 focus:outline-none focus:ring-1 focus:ring-indigo-500 w-full"
                    >
                      <option value="AOP Critical">Critical</option>
                      <option value="AOP Relevant">Relevant</option>
                      <option value="No AOP Impact">No Impact</option>
                    </select>
                  )}
                </td>
                <td className="py-2.5 px-3">
                  {editingVerticalsId === m.id ? (
                    <div className="flex flex-col gap-3">
                      <div className="flex flex-wrap gap-1.5">
                        {AOP_VERTICALS.map(v => {
                          const selected = editVerticals.includes(v);
                          return (
                            <button
                              key={v}
                              onClick={() => setEditVerticals(prev =>
                                prev.includes(v) ? prev.filter(x => x !== v) : [...prev, v]
                              )}
                              className="px-3 py-1.5 text-xs rounded-full font-medium border transition-all"
                              style={selected
                                ? { background: '#4f46e5', color: '#ffffff', borderColor: '#4f46e5' }
                                : { background: 'transparent', color: '#6b7280', borderColor: '#d1d5db' }
                              }
                            >
                              {selected && <FiCheck className="inline h-3 w-3 mr-0.5 -mt-0.5" />}
                              {v}
                            </button>
                          );
                        })}
                      </div>
                      <div className="flex items-center gap-2">
                        <button
                          onClick={() => saveVerticals(m)}
                          disabled={savingVerticalsId === m.id}
                          className="px-3 py-1.5 text-xs font-medium text-gray-700 hover:text-gray-900 dark:text-gray-300 dark:hover:text-gray-100 border border-gray-300 dark:border-gray-600 rounded hover:bg-gray-50 dark:hover:bg-slate-700 transition-colors disabled:opacity-50"
                        >
                          {savingVerticalsId === m.id ? 'Saving…' : 'Save'}
                        </button>
                        <button
                          onClick={cancelVerticalsEdit}
                          className="px-3 py-1.5 text-xs font-medium text-gray-700 hover:text-gray-900 dark:text-gray-300 dark:hover:text-gray-100 border border-gray-300 dark:border-gray-600 rounded hover:bg-gray-50 dark:hover:bg-slate-700 transition-colors"
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="flex items-center gap-2">
                      <span className="text-xs text-gray-500 dark:text-gray-400">
                        {m.aopVerticals && m.aopVerticals.length > 0
                          ? m.aopVerticals.join(', ')
                          : <span className="italic text-gray-300 dark:text-gray-600">—</span>
                        }
                      </span>
                      <button
                        onClick={() => openVerticalsEdit(m)}
                        className="p-0.5 text-gray-400 hover:text-indigo-600 dark:hover:text-indigo-400 rounded"
                        title="Edit verticals"
                      >
                        <FiEdit2 className="h-3 w-3" />
                      </button>
                    </div>
                  )}
                </td>
              </tr>
            ))}
        </tbody>
      </table>
    </div>
  );
};

// ─── MoM Health Status chart ──────────────────────────────────────────────────

const MomHealthChart: FC<{ cycleId: number }> = ({ cycleId }) => {
  const { data, isLoading, error } = useQuery<MomStatEntry[]>({
    queryKey: ['top40-mom-stats', cycleId],
    queryFn: () => top40Service.fetchMomStats(cycleId),
    enabled: cycleId > 0,
  });

  if (isLoading) {
    return (
      <div className="flex items-center gap-2 text-sm text-gray-400 py-6 justify-center">
        <FiLoader className="animate-spin h-4 w-4" /> Loading MoM data…
      </div>
    );
  }

  if (error || !data || data.length === 0) {
    return (
      <p className="text-sm text-gray-400 dark:text-gray-500 italic text-center py-6">
        {error ? 'Failed to load MoM stats. Please try again.' : 'No data available yet for this cycle.'}
      </p>
    );
  }

  // Show all initiatives including Not Launched and Not Filled
  const segments: { key: string; label: string }[] = [
    { key: 'achieved', label: 'Achieved' },
    { key: 'onTrack', label: 'On Track' },
    { key: 'atRisk', label: 'At Risk' },
    { key: 'targetMissed', label: 'Target Missed' },
    { key: 'impactWIP', label: 'Impact WIP' },
    { key: 'notLaunched', label: 'Not Launched' },
    { key: 'notFilled', label: 'Not Filled' },
  ];

  // Show only last 6 months
  const recentData = data.slice(-6);

  // Calculate summary stats from most recent snapshot
  const latestSnapshot = recentData[recentData.length - 1];
  const totalCount = latestSnapshot?.total ?? 0;

  // Helper to format period as "Jan '26" instead of "Jan 26"
  function formatMonthLabel(entry: MomStatEntry): string {
    // Use period if available, otherwise fall back to snapshotDate
    const dateStr = entry.period || entry.snapshotDate;

    if (!dateStr) {
      return '—';
    }

    // Parse the date (format could be 'YYYY-MM' or 'YYYY-MM-DD')
    const parts = dateStr.split('-');
    if (parts.length < 2) return dateStr;

    const year = Number(parts[0]);
    const month = Number(parts[1]);
    const date = new Date(year, month - 1, 1);
    const monthName = date.toLocaleString('en-US', { month: 'short' });
    const yearShort = date.toLocaleString('en-US', { year: '2-digit' });
    return `${monthName} '${yearShort}`;
  }

  return (
    <div className="space-y-2">
      {/* Summary text */}
      {totalCount > 0 && (
        <p className="text-xs text-gray-600 dark:text-gray-400 mb-3">
          Showing all <span className="font-semibold text-gray-900 dark:text-white">{totalCount}</span> initiatives
        </p>
      )}

      {/* Legend */}
      <div className="flex flex-wrap gap-x-4 gap-y-1 mb-4">
        {segments.map(s => (
          <span key={s.key} className="flex items-center gap-1.5 text-xs font-medium text-gray-700 dark:text-gray-300">
            <span className="inline-block w-3 h-3 rounded-sm" style={{ backgroundColor: FLAG_COLORS[s.label] }} />
            {s.label}
          </span>
        ))}
      </div>
      <div className="space-y-2.5">
        {recentData.map(entry => {
          // Calculate total including all initiatives
          const total = entry.total || 1;
          return (
            <div key={entry.period || entry.snapshotDate} className="flex items-center gap-3">
              <span className="text-sm font-semibold text-gray-900 dark:text-white w-16 text-right flex-shrink-0">
                {formatMonthLabel(entry)}
              </span>
              <div className="flex-1 h-7 rounded-md overflow-hidden flex">
                {segments.map(s => {
                  const count = (entry as unknown as Record<string, number>)[s.key] ?? 0;
                  const pct = (count / total) * 100;
                  if (pct === 0) return null;
                  return (
                    <div
                      key={s.key}
                      style={{ width: `${pct}%`, backgroundColor: FLAG_COLORS[s.label] }}
                      title={`${s.label}: ${count} (${pct.toFixed(0)}%)`}
                      className="flex items-center justify-center"
                    >
                      {pct >= 2 && (
                        <span className="text-white text-[10px] font-semibold">{count}</span>
                      )}
                    </div>
                  );
                })}
              </div>
              <span className="text-sm font-medium text-gray-600 dark:text-gray-400 w-10 flex-shrink-0">{total}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
};

// ─── Calibrated Targets table ─────────────────────────────────────────────────

interface CalibratedTarget {
  initiativeId: number;
  initiative: string;
  tfLead: string;
  healthFlag: string;
  metricName: string;
  revisionType: 'baseline' | 'target' | 'both';
  originalBaseline?: string;
  currentBaseline?: string;
  originalTarget?: string;
  currentTarget?: string;
  baselineRevisedAt?: string;
  targetRevisedAt?: string;
  mostRecentRevisionDate: string;
}

const CalibratedTargetsTable: FC<{ cycleId: number }> = ({ cycleId }) => {
  const { data: initiatives, isLoading, error } = useQuery<Metric[]>({
    queryKey: ['top40-initiatives-calibrated'],
    queryFn: async () => {
      const data = await top40Service.fetchInitiatives();
      return data.map(transformInitiative);
    },
    enabled: cycleId > 0,
  });

  if (isLoading) {
    return (
      <div className="flex items-center gap-2 text-sm text-gray-400 py-6 justify-center">
        <FiLoader className="animate-spin h-4 w-4" /> Loading calibrated targets…
      </div>
    );
  }

  if (error) {
    return (
      <p className="text-sm text-gray-400 dark:text-gray-500 italic text-center py-6">
        Failed to load calibrated targets data. Please try again.
      </p>
    );
  }

  // Extract all metrics with revised baselines or targets
  const calibratedTargets: CalibratedTarget[] = [];
  initiatives?.forEach(initiative => {
    initiative.successMetrics?.forEach(metric => {
      const hasBaselineRevision = !!metric.baselineRevisedAt &&
                                 !!metric.originalBaseline &&
                                 metric.originalBaseline !== metric.baseline;
      const hasTargetRevision = !!metric.targetRevisedAt &&
                               !!metric.originalTarget &&
                               metric.originalTarget !== metric.target;

      if (hasBaselineRevision || hasTargetRevision) {
        const revisionType = hasBaselineRevision && hasTargetRevision
          ? 'both'
          : hasBaselineRevision
          ? 'baseline'
          : 'target';

        const mostRecentRevisionDate =
          hasBaselineRevision && hasTargetRevision
            ? (new Date(metric.baselineRevisedAt!) > new Date(metric.targetRevisedAt!)
                ? metric.baselineRevisedAt!
                : metric.targetRevisedAt!)
            : (metric.baselineRevisedAt || metric.targetRevisedAt)!;

        calibratedTargets.push({
          initiativeId: initiative.id,
          initiative: initiative.initiative,
          tfLead: initiative.tfLead,
          healthFlag: initiative.impactHealthFlag || 'Not Filled',
          metricName: metric.name,
          revisionType,
          originalBaseline: metric.originalBaseline,
          currentBaseline: metric.baseline,
          originalTarget: metric.originalTarget,
          currentTarget: metric.target,
          baselineRevisedAt: metric.baselineRevisedAt,
          targetRevisedAt: metric.targetRevisedAt,
          mostRecentRevisionDate,
        });
      }
    });
  });

  // Sort by most recent revision first
  calibratedTargets.sort((a, b) =>
    new Date(b.mostRecentRevisionDate).getTime() - new Date(a.mostRecentRevisionDate).getTime()
  );

  if (calibratedTargets.length === 0) {
    return (
      <p className="text-sm text-gray-400 dark:text-gray-500 italic text-center py-6">
        No initiatives with calibrated targets found for this cycle.
      </p>
    );
  }

  function formatRevisionDate(dateStr: string | undefined): string {
    if (!dateStr) return '—';
    return new Date(dateStr).toLocaleDateString('en-US', {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
    });
  }

  function getHealthFlagBadge(flag: string) {
    const color = FLAG_COLORS[flag] || '#9ca3af';
    return (
      <span
        className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium text-white"
        style={{ backgroundColor: color }}
      >
        {flag}
      </span>
    );
  }

  return (
    <div className="overflow-x-auto rounded-lg border border-gray-200 dark:border-slate-700">
      <table className="w-full text-sm">
        <thead>
          <tr className="bg-gray-50 dark:bg-slate-900 text-left">
            <th className="px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide">
              Initiative
            </th>
            <th className="px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide">
              Metric
            </th>
            <th className="px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide">
              Tech Family
            </th>
            <th className="px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide text-center">
              Status
            </th>
            <th className="px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide">
              Revision Type
            </th>
            <th className="px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide">
              Baseline
              <div className="text-[10px] font-normal text-gray-400 dark:text-gray-500 normal-case mt-0.5">
                Original → Current
              </div>
            </th>
            <th className="px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide">
              Target
              <div className="text-[10px] font-normal text-gray-400 dark:text-gray-500 normal-case mt-0.5">
                Original → Current
              </div>
            </th>
            <th className="px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide text-center">
              Date Revised
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-100 dark:divide-slate-700">
          {calibratedTargets.map((row, idx) => (
            <tr key={`${row.initiativeId}-${row.metricName}-${idx}`} className="hover:bg-gray-50 dark:hover:bg-slate-700/50">
              <td className="px-4 py-3 font-medium text-gray-900 dark:text-white max-w-xs">
                <div className="truncate" title={row.initiative}>
                  {row.initiative}
                </div>
              </td>
              <td className="px-4 py-3 text-gray-700 dark:text-gray-300 max-w-xs">
                <div className="truncate" title={row.metricName}>
                  {row.metricName}
                </div>
              </td>
              <td className="px-4 py-3 text-gray-700 dark:text-gray-300">
                {row.tfLead}
              </td>
              <td className="px-4 py-3 text-center">
                {getHealthFlagBadge(row.healthFlag)}
              </td>
              <td className="px-4 py-3">
                <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-blue-50 dark:bg-blue-900/30 text-blue-700 dark:text-blue-300 capitalize">
                  {row.revisionType}
                </span>
              </td>
              <td className="px-4 py-3 text-gray-700 dark:text-gray-300">
                {row.revisionType === 'baseline' || row.revisionType === 'both' ? (
                  <div className="flex items-center gap-1.5">
                    <span className="line-through text-gray-400 dark:text-gray-500 text-xs">
                      {row.originalBaseline}
                    </span>
                    <span className="text-gray-500 dark:text-gray-400">→</span>
                    <span className="font-medium">{row.currentBaseline}</span>
                  </div>
                ) : (
                  <span className="text-gray-400 dark:text-gray-500 text-xs italic">—</span>
                )}
              </td>
              <td className="px-4 py-3 text-gray-700 dark:text-gray-300">
                {row.revisionType === 'target' || row.revisionType === 'both' ? (
                  <div className="flex items-center gap-1.5">
                    <span className="line-through text-gray-400 dark:text-gray-500 text-xs">
                      {row.originalTarget}
                    </span>
                    <span className="text-gray-500 dark:text-gray-400">→</span>
                    <span className="font-medium">{row.currentTarget}</span>
                  </div>
                ) : (
                  <span className="text-gray-400 dark:text-gray-500 text-xs italic">—</span>
                )}
              </td>
              <td className="px-4 py-3 text-center text-gray-700 dark:text-gray-300 text-xs">
                {formatRevisionDate(row.mostRecentRevisionDate)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};

// ─── Compliance table (TF-level reporting status) ──────────────────────────────

const DataProgressTable: FC<{ cycleId: number; period: string }> = ({ cycleId }) => {
  const queryClient = useQueryClient();
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());
  const [showConfirmDialog, setShowConfirmDialog] = useState(false);
  const [editingEmailId, setEditingEmailId] = useState<number | null>(null);
  const [editEmailValue, setEditEmailValue] = useState('');
  const [expandedInitiativeId, setExpandedInitiativeId] = useState<number | null>(null);

  // Fetch all initiatives
  const { data: allInitiatives, isLoading, error } = useQuery({
    queryKey: ['top40-initiatives-for-compliance'],
    queryFn: async () => {
      const data = await top40Service.fetchInitiatives();
      return data.map(transformInitiative);
    },
    enabled: cycleId > 0,
  });

  // Fetch notification config to check if Slack is enabled
  const { data: notificationConfig } = useQuery({
    queryKey: ['notification-config'],
    queryFn: () => top40Service.fetchNotificationConfig(),
    staleTime: 5 * 60 * 1000, // 5 minutes
  });

  const slackEnabled = notificationConfig?.slackEnabled ?? false;

  // Calculate target period for actuals based on monthly refresh day
  const getTargetPeriod = () => {
    const today = new Date();
    const monthlyRefreshDay = notificationConfig?.monthlyRefreshDay ?? 6;

    // Handle months with < 31 days (use 28 as safe max day for all months)
    const refreshDayThisMonth = new Date(
      today.getFullYear(),
      today.getMonth(),
      Math.min(monthlyRefreshDay, 28)
    );

    let year = today.getFullYear();
    let month = today.getMonth(); // 0-indexed (0=Jan, 11=Dec)

    if (today >= refreshDayThisMonth) {
      // On/after refresh day: check previous month (month-1)
      month -= 1;
    } else {
      // Before refresh day: check 2 months back (month-2)
      month -= 2;
    }

    // Handle year rollover
    if (month < 0) {
      year -= 1;
      month += 12;
    }

    // Format as YYYY-MM (month is 0-indexed, so add 1)
    const formattedMonth = String(month + 1).padStart(2, '0');
    return `${year}-${formattedMonth}`;
  };

  const targetPeriod = useMemo(() => getTargetPeriod(), [notificationConfig?.monthlyRefreshDay]);

  // Helper to check if actuals are missing for target period
  // Actuals are missing if ANY metric lacks actual data for the target period
  // ALL metrics must have actuals for the initiative to be considered complete
  const hasMissingActuals = (init: Metric) => {
    if (!init.successMetrics || init.successMetrics.length === 0) return false;

    // Check if ANY metric is missing actuals for the target period
    // A metric is missing if: no monthlyActuals for target period OR both actualValue and actualFormatted are null/empty
    return init.successMetrics.some(metric => {
      const hasActualsForPeriod = metric.monthlyActuals &&
                                 metric.monthlyActuals.some(a =>
                                   a.period === targetPeriod &&
                                   (a.actualValue != null || (a.actualFormatted && a.actualFormatted.trim() !== ''))
                                 );
      return !hasActualsForPeriod; // Return true if THIS metric is missing actuals for target period
    });
  };

  // Helper to check if initiative is incomplete (has missing data)
  const isIncomplete = (init: Metric) => {
    const hasHealthFlag = !!init.impactHealthFlag;
    const hasSummary = !!(init.impactSummary && init.impactSummary.trim().length > 0);
    const missingActuals = hasMissingActuals(init);
    return !hasHealthFlag || !hasSummary || missingActuals;
  };

  // Filter and sort initiatives (exclude "Not Launched")
  const initiatives = useMemo(() => {
    if (!allInitiatives) return [];
    return allInitiatives
      .filter(init => init.impactHealthFlag !== 'Not Launched')
      .sort((a, b) => {
        // Sort incomplete first (using comprehensive isIncomplete check)
        const aIncomplete = isIncomplete(a);
        const bIncomplete = isIncomplete(b);
        if (aIncomplete !== bIncomplete) return aIncomplete ? -1 : 1;

        // Then by TF Lead
        return (a.tfLead || '').localeCompare(b.tfLead || '');
      });
  }, [allInitiatives, targetPeriod]);

  // Calculate summary stats
  const stats = useMemo(() => {
    const total = initiatives.length;
    const missingHealthFlag = initiatives.filter(i => !i.impactHealthFlag).length;
    const missingSummary = initiatives.filter(i => !i.impactSummary || i.impactSummary.trim().length === 0).length;
    const missingActuals = initiatives.filter(i => hasMissingActuals(i)).length;
    const incomplete = initiatives.filter(i => isIncomplete(i)).length;

    return { total, missingHealthFlag, missingSummary, missingActuals, incomplete };
  }, [initiatives]);

  // Filter incomplete initiatives
  const incompleteInitiatives = useMemo(() => {
    return initiatives.filter(isIncomplete);
  }, [initiatives]);

  // Selection handlers - only allow selecting incomplete initiatives
  const handleSelectAll = () => {
    if (isAllSelected) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(incompleteInitiatives.map(i => i.id)));
    }
  };

  const handleSelectOne = (id: number, init: Metric) => {
    // Don't allow selecting complete initiatives
    if (!isIncomplete(init)) return;

    setSelectedIds(prev => {
      const newSet = new Set(prev);
      if (newSet.has(id)) {
        newSet.delete(id);
      } else {
        newSet.add(id);
      }
      return newSet;
    });
  };

  const isAllSelected = incompleteInitiatives.length > 0 && selectedIds.size === incompleteInitiatives.length;
  const isSomeSelected = selectedIds.size > 0 && selectedIds.size < incompleteInitiatives.length;

  // Send reminders mutation
  const sendRemindersMutation = useMutation({
    mutationFn: (payload: { initiativeIds: number[]; cycleId: number }) =>
      top40Service.sendReminders(payload),
    onSuccess: (result) => {
      const channelInfo = result.channelName ? ` to ${result.channelName}` : '';
      if (result.failed > 0) {
        message.warning(
          `Posted ${result.sent} reminders${channelInfo}. Failed: ${result.failed}. Check console for details.`
        );
        console.error('Failed reminders:', result.failures);
      } else {
        message.success(`Successfully posted ${result.sent} reminder${result.sent === 1 ? '' : 's'}${channelInfo}!`);
      }
      setSelectedIds(new Set());
      setShowConfirmDialog(false);
    },
    onError: (error: Error) => {
      message.error(error.message || 'Failed to send reminders. Please try again.');
      console.error(error);
    },
  });

  const handleSendReminders = () => {
    sendRemindersMutation.mutate({
      initiativeIds: Array.from(selectedIds),
      cycleId,
    });
  };

  // Email editing handlers
  const startEditEmail = (initiativeId: number, currentEmail: string | undefined) => {
    setEditingEmailId(initiativeId);
    setEditEmailValue(currentEmail || '');
  };

  const cancelEditEmail = () => {
    setEditingEmailId(null);
    setEditEmailValue('');
  };

  const updateEmailMutation = useMutation({
    mutationFn: ({ initiativeId, email }: { initiativeId: number; email: string }) =>
      top40Service.updateInitiative(initiativeId, { paEmail: email }),
    onMutate: async ({ initiativeId, email }) => {
      // Cancel outgoing refetches (same as AOP pattern)
      await queryClient.cancelQueries({ queryKey: ['top40-initiatives-for-compliance'] });

      // Snapshot previous value (same as AOP pattern)
      const previousInitiatives = queryClient.getQueryData<Metric[]>(['top40-initiatives-for-compliance']);

      // Optimistically update the cache (same as AOP pattern)
      queryClient.setQueryData<Metric[]>(['top40-initiatives-for-compliance'], (prev = []) =>
        prev.map(init =>
          init.id === initiativeId ? { ...init, paEmail: email } : init
        )
      );

      return { previousInitiatives };
    },
    onError: (err, _variables, context) => {
      // Rollback on error (same as AOP pattern)
      if (context?.previousInitiatives) {
        queryClient.setQueryData(['top40-initiatives-for-compliance'], context.previousInitiatives);
      }
      message.error(err instanceof Error ? err.message : 'Failed to update PA email');
    },
    onSuccess: (response, { initiativeId }) => {
      // Backend now returns paEmail in response - same pattern as AOP config
      if (response?.data) {
        const updatedInitiative = transformInitiative(response.data);
        queryClient.setQueryData<Metric[]>(['top40-initiatives-for-compliance'], (prev = []) =>
          prev.map(i => i.id === initiativeId ? updatedInitiative : i)
        );
        queryClient.invalidateQueries({ queryKey: ['top40-initiatives'] });
        message.success('PA email updated successfully');
      } else {
        // Fallback: invalidate and refetch
        queryClient.invalidateQueries({ queryKey: ['top40-initiatives-for-compliance'] });
        queryClient.invalidateQueries({ queryKey: ['top40-initiatives'] });
        message.success('PA email updated successfully');
      }
      setEditingEmailId(null);
      setEditEmailValue('');
    },
  });

  const handleSaveEmail = (initiativeId: number) => {
    updateEmailMutation.mutate({ initiativeId, email: editEmailValue.trim() });
  };

  if (isLoading) {
    return (
      <div className="flex items-center gap-2 text-sm text-gray-400 py-6 justify-center">
        <FiLoader className="animate-spin h-4 w-4" /> Loading compliance data…
      </div>
    );
  }

  if (error || !allInitiatives || allInitiatives.length === 0) {
    return (
      <p className="text-sm text-gray-400 dark:text-gray-500 italic text-center py-6">
        {error ? 'Failed to load compliance data. Please try again.' : 'No compliance data available for this period.'}
      </p>
    );
  }

  return (
    <div className="space-y-4">
      {/* Summary Card - Shows both incomplete and completion stats */}
      {stats.incomplete > 0 && (
        <div className="bg-amber-50 dark:bg-amber-900/20 border-2 border-amber-300 dark:border-amber-700 rounded-lg p-4">
          <div className="flex items-start gap-3">
            <FiAlertCircle className="h-6 w-6 text-amber-600 dark:text-amber-400 flex-shrink-0 mt-0.5" />
            <div className="flex-1">
              <h4 className="text-sm font-bold text-amber-900 dark:text-amber-200 mb-2">
                {stats.incomplete} of {stats.total} initiatives have incomplete submissions
              </h4>
              <div className="grid grid-cols-3 gap-2 text-xs text-amber-800 dark:text-amber-300">
                <div className="flex items-center gap-2">
                  <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-amber-200 dark:bg-amber-800 text-amber-900 dark:text-amber-100 font-bold">
                    {stats.missingHealthFlag}
                  </span>
                  <span>missing <strong>Health Flag</strong></span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-amber-200 dark:bg-amber-800 text-amber-900 dark:text-amber-100 font-bold">
                    {stats.missingSummary}
                  </span>
                  <span>missing <strong>Impact Summary</strong></span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-amber-200 dark:bg-amber-800 text-amber-900 dark:text-amber-100 font-bold">
                    {stats.missingActuals}
                  </span>
                  <span>missing <strong>Actuals</strong></span>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
      {stats.incomplete === 0 && (
        <div className="bg-green-50 dark:bg-green-900/20 border-2 border-green-300 dark:border-green-700 rounded-lg p-4">
          <div className="flex items-start gap-3">
            <FiCheck className="h-6 w-6 text-green-600 dark:text-green-400 flex-shrink-0 mt-0.5" />
            <div className="flex-1">
              <h4 className="text-sm font-bold text-green-900 dark:text-green-200">
                ✓ All {stats.total} initiatives have complete submissions
              </h4>
            </div>
          </div>
        </div>
      )}

      {/* Info Banner */}
      <div className="bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded-lg p-3 mb-4">
        <p className="text-xs text-blue-700 dark:text-blue-300">
          <strong>💡 Tip:</strong> Configure PA emails below to enable Slack reminders. Only initiatives with missing Health Flag, Impact Summary, or Actuals can be selected.
        </p>
      </div>

      {/* Send Reminders Button - Slack Integration */}
      <div className="bg-gray-50 dark:bg-slate-800 border border-gray-200 dark:border-slate-700 rounded-lg p-4 mb-4">
        <div className="flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 flex-1">
            {/* Slack Logo */}
            <svg className="h-8 w-8 flex-shrink-0" viewBox="0 0 54 54" xmlns="http://www.w3.org/2000/svg">
              <g fill="none" fillRule="evenodd">
                <path d="M19.712.133a5.381 5.381 0 0 0-5.376 5.387 5.381 5.381 0 0 0 5.376 5.386h5.376V5.52A5.381 5.381 0 0 0 19.712.133m0 14.365H5.376A5.381 5.381 0 0 0 0 19.884a5.381 5.381 0 0 0 5.376 5.387h14.336a5.381 5.381 0 0 0 5.376-5.387 5.381 5.381 0 0 0-5.376-5.386" fill="#36C5F0"/>
                <path d="M53.76 19.884a5.381 5.381 0 0 0-5.376-5.386 5.381 5.381 0 0 0-5.376 5.386v5.387h5.376a5.381 5.381 0 0 0 5.376-5.387m-14.336 0V5.52A5.381 5.381 0 0 0 34.048.133a5.381 5.381 0 0 0-5.376 5.387v14.364a5.381 5.381 0 0 0 5.376 5.387 5.381 5.381 0 0 0 5.376-5.387" fill="#2EB67D"/>
                <path d="M34.048 54a5.381 5.381 0 0 0 5.376-5.387 5.381 5.381 0 0 0-5.376-5.386h-5.376v5.386A5.381 5.381 0 0 0 34.048 54m0-14.365h14.336a5.381 5.381 0 0 0 5.376-5.386 5.381 5.381 0 0 0-5.376-5.387H34.048a5.381 5.381 0 0 0-5.376 5.387 5.381 5.381 0 0 0 5.376 5.386" fill="#ECB22E"/>
                <path d="M0 34.249a5.381 5.381 0 0 0 5.376 5.386 5.381 5.381 0 0 0 5.376-5.386v-5.387H5.376A5.381 5.381 0 0 0 0 34.25m14.336 0v14.364A5.381 5.381 0 0 0 19.712 54a5.381 5.381 0 0 0 5.376-5.387V34.25a5.381 5.381 0 0 0-5.376-5.387 5.381 5.381 0 0 0-5.376 5.387" fill="#E01E5A"/>
              </g>
            </svg>
            <div className="flex-1">
              <div className="text-sm font-semibold text-gray-900 dark:text-white">
                {selectedIds.size > 0 ? `${selectedIds.size} initiative${selectedIds.size === 1 ? '' : 's'} selected` : 'Select initiatives to send Slack reminders'}
              </div>
              <div className="text-xs text-gray-600 dark:text-gray-400 mt-0.5">
                Reminders will be posted to the configured Slack channel
              </div>
            </div>
          </div>
          <button
            disabled={selectedIds.size === 0 || !slackEnabled}
            onClick={() => setShowConfirmDialog(true)}
            className="flex-shrink-0 inline-flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700 disabled:bg-gray-400 disabled:cursor-not-allowed text-white text-sm font-medium rounded-lg transition-colors"
            title={!slackEnabled ? 'Enable Slack integration in Notifications tab first' : selectedIds.size === 0 ? 'Select initiatives to send reminders' : ''}
          >
            <FiSend className="h-4 w-4" />
            <span>Send to Slack ({selectedIds.size})</span>
          </button>
        </div>
        {!slackEnabled && (
          <div className="mt-3 bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 rounded-lg p-3 flex items-start gap-2">
            <FiAlertCircle className="h-4 w-4 text-amber-600 dark:text-amber-400 flex-shrink-0 mt-0.5" />
            <p className="text-xs text-amber-700 dark:text-amber-300">
              <strong>Slack integration is disabled.</strong> Enable it in the Notifications tab to send reminders.
            </p>
          </div>
        )}
      </div>

      {/* Flat Table */}
      <div className="border border-gray-200 dark:border-slate-700 rounded-lg overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 dark:bg-slate-900 sticky top-0">
              <tr>
                <th className="px-3 py-3 text-left w-8">
                  <input
                    type="checkbox"
                    checked={isAllSelected}
                    ref={(el) => {
                      if (el) {
                        // eslint-disable-next-line no-param-reassign
                        el.indeterminate = isSomeSelected && !isAllSelected;
                      }
                    }}
                    onChange={handleSelectAll}
                    disabled={incompleteInitiatives.length === 0}
                    className="rounded border-gray-300 dark:border-slate-600 text-indigo-600 focus:ring-indigo-500 disabled:opacity-30 disabled:cursor-not-allowed"
                    title={incompleteInitiatives.length === 0 ? 'All initiatives are complete' : 'Select all incomplete initiatives'}
                  />
                </th>
                <th className="px-2 py-3 text-left w-6"></th>
                <th className="px-2 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide w-20 break-words">
                  TF Lead
                </th>
                <th className="px-3 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide min-w-40">
                  Initiative Name
                </th>
                <th className="px-2 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide w-20 break-words">
                  PM
                </th>
                <th className="px-2 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide w-24 break-words">
                  PA
                </th>
                <th className="px-3 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide min-w-32">
                  PA Email
                </th>
                <th className="px-2 py-3 text-center text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide w-16">
                  Health Flag
                </th>
                <th className="px-2 py-3 text-center text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide w-20">
                  Impact Summary
                </th>
                <th className="px-2 py-3 text-center text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide w-16">
                  Actuals
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 dark:divide-slate-700">
              {initiatives.map(init => {
                const hasHealthFlag = !!init.impactHealthFlag;
                const hasSummary = !!(init.impactSummary && init.impactSummary.trim().length > 0);
                const missingActuals = hasMissingActuals(init);
                const isComplete = hasHealthFlag && hasSummary && !missingActuals;

                return (
                  <>
                    <tr
                      key={init.id}
                      className={`${
                        isComplete
                          ? 'bg-white dark:bg-slate-800'
                          : 'bg-amber-50/30 dark:bg-amber-900/10'
                      } hover:bg-gray-50 dark:hover:bg-slate-700/50`}
                    >
                      <td className="px-4 py-3">
                        <input
                          type="checkbox"
                          checked={selectedIds.has(init.id)}
                          onChange={() => handleSelectOne(init.id, init)}
                          disabled={isComplete}
                          className="rounded border-gray-300 dark:border-slate-600 text-indigo-600 focus:ring-indigo-500 disabled:opacity-30 disabled:cursor-not-allowed"
                          title={isComplete ? 'Already complete - no reminder needed' : 'Select to send reminder'}
                        />
                      </td>
                      <td className="px-2 py-3 text-center">
                        {missingActuals && init.successMetrics && init.successMetrics.length > 0 && (
                          <button
                            onClick={() => setExpandedInitiativeId(expandedInitiativeId === init.id ? null : init.id)}
                            className="p-1 text-indigo-600 hover:text-indigo-700 transition-colors"
                            title={expandedInitiativeId === init.id ? 'Collapse metrics' : 'Expand to see missing actuals'}
                          >
                            <FiChevronDown
                              className={`h-4 w-4 transition-transform ${
                                expandedInitiativeId === init.id ? 'rotate-180' : ''
                              }`}
                            />
                          </button>
                        )}
                      </td>
                      <td className="px-2 py-3 text-gray-900 dark:text-gray-200 font-medium text-xs break-words">
                        {init.tfLead || '—'}
                      </td>
                    <td className="px-3 py-3 text-gray-700 dark:text-gray-300 text-sm">
                      {init.initiative}
                    </td>
                    <td className="px-2 py-3 text-gray-700 dark:text-gray-300 text-xs break-words">
                      {init.pm || '—'}
                    </td>
                    <td className="px-2 py-3 text-gray-700 dark:text-gray-300 text-xs break-words">
                      {init.pa || '—'}
                    </td>
                    <td className="px-3 py-3">
                      {editingEmailId === init.id ? (
                        <div className="flex items-center gap-2">
                          <input
                            type="email"
                            value={editEmailValue}
                            onChange={(e) => setEditEmailValue(e.target.value)}
                            placeholder="pa@example.com"
                            className="flex-1 px-2 py-1 text-xs border border-indigo-300 dark:border-indigo-700 rounded bg-white dark:bg-slate-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
                            autoFocus
                            onKeyDown={(e) => {
                              if (e.key === 'Enter') handleSaveEmail(init.id);
                              if (e.key === 'Escape') cancelEditEmail();
                            }}
                          />
                          <button
                            onClick={() => handleSaveEmail(init.id)}
                            disabled={updateEmailMutation.isPending}
                            className="p-1 text-green-600 hover:text-green-700 disabled:opacity-50"
                            title="Save"
                          >
                            <FiCheck className="h-4 w-4" />
                          </button>
                          <button
                            onClick={cancelEditEmail}
                            disabled={updateEmailMutation.isPending}
                            className="p-1 text-red-600 hover:text-red-700 disabled:opacity-50"
                            title="Cancel"
                          >
                            <FiX className="h-4 w-4" />
                          </button>
                        </div>
                      ) : (
                        <div className="flex items-center gap-2 group">
                          <span className="text-xs text-gray-700 dark:text-gray-300">
                            {init.paEmail || <span className="italic text-gray-400">Not set</span>}
                          </span>
                          <button
                            onClick={() => startEditEmail(init.id, init.paEmail)}
                            className="opacity-0 group-hover:opacity-100 transition-opacity p-1 text-indigo-600 hover:text-indigo-700"
                            title="Edit email"
                          >
                            <FiEdit2 className="h-3 w-3" />
                          </button>
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3 text-center">
                      {hasHealthFlag ? (
                        <span className="text-green-600 dark:text-green-400 font-medium">Updated</span>
                      ) : (
                        <span className="text-red-600 dark:text-red-400 font-medium">Missing</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-center">
                      {hasSummary ? (
                        <span className="text-green-600 dark:text-green-400 font-medium">Updated</span>
                      ) : (
                        <span className="text-red-600 dark:text-red-400 font-medium">Missing</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-center">
                      {missingActuals ? (
                        <span className="text-red-600 dark:text-red-400 font-medium">Missing</span>
                      ) : (
                        <span className="text-green-600 dark:text-green-400 font-medium">Updated</span>
                      )}
                    </td>
                  </tr>
                  {expandedInitiativeId === init.id && init.successMetrics && (
                    <tr className="bg-gray-50 dark:bg-slate-800/50">
                      <td colSpan={10} className="px-6 py-4">
                        <div className="space-y-2">
                          <h4 className="text-xs font-semibold text-gray-700 dark:text-gray-300 uppercase">Metrics with Missing Actuals:</h4>
                          <div className="space-y-1">
                            {init.successMetrics.map((metric, idx) => {
                              const hasActualsForPeriod = metric.monthlyActuals &&
                                                        metric.monthlyActuals.some(a =>
                                                          a.period === targetPeriod &&
                                                          (a.actualValue != null || (a.actualFormatted && a.actualFormatted.trim() !== ''))
                                                        );
                              if (hasActualsForPeriod) return null;
                              return (
                                <div key={idx} className="text-xs text-gray-600 dark:text-gray-400 pl-4 border-l-2 border-red-300 dark:border-red-700">
                                  <span className="font-medium">{metric.name}</span>
                                  <span className="text-gray-500 dark:text-gray-500 ml-2">(No actuals for {targetPeriod})</span>
                                </div>
                              );
                            })}
                          </div>
                        </div>
                      </td>
                    </tr>
                  )}
                </>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Confirmation Dialog */}
      {showConfirmDialog && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white dark:bg-slate-800 rounded-lg shadow-xl max-w-md w-full p-6">
            <div className="flex items-center gap-3 mb-4">
              {/* Slack Logo */}
              <svg className="h-10 w-10 flex-shrink-0" viewBox="0 0 54 54" xmlns="http://www.w3.org/2000/svg">
                <g fill="none" fillRule="evenodd">
                  <path d="M19.712.133a5.381 5.381 0 0 0-5.376 5.387 5.381 5.381 0 0 0 5.376 5.386h5.376V5.52A5.381 5.381 0 0 0 19.712.133m0 14.365H5.376A5.381 5.381 0 0 0 0 19.884a5.381 5.381 0 0 0 5.376 5.387h14.336a5.381 5.381 0 0 0 5.376-5.387 5.381 5.381 0 0 0-5.376-5.386" fill="#36C5F0"/>
                  <path d="M53.76 19.884a5.381 5.381 0 0 0-5.376-5.386 5.381 5.381 0 0 0-5.376 5.386v5.387h5.376a5.381 5.381 0 0 0 5.376-5.387m-14.336 0V5.52A5.381 5.381 0 0 0 34.048.133a5.381 5.381 0 0 0-5.376 5.387v14.364a5.381 5.381 0 0 0 5.376 5.387 5.381 5.381 0 0 0 5.376-5.387" fill="#2EB67D"/>
                  <path d="M34.048 54a5.381 5.381 0 0 0 5.376-5.387 5.381 5.381 0 0 0-5.376-5.386h-5.376v5.386A5.381 5.381 0 0 0 34.048 54m0-14.365h14.336a5.381 5.381 0 0 0 5.376-5.386 5.381 5.381 0 0 0-5.376-5.387H34.048a5.381 5.381 0 0 0-5.376 5.387 5.381 5.381 0 0 0 5.376 5.386" fill="#ECB22E"/>
                  <path d="M0 34.249a5.381 5.381 0 0 0 5.376 5.386 5.381 5.381 0 0 0 5.376-5.386v-5.387H5.376A5.381 5.381 0 0 0 0 34.25m14.336 0v14.364A5.381 5.381 0 0 0 19.712 54a5.381 5.381 0 0 0 5.376-5.387V34.25a5.381 5.381 0 0 0-5.376-5.387 5.381 5.381 0 0 0-5.376 5.387" fill="#E01E5A"/>
                </g>
              </svg>
              <h3 className="text-lg font-semibold text-gray-900 dark:text-white">
                Send Slack Reminders?
              </h3>
            </div>
            <p className="text-sm text-gray-600 dark:text-gray-300 mb-2">
              This will post reminders for <strong>{selectedIds.size} initiative{selectedIds.size === 1 ? '' : 's'}</strong> to the configured Slack channel about missing Impact Health Flag, Impact Summary, and/or Actuals data.
            </p>
            <div className="bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 rounded-lg p-3 mb-6">
              <p className="text-xs text-amber-800 dark:text-amber-200">
                <strong>Note:</strong> Make sure the Reminder Channel is configured in the Notifications tab before sending.
              </p>
            </div>
            <div className="flex justify-end gap-3">
              <button
                onClick={() => setShowConfirmDialog(false)}
                disabled={sendRemindersMutation.isPending}
                className="px-4 py-2 text-sm font-medium text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-slate-700 rounded-lg transition-colors"
              >
                Cancel
              </button>
              <button
                onClick={handleSendReminders}
                disabled={sendRemindersMutation.isPending}
                className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700 disabled:bg-gray-400 disabled:cursor-not-allowed text-white text-sm font-medium rounded-lg transition-colors"
              >
                {sendRemindersMutation.isPending ? (
                  <>
                    <FiLoader className="h-4 w-4 animate-spin" />
                    Sending...
                  </>
                ) : (
                  <>
                    <FiSend className="h-4 w-4" />
                    Send to Slack
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

// ─── Snapshot History ─────────────────────────────────────────────────────────

const SnapshotHistory: FC<{ cycleId: number }> = ({ cycleId }) => {
  const [sendingSnapshotId, setSendingSnapshotId] = useState<number | null>(null);

  const { data: snapshots = [], isLoading } = useQuery<SnapshotSummary[]>({
    queryKey: ['top40-snapshots', cycleId],
    queryFn: () => top40Service.fetchSnapshots(cycleId),
    staleTime: 60 * 1000,
    retry: 1,
  });

  // Fetch notification config to check if Slack is enabled
  const { data: notificationConfig } = useQuery({
    queryKey: ['notification-config'],
    queryFn: () => top40Service.fetchNotificationConfig(),
    staleTime: 5 * 60 * 1000, // 5 minutes
  });

  const slackEnabled = notificationConfig?.slackEnabled ?? false;

  const sendNotificationMutation = useMutation({
    mutationFn: ({ cycleId, snapshotId }: { cycleId: number; snapshotId: number }) =>
      top40Service.sendSnapshotNotification({ cycleId, snapshotId }),
    onSuccess: (result) => {
      message.success(`Snapshot notification sent to ${result.channelName}!`);
      setSendingSnapshotId(null);
    },
    onError: (error: Error) => {
      message.error(error.message || 'Failed to send snapshot notification');
      setSendingSnapshotId(null);
    },
  });

  const handleSendNotification = (snapshotId: number) => {
    setSendingSnapshotId(snapshotId);
    sendNotificationMutation.mutate({ cycleId, snapshotId });
  };

  if (isLoading) {
    return <p className="text-sm text-gray-400 dark:text-gray-500 italic">Loading snapshots…</p>;
  }

  if (snapshots.length === 0) {
    return (
      <p className="text-sm text-gray-400 dark:text-gray-500 italic">
        No snapshots taken yet for this cycle. They will appear here once the backend cron jobs are active.
      </p>
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-gray-200 dark:border-slate-700">
            <th className="text-left px-2 py-2 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase">Type</th>
            <th className="text-left px-2 py-2 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase">Date</th>
            <th className="text-left px-2 py-2 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase">Taken by</th>
            <th className="text-right px-2 py-2 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase">Actions</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-100 dark:divide-slate-700">
          {snapshots.map(s => (
            <tr key={s.id}>
              <td className="px-2 py-2">
                {s.snapshotType === 'manual' ? (
                  <span className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-semibold bg-purple-50 dark:bg-purple-900/30 text-purple-700 dark:text-purple-300 rounded-full border border-purple-200 dark:border-purple-800">
                    <FiUserCheck className="h-3 w-3" />
                    Manual
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-semibold bg-blue-50 dark:bg-blue-900/30 text-blue-700 dark:text-blue-300 rounded-full border border-blue-200 dark:border-blue-800">
                    <FiClock className="h-3 w-3" />
                    {snapshotTypeLabel[s.snapshotType] || s.snapshotType}
                  </span>
                )}
              </td>
              <td className="px-2 py-2 text-gray-700 dark:text-gray-300 text-xs tabular-nums">
                {formatSnapshotDate(s.createdAt)}
              </td>
              <td className="px-2 py-2 text-gray-500 dark:text-gray-400 text-xs">
                {s.takenBy ?? 'Automated cron'}
              </td>
              <td className="px-2 py-2 text-right">
                <button
                  onClick={() => handleSendNotification(s.id)}
                  disabled={sendingSnapshotId === s.id || !slackEnabled}
                  className="inline-flex items-center gap-1.5 px-2 py-1 text-xs font-medium text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-900/20 rounded transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                  title={!slackEnabled ? 'Enable Slack integration in Notifications tab first' : 'Send notification to configured Slack channel'}
                >
                  {sendingSnapshotId === s.id ? (
                    <>
                      <FiLoader className="h-3 w-3 animate-spin" />
                      Sending...
                    </>
                  ) : (
                    <>
                      <FiSend className="h-3 w-3" />
                      Send Notification
                    </>
                  )}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};

// ─── Past Cycles List (Read-only) ────────────────────────────────────────────

const PastCyclesList: FC<{ activeCycleId: number }> = ({ activeCycleId }) => {
  const { data: allCycles, isLoading, error } = useQuery<ReportingCycle[]>({
    queryKey: ['top40-cycles'],
    queryFn: () => top40Service.fetchCycles(),
  });

  if (isLoading) {
    return (
      <div className="flex items-center gap-2 text-sm text-gray-400 py-6 justify-center">
        <FiLoader className="animate-spin h-4 w-4" /> Loading cycles…
      </div>
    );
  }

  if (error) {
    return (
      <p className="text-sm text-gray-400 dark:text-gray-500 italic text-center py-6">
        Failed to load historical cycles.
      </p>
    );
  }

  // Filter out the active cycle and sort by year/half descending
  const pastCycles = (allCycles || [])
    .filter(c => c.id !== activeCycleId)
    .sort((a, b) => {
      if (a.year !== b.year) return b.year - a.year;
      return a.half === 'H2' ? -1 : 1;
    });

  if (pastCycles.length === 0) {
    return (
      <p className="text-sm text-gray-400 dark:text-gray-500 italic text-center py-6">
        No historical cycles yet. Previous cycles will appear here once new cycles are created.
      </p>
    );
  }

  return (
    <div className="space-y-3">
      {pastCycles.map(cycle => (
        <div
          key={cycle.id}
          className="bg-gray-50 dark:bg-slate-800 border border-gray-200 dark:border-slate-700 rounded-lg p-4"
        >
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <h4 className="text-base font-semibold text-gray-900 dark:text-white">
                {cycle.name}
              </h4>
              <span className="text-xs text-gray-500 dark:text-gray-400 font-medium">
                {cycle.startMonth} to {cycle.endMonth}
              </span>
            </div>
            <div className="grid grid-cols-3 gap-4 text-xs">
              <div>
                <span className="text-gray-500 dark:text-gray-400">Baseline:</span>{' '}
                <span className="font-medium text-gray-700 dark:text-gray-300">
                  {formatPeriodFull(cycle.baselineMonth)}
                </span>
              </div>
              <div>
                <span className="text-gray-500 dark:text-gray-400">Target:</span>{' '}
                <span className="font-medium text-gray-700 dark:text-gray-300">
                  {cycle.targetLabel}
                </span>
              </div>
              <div>
                <span className="text-gray-500 dark:text-gray-400">Last Period:</span>{' '}
                <span className="font-medium text-gray-700 dark:text-gray-300">
                  {formatPeriodFull(cycle.lastCompletePeriod)}
                </span>
              </div>
            </div>
          </div>
        </div>
      ))}
    </div>
  );
};

// ─── Deadline Configuration ───────────────────────────────────────────────────

interface DeadlineConfig {
  monthlyRefreshDay: number; // Day when data is cleared and entry window opens (default: 6th)
  deadlineDay: number; // Reporting deadline (default: 14th)
  reminders: {
    days7: boolean; // 7 days before
    days3: boolean; // 3 days before
    days1: boolean; // 1 day before
    dayOf: boolean; // On deadline day
  };
}

const DEFAULT_CONFIG: DeadlineConfig = {
  monthlyRefreshDay: 6,
  deadlineDay: 14,
  reminders: {
    days7: true,
    days3: true,
    days1: true,
    dayOf: true,
  },
};

const DeadlineConfigSection: FC = () => {
  const [config, setConfig] = useState<DeadlineConfig>(DEFAULT_CONFIG);
  const [slackEnabled, setSlackEnabled] = useState(false);
  const [slackChannelId, setSlackChannelId] = useState('');
  const [reminderChannelId, setReminderChannelId] = useState('');
  const [savingTemplateType, setSavingTemplateType] = useState<string | null>(null);
  const { cycle } = useReportingCycle();
  const queryClient = useQueryClient();

  // Fetch notification config from backend
  const { data: backendConfig, isLoading: isLoadingConfig } = useQuery({
    queryKey: ['notification-config'],
    queryFn: () => top40Service.fetchNotificationConfig(),
    staleTime: 5 * 60 * 1000, // 5 minutes
  });

  // Fetch notification templates
  const { data: templates = [], isLoading: isLoadingTemplates, error: templatesError } = useQuery<NotificationTemplate[]>({
    queryKey: ['notification-templates'],
    queryFn: async () => {
      try {
        const result = await top40Service.fetchNotificationTemplates();
        console.log('[AdminModal] Fetched templates:', result);
        return result;
      } catch (err) {
        console.error('[AdminModal] Failed to fetch templates:', err);
        throw err;
      }
    },
    staleTime: 5 * 60 * 1000, // 5 minutes
  });

  // Update local state when backend config loads
  useEffect(() => {
    if (backendConfig) {
      setConfig({
        monthlyRefreshDay: backendConfig.monthlyRefreshDay,
        deadlineDay: backendConfig.deadlineDay,
        reminders: backendConfig.reminders,
      });
      setSlackEnabled(backendConfig.slackEnabled ?? false);
      setSlackChannelId(backendConfig.slackAdminChannelId || '');
      setReminderChannelId(backendConfig.slackReminderChannelId || '');
    }
  }, [backendConfig]);

  // Mutation for saving config
  const saveMutation = useMutation({
    mutationFn: (newConfig: DeadlineConfig & { slackEnabled?: boolean; slackAdminChannelId?: string; slackReminderChannelId?: string }) =>
      top40Service.updateNotificationConfig(newConfig),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['notification-config'] });
      message.success('Configuration saved successfully');
    },
    onError: (error: Error) => {
      message.error(error.message || 'Failed to save configuration');
    },
  });

  // Mutation for updating templates
  const updateTemplateMutation = useMutation({
    mutationFn: ({ templateType, content }: { templateType: string; content: string }) =>
      top40Service.updateNotificationTemplate(templateType, { templateContent: content }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['notification-templates'] });
      message.success('Template updated successfully');
      setSavingTemplateType(null);
    },
    onError: (error: Error) => {
      message.error(error.message || 'Failed to update template');
      setSavingTemplateType(null);
    },
  });

  // Fetch compliance data to check if all submissions are complete
  const { data: complianceData } = useQuery<DataProgressEntry[]>({
    queryKey: ['top40-data-progress', cycle.id, cycle.currentPeriod],
    queryFn: () => top40Service.fetchDataProgress(cycle.id, cycle.currentPeriod),
    enabled: cycle.id > 0 && !!cycle.currentPeriod,
  });

  const { data: allInitiatives } = useQuery({
    queryKey: ['top40-initiatives-for-deadline-check'],
    queryFn: async () => {
      const data = await top40Service.fetchInitiatives();
      return data.map(transformInitiative);
    },
    enabled: cycle.id > 0,
  });

  // Calculate if all submissions are complete (excluding "Not Launched")
  const allComplete = useMemo(() => {
    if (!complianceData || !allInitiatives) return false;

    // Filter out "Not Launched" initiatives
    const trackableInitiatives = allInitiatives.filter(init => init.impactHealthFlag !== 'Not Launched');

    if (trackableInitiatives.length === 0) return true; // No initiatives to track

    // Check if all trackable initiatives have both Health Flag and Summary
    const allHaveHealthFlag = trackableInitiatives.every(init => !!init.impactHealthFlag);
    const allHaveSummary = trackableInitiatives.every(init => init.impactSummary && init.impactSummary.trim().length > 0);

    return allHaveHealthFlag && allHaveSummary;
  }, [complianceData, allInitiatives]);

  const handleSave = () => {
    saveMutation.mutate({
      ...config,
      slackEnabled,
      slackAdminChannelId: slackChannelId || undefined,
      slackReminderChannelId: reminderChannelId || undefined,
    });
  };

  const handleSaveTemplate = (templateType: string, content: string) => {
    setSavingTemplateType(templateType);
    updateTemplateMutation.mutate({ templateType, content });
  };

  const today = new Date();
  const currentDay = today.getDate();
  const deadlineThisMonth = new Date(today.getFullYear(), today.getMonth(), config.deadlineDay);
  const isOverdue = currentDay > config.deadlineDay;
  const daysUntilDeadline = config.deadlineDay - currentDay;
  const isApproaching = daysUntilDeadline > 0 && daysUntilDeadline <= 7;

  // Determine current cycle stage
  // Entry window = monthlyRefreshDay to (deadlineDay - 1)
  const isSustainPeriod = currentDay >= 1 && currentDay < config.monthlyRefreshDay;
  const isRefreshDay = currentDay === config.monthlyRefreshDay;
  const isEntryWindow = currentDay >= config.monthlyRefreshDay && currentDay < config.deadlineDay;

  let cycleStage = '';
  let cycleColor = '';
  let cycleMessage = '';

  if (isSustainPeriod) {
    cycleStage = 'Sustaining Previous Month Data';
    cycleColor = 'bg-blue-50 dark:bg-blue-900/20 border-blue-300 dark:border-blue-700';
    cycleMessage = `Data from previous month is visible. Clearing scheduled for day ${config.monthlyRefreshDay}.`;
  } else if (isRefreshDay) {
    cycleStage = 'Monthly Refresh Day';
    cycleColor = 'bg-purple-50 dark:bg-purple-900/20 border-purple-300 dark:border-purple-700';
    cycleMessage = `Health Flags, Summaries, and manual actuals cleared. Entry window open until day ${config.deadlineDay}.`;
  } else if (isEntryWindow && !isOverdue) {
    cycleStage = `Data Entry Window (Day ${config.monthlyRefreshDay}–${config.deadlineDay - 1})`;
    cycleColor = 'bg-green-50 dark:bg-green-900/20 border-green-300 dark:border-green-700';
    cycleMessage = `PAs should complete updates by day ${config.deadlineDay}.`;
  } else if (isOverdue) {
    if (allComplete) {
      cycleStage = 'All Submissions Complete';
      cycleColor = 'bg-green-50 dark:bg-green-900/20 border-green-300 dark:border-green-700';
      cycleMessage = 'All PAs have completed their Impact Health Flag and Impact Summary updates. No action required.';
    } else {
      cycleStage = 'Deadline Passed';
      cycleColor = 'bg-red-50 dark:bg-red-900/20 border-red-300 dark:border-red-700';
      cycleMessage = 'Follow up with incomplete PAs/Tech Families in the Compliance tab.';
    }
  } else if (isApproaching) {
    cycleStage = `Deadline Approaching (${daysUntilDeadline} days)`;
    cycleColor = 'bg-amber-50 dark:bg-amber-900/20 border-amber-300 dark:border-amber-700';
    cycleMessage = `Deadline is ${deadlineThisMonth.toLocaleDateString('en-US', { month: 'long', day: 'numeric' })}.`;
  } else {
    cycleStage = 'Outside Entry Window';
    cycleColor = 'bg-gray-50 dark:bg-gray-900/20 border-gray-300 dark:border-gray-700';
    cycleMessage = `Next entry window opens on day ${config.monthlyRefreshDay} next month.`;
  }

  const iconColor = isSustainPeriod ? 'text-blue-600 dark:text-blue-400'
    : isRefreshDay ? 'text-purple-600 dark:text-purple-400'
    : isEntryWindow ? 'text-green-600 dark:text-green-400'
    : (isOverdue && allComplete) ? 'text-green-600 dark:text-green-400'
    : isOverdue ? 'text-red-600 dark:text-red-400'
    : isApproaching ? 'text-amber-600 dark:text-amber-400'
    : 'text-gray-600 dark:text-gray-400';

  const textColor = isSustainPeriod ? 'text-blue-900 dark:text-blue-200'
    : isRefreshDay ? 'text-purple-900 dark:text-purple-200'
    : isEntryWindow ? 'text-green-900 dark:text-green-200'
    : (isOverdue && allComplete) ? 'text-green-900 dark:text-green-200'
    : isOverdue ? 'text-red-900 dark:text-red-200'
    : isApproaching ? 'text-amber-900 dark:text-amber-200'
    : 'text-gray-900 dark:text-gray-200';

  const subTextColor = isSustainPeriod ? 'text-blue-700 dark:text-blue-300'
    : isRefreshDay ? 'text-purple-700 dark:text-purple-300'
    : isEntryWindow ? 'text-green-700 dark:text-green-300'
    : (isOverdue && allComplete) ? 'text-green-700 dark:text-green-300'
    : isOverdue ? 'text-red-700 dark:text-red-300'
    : isApproaching ? 'text-amber-700 dark:text-amber-300'
    : 'text-gray-700 dark:text-gray-300';

  return (
    <div className="space-y-6">
      {/* Monthly Cycle Status Card */}
      <div className={`rounded-lg p-6 border-2 ${cycleColor}`}>
        <div className="flex items-start gap-3">
          {(isOverdue && allComplete) ? (
            <svg className={`h-6 w-6 flex-shrink-0 ${iconColor}`} fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clipRule="evenodd" />
            </svg>
          ) : (
            <FiAlertCircle className={`h-6 w-6 flex-shrink-0 ${iconColor}`} />
          )}
          <div>
            <h4 className={`text-base font-semibold mb-1 ${textColor}`}>
              {cycleStage}
            </h4>
            <p className={`text-sm ${subTextColor}`}>
              {cycleMessage}
            </p>
          </div>
        </div>
      </div>

      {/* Configuration Form */}
      <div className="bg-white dark:bg-slate-900 rounded-lg border border-gray-200 dark:border-slate-700 overflow-hidden">
        <div className="p-6 border-b border-gray-200 dark:border-slate-700">
          <h3 className="text-base font-semibold text-gray-900 dark:text-white mb-2">Monthly Data Cycle Configuration</h3>
          <p className="text-xs text-gray-500 dark:text-gray-400">
            Configure when data is cleared and the reporting deadline. PAs can fill updates between these two dates.
          </p>
        </div>
        <div className="p-6 space-y-6">
          {/* Monthly Refresh Day */}
          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
              Monthly Refresh Day
            </label>
            <select
              value={config.monthlyRefreshDay}
              onChange={(e) => setConfig({ ...config, monthlyRefreshDay: Number(e.target.value) })}
              className="block w-full max-w-xs px-3 py-2 border border-gray-300 dark:border-slate-600 rounded-lg bg-white dark:bg-slate-800 text-gray-900 dark:text-white text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
            >
              {Array.from({ length: 28 }, (_, i) => i + 1).map((day) => (
                <option key={day} value={day}>
                  {day}{day === 1 ? 'st' : day === 2 ? 'nd' : day === 3 ? 'rd' : 'th'} of each month
                </option>
              ))}
            </select>
            <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
              Health Flags, Impact Summaries, and manual actuals will be cleared on this day. Previous month data is sustained until this date. Entry window opens on this day.
            </p>
          </div>

          {/* Reporting Deadline Day */}
          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
              Reporting Deadline Day
            </label>
            <select
              value={config.deadlineDay}
              onChange={(e) => setConfig({ ...config, deadlineDay: Number(e.target.value) })}
              className="block w-full max-w-xs px-3 py-2 border border-gray-300 dark:border-slate-600 rounded-lg bg-white dark:bg-slate-800 text-gray-900 dark:text-white text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
            >
              {Array.from({ length: 28 }, (_, i) => i + 1).map((day) => (
                <option key={day} value={day}>
                  {day}{day === 1 ? 'st' : day === 2 ? 'nd' : day === 3 ? 'rd' : 'th'} of each month
                </option>
              ))}
            </select>
            <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
              PSTs should complete all updates by this day each month. Compliance tracking will flag incomplete submissions after this date.
            </p>
          </div>

          {/* Reminder Schedule */}
          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-3">
              Reminder Schedule
            </label>
            <div className="space-y-3">
              <label className="flex items-center gap-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={config.reminders.days7}
                  onChange={(e) => setConfig({ ...config, reminders: { ...config.reminders, days7: e.target.checked } })}
                  className="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500"
                />
                <span className="text-sm text-gray-700 dark:text-gray-300">7 days before deadline</span>
              </label>
              <label className="flex items-center gap-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={config.reminders.days3}
                  onChange={(e) => setConfig({ ...config, reminders: { ...config.reminders, days3: e.target.checked } })}
                  className="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500"
                />
                <span className="text-sm text-gray-700 dark:text-gray-300">3 days before deadline</span>
              </label>
              <label className="flex items-center gap-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={config.reminders.days1}
                  onChange={(e) => setConfig({ ...config, reminders: { ...config.reminders, days1: e.target.checked } })}
                  className="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500"
                />
                <span className="text-sm text-gray-700 dark:text-gray-300">1 day before deadline</span>
              </label>
              <label className="flex items-center gap-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={config.reminders.dayOf}
                  onChange={(e) => setConfig({ ...config, reminders: { ...config.reminders, dayOf: e.target.checked } })}
                  className="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500"
                />
                <span className="text-sm text-gray-700 dark:text-gray-300">On deadline day</span>
              </label>
            </div>
            <p className="text-xs text-gray-500 dark:text-gray-400 mt-2">
              Visual indicators will show in the Compliance tab. Automated notifications require Slack integration.
            </p>
          </div>

          {/* Save Button */}
          <div className="flex items-center gap-3 pt-4">
            <button
              onClick={handleSave}
              disabled={saveMutation.isPending || isLoadingConfig}
              className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700 disabled:bg-gray-400 disabled:cursor-not-allowed text-white text-sm font-medium rounded-lg transition-colors"
            >
              {saveMutation.isPending ? (
                <>
                  <FiLoader className="h-4 w-4 animate-spin" />
                  Saving...
                </>
              ) : saveMutation.isSuccess ? (
                <>
                  <FiCheck className="h-4 w-4" />
                  Saved
                </>
              ) : (
                'Save Configuration'
              )}
            </button>
            {isLoadingConfig && (
              <span className="text-xs text-gray-500 dark:text-gray-400">
                Loading configuration...
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Snapshot Schedule Dependency Notice */}
      <div className="bg-blue-50 dark:bg-blue-900/20 rounded-lg border border-blue-200 dark:border-blue-700 p-6">
        <div className="flex items-start gap-3">
          <FiCamera className="h-5 w-5 text-blue-600 dark:text-blue-400 flex-shrink-0 mt-0.5" />
          <div>
            <h4 className="text-sm font-semibold text-blue-900 dark:text-blue-200 mb-2">
              Impact on Automated Snapshots
            </h4>
            <p className="text-xs text-blue-700 dark:text-blue-300 mb-3">
              The Monthly Refresh Day and Reporting Deadline Day configured above also control when automated snapshots are taken:
            </p>
            <ul className="text-xs text-blue-700 dark:text-blue-300 space-y-2 ml-4 list-disc">
              <li>
                <strong>Day {config.monthlyRefreshDay - 1}</strong> (before refresh) — Snapshot captures final state before data is cleared
              </li>
              <li>
                <strong>Day {config.deadlineDay + 1}</strong> (after deadline) — Snapshot captures submitted state after PA updates
              </li>
            </ul>
            <div className="mt-3 pt-3 border-t border-blue-200 dark:border-blue-700">
              <p className="text-xs text-blue-600 dark:text-blue-400 italic flex items-start gap-2">
                <FiAlertCircle className="h-4 w-4 flex-shrink-0 mt-0.5" />
                <span>
                  If these calculated days overlap with existing scheduled snapshots (Day 2, 16, or 28), duplicates will be automatically skipped.
                  All snapshots run at <strong>3:00 AM SGT</strong> to avoid Midas refresh conflicts (11 AM, 6 PM, 11 PM).
                  See the Overview tab for the complete snapshot schedule.
                </span>
              </p>
            </div>
          </div>
        </div>
      </div>

      {/* Slack Channel Configuration */}
      <div className="bg-white dark:bg-slate-900 rounded-lg border-2 border-indigo-200 dark:border-indigo-800 overflow-hidden">
        <div className="p-6 border-b border-gray-200 dark:border-slate-700 bg-gradient-to-r from-indigo-50 to-purple-50 dark:from-indigo-950 dark:to-purple-950">
          <div className="flex items-center gap-3">
            {/* Slack Logo SVG */}
            <svg className="h-8 w-8 flex-shrink-0" viewBox="0 0 54 54" xmlns="http://www.w3.org/2000/svg">
              <g fill="none" fillRule="evenodd">
                <path d="M19.712.133a5.381 5.381 0 0 0-5.376 5.387 5.381 5.381 0 0 0 5.376 5.386h5.376V5.52A5.381 5.381 0 0 0 19.712.133m0 14.365H5.376A5.381 5.381 0 0 0 0 19.884a5.381 5.381 0 0 0 5.376 5.387h14.336a5.381 5.381 0 0 0 5.376-5.387 5.381 5.381 0 0 0-5.376-5.386" fill="#36C5F0"/>
                <path d="M53.76 19.884a5.381 5.381 0 0 0-5.376-5.386 5.381 5.381 0 0 0-5.376 5.386v5.387h5.376a5.381 5.381 0 0 0 5.376-5.387m-14.336 0V5.52A5.381 5.381 0 0 0 34.048.133a5.381 5.381 0 0 0-5.376 5.387v14.364a5.381 5.381 0 0 0 5.376 5.387 5.381 5.381 0 0 0 5.376-5.387" fill="#2EB67D"/>
                <path d="M34.048 54a5.381 5.381 0 0 0 5.376-5.387 5.381 5.381 0 0 0-5.376-5.386h-5.376v5.386A5.381 5.381 0 0 0 34.048 54m0-14.365h14.336a5.381 5.381 0 0 0 5.376-5.386 5.381 5.381 0 0 0-5.376-5.387H34.048a5.381 5.381 0 0 0-5.376 5.387 5.381 5.381 0 0 0 5.376 5.386" fill="#ECB22E"/>
                <path d="M0 34.249a5.381 5.381 0 0 0 5.376 5.386 5.381 5.381 0 0 0 5.376-5.386v-5.387H5.376A5.381 5.381 0 0 0 0 34.25m14.336 0v14.364A5.381 5.381 0 0 0 19.712 54a5.381 5.381 0 0 0 5.376-5.387V34.25a5.381 5.381 0 0 0-5.376-5.387 5.381 5.381 0 0 0-5.376 5.387" fill="#E01E5A"/>
              </g>
            </svg>
            <div>
              <h3 className="text-base font-semibold text-gray-900 dark:text-white">Slack Channel Configuration</h3>
              <p className="text-xs text-gray-600 dark:text-gray-300 mt-1">
                Configure Slack channels for notifications and reminders
              </p>
            </div>
          </div>
        </div>
        <div className="p-6 space-y-6">
          {/* Enable/Disable Slack Integration */}
          <div className="flex items-center justify-between p-4 bg-gray-50 dark:bg-slate-800 rounded-lg border border-gray-200 dark:border-slate-700">
            <div className="flex items-center gap-3">
              <FiBell className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
              <div>
                <p className="text-sm font-semibold text-gray-900 dark:text-white">
                  Enable Slack Integration
                </p>
                <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
                  Master switch for all Slack notifications and reminders
                </p>
              </div>
            </div>
            <div className="flex items-center gap-3">
              <span className={`text-xs font-medium ${slackEnabled ? 'text-indigo-600 dark:text-indigo-400' : 'text-gray-500 dark:text-gray-400'}`}>
                {slackEnabled ? 'Enabled' : 'Disabled'}
              </span>
              <button
                type="button"
                role="switch"
                aria-checked={slackEnabled}
                onClick={() => setSlackEnabled(!slackEnabled)}
                style={{
                  backgroundColor: slackEnabled ? '#4F46E5' : '#9CA3AF',
                  width: '56px',
                  height: '28px',
                  borderRadius: '9999px',
                  padding: '2px',
                  transition: 'background-color 0.3s ease',
                  cursor: 'pointer',
                  border: 'none',
                  position: 'relative',
                  display: 'flex',
                  alignItems: 'center',
                }}
              >
                <span
                  style={{
                    width: '24px',
                    height: '24px',
                    borderRadius: '50%',
                    backgroundColor: 'white',
                    boxShadow: '0 2px 4px rgba(0,0,0,0.2)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    transform: slackEnabled ? 'translateX(28px)' : 'translateX(0px)',
                    transition: 'transform 0.3s ease',
                  }}
                >
                  {slackEnabled ? (
                    <FiCheck className="h-3 w-3 text-indigo-600" />
                  ) : (
                    <FiX className="h-3 w-3 text-gray-400" />
                  )}
                </span>
              </button>
            </div>
          </div>

          {/* Reminder Channel */}
          <div className="space-y-2">
            <label className="block text-sm font-semibold text-gray-900 dark:text-white flex items-center gap-2">
              <FiSend className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
              Reminder Channel (for PST PA reminders)
            </label>
            <input
              type="text"
              placeholder="e.g., C01234ABCDE or paste channel URL"
              value={reminderChannelId}
              onChange={(e) => setReminderChannelId(e.target.value)}
              disabled={!slackEnabled}
              className="w-full px-3 py-2 border-2 border-indigo-200 dark:border-indigo-800 rounded-lg bg-white dark:bg-slate-800 text-gray-900 dark:text-white text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 disabled:opacity-50 disabled:cursor-not-allowed"
            />
            <p className="text-xs text-gray-500 dark:text-gray-400">
              All manual and automated reminders will be posted to this channel
            </p>
          </div>

          {/* Admin/Snapshot Channel */}
          <div className="space-y-2">
            <label className="block text-sm font-semibold text-gray-900 dark:text-white flex items-center gap-2">
              <FiCamera className="h-4 w-4 text-purple-600 dark:text-purple-400" />
              Admin Notification Channel (for snapshots)
            </label>
            <input
              type="text"
              placeholder="e.g., C01234ABCDE or paste channel URL"
              value={slackChannelId}
              onChange={(e) => setSlackChannelId(e.target.value)}
              disabled={!slackEnabled}
              className="w-full px-3 py-2 border-2 border-purple-200 dark:border-purple-800 rounded-lg bg-white dark:bg-slate-800 text-gray-900 dark:text-white text-sm focus:ring-2 focus:ring-purple-500 focus:border-purple-500 disabled:opacity-50 disabled:cursor-not-allowed"
            />
            <p className="text-xs text-gray-500 dark:text-gray-400">
              Snapshot publication notifications will be posted to this channel
            </p>
          </div>

          <div className="bg-blue-50 dark:bg-blue-900/20 rounded-lg p-3 border border-blue-200 dark:border-blue-800">
            <p className="text-xs text-blue-700 dark:text-blue-300">
              <strong>💡 Tip:</strong> Channel ID from Slack URL: https://example.slack.com/archives/<strong>C01234ABCDE</strong>
            </p>
          </div>

          {/* Save Button for Channels */}
          <div className="flex items-center gap-3 pt-2">
            <button
              onClick={handleSave}
              disabled={saveMutation.isPending || isLoadingConfig}
              className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700 disabled:bg-gray-400 disabled:cursor-not-allowed text-white text-sm font-medium rounded-lg transition-colors shadow-md"
            >
              {saveMutation.isPending ? (
                <>
                  <FiLoader className="h-4 w-4 animate-spin" />
                  Saving...
                </>
              ) : saveMutation.isSuccess ? (
                <>
                  <FiCheck className="h-4 w-4" />
                  Saved
                </>
              ) : (
                'Save Configuration'
              )}
            </button>
            {isLoadingConfig && (
              <span className="text-xs text-gray-500 dark:text-gray-400">
                Loading configuration...
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Message Templates */}
      <div className="bg-white dark:bg-slate-900 rounded-lg border border-gray-200 dark:border-slate-700 overflow-hidden">
        <div className="p-6 border-b border-gray-200 dark:border-slate-700">
          <h3 className="text-base font-semibold text-gray-900 dark:text-white mb-2">Message Templates</h3>
          <p className="text-xs text-gray-500 dark:text-gray-400 mb-3">
            Customize Slack message templates with variables:
            <code className="bg-gray-100 dark:bg-slate-800 px-1 py-0.5 rounded text-xs mx-1">
              {'{{variableName}}'}
            </code>
          </p>
          {!slackEnabled && (
            <div className="bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 rounded-lg p-3 flex items-start gap-2">
              <FiAlertCircle className="h-4 w-4 text-amber-600 dark:text-amber-400 flex-shrink-0 mt-0.5" />
              <p className="text-xs text-amber-700 dark:text-amber-300">
                <strong>Slack integration is disabled.</strong> Enable it above to use message templates for notifications.
              </p>
            </div>
          )}
        </div>

        {isLoadingTemplates ? (
          <div className="p-6 flex items-center justify-center">
            <FiLoader className="h-5 w-5 animate-spin text-gray-400" />
            <span className="ml-2 text-sm text-gray-500 dark:text-gray-400">Loading templates...</span>
          </div>
        ) : templatesError ? (
          <div className="p-6 text-center">
            <p className="text-sm text-red-600 dark:text-red-400 mb-2">
              Failed to load templates: {templatesError instanceof Error ? templatesError.message : 'Unknown error'}
            </p>
            <p className="text-xs text-gray-500 dark:text-gray-400">
              Check console for details or contact your administrator.
            </p>
          </div>
        ) : templates.length === 0 ? (
          <div className="p-6 text-center text-sm text-gray-500 dark:text-gray-400">
            No templates configured. Backend setup required.
          </div>
        ) : (
          <div className="p-6 space-y-4">
            {templates.map((template) => (
              <TemplateEditor
                key={template.templateType}
                template={template}
                onSave={handleSaveTemplate}
                saving={savingTemplateType === template.templateType}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

// ─── Re-knew Configuration Tab ───────────────────────────────────────────────

const MIME_LABELS: Record<string, string> = {
  'application/vnd.google-apps.spreadsheet': 'Sheet',
  'application/vnd.google-apps.document': 'Doc',
  'application/vnd.google-apps.presentation': 'Slides',
  'application/pdf': 'PDF',
};

function getMimeLabel(mimeType: string): string {
  return MIME_LABELS[mimeType] ?? 'Other';
}

function formatRelativeTime(isoString: string | null): string {
  if (!isoString) return 'Never';
  const diff = Date.now() - new Date(isoString).getTime();
  const minutes = Math.floor(diff / 60000);
  if (minutes < 1) return 'Just now';
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  return `${days} day${days > 1 ? 's' : ''} ago`;
}

// ─── System Prompt sub-section ───────────────────────────────────────────────

const SystemPromptSection: FC = () => {
  const queryClient = useQueryClient();
  const [draftContent, setDraftContent] = useState<string>('');
  const [initialised, setInitialised] = useState(false);

  const { data, isLoading, error } = useQuery<ReknewSystemPrompt>({
    queryKey: ['reknew-system-prompt'],
    queryFn: () => top40Service.fetchReknewSystemPrompt(),
    staleTime: 60 * 1000,
  });

  useEffect(() => {
    if (data && !initialised) {
      setDraftContent(data.content);
      setInitialised(true);
    }
  }, [data, initialised]);

  const saveMutation = useMutation({
    mutationFn: (content: string) => top40Service.updateReknewSystemPrompt(content),
    onSuccess: (updated) => {
      queryClient.setQueryData(['reknew-system-prompt'], updated);
      message.success('System prompt saved');
    },
    onError: (err: Error) => message.error(err.message || 'Failed to save'),
  });

  const resetMutation = useMutation({
    mutationFn: () => top40Service.resetReknewSystemPrompt(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['reknew-system-prompt'] });
      setInitialised(false);
      message.success('System prompt reset to default');
    },
    onError: (err: Error) => message.error(err.message || 'Failed to reset'),
  });

  if (isLoading) {
    return (
      <div className="flex items-center gap-2 text-sm text-gray-400 py-6 justify-center">
        <FiLoader className="animate-spin h-4 w-4" /> Loading system prompt…
      </div>
    );
  }

  if (error) {
    return (
      <p className="text-sm text-red-500 dark:text-red-400 italic py-4">
        Failed to load system prompt. {error instanceof Error ? error.message : ''}
      </p>
    );
  }

  return (
    <div className="space-y-4">
      {/* Status badge */}
      <div className="flex items-center gap-2">
        {data?.is_override ? (
          <span className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium rounded-full bg-amber-100 dark:bg-amber-900/40 text-amber-800 dark:text-amber-300 border border-amber-300 dark:border-amber-700">
            Custom — last edited by {data.updated_by ?? 'unknown'} on {data.updated_at ? new Date(data.updated_at).toLocaleDateString('en-SG', { day: '2-digit', month: 'short', year: 'numeric' }) : '—'}
          </span>
        ) : (
          <span className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium rounded-full bg-green-100 dark:bg-green-900/40 text-green-800 dark:text-green-300 border border-green-300 dark:border-green-700">
            Using default
          </span>
        )}
      </div>

      {/* Textarea */}
      <textarea
        value={draftContent}
        onChange={(e) => setDraftContent(e.target.value)}
        rows={14}
        className="w-full px-3 py-2.5 text-sm border border-gray-300 dark:border-slate-600 rounded-lg
                   bg-white dark:bg-slate-800 text-gray-900 dark:text-white
                   font-mono resize-y
                   focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
        placeholder="Enter Re-knew's system prompt…"
      />

      {/* Actions */}
      <div className="flex items-center gap-3">
        <button
          onClick={() => saveMutation.mutate(draftContent)}
          disabled={saveMutation.isPending || draftContent === data?.content}
          className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700
                     disabled:bg-gray-400 disabled:cursor-not-allowed
                     text-white text-sm font-medium rounded-lg transition-colors"
        >
          {saveMutation.isPending ? <><FiLoader className="h-4 w-4 animate-spin" /> Saving…</> : <><FiCheck className="h-4 w-4" /> Save</>}
        </button>

        {data?.is_override && (
          <button
            onClick={() => resetMutation.mutate()}
            disabled={resetMutation.isPending}
            className="inline-flex items-center gap-2 px-4 py-2
                       border border-gray-300 dark:border-slate-600
                       hover:bg-gray-50 dark:hover:bg-slate-700
                       disabled:opacity-50 disabled:cursor-not-allowed
                       text-gray-700 dark:text-gray-300 text-sm font-medium rounded-lg transition-colors"
          >
            {resetMutation.isPending ? <><FiLoader className="h-4 w-4 animate-spin" /> Resetting…</> : 'Reset to default'}
          </button>
        )}
      </div>
    </div>
  );
};

// ─── Knowledge Documents sub-section ─────────────────────────────────────────

const GOOGLE_AUTH_RESULT_KEY = 'google_auth_result';

const KnowledgeDocumentsSection: FC = () => {
  const queryClient = useQueryClient();
  const [driveUrl, setDriveUrl] = useState('');
  const [addError, setAddError] = useState<string | null>(null);
  const [showAuthError, setShowAuthError] = useState(false);
  const [refreshingIds, setRefreshingIds] = useState<Set<number>>(new Set());
  const [deletingIds, setDeletingIds] = useState<Set<number>>(new Set());
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);
  const popupRef = useRef<Window | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // ── Google auth status ──────────────────────────────────────────────────────
  const {
    data: authStatus,
    isLoading: authLoading,
    refetch: refetchAuth,
  } = useQuery({
    queryKey: ['google-auth-status'],
    queryFn: () => top40Service.fetchGoogleAuthStatus(),
    staleTime: 30 * 1000,
  });

  const isGoogleConnected = authStatus?.connected === true;

  // Clean up popup poll on unmount
  useEffect(() => {
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, []);

  const handleConnectGoogle = () => {
    const baseUrl = getBaseUrl();
    const popupWidth = 500;
    const popupHeight = 600;
    const left = window.screenX + (window.outerWidth - popupWidth) / 2;
    const top = window.screenY + (window.outerHeight - popupHeight) / 2;

    const popup = window.open(
      `${baseUrl}/auth/google/login?popup=true&frontend=omniagent-web&return_to=reknew_config`,
      'google-auth',
      `width=${popupWidth},height=${popupHeight},left=${left},top=${top},toolbar=no,menubar=no,location=no,scrollbars=yes,resizable=yes`,
    );

    if (!popup) {
      setAddError('Failed to open popup. Please allow popups for this site.');
      return;
    }

    popupRef.current = popup;
    const maxAttempts = 120; // 2 minutes
    let attempts = 0;
    let popupClosed = false;

    pollRef.current = setInterval(async () => {
      attempts += 1;

      try {
        if (popup.closed) popupClosed = true;
      } catch {
        // COOP may block this check
      }

      try {
        const status = await top40Service.fetchGoogleAuthStatus();
        if (status.connected) {
          clearInterval(pollRef.current!);
          pollRef.current = null;
          try { popup.close(); } catch { /* ignore */ }
          popupRef.current = null;
          queryClient.setQueryData(['google-auth-status'], status);
          setShowAuthError(false);
          setAddError(null);
          return;
        }
      } catch {
        // Ignore transient fetch errors during polling
      }

      if (popupClosed || attempts >= maxAttempts) {
        clearInterval(pollRef.current!);
        pollRef.current = null;
        popupRef.current = null;

        // Final check after popup closed
        try {
          const status = await top40Service.fetchGoogleAuthStatus();
          if (status.connected) {
            queryClient.setQueryData(['google-auth-status'], status);
            setShowAuthError(false);
            setAddError(null);
            return;
          }
        } catch { /* ignore */ }

        if (attempts >= maxAttempts) {
          setAddError('Authentication timed out. Please try again.');
        }
      }
    }, 1000);
  };

  // ── Documents query ─────────────────────────────────────────────────────────
  const { data: documents = [], isLoading, error } = useQuery<ReknewDocument[]>({
    queryKey: ['reknew-documents'],
    queryFn: () => top40Service.fetchReknewDocuments(),
    staleTime: 30 * 1000,
  });

  // ── Add document ────────────────────────────────────────────────────────────
  const addMutation = useMutation({
    mutationFn: (drive_url: string) => top40Service.addReknewDocument({ drive_url }),
    onSuccess: (newDoc) => {
      queryClient.setQueryData<ReknewDocument[]>(['reknew-documents'], (prev = []) => [newDoc, ...prev]);
      setDriveUrl('');
      setAddError(null);
      setShowAuthError(false);
      message.success('Document added. Re-knew will fetch it in the background.');
      // Poll once after 5s to pick up background fetch status
      setTimeout(() => {
        queryClient.invalidateQueries({ queryKey: ['reknew-documents'] });
      }, 5000);
    },
    onError: (err: Error) => {
      if ((err as any).isGoogleAuthError) {
        // Tokens expired between status check and submit — show connect button again
        queryClient.setQueryData(['google-auth-status'], { authenticated: false });
        setShowAuthError(true);
        setAddError(null);
      } else {
        setAddError(err.message || 'Failed to add document');
      }
    },
  });

  const toggleActiveMutation = useMutation({
    mutationFn: ({ id, is_active }: { id: number; is_active: boolean }) =>
      top40Service.patchReknewDocument(id, is_active),
    onMutate: async ({ id, is_active }) => {
      await queryClient.cancelQueries({ queryKey: ['reknew-documents'] });
      const prev = queryClient.getQueryData<ReknewDocument[]>(['reknew-documents']);
      queryClient.setQueryData<ReknewDocument[]>(['reknew-documents'], (docs = []) =>
        docs.map(d => d.id === id ? { ...d, is_active } : d)
      );
      return { prev };
    },
    onError: (err: Error, _vars, context) => {
      if (context?.prev) queryClient.setQueryData(['reknew-documents'], context.prev);
      message.error(err.message || 'Failed to update document');
    },
  });

  const handleRefresh = async (id: number) => {
    setRefreshingIds(prev => new Set(prev).add(id));
    try {
      const updated = await top40Service.refreshReknewDocument(id);
      queryClient.setQueryData<ReknewDocument[]>(['reknew-documents'], (docs = []) =>
        docs.map(d => d.id === id ? updated : d)
      );
      message.success('Document refreshed');
    } catch (err) {
      message.error(err instanceof Error ? err.message : 'Failed to refresh');
    } finally {
      setRefreshingIds(prev => { const s = new Set(prev); s.delete(id); return s; });
    }
  };

  const handleDelete = async (id: number) => {
    setDeletingIds(prev => new Set(prev).add(id));
    setConfirmDeleteId(null);
    try {
      await top40Service.deleteReknewDocument(id);
      queryClient.setQueryData<ReknewDocument[]>(['reknew-documents'], (docs = []) =>
        docs.filter(d => d.id !== id)
      );
      message.success('Document removed');
    } catch (err) {
      message.error(err instanceof Error ? err.message : 'Failed to delete');
    } finally {
      setDeletingIds(prev => { const s = new Set(prev); s.delete(id); return s; });
    }
  };

  const handleAdd = () => {
    setAddError(null);
    if (!driveUrl.trim()) { setAddError('Google Drive URL is required'); return; }
    addMutation.mutate(driveUrl.trim());
  };

  // ── Render ──────────────────────────────────────────────────────────────────
  return (
    <div className="space-y-6">
      {/* Add document form — gated behind Google auth */}
      <div className="bg-gray-50 dark:bg-slate-800/50 rounded-lg border border-gray-200 dark:border-slate-700 p-4 space-y-3">
        <h4 className="text-sm font-semibold text-gray-800 dark:text-gray-200">Add Document</h4>

        {authLoading ? (
          <div className="flex items-center gap-2 text-sm text-gray-400 py-2">
            <FiLoader className="animate-spin h-4 w-4" /> Checking Google connection…
          </div>
        ) : !isGoogleConnected ? (
          /* ── Not connected — show connect button ── */
          <div className="space-y-3">
            <p className="text-sm text-gray-600 dark:text-gray-400">
              Your Google Drive account is not connected. Connect it so Re-knew can access documents.
            </p>
            {showAuthError && (
              <p className="text-xs text-amber-700 dark:text-amber-400 flex items-center gap-1.5">
                <FiAlertCircle className="h-3.5 w-3.5 flex-shrink-0" />
                Google Drive connection expired. Please reconnect.
              </p>
            )}
            <button
              onClick={handleConnectGoogle}
              className="inline-flex items-center gap-2 px-4 py-2 bg-white dark:bg-slate-700
                         border-2 border-gray-300 dark:border-slate-500
                         hover:border-blue-400 dark:hover:border-blue-500
                         text-gray-800 dark:text-gray-200 text-sm font-medium rounded-lg transition-colors shadow-sm"
            >
              {/* Google "G" logo */}
              <svg className="h-4 w-4" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
                <path d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" fill="#4285F4"/>
                <path d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" fill="#34A853"/>
                <path d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l3.66-2.84z" fill="#FBBC05"/>
                <path d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" fill="#EA4335"/>
              </svg>
              Connect Google Drive
            </button>
          </div>
        ) : (
          /* ── Connected — show URL input ── */
          <div className="space-y-3">
            {authStatus?.email && (
              <p className="text-xs text-green-700 dark:text-green-400 flex items-center gap-1.5">
                <FiCheck className="h-3.5 w-3.5" />
                Connected as {authStatus.email}
              </p>
            )}
            <div className="flex flex-wrap gap-2 items-end">
              <div className="flex-1 min-w-[220px]">
                <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                  Google Drive URL
                </label>
                <input
                  type="text"
                  value={driveUrl}
                  onChange={e => setDriveUrl(e.target.value)}
                  onKeyDown={e => { if (e.key === 'Enter') handleAdd(); }}
                  placeholder="https://docs.google.com/spreadsheets/d/…"
                  className="w-full px-3 py-2 text-sm border border-gray-300 dark:border-slate-600 rounded-lg
                             bg-white dark:bg-slate-800 text-gray-900 dark:text-white
                             focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
                />
              </div>
              <button
                onClick={handleAdd}
                disabled={addMutation.isPending}
                className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700
                           disabled:opacity-50 disabled:cursor-not-allowed
                           text-white text-sm font-medium rounded-lg transition-colors self-end"
              >
                {addMutation.isPending ? <FiLoader className="h-4 w-4 animate-spin" /> : <FiPlus className="h-4 w-4" />}
                Add
              </button>
            </div>
            {addError && (
              <p className="text-xs text-red-600 dark:text-red-400 flex items-center gap-1.5">
                <FiAlertCircle className="h-3.5 w-3.5 flex-shrink-0" />
                {addError}
              </p>
            )}
          </div>
        )}
      </div>

      {/* Document list */}
      {isLoading ? (
        <div className="flex items-center gap-2 text-sm text-gray-400 py-6 justify-center">
          <FiLoader className="animate-spin h-4 w-4" /> Loading documents…
        </div>
      ) : error ? (
        <p className="text-sm text-red-500 dark:text-red-400 italic py-4">
          Failed to load documents. {error instanceof Error ? error.message : ''}
        </p>
      ) : documents.length === 0 ? (
        <p className="text-sm text-gray-400 dark:text-gray-500 italic text-center py-8">
          No documents configured yet. Add a Google Drive document above.
        </p>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-gray-200 dark:border-slate-700">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-gray-50 dark:bg-slate-900 text-left border-b border-gray-200 dark:border-slate-700">
                <th className="px-3 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide w-8">Active</th>
                <th className="px-3 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide">File name</th>
                <th className="px-3 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide w-16">Type</th>
                <th className="px-3 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide w-28">Last fetched</th>
                <th className="px-3 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide w-20">Status</th>
                <th className="px-3 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide w-20">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 dark:divide-slate-700">
              {documents.map(doc => (
                <tr key={doc.id} className="hover:bg-gray-50 dark:hover:bg-slate-700/40">
                  {/* Active toggle */}
                  <td className="px-3 py-3">
                    <input
                      type="checkbox"
                      checked={doc.is_active}
                      onChange={e => toggleActiveMutation.mutate({ id: doc.id, is_active: e.target.checked })}
                      className="w-4 h-4 text-blue-600 border-gray-300 dark:border-slate-600 rounded focus:ring-blue-500 cursor-pointer"
                      aria-label={`Toggle ${doc.drive_file_name}`}
                    />
                  </td>

                  {/* File name linked to Drive */}
                  <td className="px-3 py-3 max-w-[240px]">
                    <a
                      href={doc.web_view_link}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-blue-600 dark:text-blue-400 hover:underline font-medium truncate block"
                      title={doc.drive_file_name}
                    >
                      {doc.drive_file_name}
                    </a>
                  </td>

                  {/* MIME type label */}
                  <td className="px-3 py-3">
                    <span className="inline-flex items-center px-2 py-0.5 text-[11px] font-medium rounded
                                     bg-gray-100 dark:bg-slate-700 text-gray-600 dark:text-gray-300">
                      {getMimeLabel(doc.mime_type)}
                    </span>
                  </td>

                  {/* Last fetched relative time */}
                  <td className="px-3 py-3 text-xs text-gray-500 dark:text-gray-400 whitespace-nowrap">
                    {formatRelativeTime(doc.last_fetched_at)}
                  </td>

                  {/* Status badge */}
                  <td className="px-3 py-3">
                    {doc.last_fetch_status === null ? (
                      <span className="text-xs text-gray-400 dark:text-gray-500 italic">—</span>
                    ) : doc.last_fetch_status === 'ok' ? (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-medium rounded-full
                                       bg-green-100 dark:bg-green-900/40 text-green-700 dark:text-green-300">
                        <FiCheck className="h-3 w-3" /> ok
                      </span>
                    ) : (
                      <span
                        className="inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-medium rounded-full cursor-help
                                   bg-red-100 dark:bg-red-900/40 text-red-700 dark:text-red-300"
                        title={doc.fetch_error ?? 'Unknown error'}
                      >
                        <FiAlertCircle className="h-3 w-3" /> error
                      </span>
                    )}
                  </td>

                  {/* Actions: refresh + delete */}
                  <td className="px-3 py-3">
                    <div className="flex items-center gap-1.5">
                      <button
                        onClick={() => handleRefresh(doc.id)}
                        disabled={refreshingIds.has(doc.id)}
                        className="p-1.5 text-gray-400 hover:text-blue-600 dark:hover:text-blue-400
                                   rounded hover:bg-blue-50 dark:hover:bg-blue-900/30
                                   disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
                        title="Re-fetch document from Drive"
                        aria-label="Refresh"
                      >
                        <FiRefreshCw className={`h-3.5 w-3.5 ${refreshingIds.has(doc.id) ? 'animate-spin' : ''}`} />
                      </button>

                      {confirmDeleteId === doc.id ? (
                        <div className="flex items-center gap-1">
                          <button
                            onClick={() => handleDelete(doc.id)}
                            disabled={deletingIds.has(doc.id)}
                            className="px-2 py-0.5 text-[11px] font-medium text-white bg-red-600 hover:bg-red-700
                                       disabled:opacity-50 rounded transition-colors"
                          >
                            {deletingIds.has(doc.id) ? '…' : 'Confirm'}
                          </button>
                          <button
                            onClick={() => setConfirmDeleteId(null)}
                            className="px-2 py-0.5 text-[11px] font-medium text-gray-600 dark:text-gray-300
                                       border border-gray-300 dark:border-slate-600 rounded hover:bg-gray-50 dark:hover:bg-slate-700 transition-colors"
                          >
                            Cancel
                          </button>
                        </div>
                      ) : (
                        <button
                          onClick={() => setConfirmDeleteId(doc.id)}
                          className="p-1.5 text-gray-400 hover:text-red-600 dark:hover:text-red-400
                                     rounded hover:bg-red-50 dark:hover:bg-red-900/30 transition-colors"
                          title="Remove document"
                          aria-label="Delete"
                        >
                          <FiTrash2 className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};

// ─── Combined Re-knew Config Tab ──────────────────────────────────────────────

type ReknewSubTab = 'system-prompt' | 'documents';

const ReknewConfigTab: FC = () => {
  const [subTab, setSubTab] = useState<ReknewSubTab>('system-prompt');

  return (
    <div className="space-y-4">
      {/* Sub-tab bar */}
      <div className="flex gap-1 border-b border-gray-200 dark:border-slate-700">
        {([
          { id: 'system-prompt' as const, label: 'System Prompt' },
          { id: 'documents' as const, label: 'Knowledge Documents' },
        ]).map(t => (
          <button
            key={t.id}
            onClick={() => setSubTab(t.id)}
            className={`px-4 py-2 text-sm font-medium rounded-t-lg transition-colors whitespace-nowrap ${
              subTab === t.id
                ? 'bg-white dark:bg-slate-800 text-blue-600 dark:text-blue-400 border-b-2 border-blue-600 dark:border-blue-400'
                : 'text-gray-600 dark:text-gray-400 hover:text-gray-900 dark:hover:text-gray-200 hover:bg-gray-50 dark:hover:bg-slate-700/50'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {subTab === 'system-prompt' && (
        <div className="bg-white dark:bg-slate-900 rounded-lg border border-gray-200 dark:border-slate-700 overflow-hidden">
          <div className="p-6 border-b border-gray-200 dark:border-slate-700">
            <h3 className="text-base font-semibold text-gray-900 dark:text-white mb-1">System Prompt</h3>
            <p className="text-xs text-gray-500 dark:text-gray-400">
              Customise Re-knew's persona and instructions. Saving overrides the built-in default; resetting restores it.
            </p>
          </div>
          <div className="p-6">
            <SystemPromptSection />
          </div>
        </div>
      )}

      {subTab === 'documents' && (
        <div className="bg-white dark:bg-slate-900 rounded-lg border border-gray-200 dark:border-slate-700 overflow-hidden">
          <div className="p-6 border-b border-gray-200 dark:border-slate-700">
            <h3 className="text-base font-semibold text-gray-900 dark:text-white mb-1">Knowledge Documents</h3>
            <p className="text-xs text-gray-500 dark:text-gray-400">
              Manage the Google Drive documents Re-knew uses as context. Active documents are fetched and indexed automatically.
            </p>
          </div>
          <div className="p-6">
            <KnowledgeDocumentsSection />
          </div>
        </div>
      )}
    </div>
  );
};

// ─── New Cycle Form ───────────────────────────────────────────────────────────

const NewCycleForm: FC<{ onSuccess: () => void }> = ({ onSuccess }) => {
  const [selectedOption, setSelectedOption] = useState(0);
  const [baselineMonth, setBaselineMonth] = useState('');
  const [baselineLabel, setBaselineLabel] = useState('');
  const [targetLabel, setTargetLabel] = useState('');

  const selected = HALF_YEAR_OPTIONS[selectedOption];

  const mutation = useMutation({
    mutationFn: (payload: CreateCycleRequest) => top40Service.createReportingCycle(payload),
    onSuccess: (cycle: ReportingCycle) => {
      message.success(`Reporting cycle "${cycle.name}" created successfully`);
      onSuccess();
    },
    onError: (err: Error) => {
      message.error(err.message || 'Failed to create reporting cycle');
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!baselineMonth || !baselineLabel || !targetLabel) {
      message.warning('Please fill in all fields before creating the cycle');
      return;
    }
    mutation.mutate({
      name: `${selected.half} ${selected.year}`,
      half: selected.half,
      year: selected.year,
      startMonth: selected.startMonth,
      endMonth: selected.endMonth,
      baselineMonth,
      baselineLabel,
      targetLabel,
      currentPeriod: selected.startMonth,
    });
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-4 max-w-lg">
      <div>
        <label className="block text-xs font-semibold text-gray-600 dark:text-gray-300 mb-1">Reporting Period</label>
        <select
          value={selectedOption}
          onChange={e => setSelectedOption(Number(e.target.value))}
          className="w-full px-3 py-2 text-sm border border-gray-300 dark:border-slate-600 rounded-lg bg-white dark:bg-slate-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500"
        >
          {HALF_YEAR_OPTIONS.map((opt, i) => (
            <option key={opt.label} value={i}>{opt.label}</option>
          ))}
        </select>
      </div>
      <div>
        <label className="block text-xs font-semibold text-gray-600 dark:text-gray-300 mb-1">
          Baseline Month <span className="text-gray-400 font-normal">(YYYY-MM, e.g. 2026-06)</span>
        </label>
        <input
          type="text"
          value={baselineMonth}
          onChange={e => setBaselineMonth(e.target.value)}
          placeholder="2026-06"
          pattern="\d{4}-\d{2}"
          className="w-full px-3 py-2 text-sm border border-gray-300 dark:border-slate-600 rounded-lg bg-white dark:bg-slate-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
      </div>
      <div>
        <label className="block text-xs font-semibold text-gray-600 dark:text-gray-300 mb-1">
          Baseline Column Label <span className="text-gray-400 font-normal">(shown in table header)</span>
        </label>
        <input
          type="text"
          value={baselineLabel}
          onChange={e => setBaselineLabel(e.target.value)}
          placeholder="Baseline [Jun 2026]"
          className="w-full px-3 py-2 text-sm border border-gray-300 dark:border-slate-600 rounded-lg bg-white dark:bg-slate-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
      </div>
      <div>
        <label className="block text-xs font-semibold text-gray-600 dark:text-gray-300 mb-1">
          Target Column Label <span className="text-gray-400 font-normal">(shown in table header)</span>
        </label>
        <input
          type="text"
          value={targetLabel}
          onChange={e => setTargetLabel(e.target.value)}
          placeholder="H2 2026 Targets"
          className="w-full px-3 py-2 text-sm border border-gray-300 dark:border-slate-600 rounded-lg bg-white dark:bg-slate-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
      </div>
      <button
        type="submit"
        disabled={mutation.isPending}
        className="flex items-center gap-2 px-4 py-2 text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed rounded-lg transition-colors"
      >
        <FiPlusCircle className="h-4 w-4" />
        {mutation.isPending ? 'Creating…' : 'Create Cycle'}
      </button>
    </form>
  );
};

// ─── Main Admin Modal ─────────────────────────────────────────────────────────

interface AdminModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export const AdminModal: FC<AdminModalProps> = ({ isOpen, onClose }) => {
  const [activeTab, setActiveTab] = useState<Tab>('snapshots');
  const queryClient = useQueryClient();
  const { cycle } = useReportingCycle();
  const [isSnapshotting, setIsSnapshotting] = useState(false);
  const contentRef = useRef<HTMLDivElement>(null);

  // Fetch notification config for snapshot schedule display
  const { data: notificationConfig } = useQuery({
    queryKey: ['notification-config'],
    queryFn: () => top40Service.fetchNotificationConfig(),
    staleTime: 5 * 60 * 1000,
  });

  // Handle tab change with scroll to top
  const handleTabChange = (tab: Tab) => {
    setActiveTab(tab);
    // Immediately scroll to top
    if (contentRef.current) {
      contentRef.current.scrollTop = 0;
    }
    // Also scroll after a delay to catch async content loading
    setTimeout(() => {
      if (contentRef.current) {
        contentRef.current.scrollTop = 0;
      }
    }, 100);
  };

  const handleManualSnapshot = async () => {
    setIsSnapshotting(true);
    try {
      await top40Service.triggerManualSnapshot();
      message.success('Snapshot taken successfully');
      queryClient.invalidateQueries({ queryKey: ['top40-snapshots'] });
    } catch (err) {
      message.error(err instanceof Error ? err.message : 'Failed to take snapshot');
    } finally {
      setIsSnapshotting(false);
    }
  };

  if (!isOpen) return null;

  return createPortal(
    <div className="fixed inset-0 z-[9999] flex items-center justify-center p-4">
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/50 backdrop-blur-sm transition-opacity"
        onClick={onClose}
      />

      {/* Modal */}
      <div className="relative w-[90vw] max-w-[1200px] max-h-[90vh] bg-gray-100 dark:bg-slate-800 rounded-2xl shadow-2xl flex flex-col overflow-hidden">
        {/* Fixed Header Section */}
        <div className="flex-shrink-0 bg-white dark:bg-slate-800">
          {/* Header */}
          <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200 dark:border-slate-700">
            <div>
              <h2 className="text-xl font-bold text-gray-900 dark:text-white">Admin Panel</h2>
              <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
                Manage snapshots, reporting cycles, and scorecard configuration
              </p>
            </div>
            <button
              onClick={onClose}
              className="p-2 text-gray-400 hover:text-gray-600 dark:hover:text-gray-200 hover:bg-gray-100 dark:hover:bg-slate-700 rounded-lg transition-colors"
              title="Close"
            >
              <FiX className="h-5 w-5" />
            </button>
          </div>

          {/* Monthly Refresh Alert (shows only when manual intervention needed) */}
          <div className="px-6 pt-3">
            <MonthlyRefreshAlert />
          </div>

          {/* Tabs */}
          <div className="flex items-center gap-1 px-6 pt-3 pb-0 border-b border-gray-200 dark:border-slate-700 overflow-x-auto">
            {TABS.map(tab => (
              <button
                key={tab.id}
                onClick={() => handleTabChange(tab.id)}
                className={`flex items-center gap-2 px-4 py-2.5 text-sm font-medium rounded-t-lg transition-colors whitespace-nowrap ${
                  activeTab === tab.id
                    ? 'bg-white dark:bg-slate-800 text-blue-600 dark:text-blue-400 border-b-2 border-blue-600 dark:border-blue-400'
                    : 'text-gray-600 dark:text-gray-400 hover:text-gray-900 dark:hover:text-gray-200 hover:bg-gray-50 dark:hover:bg-slate-700/50'
                }`}
              >
                {tab.icon}
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        {/* Scrollable Content */}
        <div ref={contentRef} className="flex-1 overflow-y-auto overflow-x-hidden p-6 bg-gray-50 dark:bg-slate-900">
          {activeTab === 'snapshots' && (
            <div className="space-y-6">
              {/* User Access Approvals */}
              <div className="bg-gradient-to-br from-green-50 to-emerald-50 dark:from-slate-800 dark:to-slate-900 rounded-lg border-2 border-green-300 dark:border-green-700 p-8 shadow-md">
                <h3 className="text-xl font-bold text-gray-900 dark:text-white mb-3">User Access Approvals</h3>
                <p className="text-sm text-gray-700 dark:text-gray-300 mb-8 leading-relaxed">
                  Review and approve pending OAuth role requests for TopX Impact Scorecard access.
                </p>
                <div className="inline-block">
                  <a
                    href="https://oauth.example.com/request-approval/pending"
                    target="_blank"
                    rel="noopener noreferrer"
                    style={{
                      background: 'linear-gradient(to right, #059669, #10b981)',
                      padding: '16px 32px',
                      fontSize: '16px',
                      fontWeight: '700',
                      color: '#ffffff',
                      border: 'none',
                      borderRadius: '12px',
                      boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.1), 0 2px 4px -2px rgb(0 0 0 / 0.1)',
                      cursor: 'pointer',
                      transition: 'all 0.2s',
                      textDecoration: 'none',
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: '12px'
                    }}
                    className="hover:shadow-2xl"
                  >
                    <FiUserCheck style={{ width: '24px', height: '24px' }} />
                    <span>Review Pending Requests</span>
                    <FiExternalLink style={{ width: '18px', height: '18px' }} />
                  </a>
                </div>
              </div>

              <div className="bg-gradient-to-br from-indigo-50 to-blue-50 dark:from-slate-800 dark:to-slate-900 rounded-lg border-2 border-indigo-300 dark:border-indigo-700 p-8 shadow-md">
                <h3 className="text-xl font-bold text-gray-900 dark:text-white mb-3">Manual Snapshot</h3>
                <p className="text-sm text-gray-700 dark:text-gray-300 mb-8 leading-relaxed">
                  Capture the current table state as a point-in-time snapshot. Useful before or after bulk data entry.
                </p>
                <div className="inline-block">
                  <button
                    onClick={handleManualSnapshot}
                    disabled={isSnapshotting || cycle.id === 0}
                    style={{
                      background: (isSnapshotting || cycle.id === 0)
                        ? 'linear-gradient(to right, #9ca3af, #9ca3af)'
                        : 'linear-gradient(to right, #4f46e5, #3b82f6)',
                      padding: '16px 32px',
                      fontSize: '16px',
                      fontWeight: '700',
                      color: '#ffffff',
                      border: 'none',
                      borderRadius: '12px',
                      boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.1), 0 2px 4px -2px rgb(0 0 0 / 0.1)',
                      cursor: (isSnapshotting || cycle.id === 0) ? 'not-allowed' : 'pointer',
                      transition: 'all 0.2s'
                    }}
                    className="flex items-center gap-3 hover:shadow-2xl"
                  >
                    <FiCamera style={{ width: '24px', height: '24px' }} />
                    <span>{isSnapshotting ? 'Taking snapshot…' : 'Take Snapshot Now'}</span>
                  </button>
                </div>
                {cycle.id === 0 && (
                  <p className="text-sm text-amber-700 dark:text-amber-400 mt-4 flex items-center gap-2">
                    <svg className="h-5 w-5" fill="currentColor" viewBox="0 0 20 20">
                      <path fillRule="evenodd" d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l5.58 9.92c.75 1.334-.213 2.98-1.742 2.98H4.42c-1.53 0-2.493-1.646-1.743-2.98l5.58-9.92zM11 13a1 1 0 11-2 0 1 1 0 012 0zm-1-8a1 1 0 00-1 1v3a1 1 0 002 0V6a1 1 0 00-1-1z" clipRule="evenodd" />
                    </svg>
                    Waiting for backend API to become available
                  </p>
                )}
              </div>

              <div className="bg-white dark:bg-slate-900 rounded-lg border border-gray-200 dark:border-slate-700 overflow-hidden">
                <div className="p-6 border-b border-gray-200 dark:border-slate-700">
                  <h3 className="text-base font-semibold text-gray-900 dark:text-white mb-2">Snapshot History</h3>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    All snapshots taken for the active cycle ({cycle.name}). Automated snapshots run on the 2nd, 16th, and 28th of each month.
                  </p>
                </div>
                <div className="max-h-[40vh] overflow-y-auto p-6">
                  {cycle.id > 0 ? (
                    <SnapshotHistory cycleId={cycle.id} />
                  ) : (
                    <p className="text-sm text-gray-400 dark:text-gray-500 italic">
                      Snapshot history will appear here once the backend is deployed.
                    </p>
                  )}
                </div>
              </div>

              {/* Automated Snapshot Schedule (dynamic based on config) */}
              <div className="bg-blue-50 dark:bg-blue-900/20 rounded-lg border border-blue-200 dark:border-blue-700 p-6">
                <div className="flex items-start gap-3">
                  <svg className="h-5 w-5 text-blue-600 dark:text-blue-400 flex-shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 9a2 2 0 012-2h.93a2 2 0 001.664-.89l.812-1.22A2 2 0 0110.07 4h3.86a2 2 0 011.664.89l.812 1.22A2 2 0 0018.07 7H19a2 2 0 012 2v9a2 2 0 01-2 2H5a2 2 0 01-2-2V9z" />
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 13a3 3 0 11-6 0 3 3 0 016 0z" />
                  </svg>
                  <div className="flex-1">
                    <h4 className="text-sm font-semibold text-blue-900 dark:text-blue-200 mb-2">
                      Automated Snapshot Schedule
                    </h4>
                    <p className="text-xs text-blue-700 dark:text-blue-300 mb-3">
                      Snapshots are automatically taken at <strong>3:00 AM SGT</strong> (avoiding Midas refresh at 11 AM, 6 PM, 11 PM) on the following days each month:
                    </p>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-xs text-blue-800 dark:text-blue-300">
                      <div className="flex items-start gap-2">
                        <span className="text-blue-600 dark:text-blue-400 font-bold mt-0.5">•</span>
                        <div>
                          <strong>Day {(notificationConfig?.monthlyRefreshDay ?? 6) - 1}</strong> — Before monthly data refresh
                          <div className="text-blue-600 dark:text-blue-400 text-[11px] mt-0.5">Captures final state before Health Flags/Summaries are cleared</div>
                        </div>
                      </div>
                      <div className="flex items-start gap-2">
                        <span className="text-blue-600 dark:text-blue-400 font-bold mt-0.5">•</span>
                        <div>
                          <strong>Day {(notificationConfig?.deadlineDay ?? 14) + 1}</strong> — After reporting deadline
                          <div className="text-blue-600 dark:text-blue-400 text-[11px] mt-0.5">Captures submitted state after PAs complete updates</div>
                        </div>
                      </div>
                      <div className="flex items-start gap-2">
                        <span className="text-blue-600 dark:text-blue-400 font-bold mt-0.5">•</span>
                        <div>
                          <strong>Day 2</strong> — Early month baseline
                          <div className="text-blue-600 dark:text-blue-400 text-[11px] mt-0.5">Start of month checkpoint</div>
                        </div>
                      </div>
                      <div className="flex items-start gap-2">
                        <span className="text-blue-600 dark:text-blue-400 font-bold mt-0.5">•</span>
                        <div>
                          <strong>Day 16</strong> — Mid-month checkpoint
                          <div className="text-blue-600 dark:text-blue-400 text-[11px] mt-0.5">Tracks progress midway through reporting cycle</div>
                        </div>
                      </div>
                      <div className="flex items-start gap-2 md:col-span-2">
                        <span className="text-blue-600 dark:text-blue-400 font-bold mt-0.5">•</span>
                        <div>
                          <strong>Day 28</strong> — End of month checkpoint
                          <div className="text-blue-600 dark:text-blue-400 text-[11px] mt-0.5">Final state before month transitions</div>
                        </div>
                      </div>
                    </div>
                    <div className="mt-3 pt-3 border-t border-blue-200 dark:border-blue-700">
                      <p className="text-[11px] text-blue-600 dark:text-blue-400 italic">
                        ⚠️ Snapshot times are configured to avoid conflicts with Midas daily refresh (11 AM, 6 PM, 11 PM SGT). Snapshots run at 3:00 AM SGT to ensure data consistency.
                      </p>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          )}

          {activeTab === 'mom-health' && (
            <div className="space-y-6">
              {/* Section 1: MoM Impact Health Trend */}
              <div className="bg-white dark:bg-slate-900 rounded-lg border border-gray-200 dark:border-slate-700 overflow-hidden">
                <div className="p-6 border-b border-gray-200 dark:border-slate-700">
                  <h3 className="text-base font-semibold text-gray-900 dark:text-white mb-2">
                    MoM Impact Health Trend
                  </h3>
                  <p className="text-xs text-gray-500 dark:text-gray-400 mb-2">
                    Month-over-month distribution of Impact Health Flag for launched initiatives only (last 6 months).
                  </p>
                  <div className="bg-blue-50 dark:bg-blue-900/20 rounded border border-blue-200 dark:border-blue-700 p-3 mt-2">
                    <p className="text-xs text-blue-700 dark:text-blue-300 flex items-start gap-2">
                      <FiCamera className="h-3.5 w-3.5 flex-shrink-0 mt-0.5" />
                      <span>
                        <strong>Data Source:</strong> Uses Day 28 (month-end) snapshot for each month to ensure consistent comparisons.
                        Falls back to the latest manual snapshot if automated Day 28 snapshot is not available.
                      </span>
                    </p>
                  </div>
                </div>
                <div className="max-h-[60vh] overflow-y-auto p-6">
                  {cycle.id > 0 ? (
                    <MomHealthChart cycleId={cycle.id} />
                  ) : (
                    <p className="text-sm text-gray-400 dark:text-gray-500 italic text-center py-6">
                      Chart will appear once the backend reporting cycle is active.
                    </p>
                  )}
                </div>
              </div>

              {/* Section 2: Initiatives with Calibrated Targets */}
              <div className="bg-white dark:bg-slate-900 rounded-lg border border-gray-200 dark:border-slate-700 overflow-hidden">
                <div className="p-6 border-b border-gray-200 dark:border-slate-700">
                  <h3 className="text-base font-semibold text-gray-900 dark:text-white mb-2">
                    Initiatives with Calibrated Targets
                  </h3>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Initiatives that have revised their baseline or target values, with revision history and current status.
                  </p>
                </div>
                <div className="max-h-[60vh] overflow-y-auto p-6">
                  {cycle.id > 0 ? (
                    <CalibratedTargetsTable cycleId={cycle.id} />
                  ) : (
                    <p className="text-sm text-gray-400 dark:text-gray-500 italic text-center py-6">
                      Calibrated targets will appear once the backend reporting cycle is active.
                    </p>
                  )}
                </div>
              </div>
            </div>
          )}

          {activeTab === 'data-progress' && (
            <div className="bg-white dark:bg-slate-900 rounded-lg border border-gray-200 dark:border-slate-700 overflow-hidden">
              <div className="p-6 border-b border-gray-200 dark:border-slate-700">
                <h3 className="text-base font-semibold text-gray-900 dark:text-white mb-2">Compliance</h3>
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  TF-level reporting compliance for Impact Health Flag, Impact Summary, and Actuals — identify and address delays by team clusters — {cycle.lastCompletePeriod ? formatPeriodLabel(cycle.lastCompletePeriod) : 'current period'}.
                </p>
              </div>
              <div className="max-h-[60vh] overflow-y-auto p-6">
                {cycle.id > 0 ? (
                  <DataProgressTable cycleId={cycle.id} period={cycle.lastCompletePeriod} />
                ) : (
                  <p className="text-sm text-gray-400 dark:text-gray-500 italic text-center py-6">
                    Compliance data will appear once the backend reporting cycle is active.
                  </p>
                )}
              </div>
            </div>
          )}

          {activeTab === 'deadlines' && (
            <DeadlineConfigSection />
          )}

          {activeTab === 'aop-config' && (() => {
            const [currentYear, nextYear] = getAopYears(cycle);
            return (
              <div className="bg-white dark:bg-slate-900 rounded-lg border border-gray-200 dark:border-slate-700 overflow-hidden">
                <div className="p-6 border-b border-gray-200 dark:border-slate-700">
                  <h3 className="text-base font-semibold text-gray-900 dark:text-white mb-2">AOP Initiative Configuration</h3>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Flag which initiatives contribute to AOP {currentYear} and/or AOP {nextYear} onwards, and specify which business verticals they impact.
                    Business Verticals are independent of timing—they can be set for any initiative. The AOP year flags control when the impact occurs (current vs future).
                    Used in the Executive Summary page AOP charts.
                  </p>
                </div>
                <div className="max-h-[60vh] overflow-y-auto p-6">
                  <AopFlagsTable />
                </div>
              </div>
            );
          })()}

          {activeTab === 'configure-reknew' && (
            <ReknewConfigTab />
          )}

          {activeTab === 'cycles' && (
            <div className="space-y-6">
              {/* Active Cycle */}
              <div className="bg-white dark:bg-slate-900 rounded-lg border border-gray-200 dark:border-slate-700 overflow-hidden">
                <div className="p-6 border-b border-gray-200 dark:border-slate-700">
                  <h3 className="text-base font-semibold text-gray-900 dark:text-white mb-2">Active Reporting Cycle</h3>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Current reporting cycle in use across the scorecard.
                  </p>
                </div>
                <div className="p-6">
                  {cycle.id > 0 ? (
                    <div className="bg-green-50 dark:bg-green-900/20 border-2 border-green-500 dark:border-green-600 rounded-lg p-4">
                      <div className="flex items-start justify-between">
                        <div className="space-y-2">
                          <div className="flex items-center gap-2">
                            <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-bold bg-green-600 text-white">
                              ACTIVE
                            </span>
                            <h4 className="text-lg font-bold text-gray-900 dark:text-white">
                              {cycle.name}
                            </h4>
                          </div>
                          <div className="grid grid-cols-2 gap-x-8 gap-y-2 text-sm">
                            <div>
                              <span className="text-gray-500 dark:text-gray-400">Period:</span>{' '}
                              <span className="font-medium text-gray-900 dark:text-white">
                                {cycle.startMonth} to {cycle.endMonth}
                              </span>
                            </div>
                            <div>
                              <span className="text-gray-500 dark:text-gray-400">Baseline:</span>{' '}
                              <span className="font-medium text-gray-900 dark:text-white">
                                {formatPeriodFull(cycle.baselineMonth)}
                              </span>
                            </div>
                            <div>
                              <span className="text-gray-500 dark:text-gray-400">Target:</span>{' '}
                              <span className="font-medium text-gray-900 dark:text-white">
                                {cycle.targetLabel}
                              </span>
                            </div>
                            <div>
                              <span className="text-gray-500 dark:text-gray-400">Last Complete Period:</span>{' '}
                              <span className="font-medium text-gray-900 dark:text-white">
                                {formatPeriodFull(cycle.lastCompletePeriod)}
                              </span>
                            </div>
                          </div>
                        </div>
                      </div>
                    </div>
                  ) : (
                    <p className="text-sm text-gray-400 dark:text-gray-500 italic text-center py-6">
                      No active reporting cycle configured yet.
                    </p>
                  )}
                </div>
              </div>

              {/* Past Cycles (Read-only) */}
              <div className="bg-white dark:bg-slate-900 rounded-lg border border-gray-200 dark:border-slate-700 overflow-hidden">
                <div className="p-6 border-b border-gray-200 dark:border-slate-700">
                  <h3 className="text-base font-semibold text-gray-900 dark:text-white mb-2">Historical Cycles</h3>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Past reporting cycles for reference. View-only.
                  </p>
                </div>
                <div className="p-6">
                  <PastCyclesList activeCycleId={cycle.id} />
                </div>
              </div>

              {/* Create New Cycle Form */}
              <div className="bg-white dark:bg-slate-900 rounded-lg border border-gray-200 dark:border-slate-700 overflow-hidden">
                <div className="p-6 border-b border-gray-200 dark:border-slate-700">
                  <h3 className="text-base font-semibold text-gray-900 dark:text-white mb-2">Onboard New Reporting Cycle</h3>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Configure H2 2026 or future half-year cycles. Setting a new cycle as active will update all column headers across the scorecard.
                  </p>
                </div>
                <div className="p-6">
                  <NewCycleForm
                    onSuccess={() => {
                      queryClient.invalidateQueries({ queryKey: ['top40-cycles'] });
                      queryClient.invalidateQueries({ queryKey: ['top40-active-cycle'] });
                    }}
                  />
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>,
    document.body
  );
};

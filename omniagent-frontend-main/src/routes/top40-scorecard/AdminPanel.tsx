import { FC, useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { FiArrowLeft, FiCamera, FiPlusCircle, FiClock, FiList, FiLoader, FiCheck, FiX, FiEdit2, FiUserCheck, FiExternalLink } from 'react-icons/fi';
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
} from '@services/top40Service';
import type { Metric } from './components/MetricsTable';
import { useTilePermissions } from '@hooks/useTilePermissions';
import { useReportingCycle } from '@hooks/useReportingCycle';
import { TOP40_SCORECARD_PATH } from './index';

/** Admin role for TopX scorecard: ti-plf-analytics-portal-topx-impact-score-card-admin */
const TOP40_AGENT_NAME = 'top40_scorecard';

const HALF_YEAR_OPTIONS = [
  { label: 'H1 2026 (Jan–Jun 2026)', half: 'H1' as const, year: 2026, startMonth: '2026-01', endMonth: '2026-06' },
  { label: 'H2 2026 (Jul–Dec 2026)', half: 'H2' as const, year: 2026, startMonth: '2026-07', endMonth: '2026-12' },
  { label: 'H1 2027 (Jan–Jun 2027)', half: 'H1' as const, year: 2027, startMonth: '2027-01', endMonth: '2027-06' },
];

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

const snapshotTypeLabel: Record<SnapshotSummary['snapshotType'], string> = {
  biweekly_2nd: '2nd (Monthly reset)',
  biweekly_16th: '16th (Mid-month)',
  monthly_28th: '28th (Month close)',
  manual: 'Manual',
};

// ─── AOP Flags Table ─────────────────────────────────────────────────────────

const AOP_VERTICALS = ['ACE', 'Ads', 'Ecomm/Mart', 'Express', 'GFin', 'Mobility', 'Others'];

type AopImpactLevel = 'AOP Critical' | 'AOP Relevant' | 'No AOP Impact';

const AopFlagsTable: FC = () => {
  const queryClient = useQueryClient();
  const [editingVerticalsId, setEditingVerticalsId] = useState<number | null>(null);
  const [editVerticals, setEditVerticals] = useState<string[]>([]);
  const [settingAopId, setSettingAopId] = useState<number | null>(null);
  const [savingVerticalsId, setSavingVerticalsId] = useState<number | null>(null);

  const { data: initiatives = [], isLoading } = useQuery<Metric[]>({
    queryKey: ['top40-initiatives-aop'],
    queryFn: async () => {
      const json = await top40Service.fetchInitiatives();
      return (json as any[]).map(transformInitiative);
    },
  });

  // AOP impact mutation — optimistic update so UI flips immediately regardless of backend timing
  const setAopImpactMutation = useMutation({
    mutationFn: ({ id, newValue, aopVerticals }: { id: number; newValue: AopImpactLevel; aopVerticals: string[] }) =>
      top40Service.updateInitiative(id, {
        aopImpact: newValue,
        aopVerticals: newValue !== 'No AOP Impact' ? aopVerticals : [],
      }),
    onMutate: async ({ id, newValue, aopVerticals }) => {
      await queryClient.cancelQueries({ queryKey: ['top40-initiatives-aop'] });
      const previousInitiatives = queryClient.getQueryData<Metric[]>(['top40-initiatives-aop']);
      queryClient.setQueryData<Metric[]>(['top40-initiatives-aop'], (prev = []) =>
        prev.map(i => i.id === id
          ? { ...i, aopImpact: newValue, aopVerticals: newValue !== 'No AOP Impact' ? aopVerticals : [] }
          : i
        )
      );
      return { previousInitiatives };
    },
    onError: (err, _vars, context) => {
      if (context?.previousInitiatives) {
        queryClient.setQueryData(['top40-initiatives-aop'], context.previousInitiatives);
      }
      message.error(err instanceof Error ? err.message : 'Failed to update AOP impact');
    },
    onSuccess: (response, { id, newValue }) => {
      if (response?.data) {
        const updatedInitiative = transformInitiative(response.data);
        queryClient.setQueryData<Metric[]>(['top40-initiatives-aop'], (prev = []) =>
          prev.map(i => i.id === id ? updatedInitiative : i)
        );
        queryClient.invalidateQueries({ queryKey: ['top40-initiatives'] });
        const label = newValue === 'AOP Critical' ? 'AOP Critical' : newValue === 'AOP Relevant' ? 'AOP Relevant' : 'No AOP Impact';
        message.success(`"${updatedInitiative.initiative}" set to ${label}`);
      } else {
        queryClient.invalidateQueries({ queryKey: ['top40-initiatives-aop'] });
        queryClient.invalidateQueries({ queryKey: ['top40-initiatives'] });
      }
    },
  });

  const setAopImpact = useCallback((m: Metric, newValue: AopImpactLevel) => {
    setSettingAopId(m.id);
    setAopImpactMutation.mutate(
      { id: m.id, newValue, aopVerticals: m.aopVerticals ?? [] },
      { onSettled: () => setSettingAopId(null) }
    );
  }, [setAopImpactMutation]);

  const saveVerticalsMutation = useMutation({
    mutationFn: ({ id, verticals }: { id: number; verticals: string[] }) =>
      top40Service.updateInitiative(id, { aopVerticals: verticals }),
    onMutate: async ({ id, verticals }) => {
      // Cancel outgoing refetches to prevent race condition
      await queryClient.cancelQueries({ queryKey: ['top40-initiatives-aop'] });

      const previousInitiatives = queryClient.getQueryData<Metric[]>(['top40-initiatives-aop']);

      queryClient.setQueryData<Metric[]>(['top40-initiatives-aop'], (prev = []) =>
        prev.map(i => i.id === id ? { ...i, aopVerticals: verticals } : i)
      );

      return { previousInitiatives };
    },
    onError: (err, variables, context) => {
      if (context?.previousInitiatives) {
        queryClient.setQueryData(['top40-initiatives-aop'], context.previousInitiatives);
      }
      message.error(err instanceof Error ? err.message : 'Failed to update verticals');
    },
    onSuccess: (response, { id }) => {
      // Use the response data to update the cache directly
      if (response?.data) {
        const updatedInitiative = transformInitiative(response.data);

        // Update the cache with the fresh data from the server
        queryClient.setQueryData<Metric[]>(['top40-initiatives-aop'], (prev = []) =>
          prev.map(i => i.id === id ? updatedInitiative : i)
        );

        // Also invalidate the main initiatives cache to keep it in sync
        queryClient.invalidateQueries({ queryKey: ['top40-initiatives'] });

        message.success(`Verticals updated for "${updatedInitiative.initiative}"`);
      } else {
        // Fallback to invalidating if no data in response
        queryClient.invalidateQueries({ queryKey: ['top40-initiatives-aop'] });
        queryClient.invalidateQueries({ queryKey: ['top40-initiatives'] });
      }
      setEditingVerticalsId(null);
    },
  });

  // Verticals editor — open inline chip picker for this row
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

    saveVerticalsMutation.mutate(
      {
        id: m.id,
        verticals: editVerticals,
      },
      {
        onSettled: () => setSavingVerticalsId(null),
      }
    );
  }, [editVerticals, saveVerticalsMutation]);

  if (isLoading) return <p className="text-sm text-gray-400 italic">Loading initiatives…</p>;

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-gray-200 dark:border-slate-700">
            <th className="text-left py-2 pr-4 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide">Initiative</th>
            <th className="text-left py-2 pr-6 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide w-64">AOP Impact</th>
            <th className="text-left py-2 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide">Business Vertical</th>
          </tr>
        </thead>
        <tbody>
          {initiatives.map(m => (
            <tr key={m.id} className="border-b border-gray-100 dark:border-slate-700/50 hover:bg-gray-50 dark:hover:bg-slate-700/30 group">
              <td className="py-2.5 pr-4 text-gray-800 dark:text-gray-200 max-w-[280px] truncate" title={m.initiative}>
                {m.initiative}
              </td>

              {/* AOP impact — 3-option pill selector */}
              <td className="py-2.5 pr-6">
                <div className={`flex gap-1 ${settingAopId === m.id ? 'opacity-50 pointer-events-none' : ''}`}>
                  {(['AOP Critical', 'AOP Relevant', 'No AOP Impact'] as const).map(opt => (
                    <button
                      key={opt}
                      onClick={() => setAopImpact(m, opt)}
                      className={`px-2 py-0.5 text-[11px] rounded-full font-medium transition-colors ${
                        m.aopImpact === opt
                          ? opt === 'AOP Critical'
                            ? 'bg-indigo-600 text-white'
                            : opt === 'AOP Relevant'
                            ? 'bg-indigo-200 dark:bg-indigo-800 text-indigo-800 dark:text-indigo-200'
                            : 'bg-gray-200 dark:bg-slate-600 text-gray-600 dark:text-gray-300'
                          : 'bg-gray-100 dark:bg-slate-700 text-gray-400 dark:text-gray-500 hover:bg-gray-200 dark:hover:bg-slate-600'
                      }`}
                    >
                      {opt === 'AOP Critical' ? 'Critical' : opt === 'AOP Relevant' ? 'Relevant' : 'No Impact'}
                    </button>
                  ))}
                </div>
              </td>

              {/* Verticals — inline chip editor, independent of the toggle */}
              <td className="py-2.5">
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

// ─── Section wrapper ─────────────────────────────────────────────────────────

const Section: FC<{ title: string; description?: string; children: React.ReactNode }> = ({
  title,
  description,
  children,
}) => (
  <div className="bg-white dark:bg-slate-800 rounded-xl border border-gray-200 dark:border-slate-700 p-6">
    <div className="mb-4">
      <h2 className="text-base font-semibold text-gray-900 dark:text-white">{title}</h2>
      {description && <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">{description}</p>}
    </div>
    {children}
  </div>
);

// ─── MoM Health Status chart ──────────────────────────────────────────────────

const FLAG_COLORS: Record<string, string> = {
  Achieved:       '#16a34a',
  'On Track':     '#059669',
  'At Risk':      '#d97706',
  'Impact WIP':   '#ea580c',
  'Not Launched': '#9ca3af',
  'Not Filled':   '#e2e8f0',
};

function formatPeriodLabel(period: string | undefined | null): string {
  if (!period || !period.includes('-')) return period ?? '—';
  const [y, m] = period.split('-');
  const date = new Date(Number(y), Number(m) - 1, 1);
  return date.toLocaleString('en-US', { month: 'short', year: '2-digit' });
}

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

  const segments: { key: string; label: string }[] = [
    { key: 'achieved',     label: 'Achieved' },
    { key: 'onTrack',      label: 'On Track' },
    { key: 'atRisk',       label: 'At Risk' },
    { key: 'impactWIP',    label: 'Impact WIP' },
    { key: 'notLaunched',  label: 'Not Launched' },
    { key: 'notFilled',    label: 'Not Filled' },
  ];

  return (
    <div className="space-y-3">
      {/* Legend */}
      <div className="flex flex-wrap gap-x-4 gap-y-1 mb-4">
        {segments.map(s => (
          <span key={s.key} className="flex items-center gap-1.5 text-xs text-gray-600 dark:text-gray-400">
            <span className="inline-block w-3 h-3 rounded-sm" style={{ backgroundColor: FLAG_COLORS[s.label] }} />
            {s.label}
          </span>
        ))}
      </div>

      {/* Stacked horizontal bars — one per period */}
      <div className="space-y-2.5">
        {data.map(entry => {
          const total = entry.total || 1;
          return (
            <div key={entry.period} className="flex items-center gap-3">
              <span className="text-xs font-medium text-gray-500 dark:text-gray-400 w-12 text-right flex-shrink-0">
                {formatPeriodLabel(entry.period)}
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
                      {pct >= 8 && (
                        <span className="text-white text-[10px] font-semibold">{count}</span>
                      )}
                    </div>
                  );
                })}
              </div>
              <span className="text-xs text-gray-400 w-10 flex-shrink-0">{entry.total} total</span>
            </div>
          );
        })}
      </div>
    </div>
  );
};

// ─── Data Progress table ───────────────────────────────────────────────────────

const DataProgressTable: FC<{ cycleId: number; period: string }> = ({ cycleId, period }) => {
  const [groupBy, setGroupBy] = useState<'pa' | 'tf'>('pa'); // Toggle between PST PA and Tech Family level

  const { data, isLoading, error } = useQuery<DataProgressEntry[]>({
    queryKey: ['top40-data-progress', cycleId, period],
    queryFn: () => top40Service.fetchDataProgress(cycleId, period),
    enabled: cycleId > 0 && !!period,
  });

  // Check if enhanced tracking data is available
  const hasEnhancedData = data && data.length > 0 && (data[0].liveFetchCount !== undefined || data[0].tfLead !== undefined);

  if (isLoading) {
    return (
      <div className="flex items-center gap-2 text-sm text-gray-400 py-6 justify-center">
        <FiLoader className="animate-spin h-4 w-4" /> Loading fill rates…
      </div>
    );
  }

  if (error || !data || data.length === 0) {
    return (
      <p className="text-sm text-gray-400 dark:text-gray-500 italic text-center py-6">
        {error ? 'Failed to load data. Please try again.' : 'No fill-rate data available for this period.'}
      </p>
    );
  }

  function ProgressBar({ filled, total }: { filled: number; total: number }) {
    const pct = total > 0 ? Math.round((filled / total) * 100) : 0;
    const color = pct === 100 ? '#16a34a' : pct >= 50 ? '#d97706' : '#dc2626';
    return (
      <div className="flex items-center gap-2">
        <div className="flex-1 h-1.5 bg-gray-200 dark:bg-slate-600 rounded-full overflow-hidden">
          <div className="h-full rounded-full" style={{ width: `${pct}%`, backgroundColor: color }} />
        </div>
        <span className="text-xs font-medium" style={{ color }}>
          {filled}/{total}
        </span>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* View selector */}
      {hasEnhancedData && (
        <div className="flex items-center gap-2 text-sm">
          <span className="text-gray-600 dark:text-gray-400 font-medium">Group by:</span>
          <button
            onClick={() => setGroupBy('pa')}
            className={`px-3 py-1.5 rounded-lg font-medium transition-colors ${
              groupBy === 'pa'
                ? 'bg-blue-600 text-white'
                : 'bg-gray-100 dark:bg-slate-700 text-gray-700 dark:text-gray-300 hover:bg-gray-200 dark:hover:bg-slate-600'
            }`}
          >
            PST PAs / PMs
          </button>
          <button
            onClick={() => setGroupBy('tf')}
            className={`px-3 py-1.5 rounded-lg font-medium transition-colors ${
              groupBy === 'tf'
                ? 'bg-blue-600 text-white'
                : 'bg-gray-100 dark:bg-slate-700 text-gray-700 dark:text-gray-300 hover:bg-gray-200 dark:hover:bg-slate-600'
            }`}
          >
            Tech Family
          </button>
        </div>
      )}

      <div className="overflow-x-auto rounded-lg border border-gray-200 dark:border-slate-700">
        <table className="w-full text-sm">
          <thead>
            <tr className="bg-gray-50 dark:bg-slate-900 text-left">
              <th className="px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide">
                {groupBy === 'pa' ? 'PST PA / Owner' : 'Tech Family'}
              </th>
              <th className="px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide text-center">
                Total<br/>Initiatives
              </th>
              <th className="px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide">
                Health Flag Completion
                <div className="text-[10px] font-normal text-gray-400 dark:text-gray-500 normal-case mt-0.5">
                  Initiatives with health flag filled
                </div>
              </th>
              <th className="px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide">
                Summary Completion
                <div className="text-[10px] font-normal text-gray-400 dark:text-gray-500 normal-case mt-0.5">
                  Initiatives with impact summary filled
                </div>
              </th>
              {hasEnhancedData && (
                <>
                  <th className="px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide text-center">
                    Data Source
                    <div className="text-[10px] font-normal text-gray-400 dark:text-gray-500 normal-case mt-0.5">
                      Live vs Manual
                    </div>
                  </th>
                  <th className="px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide text-center">
                    Last Updated
                    <div className="text-[10px] font-normal text-gray-400 dark:text-gray-500 normal-case mt-0.5">
                      For follow-up timing
                    </div>
                  </th>
                </>
              )}
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100 dark:divide-slate-700">
            {data.map((row, idx) => {
              const groupLabel = groupBy === 'pa' ? row.pa : (row.tfLead || 'Unknown TF');
              return (
                <tr key={`${groupLabel}-${idx}`} className="hover:bg-gray-50 dark:hover:bg-slate-700/50">
                  <td className="px-4 py-3 font-medium text-gray-900 dark:text-white">{groupLabel}</td>
                  <td className="px-4 py-3 text-center">
                    <span className="inline-flex items-center justify-center px-2.5 py-1 text-sm font-semibold rounded-full bg-blue-50 dark:bg-blue-900/30 text-blue-700 dark:text-blue-300">
                      {row.totalInitiatives}
                    </span>
                  </td>
                  <td className="px-4 py-3 min-w-[160px]">
                    <ProgressBar filled={row.healthFlagFilled} total={row.totalInitiatives} />
                  </td>
                  <td className="px-4 py-3 min-w-[160px]">
                    <ProgressBar filled={row.summaryFilled} total={row.totalInitiatives} />
                  </td>
                  {hasEnhancedData && (
                    <>
                      <td className="px-4 py-3 text-center">
                        <div className="flex flex-col gap-1">
                          <div className="flex items-center justify-center gap-2 text-xs">
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-green-50 dark:bg-green-900/30 text-green-700 dark:text-green-300 font-medium">
                              <span className="w-2 h-2 rounded-full bg-green-500"></span>
                              Live: {row.liveFetchCount ?? 0}
                            </span>
                          </div>
                          <div className="flex items-center justify-center gap-2 text-xs">
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-50 dark:bg-amber-900/30 text-amber-700 dark:text-amber-300 font-medium">
                              <span className="w-2 h-2 rounded-full bg-amber-500"></span>
                              Manual: {row.manualUpdateCount ?? 0}
                            </span>
                          </div>
                        </div>
                      </td>
                      <td className="px-4 py-3 text-center text-xs text-gray-600 dark:text-gray-400">
                        {row.lastUpdated ? new Date(row.lastUpdated).toLocaleString('en-SG', {
                          timeZone: 'Asia/Singapore',
                          month: 'short',
                          day: '2-digit',
                          hour: '2-digit',
                          minute: '2-digit',
                        }) : '—'}
                      </td>
                    </>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* Info banner for manual follow-ups */}
      {hasEnhancedData && (
        <div className="bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 rounded-lg p-4">
          <div className="flex items-start gap-2">
            <svg className="h-5 w-5 text-amber-600 dark:text-amber-400 flex-shrink-0 mt-0.5" fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7-4a1 1 0 11-2 0 1 1 0 012 0zM9 9a1 1 0 000 2v3a1 1 0 001 1h1a1 1 0 100-2v-3a1 1 0 00-1-1H9z" clipRule="evenodd" />
            </svg>
            <div>
              <p className="text-sm font-medium text-amber-900 dark:text-amber-200">
                Follow-up Priority: Manual Updates
              </p>
              <p className="text-xs text-amber-800 dark:text-amber-300 mt-1">
                Initiatives with <strong>Manual</strong> data sources require human intervention for updates. Use the "Last Updated" timestamp to identify delays and prioritize follow-ups with specific Tech Family clusters.
              </p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

// ─── Snapshot History ─────────────────────────────────────────────────────────

const SnapshotHistory: FC<{ cycleId: number }> = ({ cycleId }) => {
  const { data: snapshots = [], isLoading } = useQuery<SnapshotSummary[]>({
    queryKey: ['top40-snapshots', cycleId],
    queryFn: () => top40Service.fetchSnapshots(cycleId),
    staleTime: 60 * 1000,
    retry: 1,
  });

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
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-100 dark:divide-slate-700">
          {snapshots.map(s => (
            <tr key={s.id}>
              <td className="px-2 py-2">
                <span className="inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium bg-blue-50 dark:bg-blue-900/30 text-blue-700 dark:text-blue-300 rounded">
                  {snapshotTypeLabel[s.snapshotType]}
                </span>
              </td>
              <td className="px-2 py-2 text-gray-700 dark:text-gray-300 text-xs tabular-nums">
                {formatSnapshotDate(s.createdAt)}
              </td>
              <td className="px-2 py-2 text-gray-500 dark:text-gray-400 text-xs">
                {s.takenBy ?? 'Automated cron'}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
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

// ─── Main Admin Panel ─────────────────────────────────────────────────────────

const AdminPanel: FC = () => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { isAdmin, canEditTile } = useTilePermissions();
  // isAdmin = global superadmin; canEditTile checks the ti-plf-analytics-portal-topx-impact-score-card-admin role
  const isTop40Admin = isAdmin || canEditTile(TOP40_AGENT_NAME);
  const { cycle } = useReportingCycle();
  const [isSnapshotting, setIsSnapshotting] = useState(false);

  // Gate non-admins
  if (!isTop40Admin) {
    return (
      <div className="h-screen flex items-center justify-center bg-gray-50 dark:bg-slate-900">
        <div className="text-center">
          <p className="text-lg font-semibold text-gray-700 dark:text-gray-300">Access restricted</p>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">Admin role required to view this page.</p>
          <button
            onClick={() => navigate(TOP40_SCORECARD_PATH)}
            className="mt-4 text-sm text-blue-600 dark:text-blue-400 hover:underline"
          >
            ← Back to Scorecard
          </button>
        </div>
      </div>
    );
  }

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

  return (
    <div className="h-screen overflow-auto bg-gray-50 dark:bg-slate-900 p-6">
      <div className="max-w-7xl mx-auto space-y-6">
        {/* Header */}
        <div className="flex items-center gap-3">
          <button
            onClick={() => navigate(TOP40_SCORECARD_PATH)}
            className="flex items-center gap-1.5 text-sm text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-200 transition-colors"
          >
            <FiArrowLeft className="h-4 w-4" />
            Back to Scorecard
          </button>
        </div>
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Admin Panel</h1>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-0.5">
            Manage reporting cycles, snapshots, and scorecard configuration.
          </p>
        </div>

        {/* OAuth Role Approvals */}
        <Section
          title="User Access Approvals"
          description="Review and approve pending OAuth role requests for TopX Impact Scorecard access."
        >
          <a
            href="https://oauth.example.com/request-approval/pending"
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-2 px-5 py-2.5 text-sm font-semibold rounded-lg shadow-md hover:shadow-lg transition-all border-2"
            style={{
              backgroundColor: '#059669',
              color: '#ffffff',
              borderColor: '#059669'
            }}
          >
            <FiUserCheck className="h-5 w-5" />
            Review Pending Requests
            <FiExternalLink className="h-4 w-4" />
          </a>
        </Section>

        {/* Manual Snapshot */}
        <Section
          title="Manual Snapshot"
          description="Capture the current table state as a point-in-time snapshot. Useful before or after bulk data entry."
        >
          <div className="flex items-center gap-4">
            <button
              onClick={handleManualSnapshot}
              disabled={isSnapshotting || cycle.id === 0}
              className="flex items-center gap-2 px-5 py-2.5 text-sm font-semibold rounded-lg shadow-md hover:shadow-lg transition-all border-2 disabled:cursor-not-allowed"
              style={{
                backgroundColor: (isSnapshotting || cycle.id === 0) ? '#9ca3af' : '#4f46e5',
                color: '#ffffff',
                borderColor: (isSnapshotting || cycle.id === 0) ? '#9ca3af' : '#4f46e5'
              }}
              title={cycle.id === 0 ? 'Backend API not yet live' : 'Take snapshot now'}
            >
              <FiCamera className="h-5 w-5" />
              {isSnapshotting ? 'Taking snapshot…' : 'Take Snapshot Now'}
            </button>
            {cycle.id === 0 && (
              <span className="text-xs text-amber-600 dark:text-amber-400">
                Waiting for backend API to become available.
              </span>
            )}
          </div>
        </Section>

        {/* Snapshot History */}
        <Section
          title="Snapshot History"
          description={`All snapshots taken for the active cycle (${cycle.name}).`}
        >
          <div className="flex items-center gap-2 mb-4">
            <FiList className="h-4 w-4 text-gray-400" />
            <span className="text-xs text-gray-500 dark:text-gray-400">
              Automated snapshots run on the 2nd, 16th, and 28th of each month.
            </span>
          </div>
          {cycle.id > 0 ? (
            <SnapshotHistory cycleId={cycle.id} />
          ) : (
            <p className="text-sm text-gray-400 dark:text-gray-500 italic">
              Snapshot history will appear here once the backend is deployed.
            </p>
          )}
        </Section>

        {/* MoM Health Status */}
        <Section
          title="MoM Health Status"
          description="Month-over-month distribution of Impact Health Flag across all initiatives."
        >
          {cycle.id > 0 ? (
            <MomHealthChart cycleId={cycle.id} />
          ) : (
            <p className="text-sm text-gray-400 dark:text-gray-500 italic text-center py-6">
              Chart will appear once the backend reporting cycle is active.
            </p>
          )}
        </Section>

        {/* Data Progress */}
        <Section
          title="Data Progress"
          description={`PA-level fill status for Impact Health Flag and Impact Summary — ${cycle.lastCompletePeriod ? formatPeriodLabel(cycle.lastCompletePeriod) : 'current period'}.`}
        >
          {cycle.id > 0 ? (
            <DataProgressTable cycleId={cycle.id} period={cycle.lastCompletePeriod} />
          ) : (
            <p className="text-sm text-gray-400 dark:text-gray-500 italic text-center py-6">
              Fill-rate data will appear once the backend reporting cycle is active.
            </p>
          )}
        </Section>

        {/* AOP Initiative Configuration */}
        <Section
          title="AOP Initiative Configuration"
          description="Flag which initiatives contribute to the 2026 Annual Operating Plan and specify which AOP verticals they impact. Used in the Summary page AOP charts."
        >
          <AopFlagsTable />
        </Section>

        {/* New Reporting Cycle */}
        <Section
          title="Onboard New Reporting Cycle"
          description="Configure H2 2026 or future half-year cycles. Setting a new cycle as active will update all column headers across the scorecard."
        >
          <NewCycleForm
            onSuccess={() => {
              queryClient.invalidateQueries({ queryKey: ['top40-cycles'] });
              queryClient.invalidateQueries({ queryKey: ['top40-active-cycle'] });
            }}
          />
        </Section>

        {/* Scheduled jobs info */}
        <Section title="Automated Schedule (Backend)">
          <div className="space-y-2">
            {[
              { icon: <FiClock className="h-4 w-4 text-blue-400" />, label: '2nd of month, 09:00 SGT', desc: 'Snapshot taken → Impact Health Flag & Summary reset to null for PAs to fill in.' },
              { icon: <FiClock className="h-4 w-4 text-indigo-400" />, label: '16th of month, 09:00 SGT', desc: 'Mid-month snapshot recorded.' },
              { icon: <FiClock className="h-4 w-4 text-purple-400" />, label: '28th of month, 09:00 SGT', desc: 'Month-close snapshot → current_period advances to next month.' },
            ].map(row => (
              <div key={row.label} className="flex items-start gap-3 text-sm">
                <div className="mt-0.5 flex-shrink-0">{row.icon}</div>
                <div>
                  <span className="font-medium text-gray-700 dark:text-gray-300">{row.label}</span>
                  <span className="text-gray-500 dark:text-gray-400"> — {row.desc}</span>
                </div>
              </div>
            ))}
          </div>
        </Section>
      </div>
    </div>
  );
};

AdminPanel.displayName = 'Top40AdminPanel';
export default AdminPanel;

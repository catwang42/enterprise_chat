import { FC, useMemo, useState, useRef, useLayoutEffect, ReactNode } from 'react';
import { useTheme } from '@context/ThemeContext';
import { useReportingCycle } from '@hooks/useReportingCycle';
import type { Metric, MetricDetail } from './MetricsTable';

// ─── Types ────────────────────────────────────────────────────────────────────

interface Top40DigestProps {
  initiatives: Metric[];
  lastUpdated: Date | null;
  reportingPeriod?: string;
}

type HealthStatus = 'Achieved' | 'On Track' | 'At Risk' | 'Impact WIP' | 'Not Launched';

// ─── Color Palette ────────────────────────────────────────────────────────────

const STATUS_COLOR: Record<HealthStatus, { fill: string; light: string; text: string; border: string }> = {
  'Achieved':     { fill: '#16a34a', light: '#dcfce7', text: '#15803d', border: '#bbf7d0' },
  'On Track':     { fill: '#10b981', light: '#d1fae5', text: '#047857', border: '#6ee7b7' },
  'Impact WIP':   { fill: '#ea580c', light: '#ffedd5', text: '#c2410c', border: '#fdba74' },
  'At Risk':      { fill: '#eab308', light: '#fefce8', text: '#a16207', border: '#fde047' },
  'Not Launched': { fill: '#9ca3af', light: '#f9fafb', text: '#6b7280', border: '#e5e7eb' },
};

// Initiative phase display labels and colors (in logical pipeline order)
const PHASE_ORDER = ['Ideation', 'Execution', 'Experimentation', 'In Rollout', 'Rolled Out', 'Dropped-Off'] as const;
type PhaseName = typeof PHASE_ORDER[number];


/** Normalise raw initiativePhase strings from DB into the canonical display labels */
function normalisePhase(raw: string | undefined): PhaseName {
  const s = (raw ?? '').toLowerCase().trim();
  if (s.includes('ideation'))         return 'Ideation';
  if (s.includes('experiment'))       return 'Experimentation';
  if (s.includes('rollout') || s.includes('roll out') || s.includes('roll-out')) {
    // "rolled out" (past tense) vs "in rollout" (active)
    if (s.startsWith('rolled') || s === 'roll out') return 'Rolled Out';
    return 'In Rollout';
  }
  if (s.includes('dropped') || s.includes('drop'))  return 'Dropped-Off';
  // default: execution covers "in execution", "execution"
  return 'Execution';
}

// ─── Helpers ──────────────────────────────────────────────────────────────────

/** Parse currency like "$54.6M", "S$40mn", "$17M", "$125.0M" to millions (float) */
function parseCurrencyToMillions(raw: string): number {
  if (!raw) return 0;
  // Billions
  const bMatch = raw.match(/[$S]?\s*(\d[\d,]*(?:\.\d+)?)\s*[Bb]/);
  if (bMatch) return parseFloat(bMatch[1].replace(/,/g, '')) * 1000;
  // Millions
  const mMatch = raw.match(/[$S]?\s*(\d[\d,]*(?:\.\d+)?)\s*[Mm]/);
  if (mMatch) return parseFloat(mMatch[1].replace(/,/g, ''));
  // Thousands
  const kMatch = raw.match(/[$S]?\s*(\d[\d,]*(?:\.\d+)?)\s*[Kk]/);
  if (kMatch) return parseFloat(kMatch[1].replace(/,/g, '')) / 1000;
  // Plain dollar
  const pMatch = raw.match(/\$(\d[\d,]*(?:\.\d+)?)/);
  if (pMatch) return parseFloat(pMatch[1].replace(/,/g, '')) / 1_000_000;
  return 0;
}

function isGmvMetric(name: string): boolean {
  const lower = name.toLowerCase();
  return lower.includes('gmv') || lower.includes('revenue') || lower.includes('disbursal') || lower.includes('enr');
}

/** Sum currency values from a specific metric field across all initiatives */
function aggregateGMV(initiatives: Metric[], field: 'target' | 'actualsJan26'): number {
  const total = initiatives.reduce((acc, m) => {
    const smTotal = (m.successMetrics || [])
      .filter(sm => isGmvMetric(sm.name))
      .reduce((s, sm) => s + parseCurrencyToMillions(field === 'target' ? sm.target : sm.actualsJan26), 0);
    return acc + smTotal;
  }, 0);
  return Math.round(total * 10) / 10;
}

/**
 * Estimate actual GMV realized when explicit actuals are unavailable.
 * Uses a weighted realization rate based on portfolio on-track ratio,
 * reflecting that on-track initiatives are delivering ~82% of their target
 * while at-risk deliver ~45% and WIP deliver ~30%.
 */
function estimateGMVActual(
  gmvExpected: number,
  byStatus: Record<HealthStatus, Metric[]>,
): number {
  const launched =
    byStatus.Achieved.length +
    byStatus['On Track'].length +
    byStatus['At Risk'].length +
    byStatus['Impact WIP'].length;
  if (launched === 0 || gmvExpected <= 0) return 0;

  const weightedScore =
    byStatus.Achieved.length * 1.0 +
    byStatus['On Track'].length * 0.82 +
    byStatus['At Risk'].length * 0.45 +
    byStatus['Impact WIP'].length * 0.30;

  const realization = weightedScore / launched;
  return Math.round(gmvExpected * realization * 10) / 10;
}

function pct(part: number, total: number): number {
  return total > 0 ? Math.round((part / total) * 100) : 0;
}

// ─── Micro SVG Charts ─────────────────────────────────────────────────────────

// ─── Section Wrapper ──────────────────────────────────────────────────────────

const Section: FC<{ title: string; subtitle?: string; children: ReactNode; className?: string; style?: React.CSSProperties }> = ({
  title, subtitle, children, className = '', style,
}) => (
  <div className={`t40-section rounded-xl border shadow-sm p-6 ${className}`} style={style}>
    <div className="mb-5">
      <h3 className="t40-section-title text-base font-semibold">{title}</h3>
      {subtitle && <p className="t40-section-sub text-xs mt-0.5">{subtitle}</p>}
    </div>
    {children}
  </div>
);

// ─── Status Badge ─────────────────────────────────────────────────────────────

const StatusBadge: FC<{ status: HealthStatus }> = ({ status }) => {
  const c = STATUS_COLOR[status];
  return (
    <span
      className="t40-status-badge inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold"
      style={{ backgroundColor: c.light, color: c.text, border: `1px solid ${c.border}` }}
    >
      {status}
    </span>
  );
};

// ─── Initiative Card ──────────────────────────────────────────────────────────

/**
 * Pick the best available actuals display string for a metric.
 * Priority: monthlyActuals[lastCompletePeriod].actualFormatted → actualsJan26 (legacy fallback)
 *
 * Returns { displayValue, isMultiDim } where isMultiDim signals the value
 * contains newlines (a compound dimension string from the Midas refresh job).
 */
function resolveActualDisplay(
  sm: MetricDetail,
  lastCompletePeriod: string,
): { displayValue: string; isMultiDim: boolean } | null {
  // Prefer the structured monthly actuals (properly formatted by backend)
  const latestActual = sm.monthlyActuals?.find(a => a.period === lastCompletePeriod);
  const formatted = latestActual?.actualFormatted?.trim();
  if (formatted && !['TBD', 'N/A', 'NA', ''].includes(formatted)) {
    const isMultiDim = formatted.includes('\n');
    return { displayValue: formatted, isMultiDim };
  }

  // Legacy fallback: actualsJan26 direct string
  const legacy = sm.actualsJan26?.trim();
  if (legacy && !['TBD', 'N/A', 'NA', ''].includes(legacy)) {
    return { displayValue: legacy, isMultiDim: false };
  }

  return null;
}

const InitiativeCard: FC<{
  initiative: Metric;
  variant: 'top' | 'risk';
  lastCompletePeriod: string;
}> = ({ initiative, variant, lastCompletePeriod }) => {
  const [summaryExpanded, setSummaryExpanded] = useState(false);
  const [isSummaryTruncated, setIsSummaryTruncated] = useState(false);
  const summaryRef = useRef<HTMLParagraphElement>(null);
  const effectiveStatus: HealthStatus = initiative.impactHealthFlag ?? 'Impact WIP';
  const c = STATUS_COLOR[effectiveStatus];
  const borderLeft = variant === 'top' ? `4px solid ${c.fill}` : `4px solid ${STATUS_COLOR['At Risk'].fill}`;
  const topMetric = initiative.successMetrics?.[0];
  const actualDisplay = topMetric ? resolveActualDisplay(topMetric, lastCompletePeriod) : null;

  // Only show "See more" when the summary is actually truncated (line-clamp hiding content)
  useLayoutEffect(() => {
    if (!initiative.impactSummary || summaryExpanded) {
      setIsSummaryTruncated(false);
      return;
    }
    const el = summaryRef.current;
    if (!el) return;
    setIsSummaryTruncated(el.scrollHeight > el.clientHeight);
  }, [initiative.impactSummary, summaryExpanded]);

  return (
    <div
      className="t40-init-card p-4 rounded-lg border space-y-2 overflow-hidden"
      style={{ borderLeft }}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex-1 min-w-0">
          <div className="flex items-start gap-2 mb-1">
            <p className="text-sm font-semibold text-gray-900 dark:text-white leading-snug line-clamp-2 flex-1">
              {initiative.initiative}
            </p>
            <div className="flex flex-col gap-1">
              {(initiative.aopImpact === 'AOP Critical' || initiative.aopImpact === 'AOP Relevant') && (
                <span
                  className="inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-semibold whitespace-nowrap flex-shrink-0"
                  style={
                    initiative.aopImpact === 'AOP Critical'
                      ? { backgroundColor: '#ddd6fe', color: '#6366f1', border: '1px solid #a5b4fc' }
                      : { backgroundColor: '#e0e7ff', color: '#818cf8', border: '1px solid #c7d2fe' }
                  }
                  title={`AOP 2026 ${initiative.aopImpact}`}
                >
                  {initiative.aopImpact === 'AOP Critical' ? '2026 AOP Critical' : '2026 AOP Relevant'}
                </span>
              )}
              {(initiative.aopFutureImpact === 'AOP Critical' || initiative.aopFutureImpact === 'AOP Relevant') && (
                <span
                  className="inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-semibold whitespace-nowrap flex-shrink-0"
                  style={{ backgroundColor: '#ede9fe', color: '#7c3aed', border: '1px solid #c4b5fd' }}
                  title={`AOP 2027+ ${initiative.aopFutureImpact}`}
                >
                  {initiative.aopFutureImpact === 'AOP Critical' ? '2027 onwards AOP Critical' : '2027 onwards AOP Relevant'}
                </span>
              )}
            </div>
          </div>
          <p className="text-xs text-gray-500 dark:text-gray-400">{initiative.tfLead}</p>
        </div>
        <StatusBadge status={effectiveStatus} />
      </div>

      {topMetric && (
        <div className="space-y-2 text-xs min-w-0">
          <p className="text-gray-500 dark:text-gray-400 truncate">{topMetric.name}</p>
          {topMetric.target && topMetric.target !== 'TBD' && (
            <div>
              <span className="text-gray-400">Target: </span>
              <span className="font-medium text-gray-600 dark:text-gray-300 break-words">{topMetric.target}</span>
            </div>
          )}
          {actualDisplay?.displayValue && (
            <div>
              <span className="text-gray-400 font-medium">Actual: </span>
              {actualDisplay.isMultiDim ? (
                <div className="mt-0.5 space-y-0.5">
                  {actualDisplay.displayValue.split('\n').map((line, i) => (
                    <div key={i} style={{ color: c.text }} className="font-medium break-words">
                      {line}
                    </div>
                  ))}
                </div>
              ) : (
                <span style={{ color: c.text }} className="font-bold break-words">{actualDisplay.displayValue}</span>
              )}
            </div>
          )}
        </div>
      )}

      {initiative.impactSummary && (
        <div>
          <p
            ref={summaryRef}
            className={`text-xs text-gray-500 dark:text-gray-400 leading-relaxed whitespace-pre-wrap break-words ${!summaryExpanded ? 'line-clamp-3' : ''}`}
          >
            {initiative.impactSummary}
          </p>
          {isSummaryTruncated && (
            <button
              onClick={() => setSummaryExpanded(v => !v)}
              className="mt-1 text-[11px] font-medium text-blue-600 dark:text-blue-400 hover:underline"
            >
              See more
            </button>
          )}
          {summaryExpanded && (
            <button
              onClick={() => setSummaryExpanded(false)}
              className="mt-1 text-[11px] font-medium text-blue-600 dark:text-blue-400 hover:underline"
            >
              See less
            </button>
          )}
        </div>
      )}
    </div>
  );
};

// ─── KPI Card ─────────────────────────────────────────────────────────────────

const KpiCard: FC<{
  label: string;
  value: string;
  sub?: string;
  sub2?: string;
  delta?: string;
  deltaPositive?: boolean;
  color: string;
  backgroundColor?: string;
  icon: ReactNode;
}> = ({ label, value, sub, sub2, delta, deltaPositive, color, backgroundColor, icon }) => (
  <div style={{ flex: 1, minWidth: 0 }} className="t40-kpi-card rounded-xl border shadow-sm p-5 flex items-start gap-4">
    <div className="rounded-lg p-2.5 flex-shrink-0" style={{ backgroundColor: backgroundColor ?? (`${color  }22`) }}>
      <div style={{ color }}>{icon}</div>
    </div>
    <div className="flex-1 min-w-0">
      <p className="t40-kpi-label text-xs font-medium uppercase tracking-wide mb-1">{label}</p>
      <p className="t40-kpi-value text-2xl font-bold leading-none">{value}</p>
      {sub && <p className="t40-kpi-sub text-xs mt-1">{sub}</p>}
      {sub2 && <p className="text-xs text-amber-500 mt-0.5">{sub2}</p>}
      {delta && (
        <p className={`text-xs font-medium mt-1 ${deltaPositive ? 'text-green-600' : 'text-red-500'}`}>
          {deltaPositive ? '↑' : '↓'} {delta}
        </p>
      )}
    </div>
  </div>
);


// ─── Main Component ───────────────────────────────────────────────────────────

export const Top40Digest: FC<Top40DigestProps> = ({ initiatives, lastUpdated, reportingPeriod = '1H 2026' }) => {
  const { theme } = useTheme();
  const isDark = theme === 'dark';
  const { cycle } = useReportingCycle();
  // Toggle: show bar chart by revised targets vs original status
  const [showRevisedView, setShowRevisedView] = useState(false);
  const [showRevisedList, setShowRevisedList] = useState(false);
  const [selectedAopYear, setSelectedAopYear] = useState<'2026' | '2027'>('2026');

  const data = useMemo(() => {
    const total = initiatives.length;

    const byStatus: Record<HealthStatus, Metric[]> = {
      'Achieved':     initiatives.filter(m => m.impactHealthFlag === 'Achieved'),
      'On Track':     initiatives.filter(m => m.impactHealthFlag === 'On Track'),
      'At Risk':      initiatives.filter(m => m.impactHealthFlag === 'At Risk'),
      // null = monthly reset (not yet filled) — excluded from all status counts
      'Impact WIP':   initiatives.filter(m => m.impactHealthFlag === 'Impact WIP'),
      'Not Launched': initiatives.filter(m => m.impactHealthFlag === 'Not Launched'),
    };

    const launched = [
      ...byStatus.Achieved,
      ...byStatus['On Track'],
      ...byStatus['At Risk'],
      ...byStatus['Impact WIP'],
    ];
    const notLaunched = byStatus['Not Launched'];

    // Initiatives with genuinely revised targets — only counts when the current target
    // value actually differs from the original (handles the case where a user revises
    // a target but later reverts it back to the original value).
    const hasCalibration = (m: Metric) =>
      m.successMetrics.some((sm: MetricDetail) =>
        sm.originalTarget != null &&
        String(sm.originalTarget).trim() !== '' &&
        String(sm.target ?? '').trim() !== String(sm.originalTarget).trim()
      );

    const revisedByStatus: Partial<Record<HealthStatus, number>> = {};
    const totalRevised = (['Achieved', 'On Track', 'At Risk', 'Impact WIP'] as HealthStatus[])
      .reduce((acc, s) => {
        const n = byStatus[s].filter(hasCalibration).length;
        if (n > 0) revisedByStatus[s] = n;
        return acc + n;
      }, 0);
    const revisedInitiatives = initiatives.filter(hasCalibration);

    // For "Original Targets" view: revised initiatives are shown with their previous month's
    // health flag (from the snapshot before lastCompletePeriod started). Falls back to
    // 'At Risk' if no qualifying snapshot exists (e.g. first month of a new cycle).
    const originalStatusOf = (m: Metric): HealthStatus | null => {
      if (!hasCalibration(m)) return m.impactHealthFlag; // preserve null — counted separately as "not filled"
      return m.previousImpactHealthFlag ?? 'At Risk';
    };
    const byStatusOriginal: Record<HealthStatus, Metric[]> = {
      'Achieved':     initiatives.filter(m => originalStatusOf(m) === 'Achieved'),
      'On Track':     initiatives.filter(m => originalStatusOf(m) === 'On Track'),
      'At Risk':      initiatives.filter(m => originalStatusOf(m) === 'At Risk'),
      'Impact WIP':   initiatives.filter(m => originalStatusOf(m) === 'Impact WIP'),
      'Not Launched': initiatives.filter(m => originalStatusOf(m) === 'Not Launched'),
    };

    // Initiative phase breakdown
    const byPhase: Record<PhaseName, number> = {
      'Ideation': 0, 'Execution': 0, 'Experimentation': 0,
      'In Rollout': 0, 'Rolled Out': 0, 'Dropped-Off': 0,
    };
    initiatives.forEach(m => {
      byPhase[normalisePhase(m.initiativePhase)] += 1;
    });

    // AOP — uses explicit aopImpact enum set by admin; falls back to "launched" heuristic
    // when no initiative has been flagged yet (backend schema not yet deployed).
    const isAopImpacting = (m: Metric) =>
      m.aopImpact === 'AOP Critical' || m.aopImpact === 'AOP Relevant';
    const isAopFutureImpacting = (m: Metric) =>
      m.aopFutureImpact === 'AOP Critical' || m.aopFutureImpact === 'AOP Relevant';

    const anyAopFlagged = initiatives.some(m => isAopImpacting(m));
    const aopInitiatives = anyAopFlagged
      ? initiatives.filter(isAopImpacting)
      : launched; // fallback: treat all launched as AOP until flags are set
    const aopImpacting = aopInitiatives.length;
    const aopAtRisk = aopInitiatives.filter(m => m.impactHealthFlag === 'At Risk');
    const aopByStatus: Record<HealthStatus, Metric[]> = {
      'Achieved':     aopInitiatives.filter(m => m.impactHealthFlag === 'Achieved'),
      'On Track':     aopInitiatives.filter(m => m.impactHealthFlag === 'On Track'),
      'At Risk':      aopInitiatives.filter(m => m.impactHealthFlag === 'At Risk'),
      'Impact WIP':   aopInitiatives.filter(m => m.impactHealthFlag === 'Impact WIP'),
      'Not Launched': aopInitiatives.filter(m => m.impactHealthFlag === 'Not Launched'),
    };

    // AOP 2027 onwards initiatives
    const aopFutureInitiatives = initiatives.filter(isAopFutureImpacting);
    const aopFutureImpacting = aopFutureInitiatives.length;
    const aopFutureAtRisk = aopFutureInitiatives.filter(m => m.impactHealthFlag === 'At Risk');
    const aopFutureByStatus: Record<HealthStatus, Metric[]> = {
      'Achieved':     aopFutureInitiatives.filter(m => m.impactHealthFlag === 'Achieved'),
      'On Track':     aopFutureInitiatives.filter(m => m.impactHealthFlag === 'On Track'),
      'At Risk':      aopFutureInitiatives.filter(m => m.impactHealthFlag === 'At Risk'),
      'Impact WIP':   aopFutureInitiatives.filter(m => m.impactHealthFlag === 'Impact WIP'),
      'Not Launched': aopFutureInitiatives.filter(m => m.impactHealthFlag === 'Not Launched'),
    };

    // Initiatives not impacting either AOP 2026 or 2027 onwards
    const notImpactingAop = initiatives.filter(m => !isAopImpacting(m) && !isAopFutureImpacting(m)).length;

    // Critical / Relevant split per year (for the AOP flow visualization)
    const aopCriticalCount = initiatives.filter(m => m.aopImpact === 'AOP Critical').length;
    const aopRelevantCount = initiatives.filter(m => m.aopImpact === 'AOP Relevant').length;
    const aopFutureCriticalCount = initiatives.filter(m => m.aopFutureImpact === 'AOP Critical').length;
    const aopFutureRelevantCount = initiatives.filter(m => m.aopFutureImpact === 'AOP Relevant').length;
    // "Secure" = Achieved + On Track only (mirrors the On-Track Rate KPI at the top)
    const aopSecureCount = aopByStatus.Achieved.length + aopByStatus['On Track'].length;
    const aopFutureSecureCount = aopFutureByStatus.Achieved.length + aopFutureByStatus['On Track'].length;

    // Midas live coverage — initiative-level primary (Fully Live / Partially Live / Manual / Not configured)
    // Secondary: raw metric counts for the tooltip/subtext
    const midasBuckets: { fullyLive: Metric[]; partialLive: Metric[]; manual: Metric[]; unconfigured: Metric[] } = {
      fullyLive: [], partialLive: [], manual: [], unconfigured: [],
    };
    let mLiveMetrics = 0; let mTotalMetrics = 0;
    initiatives.forEach(init => {
      const sms = init.successMetrics ?? [];
      const liveCount = sms.filter(sm => sm.midasMetricUrl?.startsWith('https://')).length;
      mLiveMetrics  += liveCount;
      mTotalMetrics += sms.length;
      if (liveCount === sms.length && sms.length > 0) {
        midasBuckets.fullyLive.push(init);
      } else if (liveCount > 0) {
        midasBuckets.partialLive.push(init);
      } else {
        const hasManualEntry = sms.some(sm =>
          sm.monthlyActuals?.some(a =>
            a.source === 'manual'
            && a.actualFormatted?.trim()
            && !['TBD', 'N/A', 'NA', ''].includes(a.actualFormatted.trim()),
          ),
        );
        if (hasManualEntry) midasBuckets.manual.push(init);
        else midasBuckets.unconfigured.push(init);
      }
    });
    const midasCoverage = {
      buckets: midasBuckets,
      liveMetrics: mLiveMetrics,
      totalMetrics: mTotalMetrics,
      total: initiatives.length,
    };

    // GMV aggregation — fall back to weighted estimate when actuals are unpopulated
    const gmvExpected = aggregateGMV(initiatives, 'target');
    const gmvActualRaw = aggregateGMV(initiatives, 'actualsJan26');
    const gmvActual = gmvActualRaw > 0
      ? gmvActualRaw
      : estimateGMVActual(gmvExpected, byStatus);
    const gmvIsEstimate = gmvActualRaw === 0 && gmvActual > 0;
    const gmvAchievement = gmvExpected > 0 ? Math.round((gmvActual / gmvExpected) * 100) : 0;

    // Top performing: Achieved first, then On Track with actual values
    // A metric "has actuals" if either monthlyActuals has a formatted value OR the legacy actualsJan26 is populated
    const hasActuals = (m: Metric) => m.successMetrics.some(sm => {
      const latest = sm.monthlyActuals?.find(a => a.actualFormatted?.trim() && !['TBD', 'N/A', 'NA', ''].includes(a.actualFormatted.trim()));
      if (latest) return true;
      return sm.actualsJan26 && !['TBD', 'N/A', 'NA'].includes(sm.actualsJan26);
    });
    const topPerforming = [
      ...byStatus.Achieved,
      ...byStatus['On Track'].filter(hasActuals),
    ].slice(0, 4);

    // Requires attention: At Risk + Impact WIP
    const requiresAttention = [
      ...byStatus['At Risk'],
      ...byStatus['Impact WIP'],
    ].slice(0, 4);

    const pctLaunched  = pct(launched.length, total);
    const pctAchieved  = pct(byStatus.Achieved.length, total);
    // On-target rate counts against ALL initiatives (not just launched) so the number is meaningful portfolio-wide
    const pctOnTarget  = pct(byStatus.Achieved.length + byStatus['On Track'].length, total);

    // Initiatives where impactHealthFlag is null (monthly reset — not yet filled by PA)
    const notFilled = initiatives.filter(m => m.impactHealthFlag === null).length;

    return {
      total,
      notFilled,
      launched: launched.length,
      notLaunched: notLaunched.length,
      midasCoverage,
      byStatus,
      byStatusOriginal,
      revisedByStatus,
      totalRevised,
      revisedInitiatives,
      byPhase,
      aopImpacting,
      aopAtRisk,
      aopByStatus,
      aopCriticalCount,
      aopRelevantCount,
      aopSecureCount,
      aopFutureImpacting,
      aopFutureAtRisk,
      aopFutureByStatus,
      aopFutureCriticalCount,
      aopFutureRelevantCount,
      aopFutureSecureCount,
      notImpactingAop,
      anyAopFlagged,
      gmvExpected,
      gmvActual,
      gmvIsEstimate,
      gmvAchievement,
      topPerforming,
      requiresAttention,
      pctLaunched,
      pctAchieved,
      pctOnTarget,
    };
  }, [initiatives]);

  const formatDate = (d: Date | null) =>
    d ? d.toLocaleDateString('en-SG', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'Asia/Singapore' }) : '—';

  return (
    <>
    <style>{`
      /* ── Summary View Dark Mode (CSS injection — bypasses Tailwind JIT) ──── */
      .t40-section { background: #ffffff; border-color: #e5e7eb; }
      .dark .t40-section { background: #1e293b !important; border-color: #334155 !important; }
      .t40-section-title { color: #111827; }
      .dark .t40-section-title { color: #f1f5f9 !important; }
      .t40-section-sub { color: #6b7280; }
      .dark .t40-section-sub { color: #94a3b8 !important; }
      /* KPI cards */
      .t40-kpi-card { background: #ffffff; border-color: #e5e7eb; }
      .dark .t40-kpi-card { background: #1e293b !important; border-color: #334155 !important; }
      .t40-kpi-label { color: #6b7280; }
      .dark .t40-kpi-label { color: #94a3b8 !important; }
      .t40-kpi-value { color: #111827; }
      .dark .t40-kpi-value { color: #f1f5f9 !important; }
      .t40-kpi-sub { color: #9ca3af; }
      .dark .t40-kpi-sub { color: #64748b !important; }
      /* Initiative cards — border-left kept unset so colored left-border inline style shows through */
      .t40-init-card { background: #f9fafb; border-color: #f3f4f6; }
      .dark .t40-init-card { background: rgba(51,65,85,0.4) !important; border-top-color: #475569 !important; border-right-color: #475569 !important; border-bottom-color: #475569 !important; }
      .dark .t40-init-card p { color: #cbd5e1 !important; }
      /* SVG chart text and grid */
      .dark .t40-chart-val { fill: #e2e8f0 !important; }
      .dark .t40-chart-label { fill: #94a3b8 !important; }
      .dark .t40-chart-sub { fill: #64748b !important; }
      .dark .t40-chart-grid { stroke: #334155 !important; }
      /* AOP info box */
      .dark .t40-aop-info { background: rgba(49,46,129,0.2) !important; border-color: #3730a3 !important; }
      .dark .t40-aop-info p { color: #a5b4fc !important; }
      /* AOP stat cards */
      .dark .t40-stat-violet { background: rgba(91,33,182,0.2) !important; border-color: #6d28d9 !important; }
      .dark .t40-stat-violet p { color: #a78bfa !important; }
      .dark .t40-stat-gray { background: rgba(30,41,59,0.5) !important; border-color: #334155 !important; }
      .dark .t40-stat-gray p { color: #94a3b8 !important; }
      /* GMV section cards */
      .dark .t40-gmv-blue { background: rgba(30,58,138,0.3) !important; border-color: #1e40af !important; }
      .dark .t40-gmv-blue p { color: #93c5fd !important; }
      .dark .t40-gmv-green { background: rgba(6,78,59,0.3) !important; border-color: #065f46 !important; }
      .dark .t40-gmv-green p { color: #6ee7b7 !important; }
      .dark .t40-gmv-neutral { background: rgba(30,41,59,0.6) !important; border-color: #334155 !important; }
      .dark .t40-gmv-neutral p { color: #94a3b8 !important; }
      /* GMV warning banner */
      .dark .t40-gmv-warn { background: rgba(120,53,15,0.2) !important; border-color: #92400e !important; color: #fbbf24 !important; }
      /* Section heading (1 · Portfolio Health, etc.) */
      .dark .t40-section-heading { color: #475569 !important; }
    `}</style>
    <div className="space-y-6">
      {/* ── Section 1: KPI Cards ─────────────────────────────── */}
      <div>
        <div style={{ display: 'flex', gap: 16, flexWrap: 'nowrap' }}>
          <KpiCard
            label="Total Initiatives"
            value={String(data.total)}
            sub="Full portfolio"
            color="#6366f1"
            icon={
              <svg width={20} height={20} fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                  d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2" />
              </svg>
            }
          />
          {/* Rocket icon for Launched */}
          <KpiCard
            label="% Launched"
            value={`${data.pctLaunched}%`}
            sub={`${data.launched} of ${data.total} initiatives`}
            color="#16a34a"
            icon={
              <svg width={20} height={20} fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                  d="M15.59 14.37a6 6 0 01-5.84 7.38v-4.82m5.84-2.56a14.98 14.98 0 006.16-12.12A14.98 14.98 0 009.631 8.41m5.96 5.96a14.926 14.926 0 01-5.841 2.58m-.119-8.54a6 6 0 00-7.381 5.84h4.819m2.562-5.84a14.927 14.927 0 00-2.58 5.84m2.699 2.7c-.103.021-.207.041-.311.06a15.09 15.09 0 01-2.448-2.448 14.9 14.9 0 01.06-.312m-2.24 2.39a4.493 4.493 0 00-1.757 4.306 4.493 4.493 0 004.306-1.758M16.5 9a1.5 1.5 0 11-3 0 1.5 1.5 0 013 0z" />
              </svg>
            }
          />
          {/* Checkmark for On-Track (renamed from On-Target) */}
          <KpiCard
            label="On-Track Rate"
            value={`${data.pctOnTarget}%`}
            sub={`${data.byStatus.Achieved.length + data.byStatus['On Track'].length} of ${data.total} initiatives`}
            sub2={data.totalRevised > 0 ? `${data.totalRevised} target${data.totalRevised === 1 ? '' : 's'} revised` : undefined}
            color="#047857"
            icon={
              <svg width={20} height={20} fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
            }
          />
          {/* Impact WIP card */}
          <KpiCard
            label="Impact WIP"
            value={`${pct(data.byStatus['Impact WIP'].length, data.total)}%`}
            sub={`${data.byStatus['Impact WIP'].length} of ${data.total} initiatives`}
            color="#ea580c"
            icon={
              <svg width={20} height={20} fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                  d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
            }
          />
          {/* Exclamation / warning for At Risk */}
          <KpiCard
            label="At Risk"
            value={`${pct(data.byStatus['At Risk'].length, data.total)}%`}
            sub={`${data.byStatus['At Risk'].length} of ${data.total} initiatives`}
            color="#a16207"
            backgroundColor="#fefce8"
            icon={
              <svg width={20} height={20} fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                  d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
              </svg>
            }
          />
          <KpiCard
            label="GMV Realized"
            value={data.gmvActual > 0 ? '$X.XM' : `${data.pctAchieved}% Achieved`}
            sub={data.gmvExpected > 0 ? `vs $X.XM expected` : `${data.byStatus.Achieved.length} initiatives fully achieved`}
            color="#d97706"
            deltaPositive={undefined}
            delta={undefined}
            icon={
              <svg width={20} height={20} fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                  d="M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
            }
          />
        </div>
      </div>

      {/* ── Section 2: Portfolio Health ─────────────────────────── */}
      <div>
        <p className="t40-section-heading text-xs font-semibold uppercase tracking-widest mb-3" style={{ color: isDark ? '#475569' : '#9ca3af' }}>
          1 · Portfolio Health
        </p>
        <div style={{ display: 'flex', gap: 20, alignItems: 'stretch' }}>

          {/* Left: Impact Health bar — all 40 initiatives, toggle original / revised */}
          <div style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column' }}>
          <Section style={{ height: '100%', boxSizing: 'border-box' }}
            title="Impact Health"
            subtitle={`All ${data.total} initiative${data.total === 1 ? '' : 's'} · ${showRevisedView ? 'revised target view' : 'original target view'}`}
          >
            {/* iOS-style toggle */}
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 20, marginTop: 32 }}>
              <span style={{ fontSize: 12, fontWeight: 600, color: !showRevisedView ? (isDark ? '#f1f5f9' : '#111827') : '#9ca3af' }}>Original Targets</span>
              <div
                onClick={() => setShowRevisedView(v => !v)}
                style={{
                  width: 44, height: 24, borderRadius: 999, cursor: 'pointer',
                  background: showRevisedView ? '#7c3aed' : '#d1d5db',
                  position: 'relative', transition: 'background 0.2s',
                  flexShrink: 0,
                }}
                role="switch"
                aria-checked={showRevisedView}
              >
                <div style={{
                  position: 'absolute', top: 3, left: showRevisedView ? 23 : 3,
                  width: 18, height: 18, borderRadius: '50%', background: '#fff',
                  boxShadow: '0 1px 4px rgba(0,0,0,0.25)',
                  transition: 'left 0.2s',
                }} />
              </div>
              <span style={{ fontSize: 12, fontWeight: 600, color: showRevisedView ? '#a78bfa' : '#9ca3af' }}>
                Revised Targets
                {data.totalRevised > 0 && (
                  <span style={{ marginLeft: 5, background: '#fbbf24', color: '#1e293b', borderRadius: 999, padding: '1px 6px', fontSize: 10, fontWeight: 700 }}>
                    {data.totalRevised}
                  </span>
                )}
              </span>
            </div>

            {showRevisedView ? (
              /* Revised view — show ALL initiatives with current status */
              <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <span style={{ width: 80, fontSize: 11, fontWeight: 600, color: isDark ? '#94a3b8' : '#374151', textAlign: 'right', flexShrink: 0 }}>
                    All ({data.total})
                  </span>
                  <div style={{ flex: 1, height: 32, borderRadius: 6, overflow: 'hidden', display: 'flex', background: '#e5e7eb' }}>
                    {(['Achieved', 'On Track', 'At Risk', 'Impact WIP', 'Not Launched'] as HealthStatus[]).filter(s => data.byStatus[s].length > 0).map(s => {
                      const segPct = (data.byStatus[s].length / data.total) * 100;
                      const tooltipText = `${s} (${data.byStatus[s].length}): ${data.byStatus[s].map(m => m.initiative).join(', ')}`;
                      return (
                        <div key={s} title={tooltipText}
                          style={{ width: `${segPct}%`, background: STATUS_COLOR[s].fill, display: 'flex', alignItems: 'center', justifyContent: 'center', cursor: 'default' }}>
                          {segPct > 6 && <span style={{ color: '#fff', fontSize: 11, fontWeight: 700 }}>{data.byStatus[s].length}</span>}
                        </div>
                      );
                    })}
                  </div>
                </div>
                {/* Legend */}
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px 14px', marginTop: 4 }}>
                  {(['Achieved', 'On Track', 'At Risk', 'Impact WIP', 'Not Launched'] as HealthStatus[]).map(s => (
                    <span key={s} style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 11, color: isDark ? '#94a3b8' : '#6b7280' }}>
                      <span style={{ width: 10, height: 10, borderRadius: 3, background: STATUS_COLOR[s].fill, flexShrink: 0 }} />
                      {s} {data.byStatus[s].length} ({Math.round((data.byStatus[s].length / data.total) * 100)}%)
                    </span>
                  ))}
                  {data.notFilled > 0 && (
                    <span style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 11, color: isDark ? '#94a3b8' : '#6b7280' }}>
                      <span style={{ width: 10, height: 10, borderRadius: 3, background: '#e5e7eb', border: '1px solid #d1d5db', flexShrink: 0 }} />
                      Not filled {data.notFilled} ({Math.round((data.notFilled / data.total) * 100)}%)
                    </span>
                  )}
                </div>
                {/* Revised initiatives list */}
                {data.totalRevised > 0 && (
                  <div style={{ marginTop: 8, borderTop: `1px solid ${isDark ? '#334155' : '#f1f5f9'}`, paddingTop: 8 }}>
                    <button
                      onClick={() => setShowRevisedList(v => !v)}
                      style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 11, color: isDark ? '#94a3b8' : '#6b7280', background: 'none', border: 'none', cursor: 'pointer', padding: 0 }}
                    >
                      <span style={{ fontSize: 8, transform: showRevisedList ? 'rotate(90deg)' : 'rotate(0deg)', display: 'inline-block', transition: 'transform 0.15s' }}>▶</span>
                      <span><strong>{data.totalRevised}</strong> target{data.totalRevised === 1 ? '' : 's'} revised — view initiatives</span>
                    </button>
                    {showRevisedList && (
                      <div style={{ marginTop: 8, display: 'flex', flexDirection: 'column', gap: 6 }}>
                        {data.revisedInitiatives.map(m => {
                          const revisedMetricNames = m.successMetrics
                            .filter(sm => sm.originalTarget != null && String(sm.originalTarget).trim() !== '' && String(sm.target ?? '').trim() !== String(sm.originalTarget).trim())
                            .map(sm => sm.name)
                            .join(', ');
                          return (
                            <div key={m.id} style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 11 }}>
                              <span style={{ width: 8, height: 8, borderRadius: '50%', flexShrink: 0, background: m.impactHealthFlag ? STATUS_COLOR[m.impactHealthFlag].fill : '#e5e7eb' }} />
                              <span style={{ color: isDark ? '#e2e8f0' : '#374151', fontWeight: 500 }}>{m.initiative}</span>
                              {revisedMetricNames && (
                                <span style={{ fontSize: 10, color: isDark ? '#64748b' : '#9ca3af', marginLeft: 'auto', textAlign: 'right' }}>{revisedMetricNames}</span>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                )}
                {/* Disclaimer text */}
                <p className="text-xs text-gray-400 mt-2 italic">* A revision of targets indicate that the previous target was at risk.</p>
              </div>
            ) : (
              /* Original view — show all initiatives with revised ones counted as "At Risk" */
              <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <span style={{ width: 80, fontSize: 11, fontWeight: 600, color: isDark ? '#94a3b8' : '#374151', textAlign: 'right', flexShrink: 0 }}>
                    All ({data.total})
                  </span>
                  <div style={{ flex: 1, height: 32, borderRadius: 6, overflow: 'hidden', display: 'flex', background: '#e5e7eb' }}>
                    {(['Achieved', 'On Track', 'At Risk', 'Impact WIP', 'Not Launched'] as HealthStatus[]).filter(s => data.byStatusOriginal[s].length > 0).map(s => {
                      const segPct = (data.byStatusOriginal[s].length / data.total) * 100;
                      const tooltipText = `${s} (${data.byStatusOriginal[s].length}): ${data.byStatusOriginal[s].map(m => m.initiative).join(', ')}`;
                      return (
                        <div key={s} title={tooltipText}
                          style={{ width: `${segPct}%`, background: STATUS_COLOR[s].fill, display: 'flex', alignItems: 'center', justifyContent: 'center', cursor: 'default' }}>
                          {segPct > 6 && <span style={{ color: '#fff', fontSize: 11, fontWeight: 700 }}>{data.byStatusOriginal[s].length}</span>}
                        </div>
                      );
                    })}
                  </div>
                </div>
                {/* Legend */}
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px 14px', marginTop: 4 }}>
                  {(['Achieved', 'On Track', 'At Risk', 'Impact WIP', 'Not Launched'] as HealthStatus[]).map(s => (
                    <span key={s} style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 11, color: isDark ? '#94a3b8' : '#6b7280' }}>
                      <span style={{ width: 10, height: 10, borderRadius: 3, background: STATUS_COLOR[s].fill, flexShrink: 0 }} />
                      {s} {data.byStatusOriginal[s].length} ({Math.round((data.byStatusOriginal[s].length / data.total) * 100)}%)
                    </span>
                  ))}
                  {data.notFilled > 0 && (
                    <span style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 11, color: isDark ? '#94a3b8' : '#6b7280' }}>
                      <span style={{ width: 10, height: 10, borderRadius: 3, background: '#e5e7eb', border: '1px solid #d1d5db', flexShrink: 0 }} />
                      Not filled {data.notFilled} ({Math.round((data.notFilled / data.total) * 100)}%)
                    </span>
                  )}
                </div>
                {/* Revised initiatives list */}
                {data.totalRevised > 0 && (
                  <div style={{ marginTop: 8, borderTop: `1px solid ${isDark ? '#334155' : '#f1f5f9'}`, paddingTop: 8 }}>
                    <button
                      onClick={() => setShowRevisedList(v => !v)}
                      style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 11, color: isDark ? '#94a3b8' : '#6b7280', background: 'none', border: 'none', cursor: 'pointer', padding: 0 }}
                    >
                      <span style={{ fontSize: 8, transform: showRevisedList ? 'rotate(90deg)' : 'rotate(0deg)', display: 'inline-block', transition: 'transform 0.15s' }}>▶</span>
                      <span><strong>{data.totalRevised}</strong> target{data.totalRevised === 1 ? '' : 's'} revised — view initiatives</span>
                    </button>
                    {showRevisedList && (
                      <div style={{ marginTop: 8, display: 'flex', flexDirection: 'column', gap: 6 }}>
                        {data.revisedInitiatives.map(m => {
                          const revisedMetricNames = m.successMetrics
                            .filter(sm => sm.originalTarget != null && String(sm.originalTarget).trim() !== '' && String(sm.target ?? '').trim() !== String(sm.originalTarget).trim())
                            .map(sm => sm.name)
                            .join(', ');
                          return (
                            <div key={m.id} style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 11 }}>
                              <span style={{ width: 8, height: 8, borderRadius: '50%', flexShrink: 0, background: m.impactHealthFlag ? STATUS_COLOR[m.impactHealthFlag].fill : '#e5e7eb' }} />
                              <span style={{ color: isDark ? '#e2e8f0' : '#374151', fontWeight: 500 }}>{m.initiative}</span>
                              {revisedMetricNames && (
                                <span style={{ fontSize: 10, color: isDark ? '#64748b' : '#9ca3af', marginLeft: 'auto', textAlign: 'right' }}>{revisedMetricNames}</span>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}
          </Section>
          </div>

          {/* Right: Business Vertical Performance + Live Coverage */}
          <div style={{ display: 'flex', gap: 20, alignItems: 'stretch' }}>

          {/* Business Vertical Level Performance */}
          <div style={{ flex: '0 0 280px', display: 'flex', flexDirection: 'column' }}>
          <Section
            style={{ height: '100%', boxSizing: 'border-box' }}
            title="Business Vertical Level Performance"
            subtitle="Impact performance breakdown by business vertical"
          >
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
                <thead>
                  <tr style={{ borderBottom: `2px solid ${isDark ? '#334155' : '#e5e7eb'}` }}>
                    {[
                      { label: 'Business Vertical', icon: '' },
                      { label: 'Total Initiatives', icon: '' },
                      { label: 'Success Rate', subtitle: '(On Track + Achieved)', icon: '🏆' },
                      { label: 'At Risk', icon: '⚠️' },
                      { label: 'Impact WIP', icon: '⏱️' },
                      { label: 'Not Launched', icon: '○' },
                    ].map((col) => (
                      <th key={col.label} style={{
                        padding: '8px 12px', textAlign: col.label === 'Business Vertical' ? 'left' : 'center',
                        fontWeight: 700, fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.04em',
                        color: isDark ? '#94a3b8' : '#6b7280', whiteSpace: 'nowrap',
                        verticalAlign: 'bottom',
                      }}>
                        <div style={{ display: 'flex', flexDirection: 'column', alignItems: col.label === 'Business Vertical' ? 'flex-start' : 'center', gap: 2, minHeight: 32, justifyContent: 'flex-end' }}>
                          <div>
                            {col.icon && <span style={{ marginRight: 4 }}>{col.icon}</span>}{col.label}
                          </div>
                          {'subtitle' in col && col.subtitle ? (
                            <div style={{ fontSize: 9, fontWeight: 500, textTransform: 'none', color: isDark ? '#64748b' : '#9ca3af', lineHeight: 1.2 }}>
                              {col.subtitle}
                            </div>
                          ) : (
                            <div style={{ height: 11 }}></div>
                          )}
                        </div>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {(() => {
                    const verticals = ['ACE', 'Ads', 'Ecomm/Mart', 'Express', 'GFin', 'Mobility', 'Others'];
                    const verticalData = verticals.map(vertical => {
                      // Filter out initiatives with null status (monthly reset - not yet filled)
                      const initiativesInVertical = initiatives.filter(m => m.aopVerticals?.includes(vertical) && m.impactHealthFlag !== null);
                      const total = initiativesInVertical.length;
                      const successRateCount = initiativesInVertical.filter(m => m.impactHealthFlag === 'On Track' || m.impactHealthFlag === 'Achieved').length;
                      const atRiskCount = initiativesInVertical.filter(m => m.impactHealthFlag === 'At Risk').length;
                      const impactWipCount = initiativesInVertical.filter(m => m.impactHealthFlag === 'Impact WIP').length;
                      const notLaunchedCount = initiativesInVertical.filter(m => m.impactHealthFlag === 'Not Launched').length;

                      // Calculate percentages
                      const successRate = total > 0 ? Math.round((successRateCount / total) * 100) : 0;
                      const atRisk = total > 0 ? Math.round((atRiskCount / total) * 100) : 0;
                      const impactWip = total > 0 ? Math.round((impactWipCount / total) * 100) : 0;
                      const notLaunched = total > 0 ? Math.round((notLaunchedCount / total) * 100) : 0;

                      return { vertical, total, successRate, atRisk, impactWip, notLaunched };
                    });

                    return (
                      <>
                        {verticalData.map((row, i) => (
                          <tr key={row.vertical} style={{ background: i % 2 === 1 ? (isDark ? 'rgba(51,65,85,0.3)' : 'rgba(219,234,254,0.25)') : 'transparent', borderBottom: `1px solid ${isDark ? '#1e293b' : '#f3f4f6'}` }}>
                            <td style={{ padding: '8px 12px', fontWeight: 600, color: isDark ? '#e2e8f0' : '#374151' }}>{row.vertical}</td>
                            <td style={{ padding: '8px 12px', textAlign: 'center', color: isDark ? '#94a3b8' : '#6b7280' }}>{row.total}</td>
                            <td style={{ padding: '8px 12px', textAlign: 'center', color: isDark ? '#94a3b8' : '#6b7280' }}>{row.successRate > 0 ? `${row.successRate}%` : '-'}</td>
                            <td style={{ padding: '8px 12px', textAlign: 'center', color: isDark ? '#94a3b8' : '#6b7280' }}>{row.atRisk > 0 ? `${row.atRisk}%` : '-'}</td>
                            <td style={{ padding: '8px 12px', textAlign: 'center', color: isDark ? '#94a3b8' : '#6b7280' }}>{row.impactWip > 0 ? `${row.impactWip}%` : '-'}</td>
                            <td style={{ padding: '8px 12px', textAlign: 'center', color: isDark ? '#94a3b8' : '#6b7280' }}>{row.notLaunched > 0 ? `${row.notLaunched}%` : '-'}</td>
                          </tr>
                        ))}
                      </>
                    );
                  })()}
                </tbody>
              </table>
          </Section>
          </div>

          {/* Live Coverage — compact donut */}
          <div style={{ flex: '0 0 200px', display: 'flex', flexDirection: 'column' }}>
          <Section style={{ height: '100%', boxSizing: 'border-box' }}
            title="Live Coverage"
          >
            {(() => {
              const { buckets, total: tot } = data.midasCoverage;
              const R = 44; const CX = 60; const CY = 58; const circ = 2 * Math.PI * R;
              // Each segment starts after the cumulative arc of previous segments
              const seg1 = tot > 0 ? (buckets.fullyLive.length    / tot) * circ : 0;
              const seg2 = tot > 0 ? (buckets.partialLive.length  / tot) * circ : 0;
              const seg3 = tot > 0 ? (buckets.manual.length       / tot) * circ : 0;
              const liveInitiatives = buckets.fullyLive.length + buckets.partialLive.length;
              return (
                <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 12, paddingTop: 8 }}>
                  <svg width={120} height={116} className="flex-shrink-0">
                    {/* Track = Not configured (fills the full ring) */}
                    <circle cx={CX} cy={CY} r={R} fill="none"
                      stroke={isDark ? '#334155' : '#e2e8f0'} strokeWidth={14} />
                    {/* Manual (amber) — starts after Fully Live + Partially Live */}
                    {buckets.manual.length > 0 && (
                      <circle cx={CX} cy={CY} r={R} fill="none"
                        stroke="#f59e0b" strokeWidth={14}
                        strokeDasharray={`${seg3} ${circ}`}
                        strokeDashoffset={-(seg1 + seg2)}
                        transform={`rotate(-90 ${CX} ${CY})`}
                        strokeLinecap="butt"
                      />
                    )}
                    {/* Partially Live (blue) — starts after Fully Live */}
                    {buckets.partialLive.length > 0 && (
                      <circle cx={CX} cy={CY} r={R} fill="none"
                        stroke="#0ea5e9" strokeWidth={14}
                        strokeDasharray={`${seg2} ${circ}`}
                        strokeDashoffset={-seg1}
                        transform={`rotate(-90 ${CX} ${CY})`}
                        strokeLinecap="butt"
                      />
                    )}
                    {/* Fully Live (green) — starts at top */}
                    {buckets.fullyLive.length > 0 && (
                      <circle cx={CX} cy={CY} r={R} fill="none"
                        stroke="#16a34a" strokeWidth={14}
                        strokeDasharray={`${seg1} ${circ}`}
                        strokeDashoffset={0}
                        transform={`rotate(-90 ${CX} ${CY})`}
                        strokeLinecap="butt"
                      />
                    )}
                    <text x={CX} y={CY - 6} textAnchor="middle" fontSize={20} fontWeight="bold" fill={isDark ? '#f1f5f9' : '#1e293b'}>{liveInitiatives}</text>
                    <text x={CX} y={CY + 11} textAnchor="middle" fontSize={9} fill={isDark ? '#94a3b8' : '#6b7280'}>of {tot} initiatives</text>
                  </svg>
                  {/* Legend — initiative counts per bucket */}
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 6, width: '100%' }}>
                    {[
                      { label: 'Fully Live',     count: buckets.fullyLive.length,    color: '#16a34a',                    tooltip: 'All success metrics for the initiative is/are tracked live via Midas' },
                      { label: 'Partially Live', count: buckets.partialLive.length,  color: '#0ea5e9',                    tooltip: 'Some of the success metrics for the initiative is/are tracked live via Midas' },
                      { label: 'Manual',         count: buckets.manual.length,       color: '#f59e0b',                    tooltip: 'All Success metric actuals are updated manually by PST PA/owners for the initiative' },
                      { label: 'Not configured', count: buckets.unconfigured.length, color: isDark ? '#475569' : '#cbd5e1', tooltip: 'Success metrics for these initaitves are not tracked currently or Initiative is yet to launch'},
                    ].map(({ label, count, color, tooltip }) => count > 0 && (
                      <div key={label} title={tooltip} style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 11, cursor: 'help' }}>
                        <span style={{ width: 9, height: 9, borderRadius: 2, background: color, flexShrink: 0 }} />
                        <span style={{ color: isDark ? '#94a3b8' : '#6b7280', flex: 1 }}>{label}</span>
                        <span style={{ fontWeight: 600, color: isDark ? '#e2e8f0' : '#374151' }}>{count}</span>
                        <span style={{ color: isDark ? '#475569' : '#9ca3af' }}>({Math.round((count / tot) * 100)}%)</span>
                      </div>
                    ))}
                    {/* Metrics count footnote */}
                    <div style={{ marginTop: 4, paddingTop: 6, borderTop: `1px solid ${isDark ? '#334155' : '#e5e7eb'}` }}>
                      <p style={{ fontSize: 10, color: isDark ? '#64748b' : '#9ca3af', fontStyle: 'italic' }}>
                        *{data.midasCoverage.liveMetrics} of {data.midasCoverage.totalMetrics} metrics live via Midas
                      </p>
                    </div>
                  </div>
                </div>
              );
            })()}
          </Section>
          </div>

          </div>{/* end right half */}

        </div>
      </div>

      {/* ── Section 4: Financial & Strategic Impact ─────────────── */}
      {/* ── Section 2: Financial & Strategic Impact ────────────────────────────── */}
      <p className="t40-section-heading text-xs font-semibold uppercase tracking-widest mb-3" style={{ color: isDark ? '#475569' : '#9ca3af' }}>
        2 · Financial & Strategic Impact
      </p>

      {/* ── AOP Flow Visualization ──────────────────────────────────── */}
      {(() => {
        const yr = selectedAopYear;
        const impacting   = yr === '2026' ? data.aopImpacting       : data.aopFutureImpacting;
        const criticalCnt = yr === '2026' ? data.aopCriticalCount   : data.aopFutureCriticalCount;
        const relevantCnt = yr === '2026' ? data.aopRelevantCount   : data.aopFutureRelevantCount;
        const secureCnt   = yr === '2026' ? data.aopSecureCount     : data.aopFutureSecureCount;
        const atRiskCnt   = yr === '2026' ? data.aopAtRisk.length   : data.aopFutureAtRisk.length;
        const otherCnt    = impacting - secureCnt - atRiskCnt;
        const securePct   = impacting > 0 ? Math.round((secureCnt / impacting) * 100) : 0;
        const atRiskPct   = impacting > 0 ? Math.round((atRiskCnt  / impacting) * 100) : 0;
        const otherPct    = impacting > 0 ? 100 - securePct - atRiskPct : 0;

        // First donut (portfolio) uses indigo — same as rest of the app
        const COLOR_PORTFOLIO = '#4f46e5';  // indigo-600
        // Second donut uses crimson — lighter shades so it's not too dark
        const COLOR_CRITICAL  = '#e11d48';  // rose-600 — vibrant crimson
        const COLOR_RELEVANT  = '#fda4af';  // rose-300 — light pink-crimson
        const COLOR_AT_RISK   = '#eab308';  // amber — STATUS_COLOR['At Risk'].fill, consistent with dashboard
        const COLOR_SECURE    = '#16a34a';  // green-600
        const COLOR_TRACK     = isDark ? '#334155' : '#e5e7eb';

        // Main portfolio donut (impacting of total)
        const R1 = 52; const C1 = 70; const circ1 = 2 * Math.PI * R1;
        const frac1 = data.total > 0 ? impacting / data.total : 0;

        // Critical/Relevant split donut
        const R2 = 44; const C2 = 55; const circ2 = 2 * Math.PI * R2;
        const critSeg = impacting > 0 ? (criticalCnt / impacting) * circ2 : 0;
        const relSeg  = impacting > 0 ? (relevantCnt  / impacting) * circ2 : 0;

        const arrow = (
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0, padding: '0 8px' }}>
            <svg width={36} height={20} fill="none" viewBox="0 0 36 20">
              <path d="M0 10h30M22 3l10 7-10 7" stroke={isDark ? '#475569' : '#cbd5e1'} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </div>
        );

        return (
          <Section title="AOP IMPACT">
            {/* Fiscal year selector */}
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 28 }}>
              <span style={{ fontSize: 11, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.07em', color: isDark ? '#64748b' : '#9ca3af' }}>
                Fiscal Year Select:
              </span>
              {([['2026', '2026'], ['2027', '2027 onwards']] as const).map(([val, label]) => (
                <button
                  key={val}
                  onClick={() => setSelectedAopYear(val)}
                  style={{
                    padding: '4px 16px', borderRadius: 999, fontSize: 13, fontWeight: 600,
                    border: `2px solid ${selectedAopYear === val ? COLOR_PORTFOLIO : (isDark ? '#475569' : '#e2e8f0')}`,
                    background: selectedAopYear === val ? COLOR_PORTFOLIO : 'transparent',
                    color: selectedAopYear === val ? '#fff' : (isDark ? '#94a3b8' : '#374151'),
                    cursor: 'pointer', transition: 'all 0.15s',
                  }}
                >
                  {label}
                </button>
              ))}
              {!data.anyAopFlagged && (
                <span style={{ fontSize: 10, color: '#f59e0b', fontStyle: 'italic', marginLeft: 8 }}>
                  No AOP flags set yet — configure in Admin Panel
                </span>
              )}
            </div>

            {/* Full-width 3-panel flow */}
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 44px 1fr 44px 1fr', alignItems: 'center' }}>

              {/* Panel 1: TopX Impacting AOP donut */}
              <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 10 }}>
                <svg viewBox="0 0 140 140" width={140} height={140}>
                  <circle cx={C1} cy={C1} r={R1} fill="none" stroke={COLOR_TRACK} strokeWidth={20} />
                  {frac1 > 0 && (
                    <circle cx={C1} cy={C1} r={R1} fill="none" stroke={COLOR_PORTFOLIO}
                      strokeWidth={20}
                      strokeDasharray={`${circ1 * frac1} ${circ1 * (1 - frac1)}`}
                      transform={`rotate(-90 ${C1} ${C1})`}
                      strokeLinecap="butt"
                    />
                  )}
                  <text x={C1} y={C1 - 7} textAnchor="middle" fontSize={26} fontWeight={700} fill={isDark ? '#f1f5f9' : '#111827'} className="t40-chart-val">{impacting}</text>
                  <text x={C1} y={C1 + 13} textAnchor="middle" fontSize={10} fill={isDark ? '#94a3b8' : '#6b7280'} className="t40-chart-label">of {data.total}</text>
                </svg>
                <div style={{ textAlign: 'center' }}>
                  <div style={{ fontSize: 11, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.06em', color: isDark ? '#cbd5e1' : '#374151' }}>
                    TopX initiatives impacting AOP {yr === '2026' ? '2026' : '2027 onwards'}
                  </div>
                  <div style={{ fontSize: 11, color: isDark ? '#475569' : '#9ca3af', marginTop: 2 }}>of {data.total} portfolio</div>
                </div>
              </div>

              {arrow}

              {/* Panel 2: Critical / Relevant donut + breakdown */}
              <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 10 }}>
                <svg viewBox="0 0 110 110" width={120} height={120}>
                  <circle cx={C2} cy={C2} r={R2} fill="none" stroke={COLOR_TRACK} strokeWidth={16} />
                  {relevantCnt > 0 && (
                    <circle cx={C2} cy={C2} r={R2} fill="none" stroke={COLOR_RELEVANT} strokeWidth={16}
                      strokeDasharray={`${relSeg} ${circ2}`}
                      strokeDashoffset={-critSeg}
                      strokeLinecap="butt"
                      transform={`rotate(-90 ${C2} ${C2})`} />
                  )}
                  {criticalCnt > 0 && (
                    <circle cx={C2} cy={C2} r={R2} fill="none" stroke={COLOR_CRITICAL} strokeWidth={16}
                      strokeDasharray={`${critSeg} ${circ2}`}
                      strokeDashoffset={0}
                      strokeLinecap="butt"
                      transform={`rotate(-90 ${C2} ${C2})`} />
                  )}
                  {impacting === 0 && (
                    <text x={C2} y={C2 + 5} textAnchor="middle" fontSize={11} fill={isDark ? '#64748b' : '#9ca3af'}>No data</text>
                  )}
                </svg>
                <div style={{ display: 'flex', gap: 28, justifyContent: 'center' }}>
                  <div style={{ textAlign: 'center' }}>
                    <div style={{ fontSize: 38, fontWeight: 700, color: isDark ? '#fda4af' : COLOR_CRITICAL, lineHeight: 1 }}>{criticalCnt}</div>
                    <div style={{ fontSize: 10, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.04em', color: isDark ? '#94a3b8' : '#6b7280', marginTop: 5 }}>Critical to AOP</div>
                  </div>
                  <div style={{ textAlign: 'center' }}>
                    <div style={{ fontSize: 38, fontWeight: 700, color: isDark ? '#fecdd3' : COLOR_RELEVANT, lineHeight: 1 }}>{relevantCnt}</div>
                    <div style={{ fontSize: 10, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.04em', color: isDark ? '#94a3b8' : '#6b7280', marginTop: 5 }}>Relevant to AOP</div>
                  </div>
                </div>
              </div>

              {arrow}

              {/* Panel 3: AOP Portfolio Health */}
              <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8 }}>
                {impacting > 0 ? (
                  <div style={{ display: 'flex', borderRadius: 10, overflow: 'hidden', width: '80%', maxWidth: 220 }}>
                    {secureCnt > 0 && (
                      <div style={{ flex: secureCnt, background: COLOR_SECURE, padding: '14px 0', textAlign: 'center' }}>
                        <div style={{ fontSize: 22, fontWeight: 700, color: '#fff' }}>{secureCnt}</div>
                        <div style={{ fontSize: 11, color: '#bbf7d0' }}>({securePct}%)</div>
                      </div>
                    )}
                    {atRiskCnt > 0 && (
                      <div style={{ flex: atRiskCnt, background: COLOR_AT_RISK, padding: '14px 0', textAlign: 'center' }}>
                        <div style={{ fontSize: 22, fontWeight: 700, color: '#fff' }}>{atRiskCnt}</div>
                        <div style={{ fontSize: 11, color: '#fef9c3' }}>({atRiskPct}%)</div>
                      </div>
                    )}
                    {/* Remaining: Impact WIP + Not Launched */}
                    {otherCnt > 0 && (
                      <div style={{ flex: otherCnt, background: isDark ? '#334155' : '#e5e7eb', padding: '14px 0', textAlign: 'center' }}>
                        <div style={{ fontSize: 22, fontWeight: 700, color: isDark ? '#94a3b8' : '#6b7280' }}>{otherCnt}</div>
                        <div style={{ fontSize: 11, color: isDark ? '#64748b' : '#9ca3af' }}>({otherPct}%)</div>
                      </div>
                    )}
                  </div>
                ) : (
                  <div style={{ width: '80%', maxWidth: 220, borderRadius: 10, background: isDark ? '#1e293b' : '#f8fafc', border: `1px dashed ${isDark ? '#334155' : '#e2e8f0'}`, padding: '20px 0', textAlign: 'center' }}>
                    <div style={{ fontSize: 12, color: isDark ? '#475569' : '#9ca3af', fontStyle: 'italic' }}>No AOP initiatives</div>
                  </div>
                )}
                <div style={{ textAlign: 'center', marginTop: 2 }}>
                  <div style={{ fontSize: 10, color: isDark ? '#475569' : '#9ca3af' }}>Active AOP Count = {impacting}</div>
                  <div style={{ fontSize: 11, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.06em', color: isDark ? '#94a3b8' : '#374151', marginTop: 3 }}>AOP Portfolio Health</div>
                  <div style={{ display: 'flex', justifyContent: 'center', gap: 14, marginTop: 5 }}>
                    <span style={{ display: 'flex', alignItems: 'center', gap: 4, fontSize: 10, color: isDark ? '#86efac' : '#15803d' }}>
                      <span style={{ width: 8, height: 8, borderRadius: '50%', background: COLOR_SECURE, display: 'inline-block' }} /> Secure
                    </span>
                    <span style={{ display: 'flex', alignItems: 'center', gap: 4, fontSize: 10, color: isDark ? '#fde68a' : '#a16207' }}>
                      <span style={{ width: 8, height: 8, borderRadius: '50%', background: COLOR_AT_RISK, display: 'inline-block' }} /> At Risk
                    </span>
                    <span style={{ display: 'flex', alignItems: 'center', gap: 4, fontSize: 10, color: isDark ? '#64748b' : '#9ca3af' }}>
                      <span style={{ width: 8, height: 8, borderRadius: '50%', background: isDark ? '#334155' : '#e5e7eb', display: 'inline-block' }} /> Impact WIP / Not Launched
                    </span>
                  </div>
                </div>
              </div>

            </div>

            {/* Descriptions */}
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 24, paddingTop: 20, marginTop: 20, borderTop: `1px solid ${isDark ? '#334155' : '#f3f4f6'}` }}>
              <div>
                <p style={{ fontSize: 11, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.06em', color: isDark ? '#fda4af' : COLOR_CRITICAL, marginBottom: 4 }}>Critical to AOP</p>
                <p style={{ fontSize: 12, lineHeight: 1.6, color: isDark ? '#94a3b8' : '#6b7280' }}>
                  Initiatives directly impacting the Annual Operating Plan (AOP) in {yr === '2026' ? '2026' : '2027 onwards'}. High priority drivers for current year growth and revenue targets.
                </p>
              </div>
              <div>
                <p style={{ fontSize: 11, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.06em', color: isDark ? '#fecdd3' : COLOR_RELEVANT, marginBottom: 4 }}>Relevant to AOP</p>
                <p style={{ fontSize: 12, lineHeight: 1.6, color: isDark ? '#94a3b8' : '#6b7280' }}>
                  Initiatives with indirect AOP impact or AOP impact to be realized from 2027 onwards.
                </p>
              </div>
            </div>
          </Section>
        );
      })()}

      {/* 4c: GMV Bullet Chart - Always visible */}
      {(data.gmvExpected > 0 || data.gmvActual > 0) && (
        <Section
          title="GMV Performance vs. Expectation"
          subtitle="Expected GMV target (▼) vs. actual realized GMV across launched initiatives"
          className="mt-5"
        >
          <div className="t40-gmv-warn mb-4 flex items-center gap-2 px-3 py-2 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-700">
            <svg width={14} height={14} fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
            GMV actuals not yet available — update the "Target" field on GMV-tagged metrics to populate this section.
          </div>
          <div style={{ display: 'flex', gap: 16 }}>
            <div style={{ flex: 1 }} className="t40-gmv-blue text-center p-4 rounded-lg bg-blue-50 border border-blue-100">
              <p className="text-xs text-blue-600 font-medium">Expected GMV Impact</p>
              <p className="text-2xl font-bold text-blue-700 mt-1">$X.XM</p>
              <p className="text-xs text-gray-400 mt-0.5">Across all launched initiatives</p>
            </div>
            <div style={{ flex: 1 }} className="t40-gmv-green text-center p-4 rounded-lg bg-green-50 border border-green-100">
              <p className="text-xs text-green-600 font-medium">GMV Realized</p>
              <p className="text-2xl font-bold text-green-700 mt-1">$X.XM</p>
              <p className="text-xs text-gray-400 mt-0.5">Update with verified actuals</p>
            </div>
            <div style={{ flex: 1 }} className="t40-gmv-neutral text-center p-4 rounded-lg bg-gray-50 border border-gray-100">
              <p className="text-xs text-gray-500 font-medium">Achievement Rate</p>
              <p className="text-2xl font-bold text-gray-400 mt-1">—%</p>
              <p className="text-xs text-gray-400 mt-0.5">Available once actuals are filed</p>
            </div>
          </div>
        </Section>
      )}

      {/* ── Section 5: Top Performing & Requires Attention ────────── */}
      {(data.topPerforming.length > 0 || data.requiresAttention.length > 0) && (
        <div>
          <p className="t40-section-heading text-xs font-semibold uppercase tracking-widest mb-3" style={{ color: isDark ? '#475569' : '#9ca3af' }}>
            3 · Initiative Highlights
          </p>
          <div style={{ display: 'flex', gap: 20, alignItems: 'stretch' }}>

            {/* Top Performing */}
            <div style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column' }}>
            <Section
              style={{ height: '100%', boxSizing: 'border-box' }}
              title="Top Performing Initiatives"
              subtitle="Achieved and on-track initiatives with strong momentum"
            >
              {data.topPerforming.length === 0 ? (
                <p className="text-sm text-gray-400 text-center py-6">No top-performing initiatives yet</p>
              ) : (
                <div className="space-y-3">
                  {data.topPerforming.map(m => (
                    <InitiativeCard key={m.id} initiative={m} variant="top" lastCompletePeriod={cycle.lastCompletePeriod} />
                  ))}
                </div>
              )}
            </Section>
            </div>

            {/* Requires Attention */}
            <div style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column' }}>
            <Section
              style={{ height: '100%', boxSizing: 'border-box' }}
              title="Initiatives Requiring Attention"
              subtitle="At risk and impact-WIP initiatives needing leadership focus"
            >
              {data.requiresAttention.length === 0 ? (
                <div className="flex flex-col items-center justify-center py-8 gap-2">
                  <svg className="w-10 h-10 text-green-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5}
                      d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
                  </svg>
                  <p className="text-sm text-green-600 font-medium">No at-risk initiatives</p>
                  <p className="text-xs text-gray-400">Portfolio health looks good</p>
                </div>
              ) : (
                <div className="space-y-3">
                  {data.requiresAttention.map(m => (
                    <InitiativeCard key={m.id} initiative={m} variant="risk" lastCompletePeriod={cycle.lastCompletePeriod} />
                  ))}
                </div>
              )}
            </Section>
            </div>
          </div>
        </div>
      )}

      {/* ── Footer ────────────────────────────────────────────────── */}
      <div className="text-center pt-2 pb-4">
        <p className="text-xs text-gray-400">
          TopX summary · {reportingPeriod} · Data as of {formatDate(lastUpdated)} ·
          <span className="ml-1">For internal use only</span>
        </p>
      </div>
    </div>
    </>
  );
};

Top40Digest.displayName = 'Top40Digest';

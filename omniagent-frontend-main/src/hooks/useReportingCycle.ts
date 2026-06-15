import { useQuery } from '@tanstack/react-query';
import { top40Service, ReportingCycle } from '@services/top40Service';

/**
 * Fallback cycle matching the current hardcoded Jan 2026 state.
 * Used when the backend reporting-cycles API is not yet available,
 * ensuring zero visual regression during rollout.
 */
/**
 * Fallback matching the actual backend response shape.
 * id === 0 signals the API is not yet reachable (used by MonthlyResetBanner to hide itself).
 * Labels match what the backend seeded for H1 2026.
 */
const H1_2026_FALLBACK: ReportingCycle = {
  id: 0,
  name: 'H1 2026',
  half: 'H1',
  year: 2026,
  startMonth: '2026-01',
  endMonth: '2026-06',
  baselineMonth: '2025-12',
  baselineLabel: 'BASELINE DEC 2025',
  targetLabel: 'H1 2026 TARGETS',
  currentPeriod: '2026-03',
  lastCompletePeriod: '2026-02',
  isActive: true,
};

export interface UseReportingCycleReturn {
  cycle: ReportingCycle;
  /** Human-readable label for the last complete period, e.g. "Jan'26" */
  lastCompletePeriodLabel: string;
  isLoading: boolean;
  error: Error | null;
}

/** Format a YYYY-MM string into a short display label like "Jan'26" */
function formatPeriodLabel(period: string): string {
  const [year, month] = period.split('-');
  const date = new Date(Number(year), Number(month) - 1, 1);
  const mon = date.toLocaleString('en-US', { month: 'short' });
  const yr = String(year).slice(2);
  return `${mon}'${yr}`;
}

export const useReportingCycle = (): UseReportingCycleReturn => {
  const { data: cycle, isLoading, error } = useQuery<ReportingCycle, Error>({
    queryKey: ['top40-active-cycle'],
    queryFn: () => top40Service.fetchActiveCycle(),
    staleTime: 5 * 60 * 1000, // cycle config changes rarely — cache for 5 min
    retry: 1,
  });

  const resolved = cycle ?? H1_2026_FALLBACK;
  console.log('[top40] useReportingCycle resolved:', { lastCompletePeriod: resolved.lastCompletePeriod, source: cycle ? 'API' : 'FALLBACK' });
  const lastCompletePeriodLabel = formatPeriodLabel(resolved.lastCompletePeriod);

  return {
    cycle: resolved,
    lastCompletePeriodLabel,
    isLoading,
    error: error ?? null,
  };
};

import { FC, useState, useEffect } from 'react';
import { FiX, FiCalendar } from 'react-icons/fi';
import { useReportingCycle } from '@hooks/useReportingCycle';
import { useTilePermissions } from '@hooks/useTilePermissions';
import { useQuery } from '@tanstack/react-query';
import { top40Service } from '@services/top40Service';

const DEFAULT_REFRESH_DAY = 6;
const DEFAULT_DEADLINE_DAY = 14;

function formatMonthLabel(period: string): string {
  const [year, month] = period.split('-');
  const date = new Date(Number(year), Number(month) - 1, 1);
  return date.toLocaleString('en-US', { month: 'long', year: 'numeric' });
}

function ordinalSuffix(day: number): string {
  if (day === 1 || day === 21 || day === 31) return 'st';
  if (day === 2 || day === 22) return 'nd';
  if (day === 3 || day === 23) return 'rd';
  return 'th';
}

function getOrdinal(day: number): string {
  return `${day}${ordinalSuffix(day)}`;
}

function getCurrentDaySGT(): number {
  return parseInt(
    new Date().toLocaleDateString('en-SG', { timeZone: 'Asia/Singapore', day: 'numeric' }),
    10
  );
}

export const MonthlyResetBanner: FC = () => {
  const { cycle } = useReportingCycle();
  const { canEditTile, isAdmin, permissions } = useTilePermissions();
  const [dismissed, setDismissed] = useState(true); // start hidden to avoid flash

  const storageKey = `top40_reset_banner_dismissed_${cycle.currentPeriod}`;

  const { data: backendConfig } = useQuery({
    queryKey: ['notification-config'],
    queryFn: () => top40Service.fetchNotificationConfig(),
    staleTime: 5 * 60 * 1000,
  });

  const monthlyRefreshDay = backendConfig?.monthlyRefreshDay ?? DEFAULT_REFRESH_DAY;
  const deadlineDay = backendConfig?.deadlineDay ?? DEFAULT_DEADLINE_DAY;

  useEffect(() => {
    const wasDismissed = localStorage.getItem(storageKey) === 'true';
    setDismissed(wasDismissed);
  }, [storageKey]);

  const todaySGT = getCurrentDaySGT();
  const inWindow = todaySGT >= monthlyRefreshDay && todaySGT <= deadlineDay;

  if (dismissed || !inWindow || cycle.id === 0) return null;

  const handleDismiss = () => {
    localStorage.setItem(storageKey, 'true');
    setDismissed(true);
  };

  const canEdit = isAdmin || canEditTile('top40_scorecard');
  const isInitiativeOwner = permissions?.groups?.includes('ti-plf-analytics-portal-topx-impact-score-card-initiative-owners') ?? false;
  const canUpdateFlags = canEdit || isInitiativeOwner;

  const assessmentMonthLabel = formatMonthLabel(cycle.lastCompletePeriod);

  // Full deadline date e.g. "13th April 2026" derived from current period + deadlineDay
  const [cycleYear, cycleMonth] = cycle.currentPeriod.split('-');
  const deadlineMonthName = new Date(Number(cycleYear), Number(cycleMonth) - 1, 1)
    .toLocaleString('en-US', { month: 'long' });
  const deadlineDateLabel = `${getOrdinal(deadlineDay)} ${deadlineMonthName} ${cycleYear}`;

  return (
    <div className="mb-4 bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-700 rounded-lg p-4 flex items-start justify-between gap-3">
      <div className="flex items-start gap-3">
        <FiCalendar className="h-5 w-5 text-blue-600 dark:text-blue-400 flex-shrink-0 mt-0.5" />
        <div>
          <p className="text-sm font-semibold text-blue-800 dark:text-blue-200">
            {assessmentMonthLabel} assessment is ongoing
          </p>
          <p className="text-xs text-blue-700 dark:text-blue-300 mt-1">
            The assessment window runs from the{' '}
            <strong>{getOrdinal(monthlyRefreshDay)}</strong> to the{' '}
            <strong>{getOrdinal(deadlineDay)}</strong> of this month.{' '}
            Impact Health Flags will be updated by <strong>{deadlineDateLabel}</strong>.
          </p>
          {canUpdateFlags && (
            <p className="text-xs text-blue-700 dark:text-blue-300 mt-1.5 pt-1.5 border-t border-blue-200 dark:border-blue-700">
              <strong>PST Owners:</strong> Please update <strong>Impact Health Flag</strong> and{' '}
              <strong>Impact Summary</strong> for <strong>{assessmentMonthLabel}</strong> to reflect the latest status.
            </p>
          )}
        </div>
      </div>
      <button
        onClick={handleDismiss}
        className="text-blue-500 dark:text-blue-400 hover:text-blue-700 dark:hover:text-blue-200 flex-shrink-0 transition-colors mt-0.5"
        title="Dismiss for this month"
      >
        <FiX className="h-4 w-4" />
      </button>
    </div>
  );
};

import { FC } from 'react';
import type { MonthlyActual } from '../top40Types';

interface MonthlyActualsRowProps {
  monthlyActuals: MonthlyActual[];
  unit?: 'number' | 'percentage' | 'currency' | 'duration' | 'text';
}

function formatPeriodLabel(period: string): string {
  const [year, month] = period.split('-');
  const date = new Date(Number(year), Number(month) - 1, 1);
  const mon = date.toLocaleString('en-US', { month: 'short' });
  return `${mon}'${String(year).slice(2)}`;
}

const SourceBadge: FC<{ entry: MonthlyActual }> = ({ entry }) => {
  if (entry.isLive) {
    return (
      <span className="inline-flex items-center px-1 py-0 text-[8px] font-semibold bg-green-50 dark:bg-green-900/30 text-green-700 dark:text-green-300 rounded border border-green-200 dark:border-green-700">
        LIVE
      </span>
    );
  }
  if (entry.source === 'midas') {
    return (
      <span className="inline-flex items-center px-1 py-0 text-[8px] font-semibold bg-blue-50 dark:bg-blue-900/30 text-blue-700 dark:text-blue-300 rounded border border-blue-200 dark:border-blue-700">
        MIDAS
      </span>
    );
  }
  return (
    <span className="inline-flex items-center px-1 py-0 text-[8px] font-semibold bg-gray-50 dark:bg-gray-700 text-gray-500 dark:text-gray-400 rounded border border-gray-200 dark:border-gray-600">
      MANUAL
    </span>
  );
};

export const MonthlyActualsRow: FC<MonthlyActualsRowProps> = ({ monthlyActuals }) => {
  return (
    <tr className="bg-slate-50/70 dark:bg-slate-800/30">
      <td colSpan={99} className="px-6 py-2.5 border-b border-gray-200 dark:border-gray-700">
        <div className="flex items-start gap-4 overflow-x-auto pb-1">
          <span className="text-[10px] font-semibold text-gray-400 dark:text-gray-500 uppercase tracking-wider whitespace-nowrap pt-2 min-w-[60px]">
            Monthly breakdown
          </span>
          <div className="flex gap-2 flex-wrap">
            {monthlyActuals.map(entry => (
              <div
                key={entry.period}
                className="flex flex-col gap-1 min-w-[80px] bg-white dark:bg-slate-700/60 rounded-md border border-gray-200 dark:border-gray-600 p-2 shadow-sm"
              >
                <div className="flex items-center justify-between gap-1 border-b border-gray-100 dark:border-gray-600 pb-1 mb-0.5">
                  <span className="text-[10px] font-semibold text-gray-600 dark:text-gray-300 uppercase">
                    {formatPeriodLabel(entry.period)}
                  </span>
                  <SourceBadge entry={entry} />
                </div>
                <div className="space-y-0.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[9px] text-gray-400 dark:text-gray-500 uppercase font-medium">Exp</span>
                    <span className="text-[11px] text-gray-600 dark:text-gray-300 tabular-nums">
                      {entry.expectedFormatted || '—'}
                    </span>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[9px] text-gray-400 dark:text-gray-500 uppercase font-medium">Act</span>
                    <span className={`text-[11px] font-semibold tabular-nums ${entry.actualFormatted ? 'text-gray-800 dark:text-gray-100' : 'text-gray-400 dark:text-gray-500'}`}>
                      {entry.actualFormatted || '—'}
                    </span>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </td>
    </tr>
  );
};

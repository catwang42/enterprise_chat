import { FC } from 'react';

interface SummaryCardsProps {
  metrics: {
    achieved: number;
    onTrack: number;
    atRisk: number;
    impactWIP: number;
    notLaunched: number;
  };
  activeFilter: string;
  onFilterClick: (status: string) => void;
}

export const SummaryCards: FC<SummaryCardsProps> = ({ metrics, activeFilter, onFilterClick }) => {
  const summaryData = [
    {
      label: 'Achieved',
      filterValue: 'Achieved',
      count: metrics.achieved,
      emoji: '🏆',
      bgColor: 'bg-green-50 dark:bg-green-900/20',
      countColor: 'text-green-700 dark:text-green-300',
      labelColor: 'text-green-600 dark:text-green-400',
      borderColor: 'border-green-200 dark:border-green-800',
      activeBgColor: 'bg-green-100 dark:bg-green-900/40',
      activeBorderColor: 'border-green-500 dark:border-green-500',
      activeLineColor: '#22c55e',
    },
    {
      label: 'On Track',
      filterValue: 'On Track',
      count: metrics.achieved + metrics.onTrack,
      emoji: '✓',
      bgColor: 'bg-emerald-50 dark:bg-emerald-900/20',
      countColor: 'text-emerald-700 dark:text-emerald-300',
      labelColor: 'text-emerald-600 dark:text-emerald-400',
      borderColor: 'border-emerald-200 dark:border-emerald-800',
      activeBgColor: 'bg-emerald-100 dark:bg-emerald-900/40',
      activeBorderColor: 'border-emerald-500 dark:border-emerald-500',
      activeLineColor: '#10b981',
    },
    {
      label: 'At Risk',
      filterValue: 'At Risk',
      count: metrics.atRisk,
      emoji: '!',
      bgColor: 'bg-yellow-50 dark:bg-yellow-900/20',
      countColor: 'text-yellow-700 dark:text-yellow-300',
      labelColor: 'text-yellow-600 dark:text-yellow-400',
      borderColor: 'border-yellow-200 dark:border-yellow-800',
      activeBgColor: 'bg-yellow-100 dark:bg-yellow-900/40',
      activeBorderColor: 'border-yellow-500 dark:border-yellow-500',
      activeLineColor: '#eab308',
    },
    {
      label: 'Impact WIP',
      filterValue: 'Impact WIP',
      count: metrics.impactWIP,
      emoji: '?',
      bgColor: 'bg-orange-50 dark:bg-orange-900/20',
      countColor: 'text-orange-700 dark:text-orange-300',
      labelColor: 'text-orange-600 dark:text-orange-400',
      borderColor: 'border-orange-200 dark:border-orange-800',
      activeBgColor: 'bg-orange-100 dark:bg-orange-900/40',
      activeBorderColor: 'border-orange-500 dark:border-orange-500',
      activeLineColor: '#f97316',
    },
    {
      label: 'Not Launched',
      filterValue: 'Not Launched',
      count: metrics.notLaunched,
      emoji: '⊙',
      bgColor: 'bg-gray-50 dark:bg-gray-800/50',
      countColor: 'text-gray-600 dark:text-gray-300',
      labelColor: 'text-gray-500 dark:text-gray-400',
      borderColor: 'border-gray-200 dark:border-gray-700',
      activeBgColor: 'bg-gray-100 dark:bg-gray-800',
      activeBorderColor: 'border-gray-500 dark:border-gray-500',
      activeLineColor: '#6b7280',
    },
  ];

  return (
    <div className="flex gap-3 mb-6 w-full">
      {summaryData.map((item) => {
        const isActive = activeFilter === item.filterValue;
        return (
          <button
            key={item.label}
            onClick={() => onFilterClick(item.filterValue)}
            title={isActive ? 'Click to remove filter' : 'Click to filter'}
            className={`flex-1 p-4 border-2 rounded-lg transition-all cursor-pointer hover:shadow-md ${
              isActive
                ? `${item.activeBorderColor} ${item.activeBgColor} shadow-md`
                : `${item.borderColor} ${item.bgColor} hover:border-opacity-80`
            }`}
          >
            <div className="flex items-center justify-between">
              <div className="flex-1 min-w-0">
                <p className={`text-xs font-medium mb-1 whitespace-nowrap text-left ${item.labelColor}`}>
                  {item.label}
                </p>
                <p className={`text-2xl font-bold text-left ${item.countColor}`}>{item.count}</p>
              </div>
              <span className={`text-2xl ml-2 flex-shrink-0 select-none ${item.countColor} ${isActive ? 'scale-110' : ''}`}>
                {item.emoji}
              </span>
            </div>
            {/* Active indicator line — inline style avoids Tailwind JIT not scanning dynamic class names */}
            <div
              className="mt-2 h-0.5 rounded-full transition-all"
              style={{ backgroundColor: isActive ? item.activeLineColor : 'transparent' }}
            />
          </button>
        );
      })}
    </div>
  );
};

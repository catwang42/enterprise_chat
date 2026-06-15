import { FC, useState, useRef, useEffect } from 'react';
import { useQuery } from '@tanstack/react-query';
import { FiCalendar, FiChevronDown, FiCheck, FiClock } from 'react-icons/fi';
import { top40Service, ReportingCycle } from '@services/top40Service';
import { useReportingCycle } from '@hooks/useReportingCycle';

interface ReportingPeriodPickerProps {
  /** Called when the user selects a cycle. `null` means back to active/live view. */
  onCycleChange?: (cycle: ReportingCycle | null) => void;
  /** The currently selected cycle id (null = live active cycle). */
  selectedCycleId?: number | null;
}

const FALLBACK_CYCLES: ReportingCycle[] = [
  {
    id: 0,
    name: 'H1 2026',
    half: 'H1',
    year: 2026,
    startMonth: '2026-01',
    endMonth: '2026-06',
    baselineMonth: '2025-12',
    baselineLabel: 'Baseline [Dec 2025]',
    targetLabel: 'H1 2026 targets',
    currentPeriod: '2026-01',
    lastCompletePeriod: '2026-01',
    isActive: true,
  },
];

export const ReportingPeriodPicker: FC<ReportingPeriodPickerProps> = ({
  onCycleChange,
  selectedCycleId = null,
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const { cycle: activeCycle } = useReportingCycle();

  const { data: cycles = FALLBACK_CYCLES } = useQuery<ReportingCycle[]>({
    queryKey: ['top40-cycles'],
    queryFn: () => top40Service.fetchCycles(),
    staleTime: 10 * 60 * 1000,
    retry: 1,
  });

  // Close dropdown on outside click
  useEffect(() => {
    if (!isOpen) return undefined;
    const handleOutsideClick = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setIsOpen(false);
      }
    };
    document.addEventListener('mousedown', handleOutsideClick);
    return () => document.removeEventListener('mousedown', handleOutsideClick);
  }, [isOpen]);

  const hasMultipleCycles = cycles.length > 1;

  const displayLabel =
    selectedCycleId != null
      ? (cycles.find(c => c.id === selectedCycleId)?.name ?? activeCycle.name)
      : activeCycle.name;

  const handleSelect = (cycle: ReportingCycle) => {
    setIsOpen(false);
    if (cycle.isActive) {
      onCycleChange?.(null); // back to live view
      return;
    }
    onCycleChange?.(cycle); // load historical snapshot
  };

  // When there's only one cycle (or fallback), render a non-interactive label
  if (!hasMultipleCycles) {
    return (
      <span className="inline-flex items-center gap-1.5 px-3 py-1 bg-blue-50 dark:bg-blue-900/30 border border-blue-200 dark:border-blue-700 rounded-full text-sm font-semibold text-blue-700 dark:text-blue-300 flex-shrink-0">
        <FiCalendar className="h-3.5 w-3.5" />
        {displayLabel}
      </span>
    );
  }

  return (
    <div className="relative flex-shrink-0" ref={dropdownRef}>
      <button
        onClick={() => setIsOpen(o => !o)}
        className="inline-flex items-center gap-1.5 px-3 py-1 bg-blue-50 dark:bg-blue-900/30 border border-blue-200 dark:border-blue-700 rounded-full text-sm font-semibold text-blue-700 dark:text-blue-300 hover:bg-blue-100 dark:hover:bg-blue-900/50 transition-colors"
        title="Switch reporting period"
      >
        <FiCalendar className="h-3.5 w-3.5" />
        <span>{displayLabel}</span>
        <FiChevronDown className={`h-3.5 w-3.5 transition-transform duration-150 ${isOpen ? 'rotate-180' : ''}`} />
      </button>

      {isOpen && (
        <div className="absolute left-0 top-full mt-1.5 w-48 bg-white dark:bg-slate-800 border border-gray-200 dark:border-slate-600 rounded-lg shadow-lg z-50 py-1 overflow-hidden">
          <div className="px-3 py-1.5 border-b border-gray-100 dark:border-slate-700">
            <span className="text-[10px] font-semibold text-gray-400 dark:text-gray-500 uppercase tracking-wider">
              Reporting Period
            </span>
          </div>
          {cycles.map(cycle => {
            const isSelected = selectedCycleId === cycle.id || (selectedCycleId == null && cycle.isActive);
            return (
              <button
                key={cycle.id}
                onClick={() => handleSelect(cycle)}
                className={`w-full flex items-center justify-between gap-2 px-3 py-2 text-sm transition-colors text-left ${
                  isSelected
                    ? 'bg-blue-50 dark:bg-blue-900/30 text-blue-700 dark:text-blue-300'
                    : 'text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-slate-700'
                }`}
              >
                <div className="flex items-center gap-2">
                  {cycle.isActive ? (
                    <span className="w-1.5 h-1.5 rounded-full bg-green-500 flex-shrink-0" title="Active cycle" />
                  ) : (
                    <FiClock className="h-3 w-3 text-gray-400 flex-shrink-0" />
                  )}
                  <span className="font-medium">{cycle.name}</span>
                </div>
                {isSelected && <FiCheck className="h-3.5 w-3.5 flex-shrink-0" />}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
};

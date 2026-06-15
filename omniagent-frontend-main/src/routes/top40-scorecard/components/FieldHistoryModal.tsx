import { FC, useState } from 'react';
import { createPortal } from 'react-dom';
import { FiX, FiClock, FiLoader, FiChevronDown } from 'react-icons/fi';
import { useInitiativeHistory, useMetricHistory, useActualHistory } from '../hooks/useFieldHistory';
import { HistoryEntry } from '@services/top40Service';

interface FieldHistoryModalProps {
  isOpen: boolean;
  onClose: () => void;
  fieldType: 'initiative' | 'metric' | 'actual';
  initiativeId: number;
  metricId?: number;
  period?: string;
  fieldName: string;
  fieldLabel: string;
}

export const FieldHistoryModal: FC<FieldHistoryModalProps> = ({
  isOpen,
  onClose,
  fieldType,
  initiativeId,
  metricId,
  period,
  fieldName,
  fieldLabel,
}) => {
  const [showFullHistory, setShowFullHistory] = useState(false);
  const limit = showFullHistory ? 1000 : 10;

  // Fetch history based on field type
  const initiativeQuery = useInitiativeHistory(initiativeId, fieldName, limit, fieldType === 'initiative' && isOpen);
  const metricQuery = useMetricHistory(
    initiativeId,
    metricId!,
    fieldName,
    limit,
    fieldType === 'metric' && isOpen && metricId != null
  );
  const actualQuery = useActualHistory(
    initiativeId,
    metricId!,
    period,
    limit,
    fieldType === 'actual' && isOpen && metricId != null
  );

  const query = fieldType === 'initiative' ? initiativeQuery : fieldType === 'metric' ? metricQuery : actualQuery;
  const { data, isLoading, error } = query;

  const historyEntries = data?.data || [];
  const total = data?.total || 0;

  if (!isOpen) return null;

  const formatTimestamp = (ts: string) => {
    if (!ts) return 'Unknown';

    // Clean up common backend timestamp issues
    let cleanedTs = ts.trim();

    // Remove trailing Z if there's already a timezone offset like +00:00
    // e.g., "2026-03-27T10:30:00+00:00Z" -> "2026-03-27T10:30:00+00:00"
    cleanedTs = cleanedTs.replace(/([+-]\d{2}:\d{2})Z$/, '$1');

    try {
      const date = new Date(cleanedTs);
      // Check if date is valid
      if (Number.isNaN(date.getTime())) {
        console.warn('Invalid date string from backend:', ts, '(cleaned:', `${cleanedTs  })`);
        console.warn('Expected ISO 8601 format like: 2026-03-27T10:30:00Z or 2026-03-27T10:30:00+08:00');
        return `Invalid Date: ${ts}`;
      }
      const formatted = date.toLocaleString('en-SG', {
        timeZone: 'Asia/Singapore',
        year: 'numeric',
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      });
      return `${formatted} SGT`;
    } catch (err) {
      console.warn('Error parsing date:', ts, err);
      return `Parse Error: ${ts}`;
    }
  };

  const formatValue = (value: string | null) => {
    if (value === null || value === '') return <span className="text-gray-400 italic">null</span>;
    return <span className="font-mono text-sm">{value}</span>;
  };

  return createPortal(
    <div className="fixed inset-0 z-[10000] flex items-center justify-center p-4">
      <div
        className="absolute inset-0 bg-black/50 backdrop-blur-sm"
        onClick={onClose}
      />
      <div className="relative w-full max-w-4xl bg-white dark:bg-slate-800 rounded-xl shadow-2xl overflow-hidden max-h-[90vh] flex flex-col">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200 dark:border-slate-700">
          <div className="flex items-center gap-3">
            <FiClock className="h-5 w-5 text-blue-600 dark:text-blue-400" />
            <h3 className="text-lg font-bold text-gray-900 dark:text-white">
              Change History: {fieldLabel}
            </h3>
          </div>
          <button
            onClick={onClose}
            className="p-1 text-gray-400 hover:text-gray-600 dark:hover:text-gray-200 rounded"
          >
            <FiX className="h-5 w-5" />
          </button>
        </div>

        {/* Content */}
        <div className="flex-1 overflow-y-auto px-6 py-4">
          {isLoading && (
            <div className="flex items-center justify-center py-12">
              <FiLoader className="h-6 w-6 animate-spin text-blue-600 dark:text-blue-400" />
              <span className="ml-3 text-gray-600 dark:text-gray-300">Loading history...</span>
            </div>
          )}

          {error && (
            <div className="bg-red-50 dark:bg-red-900/20 rounded-lg border border-red-200 dark:border-red-700 p-4">
              <p className="text-sm text-red-800 dark:text-red-300">
                Failed to load history: {error instanceof Error ? error.message : 'Unknown error'}
              </p>
            </div>
          )}

          {!isLoading && !error && historyEntries.length === 0 && (
            <div className="text-center py-12">
              <FiClock className="h-12 w-12 text-gray-300 dark:text-gray-600 mx-auto mb-3" />
              <p className="text-gray-600 dark:text-gray-400">No change history available for this field.</p>
            </div>
          )}

          {!isLoading && !error && historyEntries.length > 0 && (
            <>
              <div className="space-y-4">
                {historyEntries.map((entry) => (
                  <div
                    key={entry.historyId}
                    className="bg-gray-50 dark:bg-slate-900/50 rounded-lg border border-gray-200 dark:border-slate-700 p-4"
                  >
                    <div className="flex items-start justify-between mb-3">
                      <div className="flex-1">
                        <div className="text-xs text-gray-500 dark:text-gray-400 mb-1">
                          {formatTimestamp(entry.changedAt)}
                        </div>
                        <div className="text-sm font-medium text-gray-900 dark:text-white">
                          Changed by: <span className="text-blue-600 dark:text-blue-400">{entry.changedBy}</span>
                        </div>
                      </div>
                      <div className="text-xs text-gray-500 dark:text-gray-400 bg-gray-200 dark:bg-slate-800 px-2 py-1 rounded">
                        {entry.source}
                      </div>
                    </div>
                    <div className="grid grid-cols-2 gap-4">
                      <div>
                        <div className="text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Old Value</div>
                        <div className="bg-white dark:bg-slate-800 rounded border border-gray-200 dark:border-slate-600 p-2 min-h-[2.5rem] break-words">
                          {formatValue(entry.oldValue)}
                        </div>
                      </div>
                      <div>
                        <div className="text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">New Value</div>
                        <div className="bg-white dark:bg-slate-800 rounded border border-gray-200 dark:border-slate-600 p-2 min-h-[2.5rem] break-words">
                          {formatValue(entry.newValue)}
                        </div>
                      </div>
                    </div>
                  </div>
                ))}
              </div>

              {/* Show "View Full History" button if more records exist */}
              {!showFullHistory && total > 10 && (
                <div className="mt-6 text-center">
                  <button
                    onClick={() => setShowFullHistory(true)}
                    className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium rounded-lg transition-colors"
                  >
                    <FiChevronDown className="h-4 w-4" />
                    View Full History ({total - 10} more {total - 10 === 1 ? 'change' : 'changes'})
                  </button>
                </div>
              )}

              {showFullHistory && total > 10 && (
                <div className="mt-6 text-center text-sm text-gray-600 dark:text-gray-400">
                  Showing all {total} {total === 1 ? 'change' : 'changes'}
                </div>
              )}
            </>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-end px-6 py-4 border-t border-gray-200 dark:border-slate-700 bg-gray-50 dark:bg-slate-900">
          <button
            onClick={onClose}
            className="px-4 py-2 text-sm font-medium text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-slate-700 rounded-lg transition-colors"
          >
            Close
          </button>
        </div>
      </div>
    </div>,
    document.body
  );
};

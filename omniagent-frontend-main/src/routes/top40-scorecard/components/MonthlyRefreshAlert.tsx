import { FC, useState } from 'react';
import { createPortal } from 'react-dom';
import { FiAlertCircle, FiCamera, FiX, FiLoader, FiCheck } from 'react-icons/fi';
import { message } from '@duxton-web/ui';
import { useMonthlyRefreshStatus, useEmergencyMonthlyRefresh } from '../hooks/useMonthlyRefresh';

export const MonthlyRefreshAlert: FC = () => {
  const { data: status, isLoading } = useMonthlyRefreshStatus();
  const emergencyRefresh = useEmergencyMonthlyRefresh();
  const [showSafeConfirm, setShowSafeConfirm] = useState(false);
  const [showDangerConfirm, setShowDangerConfirm] = useState(false);
  const [confirmText, setConfirmText] = useState('');

  // Don't show if loading or no manual intervention needed
  if (isLoading || !status?.needsManualIntervention) {
    return null;
  }

  const handleSafeRefresh = () => {
    emergencyRefresh.mutate(
      { takeSnapshotFirst: true },
      {
        onSuccess: (data) => {
          message.success(
            `✅ Monthly refresh completed. Snapshot ID: ${data.snapshotId}. Cleared ${data.clearedCount} initiatives.`
          );
          setShowSafeConfirm(false);
        },
        onError: (error) => {
          message.error(`Failed: ${error.message}`);
        },
      }
    );
  };

  const handleDangerRefresh = () => {
    if (confirmText !== 'FORCE CLEAR') return;

    emergencyRefresh.mutate(
      { forceWithoutSnapshot: true },
      {
        onSuccess: (data) => {
          message.warning(`⚠️ Data cleared without snapshot backup. Cleared ${data.clearedCount} initiatives.`);
          setShowDangerConfirm(false);
          setConfirmText('');
        },
        onError: (error) => {
          message.error(`Failed: ${error.message}`);
        },
      }
    );
  };

  return (
    <>
      {/* Alert Banner */}
      <div className="bg-amber-50 dark:bg-amber-900/20 rounded-lg border-2 border-amber-300 dark:border-amber-700 p-4">
        <div className="flex items-start gap-3">
          <FiAlertCircle className="h-6 w-6 text-amber-600 dark:text-amber-400 flex-shrink-0 mt-0.5" />
          <div className="flex-1">
            <h4 className="text-base font-bold text-amber-900 dark:text-amber-200 mb-2">
              ⚠️ Automated Monthly Refresh Blocked
            </h4>
            <p className="text-sm text-amber-800 dark:text-amber-300 mb-3">
              {status.message}
            </p>
            <div className="text-xs text-amber-700 dark:text-amber-400 mb-4 flex items-center gap-3 flex-wrap">
              <span>Current Day: <strong>{status.currentDay}</strong></span>
              <span className="text-amber-500">•</span>
              <span>Refresh Day: <strong>{status.refreshDay}</strong></span>
              <span className="text-amber-500">•</span>
              <span>
                Day-{status.yesterdayDay} Snapshot:{' '}
                <strong className={status.hasAutomatedSnapshot ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'}>
                  {status.hasAutomatedSnapshot ? '✅ Found' : '❌ Missing'}
                </strong>
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button
                onClick={() => setShowSafeConfirm(true)}
                disabled={emergencyRefresh.isPending}
                className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700 disabled:bg-gray-400 disabled:cursor-not-allowed text-white text-sm font-medium rounded-lg transition-colors"
              >
                <FiCamera className="h-4 w-4" />
                {emergencyRefresh.isPending ? 'Processing...' : 'Take Snapshot & Clear Data'}
              </button>
              <button
                onClick={() => setShowDangerConfirm(true)}
                disabled={emergencyRefresh.isPending}
                className="inline-flex items-center gap-2 px-3 py-2 bg-transparent hover:bg-red-50 dark:hover:bg-red-900/20 border-2 border-red-600 dark:border-red-700 text-red-600 dark:text-red-400 text-xs font-medium rounded-lg transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
              >
                Advanced: Force Clear Without Snapshot
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Safe Confirmation Modal */}
      {showSafeConfirm && createPortal(
        <div className="fixed inset-0 z-[10000] flex items-center justify-center p-4">
          <div
            className="absolute inset-0 bg-black/50 backdrop-blur-sm"
            onClick={() => !emergencyRefresh.isPending && setShowSafeConfirm(false)}
          />
          <div className="relative w-full max-w-md bg-white dark:bg-slate-800 rounded-xl shadow-2xl overflow-hidden">
            <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200 dark:border-slate-700">
              <h3 className="text-lg font-bold text-gray-900 dark:text-white">
                Confirm Emergency Monthly Refresh
              </h3>
              <button
                onClick={() => !emergencyRefresh.isPending && setShowSafeConfirm(false)}
                disabled={emergencyRefresh.isPending}
                className="p-1 text-gray-400 hover:text-gray-600 dark:hover:text-gray-200 rounded disabled:opacity-50"
              >
                <FiX className="h-5 w-5" />
              </button>
            </div>
            <div className="p-6">
              <div className="mb-4">
                <p className="text-sm text-gray-700 dark:text-gray-300 mb-3">
                  This will perform the following actions:
                </p>
                <ol className="text-sm text-gray-700 dark:text-gray-300 space-y-2 list-decimal ml-5">
                  <li>Take a manual snapshot (backup of current state)</li>
                  <li>Clear all Impact Health Flags</li>
                  <li>Clear all Impact Summaries</li>
                </ol>
              </div>
              <div className="bg-green-50 dark:bg-green-900/20 rounded-lg border border-green-200 dark:border-green-700 p-3 mb-4">
                <p className="text-xs text-green-800 dark:text-green-300 flex items-start gap-2">
                  <FiCheck className="h-4 w-4 flex-shrink-0 mt-0.5" />
                  <span>This is safe - a backup will be created before clearing any data.</span>
                </p>
              </div>
            </div>
            <div className="flex items-center justify-end gap-3 px-6 py-4 border-t border-gray-200 dark:border-slate-700 bg-gray-50 dark:bg-slate-900">
              <button
                onClick={() => setShowSafeConfirm(false)}
                disabled={emergencyRefresh.isPending}
                className="px-4 py-2 text-sm font-medium text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-slate-700 rounded-lg transition-colors disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                onClick={handleSafeRefresh}
                disabled={emergencyRefresh.isPending}
                className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700 disabled:bg-gray-400 disabled:cursor-not-allowed text-white text-sm font-medium rounded-lg transition-colors"
              >
                {emergencyRefresh.isPending ? (
                  <>
                    <FiLoader className="h-4 w-4 animate-spin" />
                    Processing...
                  </>
                ) : (
                  <>
                    <FiCheck className="h-4 w-4" />
                    Confirm & Proceed
                  </>
                )}
              </button>
            </div>
          </div>
        </div>,
        document.body
      )}

      {/* Danger Confirmation Modal */}
      {showDangerConfirm && createPortal(
        <div className="fixed inset-0 z-[10000] flex items-center justify-center p-4">
          <div
            className="absolute inset-0 bg-black/50 backdrop-blur-sm"
            onClick={() => !emergencyRefresh.isPending && setShowDangerConfirm(false)}
          />
          <div className="relative w-full max-w-md bg-white dark:bg-slate-800 rounded-xl shadow-2xl overflow-hidden">
            <div className="flex items-center justify-between px-6 py-4 border-b border-red-200 dark:border-red-700 bg-red-50 dark:bg-red-900/20">
              <h3 className="text-lg font-bold text-red-900 dark:text-red-200 flex items-center gap-2">
                <FiAlertCircle className="h-5 w-5" />
                DANGER: Force Clear Without Snapshot
              </h3>
              <button
                onClick={() => {
                  if (!emergencyRefresh.isPending) {
                    setShowDangerConfirm(false);
                    setConfirmText('');
                  }
                }}
                disabled={emergencyRefresh.isPending}
                className="p-1 text-red-400 hover:text-red-600 dark:hover:text-red-200 rounded disabled:opacity-50"
              >
                <FiX className="h-5 w-5" />
              </button>
            </div>
            <div className="p-6">
              <div className="bg-red-100 dark:bg-red-900/30 rounded-lg border-2 border-red-300 dark:border-red-700 p-4 mb-4">
                <p className="text-sm text-red-900 dark:text-red-200 font-semibold mb-2">
                  ⚠️ This will clear data WITHOUT creating a backup!
                </p>
                <p className="text-xs text-red-800 dark:text-red-300">
                  Only use this if you're certain a snapshot already exists but wasn't detected by the system.
                  This action cannot be undone without an existing backup.
                </p>
              </div>
              <div className="mb-4">
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                  Type <strong>"FORCE CLEAR"</strong> to confirm:
                </label>
                <input
                  type="text"
                  value={confirmText}
                  onChange={(e) => setConfirmText(e.target.value)}
                  placeholder="FORCE CLEAR"
                  disabled={emergencyRefresh.isPending}
                  className="w-full px-3 py-2 border border-gray-300 dark:border-slate-600 rounded-lg bg-white dark:bg-slate-900 text-gray-900 dark:text-white text-sm focus:outline-none focus:ring-2 focus:ring-red-500 disabled:opacity-50"
                />
                {confirmText !== '' && confirmText !== 'FORCE CLEAR' && (
                  <p className="text-xs text-red-600 dark:text-red-400 mt-1">
                    Text must match exactly: "FORCE CLEAR"
                  </p>
                )}
              </div>
            </div>
            <div className="flex items-center justify-end gap-3 px-6 py-4 border-t border-gray-200 dark:border-slate-700 bg-gray-50 dark:bg-slate-900">
              <button
                onClick={() => {
                  setShowDangerConfirm(false);
                  setConfirmText('');
                }}
                disabled={emergencyRefresh.isPending}
                className="px-4 py-2 text-sm font-medium text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-slate-700 rounded-lg transition-colors disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                onClick={handleDangerRefresh}
                disabled={confirmText !== 'FORCE CLEAR' || emergencyRefresh.isPending}
                className="inline-flex items-center gap-2 px-4 py-2 bg-red-600 hover:bg-red-700 disabled:bg-gray-400 disabled:cursor-not-allowed text-white text-sm font-medium rounded-lg transition-colors"
              >
                {emergencyRefresh.isPending ? (
                  <>
                    <FiLoader className="h-4 w-4 animate-spin" />
                    Processing...
                  </>
                ) : (
                  <>
                    <FiAlertCircle className="h-4 w-4" />
                    Force Clear
                  </>
                )}
              </button>
            </div>
          </div>
        </div>,
        document.body
      )}
    </>
  );
};

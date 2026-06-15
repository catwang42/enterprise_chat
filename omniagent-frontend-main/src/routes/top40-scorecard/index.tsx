import { FC, useState, useMemo, useEffect, useRef } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useTheme } from '@context/ThemeContext';
import { SummaryCards } from './components/SummaryCards';
import { MetricsTable } from './components/MetricsTable';
import { Top40Digest } from './components/Top40Digest';
import { MonthlyResetBanner } from './components/MonthlyResetBanner';
import { ReportingPeriodPicker } from './components/ReportingPeriodPicker';
import { AdminModal } from './components/AdminModal';
import type { Metric } from './components/MetricsTable';
import { useTop40Data } from '@hooks/useTop40Data';
import { useSnapshotData } from '@hooks/useSnapshotData';
import { useTilePermissions } from '@hooks/useTilePermissions';
import { useReportingCycle } from '@hooks/useReportingCycle';
import { FiX, FiEye, FiEyeOff, FiRefreshCw, FiBarChart2, FiList, FiSettings, FiClock, FiChevronDown } from 'react-icons/fi';
import { useNavigate } from 'react-router-dom';
import { message } from '@duxton-web/ui';
import { top40Service, SnapshotSummary, normalizeTimestamp } from '@services/top40Service';
import AskReKnewBot from './components/AskReKnewBot';

export const TOP40_SCORECARD_PATH = '/topx-impact-scorecard';

function formatSnapshotDate(dateStr: string, opts: { includeTime?: boolean } = {}): string {
  const normalized = normalizeTimestamp(dateStr);
  const isDateOnly = /^\d{4}-\d{2}-\d{2}$/.test(normalized);

  if (isDateOnly) {
    const [year, month, day] = normalized.split('-').map(Number);
    const date = new Date(year, month - 1, day, 0, 0, 0);
    if (Number.isNaN(date.getTime())) return dateStr;
    if (!opts.includeTime) return date.toLocaleDateString('en-SG', { day: '2-digit', month: 'short' });
    return `${date.toLocaleString('en-SG', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false })  } SGT`;
  }

  const date = new Date(normalized);
  if (Number.isNaN(date.getTime())) return dateStr;
  if (!opts.includeTime) return date.toLocaleDateString('en-SG', { timeZone: 'Asia/Singapore', day: '2-digit', month: 'short' });
  return `${date.toLocaleString('en-SG', { timeZone: 'Asia/Singapore', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false })  } SGT`;
}

const Top40ScoreCard: FC = () => {
  const { theme } = useTheme();
  const isDark = theme === 'dark';
  const navigate = useNavigate();
  const { initiatives, isLoading, error, updateInitiative, midasStatus, midasError, lastUpdated: apiLastUpdated, triggerManualRefresh, isRefreshing, refetch } = useTop40Data();
  const { cycle } = useReportingCycle();
  const { canEditTile, isAdmin, permissions } = useTilePermissions();

  // Check if user can edit (superadmin OR admin LDAP group)
  const canEdit = isAdmin || canEditTile('top40_scorecard');

  // Check if user is an initiative owner (can edit Impact Health Flag, Impact Summary, Midas URL)
  const isInitiativeOwner = permissions?.groups?.includes('ti-plf-analytics-portal-topx-impact-score-card-initiative-owners') || false;

  // Owners can edit initiative-level fields, but not admin functions
  const canEditInitiativeFields = canEdit || isInitiativeOwner;

  // New permissions for multiple Midas URLs feature
  const isTopxAdmin = permissions?.groups?.includes('ti-plf-analytics-portal-topx-impact-score-card-admin') || isAdmin;
  const canManageMultipleMidas = isAdmin || isTopxAdmin; // Only Admins can enable/disable multiple URLs for an initiative

  // For editing URLs when multiple are enabled: Admins + Initiative Owners
  const canEditMidasUrls = (metric?: { allowMultipleMidasUrls?: boolean }) => {
    if (!metric?.allowMultipleMidasUrls) {
      // Single URL mode: only Admins
      return canEdit;
    }
    // Multiple URLs enabled: both Admins AND Initiative Owners
    return canEdit || isInitiativeOwner;
  };

  const [initiativeFilter, setInitiativeFilter] = useState('');
  const [tfLeadFilter, setTfLeadFilter] = useState('');
  const [successMetricFilter, setSuccessMetricFilter] = useState('');
  const [initiativePhaseFilter, setInitiativePhaseFilter] = useState('');
  const [impactHealthFilter, setImpactHealthFilter] = useState<string>('all');
  const [midasUrlFilter, setMidasUrlFilter] = useState<'all' | 'has_midas' | 'no_midas'>('all');
  const [sortConfig, setSortConfig] = useState<{ key: keyof Metric; direction: 'asc' | 'desc' } | null>(null);
  const [showBanner, setShowBanner] = useState(false);
  const [showHiddenColumns, setShowHiddenColumns] = useState(false);
  const [editMode, setEditMode] = useState(false);
  const [activeView, setActiveView] = useState<'summary' | 'detailed'>('summary');
  const [isAdminModalOpen, setIsAdminModalOpen] = useState(false);

  // Historical view — null means live/active cycle
  const [selectedCycleId, setSelectedCycleId] = useState<number | null>(null);
  const [selectedSnapshotId, setSelectedSnapshotId] = useState<number | null>(null);
  const [snapshotPickerOpen, setSnapshotPickerOpen] = useState(false);
  const [historyMenuOpen, setHistoryMenuOpen] = useState(false);
  const historyMenuRef = useRef<HTMLDivElement>(null);
  const isHistoricalView = selectedCycleId != null;

  // Handle ?snapshot=<id> URL parameter from Slack links
  useEffect(() => {
    const searchParams = new URLSearchParams(window.location.search);
    const snapshotParam = searchParams.get('snapshot');

    if (snapshotParam) {
      const snapshotId = parseInt(snapshotParam, 10);
      if (!Number.isNaN(snapshotId)) {
        // Fetch all cycles to find which cycle this snapshot belongs to
        top40Service.fetchCycles().then(cycles => {
          // For each cycle, fetch its snapshots
          const promises = cycles.map(c =>
            top40Service.fetchSnapshots(c.id).catch(() => [])
          );

          Promise.all(promises).then(allSnapshots => {
            // Find the snapshot and its cycle
            for (let i = 0; i < cycles.length; i += 1) {
              const cycleSnapshots = allSnapshots[i];
              const foundSnapshot = cycleSnapshots.find(s => s.id === snapshotId);

              if (foundSnapshot) {
                // Found it! Set the correct cycle and snapshot
                setSelectedCycleId(foundSnapshot.reportingCycleId);
                setSelectedSnapshotId(snapshotId);

                // Clear URL parameter after setting state
                const newUrl = window.location.pathname;
                window.history.replaceState({}, '', newUrl);
                return;
              }
            }

            // Snapshot not found in any cycle
            message.error('Snapshot not found');
            const newUrl = window.location.pathname;
            window.history.replaceState({}, '', newUrl);
          });
        }).catch(err => {
          console.error('Failed to load snapshot from URL:', err);
          message.error('Failed to load snapshot');
          const newUrl = window.location.pathname;
          window.history.replaceState({}, '', newUrl);
        });
      }
    }
  }, []); // Only run once on mount

  // Track page visit — fire-and-forget, errors silently swallowed
  useEffect(() => {
    top40Service.recordPageVisit().catch(() => {});
  }, []);

  const { initiatives: snapshotInitiatives, isLoading: isSnapshotLoading, snapshots, activeSnapshot } =
    useSnapshotData(selectedCycleId, selectedSnapshotId);

  // Always fetch snapshot list for the active cycle — powers the History button
  // regardless of whether the user is in historical mode or not.
  const { data: activeCycleSnapshots = [] } = useQuery({
    queryKey: ['top40-snapshots', cycle.id],
    queryFn: () => top40Service.fetchSnapshots(cycle.id),
    enabled: cycle.id > 0,
    staleTime: 5 * 60 * 1000,
    retry: 1,
  });

  // Close history menu on outside click
  useEffect(() => {
    if (!historyMenuOpen) return undefined;
    const handle = (e: MouseEvent) => {
      if (historyMenuRef.current && !historyMenuRef.current.contains(e.target as Node)) {
        setHistoryMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handle);
    return () => document.removeEventListener('mousedown', handle);
  }, [historyMenuOpen]);


  // Use snapshot data when viewing a past cycle, live data otherwise
  const displayInitiatives = isHistoricalView ? (snapshotInitiatives ?? []) : initiatives;

  // Show banner when Midas status changes
  useEffect(() => {
    if (midasStatus === 'success' || midasStatus === 'error') {
      setShowBanner(true);
      // Auto-hide after 5 seconds
      const timer = setTimeout(() => setShowBanner(false), 5000);
      return () => clearTimeout(timer);
    }
    return undefined;
  }, [midasStatus]);

  // Format timestamp in Singapore Time (SGT)
  const formatSGT = (date: Date | null): string => {
    if (!date) return 'Never';
    return `${date.toLocaleString('en-SG', {
      timeZone: 'Asia/Singapore',
      year: 'numeric',
      month: 'short',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false,
    })  } SGT`;
  };

  // Parses raw user input from the actuals edit field into an API payload.
  // Blank → { actualValue: null } (clears).
  // Numeric → { actualValue: number } (backend formats it).
  // Multi-dim text ("Android: 20.9%\niOS: 17.6%") → { actualFormatted, dimensionActuals } (structured for MoM).
  // Free text (NA, TBD, -, etc.) → { actualFormatted: string } (stored verbatim).
  const parseActualInput = (raw: string): { actualValue: number | null } | { actualFormatted: string; dimensionActuals?: { label: string; raw_value: number; formatted: string }[] } => {
    const trimmed = raw.trim();
    if (trimmed === '') return { actualValue: null };
    // Strip only numeric-formatting characters (%, $, commas) — preserve spaces and text
    // so that mixed values like "0.39 % uplift" are not silently coerced to a float
    const stripped = trimmed.replace(/[%$,]/g, '').trim();
    // Only treat as numeric if the result is a pure number (no letters, no extra words)
    if (/^-?\d+(\.\d+)?$/.test(stripped)) return { actualValue: parseFloat(stripped) };
    // Try to parse as multi-dimension text: each line must match "Label: value[%]"
    // e.g. "Android: 20.9%\niOS: 17.6%" or "ADR: 29.6%\niOS: 15.2%"
    const lines = trimmed.split(/[\n,]/).map(l => l.trim()).filter(Boolean);
    if (lines.length > 1) {
      const dimEntries: { label: string; raw_value: number; formatted: string }[] = [];
      const allMatch = lines.every(line => {
        const m = line.match(/^(.+?):\s*(-?\d+(?:\.\d+)?)\s*(%?)$/);
        if (!m) return false;
        const [, label, numStr, pct] = m;
        dimEntries.push({ label: label.trim(), raw_value: parseFloat(numStr), formatted: pct ? `${numStr}%` : numStr });
        return true;
      });
      if (allMatch && dimEntries.length > 0) {
        return { actualFormatted: trimmed, dimensionActuals: dimEntries };
      }
    }
    return { actualFormatted: trimmed };
  };

  // Handler to update a metric
  const handleUpdateMetric = (id: number, field: 'impactHealthFlag' | 'impactSummary', value: string) => {
    updateInitiative({
      id,
      updates: {
        [field === 'impactHealthFlag' ? 'impactHealthFlag' : 'impactSummary']: value,
      },
    });
  };

  // Handler to update success metric fields
  const handleUpdateSuccessMetric = async (initiativeId: number, metricName: string, field: 'baseline' | 'target' | 'midasMetricUrl' | 'name' | 'expectedJan26' | 'expectedValue' | 'actualValue', value: string, metricId?: number) => {
    try {
      if (field === 'actualValue') {
        if (!metricId) { message.error('Metric ID missing — cannot update actual value'); return; }
        const payload = parseActualInput(value);
        await top40Service.updateActualValue(initiativeId, metricId, payload, cycle.lastCompletePeriod);
        const isCleared = 'actualValue' in payload && payload.actualValue === null;
        const isFormatted = 'actualFormatted' in payload;
        message.success(isCleared ? 'Actual cleared' : isFormatted ? `Saved as "${(payload as { actualFormatted: string }).actualFormatted}"` : 'Actual updated');
        refetch();
        return;
      }
      if (field === 'expectedValue') {
        // Period-aware update — send a numeric expectedValue (or null to clear).
        // Strip display symbols (%, $, commas, spaces) so the user can type e.g. "2.50" or "2.50%".
        const cleaned = value.trim().replace(/[%$,\s]/g, '');
        const parsed: number | null = cleaned === '' ? null : parseFloat(cleaned);
        if (cleaned !== '' && (parsed === null || !Number.isFinite(parsed))) {
          message.error('Invalid number — please enter a numeric value like 2.50');
          return;
        }
        try {
          await top40Service.updateSuccessMetric(
            initiativeId,
            metricName,
            { expectedValue: parsed, period: cycle.lastCompletePeriod },
            metricId,
          );
          message.success(parsed === null ? 'Expected value cleared' : 'Expected value updated');
          refetch();
        } catch (err) {
          // Specific guidance when the backend rejects null (null not yet Optional in Pydantic model)
          if (parsed === null) {
            message.error(
              'Backend does not yet support clearing this value. ' +
              'Ask the backend team to make expectedValue Optional[float] in the Pydantic schema. ' +
              'For now, enter 0 to set a zero value.'
            );
          } else {
            const msg = err instanceof Error ? err.message : 'Failed to update expected value';
            message.error(msg);
          }
        }
        return;
      }
        // Legacy fields (baseline, target, midasMetricUrl, name)
        const apiFieldMap: Record<string, string> = {
          baseline: 'baseline',
          target: 'target',
          midasMetricUrl: 'midasMetricUrl',
          name: 'name',
          expectedJan26: 'expectedJan26',
        };
        await top40Service.updateSuccessMetric(initiativeId, metricName, { [apiFieldMap[field]]: value }, metricId);
        message.success(`${field.charAt(0).toUpperCase() + field.slice(1)} updated successfully`);

      refetch();
    } catch (error) {
      console.error('Failed to update success metric:', error);
      message.error(error instanceof Error ? error.message : 'Failed to update metric');
    }
  };

  // Handler to update a metric's unit type (admin only)
  const handleUpdateUnitType = async (
    initiativeId: number,
    metricName: string,
    unitType: 'number' | 'percentage' | 'currency' | 'duration' | 'text',
    metricId?: number,
  ) => {
    try {
      await top40Service.updateSuccessMetric(initiativeId, metricName, { unitType }, metricId);
      message.success('Unit type updated — values will reformat on next Midas sync');
      refetch();
    } catch (err) {
      message.error(err instanceof Error ? err.message : 'Failed to update unit type');
    }
  };

  // Handler to update initiative-level fields
  const handleUpdateInitiative = async (id: number, field: 'initiative' | 'tfLead' | 'spillover' | 'initiativePhase' | 'pm' | 'pa' | 'impactTrackingState', value: string) => {
    try {
      // Map camelCase field names to snake_case for API
      const apiFieldMap: Record<string, string> = {
        initiative: 'initiative',
        tfLead: 'tfLead',
        spillover: 'spillover',
        initiativePhase: 'initiativePhase',
        pm: 'pm',
        pa: 'pa',
        impactTrackingState: 'impactTrackingState',
      };
      await top40Service.updateInitiative(id, { [apiFieldMap[field]]: value });
      message.success(`${field.charAt(0).toUpperCase() + field.slice(1)} updated successfully`);
      // Refetch to get updated data
      refetch();
    } catch (error) {
      console.error('Failed to update initiative:', error);
      message.error(error instanceof Error ? error.message : 'Failed to update');
    }
  };

  // Handler for sorting
  const handleSort = (key: keyof Metric) => {
    let direction: 'asc' | 'desc' = 'asc';
    if (sortConfig && sortConfig.key === key && sortConfig.direction === 'asc') {
      direction = 'desc';
    }
    setSortConfig({ key, direction });
  };

  // Handler for summary card clicks (quick filter)
  const handleCardFilterClick = (status: string) => {
    // Toggle filter: if clicking the same status, clear it
    if (impactHealthFilter === status) {
      setImpactHealthFilter('all');
    } else {
      setImpactHealthFilter(status);
    }
  };

  // Filter and sort metrics - with safety checks
  const filteredMetrics = useMemo(() => {
    // Safety check: ensure displayInitiatives is a valid array
    if (!displayInitiatives || !Array.isArray(displayInitiatives) || displayInitiatives.length === 0) {
      return [];
    }

    let filtered = displayInitiatives.filter((metric) => {
      // Safety check: ensure metric has required properties
      if (!metric || typeof metric !== 'object') {
        return false;
      }

      const matchesInitiative = initiativeFilter === '' ||
        (metric.initiative && metric.initiative.toLowerCase().includes(initiativeFilter.toLowerCase()));

      const matchesTfLead = tfLeadFilter === '' ||
        (metric.tfLead && metric.tfLead.toLowerCase().includes(tfLeadFilter.toLowerCase()));

      const matchesSuccessMetric = successMetricFilter === '' ||
        (Array.isArray(metric.successMetrics) && metric.successMetrics.some(sm =>
          sm && sm.name && sm.name.toLowerCase().includes(successMetricFilter.toLowerCase())
        ));

      const matchesInitiativePhase = initiativePhaseFilter === '' ||
        metric.initiativePhase === initiativePhaseFilter;

      const matchesImpactHealth = impactHealthFilter === 'all' ||
        metric.impactHealthFlag === impactHealthFilter ||
        (impactHealthFilter === 'On Track' && metric.impactHealthFlag === 'Achieved');

      const matchesMidasUrl = midasUrlFilter === 'all' ||
        (midasUrlFilter === 'has_midas'
          ? (metric.successMetrics ?? []).some(sm => sm.midasMetricUrl?.startsWith('https://'))
          : (metric.successMetrics ?? []).every(sm => !sm.midasMetricUrl?.startsWith('https://')));

      return matchesInitiative && matchesTfLead && matchesSuccessMetric && matchesInitiativePhase && matchesImpactHealth && matchesMidasUrl;
    });

    // Apply sorting
    if (sortConfig) {
      filtered = [...filtered].sort((a, b) => {
        const aValue = a[sortConfig.key];
        const bValue = b[sortConfig.key];

        // Handle null/undefined — sort last
        if ((aValue == null) && (bValue == null)) return 0;
        if (aValue == null) return 1;
        if (bValue == null) return -1;
        if (aValue === bValue) return 0;

        const comparison = (aValue as string | number) < (bValue as string | number) ? -1 : 1;
        return sortConfig.direction === 'asc' ? comparison : -comparison;
      });
    } else {
      // Default sorting by impact health priority: Achieved > On Track > At Risk > Impact WIP > Not Launched
      const healthPriority: Record<string, number> = {
        'Achieved': 1,
        'On Track': 2,
        'At Risk': 3,
        'Impact WIP': 4,
        'Not Launched': 5,
      };
      filtered = [...filtered].sort((a, b) => {
        // null (monthly reset — not yet filled) sorts to the top as highest priority to fill
        const aPriority = a.impactHealthFlag == null ? 0 : (healthPriority[a.impactHealthFlag] || 99);
        const bPriority = b.impactHealthFlag == null ? 0 : (healthPriority[b.impactHealthFlag] || 99);
        return aPriority - bPriority;
      });
    }

    return filtered;
  }, [initiativeFilter, tfLeadFilter, successMetricFilter, initiativePhaseFilter, impactHealthFilter, midasUrlFilter, displayInitiatives, sortConfig]);

  // Build page context for AI bot
  const botPageContext = useMemo(() => ({
    currentCycle: cycle.currentPeriod,
    cycleName: cycle.name,
    initiatives: filteredMetrics,
    filters: {
      initiative: initiativeFilter,
      tfLead: tfLeadFilter,
      impactHealth: impactHealthFilter,
    },
    viewMode: activeView,
    isHistorical: isHistoricalView,
  }), [cycle, filteredMetrics, initiativeFilter, tfLeadFilter, impactHealthFilter, activeView, isHistoricalView]);

  // Calculate summary counts from ALL metrics (not filtered).
  // null impactHealthFlag = monthly reset ("To be updated") — counted separately, not under any status card.
  const summary = {
    achieved: Array.isArray(displayInitiatives) ? displayInitiatives.filter((m) => m && m.impactHealthFlag === 'Achieved').length : 0,
    onTrack: Array.isArray(displayInitiatives) ? displayInitiatives.filter((m) => m && (m.impactHealthFlag === 'On Track' || m.impactHealthFlag === 'Achieved')).length : 0,
    atRisk: Array.isArray(displayInitiatives) ? displayInitiatives.filter((m) => m && m.impactHealthFlag === 'At Risk').length : 0,
    impactWIP: Array.isArray(displayInitiatives) ? displayInitiatives.filter((m) => m && m.impactHealthFlag === 'Impact WIP').length : 0,
    notLaunched: Array.isArray(displayInitiatives) ? displayInitiatives.filter((m) => m && m.impactHealthFlag === 'Not Launched').length : 0,
  };

  // Reset all filters
  const resetFilters = () => {
    setInitiativeFilter('');
    setTfLeadFilter('');
    setSuccessMetricFilter('');
    setInitiativePhaseFilter('');
    setImpactHealthFilter('all');
    setMidasUrlFilter('all');
    setSortConfig(null);
  };

  // Always render the UI - no loading screens
  return (
    <>
      <div
        className="w-full bg-gray-50 dark:bg-slate-900 px-6 overflow-y-auto"
        style={{ height: 'calc(100vh - 4rem - var(--message-banner-height, 0px))', overflowX: 'hidden' }}
      >
        <div
          className="max-w-[1800px] w-full mx-auto pt-6 pb-6 flex flex-col"
          style={{ minWidth: 0, minHeight: '100%', overflowX: 'clip' }}
        >
        {/* Monthly Reset Banner — shown 2nd–14th of month after backend resets flags */}
        <MonthlyResetBanner />

        {/* Historical View Banner — shown when a past cycle is selected */}
        {isHistoricalView && (
          <div className="mb-4 bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-700 rounded-lg p-3 flex items-center justify-between gap-3">
            <div className="flex items-center gap-3 min-w-0">
              <FiClock className="h-4 w-4 text-amber-600 dark:text-amber-400 flex-shrink-0" />
              <div className="min-w-0">
                <span className="text-sm font-semibold text-amber-800 dark:text-amber-200">
                  Historical view — read-only
                </span>
                {isSnapshotLoading && (
                  <span className="text-xs text-amber-700 dark:text-amber-300 ml-2">Loading snapshot…</span>
                )}
                {!isSnapshotLoading && snapshots.length === 0 && (
                  <span className="text-xs text-amber-600 dark:text-amber-400 ml-2">
                    No snapshots available for this cycle yet.
                  </span>
                )}
              </div>
            </div>

            <div className="flex items-center gap-3 flex-shrink-0">
              {/* Snapshot picker — shown when multiple snapshots exist */}
              {snapshots.length > 0 && (
                <div className="relative">
                  <button
                    onClick={() => setSnapshotPickerOpen(o => !o)}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1 bg-amber-100 dark:bg-amber-800/40 border border-amber-300 dark:border-amber-600 rounded-md text-xs font-medium text-amber-800 dark:text-amber-200 hover:bg-amber-200 dark:hover:bg-amber-800/60 transition-colors"
                  >
                    <FiClock className="h-3 w-3" />
                    {activeSnapshot
                      ? (() => {
                          const labelMap: Record<string, string> = {
                            biweekly_2nd: '2nd (biweekly)',
                            biweekly_16th: '16th (biweekly)',
                            monthly_28th: '28th (monthly)',
                            manual: 'Manual',
                          };
                          const dateStr = formatSnapshotDate(activeSnapshot.createdAt);
                          return `${labelMap[activeSnapshot.snapshotType] ?? activeSnapshot.snapshotType} · ${dateStr}`;
                        })()
                      : 'Select snapshot'}
                    <FiChevronDown className={`h-3 w-3 transition-transform duration-150 ${snapshotPickerOpen ? 'rotate-180' : ''}`} />
                  </button>
                  {snapshotPickerOpen && (
                    <div className="absolute right-0 top-full mt-1 w-56 bg-white dark:bg-slate-800 border border-gray-200 dark:border-slate-600 rounded-lg shadow-lg z-50 py-1 overflow-hidden">
                      <div className="px-3 py-1.5 border-b border-gray-100 dark:border-slate-700">
                        <span className="text-[10px] font-semibold text-gray-400 dark:text-gray-500 uppercase tracking-wider">
                          Available Snapshots
                        </span>
                      </div>
                      {snapshots.map(snap => {
                        const isActive = snap.id === (activeSnapshot?.id ?? snapshots[0]?.id);
                        const labelMap: Record<string, string> = {
                          biweekly_2nd: '2nd (biweekly)',
                          biweekly_16th: '16th (biweekly)',
                          monthly_28th: '28th (monthly)',
                          manual: 'Manual',
                        };
                        const dateStr = formatSnapshotDate(snap.createdAt);
                        return (
                          <button
                            key={snap.id}
                            onClick={() => { setSelectedSnapshotId(snap.id); setSnapshotPickerOpen(false); }}
                            className={`w-full flex items-center justify-between gap-2 px-3 py-2 text-xs transition-colors text-left ${
                              isActive
                                ? 'bg-amber-50 dark:bg-amber-900/30 text-amber-800 dark:text-amber-200 font-medium'
                                : 'text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-slate-700'
                            }`}
                          >
                            <div>
                              <div className="font-medium">{labelMap[snap.snapshotType] ?? snap.snapshotType}</div>
                              <div className="text-gray-500 dark:text-gray-400">{dateStr}</div>
                            </div>
                            {isActive && <span className="text-amber-600">✓</span>}
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
              )}

              <button
                onClick={() => { setSelectedCycleId(null); setSelectedSnapshotId(null); }}
                className="text-xs font-medium text-amber-700 dark:text-amber-300 hover:text-amber-900 dark:hover:text-amber-100 underline transition-colors"
              >
                Return to live view
              </button>
            </div>
          </div>
        )}

        {/* Midas Status Banner */}
        {showBanner && midasStatus === 'success' && (
          <div className="mb-4 bg-green-50 dark:bg-green-900/20 border border-green-200 dark:border-green-800 rounded-lg p-4 flex items-center justify-between">
            <div className="flex items-center gap-3">
              <svg className="h-5 w-5 text-green-600 dark:text-green-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
              <span className="text-sm font-medium text-green-800 dark:text-green-200">
                Metrics refreshed with live Midas data
              </span>
            </div>
            <button onClick={() => setShowBanner(false)} className="text-green-600 dark:text-green-400 hover:text-green-800">
              <FiX className="h-4 w-4" />
            </button>
          </div>
        )}

        {showBanner && midasStatus === 'error' && (
          <div className="mb-4 bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 rounded-lg p-4 flex items-center justify-between">
            <div className="flex items-center gap-3">
              <svg className="h-5 w-5 text-amber-600 dark:text-amber-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
              </svg>
              <div className="flex-1">
                <div className="text-sm font-medium text-amber-800 dark:text-amber-200">
                  Midas refresh failed
                </div>
                {midasError && (
                  <div className="text-xs text-amber-700 dark:text-amber-300 mt-1">
                    {midasError}
                  </div>
                )}
              </div>
            </div>
            <button onClick={() => setShowBanner(false)} className="text-amber-600 dark:text-amber-400 hover:text-amber-800">
              <FiX className="h-4 w-4" />
            </button>
          </div>
        )}

        {/* Header */}
        <div className="mb-6">
          <div className="flex items-center justify-between mb-2">
            <div className="flex items-center gap-3">
              {/* Reporting Period Picker — extreme left, first element */}
              <ReportingPeriodPicker
                selectedCycleId={selectedCycleId}
                onCycleChange={c => { setSelectedCycleId(c?.id ?? null); setSelectedSnapshotId(null); }}
              />
              <div>
                <div className="flex items-center gap-2">
                  <img src="/images/topX_icon.png" alt="TopX" style={{ height: '3rem', width: '3rem', objectFit: 'contain', flexShrink: 0 }} />
                  <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Metric Impact Score Card</h1>
                </div>
                <p className="text-sm text-gray-600 dark:text-gray-400 mt-0.5">Dashboard overview of all TopX initiatives and their impact health status</p>
              </div>
            </div>
            {/* View toggle tabs + Admin gear — right side */}
            <div className="flex items-center gap-2 flex-shrink-0">
            {/* Slack channel link for TopX Impact support */}
            <a
              href="https://example.enterprise.slack.com/archives/C0AL71DJH4K"
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-gray-500 dark:text-gray-400 hover:text-purple-600 dark:hover:text-purple-400 hover:bg-purple-50 dark:hover:bg-purple-900/20 rounded-lg transition-colors border border-gray-200 dark:border-slate-600"
              title="Ask TopX Impact Support on Slack"
            >
              <img src="/images/slack-icon.svg" alt="Slack" className="w-3.5 h-3.5" />
              <span>#ask-topx-impact</span>
            </a>
            {canEdit && (
              <button
                onClick={() => setIsAdminModalOpen(true)}
                className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-gray-500 dark:text-gray-400 hover:text-blue-600 dark:hover:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-900/20 rounded-lg transition-colors border border-gray-200 dark:border-slate-600"
                title="Open Admin Settings"
              >
                <FiSettings className="h-3.5 w-3.5" />
                <span>Admin</span>
              </button>
            )}
            <div
              className="flex items-center gap-1 p-1 rounded-lg flex-shrink-0 relative"
              style={{ background: isDark ? '#334155' : '#f3f4f6' }}
            >
              <button
                onClick={() => setActiveView('summary')}
                className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium rounded-md transition-all"
                style={{
                  background: activeView === 'summary' ? (isDark ? '#475569' : '#ffffff') : 'transparent',
                  color: activeView === 'summary' ? (isDark ? '#f1f5f9' : '#111827') : (isDark ? '#94a3b8' : '#6b7280'),
                  boxShadow: activeView === 'summary' ? '0 1px 3px rgba(0,0,0,0.15)' : 'none',
                }}
              >
                <FiBarChart2 className="h-3.5 w-3.5" />
                <span>Summary</span>
              </button>
              <button
                onClick={() => setActiveView('detailed')}
                className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium rounded-md transition-all"
                style={{
                  background: activeView === 'detailed' ? (isDark ? '#475569' : '#ffffff') : 'transparent',
                  color: activeView === 'detailed' ? (isDark ? '#f1f5f9' : '#111827') : (isDark ? '#94a3b8' : '#6b7280'),
                  boxShadow: activeView === 'detailed' ? '0 1px 3px rgba(0,0,0,0.15)' : 'none',
                }}
              >
                <FiList className="h-3.5 w-3.5" />
                <span>Detailed</span>
              </button>
              {/* History button — always visible when snapshots exist for the current cycle */}
              {activeCycleSnapshots.length > 0 && (
                <div className="relative" ref={historyMenuRef}>
                  <button
                    onClick={() => setHistoryMenuOpen(o => !o)}
                    className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium rounded-md transition-all"
                    style={{
                      background: isHistoricalView && selectedCycleId === cycle.id ? (isDark ? '#475569' : '#ffffff') : 'transparent',
                      color: isHistoricalView && selectedCycleId === cycle.id ? (isDark ? '#fbbf24' : '#d97706') : (isDark ? '#94a3b8' : '#6b7280'),
                      boxShadow: isHistoricalView && selectedCycleId === cycle.id ? '0 1px 3px rgba(0,0,0,0.15)' : 'none',
                    }}
                    title="View past snapshots of this cycle"
                  >
                    <FiClock className="h-3.5 w-3.5" />
                    <span>History</span>
                    <span className="inline-flex items-center justify-center w-4 h-4 rounded-full text-[9px] font-bold"
                      style={{
                        background: isDark ? '#4c1d95' : '#ede9fe',
                        color: isDark ? '#c4b5fd' : '#7c3aed'
                      }}
                    >
                      {activeCycleSnapshots.length}
                    </span>
                  </button>
                  {historyMenuOpen && (
                    <div className="absolute right-0 top-full mt-1.5 w-64 bg-white dark:bg-slate-800 border border-gray-200 dark:border-slate-600 rounded-lg shadow-lg z-50 py-1 overflow-hidden">
                      <div className="px-3 py-1.5 border-b border-gray-100 dark:border-slate-700 flex items-center justify-between">
                        <div>
                          <span className="text-[10px] font-semibold text-gray-400 dark:text-gray-500 uppercase tracking-wider">
                            {cycle.name} Snapshots
                          </span>
                          <span className="block text-[9px] text-gray-400 dark:text-gray-500 mt-0.5">Dates shown in SGT (UTC+8)</span>
                        </div>
                        {isHistoricalView && selectedCycleId === cycle.id && (
                          <button
                            onClick={() => { setSelectedCycleId(null); setSelectedSnapshotId(null); setHistoryMenuOpen(false); }}
                            className="text-[10px] text-blue-600 dark:text-blue-400 hover:underline"
                          >
                            Back to live
                          </button>
                        )}
                      </div>
                      {(() => {
                        const SNAP_LABEL: Record<string, string> = {
                          biweekly_2nd:  '2nd (biweekly)',
                          biweekly_16th: '16th (biweekly)',
                          monthly_28th:  '28th (monthly)',
                          manual:        'Manual',
                        };
                        // Group snapshots by month (SGT) using createdAt
                        const byMonth: Record<string, SnapshotSummary[]> = {};
                        activeCycleSnapshots.forEach(s => {
                          const normalized = normalizeTimestamp(s.createdAt);
                          const d = new Date(normalized);
                          const month = Number.isNaN(d.getTime())
                            ? 'unknown'
                            : d.toLocaleDateString('en-SG', { year: 'numeric', month: '2-digit', timeZone: 'Asia/Singapore' }).split('/').reverse().join('-').slice(0, 7);
                          (byMonth[month] ??= []).push(s);
                        });
                        const sortedMonths = Object.keys(byMonth).sort().reverse();
                        return sortedMonths.map(month => {
                          const d = new Date(`${month}-01`);
                          const monthLabel = Number.isNaN(d.getTime())
                            ? month
                            : d.toLocaleDateString('en-SG', { month: 'long', year: 'numeric', timeZone: 'Asia/Singapore' });
                          return (
                            <div key={month}>
                              <div className="px-3 py-1 bg-gray-50 dark:bg-slate-700/50 text-[9px] font-semibold text-gray-400 dark:text-gray-500 uppercase tracking-wider">
                                {monthLabel}
                              </div>
                              {byMonth[month].map(snap => {
                                const isActive = isHistoricalView && selectedCycleId === cycle.id && snap.id === (activeSnapshot?.id ?? activeCycleSnapshots[0]?.id);
                                const timeStr = formatSnapshotDate(snap.createdAt);
                                return (
                                  <button
                                    key={snap.id}
                                    onClick={() => {
                                      setSelectedCycleId(cycle.id);
                                      setSelectedSnapshotId(snap.id);
                                      setHistoryMenuOpen(false);
                                    }}
                                    className={`w-full flex items-center justify-between gap-2 px-3 py-2 text-xs transition-colors text-left ${
                                      isActive
                                        ? 'bg-amber-50 dark:bg-amber-900/30 text-amber-800 dark:text-amber-200'
                                        : 'text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-slate-700'
                                    }`}
                                  >
                                    <div className="flex items-center gap-2">
                                      <FiClock className="h-3 w-3 text-gray-400 flex-shrink-0" />
                                      <div>
                                        <div className="font-medium">{SNAP_LABEL[snap.snapshotType] ?? snap.snapshotType}</div>
                                        <div className="text-gray-400 dark:text-gray-500">{timeStr}</div>
                                      </div>
                                    </div>
                                    {isActive && <span className="text-amber-600 dark:text-amber-400 font-bold">✓</span>}
                                  </button>
                                );
                              })}
                            </div>
                          );
                        });
                      })()}
                    </div>
                  )}
                </div>
              )}
            </div>
            </div>
          </div>
          <div className="flex items-center gap-4 text-xs text-gray-500 dark:text-gray-400">
            <div className="flex items-center gap-2">
              <svg className="h-3.5 w-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
              <span>Last updated: {formatSGT(apiLastUpdated)}</span>
            </div>
            {canEdit && (
              <button
                onClick={triggerManualRefresh}
                disabled={isRefreshing}
                className="flex items-center gap-1.5 px-2.5 py-1 text-xs font-medium text-blue-600 dark:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-900/20 rounded-md transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                title="Refresh metrics from Midas (Admin only)"
              >
                <FiRefreshCw className={`h-3.5 w-3.5 ${isRefreshing ? 'animate-spin' : ''}`} />
                <span>{isRefreshing ? 'Refreshing...' : 'Refresh Metrics'}</span>
              </button>
            )}
          </div>
        </div>

        {/* ── Summary View ─────────────────────────────────────── */}
        {activeView === 'summary' && (
          <Top40Digest
            initiatives={displayInitiatives}
            lastUpdated={isHistoricalView ? null : apiLastUpdated}
            reportingPeriod="1H 2026"
          />
        )}

        {/* ── Detailed View (Full Scorecard Table) ──────────────── */}
        {activeView === 'detailed' && (
          <>
            {/* Summary Cards */}
            <SummaryCards
              metrics={summary}
              activeFilter={impactHealthFilter}
              onFilterClick={handleCardFilterClick}
            />

            {/* flex-1: fills all remaining height after KPI cards.
                The outer div (overflow-y-auto) is the scroll container — the sticky thead
                sticks relative to the viewport when the user scrolls the page. */}
            <div
              className="rounded-lg shadow-sm p-6 border flex flex-col"
              style={{
                background: isDark ? '#1e293b' : '#ffffff',
                borderColor: isDark ? '#334155' : '#e5e7eb',
                minWidth: 0,
                position: 'sticky',
                top: 0,
                height: 'calc(100vh - 4rem - var(--message-banner-height, 0px))',
              }}
            >
              <div className="flex items-center justify-between mb-4 flex-shrink-0">
                <h2 className="text-lg font-semibold text-slate-900 dark:text-white">Detailed Metrics</h2>
                <div className="flex items-center gap-3">
                  {/* Edit Mode toggle - only visible to users who can edit and not in historical view */}
                  {canEditInitiativeFields && !isHistoricalView && (
                    <button
                      onClick={() => setEditMode(v => !v)}
                      className="flex items-center gap-2 px-3 py-2 text-sm font-medium rounded-lg transition-colors border"
                      style={editMode ? {
                        color: isDark ? '#fbbf24' : '#d97706',
                        background: isDark ? 'rgba(245,158,11,0.15)' : '#fef3c7',
                        borderColor: isDark ? '#f59e0b' : '#fbbf24',
                      } : {
                        color: isDark ? '#cbd5e1' : '#4b5563',
                        background: 'transparent',
                        borderColor: isDark ? '#475569' : '#e5e7eb',
                      }}
                      title="Toggle between View Mode (clean for presentations) and Edit Mode (show edit icons)"
                    >
                      {editMode ? <span style={{ fontSize: '16px', lineHeight: 1 }}>✏️</span> : <FiEye className="h-4 w-4" />}
                      <span>{editMode ? 'Edit Mode' : 'View Mode'}</span>
                    </button>
                  )}
                  <button
                    onClick={() => setShowHiddenColumns(v => !v)}
                    className="flex items-center gap-2 px-3 py-2 text-sm font-medium rounded-lg transition-colors border"
                    style={showHiddenColumns ? {
                      color: isDark ? '#a5b4fc' : '#4338ca',
                      background: isDark ? 'rgba(99,102,241,0.15)' : '#eef2ff',
                      borderColor: isDark ? '#4f46e5' : '#a5b4fc',
                    } : {
                      color: isDark ? '#cbd5e1' : '#4b5563',
                      background: 'transparent',
                      borderColor: isDark ? '#475569' : '#e5e7eb',
                    }}
                    title="Show/hide TF Lead, PM, PA, Spillover & Initiative Phase columns"
                  >
                    <span style={{ fontSize: '16px', lineHeight: 1 }}>{showHiddenColumns ? '−' : '+'}</span>
                    <span>{showHiddenColumns ? 'Hide Extra Columns' : 'Show Hidden Columns'}</span>
                  </button>
                  <button
                    onClick={resetFilters}
                    className="flex items-center gap-2 px-4 py-2 text-sm font-medium rounded-lg transition-colors border"
                    style={{
                      color: isDark ? '#cbd5e1' : '#374151',
                      background: isDark ? '#334155' : '#f3f4f6',
                      borderColor: isDark ? '#475569' : '#d1d5db',
                    }}
                  >
                    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
                    </svg>
                    Reset Filters
                  </button>
                  <div className="text-xs" style={{ color: isDark ? '#94a3b8' : '#4b5563' }}>
                    Showing {filteredMetrics.length} of {displayInitiatives.length} initiatives
                  </div>
                </div>
              </div>
              <MetricsTable
                metrics={filteredMetrics}
                allMetrics={displayInitiatives}
                onUpdateMetric={canEditInitiativeFields && !isHistoricalView ? handleUpdateMetric : undefined}
                onUpdateSuccessMetric={canEditInitiativeFields && !isHistoricalView ? handleUpdateSuccessMetric : undefined}
                onUpdateInitiative={canEdit && !isHistoricalView ? handleUpdateInitiative : undefined}
                onUpdateUnitType={canEdit && !isHistoricalView ? handleUpdateUnitType : undefined}
                isAdmin={canEdit}
                initiativeFilter={initiativeFilter}
                setInitiativeFilter={setInitiativeFilter}
                tfLeadFilter={tfLeadFilter}
                setTfLeadFilter={setTfLeadFilter}
                successMetricFilter={successMetricFilter}
                setSuccessMetricFilter={setSuccessMetricFilter}
                initiativePhaseFilter={initiativePhaseFilter}
                setInitiativePhaseFilter={setInitiativePhaseFilter}
                impactHealthFilter={impactHealthFilter}
                setImpactHealthFilter={setImpactHealthFilter}
                midasUrlFilter={midasUrlFilter}
                setMidasUrlFilter={setMidasUrlFilter}
                sortConfig={sortConfig}
                onSort={handleSort}
                showHiddenColumns={showHiddenColumns}
                canEdit={canEditInitiativeFields}
                editMode={editMode}
                isHistoricalView={isHistoricalView}
                isAdminModalOpen={isAdminModalOpen}
              />
            </div>
          </>
        )}
      </div>
    </div>

    {/* Admin Modal - rendered outside scrollable container to ensure proper z-index stacking */}
    <AdminModal isOpen={isAdminModalOpen} onClose={() => setIsAdminModalOpen(false)} />

    {/* AI Chat Bot - visible to all users with access to this page */}
    <AskReKnewBot pageContext={botPageContext} />
    </>
  );
};

Top40ScoreCard.displayName = 'Top40ScoreCard';

export default Top40ScoreCard;

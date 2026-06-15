import { FC, useState, useCallback, useEffect } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { Modal, message } from '@duxton-web/ui';
import { FiPlus, FiArrowUp, FiArrowDown, FiTrash2, FiExternalLink } from 'react-icons/fi';
import { top40Service, type MidasDimension, type DimensionFilters } from '@services/top40Service';
import { extractMidasMetricId } from '../midasUtils';

interface DimensionsModalProps {
  open: boolean;
  onClose: () => void;
  initiativeId: number;
  metricId: number;
  metricName: string;
  /** The metric's existing Midas URL — used as the base for all dimension queries */
  midasMetricUrl?: string;
  initialDimensions?: MidasDimension[];
  initialDimensionFilters?: DimensionFilters;
  /** Secondary Midas URL when multiple URLs are enabled */
  midasSecondaryUrl?: string;
  /** Whether multiple URLs are enabled for this metric */
  allowMultipleMidasUrls?: boolean;
  /** Per-URL dimension config when multiple URLs are enabled */
  midasDimensionsPerUrl?: {
    primary?: {
      dimensions: { key: string; displayOrder: number }[];
      dimensionFilters?: Record<string, string>;
    };
    secondary?: {
      dimensions: { key: string; displayOrder: number }[];
      dimensionFilters?: Record<string, string>;
    };
  };
}

type FilterRow = { key: string; value: string }; // value is raw input; may be comma-separated for multi-value IN filters

/**
 * Admin modal for configuring multi-dimensional Midas metrics.
 *
 * Two independent concepts:
 *
 *  Dimensions — which Midas parameters to GROUP by (e.g. "vertical")
 *  Filters    — AND conditions to RESTRICT the query (e.g. user_type=PAX, service_type=Food)
 *
 * The metric's existing Midas URL is always the base — no per-dimension URLs.
 */
export const DimensionsModal: FC<DimensionsModalProps> = ({
  open,
  onClose,
  initiativeId,
  metricId,
  metricName,
  midasMetricUrl,
  initialDimensions = [],
  initialDimensionFilters = {},
  midasSecondaryUrl,
  allowMultipleMidasUrls = false,
  midasDimensionsPerUrl,
}) => {
  const queryClient = useQueryClient();
  const [selectedUrlType, setSelectedUrlType] = useState<'primary' | 'secondary'>('primary');

  // Determine which URL is currently selected
  const currentUrl = selectedUrlType === 'primary' ? midasMetricUrl : midasSecondaryUrl;
  const midasMetricId = currentUrl ? extractMidasMetricId(currentUrl) : null;

  const [dimensions, setDimensions] = useState<MidasDimension[]>(
    initialDimensions.slice().sort((a, b) => a.displayOrder - b.displayOrder),
  );

  const [filterRows, setFilterRows] = useState<FilterRow[]>(
    Object.entries(initialDimensionFilters).map(([key, value]) => ({
      key,
      value: Array.isArray(value) ? value.join(', ') : value,
    })),
  );

  const [saving, setSaving] = useState(false);

  // When switching between Primary/Secondary URL tabs, load the correct dimensions for that URL
  // Only run when switching tabs or when modal first opens, not on every initialDimensions change
  useEffect(() => {
    if (allowMultipleMidasUrls && midasDimensionsPerUrl) {
      // Load per-URL dimensions when available
      const urlConfig = selectedUrlType === 'primary' ? midasDimensionsPerUrl.primary : midasDimensionsPerUrl.secondary;

      if (urlConfig) {
        setDimensions(
          (urlConfig.dimensions || []).slice().sort((a, b) => a.displayOrder - b.displayOrder)
        );
        setFilterRows(
          Object.entries(urlConfig.dimensionFilters || {}).map(([key, value]) => ({
            key,
            value: Array.isArray(value) ? value.join(', ') : value,
          }))
        );
      } else {
        // No config yet for this URL - show empty
        setDimensions([]);
        setFilterRows([]);
      }
    }
    // Single URL mode handled by initial state only - don't reset on every render
  }, [selectedUrlType, allowMultipleMidasUrls, midasDimensionsPerUrl]);

  // ── Dimension helpers ──────────────────────────────────────────────────────

  const addDimension = useCallback(() => {
    setDimensions(prev => [...prev, { key: '', displayOrder: prev.length }]);
  }, []);

  const updateDimensionKey = useCallback((idx: number, key: string) => {
    setDimensions(prev => prev.map((d, i) => i === idx ? { ...d, key } : d));
  }, []);

  const removeDimension = useCallback((idx: number) => {
    setDimensions(prev =>
      prev.filter((_, i) => i !== idx).map((d, i) => ({ ...d, displayOrder: i })),
    );
  }, []);

  const moveDimension = useCallback((idx: number, dir: -1 | 1) => {
    setDimensions(prev => {
      const next = [...prev];
      const target = idx + dir;
      if (target < 0 || target >= next.length) return prev;
      [next[idx], next[target]] = [next[target], next[idx]];
      return next.map((d, i) => ({ ...d, displayOrder: i }));
    });
  }, []);

  // ── Filter helpers ─────────────────────────────────────────────────────────

  const addFilter = useCallback(() => {
    setFilterRows(prev => [...prev, { key: '', value: '' }]);
  }, []);

  const updateFilter = useCallback((idx: number, patch: Partial<FilterRow>) => {
    setFilterRows(prev => prev.map((r, i) => i === idx ? { ...r, ...patch } : r));
  }, []);

  const removeFilter = useCallback((idx: number) => {
    setFilterRows(prev => prev.filter((_, i) => i !== idx));
  }, []);

  // ── Save ───────────────────────────────────────────────────────────────────

  const handleSave = useCallback(async () => {
    if (dimensions.some(d => !d.key.trim())) {
      message.error('All dimension rows must have a key — remove or fill blank rows');
      return;
    }
    const dimensionFilters: DimensionFilters = {};
    filterRows
      .filter(({ key, value }) => key.trim() && value.trim())
      .forEach(({ key, value }) => {
        const vals = value.split(',').map(v => v.trim()).filter(Boolean);
        dimensionFilters[key.trim()] = vals.length === 1 ? vals[0] : vals;
      });
    setSaving(true);
    try {
      // Use per-URL dimensions if multiple URLs enabled, otherwise use legacy endpoint
      if (allowMultipleMidasUrls) {
        await top40Service.updateMetricDimensionsPerUrl(initiativeId, metricId, selectedUrlType, dimensions, dimensionFilters);
      } else {
        await top40Service.updateMetricDimensions(initiativeId, metricId, dimensions, dimensionFilters);
      }

      // Invalidate cache to refetch updated dimensions
      await queryClient.invalidateQueries({ queryKey: ['top40-initiatives'] });

      const fc = Object.keys(dimensionFilters).length;
      const urlLabel = allowMultipleMidasUrls ? ` (${selectedUrlType} URL)` : '';
      message.success(
        dimensions.length === 0
          ? `Cleared dimensions for "${metricName}"${urlLabel}`
          : `Saved ${dimensions.length} dimension${dimensions.length === 1 ? '' : 's'}${
              fc > 0 ? ` · ${fc} filter${fc === 1 ? '' : 's'}` : ''
            } for "${metricName}"${urlLabel}`,
      );
      onClose();
    } catch (err) {
      message.error(err instanceof Error ? err.message : 'Failed to save dimensions');
    } finally {
      setSaving(false);
    }
  }, [dimensions, filterRows, initiativeId, metricId, metricName, onClose, allowMultipleMidasUrls, selectedUrlType]);

  const activeFilters = filterRows.filter(r => r.key.trim() && r.value.trim()).length;

  return (
    <Modal
      open={open}
      onCancel={onClose}
      onOk={handleSave}
      confirmLoading={saving}
      okButtonProps={{ disabled: dimensions.some(d => !d.key.trim()) }}
      okText={saving ? 'Saving…' : 'Save'}
      title={midasMetricId ? `Midas Dimensions — ${midasMetricId}` : `Midas Dimensions — ${metricName}`}
      width={580}
    >
      <div className="space-y-5 py-1">

        {/* URL Selector or Base URL */}
        {allowMultipleMidasUrls ? (
          <div className="space-y-2">
            <div className="flex gap-2">
              <button
                onClick={() => setSelectedUrlType('primary')}
                className={`flex-1 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                  selectedUrlType === 'primary'
                    ? 'bg-blue-600 text-white'
                    : 'bg-gray-100 dark:bg-slate-700 text-gray-700 dark:text-gray-300 hover:bg-gray-200 dark:hover:bg-slate-600'
                }`}
              >
                Primary URL
              </button>
              <button
                onClick={() => setSelectedUrlType('secondary')}
                className={`flex-1 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                  selectedUrlType === 'secondary'
                    ? 'bg-purple-600 text-white'
                    : 'bg-gray-100 dark:bg-slate-700 text-gray-700 dark:text-gray-300 hover:bg-gray-200 dark:hover:bg-slate-600'
                }`}
              >
                Secondary URL
              </button>
            </div>
            <div className="flex items-center gap-2 px-3 py-2 rounded-lg bg-gray-50 dark:bg-slate-800 border border-gray-200 dark:border-slate-700">
              <span className="text-[10px] font-semibold text-gray-400 dark:text-gray-500 uppercase tracking-wide flex-shrink-0">
                {selectedUrlType === 'primary' ? 'Primary' : 'Secondary'} URL
              </span>
              {currentUrl ? (
                <a
                  href={currentUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex-1 min-w-0 text-xs text-blue-600 dark:text-blue-400 hover:underline truncate font-mono"
                  title={currentUrl}
                >
                  {currentUrl}
                </a>
              ) : (
                <span className="text-xs text-red-400 italic">No URL configured</span>
              )}
              {currentUrl && (
                <a href={currentUrl} target="_blank" rel="noopener noreferrer" className="text-blue-400 hover:text-blue-600 flex-shrink-0">
                  <FiExternalLink className="h-3.5 w-3.5" />
                </a>
              )}
            </div>
          </div>
        ) : (
          <div className="flex items-center gap-2 px-3 py-2 rounded-lg bg-gray-50 dark:bg-slate-800 border border-gray-200 dark:border-slate-700">
            <span className="text-[10px] font-semibold text-gray-400 dark:text-gray-500 uppercase tracking-wide flex-shrink-0">Base URL</span>
            {midasMetricUrl ? (
              <a
                href={midasMetricUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="flex-1 min-w-0 text-xs text-blue-600 dark:text-blue-400 hover:underline truncate font-mono"
                title={midasMetricUrl}
              >
                {midasMetricUrl}
              </a>
            ) : (
              <span className="text-xs text-red-400 italic">No Midas URL configured</span>
            )}
            {midasMetricUrl && (
              <a href={midasMetricUrl} target="_blank" rel="noopener noreferrer" className="text-blue-400 hover:text-blue-600 flex-shrink-0">
                <FiExternalLink className="h-3.5 w-3.5" />
              </a>
            )}
          </div>
        )}

        {/* ── GROUP BY ────────────────────────────────────────────────────── */}
        <div>
          <div className="flex items-center justify-between mb-2">
            <div>
              <span className="text-xs font-semibold text-gray-700 dark:text-gray-300">Group by</span>
              <span className="ml-1.5 text-xs text-gray-400 dark:text-gray-500">— Midas dimension keys to break out</span>
            </div>
            <button
              onClick={addDimension}
              className="flex items-center gap-1 text-xs text-indigo-600 dark:text-indigo-400 hover:text-indigo-800 dark:hover:text-indigo-200"
            >
              <FiPlus className="h-3 w-3" /> Add
            </button>
          </div>

          {dimensions.length === 0 ? (
            <p className="text-xs text-gray-400 dark:text-gray-500 italic text-center py-4 border border-dashed border-gray-200 dark:border-slate-700 rounded-lg">
              No dimensions — click Add to start
            </p>
          ) : (
            <div className="space-y-1.5">
              {dimensions.map((dim, idx) => (
                <div key={idx} className="flex items-center gap-2">
                  <div className="flex flex-col gap-px">
                    <button onClick={() => moveDimension(idx, -1)} disabled={idx === 0} className="text-gray-300 hover:text-gray-500 dark:hover:text-gray-300 disabled:opacity-20">
                      <FiArrowUp className="h-3 w-3" />
                    </button>
                    <button onClick={() => moveDimension(idx, 1)} disabled={idx === dimensions.length - 1} className="text-gray-300 hover:text-gray-500 dark:hover:text-gray-300 disabled:opacity-20">
                      <FiArrowDown className="h-3 w-3" />
                    </button>
                  </div>
                  <input
                    type="text"
                    value={dim.key}
                    onChange={(e) => updateDimensionKey(idx, e.target.value)}
                    placeholder="e.g. vertical"
                    className="flex-1 px-2.5 py-1.5 text-xs font-mono border border-gray-200 dark:border-slate-600 rounded-lg bg-white dark:bg-slate-700 text-gray-800 dark:text-gray-200 focus:outline-none focus:ring-1 focus:ring-indigo-500"
                  />
                  <button onClick={() => removeDimension(idx)} className="text-red-400 hover:text-red-600 flex-shrink-0" title="Remove">
                    <FiTrash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="border-t border-gray-100 dark:border-slate-700" />

        {/* ── FILTERS ─────────────────────────────────────────────────────── */}
        <div>
          <div className="flex items-center justify-between mb-2">
            <div>
              <span className="text-xs font-semibold text-gray-700 dark:text-gray-300">Filter by</span>
              <span className="ml-1.5 text-xs text-gray-400 dark:text-gray-500">— AND conditions to restrict the query</span>
              {activeFilters > 0 && (
                <span className="ml-2 text-[10px] px-1.5 py-0.5 rounded-full bg-indigo-100 dark:bg-indigo-900/40 text-indigo-600 dark:text-indigo-300 font-medium">
                  {activeFilters} active
                </span>
              )}
            </div>
            <button
              onClick={addFilter}
              className="flex items-center gap-1 text-xs text-indigo-600 dark:text-indigo-400 hover:text-indigo-800 dark:hover:text-indigo-200"
            >
              <FiPlus className="h-3 w-3" /> Add
            </button>
          </div>

          {filterRows.length === 0 ? (
            <p className="text-xs text-gray-400 dark:text-gray-500 italic text-center py-4 border border-dashed border-gray-200 dark:border-slate-700 rounded-lg">
              No filters — backend returns all values
            </p>
          ) : (
            <div className="space-y-1.5">
              {filterRows.map((row, idx) => (
                <div key={idx} className="flex items-center gap-2">
                  <input
                    type="text"
                    value={row.key}
                    onChange={(e) => updateFilter(idx, { key: e.target.value })}
                    placeholder="param  (e.g. user_type)"
                    className="flex-1 px-2.5 py-1.5 text-xs font-mono border border-gray-200 dark:border-slate-600 rounded-lg bg-white dark:bg-slate-700 text-gray-800 dark:text-gray-200 focus:outline-none focus:ring-1 focus:ring-indigo-500"
                  />
                  <span className="text-xs text-gray-400 dark:text-gray-500 flex-shrink-0">=</span>
                        <input
                          type="text"
                          value={row.value}
                          onChange={(e) => updateFilter(idx, { value: e.target.value })}
                          placeholder="PAX, DAX  (comma-sep for OR)"
                          className="flex-1 px-2.5 py-1.5 text-xs border border-gray-200 dark:border-slate-600 rounded-lg bg-white dark:bg-slate-700 text-gray-800 dark:text-gray-200 focus:outline-none focus:ring-1 focus:ring-indigo-500"
                        />
                  <button onClick={() => removeFilter(idx)} className="text-red-400 hover:text-red-600 flex-shrink-0" title="Remove">
                    <FiTrash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
              <p className="text-[10px] text-gray-400 dark:text-gray-500 pt-1">
                Multiple rows = AND. Comma-separated values = OR within that key.
                e.g. <span className="font-mono">user_type = PAX, DAX</span> → <span className="font-mono">user_type IN (PAX, DAX)</span>
              </p>
            </div>
          )}
        </div>

      </div>
    </Modal>
  );
};

import { Card, Tabs, Space, Button, message, Typography, Pagination } from '@duxton-web/ui';
import { DownloadUniversal, SortUniversal } from '@duxton-web/icons';
import React, { useState, useMemo, useRef, useEffect, useCallback } from 'react';
import { ReconResult, AggregationConfig, ReconConfig, ReconCursor, MicroVariance } from '../types';
import type { MicroFilters } from '../lib/duckdb-engine';
import { exportMacroToCSV, exportMicroToCSV } from '../lib/engine';
import { aggregate, getAvailableFields } from '../lib/aggregation';
import { STATUS_PRIORITY } from '../lib/constants';
import { ExecutiveSummaryDashboard } from './ExecutiveSummaryDashboard';
import { ExplorationToolbar } from './ExplorationToolbar';
import { ComparisonTable } from './ComparisonTable';
import { DetailInspectorModal } from './DetailInspectorModal';
import { AggregationResults } from './AggregationResults';
import { AggregationConfigModal } from './AggregationConfigModal';
import { ExportPDFButton } from './ExportPDFButton';

const { Text } = Typography;

interface ResultsViewProps {
  result: ReconResult;
  config?: ReconConfig;
  sourceAData?: Record<string, unknown>[];
  sourceAName: string;
  sourceBName: string;
  joinKeyNames: string[];
  cursor?: ReconCursor | null;
  onLoadMore?: () => Promise<void>;
  onSearchMicro?: (term: string) => Promise<MicroVariance[]>;
  /** When provided, status/variance/sort filter changes re-query DuckDB server-side. */
  onApplyFilters?: (filters: MicroFilters) => Promise<void>;
  loadingMore?: boolean;
}

type SortConfig = {
  key: string;
  direction: 'asc' | 'desc' | null;
  type: 'summary' | 'amountA' | 'amountB' | 'variance';
  amountCol?: string;
};

export function ResultsView({ result, config, sourceAData = [], sourceAName, sourceBName, joinKeyNames, cursor, onLoadMore, onSearchMicro, onApplyFilters, loadingMore }: ResultsViewProps) {
  const [activeTabKey, setActiveTabKey] = useState<string>('summary');

  // Filter and exploration state
  // Empty selection = show all statuses (no filtering applied)
  const [selectedStatuses, setSelectedStatuses] = useState<string[]>([]);
  const [minVariance, setMinVariance] = useState<number | null>(null);
  const [maxVariance, setMaxVariance] = useState<number | null>(null);
  const [searchTerm, setSearchTerm] = useState('');
  const [sortBy, setSortBy] = useState('type');
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const [groupBy, setGroupBy] = useState<'type' | 'flat'>('type');

  // Macro table sorting state — default: largest variance first
  const [macroSort, setMacroSort] = useState<SortConfig>({
    key: 'variance',
    direction: 'desc',
    type: 'variance',
  });

  // Macro table pagination state
  const [macroPage, setMacroPage] = useState(1);
  const [macroPageSize, setMacroPageSize] = useState(20);

  // DuckDB full-dataset search state (used when onApplyFilters is NOT available)
  const [sqlSearchRows, setSqlSearchRows] = useState<MicroVariance[] | null>(null);
  const [searching, setSearching] = useState(false);
  const searchTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  // Tracks in-progress server-side filter application
  const [filterLoading, setFilterLoading] = useState(false);

  // Refs to hold latest filter state for the debounced server-side apply
  const latestFiltersRef = useRef({ selectedStatuses, minVariance, maxVariance, searchTerm, sortBy });
  latestFiltersRef.current = { selectedStatuses, minVariance, maxVariance, searchTerm, sortBy };

  // When onApplyFilters is available, route ALL filter changes through DuckDB.
  // Debounce 300ms for text search; immediate for status/variance/sort.
  const applyTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const triggerServerFilter = useCallback((immediate = false) => {
    if (!onApplyFilters) return;
    if (applyTimerRef.current) clearTimeout(applyTimerRef.current);
    const run = async () => {
      const f = latestFiltersRef.current;
      setFilterLoading(true);
      try {
        await onApplyFilters({
          statuses: f.selectedStatuses.length > 0 ? f.selectedStatuses : undefined,
          searchTerm: f.searchTerm || undefined,
          minVariance: f.minVariance,
          maxVariance: f.maxVariance,
          sortBy: f.sortBy as MicroFilters['sortBy'],
        });
      } finally {
        setFilterLoading(false);
      }
    };
    if (immediate) {
      run().catch(() => {});
    } else {
      applyTimerRef.current = setTimeout(() => { run().catch(() => {}); }, 300);
    }
  }, [onApplyFilters]);

  // Debounced DuckDB text search — only used when onApplyFilters is NOT available (fallback).
  useEffect(() => {
    if (onApplyFilters) {
      return undefined;
    }
    if (searchTimerRef.current) clearTimeout(searchTimerRef.current);

    if (!searchTerm || !onSearchMicro) {
      setSqlSearchRows(null);
      return undefined;
    }

    searchTimerRef.current = setTimeout(() => {
      setSearching(true);
      onSearchMicro(searchTerm)
        .then((rows) => {
          setSqlSearchRows(rows);
        })
        .catch(() => {
          setSqlSearchRows(null);
        })
        .finally(() => {
          setSearching(false);
        });
    }, 350);

    return () => { if (searchTimerRef.current) clearTimeout(searchTimerRef.current); };
  }, [searchTerm, onSearchMicro, onApplyFilters]);

  const handleMacroSort = (type: SortConfig['type'], amountCol?: string) => {
    setMacroPage(1);
    setMacroSort((prev) => {
      const isSame = prev.type === type && prev.amountCol === amountCol;
      if (!isSame) return { key: amountCol || type, direction: 'desc', type, amountCol };

      if (prev.direction === 'desc') return { ...prev, direction: 'asc' };
      if (prev.direction === 'asc') return { ...prev, direction: null };
      return { ...prev, direction: 'desc' };
    });
  };

  const sortedMacroVariances = useMemo(() => {
    if (!macroSort.direction) return result.macroVariances;

    const sorted = [...result.macroVariances];
    const { direction, type, amountCol } = macroSort;

    sorted.sort((a, b) => {
      let valA: string | number;
      let valB: string | number;

      switch (type) {
        case 'summary':
          valA = a.summaryLevel;
          valB = b.summaryLevel;
          break;
        case 'amountA':
          valA = amountCol ? (a.amountTotalsA?.[amountCol] ?? 0) : a.sourceATotal;
          valB = amountCol ? (b.amountTotalsA?.[amountCol] ?? 0) : b.sourceATotal;
          break;
        case 'amountB':
          valA = amountCol ? (a.amountTotalsB?.[amountCol] ?? 0) : a.sourceBTotal;
          valB = amountCol ? (b.amountTotalsB?.[amountCol] ?? 0) : b.sourceBTotal;
          break;
        case 'variance':
          valA = amountCol ? (a.amountVariances?.[amountCol] ?? 0) : a.variance;
          valB = amountCol ? (b.amountVariances?.[amountCol] ?? 0) : b.variance;
          break;
        default:
          return 0;
      }

      if (typeof valA === 'string' && typeof valB === 'string') {
        const res = valA.localeCompare(valB);
        return direction === 'asc' ? res : -res;
      }

      const res = (valA as number || 0) - (valB as number || 0);
      return direction === 'asc' ? res : -res;
    });

    return sorted;
  }, [result.macroVariances, macroSort]);

  const pagedMacroVariances = useMemo(() => {
    const start = (macroPage - 1) * macroPageSize;
    return sortedMacroVariances.slice(start, start + macroPageSize);
  }, [sortedMacroVariances, macroPage, macroPageSize]);

  const renderSortIcon = (type: SortConfig['type'], amountCol?: string) => {
    const isActive = macroSort.key === (amountCol || type);
    const color = isActive && macroSort.direction ? '#1890ff' : '#bfbfbf';
    const style: React.CSSProperties = {
      fontSize: 12,
      marginLeft: 4,
      color,
      transition: 'transform 0.2s, opacity 0.2s',
      transform: isActive && macroSort.direction === 'asc' ? 'rotate(180deg)' : 'none',
      opacity: isActive && macroSort.direction ? 1 : 0.3,
    };
    
    return <SortUniversal style={style} />;
  };

  // Detail inspector state — index computed dynamically from concatKey so it stays correct after filter changes
  const [detailModalVisible, setDetailModalVisible] = useState(false);
  const [selectedRecord, setSelectedRecord] = useState<ReconResult['microVariances'][0] | null>(null);

  // Aggregation state
  const [aggregationConfigVisible, setAggregationConfigVisible] = useState(false);
  const [aggregationConfig, setAggregationConfig] = useState<AggregationConfig>({
    fields: [],
    groupBy: 'none',
  });

  // Available fields for aggregation — computed from sourceAData
  const availableFields = useMemo(() => {
    if (!sourceAData?.length) return [];
    return getAvailableFields({ data: sourceAData } as any);
  }, [sourceAData]);

  // Macro table metadata — hoisted out of JSX to avoid re-computation on every render
  const macroAmountCols = useMemo(() => {
    const first = result.macroVariances[0];
    return first?.amountVariances ? Object.keys(first.amountVariances) : [];
  }, [result.macroVariances]);

  const isMacroMultiAmount = macroAmountCols.length > 1;

  // Grand totals — memoized to avoid reduce() calls on every sort/page change
  const macroGrandTotals = useMemo(() => {
    if (isMacroMultiAmount) {
      return Object.fromEntries(macroAmountCols.map((col) => [col, {
        totalA: result.macroVariances.reduce((sum, m) => sum + (m.amountTotalsA?.[col] ?? 0), 0),
        totalB: result.macroVariances.reduce((sum, m) => sum + (m.amountTotalsB?.[col] ?? 0), 0),
      }]));
    }
    const totalA = result.macroVariances.reduce((sum, m) => sum + m.sourceATotal, 0);
    const totalB = result.macroVariances.reduce((sum, m) => sum + m.sourceBTotal, 0);
    return { totalA, totalB, totalV: totalA - totalB };
  }, [result.macroVariances, isMacroMultiAmount, macroAmountCols]);

  // Always apply client-side filtering on the loaded buffer for instant feedback.
  // When onApplyFilters is active, a background DuckDB query replaces result.microVariances
  // with the full filtered dataset once done — at which point this memo re-runs on it.
  const filteredMicroVariances = useMemo(() => {
    // In server mode: result.microVariances is already filtered by DuckDB (after server responds).
    // In fallback mode: use sqlSearchRows if a text search is active, else raw micro list.
    const source = (!onApplyFilters && sqlSearchRows) ? sqlSearchRows : result.microVariances;

    const filtered = source.filter((record) => {
      if (selectedStatuses.length > 0 && !selectedStatuses.includes(record.statusReason)) return false;
      const absVariance = Math.abs(record.variance);
      if (minVariance !== null && absVariance < minVariance) return false;
      if (maxVariance !== null && absVariance > maxVariance) return false;

      // JS text search only in fallback mode (when no DuckDB connection)
      if (!onApplyFilters && sqlSearchRows === null && searchTerm) {
        const searchLower = searchTerm.toLowerCase();
        const keySearch = joinKeyNames.some((key) =>
          record.originalKeys?.[key]?.toString().toLowerCase().includes(searchLower)
        );
        const summarySearch = record.summaryLevel?.toLowerCase().includes(searchLower);
        const sourceASearch = record.sourceAValues
          ? Object.values(record.sourceAValues).some((val) => (val as string | number | null)?.toString().toLowerCase().includes(searchLower))
          : false;
        const sourceBSearch = record.sourceBValues
          ? Object.values(record.sourceBValues).some((val) => (val as string | number | null)?.toString().toLowerCase().includes(searchLower))
          : false;
        if (!keySearch && !summarySearch && !sourceASearch && !sourceBSearch) return false;
      }
      return true;
    });

    filtered.sort((a, b) => {
      const pa = STATUS_PRIORITY[a.statusReason] ?? 1;
      const pb = STATUS_PRIORITY[b.statusReason] ?? 1;
      if (pa !== pb) return pa - pb;
      return Math.abs(b.variance) - Math.abs(a.variance);
    });

    return filtered;
  }, [onApplyFilters, sqlSearchRows, result.microVariances, selectedStatuses, minVariance, maxVariance, searchTerm, joinKeyNames]);

  // Compute aggregation
  const aggregationResult = useMemo(() => {
    if (aggregationConfig.fields.length === 0 || aggregationConfig.groupBy === 'none') {
      return null;
    }
    return aggregate(filteredMicroVariances, sourceAData, sourceBName, aggregationConfig, joinKeyNames);
  }, [filteredMicroVariances, aggregationConfig, sourceAData, sourceBName, joinKeyNames]);

  const handleClearFilters = () => {
    setSelectedStatuses([]);
    setMinVariance(null);
    setMaxVariance(null);
    setSearchTerm('');
    setSortBy('type');
    setGroupBy('type');
    if (onApplyFilters) {
      // Reset to unfiltered immediately
      onApplyFilters({}).catch(() => {});
    }
  };

  // Wrapped setters that also trigger server-side filter when onApplyFilters is available
  const handleStatusChange = (statuses: string[]) => {
    setSelectedStatuses(statuses);
    if (onApplyFilters) setTimeout(() => triggerServerFilter(true), 0);
  };
  const handleVarianceChange = (min: number | null, max: number | null) => {
    setMinVariance(min);
    setMaxVariance(max);
    if (onApplyFilters) setTimeout(() => triggerServerFilter(true), 0);
  };
  const handleSearchChange = (term: string) => {
    setSearchTerm(term);
    if (onApplyFilters) setTimeout(() => triggerServerFilter(false), 0); // debounced
  };
  const handleSortChange = (sort: string) => {
    setSortBy(sort);
    if (onApplyFilters) setTimeout(() => triggerServerFilter(true), 0);
  };

  const _handleRowClick = (record: ReconResult['microVariances'][0]) => {
    setSelectedRecord(record);
    setDetailModalVisible(true);
  };

  const handleDetailPrevious = () => {
    const currentIndex = filteredMicroVariances.findIndex(r => r.concatKey === selectedRecord?.concatKey);
    if (currentIndex > 0) {
      setSelectedRecord(filteredMicroVariances[currentIndex - 1]);
    }
  };

  const handleDetailNext = () => {
    const currentIndex = filteredMicroVariances.findIndex(r => r.concatKey === selectedRecord?.concatKey);
    if (currentIndex < filteredMicroVariances.length - 1) {
      setSelectedRecord(filteredMicroVariances[currentIndex + 1]);
    }
  };

  const handleExportMacro = () => {
    const csv = exportMacroToCSV(result.macroVariances, sourceAName, sourceBName, config?.sourceA?.summaryCol);
    downloadCSV(csv, `${result.reportName}_Macro_Summary.csv`);
  };

  const handleExportMicro = () => {
    const csv = exportMicroToCSV(filteredMicroVariances, sourceAName, sourceBName, joinKeyNames);
    downloadCSV(csv, `${result.reportName}_Micro_Details.csv`);
  };

  const downloadCSV = (content: string, filename: string) => {
    const blob = new Blob([content], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    link.click();
    URL.revokeObjectURL(url);
    message.success(`${filename} downloaded`);
  };

  // Tab items configuration
  const tabItems = [
    {
      key: 'summary',
      label: 'Overview',
      children: (
        <>
          <div style={{ display: 'flex', justifyContent: 'flex-end', marginBottom: 16 }}>
            <ExportPDFButton result={result} sourceAName={sourceAName} sourceBName={sourceBName} />
          </div>
          <ExecutiveSummaryDashboard
            result={result}
            onChartClick={(status) => {
              setSelectedStatuses([status]);
            }}
          />
        </>
      ),
    },
    {
      key: 'macro',
      label: `Totals by Group (${result.macroVariances.length})`,
      children: (
        <Card
          title={
            <span>
              Totals by Group
              {config?.sourceA?.summaryCol && (
                <span style={{ fontWeight: 400, fontSize: 13, color: '#8c8c8c', marginLeft: 12 }}>
                  grouped by: <strong style={{ color: '#595959' }}>{config.sourceA.summaryCol}</strong>
                </span>
              )}
            </span>
          }
          extra={
            <Space>
              <ExportPDFButton result={result} sourceAName={sourceAName} sourceBName={sourceBName} />
              <Button icon={<DownloadUniversal />} onClick={handleExportMacro} type="primary">
                Export Totals
              </Button>
            </Space>
          }
        >
          {!config?.sourceA?.summaryCol && (
            <div style={{ marginBottom: 16, padding: '10px 14px', background: '#fffbe6', border: '1px solid #ffe58f', borderRadius: 6, fontSize: 13, color: '#614700' }}>
              No "Group By" column selected — totals are grouped by Match On keys. Go back to Column Mapping and enable the <strong>Group By</strong> toggle on a categorical column (for example: category, region, business unit) for meaningful grouping.
            </div>
          )}
          <>
            {result.macroVariances.length > macroPageSize && (
              <div style={{ display: 'flex', justifyContent: 'flex-end', marginBottom: 12 }}>
                <Pagination
                  current={macroPage}
                  pageSize={macroPageSize}
                  total={result.macroVariances.length}
                  showSizeChanger
                  pageSizeOptions={['10', '20', '50', '100']}
                  showTotal={(total, range) => `${range[0]}–${range[1]} of ${total} groups`}
                  onChange={(page, size) => {
                    setMacroPage(page);
                    if (size !== macroPageSize) setMacroPageSize(size);
                  }}
                />
              </div>
            )}
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                <thead>
                  <tr style={{ borderBottom: '2px solid #e8e8e8', background: '#fafafa' }}>
                    <th
                      style={{ textAlign: 'left', padding: '12px 8px', minWidth: 160, cursor: 'pointer', userSelect: 'none' }}
                      onClick={() => handleMacroSort('summary')}
                    >
                      <div style={{ display: 'flex', alignItems: 'center' }}>
                        {config?.sourceA?.summaryCol || 'Group'}
                        {renderSortIcon('summary')}
                      </div>
                    </th>
                    {isMacroMultiAmount ? (
                      macroAmountCols.map(col => (
                        <React.Fragment key={col}>
                          <th
                            style={{ textAlign: 'right', padding: '12px 8px', minWidth: 130, cursor: 'pointer', userSelect: 'none' }}
                            onClick={() => handleMacroSort('amountA', col)}
                          >
                            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end' }}>
                              <div>{col}<br /><span style={{ fontWeight: 400, fontSize: 11, color: '#8c8c8c' }}>{sourceAName}</span></div>
                              {renderSortIcon('amountA', col)}
                            </div>
                          </th>
                          <th
                            style={{ textAlign: 'right', padding: '12px 8px', minWidth: 130, cursor: 'pointer', userSelect: 'none' }}
                            onClick={() => handleMacroSort('amountB', col)}
                          >
                            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end' }}>
                              <div>{col}<br /><span style={{ fontWeight: 400, fontSize: 11, color: '#8c8c8c' }}>{sourceBName}</span></div>
                              {renderSortIcon('amountB', col)}
                            </div>
                          </th>
                          <th
                            style={{ textAlign: 'right', padding: '12px 8px', minWidth: 110, cursor: 'pointer', userSelect: 'none' }}
                            onClick={() => handleMacroSort('variance', col)}
                          >
                            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end' }}>
                              <div>Variance<br /><span style={{ fontWeight: 400, fontSize: 11, color: '#8c8c8c' }}>{col}</span></div>
                              {renderSortIcon('variance', col)}
                            </div>
                          </th>
                        </React.Fragment>
                      ))
                    ) : (
                      <>
                        <th
                          style={{ textAlign: 'right', padding: '12px 8px', cursor: 'pointer', userSelect: 'none' }}
                          onClick={() => handleMacroSort('amountA')}
                        >
                          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end' }}>
                            {sourceAName} Total
                            {renderSortIcon('amountA')}
                          </div>
                        </th>
                        <th
                          style={{ textAlign: 'right', padding: '12px 8px', cursor: 'pointer', userSelect: 'none' }}
                          onClick={() => handleMacroSort('amountB')}
                        >
                          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end' }}>
                            {sourceBName} Total
                            {renderSortIcon('amountB')}
                          </div>
                        </th>
                        <th
                          style={{ textAlign: 'right', padding: '12px 8px', cursor: 'pointer', userSelect: 'none' }}
                          onClick={() => handleMacroSort('variance')}
                        >
                          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end' }}>
                            Variance
                            {renderSortIcon('variance')}
                          </div>
                        </th>
                      </>
                    )}
                  </tr>
                </thead>
                <tbody>
                  {pagedMacroVariances.map((macro, idx) => (
                    <tr key={idx} style={{ borderBottom: '1px solid #f0f0f0' }}>
                      <td style={{ padding: '12px 8px', fontWeight: 500 }}>{macro.summaryLevel}</td>
                      {isMacroMultiAmount ? (
                        macroAmountCols.map(col => {
                          const vari = macro.amountVariances?.[col] ?? 0;
                          return (
                            <React.Fragment key={col}>
                              <td style={{ textAlign: 'right', padding: '12px 8px' }}>${(macro.amountTotalsA?.[col] ?? 0).toLocaleString(undefined, { minimumFractionDigits: 2 })}</td>
                              <td style={{ textAlign: 'right', padding: '12px 8px' }}>${(macro.amountTotalsB?.[col] ?? 0).toLocaleString(undefined, { minimumFractionDigits: 2 })}</td>
                              <td style={{ textAlign: 'right', padding: '12px 8px', fontWeight: 600, color: Math.abs(vari) > 0.01 ? '#f5222d' : '#52c41a' }}>
                                ${vari.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                              </td>
                            </React.Fragment>
                          );
                        })
                      ) : (
                        <>
                          <td style={{ textAlign: 'right', padding: '12px 8px' }}>${macro.sourceATotal.toLocaleString(undefined, { minimumFractionDigits: 2 })}</td>
                          <td style={{ textAlign: 'right', padding: '12px 8px' }}>${macro.sourceBTotal.toLocaleString(undefined, { minimumFractionDigits: 2 })}</td>
                          <td style={{ textAlign: 'right', padding: '12px 8px', fontWeight: 600, color: Math.abs(macro.variance) > 0.01 ? '#f5222d' : '#52c41a' }}>
                            ${macro.variance.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                          </td>
                        </>
                      )}
                    </tr>
                  ))}
                  {/* Grand Total Row — pre-computed by macroGrandTotals useMemo */}
                  {result.macroVariances.length > 0 && (
                    <tr style={{ background: '#fafafa', borderTop: '2px solid #e8e8e8', fontWeight: 700 }}>
                      <td style={{ padding: '12px 8px' }}>Grand Total</td>
                      {isMacroMultiAmount ? (
                        macroAmountCols.map(col => {
                          const { totalA, totalB } = (macroGrandTotals as Record<string, { totalA: number; totalB: number }>)[col] ?? { totalA: 0, totalB: 0 };
                          const totalV = totalA - totalB;
                          return (
                            <React.Fragment key={col}>
                              <td style={{ textAlign: 'right', padding: '12px 8px' }}>${totalA.toLocaleString(undefined, { minimumFractionDigits: 2 })}</td>
                              <td style={{ textAlign: 'right', padding: '12px 8px' }}>${totalB.toLocaleString(undefined, { minimumFractionDigits: 2 })}</td>
                              <td style={{ textAlign: 'right', padding: '12px 8px', color: Math.abs(totalV) > 0.01 ? '#f5222d' : '#52c41a' }}>
                                ${totalV.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                              </td>
                            </React.Fragment>
                          );
                        })
                      ) : (
                        <>
                          {(() => {
                            const { totalA, totalB, totalV } = macroGrandTotals as { totalA: number; totalB: number; totalV: number };
                            return (
                              <>
                                <td style={{ textAlign: 'right', padding: '12px 8px' }}>${totalA.toLocaleString(undefined, { minimumFractionDigits: 2 })}</td>
                                <td style={{ textAlign: 'right', padding: '12px 8px' }}>${totalB.toLocaleString(undefined, { minimumFractionDigits: 2 })}</td>
                                <td style={{ textAlign: 'right', padding: '12px 8px', color: Math.abs(totalV) > 0.01 ? '#f5222d' : '#52c41a' }}>
                                  ${totalV.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                                </td>
                              </>
                            );
                          })()}
                        </>
                      )}
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </>
        </Card>
      ),
    },
    {
      key: 'micro',
      label: (() => {
        if (!cursor) return `Row-by-Row Detail (${result.microVariances.length.toLocaleString()})`;
        const hasFilter = selectedStatuses.length > 0 || !!searchTerm || minVariance != null || maxVariance != null;
        const isFiltering = searching || filterLoading;
        if (onApplyFilters && hasFilter) {
          const shownCount = filteredMicroVariances.length.toLocaleString();
          const totalCount = cursor.totalCount.toLocaleString();
          const rawTotal = (cursor.rawTotalCount ?? cursor.totalCount).toLocaleString();
          if (isFiltering) {
            return `Row-by-Row Detail (~${shownCount} of ${rawTotal})`;
          }
          return `Row-by-Row Detail (${totalCount} matching of ${rawTotal})`;
        }
        return `Row-by-Row Detail (${result.microVariances.length.toLocaleString()} of ${cursor.totalCount.toLocaleString()})`;
      })(),
      children: (
        <Space direction="vertical" style={{ width: '100%' }} size="middle">
          {/* Filter bar */}
          <div style={{ display: 'flex', gap: 16, alignItems: 'flex-start', flexWrap: 'wrap' }}>
            <div style={{ flex: 1, minWidth: 0 }}>
              <ExplorationToolbar
                selectedStatuses={selectedStatuses}
                onStatusChange={handleStatusChange}
                minVariance={minVariance}
                maxVariance={maxVariance}
                onVarianceChange={handleVarianceChange}
                searchTerm={searchTerm}
                onSearchChange={handleSearchChange}
                sortBy={sortBy}
                onSortChange={handleSortChange}
                groupBy={groupBy}
                onGroupChange={setGroupBy}
                onClearFilters={handleClearFilters}
                resultCount={
                  (onApplyFilters && !filterLoading && !searching)
                    ? cursor?.totalCount ?? filteredMicroVariances.length
                    : filteredMicroVariances.length
                }
                serverLoading={searching || filterLoading}
                onConfigureAggregation={() => setAggregationConfigVisible(true)}
              />
            </div>
            <Button
              icon={<DownloadUniversal />}
              onClick={handleExportMicro}
              disabled={filteredMicroVariances.length === 0}
              type="primary"
              style={{ flexShrink: 0 }}
            >
              Export
            </Button>
          </div>

          <ComparisonTable
            records={filteredMicroVariances}
            columnMappings={config?.columnMappings || []}
            joinKeyNames={joinKeyNames}
            sourceAName={sourceAName}
            sourceBName={sourceBName}
            hasActiveFilters={selectedStatuses.length > 0 || !!searchTerm}
            searchTerm={searchTerm}
            serverLoading={searching || filterLoading}
          />

          {(cursor?.droppedCount ?? 0) > 0 && (
            <div style={{ textAlign: 'center', padding: '4px 0 0' }}>
              <Text type="secondary" style={{ fontSize: 12 }}>
                Showing most recent {(cursor!.loadedCount - cursor!.droppedCount!).toLocaleString()} rows —{' '}
                {cursor!.droppedCount!.toLocaleString()} earlier rows were removed from memory to stay fast.
                Use filters above to search across the full result set.
              </Text>
            </div>
          )}

          {cursor?.hasMore && onLoadMore && (
            <div style={{ textAlign: 'center', padding: '16px 0' }}>
              <Button
                onClick={onLoadMore}
                loading={loadingMore}
                size="large"
              >
                {loadingMore
                  ? 'Loading...'
                  : `Load more (${(cursor.totalCount - cursor.loadedCount).toLocaleString()} remaining of ${cursor.totalCount.toLocaleString()} total)`}
              </Button>
            </div>
          )}

          {aggregationResult && <AggregationResults result={aggregationResult} />}
        </Space>
      ),
    },
  ];

  return (
    <>
      <Space direction="vertical" size="large" style={{ width: '100%' }}>
        <Tabs
          items={tabItems}
          activeKey={activeTabKey}
          onChange={setActiveTabKey}
        />
      </Space>

      {/* Aggregation Configuration Modal */}
      <AggregationConfigModal
        visible={aggregationConfigVisible}
        availableFields={availableFields}
        currentConfig={aggregationConfig}
        onConfigChange={setAggregationConfig}
        onApply={(config) => {
          setAggregationConfig(config);
          setAggregationConfigVisible(false);
        }}
        onCancel={() => setAggregationConfigVisible(false)}
      />

      <DetailInspectorModal
        visible={detailModalVisible}
        record={selectedRecord}
        allRecords={filteredMicroVariances}
        currentIndex={filteredMicroVariances.findIndex(r => r.concatKey === selectedRecord?.concatKey)}
        sourceAName={sourceAName}
        sourceBName={sourceBName}
        onClose={() => setDetailModalVisible(false)}
        onPrevious={handleDetailPrevious}
        onNext={handleDetailNext}
        joinKeyNames={joinKeyNames}
      />
    </>
  );
}

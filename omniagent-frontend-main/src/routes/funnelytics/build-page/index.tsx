import React, {
  useState,
  useEffect,
  useRef,
  useMemo,
  useCallback,
} from 'react';
import { getCitiesByCountry, CITIES_DATA } from '@data/cities';
import { getBaseUrl } from '@helpers/utilsHelper';
import { funnelyticsPost } from '../utils/apiHelpers';
import { buildDebugQueryPayload } from '../utils/cloneHelpers';

// D3 visualization components
import D3SankeyChart from '../components/D3SankeyChart';
import D3FunnelChart from '../components/D3FunnelChart';
import D3TrendLineChart from '../components/D3TrendLineChart';
import FunnelStepScreenshotsPanel, {
  FunnelStepForScreenshots,
  buildScreenKey,
  buildScreenKeyFromLabel,
} from '../components/FunnelStepScreenshotsPanel';
import {
  ChevronDownIcon,
  PlusIcon,
  TrashIcon,
  ArrowTopRightOnSquareIcon,
  FunnelIcon,
  AdjustmentsHorizontalIcon,
  ClockIcon,
  ArrowPathIcon,
  LightBulbIcon,
  ExclamationCircleIcon,
  ExclamationTriangleIcon,
  ChartBarIcon,
  MagnifyingGlassIcon,
  XMarkIcon,
  UserGroupIcon,
  PencilIcon,
  InformationCircleIcon,
  CheckCircleIcon,
  CheckIcon,
  ArrowDownTrayIcon,
  EyeIcon,
  TableCellsIcon,
  PresentationChartLineIcon,
  CogIcon,
  ArrowLeftIcon,
  ArrowRightIcon,
  CircleStackIcon,
  DocumentTextIcon,
  ShareIcon,
  LinkIcon,
  ClipboardDocumentIcon,
  DocumentDuplicateIcon,
  Bars3Icon,
  ArrowUpIcon,
  ArrowDownIcon,
} from '@heroicons/react/24/outline';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkBreaks from 'remark-breaks';

// D3 data types
interface D3SankeyNode {
  id: string;
  label: string;
  displayLabel: string;
  isDropoff?: boolean;
}

interface D3SankeyLink {
  source: string;
  target: string;
  value: number;
  conversionRate?: number;
  timeSpent?: string;
  isDropoff?: boolean;
}

interface D3SankeyData {
  nodes: D3SankeyNode[];
  links: D3SankeyLink[];
  title: string;
  metricType: string;
}

interface D3FunnelStep {
  id: string;
  label: string;
  displayLabel: string;
  value: number;
  percentOfInitial?: number;
  percentOfPrevious?: number;
  sourceImages?: any[];
  targetImages?: any[];
}

interface D3FunnelData {
  steps: D3FunnelStep[];
  title: string;
  metricType: string;
}

// Trend line data types - supports both users and sessions metrics
interface TrendLineDataPoint {
  time_period: string;
  partition_value?: string; // New: partition value (country, OS type, or segment)
  country_code?: string; // Legacy: kept for backward compatibility
  city_name?: string; // Legacy: kept for backward compatibility
  pair_id: string;
  pair_label: string;
  source_event: string;
  target_event: string;
  // User counts
  source_user_count: number;
  target_user_count: number;
  conversion_user_count: number;
  // Session counts
  source_session_count: number;
  target_session_count: number;
  conversion_session_count: number;
}

interface TrendLinePairSummary {
  pair_id: string;
  pair_label: string;
  source_event: string;
  target_event: string;
  avg_conversion_rate: number;
  min_conversion_rate: number;
  max_conversion_rate: number;
  total_source_count: number;
  total_conversion_count: number;
  data_points: number;
}

// Multi-Select Searchable Dropdown Component
interface MultiSelectDropdownProps {
  options: string[];
  selectedValues: string[];
  onChange: (selectedValues: string[]) => void;
  placeholder?: string;
  label: string;
  compact?: boolean; // Smaller styling for inline filters
}

function MultiSelectDropdown({
  options,
  selectedValues,
  onChange,
  placeholder = 'Select options',
  label,
  compact = false,
}: MultiSelectDropdownProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const [filteredOptions, setFilteredOptions] = useState(options);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);

  // Filter options based on search term
  useEffect(() => {
    if (!searchTerm) {
      setFilteredOptions(options);
    } else {
      const filtered = options.filter((option) =>
        option.toLowerCase().includes(searchTerm.toLowerCase()),
      );
      setFilteredOptions(filtered);
    }
  }, [searchTerm, options]);

  // Close dropdown when clicking outside
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (
        dropdownRef.current &&
        !dropdownRef.current.contains(event.target as Node)
      ) {
        setIsOpen(false);
        setSearchTerm('');
      }
    }

    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  // Focus search input when dropdown opens
  useEffect(() => {
    if (isOpen && searchInputRef.current) {
      searchInputRef.current.focus();
    }
  }, [isOpen]);

  const handleToggleOption = (option: string) => {
    if (selectedValues.includes(option)) {
      onChange(selectedValues.filter((val) => val !== option));
    } else {
      onChange([...selectedValues, option]);
    }
  };

  const handleSelectAll = () => {
    if (selectedValues.length === filteredOptions.length) {
      // Deselect all filtered options
      onChange(selectedValues.filter((val) => !filteredOptions.includes(val)));
    } else {
      // Select all filtered options
      const newSelected = [...new Set([...selectedValues, ...filteredOptions])];
      onChange(newSelected);
    }
  };

  const clearAll = () => {
    onChange([]);
  };

  const displayText =
    selectedValues.length === 0
      ? placeholder
      : selectedValues.length === 1
        ? selectedValues[0]
        : `${selectedValues.length} selected`;

  return (
    <div className="relative" ref={dropdownRef}>
      <label
        className={`block font-medium text-gray-700 dark:text-gray-300 ${compact ? 'text-xs mb-1' : 'text-sm mb-2'}`}
      >
        {label}
      </label>

      {/* Selected values display */}
      <button
        type="button"
        className={`w-full text-left border border-gray-300 dark:border-gray-600 rounded focus:outline-none focus:ring-1 focus:ring-green-500 focus:border-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 flex items-center justify-between ${compact ? 'px-2 py-1.5 text-xs' : 'px-3 py-2 text-sm'}`}
        onClick={() => setIsOpen(!isOpen)}
      >
        <span
          className={
            selectedValues.length > 0
              ? 'text-gray-900 dark:text-gray-100 truncate'
              : 'text-gray-400 dark:text-gray-500'
          }
        >
          {displayText}
        </span>
        <ChevronDownIcon
          className={`${compact ? 'w-3 h-3' : 'w-4 h-4'} text-gray-400 transition-transform flex-shrink-0 ml-1 ${isOpen ? 'rotate-180' : ''}`}
        />
      </button>

      {/* Dropdown */}
      {isOpen && (
        <div
          className={`absolute z-50 w-full mt-1 bg-white dark:bg-gray-700 border border-gray-300 dark:border-gray-600 rounded shadow-lg overflow-hidden flex flex-col ${compact ? 'max-h-56' : 'max-h-72'}`}
        >
          {/* Search input */}
          <div
            className={`${compact ? 'p-1.5' : 'p-2'} border-b border-gray-200 dark:border-gray-600`}
          >
            <div className="relative">
              <MagnifyingGlassIcon
                className={`absolute left-2 top-1/2 transform -translate-y-1/2 ${compact ? 'w-3 h-3' : 'w-4 h-4'} text-gray-400`}
              />
              <input
                ref={searchInputRef}
                type="text"
                className={`w-full border border-gray-300 dark:border-gray-600 rounded focus:outline-none focus:ring-1 focus:ring-green-500 focus:border-green-500 bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 placeholder-gray-500 dark:placeholder-gray-400 ${compact ? 'pl-6 pr-5 py-1 text-xs' : 'pl-8 pr-6 py-2 text-sm'}`}
                placeholder="Search..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
              {searchTerm && (
                <button
                  type="button"
                  className="absolute right-1 top-1/2 transform -translate-y-1/2"
                  onClick={() => setSearchTerm('')}
                >
                  <XMarkIcon
                    className={`${compact ? 'w-3 h-3' : 'w-4 h-4'} text-gray-400 hover:text-gray-600`}
                  />
                </button>
              )}
            </div>
          </div>

          {/* Control buttons */}
          <div
            className={`${compact ? 'px-1.5 py-1' : 'p-2'} border-b border-gray-200 dark:border-gray-600 flex justify-between`}
          >
            <button
              type="button"
              className={`${compact ? 'text-xs' : 'text-sm'} text-blue-600 dark:text-blue-400 hover:text-blue-800 dark:hover:text-blue-300 underline`}
              onClick={handleSelectAll}
            >
              {selectedValues.length === filteredOptions.length
                ? 'Deselect All'
                : 'Select All'}
            </button>
            <button
              type="button"
              className={`${compact ? 'text-xs' : 'text-sm'} text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-200 underline`}
              onClick={clearAll}
            >
              Clear All
            </button>
          </div>

          {/* Options list */}
          <div className={`${compact ? 'max-h-32' : 'h-48'} overflow-y-auto`}>
            {filteredOptions.length === 0 ? (
              <div
                className={`${compact ? 'px-2 py-1.5 text-xs' : 'px-3 py-2 text-sm'} text-gray-500 dark:text-gray-400 text-center`}
              >
                No options found
              </div>
            ) : (
              filteredOptions.map((option) => {
                const isSelected = selectedValues.includes(option);
                return (
                  <button
                    key={option}
                    type="button"
                    className={`w-full text-left hover:bg-gray-100 dark:hover:bg-gray-600 focus:outline-none focus:bg-gray-100 dark:focus:bg-gray-600 flex items-center ${compact ? 'px-2 py-1 text-xs' : 'px-3 py-2 text-sm'}`}
                    onClick={() => handleToggleOption(option)}
                  >
                    <input
                      type="checkbox"
                      checked={isSelected}
                      onChange={() => {}} // Handled by parent onClick
                      className={`${compact ? 'mr-1.5 w-3 h-3' : 'mr-2'} text-green-600 focus:ring-green-500 border-gray-300 dark:border-gray-600 rounded`}
                    />
                    <span
                      className={`flex-1 truncate ${isSelected ? 'font-medium text-green-700 dark:text-green-400' : 'text-gray-900 dark:text-gray-100'}`}
                    >
                      {option}
                    </span>
                  </button>
                );
              })
            )}
          </div>
        </div>
      )}
    </div>
  );
}

// Enhanced Data Table Component
interface EnhancedDataTableProps {
  data: any[];
  title: string;
  statusMessage?: string;
  statusColor: 'green' | 'blue' | 'gray';
}

function EnhancedDataTable({
  data,
  title,
  statusMessage,
  statusColor,
}: EnhancedDataTableProps) {
  const [sortColumn, setSortColumn] = useState<string | null>(null);
  const [sortDirection, setSortDirection] = useState<'asc' | 'desc'>('asc');
  const [filters, setFilters] = useState<Record<string, string[]>>({});
  const [showFilters, setShowFilters] = useState(false);

  const hasData = Array.isArray(data) && data.length > 0;

  // Define preferred column order
  const preferredColumnOrder = [
    'source_scope',
    'source_state',
    'source_event',
    'target_scope',
    'target_state',
    'target_event',
    'step_number',
    'partition_value',
    'source_user_count',
    'target_user_count',
    'time_spent_seconds',
    'source_session_count',
    'target_session_count',
    'conversion_user_count',
    'conversion_session_count',
  ];

  const orderedHeaders = React.useMemo(() => {
    if (!hasData) {
      return [];
    }

    const allKeys = Object.keys(data[0]);
    return [
      ...preferredColumnOrder.filter((col) => allKeys.includes(col)),
      ...allKeys.filter((col) => !preferredColumnOrder.includes(col)),
    ];
  }, [data, hasData]);

  // Extract unique values for each filterable column
  const getUniqueValues = React.useCallback(
    (column: string): string[] => {
      if (!hasData) {
        return [];
      }

      const values = data
        .map((row) => row[column])
        .filter((val) => val != null && val !== '')
        .map((val) => String(val));
      return [...new Set(values)].sort();
    },
    [data, hasData],
  );

  // Filter the data based on current filters
  const filteredData = React.useMemo(() => {
    if (!hasData) {
      return [];
    }

    return data.filter((row) =>
      Object.entries(filters).every(([column, filterValues]) => {
        if (!filterValues || filterValues.length === 0) return true;
        const cellValue = row[column];
        if (cellValue == null) return false;
        return filterValues.includes(String(cellValue));
      }),
    );
  }, [data, filters, hasData]);

  // Sort the filtered data
  const sortedData = React.useMemo(() => {
    if (!hasData || !sortColumn) return filteredData;

    return [...filteredData].sort((a, b) => {
      const aVal = a[sortColumn];
      const bVal = b[sortColumn];

      if (aVal == null && bVal == null) return 0;
      if (aVal == null) return 1;
      if (bVal == null) return -1;

      // Try to convert to numbers for proper numeric sorting
      const aNum = Number(aVal);
      const bNum = Number(bVal);

      if (!Number.isNaN(aNum) && !Number.isNaN(bNum)) {
        return sortDirection === 'asc' ? aNum - bNum : bNum - aNum;
      }

      // String comparison
      const aStr = String(aVal).toLowerCase();
      const bStr = String(bVal).toLowerCase();

      if (sortDirection === 'asc') {
        return aStr.localeCompare(bStr);
      }

      return bStr.localeCompare(aStr);
    });
  }, [filteredData, hasData, sortColumn, sortDirection]);

  if (!hasData) {
    return (
      <div className="bg-gray-50 dark:bg-gray-800/50 border border-gray-200 dark:border-gray-600 rounded-lg p-4">
        <div className="flex items-center">
          <span className="text-gray-600 dark:text-gray-300">
            No data available
          </span>
        </div>
      </div>
    );
  }

  const handleSort = (column: string) => {
    if (sortColumn === column) {
      setSortDirection(sortDirection === 'asc' ? 'desc' : 'asc');
    } else {
      setSortColumn(column);
      setSortDirection('asc');
    }
  };

  const handleFilterChange = (column: string, selectedValues: string[]) => {
    setFilters((prev) => ({
      ...prev,
      [column]: selectedValues,
    }));
  };

  const clearFilters = () => {
    setFilters({});
  };

  const copyToClipboard = async () => {
    try {
      // Create TSV (Tab-Separated Values) content for better spreadsheet compatibility
      const headers = orderedHeaders.join('\t');
      const rows = sortedData
        .map((row) =>
          orderedHeaders
            .map((header) => {
              const value = row[header];
              if (value == null) return '';
              const stringValue = String(value);
              // Replace tabs and newlines to prevent breaking the TSV format
              return stringValue
                .replace(/\t/g, ' ')
                .replace(/\n/g, ' ')
                .replace(/\r/g, '');
            })
            .join('\t'),
        )
        .join('\n');

      const tsvContent = `${headers}\n${rows}`;

      await navigator.clipboard.writeText(tsvContent);

      // Show temporary success message
      const button = document.getElementById('copy-table-btn');
      if (button) {
        const originalText = button.textContent;
        button.textContent = '✓ Copied!';
        button.classList.add('bg-green-600', 'text-white');
        setTimeout(() => {
          button.textContent = originalText;
          button.classList.remove('bg-green-600', 'text-white');
        }, 2000);
      }
    } catch (err) {
      console.error('Failed to copy to clipboard:', err);
      alert('Failed to copy data to clipboard');
    }
  };

  const colorClasses = {
    green: {
      bg: 'bg-green-50 dark:bg-green-900/20',
      border: 'border-green-200 dark:border-green-800',
      text: 'text-green-800 dark:text-green-200',
    },
    blue: {
      bg: 'bg-blue-50 dark:bg-blue-900/20',
      border: 'border-blue-200 dark:border-blue-800',
      text: 'text-blue-800 dark:text-blue-200',
    },
    gray: {
      bg: 'bg-gray-50 dark:bg-gray-800/50',
      border: 'border-gray-200 dark:border-gray-600',
      text: 'text-gray-800 dark:text-gray-100',
    },
  };
  const colors = colorClasses[statusColor];

  // Filterable columns
  const filterableColumns = [
    'partition_value',
    'source_scope',
    'source_state',
    'source_event',
    'target_scope',
    'target_state',
    'target_event',
  ];

  return (
    <div className="space-y-4">
      {/* Header with status and controls */}
      <div className={`${colors.bg} ${colors.border} border rounded-lg p-4`}>
        <div className="flex items-center justify-between mb-2">
          <span className={`${colors.text} font-medium`}>{title}</span>
          <div className="flex items-center space-x-2">
            <span
              className={`text-xs ${colors.text} bg-white dark:bg-gray-700 px-2 py-1 rounded`}
            >
              {sortedData.length} rows (filtered)
            </span>
            <span
              className={`text-xs ${colors.text} bg-white dark:bg-gray-700 px-2 py-1 rounded`}
            >
              {orderedHeaders.length} columns
            </span>
            <button
              id="copy-table-btn"
              onClick={copyToClipboard}
              className="flex items-center px-3 py-1 text-xs bg-white dark:bg-gray-700 border border-gray-300 dark:border-gray-600 rounded hover:bg-gray-50 dark:hover:bg-gray-600 transition-colors"
              title="Copy table data (paste directly into spreadsheets)"
            >
              <DocumentTextIcon className="w-4 h-4 mr-1" />
              Copy Data
            </button>
            <button
              onClick={() => setShowFilters(!showFilters)}
              className={`flex items-center px-3 py-1 text-xs border rounded transition-colors ${
                showFilters
                  ? 'bg-blue-100 dark:bg-blue-900/30 border-blue-300 dark:border-blue-600 text-blue-700 dark:text-blue-300'
                  : 'bg-white dark:bg-gray-700 border-gray-300 dark:border-gray-600 hover:bg-gray-50 dark:hover:bg-gray-600'
              }`}
            >
              <AdjustmentsHorizontalIcon className="w-4 h-4 mr-1" />
              Filter
            </button>
          </div>
        </div>
        {statusMessage && (
          <small
            className={`${colors.text.replace('800', '600').replace('100', '300')}`}
          >
            {statusMessage}
          </small>
        )}
      </div>

      {/* Filter Controls */}
      {showFilters && (
        <div className="bg-gray-50 dark:bg-gray-800/50 border border-gray-200 dark:border-gray-600 rounded-lg p-4">
          <div className="flex items-center justify-between mb-3">
            <h6 className="font-medium text-gray-800 dark:text-gray-200">
              Filter Data
            </h6>
            <button
              onClick={clearFilters}
              className="text-xs text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-200 underline"
            >
              Clear All
            </button>
          </div>
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3">
            {filterableColumns
              .filter((col) => orderedHeaders.includes(col))
              .map((column) => (
                <MultiSelectDropdown
                  key={column}
                  options={getUniqueValues(column)}
                  selectedValues={filters[column] || []}
                  onChange={(selectedValues) =>
                    handleFilterChange(column, selectedValues)
                  }
                  label={column
                    .replace(/_/g, ' ')
                    .replace(/\b\w/g, (l) => l.toUpperCase())}
                  placeholder="Select values..."
                />
              ))}
          </div>
        </div>
      )}

      {/* Table */}
      <div className="overflow-x-auto rounded-lg border border-gray-200 dark:border-gray-600">
        <table className="min-w-full table-auto">
          <thead className="bg-gray-50 dark:bg-gray-700">
            <tr>
              {orderedHeaders.map((header) => (
                <th
                  key={header}
                  onClick={() => handleSort(header)}
                  className="px-3 py-2 text-left text-xs font-medium text-gray-500 dark:text-gray-300 uppercase border-b border-gray-200 dark:border-gray-600 cursor-pointer hover:bg-gray-100 dark:hover:bg-gray-600 select-none transition-colors"
                >
                  <div className="flex items-center space-x-1">
                    <span>{header.replace(/_/g, ' ')}</span>
                    <span
                      className={
                        sortColumn === header
                          ? 'text-green-600 dark:text-green-400'
                          : 'text-gray-400 dark:text-gray-500'
                      }
                    >
                      {sortColumn === header
                        ? sortDirection === 'asc'
                          ? '↑'
                          : '↓'
                        : '↕'}
                    </span>
                  </div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-200 dark:divide-gray-600 bg-white dark:bg-gray-800">
            {sortedData.slice(0, 100).map((row, index) => (
              <tr
                key={index}
                className="hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
              >
                {orderedHeaders.map((header) => {
                  const value = row[header];
                  const displayValue =
                    value !== null && value !== undefined ? String(value) : '';
                  return (
                    <td
                      key={header}
                      className="px-3 py-2 text-sm text-gray-900 dark:text-gray-100 border-b border-gray-200 dark:border-gray-600"
                      title={displayValue}
                    >
                      {displayValue}
                    </td>
                  );
                })}
              </tr>
            ))}
            {sortedData.length > 100 && (
              <tr>
                <td
                  colSpan={orderedHeaders.length}
                  className="px-3 py-2 text-center text-sm text-gray-500 dark:text-gray-400 border-b border-gray-200 dark:border-gray-600"
                >
                  ... and {sortedData.length - 100} more rows (showing first
                  100)
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// Declare Plotly as a global variable for TypeScript
declare global {
  interface Window {
    Plotly: any;
  }
}

// Removed Plotly-based side-by-side component - now using D3

// Types for Funnelytics
interface StateEventOption {
  stateName: string;
  eventName: string;
  scope: string;
  scopeName: string;
  eventWhere?: string;
}

interface FunnelStep {
  id: string;
  // Old format (for backward compatibility)
  sourceScope?: string;
  sourceScopeName?: string;
  sourceStateName?: string;
  sourceEventName?: string;
  sourceEventParam?: string;
  sourceEventWhere?: string; // WHERE clause for source event (FUN-51)
  targetScope?: string;
  targetScopeName?: string;
  targetStateName?: string;
  targetEventName?: string;
  targetEventParam?: string;
  targetEventWhere?: string; // WHERE clause for target event (FUN-51)
  // New format (multi-state-event selection)
  sourceEvents?: StateEventOption[];
  targetEvents?: StateEventOption[];
}

interface QueryHistoryItem {
  id: string;
  title: string;
  subtitle: string;
  status: 'completed' | 'running' | 'error';
  tags: string[];
  results: string;
  timestamp: string;
  // Store query parameters for loading (optional for backward compatibility)
  queryParams?: {
    startDate: string;
    endDate: string;
    countryCode: string[];
    cityName: string[];
    osType: string[];
    analysisPrompt: string;
    funnelSteps: FunnelStep[];
    metric?: string;
    customMetricExpression?: string;
    customMetricLabel?: string;
    selectedTable?: string;
    customTableConfig?: {
      table_name: string;
      user_id_expr: string;
      session_id_expr: string;
      timestamp_expr: string;
      date_partition_expr: string;
      scope_expr: string;
      state_expr: string;
      event_expr: string;
      city_id_expr: string;
      ost_expr?: string;
    };
  };
  // Store response data
  visualization?: string;
  insights?: string;
  // Database analysis ID for complete state restoration
  analysis_id?: string | null;
  // Raw query results for consistent table formatting
  raw_query_results?: any[] | null;
  // Whether this analysis has been published/shared
  is_shared?: boolean;
}

// Complete scope options from original Funnelytics (388+ options)
// Organized by service type for better usability
const SCOPE_OPTIONS = [
  // PAX (Passenger app) - Complete list from original Funnelytics
  'pax.track.acknowledge',
  'pax.track.ads',
  'pax.track.affiliate',
  'pax.track.app',
  'pax.track.atom',
  'pax.track.auth',
  'pax.track.auto',
  'pax.track.booking',
  'pax.track.bundle_builder_expand',
  'pax.track.bundle_builder_select',
  'pax.track.bundle_builder_shown',
  'pax.track.carboncentre',
  'pax.track.categorytile',
  'pax.track.compliance',
  'pax.track.cx',
  'pax.track.cx_update_icon_failed',
  'pax.track.dg',
  'pax.track.dietary_preferences_clicked',
  'pax.track.dna',
  'pax.track.dna_promoattribution',
  'pax.track.enterprise',
  'pax.track.express',
  'pax.track.feed',
  'pax.track.feed3',
  'pax.track.food',
  'pax.track.food_business',
  'pax.track.forceupdateallvariablesevent',
  'pax.track.fundsflow',
  'pax.track.gaming_credits',
  'pax.track.gea',
  'pax.track.geo',
  'pax.track.gps',
  'pax.track.grab_messaging',
  'pax.track.grabmap',
  'pax.track.grabpay',
  'pax.track.grabmart',
  'pax.track.homegrown',
  'pax.track.insurance_business',
  'pax.track.leanplum',
  'pax.track.lending_business',
  'pax.track.local_life',
  'pax.track.loyalty',
  'pax.track.mart',
  'pax.track.mart_business',
  'pax.track.miniapp',
  'pax.track.mp',
  'pax.track.nk',
  'pax.track.payments',
  'pax.track.paymentsdk',
  'pax.track.paysdk',
  'pax.track.pb',
  'pax.track.pk',
  'pax.track.platform',
  'pax.track.promo_code_removed',
  'pax.track.rewards',
  'pax.track.risk',
  'pax.track.rk',
  'pax.track.rtc',
  'pax.track.scribe',
  'pax.track.scribe_error',
  'pax.track.scribe_getvariable',
  'pax.track.select_spot',
  'pax.track.service_remove',
  'pax.track.service_select',
  'pax.track.session',
  'pax.track.socket',
  'pax.track.tis',
  'pax.track.topup',
  'pax.track.transport',
  'pax.track.transport_business',
  'pax.track.transportpaxviz',
  'pax.track.ugc',
  'pax.track.unallocated_quick_ab',
  'pax.track.update_now',
  'pax.track.update_popup',
  'pax.track.web3',

  // DAX (Driver app) - Complete list from original Funnelytics
  'dax.track.app',
  'dax.track.auth',
  'dax.track.cbs',
  'dax.track.core',
  'dax.track.cx',
  'dax.track.delvsdk',
  'dax.track.deliveries',
  'dax.track.dx',
  'dax.track.econs',
  'dax.track.express',
  'dax.track.feed',
  'dax.track.food',
  'dax.track.forceupdateallvariablesevent',
  'dax.track.geo',
  'dax.track.grab_messaging',
  'dax.track.homegrown',
  'dax.track.intransit',
  'dax.track.jobboard',
  'dax.track.leanplum',
  'dax.track.lending_business',
  'dax.track.mp',
  'dax.track.nk',
  'dax.track.payments',
  'dax.track.rtc',
  'dax.track.rum',
  'dax.track.scribe',
  'dax.track.scribe_error',
  'dax.track.scribe_getvariable',
  'dax.track.security',
  'dax.track.tis',
  'dax.track.transport',

  // MEX (Merchant/Partner app)
  'mex.track.app',
  'mex.track.cx',
  'mex.track.deliveries',
  'mex.track.info',
  'mex.track.lending',
  'mex.track.mp',
  'mex.track.scribe',
  'mex.track.rtc',

  // DAX Logs & Services
  'dax.logs.warn',
  'dax.logs.error',
  'dax.logs.critical',
  'dax-rate-trip',
  'dax-alloc-pref',
  'dax-history',
  'dax-tpth',
  'dax-statements',
  'daxapi',
  'dax_coach.track.web',

  // MEX Additional Services
  'mex.logs.critical',
  'mex.logs.error',
  'mex.track.grabkios',
  'mex.track.nk',
  'mex.track.paysdk',
  'mex.track.volume_up',
  'mex.track.scribe_getvariable',

  // Core services
  'arc',
  'bookings-api',
  'arc.mexaiassistanttracker',
  'bs',
  'cancellah',
  'chronos',
  'catan',
  'chope-b2c.track.web',
  'oauth-iam.track.web',
  'coban.track.web',
  'dap',
  'comms.track.web',
  'codeless-portal.track.web',
  'concierge-web.track.web',
  'catalog.m41.instrumentation',
  'catalog.menu.translation.not_found_entity_tracker',

  // Developer & Admin Tools
  'data-explorer.track.web',
  'dexter-api',
  'doc-updater-frontend.track.web',
  'experimentation-portal.track.web',
  'driver-profiles',
  'flashviz.track.web',

  // Express & Delivery Services
  'express.track.web',
  'express-home.track.web',
  'express-tracking.track.web',

  // Food Services
  'food.track.web',
  'food-dataservice',
  'foodmaxapi',
  'foodordermanager',
  'fooddeliverytaskpool',
  'food-pax-api',
  'foodpartnerapi.ordernotificationdelivery',
  'foodpartnerapi.partner.apidata',
  'flight-api',

  // GFB & Portal Services
  'gfb-registration.track.web',
  'fop.track.web',
  'gamma.track.web',
  'gfbportal.track.web',
  'fulfilment-tooling.track.web',
  'goblin',

  // Enterprise Core Services
  'grab-fare',
  'grab-id',
  'grab-safety',
  'grabai.track.web',
  'grab360.track.web',
  'grabgifts.track.web',
  'grabcom.track.web',
  'growth_sandbox',

  // Web Portals & Tools
  'helpcenter.track.web',
  'helix.track.web',
  'gxs.track.scribe_error',
  'heatmaps',
  'insurance_dax.track.web',
  'insurance_mex.track.web',
  'insurance_pax.track.web',

  // Business & Partner Tools
  'incentives',
  'kampung',
  'karta-vision.track.web',
  'kudo.track.app',
  'kudo.track.info',
  'kudo.track.scribe',
  'jaya-dax-app.track.web',
  'marketplace',
  'mart-api',
  'mart-web.track.web',
  'merlin',
  'mex-onboarding.track.web',
  'mex-mobile-web.track.web',
  'mex-supplier.track.web',
  'message-center-webview.track.web',
  'midas.track.web',
  'morpheus',
  'mrc.track.web',

  // MoveIt Complete Services
  'moveitpax.track.transport',
  'moveitpax.track.cx',
  'moveitpax.track.rtc',
  'moveitpax.track.scribe',
  'moveitpax.logs.error',
  'moveitpax.track.tis',
  'moveitpax.track.app',
  'moveitpax.track.geo',
  'nudges.mextriggeredrecommendation',

  // Offers & Rewards
  'offers',
  'nuwa',
  'one-de.track.web',
  'orca.track.web',
  'ota.track.event',

  // PAX Logs
  'pax.logs.debug',
  'pax.logs.critical',
  'pax.logs.error',
  'pax.logs.payment',
  'pax.logs.info',
  'pax.logs.warn',

  // Payment Services
  'paysi-hermes',
  'paysi-agent',
  'paysuite-hpp.track.web',
  'paysi-web',
  'phoenix.track.web',
  'photon',
  'poi-heuristic',
  'persona-portal-be',
  'pos.track.info',
  'pos.track.scribe',

  // Registration & Onboarding
  'reboarding.track.web',
  'porta-ui.track.web',
  'register.track.web',
  'reward-targeting',
  'rewards',
  'rides-api',
  'rudra',

  // Safety & Security
  'safety-soteria',
  'safety.track.web',
  'scribe-portal.track.web',
  'shencha',
  'segp.track.web',
  'scribe.ping',
  'stellar.track.web',

  // Task & Transport Management
  'taskmanager.track.web',
  'tex.logs.critical',
  'tex.track.scribe',
  'tex.track.event',
  'themis',
  'tolong',
  'ticketing',
  'transport-comms',
  'transport-partner-api',
  'trustengine',
  'troy-portal.track.web',

  // Utility & Infrastructure
  'ucm',
  'ump.track.web',
  'uno',
  'x-planner',
  'xsdk',
  'zeus.track.web',
  'weblogin.track.web',
  'wheels.track.leanplum',
];

// Source table options for BYOQ
const TABLE_OPTIONS: Array<{
  value: string;
  label: string;
  disabled?: boolean;
}> = [
  { value: 'grab_x.track_events_v2', label: 'grab_x.track_events_v2' },
  // { value: "ocd_adw.f_food_clickstream_event", label: "ocd_adw.f_food_clickstream_event" },
  // { value: "ocd_adw.f_transport_clickstream_event", label: "ocd_adw.f_transport_clickstream_event" },
  // { value: "ocd_adw.f_mex_app_clickstream_event", label: "ocd_adw.f_mex_app_clickstream_event" },
  // { value: "ocd_adw.f_cx_clickstream_event", label: "ocd_adw.f_cx_clickstream_event" },
  // { value: "ocd_adw.f_food_omni_clickstream_event", label: "ocd_adw.f_food_omni_clickstream_event" },
  { value: 'x_moveit.track_events_v2', label: 'x_moveit.track_events_v2' },
  { value: 'custom', label: 'Custom Table (Advanced Users)' },
];

const COUNTRY_OPTIONS = [
  { value: '', label: 'All Countries' },
  { value: 'SG', label: 'Singapore (SG)' },
  { value: 'PH', label: 'Philippines (PH)' },
  { value: 'MY', label: 'Malaysia (MY)' },
  { value: 'VN', label: 'Vietnam (VN)' },
  { value: 'ID', label: 'Indonesia (ID)' },
  { value: 'TH', label: 'Thailand (TH)' },
  { value: 'MM', label: 'Myanmar (MM)' },
  { value: 'KH', label: 'Cambodia (KH)' },
];

const OS_OPTIONS = [
  { value: '', label: 'All Platforms' },
  { value: 'android', label: 'Android' },
  { value: 'ios', label: 'iOS' },
  { value: 'windows', label: 'Windows' },
  { value: 'os x', label: 'OS X' },
  { value: 'linux', label: 'Linux' },
  { value: 'chrome os', label: 'Chrome OS' },
];

// Helper function to get API URL (available for all components)
const getFunnelyticsApiUrl = (endpoint: string): string => {
  if (getBaseUrl()) {
    return `${getBaseUrl()}${endpoint}`;
  }
  return endpoint; // Fallback for local development
};

// Searchable Select Component (similar to Select2) - for static options
interface SearchableSelectProps {
  options: string[];
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  className?: string;
  id?: string;
}

function SearchableSelect({
  options,
  value,
  onChange,
  placeholder = 'Select option',
  className = '',
  id,
}: SearchableSelectProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const [filteredOptions, setFilteredOptions] = useState(options);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);

  // Filter options based on search term
  useEffect(() => {
    if (!searchTerm) {
      setFilteredOptions(options);
    } else {
      const filtered = options.filter((option) =>
        option.toLowerCase().includes(searchTerm.toLowerCase()),
      );
      setFilteredOptions(filtered);
    }
  }, [searchTerm, options]);

  // Close dropdown when clicking outside
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (
        dropdownRef.current &&
        !dropdownRef.current.contains(event.target as Node)
      ) {
        setIsOpen(false);
        setSearchTerm('');
      }
    }

    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  // Focus search input when dropdown opens
  useEffect(() => {
    if (isOpen && searchInputRef.current) {
      searchInputRef.current.focus();
    }
  }, [isOpen]);

  const handleSelect = (option: string) => {
    onChange(option);
    setIsOpen(false);
    setSearchTerm('');
  };

  const displayValue = value || placeholder;

  return (
    <div className={`relative ${className}`} ref={dropdownRef}>
      {/* Selected value display */}
      <button
        id={id}
        type="button"
        className="w-full px-3 py-2 text-left border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 flex items-center justify-between"
        onClick={() => setIsOpen(!isOpen)}
      >
        <span
          className={
            value
              ? 'text-gray-900 dark:text-gray-100'
              : 'text-gray-400 dark:text-gray-500'
          }
        >
          {displayValue}
        </span>
        <ChevronDownIcon
          className={`w-4 h-4 text-gray-400 transition-transform ${isOpen ? 'rotate-180' : ''}`}
        />
      </button>

      {/* Dropdown */}
      {isOpen && (
        <div className="absolute z-50 w-full mt-1 bg-white dark:bg-gray-700 border border-gray-300 dark:border-gray-600 rounded-md shadow-lg">
          {/* Search input */}
          <div className="p-2 border-b border-gray-200 dark:border-gray-600">
            <div className="relative">
              <MagnifyingGlassIcon className="absolute left-3 top-1/2 transform -translate-y-1/2 w-4 h-4 text-gray-400" />
              <input
                ref={searchInputRef}
                type="text"
                className="w-full pl-10 pr-8 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-green-500 bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 placeholder-gray-500 dark:placeholder-gray-400"
                placeholder="Search options..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
              {searchTerm && (
                <button
                  type="button"
                  className="absolute right-2 top-1/2 transform -translate-y-1/2"
                  onClick={() => setSearchTerm('')}
                >
                  <XMarkIcon className="w-4 h-4 text-gray-400 hover:text-gray-600" />
                </button>
              )}
            </div>
          </div>

          {/* Options list */}
          <div className="max-h-60 overflow-y-auto">
            {filteredOptions.length === 0 ? (
              <div className="px-3 py-2 text-sm text-gray-500 dark:text-gray-400 text-center">
                No options found
              </div>
            ) : (
              filteredOptions.map((option) => (
                <button
                  key={option}
                  type="button"
                  className={`w-full px-3 py-2 text-left text-sm hover:bg-gray-100 dark:hover:bg-gray-600 focus:outline-none focus:bg-gray-100 dark:focus:bg-gray-600 ${
                    value === option
                      ? 'bg-green-50 dark:bg-green-900/20 text-green-700 dark:text-green-400 font-medium'
                      : 'text-gray-900 dark:text-gray-100'
                  }`}
                  onClick={() => handleSelect(option)}
                >
                  {option}
                </button>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}

// State Select Component - fetches screens from unfold-be API (used for both source and target)
interface ScreenOption {
  name: string;
  coverage: string[];
  eventCount: number;
  stateKey?: string;
}

interface StateSelectProps {
  value: string;
  onChange: (value: string) => void;
  onStateKeyChange?: (stateKey: string) => void;
  placeholder?: string;
  className?: string;
  id?: string;
  environment?: 'stg' | 'prd';
  appType?: 'dax' | 'pax' | 'mex';
}

function StateSelect({
  value,
  onChange,
  onStateKeyChange,
  placeholder = 'Search for state...',
  className = '',
  id,
  environment = 'stg',
  appType = 'pax',
}: StateSelectProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const [options, setOptions] = useState<ScreenOption[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const timeoutRef = useRef<NodeJS.Timeout>();

  // Debounced API call
  useEffect(() => {
    if (timeoutRef.current) {
      clearTimeout(timeoutRef.current);
    }

    const trimmedSearch = searchTerm.trim();

    if (!trimmedSearch) {
      setOptions([]);
      setIsLoading(false);
      setError(null);
    } else {
      timeoutRef.current = setTimeout(async () => {
        setIsLoading(true);
        setError(null);

        try {
          const params = new URLSearchParams({
            search_term: trimmedSearch,
            app_type: appType,
            limit: '50',
          });

          const response = await fetch(
            `${getFunnelyticsApiUrl('/api/funnelytics/unfold-screens')}?${params}`,
            {
              headers: {
                accept: 'application/json',
              },
              credentials: 'include',
            },
          );

          if (!response.ok) {
            throw new Error(`Backend API error: ${response.status}`);
          }

          const data = await response.json();

          if (data.error) {
            throw new Error(data.error);
          }

          if (data.states && Array.isArray(data.states)) {
            // Map the v2/states API response to our expected format
            const normalizedStates = data.states.map((state: any) => ({
              name: state.stateName || state.name || 'Unknown',
              coverage: state.coverage
                ? Array.isArray(state.coverage)
                  ? state.coverage
                  : [state.coverage]
                : [state.channel || 'mobile'],
              eventCount: state.eventCount || 0,
              stateKey:
                state.stateKey ||
                `${state.channel || 'mobile'}:${state.appType || 'pax'}:${state.stateName || state.name || 'Unknown'}`,
            }));
            setOptions(normalizedStates);
          } else {
            setOptions([]);
          }
        } catch (err) {
          console.error('Error fetching states:', err);
          setError(
            err instanceof Error ? err.message : 'Failed to fetch states',
          );
          setOptions([]);
        } finally {
          setIsLoading(false);
        }
      }, 300);
    }

    return () => {
      if (timeoutRef.current) {
        clearTimeout(timeoutRef.current);
        timeoutRef.current = undefined;
      }
    };
  }, [searchTerm, environment, appType]);

  // Close dropdown when clicking outside
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (
        dropdownRef.current &&
        !dropdownRef.current.contains(event.target as Node)
      ) {
        setIsOpen(false);
      }
    }

    document.addEventListener('mousedown', handleClickOutside);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, []);

  // Focus search input when dropdown opens
  useEffect(() => {
    if (isOpen && searchInputRef.current) {
      searchInputRef.current.focus();
    }
  }, [isOpen]);

  const handleSelect = (screen: ScreenOption) => {
    onChange(screen.name);
    if (onStateKeyChange && screen.stateKey) {
      onStateKeyChange(screen.stateKey);
    }
    setIsOpen(false);
    setSearchTerm('');
  };

  const displayValue = value || placeholder;

  return (
    <div className={`relative ${className}`} ref={dropdownRef}>
      {/* Selected value display */}
      <button
        id={id}
        type="button"
        className="w-full px-3 py-2 text-left border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 flex items-center justify-between"
        onClick={() => setIsOpen(!isOpen)}
      >
        <span
          className={
            value
              ? 'text-gray-900 dark:text-gray-100'
              : 'text-gray-400 dark:text-gray-500'
          }
        >
          {displayValue}
        </span>
        <ChevronDownIcon className="w-5 h-5 text-gray-400" />
      </button>

      {/* Dropdown content */}
      {isOpen && (
        <div className="absolute z-50 w-full mt-1 bg-white dark:bg-gray-800 border border-gray-300 dark:border-gray-600 rounded-md shadow-lg">
          {/* Search input */}
          <div className="p-2 border-b border-gray-200 dark:border-gray-600">
            <div className="relative">
              <MagnifyingGlassIcon className="absolute left-3 top-1/2 transform -translate-y-1/2 w-4 h-4 text-gray-400" />
              <input
                ref={searchInputRef}
                type="text"
                className="w-full pl-10 pr-8 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-green-500 bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 placeholder-gray-500 dark:placeholder-gray-400"
                placeholder="Search states..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
              {searchTerm && (
                <button
                  type="button"
                  className="absolute right-2 top-1/2 transform -translate-y-1/2"
                  onClick={() => setSearchTerm('')}
                >
                  <XMarkIcon className="w-4 h-4 text-gray-400 hover:text-gray-600" />
                </button>
              )}
            </div>
          </div>

          {/* Options list */}
          <div className="max-h-60 overflow-y-auto">
            {error ? (
              <div className="px-3 py-2 text-sm text-red-500 text-center">
                Error: {error}
              </div>
            ) : !searchTerm.trim() ? (
              <div className="px-3 py-2 text-sm text-gray-500 dark:text-gray-400 text-center">
                Type to search states...
              </div>
            ) : isLoading ? (
              <div className="px-3 py-2 text-sm text-gray-500 dark:text-gray-400 text-center flex items-center justify-center">
                <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-green-500 mr-2"></div>
                Searching...
              </div>
            ) : options.length === 0 ? (
              <div className="px-3 py-2 text-sm text-gray-500 dark:text-gray-400 text-center">
                No states found for "{searchTerm}"
              </div>
            ) : (
              options.map((screen) => (
                <button
                  key={screen.name}
                  type="button"
                  className={`w-full px-3 py-2 text-left text-sm hover:bg-gray-100 dark:hover:bg-gray-600 focus:outline-none focus:bg-gray-100 dark:focus:bg-gray-600 ${
                    value === screen.name
                      ? 'bg-green-50 dark:bg-green-900/20 text-green-700 dark:text-green-400 font-medium'
                      : 'text-gray-900 dark:text-gray-100'
                  }`}
                  onClick={() => handleSelect(screen)}
                >
                  <div className="flex flex-col">
                    <span className="font-medium">{screen.name}</span>
                    <span className="text-xs text-gray-500 dark:text-gray-400">
                      {screen.eventCount || 0} events •{' '}
                      {screen.coverage && Array.isArray(screen.coverage)
                        ? screen.coverage.join(', ')
                        : 'No coverage data'}
                    </span>
                  </div>
                </button>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}

// Dynamic Event Search Component for unfold-be API
interface EventOption {
  eventKey: string;
  eventName: string;
  stateName?: string;
  scope: string;
  appType: string;
  channel: string;
}

interface DynamicEventSearchSelectProps {
  value: string;
  onChange: (value: string) => void;
  onEventSelect?: (event: EventOption) => void;
  placeholder?: string;
  className?: string;
  id?: string;
  environment?: 'stg' | 'prd';
  channel?: 'mobile' | 'web';
  appType?: 'dax' | 'pax' | 'mex' | 'all';
  state?: string;
}

function DynamicEventSearchSelect({
  value,
  onChange,
  onEventSelect,
  placeholder = 'Search events...',
  className = '',
  id,
  environment = 'stg',
  channel = 'mobile',
  appType = 'pax',
  state,
}: DynamicEventSearchSelectProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const [options, setOptions] = useState<EventOption[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const timeoutRef = useRef<NodeJS.Timeout>();

  // Debounced API call
  useEffect(() => {
    if (timeoutRef.current) {
      clearTimeout(timeoutRef.current);
    }

    const trimmedSearch = searchTerm.trim();
    const shouldQuery = trimmedSearch || state;

    if (!shouldQuery) {
      setOptions([]);
      setIsLoading(false);
      setError(null);
    } else {
      // If we have a state but no search term, load all events for that state immediately
      // If we have a search term, debounce the search
      const delay = !trimmedSearch && state ? 0 : 300;

      timeoutRef.current = setTimeout(async () => {
        setIsLoading(true);
        setError(null);

        try {
          // Use the backend proxy endpoint instead of calling unfold-be directly
          const params = new URLSearchParams({
            environment,
            channel,
            limit: '50',
          });

          if (trimmedSearch) {
            params.append('search_term', trimmedSearch);
          }

          if (appType && appType !== 'all') {
            params.append('app_type', appType);
          }

          if (state) {
            params.append('state', state);
          }

          const response = await fetch(
            `${getFunnelyticsApiUrl('/api/funnelytics/unfold-events')}?${params}`,
            {
              headers: {
                accept: 'application/json',
              },
              credentials: 'include', // Include auth cookies
            },
          );

          if (!response.ok) {
            throw new Error(`Backend API error: ${response.status}`);
          }

          const data = await response.json();

          // Check for error in response
          if (data.error) {
            throw new Error(data.error);
          }

          if (data.events && Array.isArray(data.events)) {
            const eventOptions: EventOption[] = data.events.map(
              (event: any) => ({
                eventKey: event.eventKey,
                eventName: event.eventName,
                stateName: event.stateName,
                scope: event.scope,
                appType: event.appType,
                channel: event.channel,
              }),
            );

            setOptions(eventOptions);
          } else {
            setOptions([]);
          }
        } catch (err) {
          console.error('Error fetching events:', err);
          setError(
            err instanceof Error ? err.message : 'Failed to fetch events',
          );
          setOptions([]);
        } finally {
          setIsLoading(false);
        }
      }, delay);
    }

    return () => {
      if (timeoutRef.current) {
        clearTimeout(timeoutRef.current);
        timeoutRef.current = undefined;
      }
    };
  }, [searchTerm, environment, channel, appType, state]);

  // Close dropdown when clicking outside
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (
        dropdownRef.current &&
        !dropdownRef.current.contains(event.target as Node)
      ) {
        setIsOpen(false);
        setSearchTerm('');
      }
    }

    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  // Focus search input when dropdown opens
  useEffect(() => {
    if (isOpen && searchInputRef.current) {
      searchInputRef.current.focus();
    }
  }, [isOpen]);

  // Auto-open dropdown when events are loaded for a state (without search)
  useEffect(() => {
    if (state && !searchTerm.trim() && options.length > 0 && !isLoading) {
      setIsOpen(true);
    }
  }, [state, searchTerm, options.length, isLoading]);

  const handleSelect = (event: EventOption) => {
    // Always use eventName as the selected value
    const selectedValue = event.eventName;

    onChange(selectedValue);
    onEventSelect?.(event);
    setIsOpen(false);
    setSearchTerm('');
  };

  const displayValue = value || placeholder;

  // Get unique events by eventKey for display
  const getUniqueOptions = (events: EventOption[]) => {
    const seen = new Set();
    return events.filter((event) => {
      const key = event.eventKey;

      if (seen.has(key) || !key) {
        return false;
      }
      seen.add(key);
      return true;
    });
  };

  const uniqueOptions = getUniqueOptions(options);

  return (
    <div className={`relative ${className}`} ref={dropdownRef}>
      {/* Selected value display */}
      <button
        id={id}
        type="button"
        className="w-full px-3 py-2 text-left border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 flex items-center justify-between"
        onClick={() => setIsOpen(!isOpen)}
      >
        <span
          className={
            value
              ? 'text-gray-900 dark:text-gray-100'
              : 'text-gray-400 dark:text-gray-500'
          }
        >
          {displayValue}
        </span>
        <div className="flex items-center space-x-2">
          {isLoading && (
            <div className="animate-spin rounded-full h-3 w-3 border-b-2 border-green-500"></div>
          )}
          <ChevronDownIcon
            className={`w-4 h-4 text-gray-400 transition-transform ${isOpen ? 'rotate-180' : ''}`}
          />
        </div>
      </button>

      {/* Dropdown */}
      {isOpen && (
        <div className="absolute z-50 w-full mt-1 bg-white dark:bg-gray-700 border border-gray-300 dark:border-gray-600 rounded-md shadow-lg">
          {/* Search input */}
          <div className="p-2 border-b border-gray-200 dark:border-gray-600">
            <div className="relative">
              <MagnifyingGlassIcon className="absolute left-3 top-1/2 transform -translate-y-1/2 w-4 h-4 text-gray-400" />
              <input
                ref={searchInputRef}
                type="text"
                className="w-full pl-10 pr-8 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-green-500 bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 placeholder-gray-500 dark:placeholder-gray-400"
                placeholder="Search events..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
              {searchTerm && (
                <button
                  type="button"
                  className="absolute right-2 top-1/2 transform -translate-y-1/2"
                  onClick={() => setSearchTerm('')}
                >
                  <XMarkIcon className="w-4 h-4 text-gray-400 hover:text-gray-600" />
                </button>
              )}
            </div>
          </div>

          {/* Options list */}
          <div className="max-h-60 overflow-y-auto">
            {error ? (
              <div className="px-3 py-2 text-sm text-red-500 text-center">
                Error: {error}
              </div>
            ) : !searchTerm.trim() && !state ? (
              <div className="px-3 py-2 text-sm text-gray-500 dark:text-gray-400 text-center">
                Type to search events...
              </div>
            ) : isLoading ? (
              <div className="px-3 py-2 text-sm text-gray-500 dark:text-gray-400 text-center flex items-center justify-center">
                <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-green-500 mr-2"></div>
                Searching...
              </div>
            ) : uniqueOptions.length === 0 ? (
              <div className="px-3 py-2 text-sm text-gray-500 dark:text-gray-400 text-center">
                {searchTerm.trim()
                  ? `No events found for "${searchTerm}"`
                  : 'No events found for this state'}
              </div>
            ) : (
              uniqueOptions.map((event) => {
                const displayText = event.eventName;
                const subText = `${event.stateName || 'N/A'} . ${event.scope} . ${event.appType}`;

                return (
                  <button
                    key={event.eventKey}
                    type="button"
                    className={`w-full px-3 py-2 text-left text-sm hover:bg-gray-100 dark:hover:bg-gray-600 focus:outline-none focus:bg-gray-100 dark:focus:bg-gray-600 ${
                      value === event.eventName
                        ? 'bg-green-50 dark:bg-green-900/20 text-green-700 dark:text-green-400 font-medium'
                        : 'text-gray-900 dark:text-gray-100'
                    }`}
                    onClick={() => handleSelect(event)}
                  >
                    <div className="flex flex-col">
                      <span className="font-medium">{displayText}</span>
                      <span className="text-xs text-gray-500 dark:text-gray-400">
                        {subText}
                      </span>
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </div>
      )}
    </div>
  );
}

// Step Indicator Component for Wizard Interface
interface StepIndicatorProps {
  currentStep: 1 | 2 | 3;
  stepValidation: {
    step1: boolean;
    step2: boolean;
    step3: boolean;
  };
  onStepClick?: (step: 1 | 2 | 3) => void;
}

function StepIndicator({
  currentStep,
  stepValidation,
  onStepClick,
}: StepIndicatorProps) {
  const steps = [
    {
      number: 1,
      label: 'Filters',
      icon: AdjustmentsHorizontalIcon,
      description: 'Set date range & filters',
    },
    {
      number: 2,
      label: 'Add Funnel Steps',
      icon: FunnelIcon,
      description: 'Define funnel journey',
    },
    {
      number: 3,
      label: 'Results',
      icon: ChartBarIcon,
      description: 'View analysis',
    },
  ];

  return (
    <div
      className="bg-white dark:bg-gray-800 rounded-lg border border-gray-200 dark:border-gray-700 shadow-sm mb-4 py-2 px-4 w-full min-w-0"
      style={{ maxWidth: '100%', overflowX: 'hidden' }}
    >
      <div
        className="flex items-center justify-between w-full min-w-0"
        style={{ maxWidth: '100%' }}
      >
        {steps.map((step, index) => {
          const StepIcon = step.icon;
          const isActive = currentStep === step.number;
          const isCompleted =
            stepValidation[`step${step.number}` as keyof typeof stepValidation];
          const isClickable = step.number < currentStep || isCompleted;

          return (
            <React.Fragment key={step.number}>
              {/* Step Circle */}
              <div className="flex flex-col items-center flex-1">
                <button
                  type="button"
                  onClick={() =>
                    isClickable && onStepClick?.(step.number as 1 | 2 | 3)
                  }
                  disabled={!isClickable}
                  className={`w-10 h-10 rounded-full border-2 flex items-center justify-center transition-all mb-1 disabled:cursor-default disabled:opacity-100 ${
                    isActive
                      ? 'border-green-500 bg-green-500 text-white shadow-lg scale-105'
                      : isCompleted
                        ? 'border-green-500 bg-green-50 dark:bg-green-900/20 text-green-600 dark:text-green-400 hover:bg-green-100 dark:hover:bg-green-900/30 cursor-pointer'
                        : 'border-gray-300 dark:border-gray-600 bg-gray-50 dark:bg-gray-700 text-gray-400 dark:text-gray-500'
                  }`}
                >
                  {isCompleted && !isActive ? (
                    <CheckIcon
                      className="w-5 h-5"
                      strokeWidth={1.75}
                      aria-hidden="true"
                    />
                  ) : (
                    <StepIcon
                      className="w-5 h-5"
                      strokeWidth={1.75}
                      aria-hidden="true"
                    />
                  )}
                </button>
                <div className="text-center">
                  <div
                    className={`text-xs font-semibold ${
                      isActive
                        ? 'text-green-600 dark:text-green-400'
                        : 'text-gray-700 dark:text-gray-300'
                    }`}
                  >
                    {step.label}
                  </div>
                </div>
              </div>

              {/* Connector Line */}
              {index < steps.length - 1 && (
                <div
                  className={`flex-1 h-0.5 mx-3 -mt-5 transition-colors ${
                    stepValidation[
                      `step${step.number}` as keyof typeof stepValidation
                    ]
                      ? 'bg-green-500'
                      : 'bg-gray-300 dark:bg-gray-600'
                  }`}
                />
              )}
            </React.Fragment>
          );
        })}
      </div>
    </div>
  );
}

export default function FunnelyticsPage() {
  // State management
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [countryCode, setCountryCode] = useState<string[]>([]);
  const [cityName, setCityName] = useState<string[]>([]);
  const [osType, setOsType] = useState<string[]>([]);

  // Cities dropdown state (now using static data)
  const [cities, setCities] = useState<
    Array<{ city_name: string; country_code: string }>
  >([]);

  // Load cities based on selected countries
  const loadCities = (selectedCountries: string[] = []) => {
    try {
      if (selectedCountries.length === 0) {
        setCities(CITIES_DATA);
      } else {
        const allCities = selectedCountries.flatMap((countryCode) =>
          getCitiesByCountry(countryCode),
        );
        // Remove duplicates based on city_name and country_code
        const uniqueCities = allCities.filter(
          (city, index, self) =>
            index ===
            self.findIndex(
              (c) =>
                c.city_name === city.city_name &&
                c.country_code === city.country_code,
            ),
        );
        setCities(uniqueCities);
      }
    } catch (error) {
      console.error('Error loading cities:', error);
      setCities([]);
    }
  };

  // Load cities when country selection changes
  React.useEffect(() => {
    loadCities(countryCode);
  }, [countryCode]);

  const [analysisPrompt, setAnalysisPrompt] = useState('');
  const [queryName, setQueryName] = useState('');
  const [funnelSteps, setFunnelSteps] = useState<FunnelStep[]>([]);
  const [queryHistory, setQueryHistory] = useState<QueryHistoryItem[]>([]);

  // Sidebar visibility state - true = expanded, false = collapsed to icons only
  const [isSidebarExpanded, setIsSidebarExpanded] = useState(true);

  // Frontend configuration from backend
  const [scribeWebUrl, setScribeWebUrl] = useState(
    'https://scribe.stg-example.com',
  ); // Default fallback

  // Track if query history has been loaded from localStorage
  const [historyLoaded, setHistoryLoaded] = useState(false);

  // Track if we're loading from shared analysis to prevent default date override
  // Initialize this based on URL parameters to prevent race conditions
  const [isLoadingFromShared, setIsLoadingFromShared] = useState(() => {
    if (typeof window !== 'undefined') {
      const urlParams = new URLSearchParams(window.location.search);
      const isSharedLoad = urlParams.get('load') === 'shared';
      if (isSharedLoad) {
        console.log(
          '🔄 Initialized isLoadingFromShared as true - detected shared analysis load',
        );
      }
      return isSharedLoad;
    }
    return false;
  });

  // Use a ref to track if default dates have been set to prevent multiple executions
  const defaultDatesSetRef = useRef(false);

  // Track if we're currently resuming an analysis (to prevent clearing trend cache)
  const isResumingRef = useRef(false);

  // Track if we're in edit mode (from Edit Funnel button) to hide AI Chat & Results sections
  const [isEditMode, setIsEditMode] = useState(false);

  // Track if we're editing a published funnel in-place (only the owner can do this)
  const [editingPublishedAnalysisId, setEditingPublishedAnalysisId] = useState<
    string | null
  >(null);

  // User Transition Results section - collapsed by default, expandable
  const [userTransitionResultsExpanded, setUserTransitionResultsExpanded] =
    useState(false);
  const baseDataTableRef = useRef<HTMLDivElement>(null);

  // Prominent error state displayed at top of results step
  const [queryError, setQueryError] = useState<{
    type: string;
    title: string;
    message: string;
    details?: string;
    query?: string;
  } | null>(null);

  // Toast notification state
  const [toastMessage, setToastMessage] = useState<{
    text: string;
    type: 'success' | 'error' | 'info';
  } | null>(null);
  const toastTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Drag and drop state for funnel steps
  const [draggedStepIndex, setDraggedStepIndex] = useState<number | null>(null);
  const [dragOverIndex, setDragOverIndex] = useState<number | null>(null);

  // Wizard step state for new UI
  const [currentStep, setCurrentStep] = useState<1 | 2 | 3>(1);
  const [stepValidation, setStepValidation] = useState({
    step1: false, // Filters step - validates if dates are set
    step2: false, // Add Steps - validates if at least 1 funnel step added
    step3: false, // Results - auto-completes after generation
  });

  // Load frontend configuration from backend
  const loadFrontendConfig = async () => {
    try {
      const response = await fetch(
        getFunnelyticsApiUrl('/api/funnelytics/config'),
        {
          headers: {
            accept: 'application/json',
          },
          credentials: 'include',
        },
      );

      if (response.ok) {
        const config = await response.json();
        if (config.scribe_web_url) {
          setScribeWebUrl(config.scribe_web_url);
          console.log(
            '✅ Loaded frontend config - Scribe web URL:',
            config.scribe_web_url,
          );
        }
      } else {
        console.warn(
          '⚠️  Failed to load frontend config, using default Scribe URL',
        );
      }
    } catch (error) {
      console.warn(
        '⚠️  Error loading frontend config:',
        error,
        '- using default Scribe URL',
      );
    }
  };

  // Helper function to get API URL - using the one defined at file level

  // Load frontend configuration on mount
  useEffect(() => {
    loadFrontendConfig();
  }, []);

  // Load cities when component mounts or country filter changes
  useEffect(() => {
    loadCities(countryCode);
  }, [countryCode]); // Re-load when country filter changes

  // Check for shared analysis parameters on mount
  useEffect(() => {
    const urlParams = new URLSearchParams(window.location.search);
    if (urlParams.get('load') === 'shared') {
      const mode = urlParams.get('mode');
      const savedParams = localStorage.getItem('loadAnalysisParams');
      const savedName = localStorage.getItem('loadAnalysisName');
      const savedState = localStorage.getItem('loadAnalysisState');

      console.log('🔄 Loading shared analysis parameters...');
      console.log('📦 Saved params found:', !!savedParams);
      console.log('🔧 Loading mode:', mode);
      console.log('📊 Full state available:', !!savedState);

      if (savedParams) {
        try {
          const params = JSON.parse(savedParams);

          console.log('📋 Parsed parameters:', params);
          console.log('📅 Date range from shared analysis:', {
            startDate: params.startDate,
            endDate: params.endDate,
          });
          console.log('🌍 Filter parameters received:', {
            countryCode: params.countryCode,
            cityName: params.cityName,
            osType: params.osType,
            analysisPrompt: params.analysisPrompt,
            appType: params.appType,
          });
          console.log('🔄 Funnel steps received:', {
            count: params.funnelSteps?.length || 0,
            steps: params.funnelSteps,
            appType: params.appType,
          });

          // Load all form fields
          console.log('📅 Setting dates from shared analysis params:', {
            startDate: params.startDate,
            endDate: params.endDate,
            beforeSet: { startDate, endDate },
          });
          setStartDate(params.startDate || '');
          setEndDate(params.endDate || '');
          // Handle both arrays and strings (empty strings should become empty arrays)
          setCountryCode(
            Array.isArray(params.countryCode)
              ? params.countryCode.filter((v: string) => v)
              : [],
          );
          setCityName(
            Array.isArray(params.cityName)
              ? params.cityName.filter((v: string) => v)
              : [],
          );
          setOsType(
            Array.isArray(params.osType)
              ? params.osType.filter((v: string) => v)
              : [],
          );
          setAnalysisPrompt(params.analysisPrompt || '');
          setFunnelSteps([...(params.funnelSteps || [])]);

          // Set app type if provided
          if (
            params.appType &&
            ['dax', 'pax', 'mex', 'all'].includes(params.appType)
          ) {
            setSelectedAppType(params.appType as 'dax' | 'pax' | 'mex' | 'all');
            console.log('🎯 App type set to:', params.appType);
          }

          // Restore table configuration (BYOQ support)
          console.log('📊 Clone: Table config from params:', {
            selectedTable: params.selectedTable,
            hasCustomTableConfig: !!params.customTableConfig,
            customTableConfig: params.customTableConfig,
          });

          if (params.selectedTable) {
            setSelectedTable(params.selectedTable);
            console.log(
              '📊 Clone: Restored selected table:',
              params.selectedTable,
            );
            if (params.selectedTable === 'custom' && params.customTableConfig) {
              setCustomTableConfig(params.customTableConfig);
              console.log('📊 Clone: Restored custom table config:', {
                tableName: params.customTableConfig.table_name,
                cityIdExpr: params.customTableConfig.city_id_expr,
                hasOst: !!params.customTableConfig.ost_expr,
              });
            } else if (
              params.selectedTable === 'custom' &&
              !params.customTableConfig
            ) {
              console.warn(
                '⚠️ Clone: selectedTable is "custom" but customTableConfig is missing!',
              );
            }
          } else {
            // Default to grab_x.track_events_v2 if no table config
            setSelectedTable('grab_x.track_events_v2');
            console.log(
              '📊 Clone: Using default table (no table config found in params)',
            );
          }

          // Restore partition if provided
          if (params.partition) {
            const normalizedPartition =
              params.partition === 'pax_segment'
                ? 'pax_plat_lifecycle'
                : params.partition;
            const isPresetPartition = [
              'country',
              'user_os',
              'predicted_current_affluence_segment',
              'pax_plat_lifecycle',
              'custom_column',
            ].includes(normalizedPartition);

            if (isPresetPartition) {
              setSelectedPartition(normalizedPartition as PartitionOption);
            } else {
              setSelectedPartition('custom_column');
              setCustomPartitionColumn(normalizedPartition);
            }
            console.log('📊 Clone: Restored partition:', params.partition);
          }

          // Restore metric type and custom metric configuration
          if (params.metric) {
            setSelectedMetric(params.metric as 'users' | 'sessions' | 'custom');
            console.log('📊 Clone: Restored metric type:', params.metric);
          }
          if (params.customMetricExpression) {
            setCustomMetricExpression(params.customMetricExpression);
            setIsCustomMetricExpanded(true);
            console.log(
              '📊 Clone: Restored custom metric expression:',
              params.customMetricExpression,
            );
          }
          if (params.customMetricLabel) {
            setCustomMetricLabel(params.customMetricLabel);
            console.log(
              '📊 Clone: Restored custom metric label:',
              params.customMetricLabel,
            );
          }

          console.log('✅ Form fields set from shared analysis:', {
            startDate: params.startDate,
            endDate: params.endDate,
            countryCode: params.countryCode,
            cityName: params.cityName,
            osType: params.osType,
            appType: params.appType,
            funnelStepsCount: params.funnelSteps?.length || 0,
            selectedTable: params.selectedTable,
            partition: params.partition,
            metric: params.metric,
            hasCustomMetric: !!params.customMetricExpression,
          });

          // Mark that dates have been set to prevent default date initialization
          if (params.startDate && params.endDate) {
            defaultDatesSetRef.current = true;
            console.log('✅ Marked default dates as set from shared analysis');
          }

          // Set query name if available
          if (savedName) {
            setQueryName(savedName);
          }

          // Check if this is Edit Funnel mode (we only load parameters, not results/insights)
          const editMode = mode === 'edit' || mode === 'edit-published';
          setIsEditMode(editMode);

          // If editing a published funnel in-place, load the analysis ID to update it on re-run
          if (mode === 'edit-published') {
            const savedEditId = localStorage.getItem('editPublishedAnalysisId');
            if (savedEditId) {
              setEditingPublishedAnalysisId(savedEditId);
              localStorage.removeItem('editPublishedAnalysisId');
            }
          }

          // If mode=full and we have saved state, restore complete analysis state
          // For Edit Funnel, we skip loading visualization results and AI insights
          if (mode === 'full' && savedState) {
            try {
              const analysisState = JSON.parse(savedState);
              console.log(
                '🔄 Loading full analysis state for View mode:',
                analysisState,
              );

              // Set analysis ID for stateless operations
              if (analysisState.analysisId) {
                setAnalysisId(analysisState.analysisId);
              }

              // Set visualization state
              if (analysisState.visualizationType) {
                setSelectedVisualizationType(
                  analysisState.visualizationType as
                    | 'sankey'
                    | 'funnel'
                    | 'side_by_side'
                    | 'trend_line',
                );
              }
              if (analysisState.metricType) {
                setSelectedMetric(
                  analysisState.metricType as 'users' | 'sessions' | 'custom',
                );
              }
              if (analysisState.currentPartition) {
                setSelectedPartitionValue(analysisState.currentPartition);
              }

              // Set available partitions
              if (
                analysisState.availablePartitions &&
                Array.isArray(analysisState.availablePartitions)
              ) {
                setAvailablePartitionValues(
                  normalizePartitionOptions(
                    analysisState.availablePartitions,
                    'Overall',
                  ),
                );
              }

              // Restore trend_line_results if available
              if (
                analysisState.trend_line_results &&
                analysisState.trend_line_results.data_points
              ) {
                console.log(
                  '📈 View Mode: Restoring trend line results from shared analysis',
                );

                // Clear any previous trend errors
                setTrendError(null);

                const trendResults = analysisState.trend_line_results;
                const rawData = trendResults.data_points || [];

                console.log(
                  '📈 View Mode: Trend data points to restore:',
                  rawData.length,
                );
                setTrendLineRawData(rawData);

                // Apply initial aggregation
                const aggregatedData = aggregateTrendData(
                  rawData,
                  trendGranularity,
                  'All',
                  [],
                );
                setTrendLineData(aggregatedData);

                // Restore pair summaries
                setTrendLineSummaries(trendResults.pair_summaries || []);

                // Restore available partition values
                const availableValues = normalizePartitionOptions(
                  trendResults.available_partition_values ||
                    trendResults.available_countries || ['All'],
                  'All',
                );
                setTrendAvailableCountries(availableValues);

                // Auto-select all pairs
                if (trendResults.pair_summaries?.length > 0) {
                  setSelectedTrendPairs(
                    trendResults.pair_summaries.map((s: any) => s.pair_id),
                  );
                }

                console.log(
                  `📈 View Mode: Restored ${rawData.length} trend data points, ${trendResults.pair_summaries?.length || 0} pair summaries`,
                );
              }

              // Restore query results if available
              if (
                analysisState.queryResults &&
                Array.isArray(analysisState.queryResults) &&
                analysisState.queryResults.length > 0
              ) {
                const statusMessage = `Loaded from shared analysis: ${analysisState.visualizationType || 'sankey'} chart, ${analysisState.metricType || 'users'} metric, ${analysisState.currentPartition || 'Overall'} partition`;

                setEnhancedTableData(
                  analysisState.queryResults,
                  '📋 Loaded from Shared Analysis',
                  statusMessage,
                  'blue',
                );

                console.log(
                  '✅ View Mode: Loaded complete analysis state with visualization results',
                );
              }

              // Restore AI insights
              if (analysisState.aiInsights) {
                setInsights(analysisState.aiInsights);
              }

              console.log(
                '✅ Successfully loaded complete analysis state from shared analysis',
              );
            } catch (stateError) {
              console.error(
                '❌ Error loading full analysis state:',
                stateError,
              );
              // Fall back to basic parameter loading if full state loading fails
            }
          } else if (editMode) {
            console.log(
              '✅ Edit Funnel Mode: Loaded only funnel steps and filters (skipped visualization results and AI insights)',
            );
          }

          // Clean up localStorage
          localStorage.removeItem('loadAnalysisParams');
          localStorage.removeItem('loadAnalysisName');
          localStorage.removeItem('loadAnalysisState');

          // Clean up URL parameter
          const newUrl = window.location.pathname;
          window.history.replaceState(null, '', newUrl);

          // Add a small delay to verify dates were set correctly
          setTimeout(() => {
            console.log(
              '✅ Successfully loaded shared analysis parameters with dates:',
              {
                paramsStart: params.startDate,
                paramsEnd: params.endDate,
                currentStateStart:
                  document.querySelector<HTMLInputElement>('input[type="date"]')
                    ?.value || 'not found',
                currentStateEnd:
                  document.querySelectorAll<HTMLInputElement>(
                    'input[type="date"]',
                  )[1]?.value || 'not found',
                fullState: mode === 'full' && !!savedState,
              },
            );
          }, 100);

          console.log('✅ Completed shared analysis parameter loading');

          // Reset the loading flag after a longer delay to ensure all state updates are complete
          // and default date initialization has finished running
          setTimeout(() => {
            console.log(
              '🔄 Resetting isLoadingFromShared flag after successful loading',
            );
            setIsLoadingFromShared(false);
          }, 1000);
        } catch (error) {
          console.error('❌ Error loading shared analysis parameters:', error);
          // Don't reset flag immediately on error - let the timeout handle it
          setTimeout(() => {
            console.log('🔄 Resetting isLoadingFromShared flag after error');
            setIsLoadingFromShared(false);
          }, 1000);
        }
      } else {
        console.warn(
          '⚠️ No saved parameters found in localStorage for shared analysis',
        );
        console.log('🔄 Resetting isLoadingFromShared flag - no params found');
        // Don't reset flag immediately - let default dates set first if needed
        setTimeout(() => {
          setIsLoadingFromShared(false);
        }, 1000);
      }
    } else {
      // Not loading from shared analysis - can reset immediately
      console.log('🔄 Not loading from shared analysis, resetting flag');
      setIsLoadingFromShared(false);
    }
  }, []);

  // Load query history from both localStorage and database on component mount
  useEffect(() => {
    const loadQueryHistory = async () => {
      let localHistory: QueryHistoryItem[] = [];

      // 1. Load from localStorage first
      try {
        const savedHistory = localStorage.getItem('funnelytics_query_history');
        if (savedHistory) {
          const parsedHistory = JSON.parse(savedHistory);
          localHistory = Array.isArray(parsedHistory) ? parsedHistory : [];
        }
      } catch (error) {
        console.error('Error loading query history from localStorage:', error);
        // Clear corrupted data
        localStorage.removeItem('funnelytics_query_history');
      }

      // 2. Load from database and merge with localStorage history
      try {
        const response = await fetch(
          getFunnelyticsApiUrl('/api/funnelytics/user-query-history'),
          {
            method: 'GET',
            headers: {
              'Content-Type': 'application/json',
            },
            credentials: 'include',
          },
        );

        if (response.ok) {
          const databaseHistory = await response.json();

          // Convert database records to QueryHistoryItem format
          const dbHistoryItems: QueryHistoryItem[] =
            databaseHistory.analyses.map((analysis: any) => ({
              id: `db_${analysis.analysis_id}`, // Prefix to distinguish from localStorage
              analysis_id: analysis.analysis_id,
              title:
                analysis.query_name ||
                `Funnel Analysis - ${analysis.date_range.start_date} to ${analysis.date_range.end_date}`,
              subtitle: `${analysis.date_range.start_date} to ${analysis.date_range.end_date} • ${analysis.funnel_steps.length} step${analysis.funnel_steps.length !== 1 ? 's' : ''} • ${analysis.metric_type}`,
              status: 'completed' as const,
              tags: [
                `${analysis.funnel_steps.length} Step${analysis.funnel_steps.length !== 1 ? 's' : ''}`,
                analysis.metric_type.charAt(0).toUpperCase() +
                  analysis.metric_type.slice(1),
                analysis.visualization_type.charAt(0).toUpperCase() +
                  analysis.visualization_type.slice(1),
              ],
              results: '', // Will be loaded on demand
              timestamp: analysis.created_at,
              queryParams: {
                startDate: analysis.date_range.start_date,
                endDate: analysis.date_range.end_date,
                countryCode: analysis.filters.country_code
                  ? Array.isArray(analysis.filters.country_code)
                    ? analysis.filters.country_code
                    : [analysis.filters.country_code]
                  : [],
                // Check both city_names (plural) and city_name (singular) for backward compatibility
                cityName: (() => {
                  const cityNames = analysis.filters.city_names;
                  const cityName = analysis.filters.city_name;
                  if (cityNames) {
                    return Array.isArray(cityNames) ? cityNames : [cityNames];
                  }
                  if (cityName) {
                    return Array.isArray(cityName) ? cityName : [cityName];
                  }
                  return [];
                })(),
                osType: analysis.filters.ost_type
                  ? Array.isArray(analysis.filters.ost_type)
                    ? analysis.filters.ost_type
                    : [analysis.filters.ost_type]
                  : [],
                analysisPrompt: analysis.filters.analysis_prompt || '',
                funnelSteps: analysis.funnel_steps,
              },
              // Database records have more complete data available via Resume
              raw_query_results: null, // Will be populated by Resume functionality
              // Shared status from backend (avoids N+1 queries)
              is_shared: analysis.is_shared || false,
            }));

          // Merge database and localStorage history, avoiding duplicates
          // Database records take precedence over localStorage for the same analysis
          const mergedHistory = [...dbHistoryItems];

          // Add localStorage items that aren't already in database
          localHistory.forEach((localItem) => {
            const isDuplicate = dbHistoryItems.some(
              (dbItem) =>
                localItem.analysis_id &&
                dbItem.analysis_id === localItem.analysis_id,
            );
            if (!isDuplicate) {
              mergedHistory.push(localItem);
            }
          });

          // Sort by timestamp (most recent first)
          mergedHistory.sort(
            (a, b) =>
              new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime(),
          );

          setQueryHistory(mergedHistory);
          console.log(
            `📊 Loaded query history: ${dbHistoryItems.length} from database, ${localHistory.length} from localStorage, ${mergedHistory.length} total`,
          );
        } else {
          console.warn(
            'Failed to load database query history, using localStorage only',
          );
          setQueryHistory(localHistory);
        }
      } catch (error) {
        console.error('Error loading database query history:', error);
        // Fallback to localStorage only
        setQueryHistory(localHistory);
      } finally {
        // Mark history as loaded regardless of database fetch result
        setHistoryLoaded(true);
      }
    };

    loadQueryHistory();
  }, []);

  // Save query history to localStorage whenever it changes (but not on initial load)
  useEffect(() => {
    // Only save after history has been loaded to prevent overwriting saved data with initial empty state
    if (!historyLoaded) return;

    try {
      localStorage.setItem(
        'funnelytics_query_history',
        JSON.stringify(queryHistory),
      );
    } catch (error) {
      console.error('Error saving query history to localStorage:', error);
    }
  }, [queryHistory, historyLoaded]);

  // Helper function to get time ago string
  const getTimeAgo = (timestamp: string) => {
    const now = new Date();
    const queryTime = new Date(timestamp);
    const diffMs = now.getTime() - queryTime.getTime();
    const diffMins = Math.floor(diffMs / 60000);
    const diffHours = Math.floor(diffMs / 3600000);
    const diffDays = Math.floor(diffMs / 86400000);

    if (diffMins < 1) return 'Just now';
    if (diffMins < 60) return `${diffMins}m ago`;
    if (diffHours < 24) return `${diffHours}h ago`;
    if (diffDays < 7) return `${diffDays}d ago`;
    return queryTime.toLocaleDateString();
  };

  // Load query parameters from history
  const loadQuery = async (historyItem: QueryHistoryItem) => {
    // Check if this is an old history item without queryParams
    if (!historyItem.queryParams) {
      showToast(
        `Cannot load query: ${historyItem.title} - Missing parameters (old format)`,
        'error',
      );
      return;
    }

    const params = historyItem.queryParams;

    console.log('📊 Load Query - Raw params received:', {
      countryCode: params.countryCode,
      cityName: params.cityName,
      osType: params.osType,
      funnelStepsCount: params.funnelSteps?.length || 0,
    });

    // Load all form fields
    setStartDate(params.startDate);
    setEndDate(params.endDate);
    // Filter out empty strings from arrays
    const filteredCountry = (params.countryCode || []).filter(
      (v: string) => v && v.trim(),
    );
    const filteredCity = (params.cityName || []).filter(
      (v: string) => v && v.trim(),
    );
    const filteredOS = (params.osType || []).filter(
      (v: string) => v && v.trim(),
    );

    setCountryCode(filteredCountry);
    setCityName(filteredCity);
    setOsType(filteredOS);
    setAnalysisPrompt(params.analysisPrompt);
    setFunnelSteps([...params.funnelSteps]);

    // Restore table configuration
    if (params.selectedTable) {
      setSelectedTable(params.selectedTable);
      if (params.selectedTable === 'custom' && params.customTableConfig) {
        setCustomTableConfig(params.customTableConfig);
      }
    }

    // Extract and set app type from funnel steps (handle both old and new formats)
    if (params.funnelSteps && params.funnelSteps.length > 0) {
      const firstStep = params.funnelSteps[0];
      // Try to get scope from either new format (sourceEvents array) or old format (sourceScope)
      let firstScope = '';
      if (firstStep.sourceEvents && firstStep.sourceEvents.length > 0) {
        firstScope = firstStep.sourceEvents[0].scope || '';
      } else {
        firstScope = firstStep.sourceScope || '';
      }

      const [appTypePrefix] = firstScope.split('.');
      if (
        appTypePrefix.toLowerCase() === 'dax' ||
        appTypePrefix.toLowerCase() === 'pax' ||
        appTypePrefix.toLowerCase() === 'mex'
      ) {
        setSelectedAppType(
          appTypePrefix.toLowerCase() as 'dax' | 'pax' | 'mex',
        );
        console.log(
          '🎯 Load Query - App type set to:',
          appTypePrefix.toLowerCase(),
        );
      }
    }

    console.log('📊 Load Query - Filtered arrays being set:', {
      countryCode: filteredCountry,
      cityName: filteredCity,
      osType: filteredOS,
    });

    // Track if we'll show custom metric toast (to avoid duplicate toasts)
    let customMetricToastScheduled = false;

    // Set analysis ID if available (enables visualization switching)
    if (historyItem.analysis_id) {
      setAnalysisId(historyItem.analysis_id);
      console.log(
        `📊 Load: Set analysis_id for visualization switching: ${historyItem.analysis_id}`,
      );

      // Fetch full analysis data from backend to get custom metric configuration
      try {
        console.log(
          '📊 Load: Fetching analysis data from backend for custom metrics...',
        );
        const response = await fetch(
          getFunnelyticsApiUrl(
            `/api/funnelytics/analysis/${historyItem.analysis_id}`,
          ),
          {
            method: 'GET',
            headers: {
              'Content-Type': 'application/json',
            },
            credentials: 'include',
          },
        );

        if (response.ok) {
          const analysisData = await response.json();
          console.log('📊 Load: Analysis data received:', analysisData);

          const { filters } = analysisData;

          // Restore custom metric configuration from filters if present
          let hasCustomMetric = false;
          if (filters && filters.custom_metric_expression) {
            console.log(
              '✅ Load: SETTING custom metric expression:',
              filters.custom_metric_expression,
            );
            setCustomMetricExpression(filters.custom_metric_expression);
            setIsCustomMetricExpanded(true); // Expand section to show the custom metric
            hasCustomMetric = true;
          } else {
            // Clear custom metric expression if not present
            console.log(
              '🧹 Load: CLEARING custom metric expression - not present in query',
            );
            setCustomMetricExpression('');
            setIsCustomMetricExpanded(false); // Collapse section
          }

          if (filters && filters.custom_metric_label) {
            console.log(
              '✅ Load: SETTING custom metric label:',
              filters.custom_metric_label,
            );
            setCustomMetricLabel(filters.custom_metric_label);
          } else {
            // Clear custom metric label if not present
            console.log(
              '🧹 Load: CLEARING custom metric label - not present in query',
            );
            setCustomMetricLabel('');
          }

          // Also restore metric type for proper UI state
          if (analysisData.metric_type) {
            console.log(
              '✅ Load: SETTING metric type:',
              analysisData.metric_type,
            );
            setSelectedMetric(
              analysisData.metric_type as 'users' | 'sessions' | 'custom',
            );
          } else {
            // Default to 'users' if no metric type specified
            console.log('🧹 Load: Defaulting metric type to users');
            setSelectedMetric('users');
          }

          // Navigate to Step 2 if custom metrics were loaded
          if (hasCustomMetric) {
            console.log(
              '🚀 Load: Navigating to Step 2 to show custom metric configuration',
            );
            setCurrentStep(2);
            customMetricToastScheduled = true; // Mark that we'll show a custom toast
            setTimeout(() => {
              showToast(
                'Custom metric configuration loaded! Scroll down to see it.',
                'success',
              );
            }, 500);
          }
        } else {
          console.error(
            '📊 Load: Failed to fetch analysis data, status:',
            response.status,
          );
        }
      } catch (error) {
        console.error('❌ Load: Failed to fetch custom metric config:', error);
        // Continue with load even if fetch fails
      }
    } else {
      // Clear analysis ID for old entries without database records
      setAnalysisId(null);
      console.log(
        '⚠️ Load: No analysis_id available - visualization switching may be limited',
      );
    }

    // If we have saved results, load them too
    if (historyItem.results) {
      // Check if we have raw query results in the history item for consistent formatting
      if (
        historyItem.queryParams &&
        historyItem.raw_query_results &&
        Array.isArray(historyItem.raw_query_results)
      ) {
        setEnhancedTableData(
          historyItem.raw_query_results,
          '📋 Loaded from Query History',
          `${historyItem.title} - ${historyItem.subtitle}`,
          'gray',
        );
      } else {
        // Fallback to stored results HTML
        setResults(historyItem.results);
        setRawQueryResults([]);
        setQueryResultsMetadata(null);
      }
    }
    if (historyItem.visualization) {
      setVisualization(historyItem.visualization);
    }
    if (historyItem.insights) {
      setInsights(historyItem.insights);
    }

    // Extract and set available partition values from raw query results
    if (
      historyItem.raw_query_results &&
      Array.isArray(historyItem.raw_query_results)
    ) {
      const partitionValues = normalizePartitionOptions(
        historyItem.raw_query_results.map((row: any) => row.partition_value),
        'Overall',
      );
      setAvailablePartitionValues(partitionValues);
      console.log('📊 Load: Extracted partition values:', partitionValues);
    } else {
      // Fallback to just Overall if no raw data
      setAvailablePartitionValues(['Overall']);
      console.log(
        '⚠️ Load: No raw query results, using default partition values',
      );
    }

    // Show a toast notification (unless we're showing custom metric toast)
    if (!customMetricToastScheduled) {
      showToast(`Loaded query: ${historyItem.title}`, 'success');
    }
  };

  // Enhanced table data setter (replaces formatQueryResultsAsTable)
  const setEnhancedTableData = (
    queryData: any[],
    title: string = 'Query Results',
    statusMessage?: string,
    statusColor: 'green' | 'blue' | 'gray' = 'green',
  ) => {
    if (!Array.isArray(queryData) || queryData.length === 0) {
      setRawQueryResults([]);
      setQueryResultsMetadata(null);
      setResults(`
        <div class="bg-gray-50 dark:bg-gray-800/50 border border-gray-200 dark:border-gray-600 rounded-lg p-4">
          <div class="flex items-center">
            <span class="text-gray-600 dark:text-gray-300">No data available</span>
          </div>
        </div>
      `);
      return;
    }

    setRawQueryResults(queryData);
    setQueryResultsMetadata({ title, statusMessage, statusColor });
    setResults(''); // Clear old HTML results when using enhanced table
  };

  // Resume complete analysis from database
  const resumeAnalysis = async (historyItem: QueryHistoryItem) => {
    console.log('🔵 resumeAnalysis CALLED with:', historyItem);

    if (!historyItem.analysis_id) {
      showToast(
        `Cannot resume analysis: ${historyItem.title} - No database record found`,
        'error',
      );
      return;
    }

    // Set flag to prevent trend cache from being cleared during resume
    isResumingRef.current = true;

    try {
      console.log(`🔵 Resuming analysis: ${historyItem.analysis_id}`);

      const response = await fetch(
        getFunnelyticsApiUrl(
          `/api/funnelytics/analysis/${historyItem.analysis_id}`,
        ),
        {
          method: 'GET',
          headers: {
            'Content-Type': 'application/json',
          },
          credentials: 'include',
        },
      );

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const analysisData = await response.json();

      if (!analysisData.success) {
        throw new Error('Failed to retrieve analysis data');
      }

      // Restore complete analysis state
      console.log('Restoring complete analysis state from database');
      console.log('📊 Resume: API Response keys:', Object.keys(analysisData));
      console.log(
        '📊 Resume: Has trend_line_results in API response:',
        !!analysisData.trend_line_results,
      );

      // 1. Restore form parameters
      const dateRange = analysisData.date_range;
      const { filters } = analysisData;

      setStartDate(dateRange.start_date);
      setEndDate(dateRange.end_date);

      // Convert filters to arrays if they're strings (backend may return either format)
      // Filter out empty strings to avoid arrays like [""]
      const countryCodeArray = filters.country_code
        ? Array.isArray(filters.country_code)
          ? filters.country_code.filter((v: string) => v && v.trim())
          : filters.country_code.trim()
            ? [filters.country_code]
            : []
        : [];

      const cityNameArray = (() => {
        // Backend may use either city_names (array) or city_name (string)
        const cityNames = filters.city_names;
        const cityName = filters.city_name;
        if (cityNames) {
          return Array.isArray(cityNames)
            ? cityNames.filter((v: string) => v && v.trim())
            : cityNames.trim()
              ? [cityNames]
              : [];
        }
        if (cityName) {
          return Array.isArray(cityName)
            ? cityName.filter((v: string) => v && v.trim())
            : cityName.trim()
              ? [cityName]
              : [];
        }
        return [];
      })();

      const osTypeArray = filters.ost_type
        ? Array.isArray(filters.ost_type)
          ? filters.ost_type.filter((v: string) => v && v.trim())
          : filters.ost_type.trim()
            ? [filters.ost_type]
            : []
        : [];

      console.log('📊 Resume Analysis - Setting filter arrays:', {
        countryCodeArray,
        cityNameArray,
        osTypeArray,
        rawFilters: filters,
      });

      setCountryCode(countryCodeArray);
      setCityName(cityNameArray);
      setOsType(osTypeArray);

      // Restore custom metric configuration from filters if present
      if (filters.custom_metric_expression) {
        setCustomMetricExpression(filters.custom_metric_expression);
        setIsCustomMetricExpanded(true); // Expand section to show the custom metric
        console.log(
          '📊 Resume Analysis - Restored custom metric expression:',
          filters.custom_metric_expression,
        );
      } else {
        // Clear custom metric expression if not present
        console.log(
          '🧹 Resume: CLEARING custom metric expression - not present in query',
        );
        setCustomMetricExpression('');
        setIsCustomMetricExpanded(false); // Collapse section
      }
      if (filters.custom_metric_label) {
        setCustomMetricLabel(filters.custom_metric_label);
        console.log(
          '📊 Resume Analysis - Restored custom metric label:',
          filters.custom_metric_label,
        );
      } else {
        // Clear custom metric label if not present
        console.log(
          '🧹 Resume: CLEARING custom metric label - not present in query',
        );
        setCustomMetricLabel('');
      }

      // Restore table configuration from filters if present
      if (filters.table_config) {
        const tableConfig = filters.table_config;
        // Check if it's a full config (custom table) or just table_name (predefined table)
        if (tableConfig.table_name && Object.keys(tableConfig).length > 1) {
          // Full custom table config
          setSelectedTable('custom');
          setCustomTableConfig(tableConfig);
          console.log(
            '📊 Resume Analysis - Restored custom table config:',
            tableConfig,
          );
        } else if (tableConfig.table_name) {
          // Predefined table (just table_name)
          setSelectedTable(tableConfig.table_name);
          console.log(
            '📊 Resume Analysis - Restored predefined table:',
            tableConfig.table_name,
          );
        }
      } else {
        // Default to grab_x.track_events_v2 if no table config
        setSelectedTable('grab_x.track_events_v2');
        console.log(
          '📊 Resume Analysis - Using default table: grab_x.track_events_v2',
        );
      }

      // Restore funnel steps (convert back to FunnelStep objects)
      // Support both old format (single event) and new format (multi-events)
      const restoredSteps = analysisData.funnel_steps.map((step: any) => ({
        id: step.id,
        // Old format fields (for backward compatibility)
        sourceScope: step.sourceScope,
        sourceScopeName: step.sourceScopeName,
        sourceStateName: step.sourceStateName,
        sourceEventName: step.sourceEventName,
        sourceEventParam: step.sourceEventParam,
        sourceEventWhere: step.sourceEventWhere,
        targetScope: step.targetScope,
        targetScopeName: step.targetScopeName,
        targetStateName: step.targetStateName,
        targetEventName: step.targetEventName,
        targetEventParam: step.targetEventParam,
        targetEventWhere: step.targetEventWhere,
        // New format fields (multi-event support)
        sourceEvents: step.sourceEvents,
        targetEvents: step.targetEvents,
      }));
      setFunnelSteps(restoredSteps);

      // Extract app type from the first funnel step's scope (handle both old and new formats)
      if (restoredSteps.length > 0) {
        const firstStep = restoredSteps[0];
        // Try to get scope from either new format (sourceEvents array) or old format (sourceScope)
        let firstScope = '';
        if (firstStep.sourceEvents && firstStep.sourceEvents.length > 0) {
          firstScope = firstStep.sourceEvents[0].scope || '';
        } else {
          firstScope = firstStep.sourceScope || '';
        }

        const [appTypePrefix] = firstScope.split('.');
        if (
          appTypePrefix.toLowerCase() === 'dax' ||
          appTypePrefix.toLowerCase() === 'pax' ||
          appTypePrefix.toLowerCase() === 'mex'
        ) {
          setSelectedAppType(
            appTypePrefix.toLowerCase() as 'dax' | 'pax' | 'mex',
          );
          console.log(
            '🎯 Resume Analysis - App type set to:',
            appTypePrefix.toLowerCase(),
          );
        }
      }

      // 2. Set analysis ID for stateless operations FIRST (before visualization calls)
      setAnalysisId(analysisData.analysis_id);

      // 2.5. Restore cached trend line results BEFORE setting visualization type
      // This ensures data is available when visualization type changes
      console.log('📈 Resume: Checking for trend_line_results...', {
        hasTrendResults: !!analysisData.trend_line_results,
        trendResultsKeys: analysisData.trend_line_results
          ? Object.keys(analysisData.trend_line_results)
          : [],
        dataPointsCount:
          analysisData.trend_line_results?.data_points?.length || 0,
        visualizationType: analysisData.visualization_type,
      });

      if (analysisData.trend_line_results) {
        // Create fingerprint of current funnel steps to validate cache
        const currentFunnelFingerprint = JSON.stringify(
          restoredSteps.map((s: any) => ({
            sourceEvents: s.sourceEvents,
            targetEvents: s.targetEvents,
            sourceScope: s.sourceScope,
            targetScope: s.targetScope,
            sourceStateName: s.sourceStateName,
            targetStateName: s.targetStateName,
            sourceEventName: s.sourceEventName,
            targetEventName: s.targetEventName,
          })),
        );

        // Check if cached data has funnel_fingerprint and validate it
        const cachedFingerprint =
          analysisData.trend_line_results.funnel_fingerprint;
        const cacheIsValid = cachedFingerprint === currentFunnelFingerprint;

        console.log('📈 Resume: Cache validation:', {
          hasCachedFingerprint: !!cachedFingerprint,
          cacheIsValid,
          currentFingerprintLength: currentFunnelFingerprint.length,
          cachedFingerprintLength: cachedFingerprint?.length || 0,
        });

        // ALWAYS load cached data if it exists, even if funnel changed (show warning instead)
        if (analysisData.trend_line_results.data_points?.length > 0) {
          if (!cacheIsValid && cachedFingerprint) {
            console.warn(
              '⚠️ Resume: Funnel steps have changed - cached trend data may not match current funnel',
            );
          }
          // Cache is valid or fingerprint doesn't exist (backward compatibility)
          console.log('📈 Resume: Restoring cached trend line results');

          // Clear any previous trend errors
          setTrendError(null);

          const trendResults = analysisData.trend_line_results;

          // Restore raw data points
          const rawData = trendResults.data_points || [];
          console.log('📈 Resume: Raw data points to restore:', rawData.length);

          // Debug: Show sample data and unique partition values
          if (rawData.length > 0) {
            console.log('📈 Resume: First data point:', rawData[0]);
            const uniquePartitions = [
              ...new Set(
                rawData.map((d: any) =>
                  normalizePartitionValue(
                    (d as any).partition_value ?? d.country_code,
                    'All',
                  ),
                ),
              ),
            ];
            console.log(
              '📈 Resume: Unique partition_values in cached data:',
              uniquePartitions,
            );
          }

          setTrendLineRawData(rawData);

          // Check if 'All' partition data exists
          const hasAllPartition = rawData.some((d: any) => {
            const partitionValue = normalizePartitionValue(
              (d as any).partition_value ?? d.country_code,
              'All',
            );
            return partitionValue === 'All';
          });
          console.log('📈 Resume: Has "All" partition data:', hasAllPartition);

          // Apply initial aggregation - use 'All' if available, otherwise use all raw data
          let aggregatedData: TrendLineDataPoint[];
          if (hasAllPartition) {
            aggregatedData = aggregateTrendData(
              rawData,
              trendGranularity,
              'All',
              [],
            );
          } else {
            // No 'All' data - use all raw data without filtering by partition
            console.log(
              '📈 Resume: No "All" partition found, using all raw data',
            );
            aggregatedData = rawData;
          }
          console.log(
            '📈 Resume: Aggregated data points:',
            aggregatedData.length,
          );
          setTrendLineData(aggregatedData);

          console.log(
            '📈 Resume: State updates queued - trendLineRawData:',
            rawData.length,
            ', trendLineData:',
            aggregatedData.length,
          );

          // Restore pair summaries
          setTrendLineSummaries(trendResults.pair_summaries || []);

          // Restore available partition values (support both new and legacy format)
          const availableValues = normalizePartitionOptions(
            trendResults.available_partition_values ||
              trendResults.available_countries || ['All'],
            'All',
          );
          console.log(
            '📈 Resume: Setting available partition values:',
            availableValues,
          );
          setTrendAvailableCountries(availableValues);
          setTrendAvailableCities([]); // Clear cities for partition-based filtering

          // Reset filter selections (All = show overall)
          setTrendSelectedPartition('All');
          setTrendSelectedCities([]);

          // Auto-select all pairs
          if (trendResults.pair_summaries?.length > 0) {
            setSelectedTrendPairs(
              trendResults.pair_summaries.map(
                (s: TrendLinePairSummary) => s.pair_id,
              ),
            );
          }

          console.log(
            `📈 Resume: Restored ${rawData.length} trend data points, ${trendResults.pair_summaries?.length || 0} pair summaries`,
          );
        }
      } else {
        // No trend_line_results - clear all trend line state to prevent showing stale data
        console.log(
          '📈 Resume: No trend_line_results found - clearing all trend line state',
        );
        setTrendError(null); // Clear any previous errors
        setTrendLineRawData([]);
        setTrendLineData([]);
        setTrendLineSummaries([]);
        setTrendAvailableCountries(['All']);
        setTrendAvailableCities([]);
        setTrendSelectedPartition('All');
        setTrendSelectedCities([]);
        setSelectedTrendPairs([]);
      }

      // 3. Set visualization state (AFTER trend line data is loaded)
      // For trend_line type with cached data, set viz type WITHOUT triggering the empty check
      // by temporarily using direct state update
      const vizType =
        (analysisData.visualization_type as
          | 'sankey'
          | 'funnel'
          | 'side_by_side'
          | 'trend_line') || 'sankey';

      if (
        vizType === 'trend_line' &&
        analysisData.trend_line_results?.data_points?.length > 0
      ) {
        // Direct state update for trend_line when we have cached data to avoid race condition
        setSelectedVisualizationType(vizType);
        console.log(
          '📈 Resume: Set visualization type to trend_line with cached data',
        );
      } else {
        // Normal update with side effects for other cases
        handleVisualizationTypeChange(vizType);
      }

      setSelectedMetric(
        (analysisData.metric_type as 'users' | 'sessions' | 'custom') ||
          'users',
      );
      setSelectedPartitionValue(analysisData.current_partition || 'Overall');

      // 4. Generate results display and visualization
      if (analysisData.query_results && analysisData.query_results.length > 0) {
        // Format and display the raw query results as a table (like execute_query does)
        const tableData = analysisData.query_results;
        if (Array.isArray(tableData) && tableData.length > 0) {
          // Use enhanced table for consistency
          const statusMessage = `Restored state: ${analysisData.visualization_type === 'side_by_side' ? 'side-by-side comparison' : `${analysisData.visualization_type} chart`}, ${analysisData.metric_type} metric${analysisData.visualization_type === 'side_by_side' ? ' (default partitions)' : `, ${analysisData.current_partition} partition`}`;

          setEnhancedTableData(
            tableData,
            '✅ Analysis resumed from database',
            statusMessage,
            'green',
          );
        }

        // Generate visualization by calling the appropriate backend endpoint with the analysis_id directly
        console.log(
          'Regenerating visualization with analysis_id:',
          analysisData.analysis_id,
        );
        setTimeout(async () => {
          try {
            if (analysisData.visualization_type === 'funnel') {
              await regenerateVisualizationWithId(
                'funnel',
                analysisData.metric_type,
                analysisData.analysis_id,
              );
            } else if (analysisData.visualization_type === 'side_by_side') {
              // For side-by-side, call the side-by-side endpoint with default settings
              // since the database doesn't store left/right partition configuration
              console.log(
                'Restoring side-by-side visualization with default configuration',
              );
              await resumeSideBySideVisualization(
                analysisData.metric_type,
                analysisData.analysis_id,
              );
            } else if (analysisData.visualization_type === 'trend_line') {
              // Trend line data already restored above - no need to regenerate
              console.log(
                '📈 Trend line visualization already restored from cache - skipping regeneration',
              );
            } else {
              // Default to sankey
              await regenerateVisualizationWithId(
                'sankey',
                analysisData.metric_type,
                analysisData.analysis_id,
              );
            }
          } catch (vizError) {
            console.error(
              'Error regenerating visualization during resume:',
              vizError,
            );
            // Don't fail the entire resume if visualization fails
          }
        }, 100); // Small delay to ensure UI state is set

        // Set available partition values
        const partitionValues = normalizePartitionOptions(
          analysisData.query_results.map((row: any) => row.partition_value),
          'Overall',
        );
        setAvailablePartitionValues(partitionValues);

        // Restore AI insights from database (preferred) or fallback to localStorage
        if (analysisData.ai_insights) {
          setInsights(analysisData.ai_insights);
          console.log('Restored AI insights from database');
        } else {
          // Fallback to localStorage if database doesn't have insights (for backward compatibility)
          const historyInsights = historyItem.insights;
          if (historyInsights) {
            setInsights(historyInsights);
            console.log('Restored AI insights from localStorage (fallback)');
          } else {
            setInsights(
              'Analysis resumed from database. Use "Generate New Insights" to create AI analysis for the current state.',
            );
          }
        }
      }

      // Show different message based on visualization type
      if (analysisData.visualization_type === 'side_by_side') {
        showToast(
          `Resumed analysis: ${historyItem.title} with side-by-side view (default partitions - you can adjust them in the Side-by-Side Configuration)`,
          'success',
        );
      } else if (analysisData.visualization_type === 'trend_line') {
        showToast(
          `Resumed analysis: ${historyItem.title} with trend line visualization from ${new Date(analysisData.updated_at).toLocaleString()}`,
          'success',
        );
      } else {
        showToast(
          `Resumed analysis: ${historyItem.title} with complete state from ${new Date(analysisData.updated_at).toLocaleString()}`,
          'success',
        );
      }

      // Navigate to Step 3 (Results) since all data is loaded
      setCurrentStep(3);
      setStepValidation({ step1: true, step2: true, step3: true });
    } catch (error) {
      console.error('Failed to resume analysis:', error);
      const errorMessage =
        error instanceof Error ? error.message : 'Unknown error occurred';
      showToast(`Failed to resume analysis: ${errorMessage}`, 'error');
    } finally {
      // Reset resume flag after a short delay to allow React state updates to complete
      setTimeout(() => {
        isResumingRef.current = false;
        console.log('📈 Resume complete - trend cache protection disabled');
      }, 100);
    }
  };

  // View query results
  const viewQuery = async (historyItem: QueryHistoryItem) => {
    console.log('👁️👁️👁️ VIEW QUERY CALLED 👁️👁️👁️', {
      historyItem,
      hasAnalysisId: !!historyItem.analysis_id,
    });

    // Set analysis ID if available (enables visualization switching)
    if (historyItem.analysis_id) {
      setAnalysisId(historyItem.analysis_id);
      console.log(
        `👁️ View: Set analysis_id for visualization switching: ${historyItem.analysis_id}`,
      );

      // Fetch full analysis data from backend to get custom metric configuration
      try {
        console.log('👁️ View: Fetching analysis data from backend...');
        const response = await fetch(
          getFunnelyticsApiUrl(
            `/api/funnelytics/analysis/${historyItem.analysis_id}`,
          ),
          {
            method: 'GET',
            headers: {
              'Content-Type': 'application/json',
            },
            credentials: 'include',
          },
        );

        console.log('👁️ View: Response status:', response.status, response.ok);

        if (response.ok) {
          const analysisData = await response.json();
          console.log(
            '👁️ View: Full analysis data received:',
            JSON.stringify(analysisData, null, 2),
          );
          console.log('👁️ View: Filters object:', analysisData.filters);

          const { filters } = analysisData;

          // Restore custom metric configuration from filters if present
          let hasCustomMetric = false;
          if (filters && filters.custom_metric_expression) {
            console.log(
              '✅ View: SETTING custom metric expression:',
              filters.custom_metric_expression,
            );
            setCustomMetricExpression(filters.custom_metric_expression);
            console.log('✅ View: EXPANDING custom metric section');
            setIsCustomMetricExpanded(true); // Expand section to show the custom metric
            hasCustomMetric = true;
          } else {
            // Clear custom metric expression if not present
            console.log(
              '🧹 View: CLEARING custom metric expression - not present in query',
            );
            setCustomMetricExpression('');
            setIsCustomMetricExpanded(false); // Collapse section
          }

          if (filters && filters.custom_metric_label) {
            console.log(
              '✅ View: SETTING custom metric label:',
              filters.custom_metric_label,
            );
            setCustomMetricLabel(filters.custom_metric_label);
          } else {
            // Clear custom metric label if not present
            console.log(
              '🧹 View: CLEARING custom metric label - not present in query',
            );
            setCustomMetricLabel('');
          }

          // Also restore metric type for proper UI state
          if (analysisData.metric_type) {
            console.log(
              '✅ View: SETTING metric type:',
              analysisData.metric_type,
            );
            setSelectedMetric(
              analysisData.metric_type as 'users' | 'sessions' | 'custom',
            );
          } else {
            // Default to 'users' if no metric type specified
            console.log('🧹 View: Defaulting metric type to users');
            setSelectedMetric('users');
          }

          // Show notification and navigate to Step 2 if custom metrics were loaded
          if (hasCustomMetric) {
            console.log(
              '🚀 Navigating to Step 2 to show custom metric configuration',
            );
            setCurrentStep(2); // Navigate to Step 2 (Add Funnel Steps) to see the custom metric
            setTimeout(() => {
              showToast(
                'Custom metric configuration loaded! Scroll down to see it.',
                'success',
              );
            }, 500);
          }
        } else {
          const errorText = await response.text();
          console.error(
            '👁️ View: Failed to fetch analysis data, status:',
            response.status,
            'Error:',
            errorText,
          );
        }
      } catch (error) {
        console.error(
          '❌ Failed to fetch custom metric config for view:',
          error,
        );
        // Continue with view even if fetch fails
      }
    } else {
      // Clear analysis ID for old entries without database records
      setAnalysisId(null);
      console.log(
        '⚠️ View: No analysis_id available - visualization switching may be limited',
      );
    }

    // Use enhanced table if we have raw data, otherwise fallback to stored results
    if (
      historyItem.raw_query_results &&
      Array.isArray(historyItem.raw_query_results)
    ) {
      setEnhancedTableData(
        historyItem.raw_query_results,
        '👁️ Query Results',
        'Viewing saved query results',
        'blue',
      );
    } else if (historyItem.results) {
      setResults(historyItem.results);
      setRawQueryResults([]);
      setQueryResultsMetadata(null);
    }

    if (historyItem.visualization) {
      setVisualization(historyItem.visualization);
    }
    if (historyItem.insights) {
      setInsights(historyItem.insights);
    }

    // Extract and set available partition values from raw query results
    if (
      historyItem.raw_query_results &&
      Array.isArray(historyItem.raw_query_results)
    ) {
      const partitionValues = normalizePartitionOptions(
        historyItem.raw_query_results.map((row: any) => row.partition_value),
        'Overall',
      );
      setAvailablePartitionValues(partitionValues);
      console.log('👁️ View: Extracted partition values:', partitionValues);
    } else {
      // Fallback to just Overall if no raw data
      setAvailablePartitionValues(['Overall']);
      console.log(
        '⚠️ View: No raw query results, using default partition values',
      );
    }

    showToast(`Viewing results: ${historyItem.title}`, 'info');
  };

  // Query management functions
  const startEditingQueryName = (queryId: string, currentName: string) => {
    setEditingQueryId(queryId);
    setEditingQueryName(currentName);
  };

  const cancelEditingQueryName = () => {
    setEditingQueryId(null);
    setEditingQueryName('');
  };

  const saveQueryName = async (queryId: string, newName: string) => {
    if (!newName.trim()) {
      showToast('Query name cannot be empty', 'error');
      return;
    }

    try {
      const response = await fetch(
        getFunnelyticsApiUrl('/api/funnelytics/update-query-name'),
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          credentials: 'include',
          body: JSON.stringify({
            analysis_id: queryId,
            query_name: newName.trim(),
          }),
        },
      );

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      // Update the query history item in localStorage
      const updatedHistory = queryHistory.map((item) =>
        item.analysis_id === queryId
          ? { ...item, title: newName.trim() }
          : item,
      );
      setQueryHistory(updatedHistory);

      setEditingQueryId(null);
      setEditingQueryName('');
      showToast('Query renamed successfully!', 'success');
    } catch (error) {
      console.error('Failed to rename query:', error);
      const errorMessage =
        error instanceof Error ? error.message : 'Unknown error occurred';
      showToast(`Failed to rename query: ${errorMessage}`, 'error');
    }
  };

  const deleteQuery = async (
    queryId: string,
    queryName: string,
    isShared: boolean = false,
  ) => {
    try {
      let confirmMessage = `Are you sure you want to delete "${queryName}"? This action cannot be undone.`;
      if (isShared) {
        confirmMessage = `Are you sure you want to delete this published funnel "${queryName}"?\n\nThis funnel has been published. Deleting it will make the published link inaccessible.\n\nThis action cannot be undone.`;
      }

      if (!window.confirm(confirmMessage)) {
        return;
      }

      const response = await fetch(
        getFunnelyticsApiUrl('/api/funnelytics/delete-query'),
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          credentials: 'include',
          body: JSON.stringify({
            analysis_id: queryId,
          }),
        },
      );

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      // Remove the query from localStorage history
      const updatedHistory = queryHistory.filter(
        (item) => item.analysis_id !== queryId,
      );
      setQueryHistory(updatedHistory);

      const sharedMessage = isShared ? ' (published funnel)' : '';
      showToast(
        `Query "${queryName}"${sharedMessage} deleted successfully!`,
        'success',
      );
    } catch (error) {
      console.error('Failed to delete query:', error);
      const errorMessage =
        error instanceof Error ? error.message : 'Unknown error occurred';
      showToast(`Failed to delete query: ${errorMessage}`, 'error');
    }
  };

  // Function to convert LaTeX math notation to readable text
  const preprocessLatex = (text: string): string => {
    if (!text) return text;

    let processed = text;

    // Convert \frac{numerator}{denominator} to (numerator/denominator)
    const fractionRegex = /\\frac\{([^}]+)\}\{([^}]+)\}/g;
    processed = processed.replace(fractionRegex, '($1/$2)');

    // Convert \times to ×
    processed = processed.replace(/\\times/g, '×');

    // Convert \approx to ≈
    processed = processed.replace(/\\approx/g, '≈');

    // Remove any remaining backslash commands that might not be handled
    processed = processed.replace(/\\[a-zA-Z]+\{([^}]*)\}/g, '$1');

    return processed;
  };

  const [showClearHistoryModal, setShowClearHistoryModal] = useState(false);

  const clearQueryHistory = async (includeShared: boolean) => {
    try {
      const response = await fetch(
        getFunnelyticsApiUrl('/api/funnelytics/clear-query-history'),
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          credentials: 'include',
          body: JSON.stringify({
            include_shared: includeShared,
          }),
        },
      );

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();

      if (includeShared) {
        // Clear everything - both state and localStorage
        setQueryHistory([]);
        localStorage.removeItem('funnelytics_query_history');
      } else {
        // For non-shared deletion, we need to be more careful
        // Remove items from localStorage that don't have analysis_id or are not shared
        try {
          const savedHistory = localStorage.getItem(
            'funnelytics_query_history',
          );
          if (savedHistory) {
            const parsedHistory = JSON.parse(savedHistory);
            // We can't easily determine which localStorage items are shared without making API calls
            // So we'll fetch fresh data from the database after deletion
            // Clear localStorage and let the next page load rebuild from database
            localStorage.removeItem('funnelytics_query_history');
          }
        } catch (error) {
          console.error('Error updating localStorage after deletion:', error);
          localStorage.removeItem('funnelytics_query_history');
        }

        // Reload query history from database to get the current state
        try {
          const historyResponse = await fetch(
            getFunnelyticsApiUrl('/api/funnelytics/user-query-history'),
            {
              method: 'GET',
              headers: {
                'Content-Type': 'application/json',
              },
              credentials: 'include',
            },
          );

          if (historyResponse.ok) {
            const databaseHistory = await historyResponse.json();

            // Convert database records to QueryHistoryItem format (same logic as loadQueryHistory)
            const dbHistoryItems: QueryHistoryItem[] =
              databaseHistory.analyses.map((analysis: any) => ({
                id: `db_${analysis.analysis_id}`,
                analysis_id: analysis.analysis_id,
                title:
                  analysis.query_name ||
                  `Funnel Analysis - ${analysis.date_range.start_date} to ${analysis.date_range.end_date}`,
                subtitle: `${analysis.date_range.start_date} to ${analysis.date_range.end_date} • ${analysis.funnel_steps.length} step${analysis.funnel_steps.length !== 1 ? 's' : ''} • ${analysis.metric_type}`,
                status: 'completed' as const,
                tags: [
                  `${analysis.funnel_steps.length} Step${analysis.funnel_steps.length !== 1 ? 's' : ''}`,
                  analysis.metric_type.charAt(0).toUpperCase() +
                    analysis.metric_type.slice(1),
                  analysis.visualization_type.charAt(0).toUpperCase() +
                    analysis.visualization_type.slice(1),
                ],
                results: '',
                timestamp: analysis.created_at,
                queryParams: {
                  startDate: analysis.date_range.start_date,
                  endDate: analysis.date_range.end_date,
                  countryCode: analysis.filters.country_code
                    ? Array.isArray(analysis.filters.country_code)
                      ? analysis.filters.country_code
                      : [analysis.filters.country_code]
                    : [],
                  // Check both city_names (plural) and city_name (singular) for backward compatibility
                  cityName: (() => {
                    const cityNames = analysis.filters.city_names;
                    const cityName = analysis.filters.city_name;
                    if (cityNames) {
                      return Array.isArray(cityNames) ? cityNames : [cityNames];
                    }
                    if (cityName) {
                      return Array.isArray(cityName) ? cityName : [cityName];
                    }
                    return [];
                  })(),
                  osType: analysis.filters.ost_type
                    ? Array.isArray(analysis.filters.ost_type)
                      ? analysis.filters.ost_type
                      : [analysis.filters.ost_type]
                    : [],
                  analysisPrompt: analysis.filters.analysis_prompt || '',
                  funnelSteps: analysis.funnel_steps,
                },
                raw_query_results: null,
                is_shared: analysis.is_shared || false,
              }));

            // Sort by timestamp (most recent first)
            dbHistoryItems.sort(
              (a, b) =>
                new Date(b.timestamp).getTime() -
                new Date(a.timestamp).getTime(),
            );

            setQueryHistory(dbHistoryItems);
          } else {
            // If we can't reload, just clear the state
            setQueryHistory([]);
          }
        } catch (error) {
          console.error('Error reloading query history after deletion:', error);
          setQueryHistory([]);
        }
      }

      const sharedText = includeShared
        ? 'all analyses (including shared)'
        : 'non-shared analyses';
      showToast(
        `Successfully cleared ${sharedText}! (${data.deleted_count} items)`,
        'success',
      );
      setShowClearHistoryModal(false);
    } catch (error) {
      console.error('Failed to clear query history:', error);
      const errorMessage =
        error instanceof Error ? error.message : 'Unknown error occurred';
      showToast(`Failed to clear query history: ${errorMessage}`, 'error');
      setShowClearHistoryModal(false);
    }
  };

  // Clear History Modal Component
  const ClearHistoryModal = () => {
    if (!showClearHistoryModal) return null;

    return (
      <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
        <div className="bg-white dark:bg-gray-800 rounded-lg p-6 w-full max-w-md mx-4">
          <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100 mb-4">
            Clear Query History
          </h3>
          <p className="text-gray-600 dark:text-gray-300 mb-6">
            Choose how you want to clear your query history:
          </p>

          <div className="space-y-3 mb-6">
            <button
              onClick={() => clearQueryHistory(false)}
              className="w-full px-4 py-3 text-left text-sm text-gray-700 dark:text-gray-200 bg-gray-50 dark:bg-gray-700 hover:bg-gray-100 dark:hover:bg-gray-600 rounded-lg border border-gray-200 dark:border-gray-600 transition-colors"
            >
              <div className="font-medium">Delete Non-Shared Analyses Only</div>
              <div className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                Keep analyses that have been shared with others
              </div>
            </button>

            <button
              onClick={() => clearQueryHistory(true)}
              className="w-full px-4 py-3 text-left text-sm text-white bg-red-600 hover:bg-red-700 rounded-lg transition-colors"
            >
              <div className="font-medium">Delete All Analyses</div>
              <div className="text-xs text-red-200 mt-1">
                Delete everything, including shared analyses (shared links will
                break)
              </div>
            </button>
          </div>

          <div className="flex space-x-3">
            <button
              onClick={() => setShowClearHistoryModal(false)}
              className="flex-1 px-4 py-2 text-sm text-gray-700 dark:text-gray-200 bg-gray-100 dark:bg-gray-700 hover:bg-gray-200 dark:hover:bg-gray-600 rounded-md transition-colors"
            >
              Cancel
            </button>
          </div>
        </div>
      </div>
    );
  };

  // Node/Step Rename Modal Component
  const RenameNodeModal = () => {
    if (!isRenameModalOpen) return null;

    return (
      <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
        <div className="bg-white dark:bg-gray-800 rounded-lg p-6 w-full max-w-md mx-4 shadow-xl">
          <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100 mb-4">
            Rename Node
          </h3>
          <p className="text-sm text-gray-600 dark:text-gray-300 mb-4">
            Enter a custom label for this node. This will be displayed in the
            visualization.
          </p>

          <input
            type="text"
            value={renamingNodeLabel}
            onChange={(e) => setRenamingNodeLabel(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') handleRenameSubmit();
              if (e.key === 'Escape') handleRenameCancel();
            }}
            className="w-full px-4 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:ring-2 focus:ring-blue-500 focus:border-transparent mb-4"
            placeholder="Enter custom label..."
            autoFocus
          />

          <div className="flex space-x-3">
            <button
              onClick={handleRenameCancel}
              className="flex-1 px-4 py-2 text-sm text-gray-700 dark:text-gray-200 bg-gray-100 dark:bg-gray-700 hover:bg-gray-200 dark:hover:bg-gray-600 rounded-md transition-colors"
            >
              Cancel
            </button>
            <button
              onClick={handleResetLabel}
              className="px-4 py-2 text-sm text-orange-600 dark:text-orange-400 bg-orange-50 dark:bg-orange-900/30 hover:bg-orange-100 dark:hover:bg-orange-900/50 rounded-md transition-colors"
              title="Reset to original label"
            >
              Reset
            </button>
            <button
              onClick={handleRenameSubmit}
              className="flex-1 px-4 py-2 text-sm text-white bg-blue-600 hover:bg-blue-700 rounded-md transition-colors"
            >
              Save
            </button>
          </div>
        </div>
      </div>
    );
  };

  const showToast = (message: string, type: 'success' | 'error' | 'info') => {
    if (toastTimeoutRef.current) {
      clearTimeout(toastTimeoutRef.current);
    }
    setToastMessage({ text: message, type });
    toastTimeoutRef.current = setTimeout(
      () => {
        setToastMessage(null);
        toastTimeoutRef.current = null;
      },
      type === 'error' ? 8000 : 4000,
    );
  };

  // Sharing functions

  // Show pre-publish modal (FUN-58)
  const showPrePublishModal = (
    analysisId: string,
    existingFunnelName?: string,
  ) => {
    setSharingAnalysisId(analysisId);
    // Pre-fill funnel name if provided (from query history)
    if (existingFunnelName) {
      setFunnelName(existingFunnelName);
    }
    setShowDescriptionModal(true);
  };

  // Publish analysis with description (FUN-58)
  const publishAnalysis = async () => {
    const analysisId = sharingAnalysisId;
    if (!analysisId) {
      showToast('No analysis ID available for sharing', 'error');
      return;
    }

    // Validate required funnel name
    if (!funnelName.trim()) {
      showToast('Please enter a funnel name', 'error');
      return;
    }

    setIsSharing(true);

    try {
      // Save the funnel name to query_name
      const nameResponse = await funnelyticsPost(
        '/api/funnelytics/update-query-name',
        {
          analysis_id: analysisId,
          query_name: funnelName.trim(),
        },
      );

      if (!nameResponse.ok) {
        throw new Error('Failed to update funnel name');
      }

      // Save the description separately
      const descResponse = await funnelyticsPost(
        '/api/funnelytics/update-description',
        {
          analysis_id: analysisId,
          description: funnelDescription.trim(),
        },
      );

      if (!descResponse.ok) {
        throw new Error('Failed to update funnel description');
      }

      // Then share the analysis, persisting the chart type the user is currently viewing
      const response = await funnelyticsPost(
        '/api/funnelytics/share-analysis',
        {
          analysis_id: analysisId,
          allow_public_access: true,
          visualization_type: selectedVisualizationType,
        },
      );

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();

      if (data.success) {
        setShareUrl(data.share_url);
        setShowDescriptionModal(false);
        setShowShareDialog(true);
        setFunnelName(''); // Clear name for next time
        setFunnelDescription(''); // Clear description for next time
        showToast('Analysis shared successfully!', 'success');
      } else {
        throw new Error('Failed to share analysis');
      }
    } catch (error) {
      console.error('Failed to share analysis:', error);
      const errorMessage =
        error instanceof Error ? error.message : 'Unknown error occurred';
      showToast(`Failed to share analysis: ${errorMessage}`, 'error');
    } finally {
      setIsSharing(false);
    }
  };

  const confirmPublishedChanges = async (newAnalysisId: string) => {
    if (!editingPublishedAnalysisId) return;

    setIsConfirmingChanges(true);
    try {
      const response = await funnelyticsPost(
        '/api/funnelytics/confirm-published-changes',
        {
          original_analysis_id: parseInt(editingPublishedAnalysisId, 10),
          new_analysis_id: parseInt(newAnalysisId, 10),
        },
      );

      if (!response.ok) {
        const errData = await response.json().catch(() => ({}));
        throw new Error(errData.detail || 'Failed to confirm changes');
      }

      const data = await response.json();
      setHasUnconfirmedChanges(false);

      // Show share dialog with the existing published URL
      if (data.share_url) {
        setShareUrl(data.share_url);
        setShareDialogIsConfirmMode(true);
        setShowShareDialog(true);
      } else {
        showToast('Published funnel updated successfully!', 'success');
      }
    } catch (error) {
      console.error('Failed to confirm published changes:', error);
      showToast(
        `Failed to update published funnel: ${error instanceof Error ? error.message : 'Unknown error'}`,
        'error',
      );
    } finally {
      setIsConfirmingChanges(false);
    }
  };

  // Legacy function for compatibility - now shows pre-publish modal
  const shareAnalysis = async (
    analysisId: string,
    expiresInHours: number | null = null,
    existingFunnelName?: string,
  ) => {
    showPrePublishModal(analysisId, existingFunnelName);
  };

  const copyShareUrl = async () => {
    try {
      await navigator.clipboard.writeText(shareUrl);
      showToast('Share URL copied to clipboard!', 'success');
    } catch (error) {
      console.error('Failed to copy URL:', error);
      showToast('Failed to copy URL to clipboard', 'error');
    }
  };

  const closeShareDialog = () => {
    setShowShareDialog(false);
    setShareDialogIsConfirmMode(false);
    setShareUrl('');
    setSharingAnalysisId(null);
  };

  // Regenerate insights with new prompt
  const regenerateInsights = async () => {
    if (!newInsightsPrompt.trim()) {
      alert('Please enter a question or context for new insights');
      return;
    }

    setIsRegeneratingInsights(true);

    try {
      const response = await fetch(
        getFunnelyticsApiUrl('/api/funnelytics/regenerate-insights'),
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          credentials: 'include',
          body: JSON.stringify({
            question: newInsightsPrompt.trim(),
            analysis_id: analysisId, // Send analysis_id if available for database operations
          }),
        },
      );

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();

      if (data.insights) {
        setInsights(data.insights);
        setNewInsightsPrompt('');
        showToast('Insights updated successfully!', 'success');
      }
    } catch (error) {
      console.error('Failed to regenerate insights:', error);
      const errorMessage =
        error instanceof Error ? error.message : 'Unknown error occurred';
      showToast(`Failed to regenerate insights: ${errorMessage}`, 'error');
    } finally {
      setIsRegeneratingInsights(false);
    }
  };

  // Handle visualization type change
  const handleVisualizationTypeChange = (
    type: 'sankey' | 'funnel' | 'side_by_side' | 'trend_line',
  ) => {
    setSelectedVisualizationType(type);

    // Clear trend error when switching visualization types
    if (type !== 'trend_line') {
      setTrendError(null);
    }

    // Re-render visualization with new type if we have data (check both Plotly and D3 data)
    if (
      visualization ||
      d3SankeyData ||
      d3FunnelData ||
      analysisId ||
      funnelSteps.length > 0
    ) {
      if (type === 'side_by_side') {
        updateSideBySideVisualization();
      } else if (type === 'trend_line') {
        // Only use cached data if it exists, don't auto-fetch
        // User must click "Generate" button to fetch new trend data
        if (trendLineRawData.length > 0) {
          console.log(
            `📈 Using cached trend data: ${trendLineRawData.length} data points`,
          );
          // Just ensure the aggregated data is up-to-date
          const aggregatedData = aggregateTrendData(
            trendLineRawData,
            trendGranularity,
            trendSelectedPartition,
            [],
          );
          setTrendLineData(aggregatedData);
        } else {
          console.log(
            '📈 No cached trend data - user must click Generate to fetch',
          );
        }
      } else {
        regenerateVisualization(type as 'sankey' | 'funnel', selectedMetric);
      }
    }
  };

  // Handle metric change
  const handleMetricChange = (metric: 'users' | 'sessions' | 'custom') => {
    setSelectedMetric(metric);

    // Auto-expand custom metric section when custom is selected
    if (metric === 'custom') {
      setIsCustomMetricExpanded(true);
    }
    // Note: We don't clear custom metric inputs when switching away
    // This allows users to toggle between metrics without losing their custom configuration

    // Re-render visualization with new metric if we have data (only for non-custom or if custom is configured)
    if (
      (visualization || d3SankeyData || d3FunnelData || analysisId) &&
      (metric !== 'custom' || (customMetricExpression && customMetricLabel))
    ) {
      if (selectedVisualizationType === 'side_by_side') {
        // For side-by-side, pass the new metric directly to avoid state race condition
        updateSideBySideVisualization(metric);
      } else {
        regenerateVisualization(
          selectedVisualizationType as 'sankey' | 'funnel',
          metric,
        );
      }
    }
  };

  // Handle partition value filter change
  const handlePartitionValueChange = async (partitionValue: string) => {
    setSelectedPartitionValue(partitionValue);

    if (!analysisId) {
      console.warn('No analysisId available for partition filter');
      return;
    }

    console.log(`🎨 D3: Filtering by partition value: ${partitionValue}`);
    await fetchD3Visualization(
      selectedVisualizationType as 'sankey' | 'funnel',
      selectedMetric,
      partitionValue,
    );
  };

  // Handle node/step rename (double-click to rename)
  // originalLabel is the canonical label (e.g. "STATE - EVENT") shared across chart types
  const handleNodeDoubleClick = (
    originalLabel: string,
    currentLabel: string,
  ) => {
    setRenamingNodeId(originalLabel);
    setRenamingNodeLabel(currentLabel);
    setIsRenameModalOpen(true);
  };

  const handleRenameSubmit = () => {
    if (renamingNodeId && renamingNodeLabel.trim()) {
      setLabelOverrides((prev) => ({
        ...prev,
        [renamingNodeId]: renamingNodeLabel.trim(),
      }));
    }
    setIsRenameModalOpen(false);
    setRenamingNodeId(null);
    setRenamingNodeLabel('');
  };

  const handleRenameCancel = () => {
    setIsRenameModalOpen(false);
    setRenamingNodeId(null);
    setRenamingNodeLabel('');
  };

  const handleResetLabel = () => {
    if (renamingNodeId) {
      setLabelOverrides((prev) => {
        const newOverrides = { ...prev };
        delete newOverrides[renamingNodeId];
        return newOverrides;
      });
    }
    setIsRenameModalOpen(false);
    setRenamingNodeId(null);
    setRenamingNodeLabel('');
  };

  // Regenerate visualization with new parameters (D3 only)
  const regenerateVisualization = async (
    type: 'sankey' | 'funnel',
    metric: 'users' | 'sessions' | 'custom',
  ) => {
    console.log(`🎨 Regenerating ${type} visualization with ${metric} metric`);

    if (!analysisId) {
      console.warn('No analysisId available for visualization');
      showToast(
        'No analysis data available. Please run a query first.',
        'error',
      );
      return;
    }

    await fetchD3Visualization(type, metric, selectedPartitionValue);
  };

  // Regenerate visualization with explicit analysis ID (for Resume functionality) - D3 only
  const regenerateVisualizationWithId = async (
    type: 'sankey' | 'funnel',
    metric: 'users' | 'sessions' | 'custom',
    explicitAnalysisId: string,
  ) => {
    console.log(
      `🎨 Regenerating ${type} visualization with ${metric} metric using analysis ID: ${explicitAnalysisId}`,
    );
    await fetchD3Visualization(
      type,
      metric,
      selectedPartitionValue,
      explicitAnalysisId,
    );
  };

  // Resume side-by-side visualization with explicit analysis ID (for Resume functionality)
  // Uses D3 visualization endpoint (same as updateSideBySideVisualization)
  const resumeSideBySideVisualization = async (
    metric: 'users' | 'sessions' | 'custom',
    explicitAnalysisId: string,
  ) => {
    try {
      console.log(
        `Resuming side-by-side visualization with ${metric} metric using explicit analysis ID: ${explicitAnalysisId}`,
      );

      // Default side-by-side settings since database doesn't store full config
      const defaultLeftChartType = 'sankey';
      const defaultRightChartType = 'funnel';
      const defaultPartition = 'Overall';

      // Fetch D3 data for both left and right sides in parallel (same approach as updateSideBySideVisualization)
      const [leftResponse, rightResponse] = await Promise.all([
        fetch(getFunnelyticsApiUrl('/api/funnelytics/d3-visualization'), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'include',
          body: JSON.stringify({
            analysis_id: explicitAnalysisId,
            visualization_type: defaultLeftChartType,
            metric,
            partition_value: defaultPartition,
            custom_metric_label:
              metric === 'custom' ? customMetricLabel : undefined,
          }),
        }),
        fetch(getFunnelyticsApiUrl('/api/funnelytics/d3-visualization'), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'include',
          body: JSON.stringify({
            analysis_id: explicitAnalysisId,
            visualization_type: defaultRightChartType,
            metric,
            partition_value: defaultPartition,
            custom_metric_label:
              metric === 'custom' ? customMetricLabel : undefined,
          }),
        }),
      ]);

      if (!leftResponse.ok || !rightResponse.ok) {
        throw new Error(
          `HTTP error! Left: ${leftResponse.status}, Right: ${rightResponse.status}`,
        );
      }

      const [leftData, rightData] = await Promise.all([
        leftResponse.json(),
        rightResponse.json(),
      ]);

      console.log('🎨 Resume side-by-side D3 responses:', {
        leftSuccess: leftData.success,
        rightSuccess: rightData.success,
      });

      if (leftData.success && rightData.success) {
        // Update the D3 visualization data and UI state
        setLeftD3Data(leftData.data);
        setRightD3Data(rightData.data);
        setLeftPartition(defaultPartition);
        setRightPartition(defaultPartition);
        setLeftChartType(defaultLeftChartType);
        setRightChartType(defaultRightChartType);
        console.log(
          `✅ Successfully resumed side-by-side visualization with ${metric} metric using analysis ID: ${explicitAnalysisId}`,
        );
      } else {
        throw new Error('Invalid response from server');
      }
    } catch (error) {
      console.error('Failed to resume side-by-side visualization:', error);
      const errorMessage =
        error instanceof Error ? error.message : 'Unknown error occurred';
      showToast(
        `Failed to resume side-by-side visualization: ${errorMessage}`,
        'error',
      );
      throw error; // Re-throw so the resume function can handle it
    }
  };

  // Fetch trend line data for conversion rate over time
  // Aggregate trend data by granularity (frontend-side aggregation)
  const aggregateTrendData = (
    rawData: TrendLineDataPoint[],
    granularity: 'daily' | 'weekly' | 'monthly' | 'yearly',
    partitionFilter: string, // Single partition value (e.g., 'SG', 'All', 'iOS')
    cityFilters: string[], // Legacy parameter - ignored for partition-based filtering
  ): TrendLineDataPoint[] => {
    // Filter by partition value first
    const filteredData = rawData.filter((d) => {
      // Support both new partition_value and legacy country_code/city_name
      const partitionValue = normalizePartitionValue(
        (d as any).partition_value ?? d.country_code,
        'All',
      );

      // For 'All', use overall aggregated data
      if (partitionFilter === 'All') {
        return partitionValue === 'All';
      }
      // For specific partition value, match that value
      return partitionValue === partitionFilter;
    });

    if (granularity === 'daily') {
      return filteredData;
    }

    // Group by time period, partition_value, and pair_id for aggregation
    const grouped: Record<string, TrendLineDataPoint[]> = {};

    filteredData.forEach((point) => {
      const date = new Date(point.time_period);
      let periodKey: string;

      if (granularity === 'weekly') {
        // Get Monday of the week
        const day = date.getDay();
        const diff = date.getDate() - day + (day === 0 ? -6 : 1);
        const monday = new Date(date);
        monday.setDate(diff);
        [periodKey] = monday.toISOString().split('T');
      } else if (granularity === 'monthly') {
        periodKey = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-01`;
      } else {
        // yearly
        periodKey = `${date.getFullYear()}-01-01`;
      }

      // Include partition_value in the key to keep different partitions separate
      const partitionValue = normalizePartitionValue(
        (point as any).partition_value ?? point.country_code,
        'All',
      );
      const key = `${periodKey}_${partitionValue}_${point.pair_id}`;
      if (!grouped[key]) {
        grouped[key] = [];
      }
      grouped[key].push(point);
    });

    // Aggregate each group - sum up all metric counts
    return Object.entries(grouped)
      .map(([key, points]) => {
        // Aggregate user counts
        const totalSourceUserCount = points.reduce(
          (sum, p) => sum + (p.source_user_count || 0),
          0,
        );
        const totalTargetUserCount = points.reduce(
          (sum, p) => sum + (p.target_user_count || 0),
          0,
        );
        const totalConversionUserCount = points.reduce(
          (sum, p) => sum + (p.conversion_user_count || 0),
          0,
        );

        // Aggregate session counts
        const totalSourceSessionCount = points.reduce(
          (sum, p) => sum + (p.source_session_count || 0),
          0,
        );
        const totalTargetSessionCount = points.reduce(
          (sum, p) => sum + (p.target_session_count || 0),
          0,
        );
        const totalConversionSessionCount = points.reduce(
          (sum, p) => sum + (p.conversion_session_count || 0),
          0,
        );

        // Support both new and legacy formats
        const partitionValue = normalizePartitionValue(
          (points[0] as any).partition_value ?? points[0].country_code,
          'All',
        );
        const keyParts = key.split('_');
        const timePeriod = keyParts[0]; // First part is the time period

        return {
          time_period: timePeriod,
          partition_value: partitionValue,
          pair_id: points[0].pair_id,
          pair_label: points[0].pair_label,
          source_event: points[0].source_event,
          target_event: points[0].target_event,
          // User metrics
          source_user_count: totalSourceUserCount,
          target_user_count: totalTargetUserCount,
          conversion_user_count: totalConversionUserCount,
          // Session metrics
          source_session_count: totalSourceSessionCount,
          target_session_count: totalTargetSessionCount,
          conversion_session_count: totalConversionSessionCount,
        } as any;
      })
      .sort((a, b) => a.time_period.localeCompare(b.time_period));
  };

  const fetchTrendLineData = async () => {
    if (funnelSteps.length === 0) {
      showToast('Please add at least one funnel step first', 'error');
      return;
    }

    // Check date range limit based on table type
    const isEnterpriseXTable =
      selectedTable === 'grab_x.track_events_v2' ||
      selectedTable === 'x_moveit.track_events_v2' ||
      selectedTable !== 'custom';

    if (isEnterpriseXTable) {
      const maxDays = 7;
      const startDt = new Date(startDate);
      const endDt = new Date(endDate);
      const daysDiff =
        Math.ceil(
          (endDt.getTime() - startDt.getTime()) / (1000 * 60 * 60 * 24),
        ) + 1;

      if (daysDiff > maxDays) {
        setTrendError(
          `Max date range for grab_x.track_events is ${maxDays} days, please select a shorter date range or use your own custom table.`,
        );
        showToast(
          `Max date range for grab_x.track_events is ${maxDays} days`,
          'error',
        );
        return;
      }
    }

    const partitionForQuery = resolvePartitionForQuery();
    if (!partitionForQuery) {
      showToast('Please enter a custom partition column', 'error');
      return;
    }

    setIsLoadingTrend(true);
    setTrendError(null);
    setTrendMaxDays(7);
    setIsTrendDateLimited(isEnterpriseXTable);

    try {
      // Build request payload - always fetch daily data with BOTH user and session counts
      const requestData = {
        start_date: startDate,
        end_date: endDate,
        country_code: countryCode.length > 0 ? countryCode : [],
        city_names: cityName.length > 0 ? cityName : [],
        ost_type: osType.length > 0 ? osType : [],
        funnel_steps: funnelSteps,
        granularity: 'daily', // Always fetch daily - frontend aggregates
        metric: 'users', // Query returns both users and sessions, this is just for logging
        partition: partitionForQuery,
        analysis_id: analysisId, // Include analysis_id for caching trend results
        table_config:
          selectedTable === 'custom'
            ? customTableConfig
            : { table_name: selectedTable },
      };

      console.log('📈 Fetching trend line data:', requestData);
      console.log('📈 Selected table:', selectedTable);
      console.log('📈 Table config:', requestData.table_config);
      console.log('📈 Funnel steps count:', funnelSteps.length);
      console.log(
        '📈 Funnel steps details:',
        funnelSteps.map((s, i) => ({
          step: i + 1,
          sourceEvents: s.sourceEvents?.length || 0,
          targetEvents: s.targetEvents?.length || 0,
          sourceEventName: s.sourceEventName,
          targetEventName: s.targetEventName,
        })),
      );

      const response = await fetch(
        getFunnelyticsApiUrl('/api/funnelytics/execute-trend-query'),
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'include',
          body: JSON.stringify(requestData),
        },
      );

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();

      if (!data.success) {
        throw new Error(
          data.message || data.error || 'Failed to fetch trend data',
        );
      }

      console.log('📈 Trend line data received:', {
        dataPoints: data.data_points?.length || 0,
        pairSummaries: data.pair_summaries?.length || 0,
        availablePartitionValues:
          (data.available_partition_values || data.available_countries)
            ?.length || 0,
        partition: data.partition,
      });

      // Store raw data
      const rawData = data.data_points || [];
      setTrendLineRawData(rawData);

      // Store available partition values (support both new and legacy format)
      const availableValues = normalizePartitionOptions(
        data.available_partition_values || data.available_countries || ['All'],
        'All',
      );
      console.log('📈 Setting available partition values:', availableValues);
      setTrendAvailableCountries(availableValues);
      setTrendAvailableCities([]); // Clear cities since we're using partition values now

      // Reset filters and set initial aggregated data (All = show overall)
      setTrendSelectedPartition('All');
      setTrendSelectedCities([]);

      // Apply initial aggregation (All = show overall)
      const aggregatedData = aggregateTrendData(
        rawData,
        trendGranularity,
        'All',
        [],
      );
      setTrendLineData(aggregatedData);
      setTrendLineSummaries(data.pair_summaries || []);

      // Always auto-select all pairs when fetching new data
      if (data.pair_summaries?.length > 0) {
        setSelectedTrendPairs(
          data.pair_summaries.map((s: TrendLinePairSummary) => s.pair_id),
        );
      } else {
        setSelectedTrendPairs([]);
      }

      if (editingPublishedAnalysisId) setHasUnconfirmedChanges(true);
      showToast(`Trend data loaded: ${rawData.length} data points`, 'success');
    } catch (error) {
      console.error('Failed to fetch trend line data:', error);
      const errorMessage =
        error instanceof Error ? error.message : 'Unknown error occurred';
      setTrendError(errorMessage);
      showToast(`Failed to fetch trend data: ${errorMessage}`, 'error');
    } finally {
      setIsLoadingTrend(false);
    }
  };

  // Handle trend granularity change - aggregate on frontend, no re-fetch needed
  const handleTrendGranularityChange = (
    newGranularity: 'daily' | 'weekly' | 'monthly' | 'yearly',
  ) => {
    setTrendGranularity(newGranularity);
    // Re-aggregate existing data with new granularity (no backend call needed)
    if (trendLineRawData.length > 0) {
      const aggregatedData = aggregateTrendData(
        trendLineRawData,
        newGranularity,
        trendSelectedPartition,
        [],
      );
      setTrendLineData(aggregatedData);
    }
  };

  // Handle trend partition filter change (single-select)
  const handleTrendPartitionChange = (partitionValue: string) => {
    setTrendSelectedPartition(partitionValue);
    if (trendLineRawData.length > 0) {
      const aggregatedData = aggregateTrendData(
        trendLineRawData,
        trendGranularity,
        partitionValue,
        [],
      );
      setTrendLineData(aggregatedData);
    }
  };

  // Legacy handler - kept for compatibility
  const handleTrendCityChange = (cities: string[]) => {
    setTrendSelectedCities(cities);
    // No longer used for partition-based filtering
  };

  // Handle trend pair rename
  const handleTrendPairRename = (pairId: string, newName: string) => {
    setTrendPairAliases((prev) => ({
      ...prev,
      [pairId]: newName,
    }));
    showToast(`Renamed conversion pair to "${newName}"`, 'success');
  };

  // Handle trend pair selection toggle
  const handleTrendPairToggle = (pairId: string) => {
    setSelectedTrendPairs((prev) => {
      if (prev.includes(pairId)) {
        return prev.filter((id) => id !== pairId);
      }
      return [...prev, pairId];
    });
  };

  // Update side-by-side visualization (using D3)
  const [isLoadingSideBySide, setIsLoadingSideBySide] = useState(false);

  const updateSideBySideVisualization = async (
    overrideMetric?: 'users' | 'sessions' | 'custom',
  ) => {
    if (!analysisId) {
      console.warn(
        '⚠️ Cannot fetch side-by-side data - no analysisId available',
      );
      showToast(
        'No analysis data available. Please run a query first.',
        'error',
      );
      return;
    }

    try {
      setIsLoadingSideBySide(true);

      // Use override metric if provided, otherwise use current state
      const metricToUse = overrideMetric || selectedMetric;

      console.log('🎨 Updating side-by-side visualization with D3');
      console.log(`Using analysis ID: ${analysisId}`);
      console.log('Side-by-side config:', {
        metric: metricToUse,
        leftPartition,
        rightPartition,
        leftChartType,
        rightChartType,
      });

      // Fetch D3 data for both left and right sides in parallel
      const [leftResponse, rightResponse] = await Promise.all([
        fetch(getFunnelyticsApiUrl('/api/funnelytics/d3-visualization'), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'include',
          body: JSON.stringify({
            analysis_id: analysisId,
            visualization_type: leftChartType,
            metric: metricToUse,
            partition_value: leftPartition,
            customMetricLabel:
              metricToUse === 'custom' ? customMetricLabel : undefined,
          }),
        }),
        fetch(getFunnelyticsApiUrl('/api/funnelytics/d3-visualization'), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'include',
          body: JSON.stringify({
            analysis_id: analysisId,
            visualization_type: rightChartType,
            metric: metricToUse,
            partition_value: rightPartition,
            customMetricLabel:
              metricToUse === 'custom' ? customMetricLabel : undefined,
          }),
        }),
      ]);

      if (!leftResponse.ok || !rightResponse.ok) {
        throw new Error(
          `HTTP error! Left: ${leftResponse.status}, Right: ${rightResponse.status}`,
        );
      }

      const [leftData, rightData] = await Promise.all([
        leftResponse.json(),
        rightResponse.json(),
      ]);

      console.log('🎨 Side-by-side D3 responses:', {
        leftSuccess: leftData.success,
        rightSuccess: rightData.success,
      });

      if (leftData.success && rightData.success) {
        setLeftD3Data(leftData.data);
        setRightD3Data(rightData.data);
        console.log('✅ Side-by-side D3 visualization successful');
        showToast('Side-by-side comparison updated!', 'success');
      } else {
        throw new Error('Invalid response from server');
      }
    } catch (error) {
      console.error('❌ Failed to create side-by-side visualization:', error);
      const errorMessage =
        error instanceof Error ? error.message : 'Unknown error occurred';
      showToast(
        `Failed to create side-by-side visualization: ${errorMessage}`,
        'error',
      );
    } finally {
      setIsLoadingSideBySide(false);
    }
  };

  const [results, setResults] = useState('');
  const [rawQueryResults, setRawQueryResults] = useState<any[]>([]);
  const [queryResultsMetadata, setQueryResultsMetadata] = useState<{
    title: string;
    statusMessage?: string;
    statusColor: 'green' | 'blue' | 'gray';
  } | null>(null);
  const [visualization, setVisualization] = useState('');

  // D3 visualization state - D3 only (no Plotly fallback)
  const [d3SankeyData, setD3SankeyData] = useState<D3SankeyData | null>(null);
  const [d3FunnelData, setD3FunnelData] = useState<D3FunnelData | null>(null);
  const [isLoadingD3, setIsLoadingD3] = useState(false);

  // Hover state for chart → screenshot panel sync
  const [hoveredScreenKeys, setHoveredScreenKeys] = useState<string[]>([]);

  // Enriched steps with images fetched from state image cache
  const [enrichedScreenshotSteps, setEnrichedScreenshotSteps] = useState<
    FunnelStepForScreenshots[] | null
  >(null);

  // Cache funnel steps so switching chart types keeps the correct screens
  const [cachedFunnelSteps, setCachedFunnelSteps] = useState<
    FunnelStepForScreenshots[]
  >([]);

  useEffect(() => {
    if (d3FunnelData?.steps?.length) {
      const { steps } = d3FunnelData;
      setCachedFunnelSteps(
        steps.map((step, i) => {
          // Parse state/event/where directly from the d3 step label (authoritative).
          // Label format from backend: "STATE - EVENT" or "STATE - EVENT - WHERE_CLAUSE"
          const parts = step.label.split(' - ');
          const parsedState = parts[0]?.trim() || '';
          const parsedEvent = parts[1]?.trim() || '';
          const parsedWhere = parts.slice(2).join(' - ').trim();
          return {
            id: step.id,
            label: step.label,
            sourceStateName: parsedState,
            sourceEventName: parsedEvent,
            sourceEventWhere: parsedWhere,
            sourceEventParam: '',
            targetStateName: parsedState,
            targetEventName: parsedEvent,
            targetEventWhere: parsedWhere,
            targetEventParam: '',
            sourceImages: step.sourceImages || [],
            targetImages: step.targetImages || [],
          };
        }),
      );
    }
  }, [d3FunnelData, funnelSteps]);

  // Always use the best available source for the screenshots panel
  const screenshotPanelSteps: FunnelStepForScreenshots[] = useMemo(() => {
    if (cachedFunnelSteps.length > 0) return cachedFunnelSteps;
    return enrichedScreenshotSteps || [];
  }, [cachedFunnelSteps, enrichedScreenshotSteps]);

  const handleSankeyNodeHover = useCallback(
    (nodeId: string | null, nodeLabel?: string) => {
      if (nodeId === null || !nodeLabel) {
        setHoveredScreenKeys([]);
      } else {
        const key = buildScreenKeyFromLabel(nodeLabel);
        setHoveredScreenKeys(key ? [key] : []);
      }
    },
    [],
  );

  const handleSankeyLinkHover = useCallback(
    (
      sourceNodeId: string | null,
      targetNodeId: string | null,
      sourceLabel?: string,
      targetLabel?: string,
    ) => {
      if (sourceNodeId === null || targetNodeId === null) {
        setHoveredScreenKeys([]);
      } else {
        const keys = [sourceLabel, targetLabel]
          .map((l) => (l ? buildScreenKeyFromLabel(l) : ''))
          .filter(Boolean);
        setHoveredScreenKeys([...new Set(keys)]);
      }
    },
    [],
  );

  const handleTrendLineHover = useCallback(
    (pairId: string | null, sourceEvent?: string, targetEvent?: string) => {
      if (pairId === null || (!sourceEvent && !targetEvent)) {
        setHoveredScreenKeys([]);
      } else {
        // source_event/target_event = source_display from backend = "STATE/event_clean"
        // The card key is built from buildScreenKey(state, source_display, ...) because
        // the Sankey/Funnel node label is "STATE - source_display" and parsedEvent = source_display.
        // So use the ENTIRE source_event as the eventName, and only the prefix before '/' as state.
        const parseTrendEvent = (eventStr: string): string[] =>
          eventStr.split(' OR ').map((part) => {
            const trimmed = part.trim();
            const slashIdx = trimmed.indexOf('/');
            if (slashIdx === -1) return buildScreenKeyFromLabel(trimmed);
            const state = trimmed.slice(0, slashIdx).trim();
            return buildScreenKey(state, trimmed, '', '');
          });
        const keys = [sourceEvent, targetEvent]
          .filter(Boolean)
          .flatMap((l) => parseTrendEvent(l!))
          .filter(Boolean);
        setHoveredScreenKeys([...new Set(keys)]);
      }
    },
    [],
  );

  // Node/Step label overrides for renaming on the fly (scoped per analysis)
  const [labelOverrides, setLabelOverrides] = useState<Record<string, string>>(
    {},
  );
  const [isRenameModalOpen, setIsRenameModalOpen] = useState(false);
  const [renamingNodeId, setRenamingNodeId] = useState<string | null>(null);
  const [renamingNodeLabel, setRenamingNodeLabel] = useState('');

  const [isLoading, setIsLoading] = useState(false);
  const [canInterrupt, setCanInterrupt] = useState(false);
  const [abortController, setAbortController] =
    useState<AbortController | null>(null);
  const [userInterrupted, setUserInterrupted] = useState(false);
  const userInterruptedRef = useRef(false); // Synchronous ref for immediate access
  const [insights, setInsights] = useState('');
  const [newInsightsPrompt, setNewInsightsPrompt] = useState('');
  const [isRegeneratingInsights, setIsRegeneratingInsights] = useState(false);

  // Debug mode state
  const [isDebugMode, setIsDebugMode] = useState(false);
  const [debugQueryHtml, setDebugQueryHtml] = useState('');

  // Expose setResults and setInsights to window for debug query execution
  useEffect(() => {
    (window as any).setResults = setResults;
    (window as any).setInsights = setInsights;
    (window as any).setRawQueryResults = setRawQueryResults;
    (window as any).setQueryResultsMetadata = setQueryResultsMetadata;
    (window as any).setVisualization = setVisualization;

    return () => {
      // Clean up on unmount
      delete (window as any).setResults;
      delete (window as any).setInsights;
      delete (window as any).setRawQueryResults;
      delete (window as any).setQueryResultsMetadata;
      delete (window as any).setVisualization;
    };
  }, []);

  // Query management state
  const [editingQueryId, setEditingQueryId] = useState<string | null>(null);
  const [editingQueryName, setEditingQueryName] = useState('');

  // Visualization controls state
  const [selectedVisualizationType, setSelectedVisualizationType] = useState<
    'sankey' | 'funnel' | 'side_by_side' | 'trend_line'
  >('funnel');
  const [selectedMetric, setSelectedMetric] = useState<
    'users' | 'sessions' | 'custom'
  >('users');

  // Custom metric state
  const [customMetricExpression, setCustomMetricExpression] =
    useState<string>('');
  const [customMetricLabel, setCustomMetricLabel] = useState<string>('');
  const [isCustomMetricExpanded, setIsCustomMetricExpanded] =
    useState<boolean>(false);

  // Side-by-side specific state
  const [leftPartition, setLeftPartition] = useState('Overall');
  const [rightPartition, setRightPartition] = useState('Overall');
  const [leftChartType, setLeftChartType] = useState<'sankey' | 'funnel'>(
    'sankey',
  );
  const [rightChartType, setRightChartType] = useState<'sankey' | 'funnel'>(
    'funnel',
  );

  // Side-by-side D3 data (left and right charts)
  const [leftD3Data, setLeftD3Data] = useState<
    D3SankeyData | D3FunnelData | null
  >(null);
  const [rightD3Data, setRightD3Data] = useState<
    D3SankeyData | D3FunnelData | null
  >(null);

  // Trend line state
  const [trendLineRawData, setTrendLineRawData] = useState<
    TrendLineDataPoint[]
  >([]); // Raw daily data from backend
  const [trendLineData, setTrendLineData] = useState<TrendLineDataPoint[]>([]); // Filtered/aggregated data for display
  const [trendLineSummaries, setTrendLineSummaries] = useState<
    TrendLinePairSummary[]
  >([]);
  const [selectedTrendPairs, setSelectedTrendPairs] = useState<string[]>([]);
  const [trendPairAliases, setTrendPairAliases] = useState<
    Record<string, string>
  >({});
  const [trendGranularity, setTrendGranularity] = useState<
    'daily' | 'weekly' | 'monthly' | 'yearly'
  >('daily');
  const [trendMetric, setTrendMetric] = useState<'users' | 'sessions'>('users');
  const [isLoadingTrend, setIsLoadingTrend] = useState(false);
  const [trendError, setTrendError] = useState<string | null>(null);
  const [trendMaxDays, setTrendMaxDays] = useState<number>(7);
  const [isTrendDateLimited, setIsTrendDateLimited] = useState<boolean>(true);
  // Trend line filtering
  const [trendAvailableCountries, setTrendAvailableCountries] = useState<
    string[]
  >(['All']);
  const [trendAvailableCities, setTrendAvailableCities] = useState<string[]>([
    'All',
  ]);
  const [trendSelectedPartition, setTrendSelectedPartition] =
    useState<string>('All'); // Single-select partition value
  const [trendSelectedCities, setTrendSelectedCities] = useState<string[]>([]); // Legacy - kept for compatibility

  // App Type filter state
  const [selectedAppType, setSelectedAppType] = useState<
    'dax' | 'pax' | 'mex' | 'all'
  >('pax');

  // Source Table selector state
  const [selectedTable, setSelectedTable] = useState<string>(
    'grab_x.track_events_v2',
  );

  // Custom table configuration state
  const [customTableConfig, setCustomTableConfig] = useState<{
    table_name: string;
    user_id_expr: string;
    session_id_expr: string;
    timestamp_expr: string;
    date_partition_expr: string;
    scope_expr: string;
    state_expr: string;
    event_expr: string;
    city_id_expr: string;
    ost_expr?: string;
  }>({
    table_name: '',
    user_id_expr: '',
    session_id_expr: '',
    timestamp_expr: '',
    date_partition_expr: '',
    scope_expr: '',
    state_expr: '',
    event_expr: '',
    city_id_expr: '',
    ost_expr: '',
  });

  // Debug useEffect to monitor state changes after loading from shared analysis
  useEffect(() => {
    console.log('🔍 State Debug - Current filter values:', {
      countryCode,
      cityName,
      osType,
      startDate,
      endDate,
      selectedAppType,
      funnelStepsCount: funnelSteps.length,
    });
  }, [
    countryCode,
    cityName,
    osType,
    startDate,
    endDate,
    selectedAppType,
    funnelSteps,
  ]);

  // Source State selection
  const [selectedSourceState, setSelectedSourceState] = useState('');
  const [selectedSourceStateKey, setSelectedSourceStateKey] = useState('');
  const [sourceStateImageDetails, setSourceStateImageDetails] = useState<
    StateImageDetail[]
  >([]);
  const [filteredSourceImages, setFilteredSourceImages] = useState<
    StateImageDetail[]
  >([]);
  const [sourceImageIndex, setSourceImageIndex] = useState(0);

  // Target State selection
  const [selectedTargetState, setSelectedTargetState] = useState('');
  const [selectedTargetStateKey, setSelectedTargetStateKey] = useState('');
  const [targetStateImageDetails, setTargetStateImageDetails] = useState<
    StateImageDetail[]
  >([]);
  const [filteredTargetImages, setFilteredTargetImages] = useState<
    StateImageDetail[]
  >([]);
  const [targetImageIndex, setTargetImageIndex] = useState(0);
  const [targetStateManuallySelected, setTargetStateManuallySelected] =
    useState(false);

  // Images are now loaded directly from Scribe with CSS overlays for bounding boxes
  // No need for processed image URLs anymore

  // State for image modal
  const [isImageModalOpen, setIsImageModalOpen] = useState(false);
  const [modalImageUrl, setModalImageUrl] = useState<string | null>(null);
  const [modalImageAlt, setModalImageAlt] = useState<string>('');
  const [modalImages, setModalImages] = useState<any[]>([]);
  const [modalCurrentIndex, setModalCurrentIndex] = useState(0);
  const [modalBoundingBoxesAdded, setModalBoundingBoxesAdded] = useState(false);
  const [modalBoundingBoxImageId, setModalBoundingBoxImageId] =
    useState<string>('');
  const [modalEventName, setModalEventName] = useState<string>('');
  const [modalIsTarget, setModalIsTarget] = useState<boolean>(false);

  // Add resize event listener to reposition bounding boxes when window resizes
  useEffect(() => {
    const handleResize = () => {
      // Debounce resize events
      setTimeout(() => {
        console.log('Window resized, repositioning bounding boxes...');

        // Only recreate modal bounding boxes if modal is open and they exist
        if (isImageModalOpen && modalBoundingBoxesAdded) {
          const modalContainer = document.querySelector(
            '.fixed.inset-0.z-50 .relative',
          );
          if (modalContainer) {
            // Clear existing modal bounding boxes and reset state to trigger re-render
            modalContainer
              .querySelectorAll('.bounding-box[data-source="modal"]')
              .forEach((box) => box.remove());
            setModalBoundingBoxesAdded(false);
            setModalBoundingBoxImageId(''); // Clear image ID to force re-render

            // Re-add modal bounding boxes
            if (modalImages.length > 0) {
              const currentImage = modalImages[modalCurrentIndex];
              if (currentImage && modalEventName) {
                const boundingBoxes = getBoundingBoxesForEvent(
                  currentImage,
                  modalEventName,
                );
                if (boundingBoxes.length > 0) {
                  setTimeout(() => {
                    addModalCSSOverlay(
                      currentImage,
                      boundingBoxes,
                      modalIsTarget,
                    );
                  }, 200);
                }
              }
            }
          }
        } else if (isImageModalOpen) {
          console.log('Modal is open but no bounding boxes to reposition');
        }

        // For Add Funnel step form bounding boxes, just log - they will reposition automatically
        // since they use responsive CSS calculations
        const formBoundingBoxes = document.querySelectorAll(
          '.bounding-box:not([data-source="modal"])',
        );
        if (formBoundingBoxes.length > 0) {
          console.log(
            `Found ${formBoundingBoxes.length} form bounding boxes - these will reposition automatically`,
          );
        }
      }, 100);
    };

    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, [
    isImageModalOpen,
    modalImages,
    modalCurrentIndex,
    modalEventName,
    modalIsTarget,
  ]);

  // State for funnel step images
  const [funnelStepImages, setFunnelStepImages] = useState<{
    [key: string]: StateImageDetail[];
  }>({});

  // Interface for image details with annotations
  interface StateImageDetail {
    imageURL: string;
    annotation?: string;
    description?: string;
    updatedBy?: string;
    updatedAt?: number;
    grabDesignID?: string;
    source?: string;
    contentHash?: number;
    aiAnnotationStatus?: string;
  }

  // Form state for adding new steps - simplified to just event selection
  const [formSourceEvent, setFormSourceEvent] = useState('');
  const [formTargetEvent, setFormTargetEvent] = useState('');
  const [formSourceEventData, setFormSourceEventData] =
    useState<EventOption | null>(null);
  const [formTargetEventData, setFormTargetEventData] =
    useState<EventOption | null>(null);
  const [formSourceEventParam, setFormSourceEventParam] = useState('');
  const [formTargetEventParam, setFormTargetEventParam] = useState('');

  // Multi-event selection state (NEW)
  const [sourceEventsList, setSourceEventsList] = useState<StateEventOption[]>(
    [],
  );
  const [targetEventsList, setTargetEventsList] = useState<StateEventOption[]>(
    [],
  );
  const [showAddStepForm, setShowAddStepForm] = useState(false);

  // WHERE conditions state (FUN-51)
  const [sourceWhereConditions, setSourceWhereConditions] = useState<string[]>([
    '',
  ]);
  const [targetWhereConditions, setTargetWhereConditions] = useState<string[]>([
    '',
  ]);
  const [sourceWhereOperators, setSourceWhereOperators] = useState<string[]>([
    'AND',
  ]);
  const [targetWhereOperators, setTargetWhereOperators] = useState<string[]>([
    'AND',
  ]);
  const [showSourceWhereConditions, setShowSourceWhereConditions] =
    useState(false);
  const [showTargetWhereConditions, setShowTargetWhereConditions] =
    useState(false);

  // Description field state (FUN-58)
  const [funnelName, setFunnelName] = useState('');
  const [funnelDescription, setFunnelDescription] = useState('');
  const [showDescriptionModal, setShowDescriptionModal] = useState(false);

  // Auto-populate target state when source state changes (only if target state is empty and not manually selected)
  useEffect(() => {
    if (
      selectedSourceState &&
      !selectedTargetState &&
      !targetStateManuallySelected
    ) {
      setSelectedTargetState(selectedSourceState);
      // Also auto-populate target state key and image
      if (selectedSourceStateKey) {
        setSelectedTargetStateKey(selectedSourceStateKey);
        // When target state is auto-populated to match source state,
        // fetch the target images immediately
        console.log(
          'Auto-populating target state images for:',
          selectedSourceStateKey,
        );
        fetchStateDetails(selectedSourceStateKey).then((imageDetails) => {
          console.log(
            'Fetched target state images:',
            imageDetails.length,
            'images',
          );
          setTargetStateImageDetails(imageDetails);
          // Filter images based on selected target event
          const eventName = formTargetEventData?.eventName || '';
          const filtered = filterImagesByEvent(imageDetails, eventName);
          console.log(
            'Filtered target images:',
            filtered.length,
            'images for event:',
            eventName || 'no event',
          );
          setFilteredTargetImages(filtered);
          setTargetImageIndex(0);
        });
      } else {
        // If no source state key, clear target images
        console.log('No source state key, clearing target images');
        setTargetStateImageDetails([]);
        setFilteredTargetImages([]);
        setTargetImageIndex(0);
      }
    }
  }, [
    selectedSourceState,
    selectedSourceStateKey,
    formTargetEventData?.eventName,
    selectedTargetState,
    targetStateManuallySelected,
  ]);

  // Function to fetch state details and images
  const fetchStateDetails = async (
    stateKey: string,
  ): Promise<StateImageDetail[]> => {
    if (!stateKey) return [];

    try {
      const response = await fetch(
        getFunnelyticsApiUrl(
          `/api/funnelytics/state-details/${encodeURIComponent(stateKey)}`,
        ),
        {
          headers: {
            accept: 'application/json',
          },
          credentials: 'include',
        },
      );

      if (!response.ok) {
        console.error(`Failed to fetch state details: ${response.status}`);
        return [];
      }

      const data = await response.json();

      if (data.error) {
        console.error('State details API error:', data.error);
        return [];
      }

      if (
        data.state?.stateImageDetails &&
        data.state.stateImageDetails.length > 0
      ) {
        // Return all available image details (including annotations)
        return data.state.stateImageDetails.filter(
          (detail: any) => detail.imageURL,
        );
      }

      return [];
    } catch (error) {
      console.error('Error fetching state details:', error);
      return [];
    }
  };

  // Images are now loaded directly from Scribe without crossOrigin attribute
  // Scribe images appear to be publicly accessible

  // Helper function to construct proper state key from funnel step data
  const constructStateKey = (stateName: string, scope: string): string => {
    // The scope in funnel steps is like "pax.track.leanplum" or "pax.track.cx"
    // But the actual state key should be "mobile:pax:stateName"
    // We need to extract the app type from the scope

    if (!stateName || !scope) return '';

    // Extract app type from scope (first part before first dot)
    const [appType] = scope.split('.'); // "pax", "dax", "mex"

    // Construct proper state key format
    const stateKey = `mobile:${appType}:${stateName}`;
    return stateKey;
  };

  // Function to fetch images for a funnel step
  const fetchImagesForStep = async (step: FunnelStep) => {
    const cacheKey = `${step.sourceStateName}-${step.targetStateName}`;

    // Check if already cached
    if (funnelStepImages[cacheKey]) {
      return funnelStepImages[cacheKey];
    }

    try {
      const images: StateImageDetail[] = [];

      // Fetch source state images if available
      if (step.sourceStateName && step.sourceScope && step.sourceEventName) {
        const sourceStateKey = constructStateKey(
          step.sourceStateName,
          step.sourceScope,
        );
        const sourceImages = await fetchStateDetails(sourceStateKey);
        if (sourceImages.length > 0) {
          // Filter for images that have the source event
          const filteredSourceImages = filterImagesByEvent(
            sourceImages,
            step.sourceEventName,
          );
          images.push(
            ...filteredSourceImages.map((img) => ({
              ...img,
              stepType: 'source' as any,
            })),
          );
        }
      }

      // Fetch target state images if available
      if (step.targetStateName && step.targetScope && step.targetEventName) {
        const targetStateKey = constructStateKey(
          step.targetStateName,
          step.targetScope,
        );
        const targetImages = await fetchStateDetails(targetStateKey);
        if (targetImages.length > 0) {
          // Filter for images that have the target event
          const filteredTargetImages = filterImagesByEvent(
            targetImages,
            step.targetEventName,
          );
          images.push(
            ...filteredTargetImages.map((img) => ({
              ...img,
              stepType: 'target' as any,
            })),
          );
        }
      }

      // Cache the results
      setFunnelStepImages((prev) => ({
        ...prev,
        [cacheKey]: images,
      }));

      return images;
    } catch (error) {
      console.error('Error fetching images for funnel step:', error);
      return [];
    }
  };

  // Component to display image with bounding box for funnel step
  const FunnelStepImage = ({
    step,
    eventName,
    isTarget = false,
  }: {
    step: FunnelStep;
    eventName: string;
    isTarget: boolean;
  }) => {
    const [imageDetails, setImageDetails] = useState<StateImageDetail[]>([]);
    const [filteredImages, setFilteredImages] = useState<StateImageDetail[]>(
      [],
    );
    const [currentImageIndex, setCurrentImageIndex] = useState(0);
    const [isLoading, setIsLoading] = useState(true);
    const [processedImageUrl, setProcessedImageUrl] = useState<string | null>(
      null,
    );
    const [boundingBoxes, setBoundingBoxes] = useState<any[]>([]);
    const [useCssOverlay, setUseCssOverlay] = useState(false);
    const [boundingBoxesAdded, setBoundingBoxesAdded] = useState(false);
    const [currentImageUrl, setCurrentImageUrl] = useState<string | null>(null);

    // Cleanup function to remove bounding boxes
    const cleanupBoundingBoxes = () => {
      const container = document.querySelector(
        `[data-funnel-step-image="${step.sourceStateName}-${step.targetStateName}-${isTarget ? 'target' : 'source'}"]`,
      );
      if (container) {
        container
          .querySelectorAll('.bounding-box')
          .forEach((box) => box.remove());
        console.log(
          `FUNNEL STEP ${isTarget ? 'TARGET' : 'SOURCE'}: Cleaned up bounding boxes`,
        );
      }
    };

    useEffect(() => {
      const loadImage = async () => {
        // Clean up any existing bounding boxes first
        cleanupBoundingBoxes();

        // Reset bounding boxes flag when loading new image
        setBoundingBoxesAdded(false);
        setCurrentImageUrl(null);

        if (!step.sourceStateName && !step.targetStateName) {
          setIsLoading(false);
          return;
        }

        try {
          const stateName = isTarget
            ? step.targetStateName
            : step.sourceStateName;
          const scope = isTarget ? step.targetScope : step.sourceScope;
          if (!stateName || !scope) {
            setIsLoading(false);
            return;
          }

          const stateKey = constructStateKey(stateName, scope);
          const images = await fetchStateDetails(stateKey);
          if (images.length > 0) {
            setImageDetails(images);

            // Only process images and bounding boxes if an event is selected
            if (eventName && eventName.trim() !== '') {
              // Filter for images that have the event
              const filtered = filterImagesByEvent(images, eventName);
              setFilteredImages(filtered);
              setCurrentImageIndex(0);

              if (filtered.length > 0) {
                const selectedImage = filtered[0];

                // Load image directly and add bounding boxes via CSS overlay
                const boundingBoxes = getBoundingBoxesForEvent(
                  selectedImage,
                  eventName,
                );
                if (boundingBoxes.length > 0) {
                  console.log(
                    `Loading funnel step image with ${boundingBoxes.length} bounding boxes for CSS overlay:`,
                    selectedImage.imageURL,
                  );
                  // Use direct image URL - bounding boxes will be added via CSS overlay in onLoad
                  setProcessedImageUrl(selectedImage.imageURL);
                  setBoundingBoxes(boundingBoxes);
                  setUseCssOverlay(true);
                } else {
                  setProcessedImageUrl(selectedImage.imageURL);
                }
              } else {
                // No images match the event, show first image without bounding boxes
                console.log(
                  `No images found for event "${eventName}", showing first image without bounding boxes`,
                );
                setFilteredImages(images);
                setCurrentImageIndex(0);
                setProcessedImageUrl(images[0].imageURL);
                setUseCssOverlay(false);
                setBoundingBoxes([]);
              }
            } else {
              // No event selected yet, just show the first image without bounding boxes
              setFilteredImages(images);
              setCurrentImageIndex(0);
              setProcessedImageUrl(images[0].imageURL);
              setUseCssOverlay(false);
              setBoundingBoxes([]);
            }
          }
        } catch (error) {
          console.error('Error loading funnel step image:', error);
        } finally {
          setIsLoading(false);
        }
      };

      loadImage();
    }, [step, eventName, isTarget, selectedAppType]);

    // Cleanup when event name changes
    useEffect(() => {
      cleanupBoundingBoxes();
      setBoundingBoxesAdded(false);
    }, [eventName]);

    // Add CSS overlays when event changes (even if image doesn't reload)
    useEffect(() => {
      if (!eventName || !eventName.trim() || filteredImages.length === 0)
        return;

      const container = document.querySelector(
        `[data-funnel-step-image="${step.sourceStateName}-${step.targetStateName}-${isTarget ? 'target' : 'source'}"]`,
      );
      const imgElement = container?.querySelector('img');

      if (!container || !imgElement || !imgElement.complete) return;

      const currentImage = filteredImages[currentImageIndex];
      if (!currentImage) return;

      const boundingBoxes = getBoundingBoxesForEvent(currentImage, eventName);

      if (boundingBoxes.length === 0) {
        console.log(
          `FUNNEL STEP ${isTarget ? 'TARGET' : 'SOURCE'}: No bounding boxes for event ${eventName}`,
        );
        return;
      }

      console.log(
        `FUNNEL STEP ${isTarget ? 'TARGET' : 'SOURCE'}: Adding CSS overlay for ${boundingBoxes.length} bounding boxes on event change`,
      );

      // Remove existing bounding boxes
      container
        .querySelectorAll('.bounding-box')
        .forEach((box) => box.remove());

      // Add new bounding boxes
      boundingBoxes.forEach((box: any) => {
        const boxElement = document.createElement('div');
        boxElement.className = `bounding-box absolute border-4 ${isTarget ? 'border-blue-500 bg-blue-500' : 'border-red-500 bg-red-500'} bg-opacity-30 pointer-events-none z-10`;
        boxElement.setAttribute(
          'data-source',
          `funnel-step-${isTarget ? 'target' : 'source'}`,
        );

        setTimeout(() => {
          const imageNaturalWidth = imgElement.naturalWidth || box.imageWidth;
          const imageNaturalHeight =
            imgElement.naturalHeight || box.imageHeight;
          const containerAspect =
            imgElement.clientWidth / imgElement.clientHeight;
          const imageAspect = imageNaturalWidth / imageNaturalHeight;

          let displayedImageWidth;
          let displayedImageHeight;
          let offsetX = 0;
          let offsetY = 0;

          if (containerAspect > imageAspect) {
            displayedImageHeight = imgElement.clientHeight;
            displayedImageWidth = displayedImageHeight * imageAspect;
            offsetX = (imgElement.clientWidth - displayedImageWidth) / 2;
          } else {
            displayedImageWidth = imgElement.clientWidth;
            displayedImageHeight = displayedImageWidth / imageAspect;
            offsetY = (imgElement.clientHeight - displayedImageHeight) / 2;
          }

          const naturalScaleX =
            imageNaturalWidth / (box.imageWidth || imageNaturalWidth);
          const naturalScaleY =
            imageNaturalHeight / (box.imageHeight || imageNaturalHeight);
          const displayScaleX = displayedImageWidth / imageNaturalWidth;
          const displayScaleY = displayedImageHeight / imageNaturalHeight;

          const left = offsetX + box.x * naturalScaleX * displayScaleX;
          const top = offsetY + box.y * naturalScaleY * displayScaleY;
          const width = box.width * naturalScaleX * displayScaleX;
          const height = box.height * naturalScaleY * displayScaleY;

          boxElement.style.left = `${left}px`;
          boxElement.style.top = `${top}px`;
          boxElement.style.width = `${width}px`;
          boxElement.style.height = `${height}px`;

          container.appendChild(boxElement);
          console.log(`Added CSS box at (${left}, ${top}) ${width}x${height}`);
        }, 50);
      });

      setBoundingBoxesAdded(true);
    }, [
      eventName,
      currentImageIndex,
      filteredImages,
      isTarget,
      step.sourceStateName,
      step.targetStateName,
    ]);

    // Cleanup effect when component unmounts
    useEffect(() => {
      return () => {
        cleanupBoundingBoxes();
      };
    }, []);

    // Pagination functions
    const goToNextImage = () => {
      if (filteredImages.length > 1) {
        setCurrentImageIndex((prev) => (prev + 1) % filteredImages.length);
      }
    };

    const goToPrevImage = () => {
      if (filteredImages.length > 1) {
        setCurrentImageIndex(
          (prev) => (prev - 1 + filteredImages.length) % filteredImages.length,
        );
      }
    };

    // Update image when index changes
    useEffect(() => {
      if (
        filteredImages.length > 0 &&
        currentImageIndex < filteredImages.length
      ) {
        const selectedImage = filteredImages[currentImageIndex];
        setBoundingBoxesAdded(false);
        setCurrentImageUrl(null);

        // Only process bounding boxes if an event is selected
        if (eventName && eventName.trim() !== '') {
          // Load image directly and add bounding boxes via CSS overlay
          const boundingBoxes = getBoundingBoxesForEvent(
            selectedImage,
            eventName,
          );
          if (boundingBoxes.length > 0) {
            console.log(
              `Loading funnel step image ${currentImageIndex + 1}/${filteredImages.length} with ${boundingBoxes.length} bounding boxes for CSS overlay:`,
              selectedImage.imageURL,
            );
            // Use direct image URL - bounding boxes will be added via CSS overlay in onLoad
            setProcessedImageUrl(selectedImage.imageURL);
            setBoundingBoxes(boundingBoxes);
            setUseCssOverlay(true);
          } else {
            setProcessedImageUrl(selectedImage.imageURL);
          }
        } else {
          // No event selected, just show the image without bounding boxes
          setProcessedImageUrl(selectedImage.imageURL);
          setUseCssOverlay(false);
          setBoundingBoxes([]);
        }
      }
    }, [currentImageIndex, filteredImages, eventName, isTarget]);

    if (isLoading) {
      return (
        <div className="flex items-center justify-center h-32 bg-gray-100 dark:bg-gray-700 rounded">
          <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-gray-600"></div>
        </div>
      );
    }

    if (filteredImages.length === 0) {
      return (
        <div className="flex items-center justify-center min-h-32 max-h-48 bg-gray-100 dark:bg-gray-700 rounded text-gray-500 text-xs">
          No image available
        </div>
      );
    }

    const currentImage = filteredImages[currentImageIndex];
    if (!currentImage || !processedImageUrl) {
      return (
        <div className="flex items-center justify-center min-h-32 max-h-48 bg-gray-100 dark:bg-gray-700 rounded text-gray-500 text-xs">
          Loading image...
        </div>
      );
    }

    return (
      <div
        className="relative bg-gray-50 dark:bg-gray-800 min-h-32 w-full flex items-center justify-center rounded overflow-hidden"
        data-funnel-step-image={`${step.sourceStateName}-${step.targetStateName}-${isTarget ? 'target' : 'source'}`}
      >
        <img
          src={processedImageUrl}
          alt={`${isTarget ? 'Target' : 'Source'} state image`}
          className="w-full h-auto max-h-96 object-contain rounded cursor-pointer hover:opacity-90 transition-opacity"
          onClick={() =>
            openImageModal(
              processedImageUrl,
              `${isTarget ? 'Target' : 'Source'} state image (${currentImageIndex + 1}/${filteredImages.length})`,
              filteredImages,
              currentImageIndex,
              eventName,
              isTarget,
            )
          }
          onLoad={(e) => {
            const imgElement = e.currentTarget;
            const container = imgElement.parentElement;

            // Check if this is the same image we're already processing
            if (currentImageUrl === imgElement.src) {
              console.log(
                `FUNNEL STEP ${isTarget ? 'TARGET' : 'SOURCE'}: Image already processed, skipping`,
              );
              return;
            }

            // Update current image URL
            setCurrentImageUrl(imgElement.src);

            // Check if we need to add CSS overlay fallback (same as main viewer)
            const addCSSOverlay = () => {
              if (
                container &&
                eventName &&
                currentImage &&
                !boundingBoxesAdded
              ) {
                console.log(
                  `FUNNEL STEP ${isTarget ? 'TARGET' : 'SOURCE'}: Adding CSS overlay bounding boxes as fallback for image:`,
                  currentImage.imageURL,
                );

                // Remove existing bounding boxes
                container
                  .querySelectorAll('.bounding-box')
                  .forEach((box) => box.remove());

                // Add CSS overlay bounding boxes as fallback
                const boundingBoxes = getBoundingBoxesForEvent(
                  currentImage,
                  eventName,
                );
                console.log(
                  `FUNNEL STEP ${isTarget ? 'TARGET' : 'SOURCE'}: Found ${boundingBoxes.length} bounding boxes for event ${eventName}`,
                );

                // Only add bounding boxes if there are actually some for this event
                if (boundingBoxes.length === 0) {
                  console.log(
                    `FUNNEL STEP ${isTarget ? 'TARGET' : 'SOURCE'}: No bounding boxes found for event ${eventName}, skipping CSS overlay`,
                  );
                  return;
                }

                boundingBoxes.forEach((box: any, index: number) => {
                  const boxElement = document.createElement('div');
                  boxElement.className = `bounding-box absolute border-4 ${isTarget ? 'border-blue-500 bg-blue-500' : 'border-red-500 bg-red-500'} bg-opacity-30 pointer-events-none z-10`;
                  boxElement.setAttribute(
                    'data-source',
                    `funnel-step-${isTarget ? 'target' : 'source'}`,
                  );

                  setTimeout(() => {
                    // Get actual rendered image dimensions and position within container
                    const containerRect = container.getBoundingClientRect();
                    const imgRect = imgElement.getBoundingClientRect();

                    // Calculate the actual displayed image dimensions (accounting for object-contain)
                    const imageNaturalWidth =
                      imgElement.naturalWidth || box.imageWidth;
                    const imageNaturalHeight =
                      imgElement.naturalHeight || box.imageHeight;

                    // Calculate the scale that object-contain applies
                    const containerAspect =
                      imgElement.clientWidth / imgElement.clientHeight;
                    const imageAspect = imageNaturalWidth / imageNaturalHeight;

                    let displayedImageWidth;
                    let displayedImageHeight;
                    let offsetX = 0;
                    let offsetY = 0;

                    if (containerAspect > imageAspect) {
                      // Container is wider - image is constrained by height
                      displayedImageHeight = imgElement.clientHeight;
                      displayedImageWidth = displayedImageHeight * imageAspect;
                      offsetX =
                        (imgElement.clientWidth - displayedImageWidth) / 2;
                    } else {
                      // Container is taller - image is constrained by width
                      displayedImageWidth = imgElement.clientWidth;
                      displayedImageHeight = displayedImageWidth / imageAspect;
                      offsetY =
                        (imgElement.clientHeight - displayedImageHeight) / 2;
                    }

                    console.log(
                      `FUNNEL STEP ${isTarget ? 'TARGET' : 'SOURCE'} CSS Overlay Debug:`,
                      {
                        boxCoords: {
                          x: box.x,
                          y: box.y,
                          width: box.width,
                          height: box.height,
                        },
                        annotationSize: {
                          width: box.imageWidth,
                          height: box.imageHeight,
                        },
                        naturalSize: {
                          width: imageNaturalWidth,
                          height: imageNaturalHeight,
                        },
                        containerSize: {
                          width: imgElement.clientWidth,
                          height: imgElement.clientHeight,
                        },
                        displayedImageSize: {
                          width: displayedImageWidth,
                          height: displayedImageHeight,
                        },
                        offset: { x: offsetX, y: offsetY },
                      },
                    );

                    // Scale from annotation coordinates to natural image size
                    const naturalScaleX =
                      imageNaturalWidth / (box.imageWidth || imageNaturalWidth);
                    const naturalScaleY =
                      imageNaturalHeight /
                      (box.imageHeight || imageNaturalHeight);

                    // Scale from natural size to displayed size
                    const displayScaleX =
                      displayedImageWidth / imageNaturalWidth;
                    const displayScaleY =
                      displayedImageHeight / imageNaturalHeight;

                    // Calculate final position with offset for object-contain centering
                    const left =
                      offsetX + box.x * naturalScaleX * displayScaleX;
                    const top = offsetY + box.y * naturalScaleY * displayScaleY;
                    const width = box.width * naturalScaleX * displayScaleX;
                    const height = box.height * naturalScaleY * displayScaleY;

                    boxElement.style.left = `${left}px`;
                    boxElement.style.top = `${top}px`;
                    boxElement.style.width = `${width}px`;
                    boxElement.style.height = `${height}px`;

                    container.appendChild(boxElement);

                    console.log(
                      `Added CSS bounding box at (${left}, ${top}) with size ${width}x${height}, scales: natural(${naturalScaleX}, ${naturalScaleY}), display(${displayScaleX}, ${displayScaleY}), offset(${offsetX}, ${offsetY})`,
                    );
                  }, 150);
                });

                // Mark bounding boxes as added to prevent duplicates
                setBoundingBoxesAdded(true);

                // Debug: Count all bounding boxes on the page
                setTimeout(() => {
                  const allBoundingBoxes =
                    document.querySelectorAll('.bounding-box');
                  console.log(
                    `FUNNEL STEP ${isTarget ? 'TARGET' : 'SOURCE'}: Total bounding boxes on page: ${allBoundingBoxes.length}`,
                  );
                  allBoundingBoxes.forEach((box, index) => {
                    const source = box.getAttribute('data-source') || 'unknown';
                    console.log(
                      `  Box ${index + 1}: source=${source}, class=${box.className}`,
                    );
                  });
                }, 200);
              }
            };

            // Always use CSS overlay for bounding boxes (no canvas drawing)
            if (eventName && eventName.trim() !== '') {
              const boundingBoxes = getBoundingBoxesForEvent(
                currentImage,
                eventName,
              );
              if (boundingBoxes.length > 0) {
                // Add CSS overlay for funnel steps
                addCSSOverlay();
                console.log(
                  `FUNNEL STEP ${isTarget ? 'TARGET' : 'SOURCE'}: Using CSS overlay for bounding boxes`,
                );
              } else {
                console.log(
                  `FUNNEL STEP ${isTarget ? 'TARGET' : 'SOURCE'}: No bounding boxes for event ${eventName}, skipping CSS overlay`,
                );
              }
            }
          }}
          onError={(e) => {
            console.error('Failed to load funnel step image');
            e.currentTarget.style.display = 'none';
          }}
        />

        {/* Pagination Controls */}
        {filteredImages.length > 1 && (
          <>
            {/* Previous Button */}
            <button
              onClick={goToPrevImage}
              className="absolute left-2 top-1/2 transform -translate-y-1/2 bg-black bg-opacity-50 hover:bg-opacity-70 text-white rounded-full p-2 transition-all"
              title="Previous image"
            >
              <svg
                className="w-4 h-4"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M15 19l-7-7 7-7"
                />
              </svg>
            </button>

            {/* Next Button */}
            <button
              onClick={goToNextImage}
              className="absolute right-2 top-1/2 transform -translate-y-1/2 bg-black bg-opacity-50 hover:bg-opacity-70 text-white rounded-full p-2 transition-all"
              title="Next image"
            >
              <svg
                className="w-4 h-4"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M9 5l7 7-7 7"
                />
              </svg>
            </button>

            {/* Image Counter */}
            <div className="absolute bottom-2 right-2 bg-black bg-opacity-50 text-white px-2 py-1 rounded text-xs">
              {currentImageIndex + 1} / {filteredImages.length}
            </div>
          </>
        )}
      </div>
    );
  };

  // Image Modal Component
  const ImageModal = () => {
    if (!isImageModalOpen || !modalImageUrl) return null;

    return (
      <div
        className="fixed inset-0 z-50 flex items-center justify-center bg-black bg-opacity-75"
        onClick={() => {
          // Clean up only modal bounding boxes when closing
          const modalContainer = document.querySelector(
            '.fixed.inset-0.z-50 .relative',
          );
          if (modalContainer) {
            modalContainer
              .querySelectorAll('.bounding-box[data-source="modal"]')
              .forEach((box) => box.remove());
          }
          setModalBoundingBoxesAdded(false);
          setIsImageModalOpen(false);
        }}
      >
        <div
          className="relative w-[95vw] h-[95vh] mx-4 flex flex-col"
          onClick={(e) => e.stopPropagation()}
        >
          {/* Close Button */}
          <button
            onClick={() => {
              // Clean up only modal bounding boxes when closing
              const modalContainer = document.querySelector(
                '.fixed.inset-0.z-50 .relative',
              );
              if (modalContainer) {
                modalContainer
                  .querySelectorAll('.bounding-box[data-source="modal"]')
                  .forEach((box) => box.remove());
              }
              setModalBoundingBoxesAdded(false);
              setIsImageModalOpen(false);
            }}
            className="absolute top-16 right-4 z-10 bg-black bg-opacity-50 hover:bg-opacity-70 text-white rounded-full p-2 transition-all"
            title="Close"
          >
            <svg
              className="w-6 h-6"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M6 18L18 6M6 6l12 12"
              />
            </svg>
          </button>

          {/* Navigation Arrows */}
          {modalImages.length > 1 && (
            <>
              {/* Previous Button */}
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  goToPrevModalImage();
                }}
                className="absolute left-4 top-1/2 transform -translate-y-1/2 z-10 bg-black bg-opacity-50 hover:bg-opacity-70 text-white rounded-full p-3 transition-all"
                title="Previous Image"
              >
                <svg
                  className="w-6 h-6"
                  fill="none"
                  stroke="currentColor"
                  viewBox="0 0 24 24"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M15 19l-7-7 7-7"
                  />
                </svg>
              </button>

              {/* Next Button */}
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  goToNextModalImage();
                }}
                className="absolute right-4 top-1/2 transform -translate-y-1/2 z-10 bg-black bg-opacity-50 hover:bg-opacity-70 text-white rounded-full p-3 transition-all"
                title="Next Image"
              >
                <svg
                  className="w-6 h-6"
                  fill="none"
                  stroke="currentColor"
                  viewBox="0 0 24 24"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M9 5l7 7-7 7"
                  />
                </svg>
              </button>
            </>
          )}

          {/* Image Container */}
          <div className="flex-1 flex items-center justify-center min-h-0 overflow-hidden">
            <img
              src={modalImageUrl}
              alt={modalImageAlt}
              className="w-full h-full object-contain rounded-lg shadow-2xl"
              onClick={(e) => {
                e.stopPropagation();
                // Only re-add bounding boxes if they're not already present for this image
                const currentImage = modalImages[modalCurrentIndex];
                if (currentImage && modalEventName) {
                  const boundingBoxes = getBoundingBoxesForEvent(
                    currentImage,
                    modalEventName,
                  );
                  const imageId = `${currentImage.imageURL}-${modalEventName}-${modalIsTarget}`;

                  if (
                    boundingBoxes.length > 0 &&
                    (!modalBoundingBoxesAdded ||
                      modalBoundingBoxImageId !== imageId)
                  ) {
                    console.log(
                      'Modal image clicked, adding missing bounding boxes...',
                    );
                    addModalCSSOverlay(
                      currentImage,
                      boundingBoxes,
                      modalIsTarget,
                    );
                  } else if (boundingBoxes.length > 0) {
                    console.log(
                      'Modal image clicked, but bounding boxes already present for this image',
                    );
                  }
                }
              }}
              onLoad={(e) => {
                // Check if we need to add CSS overlay for modal
                const currentImage = modalImages[modalCurrentIndex];
                if (currentImage && modalEventName) {
                  const boundingBoxes = getBoundingBoxesForEvent(
                    currentImage,
                    modalEventName,
                  );
                  if (boundingBoxes.length > 0 && !modalBoundingBoxesAdded) {
                    console.log('Modal image loaded, adding bounding boxes...');

                    // Add bounding boxes with a small delay to ensure image is fully rendered
                    setTimeout(() => {
                      addModalCSSOverlay(
                        currentImage,
                        boundingBoxes,
                        modalIsTarget,
                      );
                    }, 100);

                    // Fallback: Try again if bounding boxes weren't added
                    setTimeout(() => {
                      if (!modalBoundingBoxesAdded) {
                        console.log(
                          'Retrying modal bounding boxes after delay...',
                        );
                        addModalCSSOverlay(
                          currentImage,
                          boundingBoxes,
                          modalIsTarget,
                        );
                      }
                    }, 300);
                  }
                }
                console.log('Modal image loaded:', modalImageUrl);
              }}
            />
          </div>
        </div>
      </div>
    );
  };

  // Function to open image modal
  const openImageModal = (
    imageUrl: string,
    altText: string,
    images: any[] = [],
    currentIndex: number = 0,
    eventName: string = '',
    isTarget: boolean = false,
  ) => {
    // Clean up any existing modal bounding boxes before opening modal
    const modalContainer = document.querySelector(
      '.fixed.inset-0.z-50 .relative',
    );
    if (modalContainer) {
      modalContainer
        .querySelectorAll('.bounding-box[data-source="modal"]')
        .forEach((box) => box.remove());
    }

    // Reset modal state
    setModalBoundingBoxesAdded(false);
    setModalImages(images);
    setModalCurrentIndex(currentIndex);
    setModalEventName(eventName);
    setModalIsTarget(isTarget);
    setIsImageModalOpen(true);

    // Process the initial image with bounding boxes
    if (images.length > 0 && currentIndex < images.length) {
      processModalImage(
        images[currentIndex],
        currentIndex,
        eventName,
        isTarget,
      );
    } else {
      setModalImageUrl(imageUrl);
      setModalImageAlt(altText);
    }
  };

  // Function to navigate modal images
  const goToNextModalImage = () => {
    if (modalImages.length > 0) {
      const nextIndex = (modalCurrentIndex + 1) % modalImages.length;
      setModalCurrentIndex(nextIndex);
      // processModalImage will handle state management and cleanup intelligently
      processModalImage(
        modalImages[nextIndex],
        nextIndex,
        modalEventName,
        modalIsTarget,
      );
    }
  };

  const goToPrevModalImage = () => {
    if (modalImages.length > 0) {
      const prevIndex =
        modalCurrentIndex === 0
          ? modalImages.length - 1
          : modalCurrentIndex - 1;
      setModalCurrentIndex(prevIndex);
      // processModalImage will handle state management and cleanup intelligently
      processModalImage(
        modalImages[prevIndex],
        prevIndex,
        modalEventName,
        modalIsTarget,
      );
    }
  };

  // Function to process modal image with bounding boxes (CSS overlay only)
  const processModalImage = (
    image: any,
    index: number,
    eventName: string = '',
    isTarget: boolean = false,
  ) => {
    // Use direct image URL from Scribe (no proxy needed)
    setModalImageUrl(image.imageURL);
    setModalImageAlt(
      image.description || `Image ${index + 1}/${modalImages.length}`,
    );

    // Check if this is the same image we already have bounding boxes for
    const imageId = `${image.imageURL}-${eventName}-${isTarget}`;
    if (modalBoundingBoxImageId !== imageId) {
      // Only reset if we're switching to a different image
      setModalBoundingBoxesAdded(false);
      setModalBoundingBoxImageId(''); // Clear the stored image ID
      console.log(
        'Switching to different modal image, resetting bounding box state',
      );
    } else {
      console.log('Same modal image, keeping existing bounding box state');
    }

    // Check if this image has bounding boxes for the current event
    const boundingBoxes = getBoundingBoxesForEvent(image, eventName);
    if (boundingBoxes.length > 0) {
      console.log(
        `Processing modal image ${index + 1}/${modalImages.length} with ${boundingBoxes.length} bounding boxes:`,
        image.imageURL,
      );
      // Note: Bounding boxes will be added by the onLoad handler to ensure proper timing
    }
  };

  // Function to add CSS overlay for modal images (single render, no blinking)
  const addModalCSSOverlay = (
    image: any,
    boundingBoxes: any[],
    isTarget: boolean,
  ) => {
    const imageId = `${image?.imageURL}-${modalEventName}-${isTarget}`;
    console.log('addModalCSSOverlay called:', {
      imageUrl: image?.imageURL,
      boundingBoxesCount: boundingBoxes?.length,
      isTarget,
      modalBoundingBoxesAdded,
      imageId,
      currentImageId: modalBoundingBoxImageId,
    });

    // Check if bounding boxes are already added for this specific image
    if (modalBoundingBoxesAdded && modalBoundingBoxImageId === imageId) {
      console.log(
        'Modal bounding boxes already added for this specific image, skipping duplicate call',
      );
      return;
    }

    const modalContainer = document.querySelector(
      '.fixed.inset-0.z-50 .relative',
    );
    if (!modalContainer) {
      console.log('Modal container not found');
      return;
    }

    const imgElement = modalContainer.querySelector('img');
    if (!imgElement || !imgElement.complete) {
      console.log('Modal image element not found or not loaded');
      return;
    }

    // Only remove existing bounding boxes if we're switching to a different image
    if (modalBoundingBoxImageId !== imageId) {
      modalContainer
        .querySelectorAll('.bounding-box[data-source="modal"]')
        .forEach((box) => box.remove());
      console.log(
        'Cleaned up existing modal bounding boxes before adding new ones for different image',
      );
    }

    console.log(
      `Adding ${boundingBoxes.length} bounding boxes to modal for ${isTarget ? 'target' : 'source'} image`,
    );

    // Mark as added immediately to prevent duplicate calls and store the image ID
    setModalBoundingBoxesAdded(true);
    setModalBoundingBoxImageId(imageId);

    // Add all bounding boxes at once (no setTimeout to prevent blinking)
    boundingBoxes.forEach((box: any, index: number) => {
      const boxElement = document.createElement('div');
      boxElement.className = `bounding-box absolute border-4 ${isTarget ? 'border-blue-500 bg-blue-500' : 'border-red-500 bg-red-500'} bg-opacity-30 pointer-events-none z-10`;
      boxElement.setAttribute('data-source', 'modal');
      boxElement.setAttribute('data-index', index.toString());
      boxElement.setAttribute('data-unique-id', `modal-${Date.now()}-${index}`);

      // Use the improved scaling calculation for modal images
      const position = calculateBoundingBoxPosition(imgElement, box);

      boxElement.style.left = `${position.left}px`;
      boxElement.style.top = `${position.top}px`;
      boxElement.style.width = `${position.width}px`;
      boxElement.style.height = `${position.height}px`;

      modalContainer.appendChild(boxElement);
      console.log(
        `Added modal bounding box ${index + 1} at (${position.left}, ${position.top}) with size ${position.width}x${position.height}, offset(${position.offsetX}, ${position.offsetY})`,
      );
    });

    // Debug: Count bounding boxes after adding
    setTimeout(() => {
      const allBoundingBoxes = document.querySelectorAll('.bounding-box');
      const modalBoundingBoxes =
        modalContainer.querySelectorAll('.bounding-box');
      console.log(`Total bounding boxes on page: ${allBoundingBoxes.length}`);
      console.log(`Modal bounding boxes: ${modalBoundingBoxes.length}`);
      modalBoundingBoxes.forEach((box, index) => {
        const source = box.getAttribute('data-source') || 'unknown';
        const uniqueId = box.getAttribute('data-unique-id') || 'unknown';
        console.log(
          `  Modal Box ${index + 1}: source=${source}, id=${uniqueId}`,
        );
      });
    }, 500);
  };

  // Keyboard navigation for modal
  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (!isImageModalOpen || modalImages.length <= 1) return;

      if (event.key === 'ArrowLeft') {
        event.preventDefault();
        goToPrevModalImage();
      } else if (event.key === 'ArrowRight') {
        event.preventDefault();
        goToNextModalImage();
      } else if (event.key === 'Escape') {
        event.preventDefault();
        // Clean up only modal bounding boxes when closing
        const modalContainer = document.querySelector(
          '.fixed.inset-0.z-50 .relative',
        );
        if (modalContainer) {
          modalContainer
            .querySelectorAll('.bounding-box[data-source="modal"]')
            .forEach((box) => box.remove());
        }
        setModalBoundingBoxesAdded(false);
        setIsImageModalOpen(false);
      }
    };

    if (isImageModalOpen) {
      document.addEventListener('keydown', handleKeyDown);
    }

    return () => {
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [isImageModalOpen, modalImages.length, modalCurrentIndex]);

  // Function to filter images by event name and extract bounding boxes
  const filterImagesByEvent = (
    imageDetails: StateImageDetail[],
    eventName: string,
  ): StateImageDetail[] => {
    if (!eventName) return imageDetails; // If no event selected, show all images

    const filteredImages = imageDetails.filter((detail) => {
      if (!detail.annotation) return false;

      try {
        const annotations = JSON.parse(detail.annotation);
        return annotations.some(
          (annotation: any) => annotation.eventName === eventName,
        );
      } catch (error) {
        console.error('Error parsing annotation:', error);
        return false;
      }
    });

    console.log(
      `filterImagesByEvent: Looking for event "${eventName}", found ${filteredImages.length} matching images out of ${imageDetails.length} total images`,
    );

    // If no images match the event, return all images instead of empty array
    // This allows showing images without bounding boxes when no annotations exist for the event
    if (filteredImages.length === 0) {
      console.log(
        `filterImagesByEvent: No images with annotations for event "${eventName}", returning all images without bounding boxes`,
      );
      return imageDetails;
    }

    return filteredImages;
  };

  // Load enriched screenshot steps whenever funnelSteps changes
  useEffect(() => {
    if (!funnelSteps.length) {
      setEnrichedScreenshotSteps(null);
      return;
    }
    const placeholders: FunnelStepForScreenshots[] = funnelSteps.map(
      (fs, i) => {
        const sourceEventName =
          (fs as any).sourceEvents?.[0]?.eventName || fs.sourceEventName || '';
        const sourceStateName =
          (fs as any).sourceEvents?.[0]?.stateName || fs.sourceStateName || '';
        const scope =
          (fs as any).sourceEvents?.[0]?.scope || fs.sourceScope || '';
        const label =
          sourceStateName && scope && sourceEventName
            ? `${sourceStateName} - ${scope}/${sourceEventName}`
            : sourceStateName || `Step ${i + 1}`;
        return {
          id: fs.id || `step-${i}`,
          label,
          sourceStateName,
          sourceEventName,
          sourceEventWhere:
            (fs as any).sourceEvents?.[0]?.eventWhere ||
            fs.sourceEventWhere ||
            '',
          sourceEventParam: fs.sourceEventParam || '',
          targetStateName:
            (fs as any).targetEvents?.[0]?.stateName ||
            fs.targetStateName ||
            '',
          targetEventName:
            (fs as any).targetEvents?.[0]?.eventName ||
            fs.targetEventName ||
            '',
          targetEventWhere:
            (fs as any).targetEvents?.[0]?.eventWhere ||
            fs.targetEventWhere ||
            '',
          targetEventParam: fs.targetEventParam || '',
          sourceImages: [],
          targetImages: [],
        };
      },
    );
    setEnrichedScreenshotSteps(placeholders);

    Promise.all(
      funnelSteps.map(async (fs, i) => {
        const result: FunnelStepForScreenshots = { ...placeholders[i] };
        // Preserve state/event metadata from placeholder
        result.sourceStateName = placeholders[i].sourceStateName;
        result.sourceEventName = placeholders[i].sourceEventName;
        result.sourceEventWhere = placeholders[i].sourceEventWhere;
        result.sourceEventParam = placeholders[i].sourceEventParam;
        result.targetStateName = placeholders[i].targetStateName;
        result.targetEventName = placeholders[i].targetEventName;
        result.targetEventWhere = placeholders[i].targetEventWhere;
        result.targetEventParam = placeholders[i].targetEventParam;
        const srcStateName =
          (fs as any).sourceEvents?.[0]?.stateName || fs.sourceStateName || '';
        const srcScope =
          (fs as any).sourceEvents?.[0]?.scope || fs.sourceScope || '';
        const srcEventName =
          (fs as any).sourceEvents?.[0]?.eventName || fs.sourceEventName || '';
        const tgtStateName =
          (fs as any).targetEvents?.[0]?.stateName || fs.targetStateName || '';
        const tgtScope =
          (fs as any).targetEvents?.[0]?.scope || fs.targetScope || '';
        const tgtEventName =
          (fs as any).targetEvents?.[0]?.eventName || fs.targetEventName || '';

        if (srcStateName && srcScope) {
          const key = constructStateKey(srcStateName, srcScope);
          if (key) {
            const imgs = await fetchStateDetails(key);
            result.sourceImages = filterImagesByEvent(imgs, srcEventName);
          }
        }
        if (tgtStateName && tgtScope) {
          const key = constructStateKey(tgtStateName, tgtScope);
          if (key) {
            const imgs = await fetchStateDetails(key);
            result.targetImages = filterImagesByEvent(imgs, tgtEventName);
          }
        }
        return result;
      }),
    )
      .then(setEnrichedScreenshotSteps)
      .catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [funnelSteps]);

  // Function to get bounding boxes for a specific event in an image
  const getBoundingBoxesForEvent = (
    imageDetail: StateImageDetail,
    eventName: string,
  ) => {
    console.log('getBoundingBoxesForEvent called:', {
      hasAnnotation: !!imageDetail.annotation,
      eventName,
      imageDetail: imageDetail.imageURL,
    });

    if (!imageDetail.annotation || !eventName) {
      console.log('No annotation or eventName:', {
        annotation: imageDetail.annotation,
        eventName,
      });
      return [];
    }

    try {
      const annotations = JSON.parse(imageDetail.annotation);
      console.log('Parsed annotations:', annotations);
      console.log('Looking for eventName:', eventName);

      // Log each annotation's eventName for comparison
      annotations.forEach((annotation: any, index: number) => {
        console.log(
          `Annotation ${index} eventName: "${annotation.eventName}" (matches: ${annotation.eventName === eventName})`,
        );
      });

      const filtered = annotations.filter(
        (annotation: any) => annotation.eventName === eventName,
      );
      console.log('Filtered annotations for event:', {
        eventName,
        filtered,
        totalAnnotations: annotations.length,
      });

      return filtered;
    } catch (error) {
      console.error('Error parsing annotation for bounding boxes:', error);
      return [];
    }
  };

  // Bounding boxes are now handled entirely via CSS overlays in the onLoad handlers
  // No pre-processing needed - just load images directly and overlay boxes dynamically

  // Utility function to calculate proper bounding box positioning with object-contain support
  const calculateBoundingBoxPosition = (
    imgElement: HTMLImageElement,
    box: any,
  ) => {
    // Calculate the actual displayed image dimensions (accounting for object-contain)
    const imageNaturalWidth = imgElement.naturalWidth || box.imageWidth;
    const imageNaturalHeight = imgElement.naturalHeight || box.imageHeight;

    // Calculate the scale that object-contain applies
    const containerAspect = imgElement.clientWidth / imgElement.clientHeight;
    const imageAspect = imageNaturalWidth / imageNaturalHeight;

    let displayedImageWidth;
    let displayedImageHeight;
    let offsetX = 0;
    let offsetY = 0;

    if (containerAspect > imageAspect) {
      // Container is wider - image is constrained by height
      displayedImageHeight = imgElement.clientHeight;
      displayedImageWidth = displayedImageHeight * imageAspect;
      offsetX = (imgElement.clientWidth - displayedImageWidth) / 2;
    } else {
      // Container is taller - image is constrained by width
      displayedImageWidth = imgElement.clientWidth;
      displayedImageHeight = displayedImageWidth / imageAspect;
      offsetY = (imgElement.clientHeight - displayedImageHeight) / 2;
    }

    // Scale from annotation coordinates to natural image size
    const naturalScaleX =
      imageNaturalWidth / (box.imageWidth || imageNaturalWidth);
    const naturalScaleY =
      imageNaturalHeight / (box.imageHeight || imageNaturalHeight);

    // Scale from natural size to displayed size
    const displayScaleX = displayedImageWidth / imageNaturalWidth;
    const displayScaleY = displayedImageHeight / imageNaturalHeight;

    // Calculate final position with offset for object-contain centering
    const left = offsetX + box.x * naturalScaleX * displayScaleX;
    const top = offsetY + box.y * naturalScaleY * displayScaleY;
    const width = box.width * naturalScaleX * displayScaleX;
    const height = box.height * naturalScaleY * displayScaleY;

    return {
      left,
      top,
      width,
      height,
      offsetX,
      offsetY,
      displayScaleX,
      displayScaleY,
      naturalScaleX,
      naturalScaleY,
    };
  };

  // Fetch source state images when source state key changes
  useEffect(() => {
    if (selectedSourceStateKey) {
      fetchStateDetails(selectedSourceStateKey).then((imageDetails) => {
        setSourceStateImageDetails(imageDetails);
        // Filter images based on selected source event
        const eventName = formSourceEventData?.eventName || '';
        const filtered = filterImagesByEvent(imageDetails, eventName);
        setFilteredSourceImages(filtered);
        setSourceImageIndex(0); // Reset to first image

        // If target state is the same as source state, also update target images
        if (
          selectedTargetState === selectedSourceState &&
          selectedTargetStateKey === selectedSourceStateKey
        ) {
          console.log(
            'Source state change: Updating target images because target matches source',
          );
          setTargetStateImageDetails(imageDetails);
          const targetEventName = formTargetEventData?.eventName || '';
          const targetFiltered = filterImagesByEvent(
            imageDetails,
            targetEventName,
          );
          console.log(
            'Source state change: Filtered target images:',
            targetFiltered.length,
            'images for event:',
            targetEventName || 'no event',
          );
          setFilteredTargetImages(targetFiltered);
          setTargetImageIndex(0);
        }
      });
    } else {
      setSourceStateImageDetails([]);
      setFilteredSourceImages([]);
      setSourceImageIndex(0);
    }
  }, [
    selectedSourceStateKey,
    selectedSourceState,
    selectedTargetState,
    selectedTargetStateKey,
    formSourceEventData?.eventName,
    formTargetEventData?.eventName,
  ]);

  // Fetch target state images when target state key changes (only if different from source)
  useEffect(() => {
    if (
      selectedTargetStateKey &&
      selectedTargetStateKey !== selectedSourceStateKey
    ) {
      fetchStateDetails(selectedTargetStateKey).then((imageDetails) => {
        setTargetStateImageDetails(imageDetails);
        // Filter images based on selected target event
        const eventName = formTargetEventData?.eventName || '';
        const filtered = filterImagesByEvent(imageDetails, eventName);
        setFilteredTargetImages(filtered);
        setTargetImageIndex(0); // Reset to first image
      });
    } else if (!selectedTargetStateKey) {
      setTargetStateImageDetails([]);
      setFilteredTargetImages([]);
      setTargetImageIndex(0);
    }
    // Note: When target state key equals source state key, the target images
    // are handled by the auto-population logic above
  }, [
    selectedTargetStateKey,
    selectedSourceStateKey,
    formTargetEventData?.eventName,
  ]);

  // Update filtered images when source event changes
  useEffect(() => {
    if (sourceStateImageDetails.length > 0) {
      const eventName = formSourceEventData?.eventName || '';
      const filtered = filterImagesByEvent(sourceStateImageDetails, eventName);
      setFilteredSourceImages(filtered);
      setSourceImageIndex(0);
    }
  }, [formSourceEventData?.eventName, sourceStateImageDetails]);

  // Update filtered images when target event changes
  useEffect(() => {
    if (targetStateImageDetails.length > 0) {
      const eventName = formTargetEventData?.eventName || '';
      const filtered = filterImagesByEvent(targetStateImageDetails, eventName);
      setFilteredTargetImages(filtered);
      setTargetImageIndex(0);
    }
  }, [formTargetEventData?.eventName, targetStateImageDetails]);

  // Process source images with bounding boxes when source event changes
  // Images are now loaded directly from Scribe with CSS overlays added in the onLoad handler
  // No need to process images in advance - bounding boxes are added dynamically via CSS

  // Add CSS overlays to source form image when event changes (even if image doesn't reload)
  useEffect(() => {
    const sourceEventName = formSourceEventData?.eventName || formSourceEvent;
    if (
      !sourceEventName ||
      !sourceEventName.trim() ||
      filteredSourceImages.length === 0
    )
      return;

    // Find the source image container by looking for images with the expected alt text
    const sourceImgElement = document.querySelector(
      `img[alt*="Source state: ${selectedSourceState}"]`,
    ) as HTMLImageElement;
    if (!sourceImgElement || !sourceImgElement.complete) return;

    const container = sourceImgElement.parentElement;
    if (!container) return;

    const currentImage = filteredSourceImages[sourceImageIndex];
    if (!currentImage) return;

    const boundingBoxes = getBoundingBoxesForEvent(
      currentImage,
      sourceEventName,
    );
    if (boundingBoxes.length === 0) return;

    console.log(
      'SOURCE FORM: Adding CSS overlay for',
      boundingBoxes.length,
      'bounding boxes',
    );

    // Remove existing bounding boxes
    container.querySelectorAll('.bounding-box').forEach((box) => box.remove());

    // Add new bounding boxes
    boundingBoxes.forEach((box: any) => {
      const boxElement = document.createElement('div');
      boxElement.className =
        'bounding-box absolute border-4 border-red-500 bg-red-500 bg-opacity-30 pointer-events-none z-10';
      boxElement.setAttribute('data-source', 'source-form');

      setTimeout(() => {
        const imageNaturalWidth =
          sourceImgElement.naturalWidth || box.imageWidth;
        const imageNaturalHeight =
          sourceImgElement.naturalHeight || box.imageHeight;
        const containerAspect =
          sourceImgElement.clientWidth / sourceImgElement.clientHeight;
        const imageAspect = imageNaturalWidth / imageNaturalHeight;

        let displayedImageWidth;
        let displayedImageHeight;
        let offsetX = 0;
        let offsetY = 0;

        if (containerAspect > imageAspect) {
          displayedImageHeight = sourceImgElement.clientHeight;
          displayedImageWidth = displayedImageHeight * imageAspect;
          offsetX = (sourceImgElement.clientWidth - displayedImageWidth) / 2;
        } else {
          displayedImageWidth = sourceImgElement.clientWidth;
          displayedImageHeight = displayedImageWidth / imageAspect;
          offsetY = (sourceImgElement.clientHeight - displayedImageHeight) / 2;
        }

        const naturalScaleX =
          imageNaturalWidth / (box.imageWidth || imageNaturalWidth);
        const naturalScaleY =
          imageNaturalHeight / (box.imageHeight || imageNaturalHeight);
        const displayScaleX = displayedImageWidth / imageNaturalWidth;
        const displayScaleY = displayedImageHeight / imageNaturalHeight;

        const left = offsetX + box.x * naturalScaleX * displayScaleX;
        const top = offsetY + box.y * naturalScaleY * displayScaleY;
        const width = box.width * naturalScaleX * displayScaleX;
        const height = box.height * naturalScaleY * displayScaleY;

        boxElement.style.left = `${left}px`;
        boxElement.style.top = `${top}px`;
        boxElement.style.width = `${width}px`;
        boxElement.style.height = `${height}px`;

        container.appendChild(boxElement);
      }, 50);
    });
  }, [
    formSourceEventData?.eventName,
    formSourceEvent,
    filteredSourceImages,
    sourceImageIndex,
    selectedSourceState,
  ]);

  // Add CSS overlays to target form image when event changes (even if image doesn't reload)
  useEffect(() => {
    const targetEventName = formTargetEventData?.eventName || formTargetEvent;
    if (
      !targetEventName ||
      !targetEventName.trim() ||
      filteredTargetImages.length === 0
    )
      return;

    // Find the target image container by looking for images with the expected alt text
    const targetImgElement = document.querySelector(
      `img[alt*="Target state: ${selectedTargetState}"]`,
    ) as HTMLImageElement;
    if (!targetImgElement || !targetImgElement.complete) return;

    const container = targetImgElement.parentElement;
    if (!container) return;

    const currentImage = filteredTargetImages[targetImageIndex];
    if (!currentImage) return;

    const boundingBoxes = getBoundingBoxesForEvent(
      currentImage,
      targetEventName,
    );
    if (boundingBoxes.length === 0) return;

    console.log(
      'TARGET FORM: Adding CSS overlay for',
      boundingBoxes.length,
      'bounding boxes',
    );

    // Remove existing bounding boxes
    container.querySelectorAll('.bounding-box').forEach((box) => box.remove());

    // Add new bounding boxes
    boundingBoxes.forEach((box: any) => {
      const boxElement = document.createElement('div');
      boxElement.className =
        'bounding-box absolute border-4 border-blue-500 bg-blue-500 bg-opacity-30 pointer-events-none z-10';
      boxElement.setAttribute('data-source', 'target-form');

      setTimeout(() => {
        const imageNaturalWidth =
          targetImgElement.naturalWidth || box.imageWidth;
        const imageNaturalHeight =
          targetImgElement.naturalHeight || box.imageHeight;
        const containerAspect =
          targetImgElement.clientWidth / targetImgElement.clientHeight;
        const imageAspect = imageNaturalWidth / imageNaturalHeight;

        let displayedImageWidth;
        let displayedImageHeight;
        let offsetX = 0;
        let offsetY = 0;

        if (containerAspect > imageAspect) {
          displayedImageHeight = targetImgElement.clientHeight;
          displayedImageWidth = displayedImageHeight * imageAspect;
          offsetX = (targetImgElement.clientWidth - displayedImageWidth) / 2;
        } else {
          displayedImageWidth = targetImgElement.clientWidth;
          displayedImageHeight = displayedImageWidth / imageAspect;
          offsetY = (targetImgElement.clientHeight - displayedImageHeight) / 2;
        }

        const naturalScaleX =
          imageNaturalWidth / (box.imageWidth || imageNaturalWidth);
        const naturalScaleY =
          imageNaturalHeight / (box.imageHeight || imageNaturalHeight);
        const displayScaleX = displayedImageWidth / imageNaturalWidth;
        const displayScaleY = displayedImageHeight / imageNaturalHeight;

        const left = offsetX + box.x * naturalScaleX * displayScaleX;
        const top = offsetY + box.y * naturalScaleY * displayScaleY;
        const width = box.width * naturalScaleX * displayScaleX;
        const height = box.height * naturalScaleY * displayScaleY;

        boxElement.style.left = `${left}px`;
        boxElement.style.top = `${top}px`;
        boxElement.style.width = `${width}px`;
        boxElement.style.height = `${height}px`;

        container.appendChild(boxElement);
      }, 50);
    });
  }, [
    formTargetEventData?.eventName,
    formTargetEvent,
    filteredTargetImages,
    targetImageIndex,
    selectedTargetState,
  ]);

  // Pagination helper functions (simplified since bounding boxes are now pre-drawn)
  const goToNextSourceImage = () => {
    if (filteredSourceImages.length > 1) {
      setSourceImageIndex((prev) => (prev + 1) % filteredSourceImages.length);
    }
  };

  const goToPrevSourceImage = () => {
    if (filteredSourceImages.length > 1) {
      setSourceImageIndex(
        (prev) =>
          (prev - 1 + filteredSourceImages.length) %
          filteredSourceImages.length,
      );
    }
  };

  const goToNextTargetImage = () => {
    if (filteredTargetImages.length > 1) {
      setTargetImageIndex((prev) => (prev + 1) % filteredTargetImages.length);
    }
  };

  const goToPrevTargetImage = () => {
    if (filteredTargetImages.length > 1) {
      setTargetImageIndex(
        (prev) =>
          (prev - 1 + filteredTargetImages.length) %
          filteredTargetImages.length,
      );
    }
  };

  type PartitionOption =
    | 'country'
    | 'user_os'
    | 'predicted_current_affluence_segment'
    | 'pax_plat_lifecycle'
    | 'custom_column';

  // Partition selector state
  const [selectedPartition, setSelectedPartition] =
    useState<PartitionOption>('country');
  const [customPartitionColumn, setCustomPartitionColumn] = useState('');

  // Partition value filtering after visualization
  const [availablePartitionValues, setAvailablePartitionValues] = useState<
    string[]
  >(['Overall']);
  const [selectedPartitionValue, setSelectedPartitionValue] =
    useState('Overall');

  const resolvePartitionForQuery = () =>
    selectedPartition === 'custom_column'
      ? customPartitionColumn.trim()
      : selectedPartition;

  const normalizePartitionValue = (
    value: unknown,
    fallback: string,
  ): string => {
    if (value === null || value === undefined) return fallback;
    const normalized = String(value).trim();
    return normalized === '' ? fallback : normalized;
  };

  const normalizePartitionOptions = (
    values: unknown[],
    fallback: string,
  ): string[] => {
    const normalizedValues = values
      .map((value) => normalizePartitionValue(value, fallback))
      .filter((value) => value !== fallback);
    return [fallback, ...new Set(normalizedValues)];
  };

  // Clear trend line data when partition type changes
  useEffect(() => {
    console.log('📊 Partition changed to:', selectedPartition);
    console.log('📊 Clearing trend line data due to partition change');
    setTrendLineRawData([]);
    setTrendLineData([]);
    setTrendLineSummaries([]);
    setTrendAvailableCountries(['All']);
    setTrendSelectedPartition('All');
  }, [selectedPartition]);

  // Analysis ID for stateless database operations
  const [analysisId, setAnalysisId] = useState<string | null>(null);

  // Load label overrides when analysisId changes (scoped per analysis)
  useEffect(() => {
    if (!analysisId) {
      // Clear overrides when no analysis is selected
      setLabelOverrides({});
      return;
    }

    // Load label overrides for this specific analysis
    try {
      const allOverrides = localStorage.getItem(
        'funnelytics_label_overrides_by_analysis',
      );
      if (allOverrides) {
        const parsed = JSON.parse(allOverrides);
        setLabelOverrides(parsed[analysisId] || {});
      } else {
        setLabelOverrides({});
      }
    } catch (e) {
      console.warn('Failed to load label overrides from localStorage:', e);
      setLabelOverrides({});
    }
  }, [analysisId]);

  // Save label overrides when they change (scoped to current analysisId)
  // Saves to both localStorage (for immediate use) and database (for persistence when sharing)
  useEffect(() => {
    if (!analysisId) return undefined;

    // Save to localStorage for immediate access
    try {
      const allOverrides = localStorage.getItem(
        'funnelytics_label_overrides_by_analysis',
      );
      const parsed = allOverrides ? JSON.parse(allOverrides) : {};

      // Only save if there are overrides, otherwise remove the entry
      if (Object.keys(labelOverrides).length > 0) {
        parsed[analysisId] = labelOverrides;
      } else {
        delete parsed[analysisId];
      }

      localStorage.setItem(
        'funnelytics_label_overrides_by_analysis',
        JSON.stringify(parsed),
      );
    } catch (e) {
      console.warn('Failed to save label overrides to localStorage:', e);
    }

    // Also save to database for persistence when sharing (debounced to avoid too many API calls)
    const saveToDatabase = async () => {
      try {
        await funnelyticsPost('/api/funnelytics/update-label-overrides', {
          analysis_id: analysisId,
          label_overrides: labelOverrides,
        });
        console.log(
          '📝 Saved label overrides to database for analysis',
          analysisId,
        );
      } catch (e) {
        console.warn('Failed to save label overrides to database:', e);
      }
    };

    // Debounce the database save (save after 1 second of no changes)
    const timeoutId = setTimeout(saveToDatabase, 1000);

    // Mark as having unconfirmed changes when labels are edited in edit-published mode
    if (editingPublishedAnalysisId) setHasUnconfirmedChanges(true);

    return () => clearTimeout(timeoutId);
  }, [labelOverrides, analysisId]);

  // Clear trend line cache when funnel steps change
  useEffect(() => {
    // Skip if currently resuming an analysis
    if (isResumingRef.current) {
      console.log(
        '📈 Funnel steps changed but skipping cache clear (resume in progress)',
      );
      return;
    }

    // Skip on initial mount and when resuming (when analysisId changes)
    if (funnelSteps.length > 0 && trendLineRawData.length > 0) {
      console.log('📈 Funnel steps changed - clearing trend line cache');
      setTrendLineRawData([]);
      setTrendLineData([]);
      setTrendLineSummaries([]);
      setSelectedTrendPairs([]);
      setTrendAvailableCountries(['All']);
      setTrendAvailableCities([]);
      setTrendSelectedPartition('All');
      setTrendSelectedCities([]);
    }
  }, [funnelSteps.length]); // Only watch the length to avoid clearing on minor changes

  // Edit step functionality
  const [editingStepId, setEditingStepId] = useState<string | null>(null);

  // Sharing state
  const [showShareDialog, setShowShareDialog] = useState(false);
  const [sharingAnalysisId, setSharingAnalysisId] = useState<string | null>(
    null,
  );
  const [shareUrl, setShareUrl] = useState('');
  const [isSharing, setIsSharing] = useState(false);
  const [isConfirmingChanges, setIsConfirmingChanges] = useState(false);
  const [hasUnconfirmedChanges, setHasUnconfirmedChanges] = useState(false);
  const [shareDialogIsConfirmMode, setShareDialogIsConfirmMode] =
    useState(false);

  // Fetch D3-compatible visualization data from backend
  const fetchD3Visualization = async (
    vizType: 'sankey' | 'funnel' = 'funnel',
    metric: string = 'users',
    partitionValue: string = 'Overall',
    explicitAnalysisId?: string, // Optional explicit analysis ID for resume functionality
  ) => {
    const targetAnalysisId = explicitAnalysisId || analysisId;

    if (!targetAnalysisId) {
      console.log('⚠️ Cannot fetch D3 data - no analysisId available');
      return;
    }

    setIsLoadingD3(true);
    try {
      console.log(
        `🎨 Fetching D3 ${vizType} data for analysis ${targetAnalysisId}...`,
      );

      const response = await fetch(
        getFunnelyticsApiUrl('/api/funnelytics/d3-visualization'),
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          credentials: 'include',
          body: JSON.stringify({
            analysis_id: targetAnalysisId,
            visualization_type: vizType,
            metric,
            partition_value: partitionValue,
            customMetricLabel: customMetricLabel || undefined,
          }),
        },
      );

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || 'Failed to fetch D3 visualization');
      }

      const result = await response.json();
      console.log('🎨 D3 visualization data received:', result);
      console.log('🎨 D3 data details:', {
        success: result.success,
        hasData: !!result.data,
        nodes: result.data?.nodes?.length,
        links: result.data?.links?.length,
        steps: result.data?.steps?.length,
      });

      if (result.success && result.data) {
        if (vizType === 'sankey') {
          console.log(
            '🎨 Setting D3 Sankey data with',
            result.data.nodes?.length,
            'nodes and',
            result.data.links?.length,
            'links',
          );
          setD3SankeyData(result.data as D3SankeyData);
          setD3FunnelData(null);
          // Background-fetch funnel data so cachedFunnelSteps (and the screenshot panel)
          // always reflects the full API-expanded step list even while displaying sankey.
          // Uses a dedicated IIFE so we only update d3FunnelData without touching d3SankeyData.
          (async () => {
            try {
              const funnelResp = await fetch(
                getFunnelyticsApiUrl('/api/funnelytics/d3-visualization'),
                {
                  method: 'POST',
                  headers: { 'Content-Type': 'application/json' },
                  credentials: 'include',
                  body: JSON.stringify({
                    analysis_id: targetAnalysisId,
                    visualization_type: 'funnel',
                    metric,
                    partition_value: partitionValue,
                    customMetricLabel: customMetricLabel || undefined,
                  }),
                },
              );
              if (funnelResp.ok) {
                const funnelResult = await funnelResp.json();
                if (funnelResult.success && funnelResult.data) {
                  setD3FunnelData(funnelResult.data as D3FunnelData);
                }
              }
            } catch (e) {
              console.warn(
                'Background funnel fetch for screenshot panel failed:',
                e,
              );
            }
          })();
        } else {
          console.log(
            '🎨 Setting D3 Funnel data with',
            result.data.steps?.length,
            'steps',
          );
          setD3FunnelData(result.data as D3FunnelData);
          setD3SankeyData(null);
        }
      } else {
        console.warn('⚠️ D3 visualization response missing data:', result);
      }
    } catch (error) {
      console.error('❌ Error fetching D3 visualization:', error);
      showToast('Failed to load visualization', 'error');
    } finally {
      setIsLoadingD3(false);
    }
  };

  // No auto-fill handlers needed for simplified form

  // Initialize dates - limit to 1 day (previous day)
  // Only set defaults if this is NOT from Edit Funnel and dates haven't been loaded
  useEffect(() => {
    // NEVER set default dates if we're loading from shared analysis (Edit Funnel)
    const urlParams = new URLSearchParams(window.location.search);
    if (urlParams.get('load') === 'shared') {
      console.log('🚫 Edit Funnel detected - no default dates will be set');
      return;
    }

    // Don't set default dates if we're loading from shared analysis
    if (isLoadingFromShared) {
      console.log(
        '🚫 Skipping default date initialization - loading from shared analysis (flag:',
        isLoadingFromShared,
        ')',
      );
      return;
    }

    // Don't run if we've already set default dates
    if (defaultDatesSetRef.current) {
      console.log(
        '🚫 Skipping default date initialization - already set default dates',
      );
      return;
    }

    // Don't override dates if they've already been set (e.g., from shared analysis)
    if (startDate && endDate) {
      console.log(
        '🚫 Skipping default date initialization - dates already set:',
        { startDate, endDate },
      );
      return;
    }

    console.log(
      '📅 Default date initialization check - isLoadingFromShared:',
      isLoadingFromShared,
      'startDate:',
      startDate,
      'endDate:',
      endDate,
    );

    const today = new Date();
    const yesterday = new Date(today.getTime() - 24 * 60 * 60 * 1000);

    // Set both start and end date to yesterday (1 day range)
    const [yesterdayStr] = yesterday.toISOString().split('T');
    console.log('📅 Setting default dates to yesterday:', yesterdayStr);
    setStartDate(yesterdayStr);
    setEndDate(yesterdayStr);

    // Mark that we've set default dates
    defaultDatesSetRef.current = true;
  }, [startDate, endDate]); // Remove isLoadingFromShared from dependencies to prevent race condition

  // Helper function to parse WHERE clause into conditions and operators (FUN-51)
  const parseWhereClause = (
    whereClause: string,
  ): { conditions: string[]; operators: string[] } => {
    if (!whereClause || !whereClause.trim()) {
      return { conditions: [''], operators: ['AND'] };
    }

    const conditions: string[] = [];
    const operators: string[] = [];

    // Split by AND/OR but keep them
    const parts = whereClause.split(/(?: AND | OR )/);

    for (let i = 0; i < parts.length; i += 1) {
      const part = parts[i].trim();
      if (part && part !== 'AND' && part !== 'OR') {
        conditions.push(part);
        // Look ahead for operator
        if (i + 1 < parts.length) {
          const nextPart = parts[i + 1].trim();
          if (nextPart === 'AND' || nextPart === 'OR') {
            operators.push(nextPart);
          } else {
            operators.push('AND');
          }
        } else {
          operators.push('AND');
        }
      }
    }

    return {
      conditions: conditions.length > 0 ? conditions : [''],
      operators: operators.length > 0 ? operators : ['AND'],
    };
  };

  // Parse WHERE string to get back an object with conditions and operators
  const parseWhereString = (
    whereString: string,
  ): { conditions: string[]; operators: string[] } => {
    if (!whereString || !whereString.trim()) {
      return { conditions: [''], operators: ['AND'] };
    }

    const conditions: string[] = [];
    const operators: string[] = [];

    // Split by " AND " or " OR " while preserving the operators
    const regex = /\s+(AND|OR)\s+/gi;
    const parts = whereString.split(regex);

    for (let i = 0; i < parts.length; i += 1) {
      const trimmedPart = parts[i].trim();
      if (
        trimmedPart &&
        trimmedPart.toUpperCase() !== 'AND' &&
        trimmedPart.toUpperCase() !== 'OR'
      ) {
        conditions.push(trimmedPart);
      } else if (
        trimmedPart.toUpperCase() === 'AND' ||
        trimmedPart.toUpperCase() === 'OR'
      ) {
        operators.push(trimmedPart.toUpperCase());
      }
    }

    // Ensure we always have at least one operator per condition (last one doesn't need operator)
    while (operators.length < conditions.length) {
      operators.push('AND');
    }

    return {
      conditions: conditions.length > 0 ? conditions : [''],
      operators: operators.length > 0 ? operators : ['AND'],
    };
  };

  // Multi-event management functions
  const addSourceEventToList = () => {
    if (!formSourceEventData) {
      alert('Please select a source event first');
      return;
    }

    // Build WHERE clause string from conditions
    const whereClause = sourceWhereConditions
      .map((c, i) => ({
        condition: c.trim(),
        operator: sourceWhereOperators[i] || 'AND',
      }))
      .filter((item) => item.condition)
      .map((item, i, arr) =>
        i < arr.length - 1
          ? `${item.condition} ${item.operator}`
          : item.condition,
      )
      .join(' ');

    const newSourceEvent: StateEventOption = {
      stateName: formSourceEventData.stateName || '',
      eventName: formSourceEventData.eventName,
      scope: formSourceEventData.scope,
      scopeName: formSourceEventData.scope,
      eventWhere: whereClause || undefined,
    };

    setSourceEventsList([...sourceEventsList, newSourceEvent]);

    // Clear source form fields
    setSelectedSourceState('');
    setFormSourceEvent('');
    setFormSourceEventData(null);
    setFormSourceEventParam('');
    setSourceWhereConditions(['']);
    setSourceWhereOperators(['AND']);
    setShowSourceWhereConditions(false);

    showToast('Source event added to list!', 'success');
  };

  const removeSourceEventFromList = (index: number) => {
    const newList = sourceEventsList.filter((_, i) => i !== index);
    setSourceEventsList(newList);
  };

  const editSourceEventInList = (index: number) => {
    const event = sourceEventsList[index];
    setSourceEventsList(sourceEventsList.filter((_, i) => i !== index));
    setSelectedSourceState(event.stateName);
    setSelectedSourceStateKey(event.stateName);
    setFormSourceEvent(event.eventName);
    setFormSourceEventData({
      stateName: event.stateName,
      eventName: event.eventName,
      scope: event.scope,
      scopeName: event.scopeName,
    } as any);
    const { conditions, operators } = parseWhereString(event.eventWhere || '');
    setSourceWhereConditions(conditions);
    setSourceWhereOperators(operators);
    setShowSourceWhereConditions(!!event.eventWhere);
    showToast('Source event loaded for editing. Modify and re-add it.', 'info');
  };

  const addTargetEventToList = () => {
    if (!formTargetEventData) {
      alert('Please select a target event first');
      return;
    }

    // Build WHERE clause string from conditions
    const whereClause = targetWhereConditions
      .map((c, i) => ({
        condition: c.trim(),
        operator: targetWhereOperators[i] || 'AND',
      }))
      .filter((item) => item.condition)
      .map((item, i, arr) =>
        i < arr.length - 1
          ? `${item.condition} ${item.operator}`
          : item.condition,
      )
      .join(' ');

    const newTargetEvent: StateEventOption = {
      stateName: formTargetEventData.stateName || '',
      eventName: formTargetEventData.eventName,
      scope: formTargetEventData.scope,
      scopeName: formTargetEventData.scope,
      eventWhere: whereClause || undefined,
    };

    setTargetEventsList([...targetEventsList, newTargetEvent]);

    // Clear target form fields
    setSelectedTargetState('');
    setFormTargetEvent('');
    setFormTargetEventData(null);
    setFormTargetEventParam('');
    setTargetWhereConditions(['']);
    setTargetWhereOperators(['AND']);
    setShowTargetWhereConditions(false);

    showToast('Target event added to list!', 'success');
  };

  const removeTargetEventFromList = (index: number) => {
    const newList = targetEventsList.filter((_, i) => i !== index);
    setTargetEventsList(newList);
  };

  const editTargetEventInList = (index: number) => {
    const event = targetEventsList[index];
    setTargetEventsList(targetEventsList.filter((_, i) => i !== index));
    setSelectedTargetState(event.stateName);
    setSelectedTargetStateKey(event.stateName);
    setFormTargetEvent(event.eventName);
    setFormTargetEventData({
      stateName: event.stateName,
      eventName: event.eventName,
      scope: event.scope,
      scopeName: event.scopeName,
    } as any);
    const { conditions, operators } = parseWhereString(event.eventWhere || '');
    setTargetWhereConditions(conditions);
    setTargetWhereOperators(operators);
    setShowTargetWhereConditions(!!event.eventWhere);
    showToast('Target event loaded for editing. Modify and re-add it.', 'info');
  };

  // Add funnel step from form
  const addFunnelStep = () => {
    // NEW: Support multi-event format
    const hasMultipleSourceEvents = sourceEventsList.length > 0;
    const hasMultipleTargetEvents = targetEventsList.length > 0;

    // If using new multi-event format
    if (hasMultipleSourceEvents || hasMultipleTargetEvents) {
      // Validate we have at least one source and one target event
      if (sourceEventsList.length === 0 || targetEventsList.length === 0) {
        alert(
          'Please add at least one source event and one target event to the lists',
        );
        return;
      }

      // Create step with new format
      const newStep: FunnelStep = {
        id: editingStepId || Date.now().toString(),
        sourceEvents: sourceEventsList,
        targetEvents: targetEventsList,
      };

      if (editingStepId) {
        // Update existing step
        const stepIndex = funnelSteps.findIndex((s) => s.id === editingStepId);
        if (stepIndex !== -1) {
          const updatedSteps = [...funnelSteps];
          updatedSteps[stepIndex] = newStep;
          setFunnelSteps(updatedSteps);
          setEditingStepId(null);
          showToast('Funnel step updated successfully!', 'success');
        }
      } else {
        // Add new step
        setFunnelSteps([...funnelSteps, newStep]);
        showToast('Funnel step added successfully!', 'success');
      }
    } else {
      // OLD: Fallback to single-event format for backward compatibility
      if (!formSourceEventData || !formTargetEventData) {
        alert(
          'Please select both source and target events, or add them to the lists',
        );
        return;
      }

      // Build WHERE clause strings from conditions and operators (FUN-51)
      const sourceWhere = sourceWhereConditions
        .map((c, i) => ({
          condition: c.trim(),
          operator: sourceWhereOperators[i] || 'AND',
        }))
        .filter((item) => item.condition)
        .map((item, i, arr) =>
          i < arr.length - 1
            ? `${item.condition} ${item.operator}`
            : item.condition,
        )
        .join(' ');

      const targetWhere = targetWhereConditions
        .map((c, i) => ({
          condition: c.trim(),
          operator: targetWhereOperators[i] || 'AND',
        }))
        .filter((item) => item.condition)
        .map((item, i, arr) =>
          i < arr.length - 1
            ? `${item.condition} ${item.operator}`
            : item.condition,
        )
        .join(' ');

      if (editingStepId) {
        // Update existing step
        const stepIndex = funnelSteps.findIndex((s) => s.id === editingStepId);
        if (stepIndex !== -1) {
          const updatedSteps = [...funnelSteps];
          updatedSteps[stepIndex] = {
            id: editingStepId,
            sourceScope: formSourceEventData.scope,
            sourceScopeName: formSourceEventData.scope,
            sourceStateName: formSourceEventData.stateName || '',
            sourceEventName: formSourceEventData.eventName,
            sourceEventParam: formSourceEventParam,
            sourceEventWhere: sourceWhere,
            targetScope: formTargetEventData.scope,
            targetScopeName: formTargetEventData.scope,
            targetStateName: formTargetEventData.stateName || '',
            targetEventName: formTargetEventData.eventName,
            targetEventParam: formTargetEventParam,
            targetEventWhere: targetWhere,
          };
          setFunnelSteps(updatedSteps);
          setEditingStepId(null);
          showToast('Funnel step updated successfully!', 'success');
        }
      } else {
        // Add new step
        const newStep: FunnelStep = {
          id: Date.now().toString(),
          sourceScope: formSourceEventData.scope,
          sourceScopeName: formSourceEventData.scope,
          sourceStateName: formSourceEventData.stateName || '',
          sourceEventName: formSourceEventData.eventName,
          sourceEventParam: formSourceEventParam,
          sourceEventWhere: sourceWhere,
          targetScope: formTargetEventData.scope,
          targetScopeName: formTargetEventData.scope,
          targetStateName: formTargetEventData.stateName || '',
          targetEventName: formTargetEventData.eventName,
          targetEventParam: formTargetEventParam,
          targetEventWhere: targetWhere,
        };

        setFunnelSteps([...funnelSteps, newStep]);
        showToast('Funnel step added successfully!', 'success');
      }
    }

    // Clear form and hide it
    clearForm();
    setSourceEventsList([]);
    setTargetEventsList([]);
    setShowAddStepForm(false);
  };

  // Clear the form
  const clearForm = () => {
    // Keep table selection/config persistent across step add/edit actions.
    setSelectedSourceState('');
    setSelectedTargetState('');
    setTargetStateManuallySelected(false);
    setFormSourceEvent('');
    setFormTargetEvent('');
    setFormSourceEventData(null);
    setFormTargetEventData(null);
    setFormSourceEventParam('');
    setFormTargetEventParam('');
    // Clear WHERE conditions (FUN-51)
    setSourceWhereConditions(['']);
    setTargetWhereConditions(['']);
    setSourceWhereOperators(['AND']);
    setTargetWhereOperators(['AND']);
    setShowSourceWhereConditions(false);
    setShowTargetWhereConditions(false);
    // Clear multi-event lists (NEW)
    setSourceEventsList([]);
    setTargetEventsList([]);
  };

  // Edit funnel step
  const editFunnelStep = (stepId: string) => {
    const step = funnelSteps.find((s) => s.id === stepId);
    if (!step) return;

    // Check if this is a new multi-event format step
    // NOTE: This handles backward compatibility with old format steps created in the legacy portal
    // Old format steps are automatically converted to new format for display and editing
    if (step.sourceEvents && step.targetEvents) {
      // NEW FORMAT: Load multi-event lists
      setSourceEventsList([...step.sourceEvents]);
      setTargetEventsList([...step.targetEvents]);

      // Clear single-event form fields
      setSelectedSourceState('');
      setSelectedTargetState('');
      setFormSourceEvent('');
      setFormTargetEvent('');
      setFormSourceEventData(null);
      setFormTargetEventData(null);
      setFormSourceEventParam('');
      setFormTargetEventParam('');
      setSourceWhereConditions(['']);
      setTargetWhereConditions(['']);
      setSourceWhereOperators(['AND']);
      setTargetWhereOperators(['AND']);
      setShowSourceWhereConditions(false);
      setShowTargetWhereConditions(false);
    } else {
      // OLD FORMAT: Load single events and convert to new format for display
      // Convert old format to StateEventOption for display in event lists
      const sourceEventOption: StateEventOption = {
        stateName: step.sourceStateName || '',
        eventName: step.sourceEventName || '',
        scope: step.sourceScope || '',
        scopeName: step.sourceScopeName || step.sourceScope || '',
        eventWhere: step.sourceEventWhere,
      };

      const targetEventOption: StateEventOption = {
        stateName: step.targetStateName || '',
        eventName: step.targetEventName || '',
        scope: step.targetScope || '',
        scopeName: step.targetScopeName || step.targetScope || '',
        eventWhere: step.targetEventWhere,
      };

      // Populate the event lists so they display in the UI
      setSourceEventsList([sourceEventOption]);
      setTargetEventsList([targetEventOption]);

      // Clear single-event form fields (we're now using the list-based UI)
      setSelectedSourceState('');
      setSelectedTargetState('');
      setFormSourceEvent('');
      setFormTargetEvent('');
      setFormSourceEventData(null);
      setFormTargetEventData(null);
      setFormSourceEventParam('');
      setFormTargetEventParam('');

      // Parse WHERE conditions (FUN-51) - they're already in the StateEventOption
      setSourceWhereConditions(['']);
      setTargetWhereConditions(['']);
      setSourceWhereOperators(['AND']);
      setTargetWhereOperators(['AND']);

      // Don't show WHERE sections since conditions are in the event options
      setShowSourceWhereConditions(false);
      setShowTargetWhereConditions(false);
    }

    // Set editing state
    setEditingStepId(stepId);

    // Scroll to form
    document
      .getElementById('funnelForm')
      ?.scrollIntoView({ behavior: 'smooth', block: 'start' });

    showToast(
      'Editing funnel step. Update the values and click "Update Step".',
      'info',
    );
  };

  // Cancel edit
  const cancelEdit = () => {
    if (editingStepId) {
      setEditingStepId(null);
      clearForm();
      setSourceEventsList([]);
      setTargetEventsList([]);
      setShowAddStepForm(false);
      showToast('Edit cancelled.', 'info');
    }
  };

  // Remove funnel step
  const removeFunnelStep = (stepId: string) => {
    setFunnelSteps(funnelSteps.filter((step) => step.id !== stepId));
  };

  const duplicateFunnelStep = (stepId: string) => {
    const stepIndex = funnelSteps.findIndex((s) => s.id === stepId);
    if (stepIndex === -1) return;
    const original = funnelSteps[stepIndex];
    const duplicate: FunnelStep = { ...original, id: Date.now().toString() };
    const updatedSteps = [...funnelSteps];
    updatedSteps.splice(stepIndex + 1, 0, duplicate);
    setFunnelSteps(updatedSteps);
    showToast('Funnel step duplicated!', 'success');
  };

  // Update funnel step
  const updateFunnelStep = (
    stepId: string,
    field: keyof FunnelStep,
    value: string,
  ) => {
    setFunnelSteps(
      funnelSteps.map((step) =>
        step.id === stepId ? { ...step, [field]: value } : step,
      ),
    );
  };

  // Drag and drop handlers
  const handleDragStart = (e: React.DragEvent, index: number) => {
    setDraggedStepIndex(index);
    e.dataTransfer.effectAllowed = 'move';
    e.dataTransfer.setData('text/html', ''); // For Firefox compatibility
  };

  const handleDragOver = (e: React.DragEvent, index: number) => {
    e.preventDefault();
    e.dataTransfer.dropEffect = 'move';
    setDragOverIndex(index);
  };

  const handleDragLeave = (e: React.DragEvent) => {
    // Only clear dragOverIndex if we're leaving the drop zone entirely
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX;
    const y = e.clientY;

    if (x < rect.left || x > rect.right || y < rect.top || y > rect.bottom) {
      setDragOverIndex(null);
    }
  };

  const handleDrop = (e: React.DragEvent, dropIndex: number) => {
    e.preventDefault();

    if (draggedStepIndex === null || draggedStepIndex === dropIndex) {
      setDraggedStepIndex(null);
      setDragOverIndex(null);
      return;
    }

    // Reorder the funnel steps
    const newSteps = [...funnelSteps];
    const draggedStep = newSteps[draggedStepIndex];

    // Remove the dragged step from its current position
    newSteps.splice(draggedStepIndex, 1);

    // Insert it at the new position
    newSteps.splice(dropIndex, 0, draggedStep);

    setFunnelSteps(newSteps);
    setDraggedStepIndex(null);
    setDragOverIndex(null);

    showToast('Funnel step reordered successfully!', 'success');
  };

  const handleDragEnd = () => {
    setDraggedStepIndex(null);
    setDragOverIndex(null);
  };

  // Dark mode detection and CSS variable updates
  useEffect(() => {
    const updateStyles = () => {
      const isDark =
        document.documentElement.classList.contains('dark') ||
        window.matchMedia('(prefers-color-scheme: dark)').matches;

      const root = document.documentElement;
      if (isDark) {
        // AI Insights
        root.style.setProperty('--insights-bg', '#F9F6F6');
        root.style.setProperty('--insights-border', '#F9F6F6');
        root.style.setProperty('--insights-text', '#1f2937');
        // Funnel Steps
        root.style.setProperty('--funnel-step-bg', '#F9F6F6');
        root.style.setProperty('--funnel-step-border', '#F9F6F6');
        root.style.setProperty('--funnel-step-text', '#e5e7eb');
        // Query History - now uses Tailwind classes for proper theme support
      } else {
        // AI Insights
        root.style.setProperty('--insights-bg', 'F9F6F6');
        root.style.setProperty('--insights-border', '#F9F6F6');
        root.style.setProperty('--insights-text', '#1f2937');
        // Funnel Steps
        root.style.setProperty('--funnel-step-bg', '#F9F6F6');
        root.style.setProperty('--funnel-step-border', '#F9F6F6');
        root.style.setProperty('--funnel-step-text', '#1f2937');
        // Query History - now uses Tailwind classes for proper theme support
      }
    };

    // Initial update
    updateStyles();

    // Listen for theme changes
    const mediaQuery = window.matchMedia('(prefers-color-scheme: dark)');
    mediaQuery.addListener(updateStyles);

    // Also listen for class changes on html element (Tailwind dark mode)
    const observer = new MutationObserver(updateStyles);
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['class'],
    });

    return () => {
      mediaQuery.removeListener(updateStyles);
      observer.disconnect();
    };
  }, []);

  // Execute query
  // Function to interrupt/stop active funnel query
  const interruptQuery = async () => {
    try {
      console.log(
        '🛑 User clicked interrupt - setting userInterrupted to true',
      );
      // Mark that user initiated the interruption (both state and ref)
      setUserInterrupted(true);
      userInterruptedRef.current = true; // Synchronous update

      console.log('🛑 Aborting controller:', !!abortController);
      // First, abort the current request using AbortController
      if (abortController) {
        abortController.abort();
        setAbortController(null);
      }

      // Then, call the backend interrupt endpoint
      const response = await fetch(
        getFunnelyticsApiUrl('/api/funnelytics/interrupt-query'),
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          credentials: 'include',
        },
      );

      if (response.ok) {
        const data = await response.json();
        showToast(
          'Funnel generation interrupted. Database query may continue in background.',
          'info',
        );
        console.log('Query interrupted:', data);
      } else {
        console.warn(
          'Backend interrupt request failed, but local abort was successful',
        );
        showToast('Query interrupted locally', 'info');
      }
    } catch (error) {
      console.error('Error interrupting query:', error);
      showToast('Query interrupted locally', 'info');
    } finally {
      // Reset interrupt state
      setCanInterrupt(false);
      setIsLoading(false);
      setAbortController(null);
      // Don't reset userInterrupted here - let executeQuery() handle it
    }
  };

  const executeQuery = async (): Promise<boolean> => {
    if (funnelSteps.length === 0) {
      alert('Please add at least one funnel step');
      return false;
    }

    // Validate custom table config if custom table is selected
    if (selectedTable === 'custom') {
      const requiredFields = [
        { field: 'table_name', label: 'Table Name' },
        { field: 'user_id_expr', label: 'User ID Expression' },
        { field: 'session_id_expr', label: 'Session ID Expression' },
        { field: 'timestamp_expr', label: 'Timestamp Expression' },
        { field: 'date_partition_expr', label: 'Date Partition Expression' },
        { field: 'scope_expr', label: 'Scope Expression' },
        { field: 'state_expr', label: 'State Expression' },
        { field: 'event_expr', label: 'Event Expression' },
        { field: 'city_id_expr', label: 'City ID Expression' },
      ];

      const missingField = requiredFields.find(
        ({ field }) =>
          !customTableConfig[field as keyof typeof customTableConfig]?.trim(),
      );

      if (missingField) {
        alert(
          `Please provide ${missingField.label} for custom table configuration`,
        );
        return false;
      }
    }

    // Validate custom metric if selected
    if (selectedMetric === 'custom') {
      if (!customMetricExpression.trim()) {
        alert('Please provide a SQL expression for the custom metric');
        return false;
      }
      if (!customMetricLabel.trim()) {
        alert('Please provide a display label for the custom metric');
        return false;
      }
    }

    const partitionForQuery = resolvePartitionForQuery();
    if (!partitionForQuery) {
      showToast('Please enter a custom partition column', 'error');
      return false;
    }

    console.log('🚀 Starting query execution');
    setIsLoading(true);
    setCanInterrupt(true); // Enable interrupt functionality
    setUserInterrupted(false); // Reset user interrupted flag
    userInterruptedRef.current = false; // Reset ref as well
    console.log('🚀 Set userInterrupted to false at start');
    // Clear previous results and errors to avoid showing stale data
    setResults('');
    setQueryError(null);
    setRawQueryResults([]);
    setQueryResultsMetadata(null);
    setVisualization('');
    setInsights('');
    setAnalysisId(null); // Reset analysis ID for new query
    setQueryName(''); // Clear query name for new query

    // Create AbortController for this request
    const controller = new AbortController();
    setAbortController(controller);

    try {
      const queryData = {
        start_date: startDate,
        end_date: endDate,
        country_code: countryCode.length > 0 ? countryCode : [], // Send empty array instead of null
        city_names: cityName.length > 0 ? cityName : [], // Send empty array instead of null
        ost_type: osType.length > 0 ? osType : [], // Send empty array instead of null
        analysis_prompt: analysisPrompt,
        funnel_steps: funnelSteps,
        partition: partitionForQuery,
        metric: selectedMetric,
        custom_metric_expression:
          selectedMetric === 'custom' ? customMetricExpression : null,
        custom_metric_label:
          selectedMetric === 'custom' ? customMetricLabel : null,
        query_name: queryName.trim() || null,
        table_config:
          selectedTable === 'custom'
            ? (() => {
                // Only send custom table config if all required fields are filled
                // Filter out empty optional fields (ost_expr) to avoid sending empty strings
                const config: any = {
                  table_name: customTableConfig.table_name,
                  user_id_expr: customTableConfig.user_id_expr,
                  session_id_expr: customTableConfig.session_id_expr,
                  timestamp_expr: customTableConfig.timestamp_expr,
                  date_partition_expr: customTableConfig.date_partition_expr,
                  scope_expr: customTableConfig.scope_expr,
                  state_expr: customTableConfig.state_expr,
                  event_expr: customTableConfig.event_expr,
                  city_id_expr: customTableConfig.city_id_expr,
                };
                // Only include optional fields if they have values
                if (
                  customTableConfig.ost_expr &&
                  customTableConfig.ost_expr.trim()
                ) {
                  config.ost_expr = customTableConfig.ost_expr;
                }

                return config;
              })()
            : { table_name: selectedTable }, // BYOQ: pass table name in table_config for predefined tables
      };

      // Call isolated Funnelytics API (not agent-based) with extended timeout for long queries
      // Bypass Next.js proxy timeout in development by connecting directly to backend
      // Use the controller we already created for interrupt functionality
      // Set timeout for 5 minutes to allow for complex queries (especially from shared analysis)
      const timeoutId = setTimeout(() => {
        // Only abort if user hasn't interrupted during the wait (check ref for immediate access)
        if (!userInterruptedRef.current) {
          console.log('⏰ Query timeout triggered after 5 minutes');
          controller.abort();
        } else {
          console.log('⏰ Query timeout skipped - user already interrupted');
        }
      }, 300000); // 5 minutes timeout

      const response = await fetch(
        getFunnelyticsApiUrl('/api/funnelytics/execute-query'),
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          credentials: 'include', // Important for auth cookies
          body: JSON.stringify(queryData),
          signal: controller.signal,
        },
      );

      // Clear timeout if it was set
      if (timeoutId) {
        clearTimeout(timeoutId);
      }

      if (!response.ok) {
        let serverDetail = '';
        try {
          const errorBody = await response.json();
          serverDetail = errorBody?.detail || errorBody?.message || '';
        } catch {
          // response body wasn't JSON
        }
        throw new Error(
          serverDetail
            ? `Server error (${response.status}): ${serverDetail}`
            : `HTTP error! status: ${response.status}`,
        );
      }

      const data = await response.json();

      // Debug: Log the actual response to console
      console.log('Backend response:', data);

      // Handle different types of errors
      if (data.error === 'table_not_found') {
        const errorInfo = {
          type: 'table_not_found',
          title: 'Table Not Found',
          message:
            data.message ||
            'The requested table does not exist in the database.',
          details: data.details,
          query: data.query_executed,
        };
        setQueryError(errorInfo);
        setUserTransitionResultsExpanded(true);
        showToast(`Query failed: ${errorInfo.title}`, 'error');
        setResults(data.results || '');
        setRawQueryResults([]);
        setQueryResultsMetadata(null);
        setVisualization('');
        setInsights('');
      } else if (data.error === 'query_execution_failed') {
        const errorInfo = {
          type: 'query_execution_failed',
          title: 'Query Execution Failed',
          message: data.message || 'The query could not be executed.',
          details: data.details,
          query: data.query_executed,
        };
        setQueryError(errorInfo);
        setUserTransitionResultsExpanded(true);
        showToast(`Query failed: ${errorInfo.title}`, 'error');
        setResults(data.results || '');
        setRawQueryResults([]);
        setQueryResultsMetadata(null);
        setVisualization('');
        setInsights('');
      } else if (data.error) {
        const errorTitleMap: Record<string, string> = {
          query_timeout: 'Query Timeout',
          service_unavailable: 'Service Temporarily Unavailable',
          connection_dropped: 'Connection Interrupted',
          query_aborted: 'Query Interrupted by User',
        };
        const errorInfo = {
          type: data.error,
          title: errorTitleMap[data.error] || 'Query Error',
          message: data.message || 'An unexpected error occurred.',
          details: data.details,
          query: data.query_executed,
        };
        setQueryError(errorInfo);
        setUserTransitionResultsExpanded(true);
        showToast(`Query failed: ${errorInfo.title}`, 'error');
        setResults(data.results || '');
        setRawQueryResults([]);
        setQueryResultsMetadata(null);
        setVisualization('');
        setInsights('');
      } else {
        setQueryError(null);
        // Use enhanced table if raw query results are available
        if (
          data.raw_query_results &&
          Array.isArray(data.raw_query_results) &&
          data.raw_query_results.length > 0
        ) {
          setEnhancedTableData(
            data.raw_query_results,
            '✅ Funnel Query Executed Successfully',
            `Generated funnel analysis with ${data.raw_query_results.length} data points`,
            'blue',
          );
        } else {
          // Fallback to backend-formatted results if raw data not available
          setResults(
            data.results ||
              '<div class="bg-green-50 dark:bg-green-900/20 border border-green-200 dark:border-green-800 rounded-lg p-4"><div class="flex items-center"><svg class="w-4 h-4 text-green-600 dark:text-green-400 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"></path></svg><span class="text-green-800 dark:text-green-200 font-medium">Query executed successfully</span></div></div>',
          );
          setRawQueryResults([]);
          setQueryResultsMetadata(null);
        }

        setVisualization(data.visualization || '');
        setInsights(data.insights || '');

        // Extract partition values from the response data and populate dropdown
        if (data.partition_values && Array.isArray(data.partition_values)) {
          setAvailablePartitionValues(
            normalizePartitionOptions(data.partition_values, 'Overall'),
          );
        }

        // Capture analysis ID for stateless operations
        if (data.analysis_id) {
          setAnalysisId(data.analysis_id);
          if (editingPublishedAnalysisId) setHasUnconfirmedChanges(true);
          console.log(
            'Captured analysis ID for stateless operations:',
            data.analysis_id,
          );
        }
      }

      // Add to history
      const historyItem: QueryHistoryItem = {
        id: Date.now().toString(),
        title:
          data.query_name ||
          queryName ||
          `Funnel Analysis - ${funnelSteps.length} steps`,
        subtitle: `${startDate} to ${endDate}`,
        status: 'completed',
        tags: [
          countryCode.length > 0 ? countryCode.join(', ') : 'All Countries',
          osType.length > 0 ? osType.join(', ') : 'All Platforms',
          selectedMetric === 'custom' && customMetricLabel
            ? `Metric: ${customMetricLabel}`
            : `Metric: ${selectedMetric}`,
        ],
        results: data.results || '',
        timestamp: new Date().toISOString(),
        queryParams: {
          startDate,
          endDate,
          countryCode,
          cityName,
          osType,
          analysisPrompt,
          funnelSteps: [...funnelSteps], // Create a copy
          metric: selectedMetric,
          customMetricExpression:
            selectedMetric === 'custom' ? customMetricExpression : undefined,
          customMetricLabel:
            selectedMetric === 'custom' ? customMetricLabel : undefined,
          selectedTable,
          customTableConfig:
            selectedTable === 'custom' ? customTableConfig : undefined,
        },
        visualization: data.visualization,
        insights: data.insights,
        // Include analysis_id for database-backed resume functionality
        analysis_id: data.analysis_id || null,
        // Store raw query results for consistent table formatting
        raw_query_results: data.raw_query_results || null,
      };

      const updatedHistory = [historyItem, ...queryHistory];
      // Keep only the last 50 queries to prevent localStorage bloat
      const limitedHistory = updatedHistory.slice(0, 50);
      setQueryHistory(limitedHistory);
      return true;
    } catch (error) {
      console.error('Query execution failed:', error);
      console.log('🛑 Error handler - userInterrupted:', userInterrupted);
      console.log(
        '🛑 Error type:',
        error instanceof Error ? error.name : typeof error,
      );

      let errorMessage = 'Unknown error occurred';

      if (error instanceof Error) {
        if (error.name === 'AbortError') {
          // Check if it was user-initiated interrupt or timeout
          console.log(
            '🛑 AbortError detected - userInterrupted state:',
            userInterrupted,
          );
          console.log(
            '🛑 AbortError detected - userInterrupted ref:',
            userInterruptedRef.current,
          );
          console.log('🛑 canInterrupt state:', canInterrupt);
          console.log('🛑 isLoading state:', isLoading);

          if (userInterruptedRef.current) {
            errorMessage =
              'Funnel generation was interrupted by user. Note: Database query may still be running in background.';
            console.log('🛑 Using user interrupt message');
          } else {
            errorMessage =
              'Query timed out after 5 minutes. Try reducing your date range or simplifying funnel steps.';
            console.log(
              '🛑 Using timeout message - userInterruptedRef is:',
              userInterruptedRef.current,
            );
          }
        } else {
          errorMessage = error.message;
        }
      }

      const isAbort = error instanceof Error && error.name === 'AbortError';
      setQueryError({
        type: isAbort ? 'abort' : 'request_failed',
        title: isAbort
          ? userInterruptedRef.current
            ? 'Query Interrupted'
            : 'Query Timeout'
          : 'Query Execution Failed',
        message: errorMessage,
      });
      setUserTransitionResultsExpanded(true);
      showToast(errorMessage, 'error');
      setResults('');
      setRawQueryResults([]);
      setQueryResultsMetadata(null);
      return true;
    } finally {
      setIsLoading(false);
      setCanInterrupt(false);
      setAbortController(null);
      // Reset userInterrupted after error handler has had time to run
      setTimeout(() => {
        console.log('🧹 Cleaning up userInterrupted flag after error handling');
        setUserInterrupted(false);
        userInterruptedRef.current = false;
      }, 500);
    }
  };

  // Fetch D3 visualization data when analysisId is set
  useEffect(() => {
    if (analysisId && currentStep === 3) {
      console.log('🎨 Fetching D3 visualization data...');
      fetchD3Visualization(
        selectedVisualizationType as 'sankey' | 'funnel',
        selectedMetric,
        selectedPartitionValue,
      );
    }
  }, [analysisId, currentStep]);

  // Load shared status for existing query history items
  return (
    <>
      {/* Toast Notification */}
      {toastMessage && (
        <div className="fixed top-6 right-6 z-[9999] animate-slide-in-right">
          <div
            className={`flex items-center px-4 py-3 rounded-lg shadow-lg border max-w-md ${
              toastMessage.type === 'error'
                ? 'bg-red-50 dark:bg-red-900/90 border-red-300 dark:border-red-700 text-red-800 dark:text-red-200'
                : toastMessage.type === 'success'
                  ? 'bg-green-50 dark:bg-green-900/90 border-green-300 dark:border-green-700 text-green-800 dark:text-green-200'
                  : 'bg-blue-50 dark:bg-blue-900/90 border-blue-300 dark:border-blue-700 text-blue-800 dark:text-blue-200'
            }`}
          >
            {toastMessage.type === 'error' ? (
              <ExclamationCircleIcon className="w-5 h-5 mr-2 flex-shrink-0" />
            ) : toastMessage.type === 'success' ? (
              <CheckCircleIcon className="w-5 h-5 mr-2 flex-shrink-0" />
            ) : (
              <InformationCircleIcon className="w-5 h-5 mr-2 flex-shrink-0" />
            )}
            <span className="text-sm font-medium flex-1">
              {toastMessage.text}
            </span>
            <button
              onClick={() => setToastMessage(null)}
              className="ml-3 flex-shrink-0 hover:opacity-70"
              aria-label="Dismiss"
            >
              <XMarkIcon className="w-4 h-4" />
            </button>
          </div>
        </div>
      )}

      {/* Clear History Modal */}
      <ClearHistoryModal />

      {/* Node/Step Rename Modal */}
      <RenameNodeModal />

      {/* Enhanced table styling for Funnelytics results */}
      <style>{`
        .funnelytics-results .table {
          margin-bottom: 0;
        }

        .funnelytics-results .table th {
          background-color: #7A9A5F !important;
          color: white !important;
          border-bottom: 2px solid #A5B68D !important;
          position: sticky;
          top: 0;
          z-index: 10;
        }

        .funnelytics-results .table td {
          font-size: 0.9rem;
          white-space: nowrap;
          max-width: 150px;
          overflow: hidden;
          text-overflow: ellipsis;
        }

        .funnelytics-results .table tbody tr:hover {
          background-color: #E8F0E0 !important;
        }

        .funnelytics-results .badge.bg-primary {
          background-color: #A5B68D !important;
        }

        .funnelytics-results .badge.bg-info {
          background-color: #8FA876 !important;
        }

        .funnelytics-results .alert-success {
          background-color: #E8F0E0;
          border-color: #A5B68D;
          color: #6B8E4A;
        }

        .funnelytics-results .alert-info {
          background-color: #D4E1C8;
          border-color: #8FA876;
          color: #7A9A5F;
        }

        .funnelytics-results .table-responsive {
          border: 1px solid #A5B68D;
          border-radius: 8px;
        }

        /* Enhanced AI Insights styling matching original implementation */
        :root {
          --insights-bg: #F9F6F6;
          --insights-border: #F9F6F6;
          --insights-text: #1f2937;
          --funnel-step-bg: #F9F6F6;
          --funnel-step-border: #F9F6F6;
          --funnel-step-text: #1f2937;
          --query-history-bg: linear-gradient(45deg, #E8F0E0, #D4E1C8);
          --query-history-border: #A5B68D;
          --query-history-text: #1f2937;
        }

        .insights-container {
          background: linear-gradient(45deg, #E8F0E0, #D4E1C8) !important;
          border: 2px solid #A5B68D !important;
          color: #1f2937 !important;
        }

        /* Dark mode support for insights - using multiple selectors for maximum compatibility */
        @media (prefers-color-scheme: dark) {
          .insights-container {
            background: linear-gradient(45deg, #1f2937, #374151) !important;
            border: 2px solid #6b7280 !important;
            color: #e5e7eb !important;
          }
        }

        .dark .insights-container {
          background: linear-gradient(45deg, #1f2937, #374151) !important;
          border: 2px solid #6b7280 !important;
          color: #e5e7eb !important;
        }

        html.dark .insights-container {
          background: linear-gradient(45deg, #1f2937, #374151) !important;
          border: 2px solid #6b7280 !important;
          color: #e5e7eb !important;
        }

        [data-theme="dark"] .insights-container {
          background: linear-gradient(45deg, #1f2937, #374151) !important;
          border: 2px solid #6b7280 !important;
          color: #e5e7eb !important;
        }

        /* Markdown content styling */
        .insights-container h1, .insights-container h2, .insights-container h3, .insights-container h4, .insights-container h5, .insights-container h6 {
          color: #6B8E4A !important;
          margin-top: 1.5rem !important;
          margin-bottom: 0.75rem !important;
          font-weight: 600 !important;
        }

        /* Dark mode markdown headings */
        @media (prefers-color-scheme: dark) {
          .insights-container h1, .insights-container h2, .insights-container h3, .insights-container h4, .insights-container h5, .insights-container h6 {
            color: #86efac !important;
          }
        }

        .dark .insights-container h1, .dark .insights-container h2, .dark .insights-container h3, .dark .insights-container h4, .dark .insights-container h5, .dark .insights-container h6 {
          color: #86efac !important;
        }

        html.dark .insights-container h1, html.dark .insights-container h2, html.dark .insights-container h3, html.dark .insights-container h4, html.dark .insights-container h5, html.dark .insights-container h6 {
          color: #86efac !important;
        }

        .insights-container h1 { font-size: 1.5rem !important; }
        .insights-container h2 { font-size: 1.35rem !important; }
        .insights-container h3 { font-size: 1.25rem !important; }
        .insights-container h4 { font-size: 1.15rem !important; }
        .insights-container h5 { font-size: 1.1rem !important; }
        .insights-container h6 { font-size: 1.05rem !important; }

        .insights-container ul, .insights-container ol {
          padding-left: 1.5rem !important;
          margin-bottom: 1rem !important;
          list-style: disc !important;
        }

        .insights-container ul {
          list-style-type: disc !important;
        }

        .insights-container ol {
          list-style-type: decimal !important;
        }

        .insights-container li {
          margin-bottom: 0.25rem !important;
          display: list-item !important;
          list-style: inherit !important;
        }

        .insights-container p {
          margin-bottom: 1rem !important;
          line-height: 1.6 !important;
        }

        .insights-container strong {
          color: #7A9A5F !important;
          font-weight: 600;
        }

        /* Dark mode strong text */
        @media (prefers-color-scheme: dark) {
          .insights-container strong {
            color: #86efac !important;
          }
        }

        .dark .insights-container strong {
          color: #86efac !important;
        }

        html.dark .insights-container strong {
          color: #86efac !important;
        }

        /* Funnel step cards */
        .funnel-step {
          background: linear-gradient(45deg, #E8F0E0, #D4E1C8) !important;
          border-color: #A5B68D !important;
        }

        /* Dark mode funnel steps */
        @media (prefers-color-scheme: dark) {
          .funnel-step {
            background: linear-gradient(45deg, #374151, #4b5563) !important;
            border-color: #6b7280 !important;
          }
        }

        .dark .funnel-step {
          background: linear-gradient(45deg, #374151, #4b5563) !important;
          border-color: #6b7280 !important;
        }

        /* Funnel step number circle */
        .funnel-step-number {
          background-color: #6B514C !important;
        }

        /* Dark mode funnel step number */
        @media (prefers-color-scheme: dark) {
          .funnel-step-number {
            background-color: #6b7280 !important;
          }
        }

        .dark .funnel-step-number {
          background-color: #6b7280 !important;
        }

        /* Query history items - now handled by Tailwind classes for proper theme support */

        .insights-container code {
          background-color: #f8f9fa !important;
          border: 1px solid #e9ecef;
          border-radius: 3px;
          padding: 0.125rem 0.25rem;
          font-size: 0.875em;
          color: #495057 !important;
        }

        .insights-container pre {
          background-color: #f8f9fa !important;
          border: 1px solid #e9ecef;
          border-radius: 5px;
          padding: 1rem;
          overflow-x: auto;
          margin-bottom: 1rem;
        }

        /* Dark mode code blocks */
        @media (prefers-color-scheme: dark) {
          .insights-container code {
            background-color: #374151 !important;
            border: 1px solid #6b7280;
            color: #e5e7eb !important;
          }

          .insights-container pre {
            background-color: #374151 !important;
            border: 1px solid #6b7280;
            color: #e5e7eb !important;
          }
        }

        .dark .insights-container code {
          background-color: #374151 !important;
          border: 1px solid #6b7280;
          color: #e5e7eb !important;
        }

        .dark .insights-container pre {
          background-color: #374151 !important;
          border: 1px solid #6b7280;
          color: #e5e7eb !important;
        }

        /* Section header styling using green-500 */
        .section-header {
          background-color: #00804A !important; /* green-500 */
          color: white !important;
        }

        /* Dark mode section headers */
        @media (prefers-color-scheme: dark) {
          .section-header {
            background-color: #22c55e !important; /* green-500 */
          }
        }

        .dark .section-header {
          background-color: #22c55e !important; /* green-500 */
        }

        /* Visualization control buttons */
        .viz-btn-active {
          background-color: #16a34a !important; /* green-600 */
          border-color: #16a34a !important;
          color: white !important;
        }

        .viz-btn-active:hover {
          background-color: #15803d !important; /* green-700 */
          border-color: #15803d !important;
        }

        .viz-btn-inactive {
          background-color: white !important;
          border-color: #d1d5db !important;
          color: #374151 !important;
        }

        .viz-btn-inactive:hover {
          background-color: #f9fafb !important;
        }

        /* Dark mode visualization buttons */
        @media (prefers-color-scheme: dark) {
        .viz-btn-active {
          background-color: #16a34a !important; /* green-600 */
          border-color: #16a34a !important;
          color: white !important;
        }

        .viz-btn-active:hover {
          background-color: #15803d !important; /* green-700 */
          border-color: #15803d !important;
        }

        .viz-btn-inactive {
          background-color: white !important;
          border-color: #d1d5db !important;
          color: #374151 !important;
        }

        .viz-btn-inactive:hover {
          background-color: #f9fafb !important;
        }
        }

        .dark .viz-btn-active {
          background-color: #16a34a !important; /* green-600 */
          border-color: #16a34a !important;
          color: white !important;
        }

        .dark .viz-btn-active:hover {
          background-color: #15803d !important; /* green-700 */
          border-color: #15803d !important;
        }

        .dark .viz-btn-inactive {
          background-color: #374151 !important;
          border-color: #4b5563 !important;
          color: #e5e7eb !important;
        }

        .dark .viz-btn-inactive:hover {
          background-color: #4b5563 !important;
        }

        .insights-container blockquote {
          border-left: 4px solid #A5B68D;
          padding-left: 1rem;
          margin-left: 0;
          margin-bottom: 1rem;
          color: #6c757d;
          font-style: italic;
        }

        .insights-container hr {
          border: none;
          border-top: 2px solid #A5B68D;
          margin: 2rem 0 !important;
        }

        /* Ensure proper spacing between sections */
        .insights-container h2 + p,
        .insights-container h3 + p,
        .insights-container h4 + p {
          margin-top: 0.5rem !important;
        }

        .insights-container ul + h2,
        .insights-container ul + h3,
        .insights-container ul + h4,
        .insights-container ol + h2,
        .insights-container ol + h3,
        .insights-container ol + h4 {
          margin-top: 2rem !important;
        }

        /* Toast slide-in animation */
        @keyframes slideInRight {
          from {
            opacity: 0;
            transform: translateX(100%);
          }
          to {
            opacity: 1;
            transform: translateX(0);
          }
        }
        .animate-slide-in-right {
          animation: slideInRight 0.3s ease-out;
        }

        /* Sidebar Transitions */
        @keyframes slideIn {
          from {
            opacity: 0;
            transform: translateX(-10px);
          }
          to {
            opacity: 1;
            transform: translateX(0);
          }
        }

        @keyframes fadeIn {
          from {
            opacity: 0;
          }
          to {
            opacity: 1;
          }
        }

        /* Tooltip Enhancement */
        [title]:hover::after {
          content: attr(title);
          position: absolute;
          left: 100%;
          top: 50%;
          transform: translateY(-50%);
          background: rgba(0, 0, 0, 0.9);
          color: white;
          padding: 0.5rem 0.75rem;
          border-radius: 0.5rem;
          font-size: 0.875rem;
          white-space: nowrap;
          z-index: 1000;
          margin-left: 0.5rem;
          pointer-events: none;
          animation: fadeIn 0.2s ease-in-out;
        }

        /* Sidebar Icon Pulse on Hover */
        .sidebar-icon-hover:hover {
          animation: pulse 0.5s ease-in-out;
        }

        @keyframes pulse {
          0%, 100% {
            transform: scale(1);
          }
          50% {
            transform: scale(1.1);
          }
        }
      `}</style>

      {/* Collapsed Sidebar - Completely Fixed to viewport */}
      {!isSidebarExpanded && (
        <div
          className="fixed left-0 bg-white dark:bg-gray-800 border-r border-gray-200 dark:border-gray-700 shadow-lg flex flex-col"
          style={{
            width: '60px',
            top: '210px',
            height: 'calc(100vh - 210px)',
            position: 'fixed',
            zIndex: 50,
          }}
        >
          {/* >> Button - Fixed at top */}
          <div className="px-2 py-4 border-b border-gray-200 dark:border-gray-700 flex items-center justify-center flex-shrink-0">
            <button
              onClick={() => setIsSidebarExpanded(!isSidebarExpanded)}
              className="p-2 text-gray-700 dark:text-gray-300 hover:bg-green-50 dark:hover:bg-gray-600 rounded-lg transition-all duration-200 hover:scale-110 active:scale-95"
              title="Expand sidebar"
            >
              <svg
                className="w-6 h-6 text-green-600 dark:text-green-500"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M13 5l7 7-7 7M5 5l7 7-7 7"
                />
              </svg>
            </button>
          </div>

          {/* Query History Icons - Scrollable */}
          <div className="flex-1 overflow-y-auto overflow-x-hidden p-2">
            <div className="space-y-3">
              {queryHistory.map((item, index) => (
                <div key={item.id} className="relative">
                  <button
                    onClick={() => resumeAnalysis(item)}
                    className="p-2 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-700 transition-all duration-200 sidebar-icon-hover w-full"
                    title={`${item.title} - ${item.subtitle}`}
                  >
                    {item.status === 'completed' ? (
                      <ChartBarIcon className="w-6 h-6 text-green-600 dark:text-green-500 mx-auto" />
                    ) : (
                      <CogIcon className="w-6 h-6 text-gray-500 mx-auto" />
                    )}
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      <div
        className="min-h-screen bg-gray-50 dark:bg-gray-900 transition-colors overflow-x-hidden w-full"
        style={{ maxWidth: '100%' }}
      >
        {/* Main Content */}
        <div className="w-full mx-auto px-4 sm:px-6 py-2">
          {/* Two Column Layout: Query History (Left) + Wizard Steps (Right) */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 w-full">
            {/* Left Sidebar - Query History (Collapsible with smooth animation) */}
            {isSidebarExpanded && (
              <div
                className="lg:col-span-3 lg:order-1 order-2 transition-all duration-500 ease-in-out"
                style={{ overflowX: 'hidden' }}
              >
                {/* Query History */}
                <div className="bg-white dark:bg-gray-800 rounded-lg border border-gray-200 dark:border-gray-700 shadow-lg sticky top-6 overflow-hidden transition-all duration-500 ease-in-out">
                  {/* Header - Expanded State */}
                  {isSidebarExpanded && (
                    <div className="px-4 py-3 border-b border-gray-200 dark:border-gray-700 flex items-center justify-between section-header">
                      <h5 className="font-medium flex items-center">
                        {/* Toggle Button as << */}
                        <button
                          onClick={() =>
                            setIsSidebarExpanded(!isSidebarExpanded)
                          }
                          className="p-1.5 mr-2 text-white hover:bg-green-700 bg-green-600 dark:bg-green-600 dark:hover:bg-green-700 rounded-lg transition-all duration-200 hover:scale-110 active:scale-95"
                          title="Collapse sidebar"
                        >
                          <svg
                            className="w-5 h-5 text-white"
                            fill="none"
                            stroke="currentColor"
                            viewBox="0 0 24 24"
                          >
                            <path
                              strokeLinecap="round"
                              strokeLinejoin="round"
                              strokeWidth={2}
                              d="M11 19l-7-7 7-7m8 14l-7-7 7-7"
                            />
                          </svg>
                        </button>
                        Query History
                      </h5>
                      <button
                        className="p-1 hover:bg-gray-100 dark:hover:bg-gray-700 rounded transition-colors"
                        title="Refresh History"
                        onClick={() => {
                          // Force reload from localStorage
                          try {
                            const savedHistory = localStorage.getItem(
                              'funnelytics_query_history',
                            );
                            if (savedHistory) {
                              const parsedHistory = JSON.parse(savedHistory);
                              setQueryHistory(parsedHistory);
                            }
                          } catch (error) {
                            console.error(
                              'Error refreshing query history:',
                              error,
                            );
                          }
                        }}
                      >
                        <ArrowPathIcon className="w-4 h-4" />
                      </button>
                    </div>
                  )}

                  <div className="p-4 transition-all duration-500">
                    <div className="space-y-3 overflow-y-auto max-h-[calc(100vh-200px)]">
                      {queryHistory.length === 0 ? (
                        <div className="text-center text-gray-500 dark:text-gray-400 py-8">
                          <ClockIcon className="w-12 h-12 mx-auto mb-3 text-gray-300 dark:text-gray-600" />
                          <p className="text-sm font-medium mb-1">
                            No query history yet
                          </p>
                          <p className="text-xs text-gray-400 dark:text-gray-500">
                            Run some funnel analyses to see them here
                          </p>
                        </div>
                      ) : (
                        queryHistory.map((item, index) => (
                          <div
                            key={item.id}
                            className="p-3 border-2 rounded-xl cursor-pointer transition-all duration-300 hover:shadow-md hover:-translate-y-0.5 relative group bg-gradient-to-br from-green-50 to-green-100 border-green-200 text-gray-800 dark:from-gray-700 dark:to-gray-800 dark:border-gray-600 dark:text-gray-100"
                          >
                            <div className="flex items-start justify-between mb-2">
                              <div className="flex items-start flex-1">
                                {item.status === 'completed' ? (
                                  <ChartBarIcon className="w-4 h-4 text-green-600 mr-2 mt-0.5" />
                                ) : (
                                  <CogIcon className="w-4 h-4 text-gray-500 mr-2 mt-0.5" />
                                )}
                                {editingQueryId === item.analysis_id ? (
                                  <input
                                    type="text"
                                    value={editingQueryName}
                                    onChange={(e) =>
                                      setEditingQueryName(e.target.value)
                                    }
                                    onKeyDown={(e) => {
                                      if (e.key === 'Enter') {
                                        saveQueryName(
                                          item.analysis_id!,
                                          editingQueryName,
                                        );
                                      } else if (e.key === 'Escape') {
                                        cancelEditingQueryName();
                                      }
                                    }}
                                    className="flex-1 px-2 py-1 text-sm border border-green-300 dark:border-green-600 rounded focus:outline-none focus:ring-1 focus:ring-green-500 bg-white dark:bg-gray-700 text-gray-800 dark:text-gray-200"
                                    autoFocus
                                  />
                                ) : (
                                  <div className="flex-1">
                                    <div className="flex items-center gap-2 mb-1">
                                      <h6 className="font-semibold text-sm text-gray-800 dark:text-gray-200 leading-tight">
                                        {item.title}
                                      </h6>
                                      {item.is_shared && (
                                        <span className="inline-flex items-center px-2 py-1 rounded-full text-xs font-medium bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-200">
                                          <ShareIcon className="w-3 h-3 mr-1" />
                                          Published
                                        </span>
                                      )}
                                    </div>
                                  </div>
                                )}
                              </div>
                              <div className="flex items-center space-x-2">
                                {item.analysis_id && (
                                  <CircleStackIcon
                                    className="w-4 h-4 text-green-600"
                                    title="Database record available"
                                  />
                                )}
                                <span
                                  className={`px-2 py-1 text-xs rounded-full font-medium ${
                                    item.status === 'completed'
                                      ? 'bg-green-100 text-green-700 border border-green-200'
                                      : item.status === 'running'
                                        ? 'bg-yellow-100 text-yellow-700 border border-yellow-200'
                                        : 'bg-red-100 text-red-700 border border-red-200'
                                  }`}
                                >
                                  {item.status === 'completed'
                                    ? 'Completed'
                                    : item.status}
                                </span>
                              </div>
                            </div>

                            <div className="flex items-center justify-between mb-2">
                              <p className="text-xs text-gray-600 dark:text-gray-300 font-medium">
                                {item.subtitle}
                              </p>
                              <div
                                className="flex items-center text-xs text-gray-500 dark:text-gray-300 ml-2 flex-shrink-0"
                                title={new Date(
                                  item.timestamp,
                                ).toLocaleString()}
                              >
                                <ClockIcon className="w-3 h-3 mr-1" />
                                {getTimeAgo(item.timestamp)}
                              </div>
                            </div>

                            {/* Action buttons */}
                            <div className="mt-2 pt-2 border-t border-gray-200 dark:border-transparent flex justify-end space-x-2">
                              <button
                                className={`px-2 py-1 text-xs border rounded transition-colors ${
                                  item.queryParams
                                    ? 'bg-white border-gray-300 hover:bg-gray-50 text-gray-700'
                                    : 'bg-gray-100 border-gray-200 text-gray-400 cursor-not-allowed'
                                }`}
                                title={
                                  item.queryParams
                                    ? 'Load Parameters and Results'
                                    : 'Cannot load - old format (missing parameters)'
                                }
                                onClick={() => loadQuery(item)}
                                disabled={!item.queryParams}
                              >
                                <ArrowDownTrayIcon className="w-4 h-4 mr-1" />
                                Load
                              </button>

                              {/* Resume Analysis button - only show if analysis_id exists */}
                              {item.analysis_id && (
                                <button
                                  className="px-2 py-1 text-xs bg-green-50 border border-green-300 rounded hover:bg-green-100 transition-colors text-green-700 font-medium"
                                  title="Resume Complete Analysis from Database"
                                  onClick={() => resumeAnalysis(item)}
                                >
                                  <PresentationChartLineIcon className="w-4 h-4 mr-1" />
                                  Resume
                                </button>
                              )}

                              {/* Publish Funnel button - hidden in edit-published mode */}
                              {item.analysis_id &&
                                !editingPublishedAnalysisId && (
                                  <button
                                    className="px-2 py-1 text-xs bg-blue-50 border border-blue-300 rounded hover:bg-blue-100 transition-colors text-blue-700 font-medium"
                                    title="Publish Funnel for All Users"
                                    onClick={() =>
                                      shareAnalysis(
                                        item.analysis_id!,
                                        null,
                                        item.title,
                                      )
                                    }
                                    disabled={
                                      isSharing &&
                                      sharingAnalysisId === item.analysis_id
                                    }
                                  >
                                    {isSharing &&
                                    sharingAnalysisId === item.analysis_id ? (
                                      <div className="animate-spin rounded-full h-3 w-3 border-b-2 border-blue-600 mr-1"></div>
                                    ) : (
                                      <ShareIcon className="w-4 h-4 mr-1" />
                                    )}
                                    Publish
                                  </button>
                                )}

                              {item.results && (
                                <button
                                  className="px-2 py-1 text-xs bg-white dark:bg-gray-600 border border-gray-300 dark:border-gray-500 rounded hover:bg-gray-50 dark:hover:bg-gray-500 transition-colors text-gray-700 dark:text-gray-200"
                                  title="View Results Only"
                                  onClick={() => viewQuery(item)}
                                >
                                  <EyeIcon className="w-4 h-4 mr-1" />
                                  View
                                </button>
                              )}

                              {/* Rename button - only show for database-backed queries */}
                              {item.analysis_id &&
                              editingQueryId === item.analysis_id ? (
                                <div className="flex space-x-1">
                                  <button
                                    className="px-2 py-1 text-xs bg-green-50 border border-green-300 rounded hover:bg-green-100 transition-colors text-green-700"
                                    title="Save Name"
                                    onClick={() =>
                                      saveQueryName(
                                        item.analysis_id!,
                                        editingQueryName,
                                      )
                                    }
                                  >
                                    <CheckCircleIcon className="w-4 h-4" />
                                  </button>
                                  <button
                                    className="px-2 py-1 text-xs bg-gray-50 border border-gray-300 rounded hover:bg-gray-100 transition-colors text-gray-600"
                                    title="Cancel"
                                    onClick={cancelEditingQueryName}
                                  >
                                    ✕
                                  </button>
                                </div>
                              ) : (
                                item.analysis_id && (
                                  <>
                                    <button
                                      className="px-2 py-1 text-xs bg-blue-50 border border-blue-300 rounded hover:bg-blue-100 transition-colors text-blue-700"
                                      title="Rename Query"
                                      onClick={() =>
                                        startEditingQueryName(
                                          item.analysis_id!,
                                          item.title,
                                        )
                                      }
                                    >
                                      <PencilIcon className="w-4 h-4" />
                                    </button>
                                    <button
                                      className="px-2 py-1 text-xs bg-red-50 border border-red-300 rounded hover:bg-red-100 transition-colors text-red-700"
                                      title="Delete Query"
                                      onClick={() =>
                                        deleteQuery(
                                          item.analysis_id!,
                                          item.title,
                                          item.is_shared,
                                        )
                                      }
                                    >
                                      <TrashIcon className="w-4 h-4" />
                                    </button>
                                  </>
                                )
                              )}
                            </div>
                          </div>
                        ))
                      )}
                    </div>

                    {queryHistory.length > 0 && (
                      <div className="mt-4 pt-3 border-t border-gray-200 dark:border-transparent">
                        <button
                          className="w-full px-3 py-2 text-sm text-red-600 border border-red-200 rounded-lg hover:bg-red-50 dark:hover:bg-red-900/20 transition-colors font-medium"
                          onClick={() => setShowClearHistoryModal(true)}
                        >
                          <TrashIcon className="w-4 h-4 mr-2 inline" />
                          Clear All History
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            )}

            {/* Right Content Area - Wizard Steps */}
            <div
              className={`space-y-4 transition-all duration-500 ease-in-out lg:order-2 order-1 ${isSidebarExpanded ? 'lg:col-span-9' : 'lg:col-span-12'}`}
              style={{ ...(!isSidebarExpanded ? { marginLeft: '60px' } : {}) }}
            >
              {/* Step Indicator */}
              <StepIndicator
                currentStep={currentStep}
                stepValidation={stepValidation}
                onStepClick={(step) => setCurrentStep(step)}
              />

              {/* Edit-published banner */}
              {editingPublishedAnalysisId && (
                <div className="flex items-start gap-3 px-4 py-3 bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded-lg text-sm text-blue-800 dark:text-blue-200">
                  <PencilIcon className="w-4 h-4 mt-0.5 flex-shrink-0" />
                  <span>
                    <strong>Editing published funnel.</strong> Re-run with your
                    changes, then click <strong>Confirm Changes</strong> to
                    update the published version.
                  </span>
                </div>
              )}

              {/* Step 1: Filters */}
              {currentStep === 1 && (
                <div
                  id="tour-build-form"
                  className="bg-white dark:bg-gray-800 rounded-lg border border-gray-200 dark:border-gray-700 shadow-sm transition-colors w-full min-w-0"
                  style={{ maxWidth: '100%', overflowX: 'hidden' }}
                >
                  <div className="px-4 py-3 border-b border-gray-200 dark:border-gray-700 section-header">
                    <h5 className="font-medium flex items-center">
                      <AdjustmentsHorizontalIcon className="w-5 h-5 mr-2" />
                      1. Choose Filters
                    </h5>
                  </div>
                  <div className="p-4 space-y-4">
                    {/* App Type and Table Name - Same Row */}
                    <div
                      className="grid grid-cols-2 gap-4"
                      style={{
                        display: 'grid',
                        gridTemplateColumns: 'repeat(2, 1fr)',
                      }}
                    >
                      <div>
                        <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                          App Type
                        </label>
                        <div
                          className="flex flex-wrap gap-2"
                          role="group"
                          aria-label="App Type"
                        >
                          <label
                            className={`relative flex items-center px-3 py-2 text-sm border rounded-md cursor-pointer transition-colors ${
                              selectedAppType === 'all'
                                ? 'bg-green-600 hover:bg-green-700 border-green-600 text-white'
                                : 'bg-white dark:bg-gray-800 border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-700'
                            }`}
                          >
                            <input
                              type="radio"
                              name="appType"
                              value="all"
                              checked={selectedAppType === 'all'}
                              onChange={(e) =>
                                setSelectedAppType(
                                  e.target.value as
                                    | 'dax'
                                    | 'pax'
                                    | 'mex'
                                    | 'all',
                                )
                              }
                              className="sr-only absolute opacity-0 pointer-events-none"
                            />
                            All
                          </label>

                          <label
                            className={`relative flex items-center px-3 py-2 text-sm border rounded-md cursor-pointer transition-colors ${
                              selectedAppType === 'pax'
                                ? 'bg-green-600 hover:bg-green-700 border-green-600 text-white'
                                : 'bg-white dark:bg-gray-800 border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-700'
                            }`}
                          >
                            <input
                              type="radio"
                              name="appType"
                              value="pax"
                              checked={selectedAppType === 'pax'}
                              onChange={(e) =>
                                setSelectedAppType(
                                  e.target.value as
                                    | 'dax'
                                    | 'pax'
                                    | 'mex'
                                    | 'all',
                                )
                              }
                              className="sr-only absolute opacity-0 pointer-events-none"
                            />
                            PAX
                          </label>

                          <label
                            className={`relative flex items-center px-3 py-2 text-sm border rounded-md cursor-pointer transition-colors ${
                              selectedAppType === 'dax'
                                ? 'bg-green-600 hover:bg-green-700 border-green-600 text-white'
                                : 'bg-white dark:bg-gray-800 border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-700'
                            }`}
                          >
                            <input
                              type="radio"
                              name="appType"
                              value="dax"
                              checked={selectedAppType === 'dax'}
                              onChange={(e) =>
                                setSelectedAppType(
                                  e.target.value as
                                    | 'dax'
                                    | 'pax'
                                    | 'mex'
                                    | 'all',
                                )
                              }
                              className="sr-only absolute opacity-0 pointer-events-none"
                            />
                            DAX
                          </label>

                          <label
                            className={`relative flex items-center px-3 py-2 text-sm border rounded-md cursor-pointer transition-colors ${
                              selectedAppType === 'mex'
                                ? 'bg-green-600 hover:bg-green-700 border-green-600 text-white'
                                : 'bg-white dark:bg-gray-800 border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-700'
                            }`}
                          >
                            <input
                              type="radio"
                              name="appType"
                              value="mex"
                              checked={selectedAppType === 'mex'}
                              onChange={(e) =>
                                setSelectedAppType(
                                  e.target.value as
                                    | 'dax'
                                    | 'pax'
                                    | 'mex'
                                    | 'all',
                                )
                              }
                              className="sr-only absolute opacity-0 pointer-events-none"
                            />
                            MEX
                          </label>
                        </div>
                      </div>
                    </div>

                    {/* Source Table - Below App Type */}
                    <div>
                      <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                        Source Table
                      </label>
                      <select
                        value={selectedTable}
                        onChange={(e) => {
                          setSelectedTable(e.target.value);
                        }}
                        className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 transition-colors"
                      >
                        {TABLE_OPTIONS.map((option) => (
                          <option
                            key={option.value}
                            value={option.value}
                            disabled={option.disabled}
                          >
                            {option.label}
                          </option>
                        ))}
                      </select>

                      {/* Custom Table Configuration Form */}
                      {selectedTable === 'custom' && (
                        <div className="mt-4 p-4 bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded-lg">
                          <h4 className="text-sm font-semibold text-blue-900 dark:text-blue-200 mb-3">
                            Custom Table Configuration
                          </h4>
                          <p className="text-xs text-blue-700 dark:text-blue-300 mb-4">
                            Configure your custom table schema. All expressions
                            should NOT include table alias (e.g., use 'pax' not
                            'source_table.pax').
                          </p>

                          <div className="space-y-3">
                            {/* Required Fields */}
                            <div>
                              <label className="block text-xs font-medium text-gray-700 dark:text-gray-300 mb-1">
                                Table Name{' '}
                                <span className="text-red-500">*</span>
                              </label>
                              <input
                                type="text"
                                value={customTableConfig.table_name}
                                onChange={(e) =>
                                  setCustomTableConfig({
                                    ...customTableConfig,
                                    table_name: e.target.value,
                                  })
                                }
                                placeholder="e.g., my_schema.my_table"
                                className="w-full px-2 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                              />
                            </div>

                            <div>
                              <label className="block text-xs font-medium text-gray-700 dark:text-gray-300 mb-1">
                                User ID Expression{' '}
                                <span className="text-red-500">*</span>
                              </label>
                              <input
                                type="text"
                                value={customTableConfig.user_id_expr}
                                onChange={(e) =>
                                  setCustomTableConfig({
                                    ...customTableConfig,
                                    user_id_expr: e.target.value,
                                  })
                                }
                                placeholder="e.g., COALESCE(CAST(dax as varchar), CAST(pax as varchar), mex)"
                                className="w-full px-2 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 font-mono text-xs"
                              />
                              <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                                Output type: VARCHAR
                              </p>
                            </div>

                            <div>
                              <label className="block text-xs font-medium text-gray-700 dark:text-gray-300 mb-1">
                                Session ID Expression{' '}
                                <span className="text-red-500">*</span>
                              </label>
                              <input
                                type="text"
                                value={customTableConfig.session_id_expr}
                                onChange={(e) =>
                                  setCustomTableConfig({
                                    ...customTableConfig,
                                    session_id_expr: e.target.value,
                                  })
                                }
                                placeholder="e.g., sid"
                                className="w-full px-2 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 font-mono text-xs"
                              />
                              <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                                Output type: VARCHAR
                              </p>
                            </div>

                            <div>
                              <label className="block text-xs font-medium text-gray-700 dark:text-gray-300 mb-1">
                                Timestamp Expression{' '}
                                <span className="text-red-500">*</span>
                              </label>
                              <input
                                type="text"
                                value={customTableConfig.timestamp_expr}
                                onChange={(e) =>
                                  setCustomTableConfig({
                                    ...customTableConfig,
                                    timestamp_expr: e.target.value,
                                  })
                                }
                                placeholder="e.g., CAST(device_timestamp as TIMESTAMP)"
                                className="w-full px-2 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 font-mono text-xs"
                              />
                              <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                                Output type: TIMESTAMP
                              </p>
                            </div>

                            <div>
                              <label className="block text-xs font-medium text-gray-700 dark:text-gray-300 mb-1">
                                Date Partition Expression{' '}
                                <span className="text-red-500">*</span>
                              </label>
                              <input
                                type="text"
                                value={customTableConfig.date_partition_expr}
                                onChange={(e) =>
                                  setCustomTableConfig({
                                    ...customTableConfig,
                                    date_partition_expr: e.target.value,
                                  })
                                }
                                placeholder="e.g., CAST(ingestion_date as DATE)"
                                className="w-full px-2 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 font-mono text-xs"
                              />
                              <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                                Output type: DATE
                              </p>
                            </div>

                            <div>
                              <label className="block text-xs font-medium text-gray-700 dark:text-gray-300 mb-1">
                                Scope Expression{' '}
                                <span className="text-red-500">*</span>
                              </label>
                              <input
                                type="text"
                                value={customTableConfig.scope_expr}
                                onChange={(e) =>
                                  setCustomTableConfig({
                                    ...customTableConfig,
                                    scope_expr: e.target.value,
                                  })
                                }
                                placeholder="e.g., scope"
                                className="w-full px-2 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 font-mono text-xs"
                              />
                              <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                                Output type: VARCHAR (e.g., pax.track.geo)
                              </p>
                            </div>

                            <div>
                              <label className="block text-xs font-medium text-gray-700 dark:text-gray-300 mb-1">
                                State Expression{' '}
                                <span className="text-red-500">*</span>
                              </label>
                              <input
                                type="text"
                                value={customTableConfig.state_expr}
                                onChange={(e) =>
                                  setCustomTableConfig({
                                    ...customTableConfig,
                                    state_expr: e.target.value,
                                  })
                                }
                                placeholder="e.g., state"
                                className="w-full px-2 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 font-mono text-xs"
                              />
                              <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                                Output type: VARCHAR (e.g., streetsmart_home)
                              </p>
                            </div>

                            <div>
                              <label className="block text-xs font-medium text-gray-700 dark:text-gray-300 mb-1">
                                Event Expression{' '}
                                <span className="text-red-500">*</span>
                              </label>
                              <input
                                type="text"
                                value={customTableConfig.event_expr}
                                onChange={(e) =>
                                  setCustomTableConfig({
                                    ...customTableConfig,
                                    event_expr: e.target.value,
                                  })
                                }
                                placeholder="e.g., event"
                                className="w-full px-2 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 font-mono text-xs"
                              />
                              <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                                Output type: VARCHAR (e.g.,
                                pax.track.geo.map_click)
                              </p>
                            </div>

                            <div>
                              <label className="block text-xs font-medium text-gray-700 dark:text-gray-300 mb-1">
                                City ID Expression{' '}
                                <span className="text-red-500">*</span>
                              </label>
                              <input
                                type="text"
                                value={customTableConfig.city_id_expr || ''}
                                onChange={(e) =>
                                  setCustomTableConfig({
                                    ...customTableConfig,
                                    city_id_expr: e.target.value,
                                  })
                                }
                                placeholder="e.g., CAST(city as INT)"
                                className="w-full px-2 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 font-mono text-xs"
                                required
                              />
                              <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                                Output type: INT (e.g., 6) - Required for
                                country and city filters
                              </p>
                            </div>

                            {/* Optional Fields */}
                            <div className="pt-2 border-t border-blue-200 dark:border-blue-700">
                              <p className="text-xs font-medium text-blue-800 dark:text-blue-300 mb-2">
                                Optional Fields (leave empty to disable feature)
                              </p>

                              <div>
                                <label className="block text-xs font-medium text-gray-700 dark:text-gray-300 mb-1">
                                  OS Type Expression
                                </label>
                                <input
                                  type="text"
                                  value={customTableConfig.ost_expr || ''}
                                  onChange={(e) =>
                                    setCustomTableConfig({
                                      ...customTableConfig,
                                      ost_expr: e.target.value || undefined,
                                    })
                                  }
                                  placeholder="e.g., ost - Leave empty to disable OST filtering"
                                  className="w-full px-2 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 font-mono text-xs"
                                />
                                <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                                  Output type: VARCHAR (e.g., 'Android') - None
                                  disables OST filtering
                                </p>
                              </div>
                            </div>
                          </div>
                        </div>
                      )}
                    </div>

                    {/* Date Range - Same Line */}
                    <div className="grid grid-cols-2 gap-4">
                      <div>
                        <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                          Start Date
                        </label>
                        <input
                          type="date"
                          className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 transition-colors"
                          value={startDate}
                          onChange={(e) => setStartDate(e.target.value)}
                          required
                        />
                      </div>
                      <div>
                        <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                          End Date
                        </label>
                        <input
                          type="date"
                          className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 transition-colors"
                          value={endDate}
                          onChange={(e) => setEndDate(e.target.value)}
                          required
                        />
                      </div>
                    </div>

                    {/* Country, City - Same Line */}
                    <div
                      className="grid grid-cols-2 gap-4"
                      style={{
                        display: 'grid',
                        gridTemplateColumns: 'repeat(2, 1fr)',
                      }}
                    >
                      <div>
                        <MultiSelectDropdown
                          options={COUNTRY_OPTIONS.filter(
                            (opt) => opt.value !== '',
                          ).map((opt) => opt.value)}
                          selectedValues={countryCode}
                          onChange={setCountryCode}
                          placeholder="All Countries"
                          label="Country"
                        />
                        <small className="text-gray-500 dark:text-gray-400 text-sm mt-1 block">
                          {countryCode.length > 0
                            ? `${countryCode.length} countries selected`
                            : 'Select one or more countries'}
                        </small>
                      </div>
                      <div>
                        <MultiSelectDropdown
                          options={cities.map((city) => city.city_name)}
                          selectedValues={cityName}
                          onChange={setCityName}
                          placeholder="All Cities"
                          label="City Name"
                        />
                        <small className="text-gray-500 dark:text-gray-400 text-sm mt-1 block">
                          {cityName.length > 0
                            ? `${cityName.length} cities selected`
                            : cities.length > 0
                              ? `${cities.length} cities available`
                              : 'Select countries to see cities'}
                        </small>
                      </div>
                    </div>

                    {/* Operating System */}
                    <div>
                      <MultiSelectDropdown
                        options={OS_OPTIONS.filter(
                          (opt) => opt.value !== '',
                        ).map((opt) => opt.value)}
                        selectedValues={osType}
                        onChange={setOsType}
                        placeholder="All Platforms"
                        label="Operating System"
                      />
                      <small className="text-gray-500 dark:text-gray-400 text-sm mt-1 block">
                        {osType.length > 0
                          ? `${osType.length} OS platforms selected`
                          : 'Select one or more operating systems'}
                      </small>
                    </div>

                    {/* Funnel Partition Selector */}
                    <div>
                      <div className="flex items-center mb-2">
                        <label className="block text-sm font-medium text-gray-700 dark:text-gray-300">
                          Funnel Partition
                        </label>
                      </div>
                      <div className="space-y-2">
                        <select
                          value={selectedPartition}
                          onChange={(e) =>
                            setSelectedPartition(
                              e.target.value as PartitionOption,
                            )
                          }
                          className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-md text-sm bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                        >
                          <option value="country">Country</option>
                          <option value="user_os">User OST</option>
                          <option value="predicted_current_affluence_segment">
                            predicted_current_affluence_segment (from CDP)
                          </option>
                          <option value="pax_plat_lifecycle">
                            pax_plat_lifecycle (from CDP)
                          </option>
                          <option value="custom_column">
                            Custom column from table
                          </option>
                          <option value="" disabled>
                            #ask-funnelytics if you need more!
                          </option>
                        </select>
                        {selectedPartition === 'custom_column' && (
                          <input
                            type="text"
                            value={customPartitionColumn}
                            onChange={(e) =>
                              setCustomPartitionColumn(e.target.value)
                            }
                            placeholder="Enter table column name"
                            className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-md text-sm bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                          />
                        )}
                      </div>
                    </div>

                    {/* Navigation Buttons */}
                    <div className="flex justify-end pt-4 border-t border-gray-200 dark:border-gray-700">
                      <button
                        onClick={() => {
                          setStepValidation((prev) => ({
                            ...prev,
                            step1: true,
                          }));
                          setCurrentStep(2);
                        }}
                        className="px-6 py-2 bg-green-600 text-white rounded-md hover:bg-green-700 transition-colors flex items-center"
                      >
                        Next: Add Funnel Steps
                        <ArrowRightIcon className="w-4 h-4 ml-2" />
                      </button>
                    </div>
                  </div>
                </div>
              )}

              {/* Step 2: Funnel Builder */}
              {currentStep === 2 && (
                <div
                  className="bg-white dark:bg-gray-800 rounded-lg border border-gray-200 dark:border-gray-700 shadow-sm transition-colors w-full min-w-0"
                  style={{ maxWidth: '100%', overflowX: 'hidden' }}
                >
                  <div className="px-4 py-3 border-b border-gray-200 dark:border-gray-700 section-header">
                    <h5 className="font-medium flex items-center">
                      <FunnelIcon className="w-5 h-5 mr-2" />
                      2. Add Funnel Steps
                    </h5>
                  </div>
                  <div className="p-4 space-y-6">
                    {/* Configure Custom Metric Section (Collapsible) */}
                    <div className="border border-gray-200 dark:border-gray-700 rounded-lg p-4 bg-white dark:bg-gray-800">
                      <button
                        type="button"
                        onClick={() =>
                          setIsCustomMetricExpanded(!isCustomMetricExpanded)
                        }
                        className="flex items-center justify-between w-full text-left"
                      >
                        <div className="flex items-center">
                          <svg
                            className="w-5 h-5 mr-2 text-gray-600 dark:text-gray-400"
                            fill="none"
                            stroke="currentColor"
                            viewBox="0 0 24 24"
                          >
                            <path
                              strokeLinecap="round"
                              strokeLinejoin="round"
                              strokeWidth={2}
                              d="M12 6V4m0 2a2 2 0 100 4m0-4a2 2 0 110 4m-6 8a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4m6 6v10m6-2a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4"
                            />
                          </svg>
                          <h6 className="font-medium text-gray-800 dark:text-gray-200">
                            Configure Custom Metric{' '}
                            <span className="text-sm text-gray-500 dark:text-gray-400 font-normal">
                              (Optional)
                            </span>
                          </h6>
                        </div>
                        <ChevronDownIcon
                          className={`w-5 h-5 text-gray-500 dark:text-gray-400 transition-transform ${
                            isCustomMetricExpanded ? 'transform rotate-180' : ''
                          }`}
                        />
                      </button>

                      {isCustomMetricExpanded && (
                        <div className="mt-4 space-y-4">
                          <div>
                            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                              SQL Expression{' '}
                              <span className="text-red-500">*</span>
                            </label>
                            <input
                              type="text"
                              value={customMetricExpression}
                              onChange={(e) => {
                                setCustomMetricExpression(e.target.value);
                                // Auto-set metric to custom when user starts typing
                                if (
                                  e.target.value &&
                                  selectedMetric !== 'custom'
                                ) {
                                  setSelectedMetric('custom');
                                }
                              }}
                              placeholder="e.g., element_at(data,'ORDER_ID')"
                              className="w-full px-3 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 font-mono"
                            />
                            <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                              Extract custom field for conversion tracking
                            </p>
                          </div>
                          <div>
                            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                              Display Label{' '}
                              <span className="text-red-500">*</span>
                            </label>
                            <input
                              type="text"
                              value={customMetricLabel}
                              onChange={(e) => {
                                setCustomMetricLabel(e.target.value);
                                // Auto-set metric to custom when user starts typing
                                if (
                                  e.target.value &&
                                  selectedMetric !== 'custom'
                                ) {
                                  setSelectedMetric('custom');
                                }
                              }}
                              placeholder="e.g., Orders"
                              className="w-full px-3 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                            />
                            <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                              Human-readable name for charts and reports
                            </p>
                          </div>
                        </div>
                      )}
                    </div>

                    {/* Add Funnel Step Button - Shows when form is hidden */}
                    {!showAddStepForm && !editingStepId && (
                      <div className="flex justify-center py-8">
                        <button
                          onClick={() => setShowAddStepForm(true)}
                          className="px-6 py-4 bg-green-600 text-white rounded-lg hover:bg-green-700 transition-all duration-200 ease-in-out flex items-center text-lg font-semibold shadow-lg hover:shadow-xl transform hover:scale-105"
                        >
                          <PlusIcon className="w-6 h-6 mr-2" />
                          Add Funnel Step {funnelSteps.length + 1}
                        </button>
                      </div>
                    )}

                    {/* Add Funnel Step Form */}
                    {(showAddStepForm || editingStepId) && (
                      <div
                        id="funnelForm"
                        className="border-2 border-green-300 dark:border-green-600 rounded-lg p-6 shadow-sm"
                        style={{ backgroundColor: '#f0fdf4' }}
                      >
                        <div className="mb-4">
                          <div className="flex items-center justify-between mb-2">
                            <h6 className="font-medium text-gray-800 dark:text-gray-200 flex items-center">
                              <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-green-600 text-white text-xs font-bold mr-2">
                                {editingStepId ? '✎' : funnelSteps.length + 1}
                              </span>
                              {editingStepId
                                ? 'Edit Funnel Step'
                                : `Adding Funnel Step ${funnelSteps.length + 1}`}
                            </h6>
                          </div>
                          <a
                            href="https://scribe.example.com/login?redirectTo=/live-debugger"
                            target="_blank"
                            rel="noopener noreferrer"
                            className="flex items-center text-xs text-blue-600 dark:text-blue-400 hover:text-blue-800 dark:hover:text-blue-300 transition-colors"
                            title="Open Scribe Live Debugger to find events and states"
                          >
                            <InformationCircleIcon className="w-3.5 h-3.5 mr-1" />
                            Need help finding events? Open Scribe Live Debugger
                            <ArrowTopRightOnSquareIcon className="w-3 h-3 ml-1" />
                          </a>
                        </div>

                        {/* Progress Bar */}
                        {!editingStepId && (
                          <div className="mb-6 px-4 py-4 bg-gradient-to-r from-blue-50 to-indigo-50 dark:from-gray-800 dark:to-gray-700 rounded-lg border border-blue-200 dark:border-gray-600">
                            <div className="flex items-center justify-between mb-3">
                              {/* Step 1: Add Source Events */}
                              <div className="flex-1 flex items-center">
                                <div
                                  className={`flex items-center justify-center w-8 h-8 rounded-full font-semibold text-sm transition-all ${
                                    sourceEventsList.length > 0
                                      ? 'bg-green-500 text-white'
                                      : 'bg-gray-300 dark:bg-gray-600 text-gray-600 dark:text-gray-300'
                                  }`}
                                >
                                  {sourceEventsList.length > 0 ? '✓' : '1'}
                                </div>
                                <div className="ml-2 flex-1">
                                  <div
                                    className={`text-xs font-medium ${
                                      sourceEventsList.length > 0
                                        ? 'text-green-700 dark:text-green-400'
                                        : 'text-gray-600 dark:text-gray-400'
                                    }`}
                                  >
                                    Add Source Events
                                  </div>
                                  <div className="text-xs text-gray-500 dark:text-gray-500">
                                    {sourceEventsList.length > 0
                                      ? `${sourceEventsList.length} event${sourceEventsList.length > 1 ? 's' : ''} added`
                                      : 'Select state & event'}
                                  </div>
                                </div>
                              </div>

                              {/* Connector Line */}
                              <div
                                className={`h-0.5 w-8 mx-2 transition-all ${
                                  sourceEventsList.length > 0
                                    ? 'bg-green-500'
                                    : 'bg-gray-300 dark:bg-gray-600'
                                }`}
                              ></div>

                              {/* Step 2: Add Target Events */}
                              <div className="flex-1 flex items-center">
                                <div
                                  className={`flex items-center justify-center w-8 h-8 rounded-full font-semibold text-sm transition-all ${
                                    targetEventsList.length > 0
                                      ? 'bg-green-500 text-white'
                                      : 'bg-gray-300 dark:bg-gray-600 text-gray-600 dark:text-gray-300'
                                  }`}
                                >
                                  {targetEventsList.length > 0 ? '✓' : '2'}
                                </div>
                                <div className="ml-2 flex-1">
                                  <div
                                    className={`text-xs font-medium ${
                                      targetEventsList.length > 0
                                        ? 'text-green-700 dark:text-green-400'
                                        : 'text-gray-600 dark:text-gray-400'
                                    }`}
                                  >
                                    Add Target Events
                                  </div>
                                  <div className="text-xs text-gray-500 dark:text-gray-500">
                                    {targetEventsList.length > 0
                                      ? `${targetEventsList.length} event${targetEventsList.length > 1 ? 's' : ''} added`
                                      : 'Select state & event'}
                                  </div>
                                </div>
                              </div>

                              {/* Connector Line */}
                              <div
                                className={`h-0.5 w-8 mx-2 transition-all ${
                                  targetEventsList.length > 0
                                    ? 'bg-green-500'
                                    : 'bg-gray-300 dark:bg-gray-600'
                                }`}
                              ></div>

                              {/* Step 3: Create Funnel Step */}
                              <div className="flex-1 flex items-center">
                                <div
                                  className={`flex items-center justify-center w-8 h-8 rounded-full font-semibold text-sm transition-all ${
                                    sourceEventsList.length > 0 &&
                                    targetEventsList.length > 0
                                      ? 'bg-blue-500 text-white animate-pulse'
                                      : 'bg-gray-300 dark:bg-gray-600 text-gray-600 dark:text-gray-300'
                                  }`}
                                >
                                  3
                                </div>
                                <div className="ml-2 flex-1">
                                  <div
                                    className={`text-xs font-medium ${
                                      sourceEventsList.length > 0 &&
                                      targetEventsList.length > 0
                                        ? 'text-blue-700 dark:text-blue-400'
                                        : 'text-gray-600 dark:text-gray-400'
                                    }`}
                                  >
                                    Ready to Create
                                  </div>
                                  <div className="text-xs text-gray-500 dark:text-gray-500">
                                    {sourceEventsList.length > 0 &&
                                    targetEventsList.length > 0
                                      ? 'Ready to add!'
                                      : 'Complete steps 1 & 2'}
                                  </div>
                                </div>
                              </div>
                            </div>

                            {/* Progress Bar */}
                            <div className="w-full bg-gray-200 dark:bg-gray-600 rounded-full h-2 overflow-hidden">
                              <div
                                className="bg-gradient-to-r from-green-500 to-blue-500 h-2 rounded-full transition-all duration-500 ease-out"
                                style={{
                                  width: `${
                                    sourceEventsList.length > 0 &&
                                    targetEventsList.length > 0
                                      ? '100%'
                                      : sourceEventsList.length > 0 ||
                                          targetEventsList.length > 0
                                        ? '50%'
                                        : '0%'
                                  }`,
                                }}
                              ></div>
                            </div>
                          </div>
                        )}

                        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
                          {/* Source Column */}
                          <div>
                            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                              Source
                            </label>
                            <div className="space-y-2">
                              <div>
                                <label className="block text-xs text-gray-600 dark:text-gray-400 mb-1">
                                  Source State
                                </label>
                                <StateSelect
                                  id="sourceState"
                                  value={selectedSourceState}
                                  onChange={setSelectedSourceState}
                                  onStateKeyChange={setSelectedSourceStateKey}
                                  placeholder="Search for source state..."
                                  appType={
                                    selectedAppType === 'all'
                                      ? 'pax'
                                      : selectedAppType
                                  }
                                />
                              </div>
                              <div>
                                <label className="block text-xs text-gray-600 dark:text-gray-400 mb-1">
                                  Source Event
                                </label>
                                <DynamicEventSearchSelect
                                  id="sourceEvent"
                                  value={formSourceEvent}
                                  onChange={setFormSourceEvent}
                                  placeholder="Search for source event..."
                                  appType={
                                    selectedAppType === 'all'
                                      ? undefined
                                      : selectedAppType
                                  }
                                  state={selectedSourceState}
                                  onEventSelect={(event) => {
                                    setFormSourceEventData(event);
                                  }}
                                />
                              </div>

                              {/* Source WHERE Toggle Button */}
                              <div className="mt-3">
                                <button
                                  type="button"
                                  onClick={() =>
                                    setShowSourceWhereConditions(
                                      !showSourceWhereConditions,
                                    )
                                  }
                                  className="flex items-center gap-2 text-xs text-gray-700 dark:text-gray-300 hover:text-green-600 dark:hover:text-green-400 transition-colors"
                                >
                                  <svg
                                    className={`w-3 h-3 transition-transform ${showSourceWhereConditions ? 'rotate-90' : ''}`}
                                    fill="none"
                                    stroke="currentColor"
                                    viewBox="0 0 24 24"
                                  >
                                    <path
                                      strokeLinecap="round"
                                      strokeLinejoin="round"
                                      strokeWidth={2}
                                      d="M9 5l7 7-7 7"
                                    />
                                  </svg>
                                  <span className="font-mono text-green-600 dark:text-green-400">
                                    &lt;/&gt;
                                  </span>
                                  <span>
                                    Custom{' '}
                                    <span className="font-bold">WHERE</span>
                                  </span>
                                  {sourceWhereConditions.some((c) =>
                                    c.trim(),
                                  ) &&
                                    !showSourceWhereConditions && (
                                      <span className="text-xs text-green-600 dark:text-green-400 font-medium">
                                        (Active)
                                      </span>
                                    )}
                                </button>
                              </div>

                              {/* Source WHERE Conditions */}
                              {showSourceWhereConditions && (
                                <div className="mt-2 p-3 bg-gray-50 dark:bg-gray-800/50 border border-gray-200 dark:border-gray-600 rounded-lg">
                                  <div className="space-y-2">
                                    {sourceWhereConditions.map(
                                      (condition, index) => (
                                        <div key={index}>
                                          <div className="flex gap-2">
                                            <input
                                              type="text"
                                              value={condition}
                                              onChange={(e) => {
                                                const newConditions = [
                                                  ...sourceWhereConditions,
                                                ];
                                                newConditions[index] =
                                                  e.target.value;
                                                setSourceWhereConditions(
                                                  newConditions,
                                                );
                                              }}
                                              placeholder="e.g., element_at(data, 'NAV_TYPE') IN ('2W','4W')"
                                              className="flex-1 px-3 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-500 dark:placeholder-gray-400"
                                            />
                                            {sourceWhereConditions.length >
                                              1 && (
                                              <button
                                                type="button"
                                                onClick={() => {
                                                  const newConditions =
                                                    sourceWhereConditions.filter(
                                                      (_, i) => i !== index,
                                                    );
                                                  const newOperators =
                                                    sourceWhereOperators.filter(
                                                      (_, i) => i !== index,
                                                    );
                                                  setSourceWhereConditions(
                                                    newConditions,
                                                  );
                                                  setSourceWhereOperators(
                                                    newOperators,
                                                  );
                                                }}
                                                className="px-2 py-2 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20 rounded-md transition-colors"
                                                title="Remove condition"
                                              >
                                                <svg
                                                  className="w-5 h-5"
                                                  fill="none"
                                                  stroke="currentColor"
                                                  viewBox="0 0 24 24"
                                                >
                                                  <path
                                                    strokeLinecap="round"
                                                    strokeLinejoin="round"
                                                    strokeWidth={2}
                                                    d="M6 18L18 6M6 6l12 12"
                                                  />
                                                </svg>
                                              </button>
                                            )}
                                            {index ===
                                              sourceWhereConditions.length -
                                                1 &&
                                              sourceWhereConditions.length <
                                                5 && (
                                                <button
                                                  type="button"
                                                  onClick={() => {
                                                    setSourceWhereConditions([
                                                      ...sourceWhereConditions,
                                                      '',
                                                    ]);
                                                    setSourceWhereOperators([
                                                      ...sourceWhereOperators,
                                                      'AND',
                                                    ]);
                                                  }}
                                                  className="px-2 py-2 text-green-600 dark:text-green-400 hover:bg-green-50 dark:hover:bg-green-900/20 rounded-md transition-colors"
                                                  title="Add condition"
                                                >
                                                  <svg
                                                    className="w-5 h-5"
                                                    fill="none"
                                                    stroke="currentColor"
                                                    viewBox="0 0 24 24"
                                                  >
                                                    <path
                                                      strokeLinecap="round"
                                                      strokeLinejoin="round"
                                                      strokeWidth={2}
                                                      d="M12 4v16m8-8H4"
                                                    />
                                                  </svg>
                                                </button>
                                              )}
                                          </div>
                                          {index <
                                            sourceWhereConditions.length -
                                              1 && (
                                            <div className="flex items-center my-1">
                                              <select
                                                value={
                                                  sourceWhereOperators[index] ||
                                                  'AND'
                                                }
                                                onChange={(e) => {
                                                  const newOperators = [
                                                    ...sourceWhereOperators,
                                                  ];
                                                  newOperators[index] =
                                                    e.target.value;
                                                  setSourceWhereOperators(
                                                    newOperators,
                                                  );
                                                }}
                                                className="px-3 py-2 text-sm font-semibold border border-gray-300 dark:border-gray-600 rounded-md bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-green-500"
                                              >
                                                <option value="AND">AND</option>
                                                <option value="OR">OR</option>
                                              </select>
                                            </div>
                                          )}
                                        </div>
                                      ),
                                    )}
                                  </div>
                                </div>
                              )}

                              {/* Add Source Event Button */}
                              <div className="mt-3">
                                <button
                                  type="button"
                                  onClick={addSourceEventToList}
                                  disabled={!formSourceEventData}
                                  className={`w-full px-4 py-2.5 text-sm font-medium rounded-md transition-colors flex items-center justify-center gap-2 ${
                                    formSourceEventData
                                      ? 'bg-green-600 text-white hover:bg-green-700 cursor-pointer'
                                      : 'bg-gray-100 dark:bg-gray-700 text-gray-400 dark:text-gray-500 border border-gray-300 dark:border-gray-600 cursor-not-allowed'
                                  }`}
                                  title="Add this source event configuration (State + Event + WHERE) to the list"
                                >
                                  <svg
                                    className="w-5 h-5"
                                    fill="none"
                                    stroke="currentColor"
                                    viewBox="0 0 24 24"
                                  >
                                    <path
                                      strokeLinecap="round"
                                      strokeLinejoin="round"
                                      strokeWidth={2}
                                      d="M12 4v16m8-8H4"
                                    />
                                  </svg>
                                  <span>Add Source Event</span>
                                </button>
                              </div>

                              {/* Display added source events */}
                              {sourceEventsList.length > 0 && (
                                <div className="mt-3 p-3 bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded-md">
                                  <div className="text-xs font-semibold text-blue-700 dark:text-blue-300 mb-1">
                                    Added Source Events (OR logic):
                                  </div>
                                  <div className="text-xs text-gray-400 dark:text-gray-500 mb-2 italic">
                                    Double-click an event to edit it
                                  </div>
                                  <div className="space-y-2">
                                    {sourceEventsList.map((event, index) => (
                                      <div
                                        key={index}
                                        className="bg-white dark:bg-gray-800 px-3 py-2 rounded border border-blue-200 dark:border-blue-700 cursor-pointer hover:border-blue-400 dark:hover:border-blue-500 transition-colors"
                                        onDoubleClick={() =>
                                          editSourceEventInList(index)
                                        }
                                        title="Double-click to edit this event"
                                      >
                                        <div className="flex items-start justify-between mb-1">
                                          <div className="flex-1">
                                            {index > 0 && (
                                              <div className="text-xs text-blue-600 dark:text-blue-400 font-bold mb-1">
                                                OR
                                              </div>
                                            )}
                                            <div className="text-xs space-y-1">
                                              <div>
                                                <span className="font-semibold text-gray-600 dark:text-gray-400">
                                                  State:{' '}
                                                </span>
                                                <span className="text-gray-700 dark:text-gray-300">
                                                  {event.stateName}
                                                </span>
                                              </div>
                                              <div>
                                                <span className="font-semibold text-gray-600 dark:text-gray-400">
                                                  Event:{' '}
                                                </span>
                                                <span className="text-gray-700 dark:text-gray-300 font-mono text-xs">
                                                  {event.eventName}
                                                </span>
                                              </div>
                                            </div>
                                            {event.eventWhere && (
                                              <div className="mt-2 text-xs">
                                                <span className="font-mono text-green-600 dark:text-green-400 font-semibold">
                                                  WHERE:{' '}
                                                </span>
                                                <span className="font-mono text-gray-600 dark:text-gray-400 bg-gray-100 dark:bg-gray-700 px-2 py-0.5 rounded">
                                                  {event.eventWhere}
                                                </span>
                                              </div>
                                            )}
                                          </div>
                                          <button
                                            type="button"
                                            onClick={() =>
                                              removeSourceEventFromList(index)
                                            }
                                            className="ml-2 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20 rounded p-1 transition-colors"
                                            title="Remove this source event"
                                          >
                                            <svg
                                              className="w-4 h-4"
                                              fill="none"
                                              stroke="currentColor"
                                              viewBox="0 0 24 24"
                                            >
                                              <path
                                                strokeLinecap="round"
                                                strokeLinejoin="round"
                                                strokeWidth={2}
                                                d="M6 18L18 6M6 6l12 12"
                                              />
                                            </svg>
                                          </button>
                                        </div>
                                      </div>
                                    ))}
                                  </div>
                                </div>
                              )}
                            </div>
                          </div>

                          {/* Target Column */}
                          <div>
                            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                              Target
                            </label>
                            <div className="space-y-2">
                              <div>
                                <label className="block text-xs text-gray-600 dark:text-gray-400 mb-1">
                                  Target State
                                </label>
                                <StateSelect
                                  id="targetState"
                                  value={selectedTargetState}
                                  onChange={(value) => {
                                    setSelectedTargetState(value);
                                    setTargetStateManuallySelected(true);
                                  }}
                                  onStateKeyChange={(key) => {
                                    setSelectedTargetStateKey(key);
                                    setTargetStateManuallySelected(true);
                                  }}
                                  placeholder="Search for target state..."
                                  appType={
                                    selectedAppType === 'all'
                                      ? 'pax'
                                      : selectedAppType
                                  }
                                />
                              </div>
                              <div>
                                <label className="block text-xs text-gray-600 dark:text-gray-400 mb-1">
                                  Target Event
                                </label>
                                <DynamicEventSearchSelect
                                  id="targetEvent"
                                  value={formTargetEvent}
                                  onChange={setFormTargetEvent}
                                  placeholder="Search for target event..."
                                  appType={
                                    selectedAppType === 'all'
                                      ? undefined
                                      : selectedAppType
                                  }
                                  state={selectedTargetState}
                                  onEventSelect={(event) => {
                                    setFormTargetEventData(event);
                                  }}
                                />
                              </div>

                              {/* Target WHERE Toggle Button */}
                              <div className="mt-3">
                                <button
                                  type="button"
                                  onClick={() =>
                                    setShowTargetWhereConditions(
                                      !showTargetWhereConditions,
                                    )
                                  }
                                  className="flex items-center gap-2 text-xs text-gray-700 dark:text-gray-300 hover:text-green-600 dark:hover:text-green-400 transition-colors"
                                >
                                  <svg
                                    className={`w-3 h-3 transition-transform ${showTargetWhereConditions ? 'rotate-90' : ''}`}
                                    fill="none"
                                    stroke="currentColor"
                                    viewBox="0 0 24 24"
                                  >
                                    <path
                                      strokeLinecap="round"
                                      strokeLinejoin="round"
                                      strokeWidth={2}
                                      d="M9 5l7 7-7 7"
                                    />
                                  </svg>
                                  <span className="font-mono text-green-600 dark:text-green-400">
                                    &lt;/&gt;
                                  </span>
                                  <span>
                                    Custom{' '}
                                    <span className="font-bold">WHERE</span>
                                  </span>
                                  {targetWhereConditions.some((c) =>
                                    c.trim(),
                                  ) &&
                                    !showTargetWhereConditions && (
                                      <span className="text-xs text-green-600 dark:text-green-400 font-medium">
                                        (Active)
                                      </span>
                                    )}
                                </button>
                              </div>

                              {/* Target WHERE Conditions */}
                              {showTargetWhereConditions && (
                                <div className="mt-2 p-3 bg-gray-50 dark:bg-gray-800/50 border border-gray-200 dark:border-gray-600 rounded-lg">
                                  <div className="space-y-2">
                                    {targetWhereConditions.map(
                                      (condition, index) => (
                                        <div key={index}>
                                          <div className="flex gap-2">
                                            <input
                                              type="text"
                                              value={condition}
                                              onChange={(e) => {
                                                const newConditions = [
                                                  ...targetWhereConditions,
                                                ];
                                                newConditions[index] =
                                                  e.target.value;
                                                setTargetWhereConditions(
                                                  newConditions,
                                                );
                                              }}
                                              placeholder="e.g., element_at(data, 'NAV_TYPE') IN ('2W','4W')"
                                              className="flex-1 px-3 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-500 dark:placeholder-gray-400"
                                            />
                                            {targetWhereConditions.length >
                                              1 && (
                                              <button
                                                type="button"
                                                onClick={() => {
                                                  const newConditions =
                                                    targetWhereConditions.filter(
                                                      (_, i) => i !== index,
                                                    );
                                                  const newOperators =
                                                    targetWhereOperators.filter(
                                                      (_, i) => i !== index,
                                                    );
                                                  setTargetWhereConditions(
                                                    newConditions,
                                                  );
                                                  setTargetWhereOperators(
                                                    newOperators,
                                                  );
                                                }}
                                                className="px-2 py-2 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20 rounded-md transition-colors"
                                                title="Remove condition"
                                              >
                                                <svg
                                                  className="w-5 h-5"
                                                  fill="none"
                                                  stroke="currentColor"
                                                  viewBox="0 0 24 24"
                                                >
                                                  <path
                                                    strokeLinecap="round"
                                                    strokeLinejoin="round"
                                                    strokeWidth={2}
                                                    d="M6 18L18 6M6 6l12 12"
                                                  />
                                                </svg>
                                              </button>
                                            )}
                                            {index ===
                                              targetWhereConditions.length -
                                                1 &&
                                              targetWhereConditions.length <
                                                5 && (
                                                <button
                                                  type="button"
                                                  onClick={() => {
                                                    setTargetWhereConditions([
                                                      ...targetWhereConditions,
                                                      '',
                                                    ]);
                                                    setTargetWhereOperators([
                                                      ...targetWhereOperators,
                                                      'AND',
                                                    ]);
                                                  }}
                                                  className="px-2 py-2 text-green-600 dark:text-green-400 hover:bg-green-50 dark:hover:bg-green-900/20 rounded-md transition-colors"
                                                  title="Add condition"
                                                >
                                                  <svg
                                                    className="w-5 h-5"
                                                    fill="none"
                                                    stroke="currentColor"
                                                    viewBox="0 0 24 24"
                                                  >
                                                    <path
                                                      strokeLinecap="round"
                                                      strokeLinejoin="round"
                                                      strokeWidth={2}
                                                      d="M12 4v16m8-8H4"
                                                    />
                                                  </svg>
                                                </button>
                                              )}
                                          </div>
                                          {index <
                                            targetWhereConditions.length -
                                              1 && (
                                            <div className="flex items-center my-1">
                                              <select
                                                value={
                                                  targetWhereOperators[index] ||
                                                  'AND'
                                                }
                                                onChange={(e) => {
                                                  const newOperators = [
                                                    ...targetWhereOperators,
                                                  ];
                                                  newOperators[index] =
                                                    e.target.value;
                                                  setTargetWhereOperators(
                                                    newOperators,
                                                  );
                                                }}
                                                className="px-3 py-2 text-sm font-semibold border border-gray-300 dark:border-gray-600 rounded-md bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-green-500"
                                              >
                                                <option value="AND">AND</option>
                                                <option value="OR">OR</option>
                                              </select>
                                            </div>
                                          )}
                                        </div>
                                      ),
                                    )}
                                  </div>
                                </div>
                              )}

                              {/* Add Target Event Button */}
                              <div className="mt-3">
                                <button
                                  type="button"
                                  onClick={addTargetEventToList}
                                  disabled={!formTargetEventData}
                                  className={`w-full px-4 py-2.5 text-sm font-medium rounded-md transition-colors flex items-center justify-center gap-2 ${
                                    formTargetEventData
                                      ? 'bg-green-600 text-white hover:bg-green-700 cursor-pointer'
                                      : 'bg-gray-100 dark:bg-gray-700 text-gray-400 dark:text-gray-500 border border-gray-300 dark:border-gray-600 cursor-not-allowed'
                                  }`}
                                  title="Add this target event configuration (State + Event + WHERE) to the list"
                                >
                                  <svg
                                    className="w-5 h-5"
                                    fill="none"
                                    stroke="currentColor"
                                    viewBox="0 0 24 24"
                                  >
                                    <path
                                      strokeLinecap="round"
                                      strokeLinejoin="round"
                                      strokeWidth={2}
                                      d="M12 4v16m8-8H4"
                                    />
                                  </svg>
                                  <span>Add Target Event</span>
                                </button>
                              </div>

                              {/* Display added target events */}
                              {targetEventsList.length > 0 && (
                                <div className="mt-3 p-3 bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded-md">
                                  <div className="text-xs font-semibold text-blue-700 dark:text-blue-300 mb-1">
                                    Added Target Events (OR logic):
                                  </div>
                                  <div className="text-xs text-gray-400 dark:text-gray-500 mb-2 italic">
                                    Double-click an event to edit it
                                  </div>
                                  <div className="space-y-2">
                                    {targetEventsList.map((event, index) => (
                                      <div
                                        key={index}
                                        className="bg-white dark:bg-gray-800 px-3 py-2 rounded border border-blue-200 dark:border-blue-700 cursor-pointer hover:border-blue-400 dark:hover:border-blue-500 transition-colors"
                                        onDoubleClick={() =>
                                          editTargetEventInList(index)
                                        }
                                        title="Double-click to edit this event"
                                      >
                                        <div className="flex items-start justify-between mb-1">
                                          <div className="flex-1">
                                            {index > 0 && (
                                              <div className="text-xs text-blue-600 dark:text-blue-400 font-bold mb-1">
                                                OR
                                              </div>
                                            )}
                                            <div className="text-xs space-y-1">
                                              <div>
                                                <span className="font-semibold text-gray-600 dark:text-gray-400">
                                                  State:{' '}
                                                </span>
                                                <span className="text-gray-700 dark:text-gray-300">
                                                  {event.stateName}
                                                </span>
                                              </div>
                                              <div>
                                                <span className="font-semibold text-gray-600 dark:text-gray-400">
                                                  Event:{' '}
                                                </span>
                                                <span className="text-gray-700 dark:text-gray-300 font-mono text-xs">
                                                  {event.eventName}
                                                </span>
                                              </div>
                                            </div>
                                            {event.eventWhere && (
                                              <div className="mt-2 text-xs">
                                                <span className="font-mono text-green-600 dark:text-green-400 font-semibold">
                                                  WHERE:{' '}
                                                </span>
                                                <span className="font-mono text-gray-600 dark:text-gray-400 bg-gray-100 dark:bg-gray-700 px-2 py-0.5 rounded">
                                                  {event.eventWhere}
                                                </span>
                                              </div>
                                            )}
                                          </div>
                                          <button
                                            type="button"
                                            onClick={() =>
                                              removeTargetEventFromList(index)
                                            }
                                            className="ml-2 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20 rounded p-1 transition-colors"
                                            title="Remove this target event"
                                          >
                                            <svg
                                              className="w-4 h-4"
                                              fill="none"
                                              stroke="currentColor"
                                              viewBox="0 0 24 24"
                                            >
                                              <path
                                                strokeLinecap="round"
                                                strokeLinejoin="round"
                                                strokeWidth={2}
                                                d="M6 18L18 6M6 6l12 12"
                                              />
                                            </svg>
                                          </button>
                                        </div>
                                      </div>
                                    ))}
                                  </div>
                                </div>
                              )}
                            </div>
                          </div>
                        </div>

                        {/* State Images */}
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-6">
                          {/* Source State Image */}
                          <div>
                            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                              Source State Image
                            </label>
                            {selectedSourceState ? (
                              filteredSourceImages.length > 0 ? (
                                <div className="border border-gray-300 dark:border-gray-600 rounded-lg">
                                  {/* Image Display */}
                                  <div className="relative bg-gray-50 dark:bg-gray-800 min-h-48 w-full flex items-center justify-center overflow-hidden">
                                    <img
                                      src={
                                        filteredSourceImages[sourceImageIndex]
                                          ?.imageURL
                                      }
                                      alt={`Source state: ${selectedSourceState} (${sourceImageIndex + 1}/${filteredSourceImages.length})`}
                                      className="w-full h-auto max-h-96 object-contain rounded cursor-pointer hover:opacity-90 transition-opacity"
                                      onClick={() =>
                                        openImageModal(
                                          filteredSourceImages[sourceImageIndex]
                                            ?.imageURL,
                                          `Source state: ${selectedSourceState} (${sourceImageIndex + 1}/${filteredSourceImages.length})`,
                                          filteredSourceImages,
                                          sourceImageIndex,
                                          formSourceEventData?.eventName || '',
                                          false,
                                        )
                                      }
                                      onError={(e) => {
                                        console.error(
                                          'Failed to load source state image:',
                                          filteredSourceImages[sourceImageIndex]
                                            ?.imageURL,
                                        );
                                        // Don't hide the image, show error message instead
                                        const container =
                                          e.currentTarget.parentElement;
                                        if (container) {
                                          const errorDiv =
                                            document.createElement('div');
                                          errorDiv.className =
                                            'text-red-500 text-sm p-4';
                                          errorDiv.textContent =
                                            'Failed to load image from Scribe';
                                          container.appendChild(errorDiv);
                                        }
                                      }}
                                      onLoad={(e) => {
                                        const imgElement = e.currentTarget;
                                        const container =
                                          imgElement.parentElement;
                                        const sourceEventName =
                                          formSourceEventData?.eventName ||
                                          formSourceEvent;
                                        console.log('SOURCE IMAGE DEBUG:', {
                                          formSourceEventData:
                                            formSourceEventData?.eventName,
                                          formSourceEvent,
                                          sourceEventName,
                                          hasContainer: !!container,
                                          hasImage:
                                            !!filteredSourceImages[
                                              sourceImageIndex
                                            ],
                                        });

                                        // Check if we need to add CSS overlay fallback
                                        const addCSSOverlay = () => {
                                          if (
                                            container &&
                                            sourceEventName &&
                                            filteredSourceImages[
                                              sourceImageIndex
                                            ]
                                          ) {
                                            console.log(
                                              'SOURCE IMAGE: Adding CSS overlay bounding boxes as fallback for event:',
                                              sourceEventName,
                                            );

                                            // Remove existing bounding boxes
                                            container
                                              .querySelectorAll('.bounding-box')
                                              .forEach((box) => box.remove());

                                            // Add CSS overlay bounding boxes as fallback
                                            const boundingBoxes =
                                              getBoundingBoxesForEvent(
                                                filteredSourceImages[
                                                  sourceImageIndex
                                                ],
                                                sourceEventName,
                                              );

                                            boundingBoxes.forEach(
                                              (box: any, index: number) => {
                                                const boxElement =
                                                  document.createElement('div');
                                                boxElement.className =
                                                  'bounding-box absolute border-4 border-red-500 bg-red-500 bg-opacity-30 pointer-events-none z-10';
                                                boxElement.setAttribute(
                                                  'data-source',
                                                  'main-source-image',
                                                );

                                                // Wait a bit for image to be fully rendered
                                                setTimeout(() => {
                                                  // Get actual rendered image dimensions and position within container
                                                  const containerRect =
                                                    container.getBoundingClientRect();
                                                  const imgRect =
                                                    imgElement.getBoundingClientRect();

                                                  // Calculate the actual displayed image dimensions (accounting for object-contain)
                                                  const imageNaturalWidth =
                                                    imgElement.naturalWidth ||
                                                    box.imageWidth;
                                                  const imageNaturalHeight =
                                                    imgElement.naturalHeight ||
                                                    box.imageHeight;

                                                  // Calculate the scale that object-contain applies
                                                  const containerAspect =
                                                    imgElement.clientWidth /
                                                    imgElement.clientHeight;
                                                  const imageAspect =
                                                    imageNaturalWidth /
                                                    imageNaturalHeight;

                                                  let displayedImageWidth;
                                                  let displayedImageHeight;
                                                  let offsetX = 0;
                                                  let offsetY = 0;

                                                  if (
                                                    containerAspect >
                                                    imageAspect
                                                  ) {
                                                    // Container is wider - image is constrained by height
                                                    displayedImageHeight =
                                                      imgElement.clientHeight;
                                                    displayedImageWidth =
                                                      displayedImageHeight *
                                                      imageAspect;
                                                    offsetX =
                                                      (imgElement.clientWidth -
                                                        displayedImageWidth) /
                                                      2;
                                                  } else {
                                                    // Container is taller - image is constrained by width
                                                    displayedImageWidth =
                                                      imgElement.clientWidth;
                                                    displayedImageHeight =
                                                      displayedImageWidth /
                                                      imageAspect;
                                                    offsetY =
                                                      (imgElement.clientHeight -
                                                        displayedImageHeight) /
                                                      2;
                                                  }

                                                  console.log(
                                                    'SOURCE CSS Overlay Debug:',
                                                    {
                                                      boxCoords: {
                                                        x: box.x,
                                                        y: box.y,
                                                        width: box.width,
                                                        height: box.height,
                                                      },
                                                      annotationSize: {
                                                        width: box.imageWidth,
                                                        height: box.imageHeight,
                                                      },
                                                      naturalSize: {
                                                        width:
                                                          imageNaturalWidth,
                                                        height:
                                                          imageNaturalHeight,
                                                      },
                                                      containerSize: {
                                                        width:
                                                          imgElement.clientWidth,
                                                        height:
                                                          imgElement.clientHeight,
                                                      },
                                                      displayedImageSize: {
                                                        width:
                                                          displayedImageWidth,
                                                        height:
                                                          displayedImageHeight,
                                                      },
                                                      offset: {
                                                        x: offsetX,
                                                        y: offsetY,
                                                      },
                                                    },
                                                  );

                                                  // Scale from annotation coordinates to natural image size
                                                  const naturalScaleX =
                                                    imageNaturalWidth /
                                                    (box.imageWidth ||
                                                      imageNaturalWidth);
                                                  const naturalScaleY =
                                                    imageNaturalHeight /
                                                    (box.imageHeight ||
                                                      imageNaturalHeight);

                                                  // Scale from natural size to displayed size
                                                  const displayScaleX =
                                                    displayedImageWidth /
                                                    imageNaturalWidth;
                                                  const displayScaleY =
                                                    displayedImageHeight /
                                                    imageNaturalHeight;

                                                  // Calculate final position with offset for object-contain centering
                                                  const left =
                                                    offsetX +
                                                    box.x *
                                                      naturalScaleX *
                                                      displayScaleX;
                                                  const top =
                                                    offsetY +
                                                    box.y *
                                                      naturalScaleY *
                                                      displayScaleY;
                                                  const width =
                                                    box.width *
                                                    naturalScaleX *
                                                    displayScaleX;
                                                  const height =
                                                    box.height *
                                                    naturalScaleY *
                                                    displayScaleY;

                                                  boxElement.style.left = `${left}px`;
                                                  boxElement.style.top = `${top}px`;
                                                  boxElement.style.width = `${width}px`;
                                                  boxElement.style.height = `${height}px`;

                                                  container.appendChild(
                                                    boxElement,
                                                  );

                                                  console.log(
                                                    `Added CSS bounding box at (${left}, ${top}) with size ${width}x${height}, scales: natural(${naturalScaleX}, ${naturalScaleY}), display(${displayScaleX}, ${displayScaleY}), offset(${offsetX}, ${offsetY})`,
                                                  );
                                                }, 150);
                                              },
                                            );
                                          }
                                        };

                                        // Always use CSS overlay for bounding boxes (no canvas drawing)
                                        if (
                                          sourceEventName &&
                                          sourceEventName.trim() !== ''
                                        ) {
                                          addCSSOverlay();
                                          console.log(
                                            'SOURCE IMAGE: Using CSS overlay for bounding boxes',
                                          );
                                        }
                                      }}
                                    />

                                    {/* Pagination Controls */}
                                    {filteredSourceImages.length > 1 && (
                                      <>
                                        {/* Previous Button */}
                                        <button
                                          onClick={goToPrevSourceImage}
                                          className="absolute left-2 top-1/2 transform -translate-y-1/2 bg-black bg-opacity-50 hover:bg-opacity-70 text-white rounded-full p-2 transition-all"
                                          title="Previous image"
                                        >
                                          <svg
                                            className="w-4 h-4"
                                            fill="none"
                                            stroke="currentColor"
                                            viewBox="0 0 24 24"
                                          >
                                            <path
                                              strokeLinecap="round"
                                              strokeLinejoin="round"
                                              strokeWidth={2}
                                              d="M15 19l-7-7 7-7"
                                            />
                                          </svg>
                                        </button>

                                        {/* Next Button */}
                                        <button
                                          onClick={goToNextSourceImage}
                                          className="absolute right-2 top-1/2 transform -translate-y-1/2 bg-black bg-opacity-50 hover:bg-opacity-70 text-white rounded-full p-2 transition-all"
                                          title="Next image"
                                        >
                                          <svg
                                            className="w-4 h-4"
                                            fill="none"
                                            stroke="currentColor"
                                            viewBox="0 0 24 24"
                                          >
                                            <path
                                              strokeLinecap="round"
                                              strokeLinejoin="round"
                                              strokeWidth={2}
                                              d="M9 5l7 7-7 7"
                                            />
                                          </svg>
                                        </button>

                                        {/* Image Counter */}
                                        <div className="absolute bottom-2 right-2 bg-black bg-opacity-50 text-white px-2 py-1 rounded text-xs">
                                          {sourceImageIndex + 1} /{' '}
                                          {filteredSourceImages.length}
                                        </div>
                                      </>
                                    )}
                                  </div>
                                </div>
                              ) : (
                                <div className="border border-gray-300 dark:border-gray-600 rounded-lg p-4 text-center text-gray-500 dark:text-gray-400">
                                  <p className="text-sm">
                                    No image available, please upload it at:
                                  </p>
                                  <a
                                    href={`${scribeWebUrl}/screens/${selectedSourceStateKey}`}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="text-blue-600 dark:text-blue-400 hover:underline text-sm break-all"
                                  >
                                    {scribeWebUrl}/screens/
                                    {selectedSourceStateKey}
                                  </a>
                                </div>
                              )
                            ) : (
                              <div className="border border-gray-300 dark:border-gray-600 rounded-lg p-4 text-center text-gray-500 dark:text-gray-400">
                                <p className="text-sm">
                                  Select a source state to view its image
                                </p>
                              </div>
                            )}
                          </div>

                          {/* Target State Image */}
                          <div>
                            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                              Target State Image
                            </label>
                            {selectedTargetState ? (
                              (() => {
                                console.log(
                                  'Target State Image Display Check:',
                                  {
                                    selectedTargetState,
                                    filteredTargetImagesLength:
                                      filteredTargetImages.length,
                                    targetStateImageDetailsLength:
                                      targetStateImageDetails.length,
                                    targetImageIndex,
                                  },
                                );
                                return filteredTargetImages.length > 0;
                              })() ? (
                                <div className="border border-gray-300 dark:border-gray-600 rounded-lg">
                                  {/* Image Display */}
                                  <div className="relative bg-gray-50 dark:bg-gray-800 min-h-48 w-full flex items-center justify-center overflow-hidden">
                                    <img
                                      src={
                                        filteredTargetImages[targetImageIndex]
                                          ?.imageURL
                                      }
                                      alt={`Target state: ${selectedTargetState} (${targetImageIndex + 1}/${filteredTargetImages.length})`}
                                      className="w-full h-auto max-h-96 object-contain rounded cursor-pointer hover:opacity-90 transition-opacity"
                                      onClick={() =>
                                        openImageModal(
                                          filteredTargetImages[targetImageIndex]
                                            ?.imageURL,
                                          `Target state: ${selectedTargetState} (${targetImageIndex + 1}/${filteredTargetImages.length})`,
                                          filteredTargetImages,
                                          targetImageIndex,
                                          formTargetEventData?.eventName || '',
                                          true,
                                        )
                                      }
                                      onError={(e) => {
                                        console.error(
                                          'Failed to load target state image:',
                                          filteredTargetImages[targetImageIndex]
                                            ?.imageURL,
                                        );
                                        // Don't hide the image, show error message instead
                                        const container =
                                          e.currentTarget.parentElement;
                                        if (container) {
                                          const errorDiv =
                                            document.createElement('div');
                                          errorDiv.className =
                                            'text-red-500 text-sm p-4';
                                          errorDiv.textContent =
                                            'Failed to load image from Scribe';
                                          container.appendChild(errorDiv);
                                        }
                                      }}
                                      onLoad={(e) => {
                                        const imgElement = e.currentTarget;
                                        const container =
                                          imgElement.parentElement;
                                        const targetEventName =
                                          formTargetEventData?.eventName ||
                                          formTargetEvent;
                                        console.log('TARGET IMAGE DEBUG:', {
                                          formTargetEventData:
                                            formTargetEventData?.eventName,
                                          formTargetEvent,
                                          targetEventName,
                                          hasContainer: !!container,
                                          hasImage:
                                            !!filteredTargetImages[
                                              targetImageIndex
                                            ],
                                        });

                                        // Check if we need to add CSS overlay fallback
                                        const addCSSOverlay = () => {
                                          if (
                                            container &&
                                            targetEventName &&
                                            filteredTargetImages[
                                              targetImageIndex
                                            ]
                                          ) {
                                            console.log(
                                              'TARGET IMAGE: Adding CSS overlay bounding boxes as fallback for event:',
                                              targetEventName,
                                            );

                                            // Remove existing bounding boxes
                                            container
                                              .querySelectorAll('.bounding-box')
                                              .forEach((box) => box.remove());

                                            // Add CSS overlay bounding boxes as fallback
                                            const boundingBoxes =
                                              getBoundingBoxesForEvent(
                                                filteredTargetImages[
                                                  targetImageIndex
                                                ],
                                                targetEventName,
                                              );

                                            boundingBoxes.forEach(
                                              (box: any, index: number) => {
                                                const boxElement =
                                                  document.createElement('div');
                                                boxElement.className =
                                                  'bounding-box absolute border-4 border-blue-500 bg-blue-500 bg-opacity-30 pointer-events-none z-10';
                                                boxElement.setAttribute(
                                                  'data-source',
                                                  'main-target-image',
                                                );

                                                // Wait a bit for image to be fully rendered
                                                setTimeout(() => {
                                                  // Get actual rendered image dimensions and position within container
                                                  const containerRect =
                                                    container.getBoundingClientRect();
                                                  const imgRect =
                                                    imgElement.getBoundingClientRect();

                                                  // Calculate the actual displayed image dimensions (accounting for object-contain)
                                                  const imageNaturalWidth =
                                                    imgElement.naturalWidth ||
                                                    box.imageWidth;
                                                  const imageNaturalHeight =
                                                    imgElement.naturalHeight ||
                                                    box.imageHeight;

                                                  // Calculate the scale that object-contain applies
                                                  const containerAspect =
                                                    imgElement.clientWidth /
                                                    imgElement.clientHeight;
                                                  const imageAspect =
                                                    imageNaturalWidth /
                                                    imageNaturalHeight;

                                                  let displayedImageWidth;
                                                  let displayedImageHeight;
                                                  let offsetX = 0;
                                                  let offsetY = 0;

                                                  if (
                                                    containerAspect >
                                                    imageAspect
                                                  ) {
                                                    // Container is wider - image is constrained by height
                                                    displayedImageHeight =
                                                      imgElement.clientHeight;
                                                    displayedImageWidth =
                                                      displayedImageHeight *
                                                      imageAspect;
                                                    offsetX =
                                                      (imgElement.clientWidth -
                                                        displayedImageWidth) /
                                                      2;
                                                  } else {
                                                    // Container is taller - image is constrained by width
                                                    displayedImageWidth =
                                                      imgElement.clientWidth;
                                                    displayedImageHeight =
                                                      displayedImageWidth /
                                                      imageAspect;
                                                    offsetY =
                                                      (imgElement.clientHeight -
                                                        displayedImageHeight) /
                                                      2;
                                                  }

                                                  console.log(
                                                    'TARGET CSS Overlay Debug:',
                                                    {
                                                      boxCoords: {
                                                        x: box.x,
                                                        y: box.y,
                                                        width: box.width,
                                                        height: box.height,
                                                      },
                                                      annotationSize: {
                                                        width: box.imageWidth,
                                                        height: box.imageHeight,
                                                      },
                                                      naturalSize: {
                                                        width:
                                                          imageNaturalWidth,
                                                        height:
                                                          imageNaturalHeight,
                                                      },
                                                      containerSize: {
                                                        width:
                                                          imgElement.clientWidth,
                                                        height:
                                                          imgElement.clientHeight,
                                                      },
                                                      displayedImageSize: {
                                                        width:
                                                          displayedImageWidth,
                                                        height:
                                                          displayedImageHeight,
                                                      },
                                                      offset: {
                                                        x: offsetX,
                                                        y: offsetY,
                                                      },
                                                    },
                                                  );

                                                  // Scale from annotation coordinates to natural image size
                                                  const naturalScaleX =
                                                    imageNaturalWidth /
                                                    (box.imageWidth ||
                                                      imageNaturalWidth);
                                                  const naturalScaleY =
                                                    imageNaturalHeight /
                                                    (box.imageHeight ||
                                                      imageNaturalHeight);

                                                  // Scale from natural size to displayed size
                                                  const displayScaleX =
                                                    displayedImageWidth /
                                                    imageNaturalWidth;
                                                  const displayScaleY =
                                                    displayedImageHeight /
                                                    imageNaturalHeight;

                                                  // Calculate final position with offset for object-contain centering
                                                  const left =
                                                    offsetX +
                                                    box.x *
                                                      naturalScaleX *
                                                      displayScaleX;
                                                  const top =
                                                    offsetY +
                                                    box.y *
                                                      naturalScaleY *
                                                      displayScaleY;
                                                  const width =
                                                    box.width *
                                                    naturalScaleX *
                                                    displayScaleX;
                                                  const height =
                                                    box.height *
                                                    naturalScaleY *
                                                    displayScaleY;

                                                  boxElement.style.left = `${left}px`;
                                                  boxElement.style.top = `${top}px`;
                                                  boxElement.style.width = `${width}px`;
                                                  boxElement.style.height = `${height}px`;

                                                  container.appendChild(
                                                    boxElement,
                                                  );

                                                  console.log(
                                                    `Added CSS bounding box at (${left}, ${top}) with size ${width}x${height}, scales: natural(${naturalScaleX}, ${naturalScaleY}), display(${displayScaleX}, ${displayScaleY}), offset(${offsetX}, ${offsetY})`,
                                                  );
                                                }, 150);
                                              },
                                            );
                                          }
                                        };

                                        // Always use CSS overlay for bounding boxes (no canvas drawing)
                                        if (
                                          targetEventName &&
                                          targetEventName.trim() !== ''
                                        ) {
                                          addCSSOverlay();
                                          console.log(
                                            'TARGET IMAGE: Using CSS overlay for bounding boxes',
                                          );
                                        }
                                      }}
                                    />

                                    {/* Pagination Controls */}
                                    {filteredTargetImages.length > 1 && (
                                      <>
                                        {/* Previous Button */}
                                        <button
                                          onClick={goToPrevTargetImage}
                                          className="absolute left-2 top-1/2 transform -translate-y-1/2 bg-black bg-opacity-50 hover:bg-opacity-70 text-white rounded-full p-2 transition-all"
                                          title="Previous image"
                                        >
                                          <svg
                                            className="w-4 h-4"
                                            fill="none"
                                            stroke="currentColor"
                                            viewBox="0 0 24 24"
                                          >
                                            <path
                                              strokeLinecap="round"
                                              strokeLinejoin="round"
                                              strokeWidth={2}
                                              d="M15 19l-7-7 7-7"
                                            />
                                          </svg>
                                        </button>

                                        {/* Next Button */}
                                        <button
                                          onClick={goToNextTargetImage}
                                          className="absolute right-2 top-1/2 transform -translate-y-1/2 bg-black bg-opacity-50 hover:bg-opacity-70 text-white rounded-full p-2 transition-all"
                                          title="Next image"
                                        >
                                          <svg
                                            className="w-4 h-4"
                                            fill="none"
                                            stroke="currentColor"
                                            viewBox="0 0 24 24"
                                          >
                                            <path
                                              strokeLinecap="round"
                                              strokeLinejoin="round"
                                              strokeWidth={2}
                                              d="M9 5l7 7-7 7"
                                            />
                                          </svg>
                                        </button>

                                        {/* Image Counter */}
                                        <div className="absolute bottom-2 right-2 bg-black bg-opacity-50 text-white px-2 py-1 rounded text-xs">
                                          {targetImageIndex + 1} /{' '}
                                          {filteredTargetImages.length}
                                        </div>
                                      </>
                                    )}
                                  </div>
                                </div>
                              ) : (
                                <div className="border border-gray-300 dark:border-gray-600 rounded-lg p-4 text-center text-gray-500 dark:text-gray-400">
                                  <p className="text-sm">
                                    No image available, please upload it at:
                                  </p>
                                  <a
                                    href={`${scribeWebUrl}/screens/${selectedTargetStateKey}`}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="text-blue-600 dark:text-blue-400 hover:underline text-sm break-all"
                                  >
                                    {scribeWebUrl}/screens/
                                    {selectedTargetStateKey}
                                  </a>
                                </div>
                              )
                            ) : (
                              <div className="border border-gray-300 dark:border-gray-600 rounded-lg p-4 text-center text-gray-500 dark:text-gray-400">
                                <p className="text-sm">
                                  Select a target state to view its image
                                </p>
                              </div>
                            )}
                          </div>
                        </div>

                        {/* Add Step Button */}
                        <div className="flex justify-center gap-3 mb-6">
                          <button
                            onClick={addFunnelStep}
                            className={`flex items-center px-4 py-2 text-sm font-medium text-white rounded-md transition-colors ${
                              editingStepId
                                ? 'bg-green-600 hover:bg-green-700'
                                : 'bg-green-600 hover:bg-green-700'
                            }`}
                          >
                            {editingStepId ? (
                              <>
                                <ArrowDownTrayIcon className="w-4 h-4 mr-2" />
                                Update Step
                              </>
                            ) : (
                              <>
                                <PlusIcon className="w-4 h-4 mr-2" />
                                Add Step
                              </>
                            )}
                          </button>

                          {editingStepId && (
                            <button
                              onClick={cancelEdit}
                              className="flex items-center px-4 py-2 text-sm font-medium text-gray-600 bg-gray-200 hover:bg-gray-300 rounded-md transition-colors"
                            >
                              <XMarkIcon className="w-4 h-4 mr-2" />
                              Cancel Edit
                            </button>
                          )}
                        </div>
                      </div>
                    )}

                    {/* Funnel Steps List */}
                    <div>
                      <div className="flex items-center justify-between mb-4">
                        <h6 className="font-medium text-gray-800 dark:text-gray-200">
                          Funnel Steps
                        </h6>
                        {funnelSteps.length > 1 && (
                          <div className="flex items-center text-xs text-gray-500 dark:text-gray-400">
                            <Bars3Icon className="w-4 h-4 mr-1" />
                            <span>Drag to reorder</span>
                          </div>
                        )}
                      </div>

                      <div className="min-h-48 border-2 border-dashed border-gray-300 dark:border-gray-600 rounded-lg p-4 mb-6 bg-gray-50 dark:bg-gray-700/50 transition-colors">
                        {funnelSteps.length === 0 ? (
                          <div className="text-center py-8">
                            <FunnelIcon className="w-12 h-12 mx-auto text-gray-400 dark:text-gray-500 mb-4" />
                            <p className="text-gray-500 dark:text-gray-400">
                              No funnel steps added yet. Use the form above to
                              add steps.
                            </p>
                          </div>
                        ) : (
                          <div className="space-y-3">
                            {funnelSteps.map((step, index) => (
                              <div
                                key={step.id}
                                draggable
                                onDragStart={(e) => handleDragStart(e, index)}
                                onDragOver={(e) => handleDragOver(e, index)}
                                onDragLeave={handleDragLeave}
                                onDrop={(e) => handleDrop(e, index)}
                                onDragEnd={handleDragEnd}
                                onDoubleClick={() => editFunnelStep(step.id)}
                                title="Double-click to edit this step"
                                className={`p-4 border-2 rounded-xl transition-all duration-300 cursor-move relative ${
                                  draggedStepIndex === index
                                    ? 'opacity-50 transform scale-95'
                                    : dragOverIndex === index
                                      ? 'ring-2 ring-blue-400 ring-opacity-50 transform scale-102'
                                      : 'hover:shadow-md hover:transform hover:-translate-y-1'
                                }`}
                                style={{
                                  background:
                                    'var(--funnel-step-bg, linear-gradient(45deg, #E8F0E0, #D4E1C8))',
                                  border: 'none',
                                  color: 'var(--funnel-step-text, #1f2937)',
                                }}
                              >
                                <div className="flex items-center justify-between mb-3">
                                  <div className="flex items-center">
                                    <div
                                      className="mr-2 text-gray-400 hover:text-gray-600 dark:text-gray-500 dark:hover:text-gray-300 cursor-grab active:cursor-grabbing"
                                      title="Drag to reorder"
                                    >
                                      <Bars3Icon className="w-5 h-5" />
                                    </div>
                                    <div className="w-8 h-8 rounded-full flex items-center justify-center text-white font-bold text-sm mr-3 funnel-step-number">
                                      {index + 1}
                                    </div>
                                    <h6 className="font-semibold text-gray-800 dark:text-gray-200">
                                      Funnel Step {index + 1}
                                    </h6>
                                  </div>
                                  <div className="flex items-center">
                                    <button
                                      onClick={() => editFunnelStep(step.id)}
                                      className="p-2 text-blue-600 hover:bg-blue-100 rounded-full transition-colors mr-2"
                                      title="Edit step"
                                    >
                                      <PencilIcon className="w-4 h-4" />
                                    </button>
                                    <button
                                      onClick={() =>
                                        duplicateFunnelStep(step.id)
                                      }
                                      className="p-2 text-green-600 hover:bg-green-100 rounded-full transition-colors mr-2"
                                      title="Duplicate step"
                                    >
                                      <DocumentDuplicateIcon className="w-4 h-4" />
                                    </button>
                                    <button
                                      onClick={() => removeFunnelStep(step.id)}
                                      className="p-2 text-red-600 hover:bg-red-100 rounded-full transition-colors"
                                      title="Remove step"
                                    >
                                      <TrashIcon className="w-4 h-4" />
                                    </button>
                                  </div>
                                </div>

                                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
                                  {/* Source */}
                                  <div className="bg-white bg-opacity-50 dark:bg-gray-600 dark:bg-opacity-50 rounded-lg p-3 overflow-hidden">
                                    <div className="font-medium text-gray-700 dark:text-gray-200 mb-2 flex items-center">
                                      <span className="w-2 h-2 bg-green-500 rounded-full mr-2"></span>
                                      Source{' '}
                                      {step.sourceEvents &&
                                      step.sourceEvents.length > 1
                                        ? `(${step.sourceEvents.length} events)`
                                        : 'Scope'}
                                    </div>
                                    {step.sourceEvents &&
                                    step.sourceEvents.length > 0 ? (
                                      // NEW FORMAT: Multiple events
                                      <div className="space-y-2">
                                        {step.sourceEvents.map(
                                          (event, eventIndex) => (
                                            <div
                                              key={eventIndex}
                                              className="bg-gray-100 dark:bg-gray-700 rounded p-2 text-xs"
                                            >
                                              <div>
                                                <span className="font-medium">
                                                  State:
                                                </span>{' '}
                                                {event.stateName || (
                                                  <span className="text-gray-400 dark:text-gray-500">
                                                    Not specified
                                                  </span>
                                                )}
                                              </div>
                                              <div>
                                                <span className="font-medium">
                                                  Event:
                                                </span>{' '}
                                                {event.eventName}
                                              </div>
                                              {event.eventWhere && (
                                                <div className="mt-1">
                                                  <span className="font-medium text-green-600 dark:text-green-400">
                                                    WHERE:
                                                  </span>{' '}
                                                  <span className="font-mono bg-gray-200 dark:bg-gray-600 px-1 rounded">
                                                    {event.eventWhere}
                                                  </span>
                                                </div>
                                              )}
                                            </div>
                                          ),
                                        )}
                                      </div>
                                    ) : (
                                      // OLD FORMAT: Single event
                                      <>
                                        <div className="text-gray-600 dark:text-gray-300 space-y-1 mb-3">
                                          <div>
                                            <span className="font-medium">
                                              State:
                                            </span>{' '}
                                            {step.sourceStateName || (
                                              <span className="text-gray-400 dark:text-gray-500">
                                                Not specified
                                              </span>
                                            )}
                                          </div>
                                          <div>
                                            <span className="font-medium">
                                              Event:
                                            </span>{' '}
                                            {step.sourceEventName || (
                                              <span className="text-gray-400 dark:text-gray-500">
                                                Not specified
                                              </span>
                                            )}
                                          </div>
                                          {step.sourceEventParam && (
                                            <div>
                                              <span className="font-medium">
                                                Param:
                                              </span>{' '}
                                              <span className="font-mono text-xs bg-gray-100 dark:bg-gray-600 px-2 py-1 rounded">
                                                {step.sourceEventParam}
                                              </span>
                                            </div>
                                          )}
                                          {step.sourceEventWhere && (
                                            <div>
                                              <span className="font-medium text-green-600 dark:text-green-400">
                                                WHERE:
                                              </span>{' '}
                                              <span className="font-mono text-xs bg-gray-100 dark:bg-gray-600 px-2 py-1 rounded">
                                                {step.sourceEventWhere}
                                              </span>
                                            </div>
                                          )}
                                        </div>
                                        {/* Source Image */}
                                        {step.sourceStateName &&
                                          step.sourceEventName && (
                                            <div className="mt-2">
                                              <div className="text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                                                Event Preview
                                              </div>
                                              <FunnelStepImage
                                                step={step}
                                                eventName={step.sourceEventName}
                                                isTarget={false}
                                              />
                                            </div>
                                          )}
                                      </>
                                    )}
                                  </div>

                                  {/* Target */}
                                  <div className="bg-white bg-opacity-50 dark:bg-gray-600 dark:bg-opacity-50 rounded-lg p-3 overflow-hidden">
                                    <div className="font-medium text-gray-700 dark:text-gray-200 mb-2 flex items-center">
                                      <span className="w-2 h-2 bg-blue-500 rounded-full mr-2"></span>
                                      Target{' '}
                                      {step.targetEvents &&
                                      step.targetEvents.length > 1
                                        ? `(${step.targetEvents.length} events)`
                                        : 'Scope'}
                                    </div>
                                    {step.targetEvents &&
                                    step.targetEvents.length > 0 ? (
                                      // NEW FORMAT: Multiple events
                                      <div className="space-y-2">
                                        {step.targetEvents.map(
                                          (event, eventIndex) => (
                                            <div
                                              key={eventIndex}
                                              className="bg-gray-100 dark:bg-gray-700 rounded p-2 text-xs"
                                            >
                                              <div>
                                                <span className="font-medium">
                                                  State:
                                                </span>{' '}
                                                {event.stateName || (
                                                  <span className="text-gray-400 dark:text-gray-500">
                                                    Not specified
                                                  </span>
                                                )}
                                              </div>
                                              <div>
                                                <span className="font-medium">
                                                  Event:
                                                </span>{' '}
                                                {event.eventName}
                                              </div>
                                              {event.eventWhere && (
                                                <div className="mt-1">
                                                  <span className="font-medium text-green-600 dark:text-green-400">
                                                    WHERE:
                                                  </span>{' '}
                                                  <span className="font-mono bg-gray-200 dark:bg-gray-600 px-1 rounded">
                                                    {event.eventWhere}
                                                  </span>
                                                </div>
                                              )}
                                            </div>
                                          ),
                                        )}
                                      </div>
                                    ) : (
                                      // OLD FORMAT: Single event
                                      <>
                                        <div className="text-gray-600 dark:text-gray-300 space-y-1 mb-3">
                                          <div>
                                            <span className="font-medium">
                                              State:
                                            </span>{' '}
                                            {step.targetStateName || (
                                              <span className="text-gray-400 dark:text-gray-500">
                                                Not specified
                                              </span>
                                            )}
                                          </div>
                                          <div>
                                            <span className="font-medium">
                                              Event:
                                            </span>{' '}
                                            {step.targetEventName || (
                                              <span className="text-gray-400 dark:text-gray-500">
                                                Not specified
                                              </span>
                                            )}
                                          </div>
                                          {step.targetEventParam && (
                                            <div>
                                              <span className="font-medium">
                                                Param:
                                              </span>{' '}
                                              <span className="font-mono text-xs bg-gray-100 dark:bg-gray-600 px-2 py-1 rounded">
                                                {step.targetEventParam}
                                              </span>
                                            </div>
                                          )}
                                          {step.targetEventWhere && (
                                            <div>
                                              <span className="font-medium text-green-600 dark:text-green-400">
                                                WHERE:
                                              </span>{' '}
                                              <span className="font-mono text-xs bg-gray-100 dark:bg-gray-600 px-2 py-1 rounded">
                                                {step.targetEventWhere}
                                              </span>
                                            </div>
                                          )}
                                        </div>
                                        {/* Target Image */}
                                        {step.targetStateName &&
                                          step.targetEventName && (
                                            <div className="mt-2">
                                              <div className="text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                                                Event Preview
                                              </div>
                                              <FunnelStepImage
                                                step={step}
                                                eventName={step.targetEventName}
                                                isTarget={true}
                                              />
                                            </div>
                                          )}
                                      </>
                                    )}
                                  </div>
                                </div>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>

                    {/* Step Navigation */}
                    <div className="flex justify-between pt-4 mt-6 border-t border-gray-200 dark:border-gray-700">
                      <button
                        onClick={() => setCurrentStep(1)}
                        className="px-6 py-2 bg-gray-200 dark:bg-gray-700 text-gray-700 dark:text-gray-300 rounded-md hover:bg-gray-300 dark:hover:bg-gray-600 transition-colors flex items-center"
                      >
                        <ArrowLeftIcon className="w-4 h-4 mr-2" />
                        Back to Choose Filters
                      </button>
                      <div className="flex items-center space-x-2">
                        {/* Back to Results - Only show if results exist */}
                        {(visualization ||
                          d3SankeyData ||
                          d3FunnelData ||
                          results ||
                          rawQueryResults.length > 0) && (
                          <button
                            onClick={() => {
                              setStepValidation((prev) => ({
                                ...prev,
                                step2: true,
                              }));
                              setCurrentStep(3);
                            }}
                            className="px-6 py-2 bg-blue-600 text-white rounded-md hover:bg-blue-700 transition-colors flex items-center"
                          >
                            <ChartBarIcon className="w-4 h-4 mr-2" />
                            Back to Results
                          </button>
                        )}

                        {/* Generate Results - Always execute fresh query */}
                        <button
                          id="tour-build-run"
                          onClick={async () => {
                            if (funnelSteps.length === 0) {
                              alert(
                                'Please add at least one funnel step before proceeding',
                              );
                              return;
                            }

                            const didExecute = await executeQuery();
                            if (didExecute) {
                              setStepValidation((prev) => ({
                                ...prev,
                                step2: true,
                              }));
                              setCurrentStep(3);
                            }
                          }}
                          disabled={funnelSteps.length === 0 || isLoading}
                          className="px-6 py-2 bg-green-600 text-white rounded-md hover:bg-green-700 transition-colors flex items-center disabled:opacity-50 disabled:cursor-not-allowed"
                        >
                          {isLoading ? (
                            <>
                              <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2"></div>
                              Generating...
                            </>
                          ) : (
                            <>
                              <FunnelIcon className="w-4 h-4 mr-2" />
                              Fetch Data
                            </>
                          )}
                        </button>
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {/* Step 3: Results & Visualization */}
              {currentStep === 3 && (
                <div
                  className="space-y-6 w-full min-w-0"
                  style={{ maxWidth: '100%', overflowX: 'hidden' }}
                >
                  {/* Step Header with Navigation */}
                  <div className="bg-white dark:bg-gray-800 rounded-lg border border-gray-200 dark:border-gray-700 shadow-sm transition-colors">
                    <div className="px-4 py-3 border-b border-gray-200 dark:border-gray-700 section-header">
                      <h5 className="font-medium flex items-center">
                        <ChartBarIcon className="w-5 h-5 mr-2" />
                        Results &amp; Visualizations
                      </h5>
                    </div>
                    <div className="p-4">
                      <div className="flex justify-between items-center">
                        <button
                          onClick={() => setCurrentStep(2)}
                          className="px-6 py-2 bg-gray-200 dark:bg-gray-700 text-gray-700 dark:text-gray-300 rounded-md hover:bg-gray-300 dark:hover:bg-gray-600 transition-colors flex items-center"
                        >
                          <ArrowLeftIcon className="w-4 h-4 mr-2" />
                          Back to Funnel Steps
                        </button>

                        {(visualization ||
                          d3SankeyData ||
                          d3FunnelData ||
                          results ||
                          rawQueryResults.length > 0) && (
                          <div className="flex items-center space-x-2">
                            <button
                              onClick={async () => {
                                if (funnelSteps.length === 0) {
                                  alert('Please add at least one funnel step');
                                  return;
                                }

                                // Toggle debug mode
                                if (isDebugMode) {
                                  // Exit debug mode - just clear the debug query HTML
                                  setDebugQueryHtml('');
                                  setIsDebugMode(false);
                                } else {
                                  // Enter debug mode - fetch and display SQL above the data table
                                  try {
                                    setIsLoading(true);

                                    // Build debug query payload using shared helper
                                    const requestPayload =
                                      buildDebugQueryPayload({
                                        startDate,
                                        endDate,
                                        funnelSteps,
                                        countryCode,
                                        cityNames: cityName,
                                        ostType: osType,
                                        analysisPrompt,
                                        partition: resolvePartitionForQuery(),
                                        metric: selectedMetric,
                                        customMetricExpression,
                                        customMetricLabel,
                                        visualizationType:
                                          selectedVisualizationType,
                                        granularity: trendGranularity,
                                        selectedTable,
                                        customTableConfig:
                                          selectedTable === 'custom'
                                            ? customTableConfig
                                            : undefined,
                                      });

                                    const response = await fetch(
                                      getFunnelyticsApiUrl(
                                        '/api/funnelytics/debug-queries',
                                      ),
                                      {
                                        method: 'POST',
                                        headers: {
                                          'Content-Type': 'application/json',
                                        },
                                        body: JSON.stringify(requestPayload),
                                        credentials: 'include',
                                      },
                                    );

                                    if (!response.ok) {
                                      const errorData = await response
                                        .json()
                                        .catch(() => ({
                                          detail: 'Unknown error',
                                        }));
                                      throw new Error(
                                        errorData.detail ||
                                          `HTTP ${response.status}`,
                                      );
                                    }

                                    const debugData = await response.json();

                                    setDebugQueryHtml(
                                      debugData.debug_html ||
                                        '<p>No debug information available</p>',
                                    );
                                    setIsDebugMode(true);
                                    setUserTransitionResultsExpanded(true);
                                    setTimeout(
                                      () =>
                                        baseDataTableRef.current?.scrollIntoView(
                                          {
                                            behavior: 'smooth',
                                            block: 'start',
                                          },
                                        ),
                                      50,
                                    );
                                  } catch (error) {
                                    const errorMessage =
                                      error instanceof Error
                                        ? error.message
                                        : 'Unknown error occurred';
                                    setDebugQueryHtml(
                                      `<div class="text-red-600 dark:text-red-400">Error fetching debug queries: ${errorMessage}</div>`,
                                    );
                                    setIsDebugMode(true);
                                    setUserTransitionResultsExpanded(true);
                                    setTimeout(
                                      () =>
                                        baseDataTableRef.current?.scrollIntoView(
                                          {
                                            behavior: 'smooth',
                                            block: 'start',
                                          },
                                        ),
                                      50,
                                    );
                                  } finally {
                                    setIsLoading(false);
                                  }
                                }
                              }}
                              disabled={isLoading}
                              className={`px-4 py-2 text-white rounded-md transition-colors flex items-center disabled:opacity-50 disabled:cursor-not-allowed ${
                                isDebugMode
                                  ? 'bg-orange-600 hover:bg-orange-700'
                                  : 'bg-gray-600 hover:bg-gray-700'
                              }`}
                            >
                              <span className="mr-2">&lt;/&gt;</span>
                              {isDebugMode ? 'Exit Debug Mode' : 'Debug Mode'}
                            </button>
                            {/* Confirm Changes (edit-published mode) or Publish Funnel */}
                            {editingPublishedAnalysisId ? (
                              <button
                                onClick={() =>
                                  analysisId &&
                                  confirmPublishedChanges(analysisId)
                                }
                                disabled={
                                  !analysisId ||
                                  isConfirmingChanges ||
                                  !hasUnconfirmedChanges
                                }
                                className="px-4 py-2 bg-green-600 text-white rounded-md hover:bg-green-700 transition-colors flex items-center disabled:opacity-50 disabled:cursor-not-allowed"
                                title={
                                  !analysisId
                                    ? 'Re-run the funnel first'
                                    : !hasUnconfirmedChanges
                                      ? 'No changes since last confirmation'
                                      : 'Update the published funnel with these results'
                                }
                              >
                                {isConfirmingChanges ? (
                                  <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2"></div>
                                ) : (
                                  <CheckCircleIcon className="w-4 h-4 mr-2" />
                                )}
                                Confirm Changes
                              </button>
                            ) : (
                              analysisId && (
                                <button
                                  onClick={() =>
                                    shareAnalysis(analysisId, null)
                                  }
                                  disabled={
                                    isSharing &&
                                    sharingAnalysisId === analysisId
                                  }
                                  className="px-4 py-2 bg-green-600 text-white rounded-md hover:bg-green-700 transition-colors flex items-center disabled:opacity-50 disabled:cursor-not-allowed"
                                  title="Publish Funnel for All Users"
                                >
                                  {isSharing &&
                                  sharingAnalysisId === analysisId ? (
                                    <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2"></div>
                                  ) : (
                                    <ShareIcon className="w-4 h-4 mr-2" />
                                  )}
                                  Publish Funnel
                                </button>
                              )
                            )}

                            <button
                              onClick={() => {
                                setResults('');
                                setRawQueryResults([]);
                                setQueryResultsMetadata(null);
                                setVisualization('');
                                setInsights('');
                                setIsDebugMode(false);
                                setDebugQueryHtml('');
                                setQueryError(null);
                                setCurrentStep(2);
                              }}
                              className="px-4 py-2 bg-gray-500 text-white rounded-md hover:bg-gray-600 transition-colors flex items-center"
                            >
                              <TrashIcon className="w-4 h-4 mr-2" />
                              Clear & Start Over
                            </button>
                          </div>
                        )}
                      </div>
                    </div>

                    {/* AI Chat & Insights */}
                    {!isEditMode && (
                      <>
                        <div className="border-t border-gray-200 dark:border-gray-700"></div>
                        <div className="p-4">
                          {/* AI Data Summary Section */}
                          <div>
                            <h6 className="font-medium text-gray-800 dark:text-gray-200 mb-3 flex items-center">
                              <LightBulbIcon className="w-5 h-5 mr-2" />
                              AI Data Summary
                            </h6>

                            {/* AI Insights Display */}
                            {insights && (
                              <div className="mb-4">
                                <div
                                  className="p-4 rounded-xl border-2 transition-colors prose prose-sm max-w-none max-h-96 overflow-y-auto"
                                  style={{
                                    background: '#F9F6F6',
                                    borderColor: '#F9F6F6',
                                    color: '#1f2937',
                                  }}
                                >
                                  <ReactMarkdown
                                    remarkPlugins={[remarkGfm, remarkBreaks]}
                                    components={{
                                      h1: ({ node, ...props }) => (
                                        <h1
                                          className="text-lg font-bold mb-2 text-gray-900"
                                          {...props}
                                        />
                                      ),
                                      h2: ({ node, ...props }) => (
                                        <h2
                                          className="text-base font-semibold mb-2 text-gray-800"
                                          {...props}
                                        />
                                      ),
                                      h3: ({ node, ...props }) => (
                                        <h3
                                          className="text-sm font-semibold mb-1 text-gray-700"
                                          {...props}
                                        />
                                      ),
                                      h4: ({ node, ...props }) => (
                                        <h4
                                          className="text-sm font-semibold mb-1 text-gray-700"
                                          {...props}
                                        />
                                      ),
                                      p: ({ node, ...props }) => (
                                        <p
                                          className="mb-2 leading-relaxed text-sm"
                                          {...props}
                                        />
                                      ),
                                      ul: ({ node, ...props }) => (
                                        <ul
                                          className="list-disc ml-4 mb-2 space-y-1"
                                          {...props}
                                        />
                                      ),
                                      ol: ({ node, ...props }) => (
                                        <ol
                                          className="list-decimal ml-4 mb-2 space-y-1"
                                          {...props}
                                        />
                                      ),
                                      li: ({ node, ...props }) => (
                                        <li className="text-sm" {...props} />
                                      ),
                                      strong: ({ node, ...props }) => (
                                        <strong
                                          className="font-semibold text-gray-900"
                                          {...props}
                                        />
                                      ),
                                      em: ({ node, ...props }) => (
                                        <em className="italic" {...props} />
                                      ),
                                      hr: ({ node, ...props }) => (
                                        <hr
                                          className="my-3 border-gray-300"
                                          {...props}
                                        />
                                      ),
                                      code: ({ node, className, ...props }) => {
                                        const isInline =
                                          !className?.includes('language-');
                                        return isInline ? (
                                          <code
                                            className="bg-gray-100 px-1 py-0.5 rounded text-xs font-mono"
                                            {...props}
                                          />
                                        ) : (
                                          <pre className="bg-gray-100 p-2 rounded-md overflow-x-auto mb-2">
                                            <code
                                              className="text-xs font-mono"
                                              {...props}
                                            />
                                          </pre>
                                        );
                                      },
                                      blockquote: ({ node, ...props }) => (
                                        <blockquote
                                          className="border-l-4 border-gray-300 pl-3 italic mb-2"
                                          {...props}
                                        />
                                      ),
                                      br: ({ node, ...props }) => (
                                        <br className="my-1" {...props} />
                                      ),
                                    }}
                                  >
                                    {preprocessLatex(insights)}
                                  </ReactMarkdown>
                                </div>
                              </div>
                            )}

                            {/* Ask AI Input */}
                            <div className="mb-3">
                              <textarea
                                className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-500 dark:placeholder-gray-400"
                                rows={2}
                                placeholder="Ask follow-up questions or provide extra context - 'At which step are users dropping off most?'"
                                value={analysisPrompt}
                                onChange={(e) =>
                                  setAnalysisPrompt(e.target.value)
                                }
                              />
                            </div>
                            <button
                              onClick={() => {
                                if (analysisPrompt.trim()) {
                                  setNewInsightsPrompt(analysisPrompt);
                                  regenerateInsights();
                                }
                              }}
                              disabled={
                                !analysisPrompt.trim() || isRegeneratingInsights
                              }
                              className="w-full flex items-center justify-center px-4 py-2 text-sm font-medium text-white bg-green-600 border border-green-600 rounded-md hover:bg-green-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                            >
                              {isRegeneratingInsights ? (
                                <>
                                  <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2"></div>
                                  Thinking...
                                </>
                              ) : (
                                <>
                                  <LightBulbIcon className="w-4 h-4 mr-2" />
                                  Ask AI
                                </>
                              )}
                            </button>
                          </div>
                        </div>
                      </>
                    )}
                  </div>

                  {/* Prominent Error Banner */}
                  {queryError && (
                    <div
                      className={`rounded-lg border-l-4 shadow-sm transition-colors ${
                        queryError.type === 'query_timeout' ||
                        queryError.type === 'connection_dropped'
                          ? 'bg-yellow-50 dark:bg-yellow-900/20 border-yellow-400 dark:border-yellow-600'
                          : queryError.type === 'service_unavailable' ||
                              queryError.type === 'query_aborted' ||
                              queryError.type === 'abort'
                            ? 'bg-blue-50 dark:bg-blue-900/20 border-blue-400 dark:border-blue-600'
                            : 'bg-red-50 dark:bg-red-900/20 border-red-400 dark:border-red-600'
                      } p-5`}
                    >
                      <div className="flex items-start justify-between">
                        <div className="flex items-start flex-1">
                          <ExclamationTriangleIcon
                            className={`w-6 h-6 mr-3 flex-shrink-0 mt-0.5 ${
                              queryError.type === 'query_timeout' ||
                              queryError.type === 'connection_dropped'
                                ? 'text-yellow-600 dark:text-yellow-400'
                                : queryError.type === 'service_unavailable' ||
                                    queryError.type === 'query_aborted' ||
                                    queryError.type === 'abort'
                                  ? 'text-blue-600 dark:text-blue-400'
                                  : 'text-red-600 dark:text-red-400'
                            }`}
                          />
                          <div className="flex-1 min-w-0">
                            <h4
                              className={`text-lg font-semibold mb-1 ${
                                queryError.type === 'query_timeout' ||
                                queryError.type === 'connection_dropped'
                                  ? 'text-yellow-800 dark:text-yellow-200'
                                  : queryError.type === 'service_unavailable' ||
                                      queryError.type === 'query_aborted' ||
                                      queryError.type === 'abort'
                                    ? 'text-blue-800 dark:text-blue-200'
                                    : 'text-red-800 dark:text-red-200'
                              }`}
                            >
                              {queryError.title}
                            </h4>
                            <p
                              className={`mb-3 ${
                                queryError.type === 'query_timeout' ||
                                queryError.type === 'connection_dropped'
                                  ? 'text-yellow-700 dark:text-yellow-300'
                                  : queryError.type === 'service_unavailable' ||
                                      queryError.type === 'query_aborted' ||
                                      queryError.type === 'abort'
                                    ? 'text-blue-700 dark:text-blue-300'
                                    : 'text-red-700 dark:text-red-300'
                              }`}
                            >
                              {queryError.message}
                            </p>
                            {queryError.details && (
                              <details className="mt-2">
                                <summary className="cursor-pointer text-sm font-medium text-gray-600 dark:text-gray-400 hover:text-gray-800 dark:hover:text-gray-200">
                                  Show error details
                                </summary>
                                <pre className="mt-2 bg-gray-100 dark:bg-gray-700 text-gray-800 dark:text-gray-200 p-3 rounded text-xs overflow-x-auto border border-gray-300 dark:border-gray-600 max-h-40 overflow-y-auto font-mono">
                                  {queryError.details}
                                </pre>
                              </details>
                            )}
                            {queryError.query && (
                              <details className="mt-2">
                                <summary className="cursor-pointer text-sm font-medium text-gray-600 dark:text-gray-400 hover:text-gray-800 dark:hover:text-gray-200">
                                  Show generated query
                                </summary>
                                <pre className="mt-2 bg-gray-100 dark:bg-gray-700 text-gray-800 dark:text-gray-200 p-3 rounded text-xs overflow-x-auto border border-gray-300 dark:border-gray-600 max-h-48 overflow-y-auto font-mono">
                                  {queryError.query
                                    .split('\n')
                                    .map(
                                      (line, i) =>
                                        `${String(i + 1).padStart(4, ' ')} | ${line}`,
                                    )
                                    .join('\n')}
                                </pre>
                              </details>
                            )}
                          </div>
                        </div>
                        <button
                          onClick={() => setQueryError(null)}
                          className="ml-3 flex-shrink-0 text-gray-400 hover:text-gray-600 dark:hover:text-gray-200"
                          aria-label="Dismiss error"
                        >
                          <XMarkIcon className="w-5 h-5" />
                        </button>
                      </div>
                    </div>
                  )}

                  {/* Empty State for Step 3 */}
                  {!queryError &&
                    !visualization &&
                    !d3SankeyData &&
                    !d3FunnelData &&
                    !results &&
                    rawQueryResults.length === 0 &&
                    !isLoading &&
                    !isLoadingD3 && (
                      <div className="bg-gray-50 dark:bg-gray-700/50 rounded-lg border-2 border-dashed border-gray-300 dark:border-gray-600 p-12 text-center transition-colors">
                        <ChartBarIcon className="w-16 h-16 mx-auto mb-4 text-gray-400 dark:text-gray-500" />
                        <h3 className="text-lg font-medium text-gray-700 dark:text-gray-300 mb-2">
                          Results will appear here
                        </h3>
                        <p className="text-gray-500 dark:text-gray-400 mb-6">
                          Your funnel analysis is being generated. The
                          visualization and detailed results will be displayed
                          here once complete.
                        </p>
                      </div>
                    )}

                  {/* Visualization Section */}
                  {(visualization ||
                    d3SankeyData ||
                    d3FunnelData ||
                    leftD3Data ||
                    rightD3Data ||
                    trendLineData.length > 0 ||
                    isLoadingD3 ||
                    isLoadingSideBySide ||
                    isLoadingTrend ||
                    (selectedVisualizationType === 'side_by_side' &&
                      analysisId) ||
                    (selectedVisualizationType === 'trend_line' &&
                      funnelSteps.length > 0)) && (
                    <div className="bg-white dark:bg-gray-800 rounded-lg border border-gray-200 dark:border-gray-700 shadow-sm transition-colors">
                      <div className="px-4 py-3 border-b border-gray-200 dark:border-gray-700 section-header">
                        <h5 className="font-medium flex items-center">
                          <PresentationChartLineIcon className="w-4 h-4 mr-2" />
                          Flow Visualization
                        </h5>
                      </div>
                      <div className="p-4">
                        {/* Visualization Controls */}
                        <div className="mb-4 grid grid-cols-1 lg:grid-cols-3 gap-4">
                          {/* Visualization Type */}
                          <div>
                            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                              Visualization Type
                            </label>
                            <div className="flex gap-2">
                              <button
                                type="button"
                                onClick={() =>
                                  handleVisualizationTypeChange('sankey')
                                }
                                className={`flex-1 px-2 py-2.5 text-xs font-medium rounded-md border transition-colors ${
                                  selectedVisualizationType === 'sankey'
                                    ? 'viz-btn-active'
                                    : 'viz-btn-inactive'
                                } shadow-sm min-h-[42px] flex flex-col items-center justify-center`}
                              >
                                <AdjustmentsHorizontalIcon className="w-5 h-5 mb-1" />
                                <span className="whitespace-nowrap">
                                  Sankey
                                  <br />
                                  Diagram
                                </span>
                              </button>
                              <button
                                type="button"
                                onClick={() =>
                                  handleVisualizationTypeChange('funnel')
                                }
                                className={`flex-1 px-2 py-2.5 text-xs font-medium rounded-md border transition-colors ${
                                  selectedVisualizationType === 'funnel'
                                    ? 'viz-btn-active'
                                    : 'viz-btn-inactive'
                                } shadow-sm min-h-[42px] flex flex-col items-center justify-center`}
                              >
                                <FunnelIcon className="w-5 h-5 mb-1" />
                                <span className="whitespace-nowrap">
                                  Funnel
                                  <br />
                                  Chart
                                </span>
                              </button>
                              <button
                                type="button"
                                onClick={() =>
                                  handleVisualizationTypeChange('side_by_side')
                                }
                                className={`flex-1 px-2 py-2.5 text-xs font-medium rounded-md border transition-colors ${
                                  selectedVisualizationType === 'side_by_side'
                                    ? 'viz-btn-active'
                                    : 'viz-btn-inactive'
                                } shadow-sm min-h-[42px] flex flex-col items-center justify-center`}
                              >
                                <TableCellsIcon className="w-5 h-5 mb-1" />
                                <span className="whitespace-nowrap">
                                  Side-
                                  <br />
                                  by-Side
                                </span>
                              </button>
                              <button
                                type="button"
                                onClick={() =>
                                  handleVisualizationTypeChange('trend_line')
                                }
                                className={`flex-1 px-2 py-2.5 text-xs font-medium rounded-md border transition-colors ${
                                  selectedVisualizationType === 'trend_line'
                                    ? 'viz-btn-active'
                                    : 'viz-btn-inactive'
                                } shadow-sm min-h-[42px] flex flex-col items-center justify-center`}
                              >
                                <PresentationChartLineIcon className="w-5 h-5 mb-1" />
                                <span className="whitespace-nowrap">
                                  Trend
                                  <br />
                                  Line
                                </span>
                              </button>
                            </div>
                          </div>

                          {/* Select Metric - Shows current selection (configured in Step 1: Filters) */}
                          {/* Hidden for Trend Line since it has its own metric selector */}
                          {selectedVisualizationType !== 'trend_line' && (
                            <div>
                              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                                Select Metric
                              </label>
                              <div className="flex gap-2">
                                <button
                                  type="button"
                                  onClick={() => handleMetricChange('users')}
                                  className={`flex-1 px-4 py-2.5 text-sm font-medium rounded-md border transition-colors ${
                                    selectedMetric === 'users'
                                      ? 'viz-btn-active'
                                      : 'viz-btn-inactive'
                                  } shadow-sm min-h-[42px] flex items-center justify-center`}
                                >
                                  <UserGroupIcon className="w-4 h-4 mr-2" />
                                  Users
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleMetricChange('sessions')}
                                  className={`flex-1 px-4 py-2.5 text-sm font-medium rounded-md border transition-colors ${
                                    selectedMetric === 'sessions'
                                      ? 'viz-btn-active'
                                      : 'viz-btn-inactive'
                                  } shadow-sm min-h-[42px] flex items-center justify-center`}
                                >
                                  <ChartBarIcon className="w-4 h-4 mr-2" />
                                  Sessions
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleMetricChange('custom')}
                                  className={`flex-1 px-4 py-2.5 text-sm font-medium rounded-md border transition-colors ${
                                    selectedMetric === 'custom'
                                      ? 'viz-btn-active'
                                      : 'viz-btn-inactive'
                                  } shadow-sm min-h-[42px] flex items-center justify-center`}
                                  disabled={
                                    !customMetricExpression ||
                                    !customMetricLabel
                                  }
                                  title={
                                    !customMetricExpression ||
                                    !customMetricLabel
                                      ? 'Configure custom metric in Step 1: Filters first'
                                      : ''
                                  }
                                >
                                  <svg
                                    className="w-4 h-4 mr-2"
                                    fill="none"
                                    stroke="currentColor"
                                    viewBox="0 0 24 24"
                                  >
                                    <path
                                      strokeLinecap="round"
                                      strokeLinejoin="round"
                                      strokeWidth={2}
                                      d="M12 6V4m0 2a2 2 0 100 4m0-4a2 2 0 110 4m-6 8a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4m6 6v10m6-2a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4"
                                    />
                                  </svg>
                                  Custom
                                </button>
                              </div>
                              {selectedMetric === 'custom' &&
                                customMetricLabel && (
                                  <p className="text-xs text-green-600 dark:text-green-400 mt-2 flex items-center">
                                    <svg
                                      className="w-4 h-4 mr-1"
                                      fill="none"
                                      stroke="currentColor"
                                      viewBox="0 0 24 24"
                                    >
                                      <path
                                        strokeLinecap="round"
                                        strokeLinejoin="round"
                                        strokeWidth={2}
                                        d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"
                                      />
                                    </svg>
                                    Using custom metric:{' '}
                                    <strong className="ml-1">
                                      {customMetricLabel}
                                    </strong>
                                  </p>
                                )}
                            </div>
                          )}

                          {/* Partition Value Filter - Hidden for Side-by-Side and Trend Line since they have their own controls */}
                          {selectedVisualizationType !== 'side_by_side' &&
                            selectedVisualizationType !== 'trend_line' && (
                              <div>
                                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                                  Select Partition
                                </label>
                                <select
                                  className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                                  value={selectedPartitionValue}
                                  onChange={(e) =>
                                    handlePartitionValueChange(e.target.value)
                                  }
                                >
                                  {availablePartitionValues.map((value) => (
                                    <option
                                      key={value}
                                      value={value}
                                      className="bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                                    >
                                      {value}
                                    </option>
                                  ))}
                                </select>
                                <small className="text-gray-500 dark:text-gray-400 text-xs mt-1 block">
                                  Filter visualization by specific partition
                                  values
                                </small>
                              </div>
                            )}
                        </div>

                        {/* Side-by-Side Configuration */}
                        {selectedVisualizationType === 'side_by_side' && (
                          <div className="bg-gray-50 dark:bg-gray-700/50 rounded-lg p-4 mb-4 transition-colors">
                            <h6 className="font-medium text-gray-800 dark:text-gray-200 mb-3 flex items-center">
                              <CogIcon className="w-5 h-5 mr-2" />
                              Side-by-Side Configuration
                            </h6>

                            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                              {/* Left Side Configuration */}
                              <div className="space-y-4">
                                <h6 className="text-sm font-medium text-blue-600 dark:text-blue-400 flex items-center">
                                  <ArrowLeftIcon className="w-4 h-4 mr-1" />
                                  Left Side
                                </h6>

                                <div>
                                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                                    Chart Type
                                  </label>
                                  <select
                                    value={leftChartType}
                                    onChange={(e) =>
                                      setLeftChartType(
                                        e.target.value as 'sankey' | 'funnel',
                                      )
                                    }
                                    className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-md shadow-sm focus:outline-none focus:ring-[#A5B68D] focus:border-[#A5B68D] bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 text-sm transition-colors"
                                  >
                                    <option
                                      value="sankey"
                                      className="bg-white dark:bg-gray-700"
                                    >
                                      Sankey Diagram
                                    </option>
                                    <option
                                      value="funnel"
                                      className="bg-white dark:bg-gray-700"
                                    >
                                      Funnel Chart
                                    </option>
                                  </select>
                                </div>

                                <div>
                                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                                    Partition
                                  </label>
                                  <select
                                    value={leftPartition}
                                    onChange={(e) =>
                                      setLeftPartition(e.target.value)
                                    }
                                    className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-md shadow-sm focus:outline-none focus:ring-[#A5B68D] focus:border-[#A5B68D] bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 text-sm transition-colors"
                                  >
                                    {availablePartitionValues.map((value) => (
                                      <option
                                        key={value}
                                        value={value}
                                        className="bg-white dark:bg-gray-700"
                                      >
                                        {value}
                                      </option>
                                    ))}
                                  </select>
                                </div>
                              </div>

                              {/* Right Side Configuration */}
                              <div className="space-y-4">
                                <h6 className="text-sm font-medium text-green-600 dark:text-green-400 flex items-center">
                                  <ArrowRightIcon className="w-4 h-4 mr-1" />
                                  Right Side
                                </h6>

                                <div>
                                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                                    Chart Type
                                  </label>
                                  <select
                                    value={rightChartType}
                                    onChange={(e) =>
                                      setRightChartType(
                                        e.target.value as 'sankey' | 'funnel',
                                      )
                                    }
                                    className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-md shadow-sm focus:outline-none focus:ring-[#A5B68D] focus:border-[#A5B68D] bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 text-sm transition-colors"
                                  >
                                    <option
                                      value="sankey"
                                      className="bg-white dark:bg-gray-700"
                                    >
                                      Sankey Diagram
                                    </option>
                                    <option
                                      value="funnel"
                                      className="bg-white dark:bg-gray-700"
                                    >
                                      Funnel Chart
                                    </option>
                                  </select>
                                </div>

                                <div>
                                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                                    Partition
                                  </label>
                                  <select
                                    value={rightPartition}
                                    onChange={(e) =>
                                      setRightPartition(e.target.value)
                                    }
                                    className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-md shadow-sm focus:outline-none focus:ring-[#A5B68D] focus:border-[#A5B68D] bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 text-sm transition-colors"
                                  >
                                    {availablePartitionValues.map((value) => (
                                      <option
                                        key={value}
                                        value={value}
                                        className="bg-white dark:bg-gray-700"
                                      >
                                        {value}
                                      </option>
                                    ))}
                                  </select>
                                </div>
                              </div>
                            </div>

                            <div className="mt-4 flex justify-center">
                              <button
                                type="button"
                                onClick={() => updateSideBySideVisualization()}
                                className="px-4 py-2 bg-green-600 dark:bg-gray-600 text-white text-sm font-medium rounded-md hover:bg-green-700 dark:hover:bg-gray-500 focus:outline-none focus:ring-2 focus:ring-green-600 dark:focus:ring-gray-500 focus:ring-offset-2 transition-colors"
                              >
                                <ArrowPathIcon className="w-4 h-4 mr-2 inline" />
                                Update Comparison
                              </button>
                            </div>
                          </div>
                        )}

                        {/* Trend Line Configuration - Compact */}
                        {selectedVisualizationType === 'trend_line' && (
                          <div className="bg-gray-50 dark:bg-gray-700/50 rounded-lg p-3 mb-4 transition-colors">
                            <div className="flex flex-wrap items-end gap-3">
                              {/* Granularity */}
                              <div className="w-24">
                                <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                                  Granularity
                                </label>
                                <select
                                  value={trendGranularity}
                                  onChange={(e) =>
                                    handleTrendGranularityChange(
                                      e.target.value as
                                        | 'daily'
                                        | 'weekly'
                                        | 'monthly'
                                        | 'yearly',
                                    )
                                  }
                                  className="w-full px-2 py-1.5 border border-gray-300 dark:border-gray-600 rounded text-xs bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                                >
                                  <option value="daily">Daily</option>
                                  <option value="weekly">Weekly</option>
                                  <option value="monthly">Monthly</option>
                                  <option value="yearly">Yearly</option>
                                </select>
                              </div>

                              {/* Metric Toggle */}
                              <div className="w-24">
                                <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                                  Metric
                                </label>
                                <select
                                  value={trendMetric}
                                  onChange={(e) =>
                                    setTrendMetric(
                                      e.target.value as 'users' | 'sessions',
                                    )
                                  }
                                  className="w-full px-2 py-1.5 border border-gray-300 dark:border-gray-600 rounded text-xs bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                                >
                                  <option value="users">Users</option>
                                  <option value="sessions">Sessions</option>
                                </select>
                              </div>

                              {/* Partition Value - Single-select (label changes based on partition type) */}
                              <div className="w-48">
                                <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                                  Partition Value
                                </label>
                                <select
                                  value={trendSelectedPartition}
                                  onChange={(e) =>
                                    handleTrendPartitionChange(e.target.value)
                                  }
                                  className="w-full px-2 py-1.5 border border-gray-300 dark:border-gray-600 rounded text-xs bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                                >
                                  <option value="All">
                                    All Partition Values
                                  </option>
                                  {trendAvailableCountries
                                    .filter((c) => c !== 'All')
                                    .map((value) => (
                                      <option key={value} value={value}>
                                        {value}
                                      </option>
                                    ))}
                                </select>
                              </div>

                              {/* Conversion Pairs - Compact chips */}
                              <div className="flex-1 min-w-[200px]">
                                <div className="flex items-center gap-2 mb-1">
                                  <span className="text-xs font-medium text-gray-600 dark:text-gray-400">
                                    Pairs ({selectedTrendPairs.length}/
                                    {trendLineSummaries.length})
                                  </span>
                                  {trendLineSummaries.length > 0 && (
                                    <button
                                      type="button"
                                      className="text-xs text-blue-600 dark:text-blue-400 hover:underline"
                                      onClick={() => {
                                        if (
                                          selectedTrendPairs.length ===
                                          trendLineSummaries.length
                                        ) {
                                          setSelectedTrendPairs([]);
                                        } else {
                                          setSelectedTrendPairs(
                                            trendLineSummaries.map(
                                              (s) => s.pair_id,
                                            ),
                                          );
                                        }
                                      }}
                                    >
                                      {selectedTrendPairs.length ===
                                      trendLineSummaries.length
                                        ? 'None'
                                        : 'All'}
                                    </button>
                                  )}
                                </div>
                                <div className="flex flex-wrap gap-1 min-h-[28px] items-center border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-700 px-1.5 py-1">
                                  {trendLineSummaries.length === 0 ? (
                                    <span className="text-xs text-gray-500 dark:text-gray-400">
                                      No data
                                    </span>
                                  ) : (
                                    trendLineSummaries.map((summary) => {
                                      const isSelected =
                                        selectedTrendPairs.includes(
                                          summary.pair_id,
                                        );
                                      return (
                                        <button
                                          key={summary.pair_id}
                                          type="button"
                                          onClick={() =>
                                            handleTrendPairToggle(
                                              summary.pair_id,
                                            )
                                          }
                                          className={`px-2 py-0.5 rounded text-xs font-medium ${
                                            isSelected
                                              ? 'bg-green-600 text-white'
                                              : 'bg-gray-200 dark:bg-gray-600 text-gray-700 dark:text-gray-300 hover:bg-gray-300 dark:hover:bg-gray-500'
                                          }`}
                                          title={`${trendPairAliases[summary.pair_id] || summary.pair_label} (${summary.avg_conversion_rate.toFixed(1)}% avg)`}
                                        >
                                          Step {summary.pair_id.split('_')[1]}
                                        </button>
                                      );
                                    })
                                  )}
                                </div>
                              </div>

                              {/* Refresh Button */}
                              <button
                                type="button"
                                onClick={() => fetchTrendLineData()}
                                disabled={
                                  isLoadingTrend || funnelSteps.length === 0
                                }
                                className="px-3 py-1.5 bg-green-600 dark:bg-green-700 text-white text-xs font-medium rounded hover:bg-green-700 dark:hover:bg-green-600 disabled:opacity-50 disabled:cursor-not-allowed flex items-center"
                              >
                                <ArrowPathIcon
                                  className={`w-3.5 h-3.5 mr-1 ${isLoadingTrend ? 'animate-spin' : ''}`}
                                />
                                {isLoadingTrend
                                  ? 'Loading...'
                                  : trendLineData.length > 0
                                    ? 'Refresh'
                                    : 'Generate'}
                              </button>
                            </div>

                            {trendError && (
                              <div className="mt-2 px-2 py-1.5 bg-red-50 dark:bg-red-900/20 border-l-2 border-red-400 dark:border-red-600 rounded text-xs text-red-700 dark:text-red-300 flex items-center">
                                <ExclamationCircleIcon className="w-4 h-4 mr-1.5 flex-shrink-0" />
                                {trendError}
                              </div>
                            )}
                          </div>
                        )}

                        {/* Screenshots Panel - consistent across all chart types */}
                        {screenshotPanelSteps.length > 0 && (
                          <FunnelStepScreenshotsPanel
                            steps={screenshotPanelSteps}
                            labelOverrides={labelOverrides}
                            hoveredScreenKeys={hoveredScreenKeys}
                          />
                        )}

                        {/* Visualization Chart (D3) - horizontally scrollable when funnel has many images */}
                        <div
                          className="w-full overflow-x-auto overflow-y-visible min-w-0 bg-gray-50 dark:bg-gray-900/50"
                          style={{
                            minHeight: '600px',
                            display: 'flex',
                            justifyContent: 'center',
                          }}
                        >
                          {isLoadingD3 || isLoadingSideBySide ? (
                            <div className="text-center text-muted p-5">
                              <ArrowPathIcon className="w-8 h-8 animate-spin mb-3" />
                              <p>
                                {isLoadingSideBySide
                                  ? 'Loading side-by-side comparison...'
                                  : 'Loading visualization...'}
                              </p>
                            </div>
                          ) : selectedVisualizationType === 'side_by_side' &&
                            (leftD3Data || rightD3Data) ? (
                            <div className="grid grid-cols-2 gap-2">
                              {/* Left Side Chart */}
                              <div className="border border-gray-200 dark:border-gray-700 rounded-lg p-2 overflow-x-auto bg-gray-50 dark:bg-gray-900/50">
                                <h4 className="text-xs font-medium text-blue-600 dark:text-blue-400 mb-1 flex items-center">
                                  <ArrowLeftIcon className="w-3 h-3 mr-1" />
                                  {leftChartType === 'sankey'
                                    ? 'Sankey'
                                    : 'Funnel'}{' '}
                                  - {leftPartition}
                                </h4>
                                {leftD3Data ? (
                                  leftChartType === 'sankey' &&
                                  'nodes' in leftD3Data ? (
                                    <D3SankeyChart
                                      nodes={(leftD3Data as D3SankeyData).nodes}
                                      links={(leftD3Data as D3SankeyData).links}
                                      title=""
                                      metricType={
                                        (leftD3Data as D3SankeyData).metricType
                                      }
                                      width={580}
                                      height={450}
                                      labelOverrides={labelOverrides}
                                      onNodeDoubleClick={handleNodeDoubleClick}
                                      onNodeHover={handleSankeyNodeHover}
                                      onLinkHover={handleSankeyLinkHover}
                                      compact={true}
                                    />
                                  ) : 'steps' in leftD3Data ? (
                                    <D3FunnelChart
                                      steps={(leftD3Data as D3FunnelData).steps}
                                      title=""
                                      metricType={
                                        (leftD3Data as D3FunnelData).metricType
                                      }
                                      width={580}
                                      height={450}
                                      labelOverrides={labelOverrides}
                                      onStepDoubleClick={handleNodeDoubleClick}
                                      onStepHover={(idx) => {
                                        if (idx === null) {
                                          setHoveredScreenKeys([]);
                                          return;
                                        }
                                        const label =
                                          d3FunnelData?.steps?.[idx]?.label ||
                                          '';
                                        const key =
                                          buildScreenKeyFromLabel(label);
                                        setHoveredScreenKeys(key ? [key] : []);
                                      }}
                                      compact={true}
                                      hideScreenshots
                                    />
                                  ) : null
                                ) : (
                                  <div className="text-center text-gray-500 py-10">
                                    <p>Click "Update Comparison" to load</p>
                                  </div>
                                )}
                              </div>

                              {/* Right Side Chart */}
                              <div className="border border-gray-200 dark:border-gray-700 rounded-lg p-2 overflow-x-auto bg-gray-50 dark:bg-gray-900/50">
                                <h4 className="text-xs font-medium text-green-600 dark:text-green-400 mb-1 flex items-center">
                                  <ArrowRightIcon className="w-3 h-3 mr-1" />
                                  {rightChartType === 'sankey'
                                    ? 'Sankey'
                                    : 'Funnel'}{' '}
                                  - {rightPartition}
                                </h4>
                                {rightD3Data ? (
                                  rightChartType === 'sankey' &&
                                  'nodes' in rightD3Data ? (
                                    <D3SankeyChart
                                      nodes={
                                        (rightD3Data as D3SankeyData).nodes
                                      }
                                      links={
                                        (rightD3Data as D3SankeyData).links
                                      }
                                      title=""
                                      metricType={
                                        (rightD3Data as D3SankeyData).metricType
                                      }
                                      width={580}
                                      height={450}
                                      labelOverrides={labelOverrides}
                                      onNodeDoubleClick={handleNodeDoubleClick}
                                      onNodeHover={handleSankeyNodeHover}
                                      onLinkHover={handleSankeyLinkHover}
                                      compact={true}
                                    />
                                  ) : 'steps' in rightD3Data ? (
                                    <D3FunnelChart
                                      steps={
                                        (rightD3Data as D3FunnelData).steps
                                      }
                                      title=""
                                      metricType={
                                        (rightD3Data as D3FunnelData).metricType
                                      }
                                      width={580}
                                      height={450}
                                      labelOverrides={labelOverrides}
                                      onStepDoubleClick={handleNodeDoubleClick}
                                      onStepHover={(idx) => {
                                        if (idx === null) {
                                          setHoveredScreenKeys([]);
                                          return;
                                        }
                                        const label =
                                          d3FunnelData?.steps?.[idx]?.label ||
                                          '';
                                        const key =
                                          buildScreenKeyFromLabel(label);
                                        setHoveredScreenKeys(key ? [key] : []);
                                      }}
                                      compact={true}
                                      hideScreenshots
                                    />
                                  ) : null
                                ) : (
                                  <div className="text-center text-gray-500 py-10">
                                    <p>Click "Update Comparison" to load</p>
                                  </div>
                                )}
                              </div>
                            </div>
                          ) : selectedVisualizationType === 'sankey' &&
                            d3SankeyData ? (
                            <D3SankeyChart
                              nodes={d3SankeyData.nodes}
                              links={d3SankeyData.links}
                              title={d3SankeyData.title}
                              metricType={d3SankeyData.metricType}
                              width={900}
                              height={600}
                              labelOverrides={labelOverrides}
                              onNodeDoubleClick={handleNodeDoubleClick}
                              onNodeHover={handleSankeyNodeHover}
                              onLinkHover={handleSankeyLinkHover}
                            />
                          ) : selectedVisualizationType === 'funnel' &&
                            d3FunnelData ? (
                            <D3FunnelChart
                              steps={d3FunnelData.steps}
                              title={d3FunnelData.title}
                              metricType={d3FunnelData.metricType}
                              width={1050}
                              height={500}
                              labelOverrides={labelOverrides}
                              onStepDoubleClick={handleNodeDoubleClick}
                              onStepHover={(idx) => {
                                if (idx === null) {
                                  setHoveredScreenKeys([]);
                                  return;
                                }
                                const label =
                                  d3FunnelData?.steps?.[idx]?.label || '';
                                const key = buildScreenKeyFromLabel(label);
                                setHoveredScreenKeys(key ? [key] : []);
                              }}
                              hoveredStepIndex={null}
                              hideScreenshots
                            />
                          ) : selectedVisualizationType === 'trend_line' ? (
                            isLoadingTrend ? (
                              <div className="text-center text-gray-500 py-10">
                                <ArrowPathIcon className="w-12 h-12 mx-auto mb-3 text-gray-400 animate-spin" />
                                <p className="text-lg font-medium mb-2">
                                  Loading Trend Data...
                                </p>
                                <p className="text-sm">
                                  Fetching conversion rate trends for your
                                  funnel steps
                                </p>
                              </div>
                            ) : trendLineData.length > 0 ? (
                              <D3TrendLineChart
                                dataPoints={trendLineData}
                                pairSummaries={trendLineSummaries}
                                width={1050}
                                height={500}
                                title={`Conversion Rate Trend - ${trendMetric === 'users' ? 'Users' : 'Sessions'} (${trendGranularity})`}
                                granularity={trendGranularity}
                                metric={trendMetric}
                                selectedPairs={selectedTrendPairs}
                                pairAliases={trendPairAliases}
                                onPairRename={handleTrendPairRename}
                                onPairHover={handleTrendLineHover}
                              />
                            ) : (
                              <div className="text-center text-gray-500 py-10">
                                <PresentationChartLineIcon className="w-12 h-12 mx-auto mb-3 text-gray-400" />
                                <p className="text-lg font-medium mb-2">
                                  Trend Line Analysis
                                </p>
                                <p className="text-sm mb-4">
                                  View conversion rate trends over time for each
                                  source→target pair
                                </p>
                                {funnelSteps.length === 0 ? (
                                  <p className="text-amber-600 dark:text-amber-400 text-sm">
                                    Please add funnel steps in Step 2 first
                                  </p>
                                ) : (
                                  <button
                                    type="button"
                                    onClick={() => fetchTrendLineData()}
                                    className="px-4 py-2 bg-green-600 text-white text-sm font-medium rounded-md hover:bg-green-700 focus:outline-none focus:ring-2 focus:ring-green-500 focus:ring-offset-2 transition-colors"
                                  >
                                    <PresentationChartLineIcon className="w-4 h-4 mr-2 inline" />
                                    Generate Trend
                                  </button>
                                )}
                              </div>
                            )
                          ) : selectedVisualizationType === 'side_by_side' ? (
                            <div className="text-center text-gray-500 py-10">
                              <TableCellsIcon className="w-12 h-12 mx-auto mb-3 text-gray-400" />
                              <p className="text-lg font-medium mb-2">
                                Side-by-Side Comparison
                              </p>
                              <p className="text-sm">
                                Configure the left and right charts above, then
                                click "Update Comparison" to view
                              </p>
                            </div>
                          ) : d3SankeyData || d3FunnelData ? (
                            <div className="text-center text-muted p-5">
                              <ArrowPathIcon className="w-8 h-8 animate-spin mb-3" />
                              <p>Switching visualization type...</p>
                            </div>
                          ) : (
                            <div className="text-center text-muted p-5">
                              <ArrowPathIcon className="w-8 h-8 animate-spin mb-3" />
                              <p>Loading visualization...</p>
                            </div>
                          )}
                        </div>
                      </div>
                    </div>
                  )}

                  {/* Results Section - collapsed by default, expandable */}
                  {!isEditMode &&
                    (results ||
                      rawQueryResults.length > 0 ||
                      isLoading ||
                      isDebugMode ||
                      (selectedVisualizationType === 'trend_line' &&
                        trendLineRawData.length > 0)) && (
                      <div
                        ref={baseDataTableRef}
                        className="bg-white dark:bg-gray-800 rounded-lg border border-gray-200 dark:border-gray-700 shadow-sm transition-colors"
                      >
                        <button
                          type="button"
                          onClick={() =>
                            setUserTransitionResultsExpanded(
                              !userTransitionResultsExpanded,
                            )
                          }
                          className="w-full px-4 py-3 flex items-center justify-between border-b border-gray-200 dark:border-gray-700 section-header hover:bg-gray-50 dark:hover:bg-gray-700/50 transition-colors text-left"
                          aria-expanded={userTransitionResultsExpanded}
                        >
                          <h5 className="font-medium flex items-center">
                            <TableCellsIcon className="w-4 h-4 mr-2" />
                            Base Data Table
                          </h5>
                          <ChevronDownIcon
                            className={`w-5 h-5 text-gray-400 transition-transform flex-shrink-0 ml-2 ${
                              userTransitionResultsExpanded ? 'rotate-180' : ''
                            }`}
                          />
                        </button>
                        {userTransitionResultsExpanded && (
                          <>
                            {/* Debug Query HTML - shown above the data table */}
                            {isDebugMode && debugQueryHtml && (
                              <div className="p-4 border-b border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-900/50">
                                <div
                                  className="prose dark:prose-invert max-w-none text-sm overflow-x-auto"
                                  dangerouslySetInnerHTML={{
                                    __html: debugQueryHtml,
                                  }}
                                />
                              </div>
                            )}
                            <div className="p-4">
                              {isLoading || isLoadingTrend ? (
                                <div className="text-center py-8">
                                  <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-green-600 mx-auto mb-4"></div>
                                  <p className="text-gray-600 dark:text-gray-300">
                                    {selectedVisualizationType === 'trend_line'
                                      ? 'Generating trend line data...'
                                      : 'Executing funnel analysis...'}
                                  </p>
                                </div>
                              ) : results ? (
                                // Legacy HTML results
                                <div
                                  className="prose dark:prose-invert max-w-none funnelytics-results"
                                  dangerouslySetInnerHTML={{ __html: results }}
                                  style={
                                    {
                                      '--table-hover-bg': '#E8F0E0',
                                      '--table-active-bg': '#D4E1C8',
                                    } as React.CSSProperties
                                  }
                                />
                              ) : selectedVisualizationType === 'trend_line' ? (
                                // Trend line mode: only show trend line data
                                trendLineRawData.length > 0 ? (
                                  <EnhancedDataTable
                                    data={trendLineRawData}
                                    title="Trend Line Raw Data"
                                    statusMessage="Daily trend line data with conversion metrics"
                                    statusColor="blue"
                                  />
                                ) : (
                                  <div className="text-center py-8 text-gray-500 dark:text-gray-400">
                                    <p>
                                      No trend line data available. Generate
                                      trend data by clicking the "Generate Trend
                                      Data" button above.
                                    </p>
                                  </div>
                                )
                              ) : rawQueryResults.length > 0 &&
                                queryResultsMetadata ? (
                                <EnhancedDataTable
                                  data={rawQueryResults}
                                  title={queryResultsMetadata.title}
                                  statusMessage={
                                    queryResultsMetadata.statusMessage
                                  }
                                  statusColor={queryResultsMetadata.statusColor}
                                />
                              ) : null}
                            </div>
                          </>
                        )}
                      </div>
                    )}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Pre-Publish Description Modal - FUN-58 */}
      {showDescriptionModal && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white dark:bg-gray-800 rounded-lg shadow-xl max-w-md w-full mx-4 transition-colors">
            <div className="px-6 py-4 border-b border-gray-200 dark:border-gray-700">
              <div className="flex items-center justify-between">
                <h3 className="text-lg font-medium text-gray-900 dark:text-gray-100 flex items-center">
                  <ShareIcon className="w-5 h-5 mr-2 text-blue-600" />
                  Publish Funnel
                </h3>
                <button
                  onClick={() => {
                    setShowDescriptionModal(false);
                    setFunnelName('');
                    setFunnelDescription('');
                    setSharingAnalysisId(null);
                  }}
                  className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-300 transition-colors"
                  disabled={isSharing}
                >
                  <XMarkIcon className="w-6 h-6" />
                </button>
              </div>
            </div>

            <div className="px-6 py-4">
              <p className="text-sm text-gray-600 dark:text-gray-300 mb-4">
                Confirm funnel details before publishing to make it discoverable
                by all users.
              </p>

              <div className="space-y-4">
                <div>
                  <label
                    htmlFor="funnel-name"
                    className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2"
                  >
                    Funnel Name <span className="text-red-500">*</span>
                  </label>
                  <input
                    type="text"
                    id="funnel-name"
                    value={funnelName}
                    onChange={(e) => setFunnelName(e.target.value)}
                    placeholder="Enter funnel name..."
                    className="w-full px-3 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded-md bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-400 dark:placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-blue-500"
                    disabled={isSharing}
                  />
                </div>

                <div>
                  <label
                    htmlFor="funnel-description"
                    className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2"
                  >
                    Description (optional)
                  </label>
                  <textarea
                    id="funnel-description"
                    value={funnelDescription}
                    onChange={(e) => setFunnelDescription(e.target.value)}
                    placeholder="Add a description to help others understand what this funnel does..."
                    rows={4}
                    className="w-full px-3 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded-md bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-400 dark:placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-blue-500 resize-none"
                    disabled={isSharing}
                  />
                  <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
                    {funnelDescription.length}/500 characters
                  </p>
                </div>

                <div className="bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded-lg p-3">
                  <div className="flex items-start">
                    <InformationCircleIcon className="w-5 h-5 text-blue-600 dark:text-blue-400 mr-2 mt-0.5 flex-shrink-0" />
                    <div className="text-sm">
                      <p className="text-blue-800 dark:text-blue-200 font-medium mb-1">
                        Publishing Information
                      </p>
                      <ul className="text-blue-700 dark:text-blue-300 space-y-1 text-xs">
                        <li>• All users can discover and clone your funnel</li>
                        <li>• Published funnels never expire</li>
                        <li>• Access count is tracked</li>
                      </ul>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <div className="px-6 py-4 border-t border-gray-200 dark:border-gray-700 flex justify-end space-x-3">
              <button
                onClick={() => {
                  setShowDescriptionModal(false);
                  setFunnelName('');
                  setFunnelDescription('');
                  setSharingAnalysisId(null);
                }}
                className="px-4 py-2 text-sm font-medium text-gray-700 dark:text-gray-300 bg-gray-100 dark:bg-gray-600 hover:bg-gray-200 dark:hover:bg-gray-500 rounded-md transition-colors"
                disabled={isSharing}
              >
                Cancel
              </button>
              <button
                onClick={publishAnalysis}
                disabled={isSharing || !funnelName.trim()}
                className="flex items-center px-4 py-2 text-sm font-medium text-white bg-green-600 hover:bg-green-700 rounded-md transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {isSharing ? (
                  <>
                    <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin mr-2" />
                    Publishing...
                  </>
                ) : (
                  <>
                    <ShareIcon className="w-4 h-4 mr-2" />
                    Publish
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Share Dialog */}
      {showShareDialog && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white dark:bg-gray-800 rounded-lg shadow-xl max-w-md w-full mx-4 transition-colors">
            <div className="px-6 py-4 border-b border-gray-200 dark:border-gray-700">
              <div className="flex items-center justify-between">
                <h3 className="text-lg font-medium text-gray-900 dark:text-gray-100 flex items-center">
                  {shareDialogIsConfirmMode ? (
                    <>
                      <CheckCircleIcon className="w-5 h-5 mr-2 text-green-600" />
                      Changes Confirmed
                    </>
                  ) : (
                    <>
                      <ShareIcon className="w-5 h-5 mr-2 text-blue-600" />
                      Publish Funnel
                    </>
                  )}
                </h3>
                <button
                  onClick={closeShareDialog}
                  className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-300 transition-colors"
                >
                  <XMarkIcon className="w-6 h-6" />
                </button>
              </div>
            </div>

            <div className="px-6 py-4">
              <p className="text-sm text-gray-600 dark:text-gray-300 mb-4">
                {shareDialogIsConfirmMode
                  ? 'Your published funnel has been updated. The shared link now reflects your latest changes.'
                  : 'Publishing makes your funnel discoverable by all users in Explore tab.'}
              </p>

              <div className="space-y-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                    Published URL
                  </label>
                  <div className="flex items-center space-x-2">
                    <input
                      type="text"
                      value={shareUrl}
                      readOnly
                      className="flex-1 px-3 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded-md bg-gray-50 dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-blue-500"
                    />
                    <button
                      onClick={copyShareUrl}
                      className="flex items-center px-3 py-2 text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 rounded-md transition-colors"
                      title="Copy to clipboard"
                    >
                      <ClipboardDocumentIcon className="w-4 h-4 mr-1" />
                      Copy
                    </button>
                  </div>
                </div>

                <div className="bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded-lg p-3">
                  <div className="flex items-start">
                    <InformationCircleIcon className="w-5 h-5 text-blue-600 dark:text-blue-400 mr-2 mt-0.5 flex-shrink-0" />
                    <div className="text-sm">
                      <p className="text-blue-800 dark:text-blue-200 font-medium mb-1">
                        Publishing Information
                      </p>
                      <ul className="text-blue-700 dark:text-blue-300 space-y-1 text-xs">
                        <li>• All users can discover and clone your funnel</li>
                        <li>• Published funnels never expire</li>
                        <li>• Access count is tracked</li>
                      </ul>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <div className="px-6 py-4 border-t border-gray-200 dark:border-gray-700 flex justify-end space-x-3">
              <button
                onClick={closeShareDialog}
                className="px-4 py-2 text-sm font-medium text-gray-700 dark:text-gray-300 bg-gray-100 dark:bg-gray-600 hover:bg-gray-200 dark:hover:bg-gray-500 rounded-md transition-colors"
              >
                Close
              </button>
              <a
                href={shareUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="flex items-center px-4 py-2 text-sm font-medium text-white bg-green-600 hover:bg-green-700 rounded-md transition-colors"
              >
                <ArrowTopRightOnSquareIcon className="w-4 h-4 mr-1" />
                View
              </a>
            </div>
          </div>
        </div>
      )}

      {/* Image Modal */}
      <ImageModal />
    </>
  );
}

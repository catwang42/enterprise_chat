import React, {
  useCallback,
  useEffect,
  useMemo,
  useState,
  useRef,
} from 'react';
import {
  Link,
  useNavigate,
  useParams,
  useSearchParams,
} from 'react-router-dom';
import {
  ArrowLeftIcon,
  ChartBarIcon,
  ChevronDownIcon,
  ClockIcon,
  DocumentDuplicateIcon,
  FunnelIcon,
  InformationCircleIcon,
  LightBulbIcon,
  MagnifyingGlassIcon,
  UserIcon,
  ArrowPathIcon,
  PresentationChartLineIcon,
  ShareIcon,
  ArrowTopRightOnSquareIcon,
  XMarkIcon,
  PencilIcon,
} from '@heroicons/react/24/outline';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkBreaks from 'remark-breaks';

import { FUNNELYTICS_PATH } from '..';
import { getUserInfo } from '@utils/auth';
import {
  funnelyticsGet,
  funnelyticsPost,
  getFunnelyticsApiUrl,
} from '../utils/apiHelpers';
import {
  buildCloneAnalysisState,
  buildDebugQueryPayload,
  FunnelStep,
  StateEventOption,
} from '../utils/cloneHelpers';

// D3 visualization components
import D3SankeyChart from '../components/D3SankeyChart';
import D3FunnelChart from '../components/D3FunnelChart';
import D3TrendLineChart from '../components/D3TrendLineChart';
import FunnelStepScreenshotsPanel, {
  FunnelStepForScreenshots,
  buildScreenKey,
  buildScreenKeyFromLabel,
} from '../components/FunnelStepScreenshotsPanel';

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
  displayLabel?: string;
  value: number;
  percentOfInitial?: number;
  percentOfPrevious?: number;
  sourceImages?: Array<{
    imageURL: string;
    annotation?: string;
    description?: string;
  }>;
  targetImages?: Array<{
    imageURL: string;
    annotation?: string;
    description?: string;
  }>;
}

interface D3FunnelData {
  steps: D3FunnelStep[];
  title: string;
  metricType: string;
}

// FunnelStep and StateEventOption imported from ../utils/cloneHelpers

// Trend line data types - supports both users and sessions metrics
interface TrendLineDataPoint {
  time_period: string;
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
  country_code?: string;
  city_name?: string;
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

interface TrendLineResults {
  data_points: TrendLineDataPoint[];
  pair_summaries: TrendLinePairSummary[];
  available_countries?: string[];
  available_cities?: string[];
  available_partition_values?: string[];
  partition?: string;
  granularity?: string;
  date_range?: { start_date: string; end_date: string };
  metric_type?: string;
  generated_at?: string;
}

// Multi-Select Searchable Dropdown Component
interface MultiSelectDropdownProps {
  options: string[];
  selectedValues: string[];
  onChange: (selectedValues: string[]) => void;
  placeholder?: string;
  label: string;
}

function MultiSelectDropdown({
  options,
  selectedValues,
  onChange,
  placeholder = 'Select options',
  label,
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
      onChange(selectedValues.filter((val) => !filteredOptions.includes(val)));
    } else {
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
      <label className="block text-xs font-medium text-gray-700 dark:text-gray-300 mb-1">
        {label}
      </label>

      <button
        type="button"
        className="w-full px-2 py-1.5 text-xs text-left border border-gray-300 dark:border-gray-600 rounded focus:outline-none focus:ring-1 focus:ring-green-500 focus:border-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 flex items-center justify-between"
        onClick={() => setIsOpen(!isOpen)}
      >
        <span
          className={
            selectedValues.length > 0
              ? 'text-gray-900 dark:text-gray-100'
              : 'text-gray-400 dark:text-gray-500'
          }
        >
          {displayText}
        </span>
        <ChevronDownIcon
          className={`w-3 h-3 text-gray-400 transition-transform ${isOpen ? 'rotate-180' : ''}`}
        />
      </button>

      {isOpen && (
        <div className="absolute z-50 w-full mt-1 bg-white dark:bg-gray-700 border border-gray-300 dark:border-gray-600 rounded shadow-lg max-h-64 overflow-hidden flex flex-col">
          <div className="p-2 border-b border-gray-200 dark:border-gray-600">
            <div className="relative">
              <MagnifyingGlassIcon className="absolute left-2 top-1/2 transform -translate-y-1/2 w-3 h-3 text-gray-400" />
              <input
                ref={searchInputRef}
                type="text"
                className="w-full pl-7 pr-5 py-1.5 text-xs border border-gray-300 dark:border-gray-600 rounded focus:outline-none focus:ring-1 focus:ring-green-500 focus:border-green-500 bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 placeholder-gray-500 dark:placeholder-gray-400"
                placeholder="Search options..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
              {searchTerm && (
                <button
                  type="button"
                  className="absolute right-1 top-1/2 transform -translate-y-1/2"
                  onClick={() => setSearchTerm('')}
                >
                  <XMarkIcon className="w-3 h-3 text-gray-400 hover:text-gray-600" />
                </button>
              )}
            </div>
          </div>

          <div className="px-2 py-1.5 border-b border-gray-200 dark:border-gray-600 flex justify-between">
            <button
              type="button"
              className="text-xs text-blue-600 dark:text-blue-400 hover:text-blue-800 dark:hover:text-blue-300 underline"
              onClick={handleSelectAll}
            >
              {selectedValues.length === filteredOptions.length
                ? 'Deselect All'
                : 'Select All'}
            </button>
            <button
              type="button"
              className="text-xs text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-200 underline"
              onClick={clearAll}
            >
              Clear All
            </button>
          </div>

          <div className="h-40 overflow-y-auto">
            {filteredOptions.length === 0 ? (
              <div className="px-2 py-1.5 text-xs text-gray-500 dark:text-gray-400 text-center">
                No options found
              </div>
            ) : (
              filteredOptions.map((option) => {
                const isSelected = selectedValues.includes(option);
                return (
                  <button
                    key={option}
                    type="button"
                    className="w-full px-2 py-1.5 text-left text-xs hover:bg-gray-100 dark:hover:bg-gray-600 focus:outline-none focus:bg-gray-100 dark:focus:bg-gray-600 flex items-center"
                    onClick={() => handleToggleOption(option)}
                  >
                    <input
                      type="checkbox"
                      checked={isSelected}
                      onChange={() => {}}
                      className="mr-2 text-green-600 focus:ring-green-500 border-gray-300 dark:border-gray-600 rounded"
                    />
                    <span
                      className={`flex-1 ${isSelected ? 'font-medium text-green-700 dark:text-green-400' : 'text-gray-900 dark:text-gray-100'}`}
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

interface SharedAnalysisResponse {
  success: boolean;
  analysis: {
    id: number;
    query_name: string;
    funnel_steps: FunnelStep[];
    filters?: Record<string, any> | null;
    date_range?: { start_date?: string; end_date?: string } | null;
    query_results: Record<string, unknown>[];
    visualization_type?: string | null;
    metric_type?: 'users' | 'sessions' | string | null;
    current_partition?: string | null;
    ai_insights?: string | null;
    trend_line_results?: TrendLineResults | null;
    created_at?: string;
    query_executed_at?: string;
    is_certified?: boolean;
    certified_at?: string;
    certified_by?: string;
    pm_pic?: string | null;
    design_pic?: string | null;
    pa_pic?: string;
    label_overrides?: Record<string, string> | null;
  };
  shared_info: {
    shared_by: string;
    shared_at: string;
    expires_at: string | null;
    access_count: number;
    viewer_count: number;
    recent_viewers: string[];
    viewer_summary: string;
  };
}

interface EnhancedDataTableProps {
  data: Record<string, unknown>[];
  title: string;
  statusMessage?: string;
}

// Format date to match analytics-portal format (e.g., "5 Nov 2025")
const formatDate = (value?: string | null): string => {
  if (!value) return 'Unknown';

  try {
    return new Date(value).toLocaleDateString();
  } catch (error) {
    return value;
  }
};

// Format date range to match analytics-portal format (e.g., "2 Nov 2025 to 2 Nov 2025")
const formatDateRange = (start?: string, end?: string): string => {
  if (!start && !end) return 'Not specified';

  const formattedStart = start ? formatDate(start) : '';
  const formattedEnd = end ? formatDate(end) : '';

  if (!start) return formattedEnd;
  if (!end) return formattedStart;
  return `${formattedStart} to ${formattedEnd}`;
};

const EnhancedDataTable: React.FC<EnhancedDataTableProps> = ({
  data,
  title,
  statusMessage,
}) => {
  const [sortColumn, setSortColumn] = useState<string | null>(null);
  const [sortDirection, setSortDirection] = useState<'asc' | 'desc'>('asc');

  const headers = useMemo(() => {
    if (!Array.isArray(data) || data.length === 0) {
      return [] as string[];
    }

    return Object.keys(data[0]);
  }, [data]);

  const sortedData = useMemo(() => {
    if (!Array.isArray(data)) return [] as Record<string, unknown>[];
    if (!sortColumn) return data;

    return [...data].sort((a, b) => {
      const aValue = a[sortColumn];
      const bValue = b[sortColumn];

      if (aValue == null && bValue == null) return 0;
      if (aValue == null) return 1;
      if (bValue == null) return -1;

      const aNumber = Number(aValue);
      const bNumber = Number(bValue);

      if (!Number.isNaN(aNumber) && !Number.isNaN(bNumber)) {
        return sortDirection === 'asc' ? aNumber - bNumber : bNumber - aNumber;
      }

      const aString = String(aValue).toLowerCase();
      const bString = String(bValue).toLowerCase();
      return sortDirection === 'asc'
        ? aString.localeCompare(bString)
        : bString.localeCompare(aString);
    });
  }, [data, sortColumn, sortDirection]);

  if (!Array.isArray(data) || data.length === 0 || headers.length === 0) {
    return (
      <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg p-4">
        <div className="text-sm text-gray-600 dark:text-gray-300">
          No query results available.
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="bg-blue-50 dark:bg-blue-900/20 border-blue-200 dark:border-blue-800 border rounded-lg p-4">
        <div className="flex items-center justify-between mb-2">
          <span className="text-blue-800 dark:text-blue-200 font-medium">
            {title}
          </span>
          <div className="flex items-center space-x-2">
            <span className="text-xs text-blue-800 dark:text-blue-200 bg-white dark:bg-gray-700 px-2 py-1 rounded">
              {sortedData.length} rows
            </span>
            <span className="text-xs text-blue-800 dark:text-blue-200 bg-white dark:bg-gray-700 px-2 py-1 rounded">
              {headers.length} columns
            </span>
          </div>
        </div>
        {statusMessage && (
          <small className="text-blue-600 dark:text-blue-200">
            {statusMessage}
          </small>
        )}
      </div>

      <div className="overflow-x-auto rounded-lg border border-gray-200 dark:border-gray-600">
        <table className="min-w-full table-auto">
          <thead className="bg-gray-50 dark:bg-gray-700">
            <tr>
              {headers.map((header) => (
                <th
                  key={header}
                  onClick={() => {
                    if (sortColumn === header) {
                      setSortDirection((prev) =>
                        prev === 'asc' ? 'desc' : 'asc',
                      );
                    } else {
                      setSortColumn(header);
                      setSortDirection('asc');
                    }
                  }}
                  className="px-3 py-2 text-left text-xs font-medium text-gray-500 dark:text-gray-300 uppercase border-b border-gray-200 dark:border-gray-600 cursor-pointer hover:bg-gray-100 dark:hover:bg-gray-600 select-none transition-colors"
                >
                  <div className="flex items-center space-x-1">
                    <span>{header.replace(/_/g, ' ')}</span>
                    <span className="text-gray-400 dark:text-gray-500">↕</span>
                  </div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-200 dark:divide-gray-600 bg-white dark:bg-gray-800">
            {sortedData.slice(0, 100).map((row, rowIndex) => (
              <tr
                key={`row-${rowIndex}`}
                className="hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
              >
                {headers.map((header) => {
                  const cellValue = row[header];
                  const displayValue =
                    cellValue == null ? '' : String(cellValue);
                  return (
                    <td
                      key={`${header}-${rowIndex}`}
                      className="px-3 py-2 text-sm text-gray-900 dark:text-gray-100 border-b border-gray-200 dark:border-gray-600"
                      title={displayValue}
                    >
                      {displayValue}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {sortedData.length > 100 && (
        <p className="text-xs text-gray-500 dark:text-gray-400">
          Showing first 100 rows. Download from the builder to view the complete
          dataset.
        </p>
      )}
    </div>
  );
};

// buildCloneAnalysisState imported from ../utils/cloneHelpers

const SharedFunnelPage: React.FC = () => {
  const { shareToken } = useParams<{ shareToken: string }>();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();

  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [analysisData, setAnalysisData] =
    useState<SharedAnalysisResponse | null>(null);
  const [currentUsername, setCurrentUsername] = useState<string>('');
  const [isEditingName, setIsEditingName] = useState(false);
  const [editingNameValue, setEditingNameValue] = useState('');
  const [isSavingName, setIsSavingName] = useState(false);
  const [isLoadingVisualization, setIsLoadingVisualization] = useState(false);
  const [visualizationError, setVisualizationError] = useState<string | null>(
    null,
  );

  // D3 visualization data
  const [d3SankeyData, setD3SankeyData] = useState<D3SankeyData | null>(null);
  const [d3FunnelData, setD3FunnelData] = useState<D3FunnelData | null>(null);

  // Enriched screenshot steps - always loaded regardless of selected chart type
  const [enrichedScreenshotSteps, setEnrichedScreenshotSteps] = useState<
    FunnelStepForScreenshots[] | null
  >(null);

  // Screen keys currently highlighted — built from node/link labels, matched against card keys.
  const [hoveredScreenKeys, setHoveredScreenKeys] = useState<string[]>([]);

  // Cache funnel steps separately so switching chart types doesn't lose the correct step data
  const [cachedFunnelSteps, setCachedFunnelSteps] = useState<
    FunnelStepForScreenshots[]
  >([]);

  useEffect(() => {
    if (d3FunnelData?.steps?.length) {
      const { steps } = d3FunnelData;
      setCachedFunnelSteps(
        steps.map((step) => {
          // Parse state/event/where directly from the d3 step label (authoritative).
          // Label format from backend: "STATE - EVENT" or "STATE - EVENT - WHERE_CLAUSE"
          const parts = step.label.split(' - ');
          const parsedState = parts[0]?.trim() || '';
          const parsedEvent = parts[1]?.trim() || '';
          const parsedWhere = parts.slice(2).join(' - ').trim();
          return {
            id: step.id,
            label: step.label,
            // Use parsed values for both source and target so either display path is correct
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
  }, [d3FunnelData]);

  // Always use the best available source: cached funnel steps > enrichedScreenshotSteps
  const screenshotPanelSteps: FunnelStepForScreenshots[] = useMemo(() => {
    if (cachedFunnelSteps.length > 0) return cachedFunnelSteps;
    return enrichedScreenshotSteps || [];
  }, [cachedFunnelSteps, enrichedScreenshotSteps]);

  // Node hover: highlight the screen matching the node's label content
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

  // Link hover: highlight both source and target screens by their labels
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

  // Side-by-side D3 data
  const [leftD3Data, setLeftD3Data] = useState<
    D3SankeyData | D3FunnelData | null
  >(null);
  const [rightD3Data, setRightD3Data] = useState<
    D3SankeyData | D3FunnelData | null
  >(null);
  const [leftChartType, setLeftChartType] = useState<'sankey' | 'funnel'>(
    'sankey',
  );
  const [rightChartType, setRightChartType] = useState<'sankey' | 'funnel'>(
    'funnel',
  );
  const [leftPartition, setLeftPartition] = useState<string>('Overall');
  const [rightPartition, setRightPartition] = useState<string>('Overall');

  // Label overrides from the published analysis
  const labelOverrides = useMemo(() => {
    return analysisData?.analysis?.label_overrides || {};
  }, [analysisData?.analysis?.label_overrides]);

  // Certification modal states
  const [isCertifyModalOpen, setIsCertifyModalOpen] = useState(false);
  const [certifyPmPic, setCertifyPmPic] = useState('');
  const [certifyDesignPic, setCertifyDesignPic] = useState('');
  const [certifyPaPic, setCertifyPaPic] = useState('');
  const [isCertifying, setIsCertifying] = useState(false);

  // Date range rerun states
  const [customStartDate, setCustomStartDate] = useState('');
  const [customEndDate, setCustomEndDate] = useState('');
  const [isRerunning, setIsRerunning] = useState(false);
  const [isUpdatingTrendLine, setIsUpdatingTrendLine] = useState(false);
  const [rerunResults, setRerunResults] = useState<any>(null);
  const [showingRerunResults, setShowingRerunResults] = useState(false);

  // Visualization control states
  // Visualization controls - Initialize from URL params or default to 'sankey'
  const [selectedVisualizationType, setSelectedVisualizationType] = useState<
    'sankey' | 'funnel' | 'side_by_side' | 'trend_line'
  >(() => {
    const vizType = searchParams.get('viz');
    if (
      vizType === 'sankey' ||
      vizType === 'funnel' ||
      vizType === 'side_by_side' ||
      vizType === 'trend_line'
    ) {
      return vizType;
    }
    return 'funnel';
  });
  const [selectedMetric, setSelectedMetric] = useState<
    'users' | 'sessions' | 'custom'
  >('users');
  const [currentPartition, setCurrentPartition] = useState('Overall');
  const [availablePartitionValues, setAvailablePartitionValues] = useState<
    string[]
  >(['Overall']);

  const normalizePartitionValue = useCallback(
    (value: unknown, fallback: string): string => {
      if (value === null || value === undefined) return fallback;
      const normalized = String(value).trim();
      return normalized === '' ? fallback : normalized;
    },
    [],
  );

  const normalizePartitionOptions = useCallback(
    (values: unknown[], fallback: string): string[] => {
      const normalizedValues = values
        .map((value) => normalizePartitionValue(value, fallback))
        .filter((value) => value !== fallback);
      return [fallback, ...new Set(normalizedValues)];
    },
    [normalizePartitionValue],
  );

  // Image fetching helpers - same approach as build page for consistency
  const constructStateKey = useCallback(
    (stateName: string, scope: string): string => {
      if (!stateName || !scope) return '';
      const [appType] = scope.split('.');
      return `mobile:${appType}:${stateName}`;
    },
    [],
  );

  const fetchStateDetails = useCallback(
    async (
      stateKey: string,
    ): Promise<
      Array<{ imageURL: string; annotation?: string; description?: string }>
    > => {
      if (!stateKey) return [];
      try {
        const response = await fetch(
          getFunnelyticsApiUrl(
            `/api/funnelytics/shared/state-details/${encodeURIComponent(stateKey)}`,
          ),
          { headers: { accept: 'application/json' }, credentials: 'include' },
        );
        if (!response.ok) return [];
        const data = await response.json();
        const images = data.state?.stateImageDetails;
        if (!Array.isArray(images)) return [];
        return images.filter((d: { imageURL?: string }) => d.imageURL);
      } catch {
        return [];
      }
    },
    [],
  );

  const filterImagesByEvent = useCallback(
    (
      images: Array<{ imageURL: string; annotation?: string }>,
      eventName: string | undefined,
    ) => {
      if (!eventName) return images;
      const filtered = images.filter((img) => {
        if (!img.annotation) return false;
        try {
          const parsed = JSON.parse(img.annotation);
          const boxes = Array.isArray(parsed) ? parsed : parsed?.boundingBoxes;
          if (!boxes) return false;
          return boxes.some(
            (b: { eventName?: string; eventProperties?: { name?: string } }) =>
              b.eventName === eventName ||
              b.eventProperties?.name === eventName,
          );
        } catch {
          return false;
        }
      });
      return filtered.length > 0 ? filtered : images;
    },
    [],
  );

  const getEventNameFromStep = useCallback(
    (step: FunnelStep, isTarget: boolean): string | undefined => {
      if (step.sourceEvents?.length && !isTarget) {
        const ev = step.sourceEvents[0];
        const name = ev.eventName;
        return ev.scope && name?.startsWith(`${ev.scope}.`)
          ? name.slice(ev.scope.length + 1)
          : name;
      }
      if (step.targetEvents?.length && isTarget) {
        const ev = step.targetEvents[0];
        const name = ev.eventName;
        return ev.scope && name?.startsWith(`${ev.scope}.`)
          ? name.slice(ev.scope.length + 1)
          : name;
      }
      return isTarget ? step.targetEventName : step.sourceEventName;
    },
    [],
  );

  const enrichFunnelStepsWithImages = useCallback(
    async (
      d3Steps: D3FunnelStep[],
      funnelSteps: FunnelStep[],
    ): Promise<D3FunnelStep[]> => {
      if (!funnelSteps?.length) return d3Steps;
      const enriched = await Promise.all(
        d3Steps.map(async (step, i) => {
          const fs = funnelSteps[Math.min(i, funnelSteps.length - 1)];
          const stepCopy = {
            ...step,
            sourceImages: [] as D3FunnelStep['sourceImages'],
            targetImages: [] as D3FunnelStep['targetImages'],
          };

          let sourceStateName: string | undefined;
          let sourceScope: string | undefined;
          if (fs.sourceEvents?.length) {
            const ev = fs.sourceEvents[0];
            sourceStateName = ev.stateName;
            sourceScope = ev.scope;
          } else {
            sourceStateName = fs.sourceStateName;
            sourceScope = fs.sourceScope;
          }
          if (sourceStateName && sourceScope) {
            const key = constructStateKey(sourceStateName, sourceScope);
            if (key) {
              const imgs = await fetchStateDetails(key);
              stepCopy.sourceImages = filterImagesByEvent(
                imgs,
                getEventNameFromStep(fs, false),
              );
            }
          }

          let targetStateName: string | undefined;
          let targetScope: string | undefined;
          if (fs.targetEvents?.length) {
            const ev = fs.targetEvents[0];
            targetStateName = ev.stateName;
            targetScope = ev.scope;
          } else {
            targetStateName = fs.targetStateName;
            targetScope = fs.targetScope;
          }
          if (targetStateName && targetScope) {
            const key = constructStateKey(targetStateName, targetScope);
            if (key) {
              const imgs = await fetchStateDetails(key);
              stepCopy.targetImages = filterImagesByEvent(
                imgs,
                getEventNameFromStep(fs, true),
              );
            }
          }
          return stepCopy;
        }),
      );
      return enriched;
    },
    [
      constructStateKey,
      fetchStateDetails,
      filterImagesByEvent,
      getEventNameFromStep,
    ],
  );

  // Trend line data states
  const [trendLineData, setTrendLineData] = useState<TrendLineResults | null>(
    null,
  );
  const [originalTrendLineData, setOriginalTrendLineData] =
    useState<TrendLineResults | null>(null); // Store original for reset
  const [hasTrendLineData, setHasTrendLineData] = useState(false);
  // Trend line filter states
  const [trendGranularity, setTrendGranularity] = useState<
    'daily' | 'weekly' | 'monthly' | 'yearly'
  >('daily');
  const [trendSelectedPartitions, setTrendSelectedPartitions] = useState<
    string[]
  >([]); // Multi-select
  const [selectedTrendPairs, setSelectedTrendPairs] = useState<string[]>([]);

  // Custom metric configuration
  const [customMetricLabel, setCustomMetricLabel] = useState<string>('');
  const [customMetricExpression, setCustomMetricExpression] =
    useState<string>('');

  // Debug query states
  const [showDebugQueries, setShowDebugQueries] = useState(false);
  const [debugQueryHtml, setDebugQueryHtml] = useState<string>('');
  const [isFetchingDebug, setIsFetchingDebug] = useState(false);
  const [analysisResultsExpanded, setAnalysisResultsExpanded] = useState(false);
  const baseDataTableRef = useRef<HTMLDivElement>(null);

  // Publishing details bar state
  const [isPublishingDetailsExpanded, setIsPublishingDetailsExpanded] =
    useState(false);

  // AI chat states
  const [chatMessages, setChatMessages] = useState<
    { role: 'user' | 'assistant'; content: string }[]
  >([]);
  const [chatInput, setChatInput] = useState('');
  const [chatLoading, setChatLoading] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);
  const [seededInitialInsight, setSeededInitialInsight] = useState(false);

  useEffect(() => {
    getUserInfo()
      .then((userInfo) => {
        if (userInfo.authenticated) setCurrentUsername(userInfo.username || '');
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    const controller = new AbortController();

    const fetchSharedAnalysis = async () => {
      if (!shareToken) {
        setError('Missing share token.');
        setIsLoading(false);
        return;
      }

      try {
        setIsLoading(true);
        setError(null);

        const response = await funnelyticsGet(
          `/api/funnelytics/shared/${shareToken}`,
          {
            signal: controller.signal,
          },
        );

        if (!response.ok) {
          // ADW-9711: Handle 401 Unauthorized - redirect to login
          if (response.status === 401) {
            const currentUrl = encodeURIComponent(window.location.pathname);
            window.location.href = `/login?redirectTo=${currentUrl}`;
            return;
          }
          if (response.status === 404) {
            throw new Error(
              'The shared funnel could not be found. The link may be incorrect or has expired.',
            );
          }
          if (response.status === 410) {
            throw new Error(
              'This shared funnel has expired. Ask the owner to publish it again.',
            );
          }
          if (response.status === 403) {
            throw new Error('This funnel is not publicly accessible.');
          }

          const errorText = await response.text();
          throw new Error(
            `Failed to load shared funnel (${response.status}): ${errorText.slice(0, 200)}`,
          );
        }

        const data: SharedAnalysisResponse = await response.json();
        if (!data?.success || !data.analysis) {
          throw new Error(
            'Received an unexpected response when loading this funnel.',
          );
        }

        console.log(
          '📈 RAW RESPONSE from backend:',
          data.analysis.trend_line_results,
        );
        console.log(
          '📈 Type of trend_line_results:',
          typeof data.analysis.trend_line_results,
        );

        // Parse query_results if it's a JSON string (from database storage)
        if (
          data.analysis.query_results &&
          typeof data.analysis.query_results === 'string'
        ) {
          try {
            data.analysis.query_results = JSON.parse(
              data.analysis.query_results,
            );
            console.log(
              'Parsed query_results on initial load:',
              data.analysis.query_results,
            );
          } catch (e) {
            console.error('Failed to parse query_results on initial load:', e);
            data.analysis.query_results = [];
          }
        }

        // Parse trend_line_results if it's a JSON string (from database storage)
        if (
          data.analysis.trend_line_results &&
          typeof data.analysis.trend_line_results === 'string'
        ) {
          try {
            data.analysis.trend_line_results = JSON.parse(
              data.analysis.trend_line_results,
            );
            console.log(
              '✅ Parsed trend_line_results on initial load:',
              data.analysis.trend_line_results,
            );
          } catch (e) {
            console.error(
              'Failed to parse trend_line_results on initial load:',
              e,
            );
            data.analysis.trend_line_results = null;
          }
        }

        console.log(
          '📈 FINAL trend_line_results after parsing:',
          data.analysis.trend_line_results,
        );

        setAnalysisData(data);
      } catch (err) {
        if (controller.signal.aborted) return;
        console.error('Error fetching shared funnel:', err);
        setError(
          err instanceof Error ? err.message : 'Failed to load shared funnel.',
        );
      } finally {
        if (!controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    };

    fetchSharedAnalysis();

    return () => controller.abort();
  }, [shareToken]);

  // Initialize date range and visualization type from analysis
  useEffect(() => {
    if (analysisData?.analysis) {
      const dateRange = analysisData.analysis.date_range;
      if (dateRange) {
        setCustomStartDate(dateRange.start_date || '');
        setCustomEndDate(dateRange.end_date || '');
      }

      // Always default to funnel on shared page, regardless of saved viz type
      setSelectedVisualizationType('funnel');
      setSelectedMetric(
        (analysisData.analysis.metric_type || 'users') as
          | 'users'
          | 'sessions'
          | 'custom',
      );

      // Load custom metric configuration from filters if present
      if (analysisData.analysis.filters) {
        if (analysisData.analysis.filters.custom_metric_expression) {
          setCustomMetricExpression(
            analysisData.analysis.filters.custom_metric_expression,
          );
          console.log(
            '📊 Shared: Loaded custom metric expression:',
            analysisData.analysis.filters.custom_metric_expression,
          );
        }
        if (analysisData.analysis.filters.custom_metric_label) {
          setCustomMetricLabel(
            analysisData.analysis.filters.custom_metric_label,
          );
          console.log(
            '📊 Shared: Loaded custom metric label:',
            analysisData.analysis.filters.custom_metric_label,
          );
        }
      }

      // Extract partition values from query results
      // Parse query_results if it's a JSON string
      let queryResults = analysisData.analysis.query_results;
      if (typeof queryResults === 'string') {
        try {
          queryResults = JSON.parse(queryResults);
        } catch (e) {
          console.error('Failed to parse query_results:', e);
          queryResults = [];
        }
      }

      if (
        queryResults &&
        Array.isArray(queryResults) &&
        queryResults.length > 0
      ) {
        const partitions = normalizePartitionOptions(
          queryResults.map((row: any) => row.partition_value),
          'Overall',
        );
        setAvailablePartitionValues(partitions);
      }

      // Load trend line results if available
      console.log(
        '📈 Processing analysisData.analysis.trend_line_results:',
        analysisData.analysis.trend_line_results,
      );
      if (analysisData.analysis.trend_line_results) {
        const trendResults = analysisData.analysis.trend_line_results;
        console.log(
          '📈 Trend results data_points:',
          trendResults.data_points?.length,
        );
        console.log(
          '📈 Trend results pair_summaries:',
          trendResults.pair_summaries?.length,
        );
        setTrendLineData(trendResults);
        setOriginalTrendLineData(trendResults); // Store original for reset
        setHasTrendLineData(
          trendResults.data_points && trendResults.data_points.length > 0,
        );
        console.log(
          '📈 hasTrendLineData set to:',
          trendResults.data_points && trendResults.data_points.length > 0,
        );
        // Auto-select all pairs
        if (
          trendResults.pair_summaries &&
          trendResults.pair_summaries.length > 0
        ) {
          setSelectedTrendPairs(
            trendResults.pair_summaries.map(
              (s: TrendLinePairSummary) => s.pair_id,
            ),
          );
        }
        console.log(
          '📈 Loaded trend line results:',
          trendResults.data_points?.length,
          'data points',
        );
        console.log(
          '📈 Available countries from trend data:',
          trendResults.available_countries ||
            trendResults.available_partition_values,
        );
      } else {
        // No trend_line_results - clear all trend line state to prevent showing stale data
        console.log(
          '📈 Shared: No trend_line_results found - clearing all trend line state',
        );
        setTrendLineData(null);
        setOriginalTrendLineData(null);
        setHasTrendLineData(false);
        setSelectedTrendPairs([]);
      }
    }
  }, [analysisData]);

  // Always load enriched screenshot steps regardless of selected chart type
  useEffect(() => {
    const funnelSteps = analysisData?.analysis?.funnel_steps;
    if (!funnelSteps?.length) {
      setEnrichedScreenshotSteps(null);
      return;
    }
    const basicSteps: FunnelStepForScreenshots[] = funnelSteps.map(
      (fs: any, i: number) => {
        const sourceEventName =
          fs.sourceEvents?.[0]?.eventName || fs.sourceEventName || '';
        const sourceStateName =
          fs.sourceEvents?.[0]?.stateName || fs.sourceStateName || '';
        const scope = fs.sourceEvents?.[0]?.scope || fs.sourceScope || '';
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
            fs.sourceEvents?.[0]?.eventWhere || fs.sourceEventWhere || '',
          sourceEventParam: fs.sourceEventParam || '',
          targetStateName:
            fs.targetEvents?.[0]?.stateName || fs.targetStateName || '',
          targetEventName:
            fs.targetEvents?.[0]?.eventName || fs.targetEventName || '',
          targetEventWhere:
            fs.targetEvents?.[0]?.eventWhere || fs.targetEventWhere || '',
          targetEventParam: fs.targetEventParam || '',
          sourceImages: [],
          targetImages: [],
        };
      },
    );
    // Show placeholder cards immediately, then update with images when ready
    setEnrichedScreenshotSteps(basicSteps);
    const d3Placeholders: D3FunnelStep[] = basicSteps.map((s) => ({
      id: s.id,
      label: s.label,
      value: 0,
    }));
    enrichFunnelStepsWithImages(d3Placeholders, funnelSteps)
      .then((enriched) =>
        setEnrichedScreenshotSteps(
          basicSteps.map((s, i) => ({
            ...s,
            sourceImages: enriched[i]?.sourceImages || [],
            targetImages: enriched[i]?.targetImages || [],
          })),
        ),
      )
      .catch(() => {});
  }, [analysisData, enrichFunnelStepsWithImages]);

  // Seed chat with initial AI insights once
  useEffect(() => {
    if (
      !seededInitialInsight &&
      analysisData?.analysis?.ai_insights &&
      chatMessages.length === 0
    ) {
      setChatMessages([
        { role: 'assistant', content: analysisData.analysis.ai_insights },
      ]);
      setSeededInitialInsight(true);
    }
  }, [
    analysisData?.analysis?.ai_insights,
    seededInitialInsight,
    chatMessages.length,
  ]);

  // Fetch D3 visualization data after analysis data is loaded
  useEffect(() => {
    if (!analysisData) return;

    const fetchD3Visualization = async () => {
      setIsLoadingVisualization(true);
      setVisualizationError(null);

      try {
        const { analysis } = analysisData;

        // Prepare request payload matching backend expectations
        let parsedQueryResults = analysis.query_results || [];

        // Double-check it's an array
        if (!Array.isArray(parsedQueryResults)) {
          console.warn(
            'query_results is not an array, attempting to parse:',
            typeof parsedQueryResults,
          );
          if (typeof parsedQueryResults === 'string') {
            try {
              parsedQueryResults = JSON.parse(parsedQueryResults);
            } catch (e) {
              console.error(
                'Failed to parse query_results for visualization:',
                e,
              );
              parsedQueryResults = [];
            }
          } else {
            console.error(
              'query_results is neither array nor string:',
              parsedQueryResults,
            );
            parsedQueryResults = [];
          }
        }

        console.log(
          'Query results type:',
          typeof parsedQueryResults,
          'Is array:',
          Array.isArray(parsedQueryResults),
          'Length:',
          parsedQueryResults.length,
        );

        // Validate that we have data to visualize
        if (
          !Array.isArray(parsedQueryResults) ||
          parsedQueryResults.length === 0
        ) {
          console.error('No query results available for visualization');
          setVisualizationError('No data available for visualization');
          setIsLoadingVisualization(false);
          return;
        }

        const requestPayload = {
          analysis_id: analysis.id,
          visualization_type: analysis.visualization_type || 'funnel',
          metric_type: analysis.metric_type || 'users',
          current_partition: analysis.current_partition || 'Overall',
          query_results: parsedQueryResults,
          custom_metric_label: null,
          useD3Format: true,
          funnelSteps: analysis.funnel_steps || null,
        };

        console.log('🎨 Fetching D3 visualization with payload:', {
          analysis_id: requestPayload.analysis_id,
          visualization_type: requestPayload.visualization_type,
          metric_type: requestPayload.metric_type,
          query_results_count: parsedQueryResults.length,
        });

        const response = await funnelyticsPost(
          '/api/funnelytics/generate-shared-visualization',
          requestPayload,
        );

        console.log('D3 Visualization API response status:', response.status);

        if (!response.ok) {
          const errorText = await response.text();
          console.error('D3 Visualization API error:', errorText);
          throw new Error(
            `Failed to load visualization (${response.status}): ${errorText}`,
          );
        }

        const data = await response.json();
        console.log('🎨 D3 Visualization API response:', {
          success: data.success,
          hasD3Data: !!data.d3_data,
          vizType: data.visualization_type,
        });

        if (data.success && data.d3_data) {
          const vizType = data.visualization_type || 'funnel';
          const funnelSteps = analysis.funnel_steps || [];

          if (vizType === 'side_by_side') {
            // Handle side-by-side data - enrich funnel steps with images (same as build page)
            const sideBySideData = data.d3_data;
            const leftData = sideBySideData.left;
            const rightData = sideBySideData.right;
            const leftEnriched =
              leftData?.steps && funnelSteps.length > 0
                ? {
                    ...leftData,
                    steps: await enrichFunnelStepsWithImages(
                      leftData.steps,
                      funnelSteps,
                    ),
                  }
                : leftData;
            const rightEnriched =
              rightData?.steps && funnelSteps.length > 0
                ? {
                    ...rightData,
                    steps: await enrichFunnelStepsWithImages(
                      rightData.steps,
                      funnelSteps,
                    ),
                  }
                : rightData;
            setLeftD3Data(leftEnriched);
            setRightD3Data(rightEnriched);
            setLeftPartition(sideBySideData.left_partition || 'Overall');
            setRightPartition(sideBySideData.right_partition || 'Overall');
            setLeftChartType(sideBySideData.chart_types?.left || 'sankey');
            setRightChartType(sideBySideData.chart_types?.right || 'funnel');
            console.log('🎨 Set side-by-side D3 data (with enriched images)');
          } else if (vizType === 'sankey') {
            setD3SankeyData(data.d3_data as D3SankeyData);
            setD3FunnelData(null);
            console.log(
              '🎨 Set D3 Sankey data with',
              data.d3_data.nodes?.length,
              'nodes',
            );
            // Background-fetch funnel data so the screenshot panel shows the full
            // API-expanded step list (N+1 bars) even while displaying sankey.
            (async () => {
              try {
                const funnelResp = await funnelyticsPost(
                  '/api/funnelytics/generate-shared-visualization',
                  { ...requestPayload, visualization_type: 'funnel' },
                );
                if (funnelResp.ok) {
                  const funnelJson = await funnelResp.json();
                  if (funnelJson.success && funnelJson.d3_data) {
                    const fd = funnelJson.d3_data as D3FunnelData;
                    const enrichedSteps =
                      fd.steps && funnelSteps.length > 0
                        ? await enrichFunnelStepsWithImages(
                            fd.steps,
                            funnelSteps,
                          )
                        : fd.steps;
                    setD3FunnelData({ ...fd, steps: enrichedSteps || [] });
                  }
                }
              } catch (e) {
                console.warn(
                  'Background funnel fetch for screenshot panel failed:',
                  e,
                );
              }
            })();
          } else if (vizType === 'funnel') {
            const funnelData = data.d3_data as D3FunnelData;
            const enrichedSteps =
              funnelData.steps && funnelSteps.length > 0
                ? await enrichFunnelStepsWithImages(
                    funnelData.steps,
                    funnelSteps,
                  )
                : funnelData.steps;
            setD3FunnelData({ ...funnelData, steps: enrichedSteps || [] });
            setD3SankeyData(null);
            console.log(
              '🎨 Set D3 Funnel data with',
              enrichedSteps?.length,
              'steps (enriched with images)',
            );
          }
        } else {
          console.error('Invalid D3 visualization response:', data);
          throw new Error(data.error || 'Invalid visualization data received');
        }
      } catch (err) {
        console.error('Error fetching D3 visualization:', err);
        setVisualizationError(
          err instanceof Error ? err.message : 'Failed to load visualization',
        );
      } finally {
        setIsLoadingVisualization(false);
      }
    };

    fetchD3Visualization();
  }, [analysisData, enrichFunnelStepsWithImages]);

  const handleCloneToBuilder = useCallback(() => {
    if (!analysisData) return;

    try {
      // Use shared helper with default options (adds "Copy of " prefix)
      const analysisState = buildCloneAnalysisState(analysisData.analysis);

      // Debug logging for date extraction
      console.log('🔍 Clone analysis - date extraction:', {
        date_range: analysisData.analysis.date_range,
        filters: analysisData.analysis.filters,
        queryParams: analysisState.queryParams,
      });

      // Store all three localStorage items that the build page expects
      // 1. loadAnalysisParams - Contains queryParams with dates (most important for form fields)
      localStorage.setItem(
        'loadAnalysisParams',
        JSON.stringify(analysisState.queryParams),
      );
      // 2. loadAnalysisName - The query name
      localStorage.setItem('loadAnalysisName', analysisState.queryName);
      // 3. loadAnalysisState - Full state for complete restoration
      localStorage.setItem('loadAnalysisState', JSON.stringify(analysisState));

      console.log('📤 Saved to localStorage:', {
        queryParams: analysisState.queryParams,
        queryName: analysisState.queryName,
        dates: {
          startDate: analysisState.queryParams.startDate,
          endDate: analysisState.queryParams.endDate,
        },
        tableConfig: {
          selectedTable: analysisState.queryParams.selectedTable,
          hasCustomTableConfig: !!analysisState.queryParams.customTableConfig,
          customTableConfig: analysisState.queryParams.customTableConfig,
        },
        metricConfig: {
          metric: analysisState.queryParams.metric,
          partition: analysisState.queryParams.partition,
          hasCustomMetric: !!analysisState.queryParams.customMetricExpression,
        },
      });

      navigate('/funnelytics/build?load=shared&mode=edit');
    } catch (err) {
      console.error('Failed to clone funnel:', err);
      setError(
        err instanceof Error
          ? err.message
          : 'Failed to clone this funnel. Please try again.',
      );
    }
  }, [analysisData, navigate]);

  const handleEditPublishedFunnel = useCallback(() => {
    if (!analysisData) return;

    try {
      const analysisState = buildCloneAnalysisState(analysisData.analysis);

      localStorage.setItem(
        'loadAnalysisParams',
        JSON.stringify(analysisState.queryParams),
      );
      localStorage.setItem('loadAnalysisName', analysisState.queryName);
      localStorage.setItem('loadAnalysisState', JSON.stringify(analysisState));
      localStorage.setItem(
        'editPublishedAnalysisId',
        analysisData.analysis.id.toString(),
      );

      navigate(`${FUNNELYTICS_PATH}/build?load=shared&mode=edit-published`);
    } catch (err) {
      console.error('Failed to load funnel for edit:', err);
      setError(
        err instanceof Error
          ? err.message
          : 'Failed to load this funnel for editing. Please try again.',
      );
    }
  }, [analysisData, navigate]);

  const saveFunnelName = useCallback(async () => {
    if (!analysisData || !editingNameValue.trim()) return;

    setIsSavingName(true);
    try {
      const response = await funnelyticsPost(
        '/api/funnelytics/update-query-name',
        {
          analysis_id: analysisData.analysis.id.toString(),
          query_name: editingNameValue.trim(),
        },
      );

      if (!response.ok) throw new Error('Failed to save name');

      // Update local state so the title reflects the new name immediately
      setAnalysisData((prev) =>
        prev
          ? {
              ...prev,
              analysis: {
                ...prev.analysis,
                query_name: editingNameValue.trim(),
              },
            }
          : prev,
      );
      setIsEditingName(false);
    } catch (err) {
      console.error('Failed to save funnel name:', err);
    } finally {
      setIsSavingName(false);
    }
  }, [analysisData, editingNameValue]);

  const handleCertifyFunnel = useCallback(async () => {
    if (!analysisData?.analysis) return;

    // Validate PA PIC is provided (required field)
    if (!certifyPaPic.trim()) {
      alert('PA PIC is required for certification');
      return;
    }

    setIsCertifying(true);

    try {
      const response = await funnelyticsPost(
        '/api/funnelytics/certify-funnel',
        {
          analysis_id: analysisData.analysis.id.toString(),
          pm_pic: certifyPmPic.trim() || null,
          design_pic: certifyDesignPic.trim() || null,
          pa_pic: certifyPaPic.trim(),
        },
      );

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || 'Failed to certify funnel');
      }

      const data = await response.json();

      if (data.success) {
        // Update the analysis data with certification info
        setAnalysisData((prev) => {
          if (!prev) return prev;
          return {
            ...prev,
            analysis: {
              ...prev.analysis,
              is_certified: true,
              certified_at: data.certified_at,
              certified_by: data.certified_by,
              pm_pic: data.pm_pic,
              design_pic: data.design_pic,
              pa_pic: data.pa_pic,
            },
          };
        });

        // Close modal and reset form
        setIsCertifyModalOpen(false);
        setCertifyPmPic('');
        setCertifyDesignPic('');
        setCertifyPaPic('');

        alert('Funnel certified successfully!');
      } else {
        throw new Error('Failed to certify funnel');
      }
    } catch (err) {
      console.error('Error certifying funnel:', err);
      alert(
        `Failed to certify funnel: ${err instanceof Error ? err.message : 'Unknown error'}`,
      );
    } finally {
      setIsCertifying(false);
    }
  }, [analysisData, certifyPaPic, certifyPmPic, certifyDesignPic]);

  const handleRerunAnalysis = useCallback(async () => {
    if (!analysisData?.analysis || !customStartDate || !customEndDate) return;

    console.log('🔄 Starting rerun analysis:', {
      original_date_range: analysisData.analysis.date_range,
      new_date_range: { start_date: customStartDate, end_date: customEndDate },
      original_query_results_length:
        analysisData.analysis.query_results?.length,
      has_trend_line_data: !!analysisData.analysis.trend_line_results,
    });

    try {
      setIsRerunning(true);
      setError(null);

      const response = await funnelyticsPost('/api/funnelytics/shared/rerun', {
        share_token: shareToken,
        start_date: customStartDate,
        end_date: customEndDate,
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || 'Failed to re-run analysis');
      }

      const rerunData = await response.json();

      console.log('📊 Rerun response received:', {
        success: rerunData.success,
        is_rerun: rerunData.is_rerun,
        raw_query_results_length: rerunData.raw_query_results?.length,
        funnel_steps_length: rerunData.funnel_steps?.length,
        metric_type: rerunData.metric_type,
        new_date_range: rerunData.new_date_range,
      });

      // Store the rerun results
      setRerunResults(rerunData);
      setShowingRerunResults(true);

      // Validate that we have query results before generating visualization
      if (
        !rerunData.raw_query_results ||
        rerunData.raw_query_results.length === 0
      ) {
        console.warn('⚠️ No query results returned from rerun');
        setVisualizationError('No data returned for the selected date range');
        setIsRerunning(false);
        return;
      }

      // Regenerate visualization with new results
      const tempAnalysis = {
        ...analysisData.analysis,
        query_results: rerunData.raw_query_results,
        date_range: rerunData.new_date_range,
        filters: rerunData.filters,
      };

      await generateNewVisualization(tempAnalysis);
    } catch (err) {
      console.error('Error re-running analysis:', err);
      setError(
        err instanceof Error ? err.message : 'Failed to re-run analysis',
      );
      setShowingRerunResults(false);
      setRerunResults(null);
    } finally {
      setIsRerunning(false);
    }
  }, [analysisData, shareToken, customStartDate, customEndDate]);

  // Separate handler for updating trend line data
  const handleUpdateTrendLine = useCallback(async () => {
    if (!analysisData?.analysis || !customStartDate || !customEndDate) return;

    console.log('📈 Updating trend line data for new date range...');

    try {
      setIsUpdatingTrendLine(true);
      setError(null);

      // Use rerun filters if available, otherwise use original
      const currentFilters =
        showingRerunResults && rerunResults
          ? rerunResults.filters
          : analysisData.analysis.filters;

      const currentFunnelSteps =
        showingRerunResults && rerunResults
          ? rerunResults.funnel_steps
          : analysisData.analysis.funnel_steps;

      const currentMetricType =
        showingRerunResults && rerunResults
          ? rerunResults.metric_type
          : analysisData.analysis.metric_type;

      // Extract table_config from filters
      const tableConfig = currentFilters?.table_config;

      // Prepare trend line query request
      const trendLineRequest = {
        start_date: customStartDate,
        end_date: customEndDate,
        funnel_steps: currentFunnelSteps,
        granularity: 'daily', // Always fetch daily data, frontend will aggregate
        metric: currentMetricType || 'users',
        partition: currentFilters?.partition_type || 'country',
        table_config: tableConfig,
        country_code: currentFilters?.country_code,
        city_names: currentFilters?.city_names,
        ost_type: currentFilters?.ost_type,
      };

      console.log('📈 Trend line request:', {
        date_range: `${customStartDate} to ${customEndDate}`,
        funnel_steps_count: currentFunnelSteps?.length,
        metric: trendLineRequest.metric,
        partition: trendLineRequest.partition,
      });

      const trendResponse = await funnelyticsPost(
        '/api/funnelytics/execute-trend-query',
        trendLineRequest,
      );

      if (!trendResponse.ok) {
        const errorData = await trendResponse.json();
        console.error('Failed to fetch trend line data:', errorData);
        throw new Error(
          errorData.message ||
            errorData.detail ||
            'Failed to update trend line data',
        );
      }

      const trendData = await trendResponse.json();

      console.log('📈 Trend line response:', {
        success: trendData.success,
        error: trendData.error,
        message: trendData.message,
        data_points_count: trendData.data_points?.length,
        pair_summaries_count: trendData.pair_summaries?.length,
        available_partition_values: trendData.available_partition_values,
      });

      if (trendData.success && trendData.data_points) {
        console.log(
          '✅ Successfully fetched updated trend line data:',
          trendData.data_points?.length,
          'data points',
        );

        // Construct the TrendLineResults object from the API response
        const trendLineResults: TrendLineResults = {
          data_points: trendData.data_points,
          pair_summaries: trendData.pair_summaries || [],
          available_partition_values: trendData.available_partition_values,
          granularity: trendData.granularity || 'daily',
          date_range: trendData.date_range,
          metric_type: trendData.metric_type || currentMetricType || 'users',
          generated_at: new Date().toISOString(),
        };

        setTrendLineData(trendLineResults);
        setHasTrendLineData(
          trendData.data_points && trendData.data_points.length > 0,
        );

        // Auto-select all pairs
        if (trendData.pair_summaries && trendData.pair_summaries.length > 0) {
          setSelectedTrendPairs(
            trendData.pair_summaries.map(
              (s: TrendLinePairSummary) => s.pair_id,
            ),
          );
        }
      } else {
        const errorMsg =
          trendData.message || trendData.error || 'No data returned';
        console.warn(
          '⚠️ Trend line query returned no data or failed:',
          errorMsg,
        );
        throw new Error(errorMsg);
      }
    } catch (err) {
      console.error('Error updating trend line data:', err);
      setError(
        err instanceof Error ? err.message : 'Failed to update trend line data',
      );
    } finally {
      setIsUpdatingTrendLine(false);
    }
  }, [
    analysisData,
    showingRerunResults,
    rerunResults,
    customStartDate,
    customEndDate,
  ]);

  const fetchDebugQueries = useCallback(async () => {
    if (!analysisData?.analysis) return;

    // Toggle debug view
    if (showDebugQueries) {
      setShowDebugQueries(false);
      return;
    }

    setIsFetchingDebug(true);

    try {
      // Use rerun data if available, otherwise use original analysis
      const currentAnalysis =
        showingRerunResults && rerunResults
          ? {
              ...analysisData.analysis,
              filters: rerunResults.filters,
              date_range: rerunResults.new_date_range,
              funnel_steps: rerunResults.funnel_steps,
              metric_type: rerunResults.metric_type,
            }
          : analysisData.analysis;

      // If we have rerun results with query_executed, use it directly
      // The query is already HTML-escaped from the backend, so we can use it directly
      if (showingRerunResults && rerunResults?.query_executed) {
        const queryHtml = `<div class="p-4 bg-gray-50 dark:bg-gray-900 rounded-lg">
          <h4 class="font-semibold mb-2 text-gray-900 dark:text-gray-100">Executed SQL Query:</h4>
          <pre class="bg-gray-100 dark:bg-gray-800 text-gray-900 dark:text-gray-100 p-4 rounded overflow-x-auto overflow-y-auto text-xs" style="max-height: 400px;"><code>${rerunResults.query_executed}</code></pre>
          <div class="mt-2">
            <button class="px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-800 text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors" onclick="navigator.clipboard.writeText(\`${rerunResults.query_executed}\`)">
              <i class="fas fa-copy mr-1"></i>Copy Query
            </button>
          </div>
        </div>`;
        setDebugQueryHtml(queryHtml);
        setShowDebugQueries(true);
        setAnalysisResultsExpanded(true);
        setIsFetchingDebug(false);
        setTimeout(
          () =>
            baseDataTableRef.current?.scrollIntoView({
              behavior: 'smooth',
              block: 'start',
            }),
          50,
        );
        return;
      }

      const filters = currentAnalysis.filters || {};
      const dateRange = currentAnalysis.date_range || {};

      // Extract dates
      const startDate = dateRange.start_date || filters.start_date || '';
      const endDate = dateRange.end_date || filters.end_date || '';

      // Extract filters
      const countryCode = filters.country_code || filters.country_codes || [];
      const cityNames = filters.city_names || filters.city_name || [];
      const osType = filters.ost_type || filters.os_types || [];

      // Extract partition, metric, and custom metric configuration
      const partition = filters.partition_type || 'country';
      const metric = currentAnalysis.metric_type || 'users';
      const customMetricExpression = filters.custom_metric_expression;
      const customMetricLabel = filters.custom_metric_label;

      // Extract table config (BYOQ support)
      const tableConfig = filters.table_config;

      // Build debug query payload using shared helper
      const requestPayload = buildDebugQueryPayload({
        startDate,
        endDate,
        funnelSteps: currentAnalysis.funnel_steps,
        countryCode,
        cityNames,
        ostType: osType,
        analysisPrompt: filters.analysis_prompt || '',
        partition,
        metric: metric as 'users' | 'sessions' | 'custom',
        customMetricExpression,
        customMetricLabel,
        tableConfig,
      });

      console.log('🔍 Fetching debug queries with payload:', requestPayload);

      const response = await funnelyticsPost(
        '/api/funnelytics/debug-queries',
        requestPayload,
      );

      if (!response.ok) {
        const errorData = await response
          .json()
          .catch(() => ({ detail: 'Unknown error' }));
        throw new Error(errorData.detail || `HTTP ${response.status}`);
      }

      const debugData = await response.json();

      // Display debug information
      setDebugQueryHtml(
        debugData.debug_html || '<p>No debug information available</p>',
      );
      setShowDebugQueries(true);
      setAnalysisResultsExpanded(true);
      setTimeout(
        () =>
          baseDataTableRef.current?.scrollIntoView({
            behavior: 'smooth',
            block: 'start',
          }),
        50,
      );

      console.log('✅ Debug queries fetched successfully');
    } catch (err) {
      console.error('❌ Error fetching debug queries:', err);
      setDebugQueryHtml(
        `<div class="text-red-600">Error fetching debug queries: ${err instanceof Error ? err.message : 'Unknown error'}</div>`,
      );
      setShowDebugQueries(true);
      setAnalysisResultsExpanded(true);
      setTimeout(
        () =>
          baseDataTableRef.current?.scrollIntoView({
            behavior: 'smooth',
            block: 'start',
          }),
        50,
      );
    } finally {
      setIsFetchingDebug(false);
    }
  }, [analysisData, showDebugQueries, showingRerunResults, rerunResults]);

  // Send chat message to backend (shared chat endpoint)
  const handleSendChat = useCallback(async () => {
    if (!chatInput.trim() || !shareToken || !analysisData?.analysis) return;

    const nextMessages = [
      ...chatMessages,
      { role: 'user' as const, content: chatInput.trim() },
    ];
    setChatMessages(nextMessages);
    setChatInput('');
    setChatLoading(true);
    setChatError(null);

    try {
      const response = await funnelyticsPost('/api/funnelytics/shared/chat', {
        share_token: shareToken,
        messages: nextMessages,
      });

      if (!response.ok) {
        const errorText = await response.text();
        throw new Error(errorText || 'Failed to get AI response');
      }

      const data = await response.json();
      const aiReply =
        data.answer || data.insights || 'AI did not return a response.';
      setChatMessages([
        ...nextMessages,
        { role: 'assistant', content: aiReply },
      ]);
    } catch (err) {
      setChatError(
        err instanceof Error ? err.message : 'Failed to reach AI chat',
      );
      setChatMessages(nextMessages);
    } finally {
      setChatLoading(false);
    }
  }, [chatInput, chatMessages, shareToken, analysisData]);

  const generateNewVisualization = useCallback(
    async (
      analysis: any,
      vizType?: string,
      metricType?: string,
      partitionValue?: string,
      customLabel?: string,
      sideBySideOptions?: {
        leftPartition?: string;
        rightPartition?: string;
        chartTypes?: { left: string; right: string };
      },
    ) => {
      setIsLoadingVisualization(true);
      setVisualizationError(null);

      try {
        // Parse query_results if it's a JSON string
        let parsedQueryResults = analysis.query_results;
        if (typeof parsedQueryResults === 'string') {
          try {
            parsedQueryResults = JSON.parse(parsedQueryResults);
          } catch (e) {
            console.error(
              'Failed to parse query_results for new visualization:',
              e,
            );
            parsedQueryResults = [];
          }
        }

        // Use provided custom label, or fall back to state
        const labelToUse =
          customLabel !== undefined ? customLabel : customMetricLabel;
        const metric = metricType || selectedMetric;
        const vizTypeToUse = vizType || selectedVisualizationType;

        // Build request payload
        const requestPayload: Record<string, any> = {
          analysis_id: analysis.id,
          visualization_type: vizTypeToUse,
          metric_type: metric,
          current_partition: partitionValue || currentPartition || 'Overall',
          query_results: parsedQueryResults,
          custom_metric_label: metric === 'custom' ? labelToUse : undefined,
          useD3Format: true,
          funnelSteps: analysis.funnel_steps || null,
        };

        // Add side-by-side specific parameters
        if (vizTypeToUse === 'side_by_side' && sideBySideOptions) {
          requestPayload.left_partition =
            sideBySideOptions.leftPartition || leftPartition;
          requestPayload.right_partition =
            sideBySideOptions.rightPartition || rightPartition;
          requestPayload.chart_types = sideBySideOptions.chartTypes || {
            left: leftChartType,
            right: rightChartType,
          };
        } else if (vizTypeToUse === 'side_by_side') {
          // Use current state values if no options provided
          requestPayload.left_partition = leftPartition;
          requestPayload.right_partition = rightPartition;
          requestPayload.chart_types = {
            left: leftChartType,
            right: rightChartType,
          };
        }

        console.log('📊 Generating visualization with payload:', {
          analysis_id: requestPayload.analysis_id,
          visualization_type: requestPayload.visualization_type,
          metric_type: requestPayload.metric_type,
          current_partition: requestPayload.current_partition,
          query_results_length: parsedQueryResults?.length,
          query_results_sample: parsedQueryResults?.[0],
        });

        const response = await funnelyticsPost(
          '/api/funnelytics/generate-shared-visualization',
          requestPayload,
        );

        if (!response.ok) {
          throw new Error('Failed to generate visualization');
        }

        const data = await response.json();

        console.log('📊 Visualization response:', {
          success: data.success,
          hasD3Data: !!data.d3_data,
          error: data.error,
          vizType: vizTypeToUse,
          queryResultsLength: parsedQueryResults?.length,
        });

        if (data.success && data.d3_data) {
          const funnelSteps = analysis.funnel_steps || [];
          if (vizTypeToUse === 'side_by_side') {
            // Handle side-by-side data - enrich funnel steps with images (same as build page)
            const sideBySideData = data.d3_data;
            const leftData = sideBySideData.left;
            const rightData = sideBySideData.right;
            const leftEnriched =
              leftData?.steps && funnelSteps.length > 0
                ? {
                    ...leftData,
                    steps: await enrichFunnelStepsWithImages(
                      leftData.steps,
                      funnelSteps,
                    ),
                  }
                : leftData;
            const rightEnriched =
              rightData?.steps && funnelSteps.length > 0
                ? {
                    ...rightData,
                    steps: await enrichFunnelStepsWithImages(
                      rightData.steps,
                      funnelSteps,
                    ),
                  }
                : rightData;
            setLeftD3Data(leftEnriched);
            setRightD3Data(rightEnriched);
            setLeftPartition(sideBySideData.left_partition || 'Overall');
            setRightPartition(sideBySideData.right_partition || 'Overall');
            setLeftChartType(sideBySideData.chart_types?.left || 'sankey');
            setRightChartType(sideBySideData.chart_types?.right || 'funnel');
          } else if (vizTypeToUse === 'sankey') {
            setD3SankeyData(data.d3_data as D3SankeyData);
            setD3FunnelData(null);
            // Background-fetch funnel data so cachedFunnelSteps (and thus the screenshot
            // panel) gets the full API-expanded step list even while displaying sankey.
            (async () => {
              try {
                const funnelPayload = {
                  ...requestPayload,
                  visualization_type: 'funnel',
                };
                const funnelResp = await funnelyticsPost(
                  '/api/funnelytics/generate-shared-visualization',
                  funnelPayload,
                );
                if (funnelResp.ok) {
                  const funnelJson = await funnelResp.json();
                  if (funnelJson.success && funnelJson.d3_data) {
                    const fd = funnelJson.d3_data as D3FunnelData;
                    const enrichedSteps =
                      fd.steps && funnelSteps.length > 0
                        ? await enrichFunnelStepsWithImages(
                            fd.steps,
                            funnelSteps,
                          )
                        : fd.steps;
                    setD3FunnelData({ ...fd, steps: enrichedSteps || [] });
                  }
                }
              } catch (e) {
                console.warn(
                  'Background funnel fetch for screenshot panel failed:',
                  e,
                );
              }
            })();
          } else if (vizTypeToUse === 'funnel') {
            const funnelData = data.d3_data as D3FunnelData;
            const enrichedSteps =
              funnelData.steps && funnelSteps.length > 0
                ? await enrichFunnelStepsWithImages(
                    funnelData.steps,
                    funnelSteps,
                  )
                : funnelData.steps;
            setD3FunnelData({ ...funnelData, steps: enrichedSteps || [] });
            setD3SankeyData(null);
          }
        } else {
          const errorMsg = data.error || 'Invalid visualization data received';
          console.error('Visualization generation failed:', {
            success: data.success,
            error: data.error,
            hasD3Data: !!data.d3_data,
            queryResults: parsedQueryResults,
          });
          throw new Error(errorMsg);
        }
      } catch (err) {
        console.error('Error generating visualization:', err);
        setVisualizationError(
          err instanceof Error
            ? err.message
            : 'Failed to generate visualization',
        );
      } finally {
        setIsLoadingVisualization(false);
      }
    },
    [
      selectedVisualizationType,
      selectedMetric,
      currentPartition,
      customMetricLabel,
      leftPartition,
      rightPartition,
      leftChartType,
      rightChartType,
      enrichFunnelStepsWithImages,
    ],
  );

  // Handler for updating side-by-side partitions
  const handleSideBySidePartitionChange = useCallback(
    async (side: 'left' | 'right', partition: string) => {
      if (side === 'left') {
        setLeftPartition(partition);
      } else {
        setRightPartition(partition);
      }

      const currentAnalysis =
        showingRerunResults && rerunResults
          ? {
              ...analysisData?.analysis,
              query_results: rerunResults.raw_query_results,
              date_range: rerunResults.new_date_range,
              filters: rerunResults.filters,
            }
          : analysisData?.analysis;

      if (currentAnalysis) {
        const sideBySideOptions = {
          leftPartition: side === 'left' ? partition : leftPartition,
          rightPartition: side === 'right' ? partition : rightPartition,
          chartTypes: { left: leftChartType, right: rightChartType },
        };
        await generateNewVisualization(
          currentAnalysis,
          'side_by_side',
          selectedMetric,
          undefined,
          undefined,
          sideBySideOptions,
        );
      }
    },
    [
      showingRerunResults,
      rerunResults,
      analysisData,
      selectedMetric,
      leftPartition,
      rightPartition,
      leftChartType,
      rightChartType,
      generateNewVisualization,
    ],
  );

  // Handler for updating side-by-side chart types
  const handleSideBySideChartTypeChange = useCallback(
    async (side: 'left' | 'right', chartType: 'sankey' | 'funnel') => {
      if (side === 'left') {
        setLeftChartType(chartType);
      } else {
        setRightChartType(chartType);
      }

      const currentAnalysis =
        showingRerunResults && rerunResults
          ? {
              ...analysisData?.analysis,
              query_results: rerunResults.raw_query_results,
              date_range: rerunResults.new_date_range,
              filters: rerunResults.filters,
            }
          : analysisData?.analysis;

      if (currentAnalysis) {
        const sideBySideOptions = {
          leftPartition,
          rightPartition,
          chartTypes: {
            left: side === 'left' ? chartType : leftChartType,
            right: side === 'right' ? chartType : rightChartType,
          },
        };
        await generateNewVisualization(
          currentAnalysis,
          'side_by_side',
          selectedMetric,
          undefined,
          undefined,
          sideBySideOptions,
        );
      }
    },
    [
      showingRerunResults,
      rerunResults,
      analysisData,
      selectedMetric,
      leftPartition,
      rightPartition,
      leftChartType,
      rightChartType,
      generateNewVisualization,
    ],
  );

  // Aggregate trend data by granularity (frontend-side aggregation)
  const aggregateTrendData = useCallback(
    (
      rawData: TrendLineDataPoint[],
      granularity: 'daily' | 'weekly' | 'monthly' | 'yearly',
      partitionFilters: string[],
    ): TrendLineDataPoint[] => {
      console.log('📈 Shared aggregateTrendData:', {
        rawDataLength: rawData.length,
        granularity,
        partitionFilters,
        sampleData: rawData[0],
      });

      // Filter by partition value - uses partition_value field
      const filteredData = rawData.filter((d) => {
        const noPartitionFilter = partitionFilters.length === 0;
        // Use partition_value field (from backend query with GROUPING SETS)
        const partitionValue = normalizePartitionValue(
          (d as any).partition_value ?? d.country_code,
          'All',
        );

        // For no filters, use overall aggregated data (partition_value === 'All')
        if (noPartitionFilter) {
          return partitionValue === 'All';
        }
        // For partition filter, match partition values
        return partitionFilters.includes(partitionValue);
      });

      if (granularity === 'daily') {
        return filteredData;
      }

      // Group by time period and pair_id for aggregation
      const grouped: Record<string, TrendLineDataPoint[]> = {};

      filteredData.forEach((point) => {
        const date = new Date(point.time_period);
        let periodKey: string;

        if (granularity === 'weekly') {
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

        const key = `${periodKey}_${point.pair_id}`;
        if (!grouped[key]) {
          grouped[key] = [];
        }
        grouped[key].push(point);
      });

      // Aggregate each group
      return Object.entries(grouped)
        .map(([key, points]) => {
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

          // Preserve partition_value field (country code or 'All')
          const firstPoint = points[0] as any;

          return {
            time_period: key.split('_')[0],
            partition_value: normalizePartitionValue(
              firstPoint.partition_value ?? firstPoint.country_code,
              'All',
            ),
            country_code: firstPoint.country_code,
            pair_id: points[0].pair_id,
            pair_label: points[0].pair_label,
            source_event: points[0].source_event,
            target_event: points[0].target_event,
            source_user_count: totalSourceUserCount,
            target_user_count: totalTargetUserCount,
            conversion_user_count: totalConversionUserCount,
            source_session_count: totalSourceSessionCount,
            target_session_count: totalTargetSessionCount,
            conversion_session_count: totalConversionSessionCount,
          } as TrendLineDataPoint;
        })
        .sort((a, b) => a.time_period.localeCompare(b.time_period));
    },
    [normalizePartitionValue],
  );

  // Get filtered trend data for display
  const getFilteredTrendData = useCallback((): TrendLineDataPoint[] => {
    if (!trendLineData?.data_points) return [];
    return aggregateTrendData(
      trendLineData.data_points,
      trendGranularity,
      trendSelectedPartitions,
    );
  }, [
    trendLineData,
    trendGranularity,
    trendSelectedPartitions,
    aggregateTrendData,
  ]);

  const handleVisualizationTypeChange = useCallback(
    async (type: 'sankey' | 'funnel' | 'side_by_side' | 'trend_line') => {
      setSelectedVisualizationType(type);

      // Update URL params to persist visualization type across refreshes
      const newSearchParams = new URLSearchParams(searchParams);
      newSearchParams.set('viz', type);
      setSearchParams(newSearchParams, { replace: true });

      // Trend line doesn't need to regenerate visualization from backend
      if (type === 'trend_line') {
        return;
      }

      const currentAnalysis =
        showingRerunResults && rerunResults
          ? {
              ...analysisData?.analysis,
              query_results: rerunResults.raw_query_results,
              date_range: rerunResults.new_date_range,
              filters: rerunResults.filters,
            }
          : analysisData?.analysis;

      if (currentAnalysis) {
        await generateNewVisualization(
          currentAnalysis,
          type,
          selectedMetric,
          currentPartition,
        );
      }
    },
    [
      showingRerunResults,
      rerunResults,
      analysisData,
      selectedMetric,
      currentPartition,
      generateNewVisualization,
      searchParams,
      setSearchParams,
    ],
  );

  const handleMetricChange = useCallback(
    async (metric: 'users' | 'sessions' | 'custom') => {
      setSelectedMetric(metric);
      const currentAnalysis =
        showingRerunResults && rerunResults
          ? {
              ...analysisData?.analysis,
              query_results: rerunResults.raw_query_results,
              date_range: rerunResults.new_date_range,
              filters: rerunResults.filters,
            }
          : analysisData?.analysis;

      if (currentAnalysis) {
        await generateNewVisualization(
          currentAnalysis,
          selectedVisualizationType,
          metric,
          currentPartition,
        );
      }
    },
    [
      showingRerunResults,
      rerunResults,
      analysisData,
      selectedVisualizationType,
      currentPartition,
      generateNewVisualization,
    ],
  );

  const handlePartitionChange = useCallback(
    async (partition: string) => {
      setCurrentPartition(partition);
      const currentAnalysis =
        showingRerunResults && rerunResults
          ? {
              ...analysisData?.analysis,
              query_results: rerunResults.raw_query_results,
              date_range: rerunResults.new_date_range,
              filters: rerunResults.filters,
            }
          : analysisData?.analysis;

      if (currentAnalysis && selectedVisualizationType !== 'side_by_side') {
        await generateNewVisualization(
          currentAnalysis,
          selectedVisualizationType,
          selectedMetric,
          partition,
        );
      }
    },
    [
      showingRerunResults,
      rerunResults,
      analysisData,
      selectedVisualizationType,
      selectedMetric,
      generateNewVisualization,
    ],
  );

  if (isLoading) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-900 flex items-center justify-center p-8">
        <div className="flex flex-col items-center space-y-4">
          <div className="w-12 h-12 border-4 border-green-500 border-t-transparent rounded-full animate-spin" />
          <p className="text-sm text-gray-600 dark:text-gray-300">
            Loading shared funnel...
          </p>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-900 p-8">
        <div className="max-w-5xl mx-auto space-y-6">
          <Link
            to={`${FUNNELYTICS_PATH}/explore`}
            className="inline-flex items-center text-sm text-green-600 dark:text-green-400 hover:underline"
          >
            <ArrowLeftIcon className="w-4 h-4 mr-2" /> Back to Explore
          </Link>

          <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg p-6">
            <div className="flex items-start">
              <InformationCircleIcon className="w-6 h-6 text-red-600 dark:text-red-400 mt-1 mr-3" />
              <div>
                <h2 className="text-lg font-semibold text-red-700 dark:text-red-300">
                  Unable to load shared funnel
                </h2>
                <p className="mt-2 text-sm text-red-600 dark:text-red-200">
                  {error}
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (!analysisData) {
    return null;
  }

  const { analysis, shared_info: sharedInfo } = analysisData;
  const funnelSteps = analysis.funnel_steps ?? [];
  const filters = analysis.filters ?? {};
  const dateRange = analysis.date_range ?? {};
  const tableName: string =
    (filters as Record<string, any>)?.table_config?.table_name ?? '';
  const LONG_RANGE_WARNING_TABLES = [
    'grab_x.track_events_v2',
    'x_moveit.track_events_v2',
  ];
  const showLongRangeWarning = LONG_RANGE_WARNING_TABLES.includes(tableName);
  const activeFilters =
    showingRerunResults && rerunResults?.filters
      ? rerunResults.filters
      : filters;
  const rawPartitionName =
    activeFilters.partition_type ||
    activeFilters.partition ||
    analysis.trend_line_results?.partition ||
    'partition';
  const partitionDisplayName =
    (
      {
        country: 'Country',
        user_os: 'User OS',
        predicted_current_affluence_segment:
          'predicted_current_affluence_segment',
        pax_plat_lifecycle: 'pax_plat_lifecycle',
        custom_column: 'Custom Column',
      } as Record<string, string>
    )[String(rawPartitionName)] || String(rawPartitionName);
  const partitionSelectorLabel = `Select Partition (${partitionDisplayName})`;

  // Use rerun results if available, otherwise use original analysis results
  let queryResults =
    showingRerunResults && rerunResults
      ? rerunResults.raw_query_results
      : (analysis.query_results ?? []);

  if (typeof queryResults === 'string') {
    try {
      queryResults = JSON.parse(queryResults);
      console.warn(
        'query_results was still a string in component body - this should have been parsed earlier',
      );
    } catch (e) {
      console.error('Failed to parse query_results for display:', e);
      queryResults = [];
    }
  }

  // Ensure it's always an array
  if (!Array.isArray(queryResults)) {
    console.error('query_results is not an array:', typeof queryResults);
    queryResults = [];
  }

  // Convert LaTeX-like fractions and control sequences to plain text
  const preprocessLatex = (text?: string | null): string => {
    if (!text) return '';

    return text
      .replace(/\\frac\{([^}]+)\}\{([^}]+)\}/g, '($1/$2)')
      .replace(/\\approx/g, '≈')
      .replace(/\\times/g, '×')
      .replace(/\\\(|\\\)|\$/g, '')
      .replace(/\\[a-zA-Z]+\s*/g, '');
  };

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900">
      {/* Certification Modal */}
      {isCertifyModalOpen && (
        <div className="fixed inset-0 z-50 overflow-y-auto bg-black bg-opacity-50 flex items-center justify-center p-4">
          <div className="bg-white dark:bg-gray-800 rounded-lg shadow-xl max-w-md w-full p-6">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-bold text-gray-900 dark:text-gray-100 flex items-center">
                <svg
                  className="w-5 h-5 mr-2 text-yellow-600"
                  fill="currentColor"
                  viewBox="0 0 20 20"
                >
                  <path
                    fillRule="evenodd"
                    d="M6.267 3.455a3.066 3.066 0 001.745-.723 3.066 3.066 0 013.976 0 3.066 3.066 0 001.745.723 3.066 3.066 0 012.812 2.812c.051.643.304 1.254.723 1.745a3.066 3.066 0 010 3.976 3.066 3.066 0 00-.723 1.745 3.066 3.066 0 01-2.812 2.812 3.066 3.066 0 00-1.745.723 3.066 3.066 0 01-3.976 0 3.066 3.066 0 00-1.745-.723 3.066 3.066 0 01-2.812-2.812 3.066 3.066 0 00-.723-1.745 3.066 3.066 0 010-3.976 3.066 3.066 0 00.723-1.745 3.066 3.066 0 012.812-2.812zm7.44 5.252a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z"
                    clipRule="evenodd"
                  />
                </svg>
                Certify Funnel
              </h3>
              <button
                onClick={() => setIsCertifyModalOpen(false)}
                className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-200"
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
            </div>

            <p className="text-sm text-gray-600 dark:text-gray-400 mb-4">
              Certify this funnel by providing the PICs (Person In Charge) for
              each role.
            </p>

            <div className="space-y-4">
              {/* PM PIC (Optional) */}
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  PM PIC{' '}
                  <span className="text-gray-400 text-xs">(Optional)</span>
                </label>
                <input
                  type="text"
                  value={certifyPmPic}
                  onChange={(e) => setCertifyPmPic(e.target.value)}
                  placeholder="e.g., john.doe"
                  className="w-full px-3 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-yellow-500 focus:border-yellow-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-500 dark:placeholder-gray-400"
                />
              </div>

              {/* Design PIC (Optional) */}
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  Design PIC{' '}
                  <span className="text-gray-400 text-xs">(Optional)</span>
                </label>
                <input
                  type="text"
                  value={certifyDesignPic}
                  onChange={(e) => setCertifyDesignPic(e.target.value)}
                  placeholder="e.g., jane.smith"
                  className="w-full px-3 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-yellow-500 focus:border-yellow-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-500 dark:placeholder-gray-400"
                />
              </div>

              {/* PA PIC (Required) */}
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  PA PIC <span className="text-red-500">*</span>
                </label>
                <input
                  type="text"
                  value={certifyPaPic}
                  onChange={(e) => setCertifyPaPic(e.target.value)}
                  placeholder="e.g., analyst.name (required)"
                  className="w-full px-3 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-yellow-500 focus:border-yellow-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-500 dark:placeholder-gray-400"
                  required
                />
              </div>
            </div>

            <div className="flex gap-3 mt-6">
              <button
                onClick={() => setIsCertifyModalOpen(false)}
                disabled={isCertifying}
                className="flex-1 px-4 py-2 text-sm font-medium text-gray-700 dark:text-gray-300 bg-gray-100 dark:bg-gray-700 hover:bg-gray-200 dark:hover:bg-gray-600 rounded-md transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
              >
                Cancel
              </button>
              <button
                onClick={handleCertifyFunnel}
                disabled={isCertifying || !certifyPaPic.trim()}
                className="flex-1 px-4 py-2 text-sm font-medium text-white bg-yellow-600 hover:bg-yellow-700 rounded-md transition-colors disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center"
              >
                {isCertifying ? (
                  <>
                    <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2"></div>
                    Certifying...
                  </>
                ) : (
                  <>
                    <svg
                      className="w-4 h-4 mr-2"
                      fill="currentColor"
                      viewBox="0 0 20 20"
                    >
                      <path
                        fillRule="evenodd"
                        d="M6.267 3.455a3.066 3.066 0 001.745-.723 3.066 3.066 0 013.976 0 3.066 3.066 0 001.745.723 3.066 3.066 0 012.812 2.812c.051.643.304 1.254.723 1.745a3.066 3.066 0 010 3.976 3.066 3.066 0 00-.723 1.745 3.066 3.066 0 01-2.812 2.812 3.066 3.066 0 00-1.745.723 3.066 3.066 0 01-3.976 0 3.066 3.066 0 00-1.745-.723 3.066 3.066 0 01-2.812-2.812 3.066 3.066 0 00-.723-1.745 3.066 3.066 0 010-3.976 3.066 3.066 0 00.723-1.745 3.066 3.066 0 012.812-2.812zm7.44 5.252a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z"
                        clipRule="evenodd"
                      />
                    </svg>
                    Certify
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Header + Controls */}
      <div className="bg-white dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700 shadow-sm overflow-hidden">
        <div className="px-6 py-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-4">
              <Link
                to={FUNNELYTICS_PATH}
                className="flex items-center text-sm text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-200 transition-colors"
              >
                <ArrowLeftIcon className="w-4 h-4 mr-1" />
                Back to Funnelytics
              </Link>
              <div className="h-6 border-l border-gray-300 dark:border-gray-600"></div>
              <div className="flex flex-col">
                <div className="flex items-center">
                  <ShareIcon className="w-5 h-5 text-blue-600 mr-2 flex-shrink-0" />
                  {isEditingName ? (
                    <div className="flex items-center gap-2">
                      <input
                        autoFocus
                        type="text"
                        value={editingNameValue}
                        onChange={(e) => setEditingNameValue(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') saveFunnelName();
                          if (e.key === 'Escape') setIsEditingName(false);
                        }}
                        onBlur={saveFunnelName}
                        disabled={isSavingName}
                        className="text-xl font-bold text-gray-900 dark:text-gray-100 bg-transparent border-b-2 border-blue-500 outline-none min-w-0 w-64"
                      />
                      {isSavingName && (
                        <div className="w-4 h-4 border-2 border-blue-500 border-t-transparent rounded-full animate-spin flex-shrink-0" />
                      )}
                    </div>
                  ) : (
                    <div className="flex items-center gap-2 group">
                      <h1 className="text-xl font-bold text-gray-900 dark:text-gray-100">
                        {analysis.query_name || `Analysis ${analysis.id}`}
                      </h1>
                      {currentUsername &&
                        sharedInfo.shared_by === currentUsername && (
                          <button
                            onClick={() => {
                              setEditingNameValue(
                                analysis.query_name ||
                                  `Analysis ${analysis.id}`,
                              );
                              setIsEditingName(true);
                            }}
                            className="opacity-0 group-hover:opacity-100 transition-opacity p-1 rounded hover:bg-gray-100 dark:hover:bg-gray-700 flex-shrink-0"
                            title="Edit funnel name"
                          >
                            <PencilIcon className="w-4 h-4 text-gray-400 hover:text-gray-600 dark:hover:text-gray-300" />
                          </button>
                        )}
                    </div>
                  )}
                  {analysis.is_certified && (
                    <span className="ml-3 inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-gradient-to-r from-yellow-400 to-yellow-600 text-white shadow-lg">
                      <svg
                        className="w-3 h-3 mr-1"
                        fill="currentColor"
                        viewBox="0 0 20 20"
                      >
                        <path
                          fillRule="evenodd"
                          d="M6.267 3.455a3.066 3.066 0 001.745-.723 3.066 3.066 0 013.976 0 3.066 3.066 0 001.745.723 3.066 3.066 0 012.812 2.812c.051.643.304 1.254.723 1.745a3.066 3.066 0 010 3.976 3.066 3.066 0 00-.723 1.745 3.066 3.066 0 01-2.812 2.812 3.066 3.066 0 00-1.745.723 3.066 3.066 0 01-3.976 0 3.066 3.066 0 00-1.745-.723 3.066 3.066 0 01-2.812-2.812 3.066 3.066 0 00-.723-1.745 3.066 3.066 0 010-3.976 3.066 3.066 0 00.723-1.745 3.066 3.066 0 012.812-2.812zm7.44 5.252a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z"
                          clipRule="evenodd"
                        />
                      </svg>
                      Certified
                    </span>
                  )}
                </div>
                <div
                  role="button"
                  tabIndex={0}
                  onClick={() =>
                    setIsPublishingDetailsExpanded(!isPublishingDetailsExpanded)
                  }
                  onKeyDown={(e) =>
                    e.key === 'Enter' &&
                    setIsPublishingDetailsExpanded(!isPublishingDetailsExpanded)
                  }
                  className="flex items-center gap-2 mt-1 cursor-pointer group"
                >
                  <div className="flex items-center gap-3 text-xs text-gray-500 dark:text-gray-400">
                    <span>
                      Published By:{' '}
                      <span className="font-medium text-gray-700 dark:text-gray-300">
                        {sharedInfo.shared_by}
                      </span>
                    </span>
                    <span className="text-gray-300 dark:text-gray-600">|</span>
                    <span>
                      Published On:{' '}
                      <span className="font-medium text-gray-700 dark:text-gray-300">
                        {formatDate(sharedInfo.shared_at)}
                      </span>
                    </span>
                  </div>
                  <ChevronDownIcon
                    className={`w-3 h-3 text-gray-400 transition-transform ${isPublishingDetailsExpanded ? 'rotate-180' : ''}`}
                  />
                </div>
              </div>
            </div>
            <div className="flex gap-3">
              <button
                onClick={handleCloneToBuilder}
                className="flex items-center px-4 py-2 text-sm font-medium text-white bg-green-600 hover:bg-green-700 rounded-md transition-colors"
              >
                <ArrowTopRightOnSquareIcon className="w-4 h-4 mr-2" />
                Clone Funnel
              </button>
              {currentUsername && sharedInfo.shared_by === currentUsername && (
                <button
                  onClick={handleEditPublishedFunnel}
                  className="flex items-center px-4 py-2 text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 rounded-md transition-colors"
                  title="Edit this published funnel"
                >
                  <PencilIcon className="w-4 h-4 mr-2" />
                  Edit
                </button>
              )}
              {!analysis.is_certified && (
                <button
                  onClick={() => setIsCertifyModalOpen(true)}
                  className="flex items-center px-4 py-2 text-sm font-medium text-white bg-yellow-600 hover:bg-yellow-700 rounded-md transition-colors"
                  title="Certify this funnel"
                >
                  <svg
                    className="w-4 h-4 mr-2"
                    fill="currentColor"
                    viewBox="0 0 20 20"
                  >
                    <path
                      fillRule="evenodd"
                      d="M6.267 3.455a3.066 3.066 0 001.745-.723 3.066 3.066 0 013.976 0 3.066 3.066 0 001.745.723 3.066 3.066 0 012.812 2.812c.051.643.304 1.254.723 1.745a3.066 3.066 0 010 3.976 3.066 3.066 0 00-.723 1.745 3.066 3.066 0 01-2.812 2.812 3.066 3.066 0 00-1.745.723 3.066 3.066 0 01-3.976 0 3.066 3.066 0 00-1.745-.723 3.066 3.066 0 01-2.812-2.812 3.066 3.066 0 00-.723-1.745 3.066 3.066 0 010-3.976 3.066 3.066 0 00.723-1.745 3.066 3.066 0 012.812-2.812zm7.44 5.252a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z"
                      clipRule="evenodd"
                    />
                  </svg>
                  Certify Funnel
                </button>
              )}
            </div>
          </div>
        </div>
        {isPublishingDetailsExpanded && (
          <div className="px-6 pb-2.5 pt-2 border-t border-gray-100 dark:border-gray-700">
            {/* Row 1: Viewers */}
            {sharedInfo.viewer_count > 0 && (
              <div className="flex items-center gap-1.5 text-xs mb-1.5">
                <span className="text-gray-500 dark:text-gray-400">
                  Viewers:
                </span>
                <span className="font-medium text-gray-700 dark:text-gray-300">
                  {sharedInfo.viewer_summary}
                </span>
              </div>
            )}
            {/* Row 2: PICs, dates, filters — all inline */}
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
              {analysis.pm_pic && (
                <span className="text-gray-500 dark:text-gray-400">
                  PM PIC:{' '}
                  <span className="font-medium text-gray-700 dark:text-gray-300">
                    {analysis.pm_pic}
                  </span>
                </span>
              )}
              {analysis.design_pic && (
                <span className="text-gray-500 dark:text-gray-400">
                  Design PIC:{' '}
                  <span className="font-medium text-gray-700 dark:text-gray-300">
                    {analysis.design_pic}
                  </span>
                </span>
              )}
              {analysis.pa_pic && (
                <span className="text-gray-500 dark:text-gray-400">
                  PA PIC:{' '}
                  <span className="font-medium text-gray-700 dark:text-gray-300">
                    {analysis.pa_pic}
                  </span>
                </span>
              )}
              {analysis.certified_at && (
                <span className="text-gray-500 dark:text-gray-400">
                  Certified on:{' '}
                  <span className="font-medium text-gray-700 dark:text-gray-300">
                    {formatDate(analysis.certified_at)}
                  </span>
                </span>
              )}
              {sharedInfo.expires_at && (
                <span className="text-gray-500 dark:text-gray-400 flex items-center gap-1">
                  Expires: <ClockIcon className="w-3 h-3" />
                  <span className="font-medium text-gray-700 dark:text-gray-300">
                    {formatDate(sharedInfo.expires_at)}
                  </span>
                </span>
              )}
              {(() => {
                const standardFilters = [
                  {
                    key: 'country',
                    label: 'Country',
                    backendKeys: ['country_code', 'country_codes', 'country'],
                  },
                  {
                    key: 'os',
                    label: 'OS',
                    backendKeys: ['ost_type', 'os_types', 'os'],
                  },
                ];
                const getFilterValue = (backendKeys: string[]): string => {
                  const foundKey = backendKeys.find((key) => filters[key]);
                  if (foundKey) {
                    const value = filters[foundKey];
                    return Array.isArray(value)
                      ? value.filter((v) => v).join(', ')
                      : String(value);
                  }
                  return '';
                };
                const activeFilters = standardFilters
                  .map((f) => ({
                    label: f.label,
                    value: getFilterValue(f.backendKeys),
                  }))
                  .filter((f) => f.value);
                if (activeFilters.length === 0) return null;
                return activeFilters.map((f) => (
                  <span
                    key={f.label}
                    className="text-gray-500 dark:text-gray-400"
                  >
                    {f.label}:{' '}
                    <span className="font-medium text-gray-700 dark:text-gray-300">
                      {f.value}
                    </span>
                  </span>
                ));
              })()}
            </div>
          </div>
        )}
        {/* Controls in same container as title */}
        <div className="w-full px-6 pb-4">
          <div>
            {/* Unified Controls */}
            <div>
              <div className="border-t border-gray-200 dark:border-gray-700 pt-3">
                {showingRerunResults && (
                  <span className="text-xs text-blue-600 dark:text-blue-300 bg-blue-50 dark:bg-blue-900/30 px-2 py-0.5 rounded-full mb-2 inline-block">
                    Custom range: {rerunResults?.new_date_range?.start_date} —{' '}
                    {rerunResults?.new_date_range?.end_date}
                  </span>
                )}
              </div>
              <div className="space-y-3">
                {/* Row 1: Date Range + Action Buttons */}
                <div className="flex flex-wrap items-end gap-3">
                  <div className="flex items-center gap-2">
                    <input
                      type="date"
                      value={customStartDate}
                      onChange={(e) => setCustomStartDate(e.target.value)}
                      className="px-2.5 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-500 focus:border-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                    />
                    <span className="text-gray-400 dark:text-gray-500">→</span>
                    <input
                      type="date"
                      value={customEndDate}
                      onChange={(e) => setCustomEndDate(e.target.value)}
                      className="px-2.5 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-500 focus:border-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                    />
                  </div>

                  {customStartDate &&
                    customEndDate &&
                    (() => {
                      const start = new Date(customStartDate);
                      const end = new Date(customEndDate);
                      const diffDays = Math.ceil(
                        (end.getTime() - start.getTime()) /
                          (1000 * 60 * 60 * 24),
                      );
                      if (start > end) {
                        return (
                          <span className="text-xs text-red-600 dark:text-red-400">
                            Start date cannot be after end date
                          </span>
                        );
                      }
                      if (diffDays > 28 && showLongRangeWarning) {
                        return (
                          <span className="text-xs text-red-600 dark:text-red-400">
                            Not recommended to extract &gt;28 days of data on{' '}
                            {tableName}, use custom table instead.
                          </span>
                        );
                      }
                      return null;
                    })()}

                  <div className="flex items-end gap-1.5 ml-auto">
                    <button
                      onClick={handleRerunAnalysis}
                      disabled={
                        isRerunning ||
                        !customStartDate ||
                        !customEndDate ||
                        new Date(customStartDate) > new Date(customEndDate)
                      }
                      className="inline-flex items-center px-3 py-1.5 text-xs font-medium text-white bg-blue-600 hover:bg-blue-700 disabled:bg-gray-300 dark:disabled:bg-gray-600 disabled:cursor-not-allowed rounded-md transition-colors"
                    >
                      {isRerunning ? (
                        <>
                          <div className="animate-spin rounded-full h-3 w-3 border-b-2 border-white mr-1.5"></div>
                          Updating...
                        </>
                      ) : (
                        <>
                          <FunnelIcon className="w-3.5 h-3.5 mr-1" />
                          Update Funnel
                        </>
                      )}
                    </button>

                    {hasTrendLineData && (
                      <button
                        onClick={handleUpdateTrendLine}
                        disabled={
                          isUpdatingTrendLine ||
                          !customStartDate ||
                          !customEndDate ||
                          new Date(customStartDate) > new Date(customEndDate)
                        }
                        className="inline-flex items-center px-3 py-1.5 text-xs font-medium text-white bg-green-600 hover:bg-green-700 disabled:bg-gray-300 dark:disabled:bg-gray-600 disabled:cursor-not-allowed rounded-md transition-colors"
                      >
                        {isUpdatingTrendLine ? (
                          <>
                            <div className="animate-spin rounded-full h-3 w-3 border-b-2 border-white mr-1.5"></div>
                            Updating...
                          </>
                        ) : (
                          <>
                            <PresentationChartLineIcon className="w-3.5 h-3.5 mr-1" />
                            Update Trend
                          </>
                        )}
                      </button>
                    )}

                    <button
                      onClick={async () => {
                        setShowingRerunResults(false);
                        setRerunResults(null);
                        setCustomStartDate(dateRange.start_date || '');
                        setCustomEndDate(dateRange.end_date || '');
                        if (originalTrendLineData) {
                          console.log('📈 Restoring original trend line data');
                          setTrendLineData(originalTrendLineData);
                          setHasTrendLineData(
                            originalTrendLineData.data_points &&
                              originalTrendLineData.data_points.length > 0,
                          );
                          if (
                            originalTrendLineData.pair_summaries &&
                            originalTrendLineData.pair_summaries.length > 0
                          ) {
                            setSelectedTrendPairs(
                              originalTrendLineData.pair_summaries.map(
                                (s: TrendLinePairSummary) => s.pair_id,
                              ),
                            );
                          }
                        }
                        await generateNewVisualization(analysis);
                      }}
                      disabled={isRerunning || isUpdatingTrendLine}
                      className="inline-flex items-center px-2.5 py-1.5 text-xs font-medium text-gray-600 dark:text-gray-300 bg-gray-100 dark:bg-gray-600 hover:bg-gray-200 dark:hover:bg-gray-500 disabled:opacity-50 disabled:cursor-not-allowed rounded-md transition-colors"
                      title="Reset to original date range"
                    >
                      <ArrowPathIcon className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>

                {/* Divider */}
                <div className="border-t border-gray-100 dark:border-gray-700"></div>

                {/* Row 2: Visualization Type + Metric + Partition */}
                <div className="flex flex-wrap items-end gap-y-3">
                  <div className="pr-6">
                    <label className="block text-xs font-medium text-gray-500 dark:text-gray-400 mb-1.5">
                      Visualization
                    </label>
                    <div className="flex gap-1.5">
                      {(['sankey', 'funnel', 'side_by_side'] as const).map(
                        (type) => (
                          <button
                            key={type}
                            onClick={() => handleVisualizationTypeChange(type)}
                            className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors ${
                              selectedVisualizationType === type
                                ? 'bg-green-600 text-white shadow-sm'
                                : 'bg-gray-100 dark:bg-gray-600 text-gray-600 dark:text-gray-200 hover:bg-gray-200 dark:hover:bg-gray-500'
                            }`}
                          >
                            {type === 'side_by_side'
                              ? 'Side-by-Side'
                              : type.charAt(0).toUpperCase() + type.slice(1)}
                          </button>
                        ),
                      )}
                      {hasTrendLineData && (
                        <button
                          onClick={() =>
                            handleVisualizationTypeChange('trend_line')
                          }
                          className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors ${
                            selectedVisualizationType === 'trend_line'
                              ? 'bg-green-600 text-white shadow-sm'
                              : 'bg-gray-100 dark:bg-gray-600 text-gray-600 dark:text-gray-200 hover:bg-gray-200 dark:hover:bg-gray-500'
                          }`}
                        >
                          Trend Line
                        </button>
                      )}
                    </div>
                  </div>

                  <div className="w-px h-10 bg-gray-200 dark:bg-gray-600"></div>

                  <div className="px-6">
                    <label className="block text-xs font-medium text-gray-500 dark:text-gray-400 mb-1.5">
                      Metric
                    </label>
                    <div className="flex gap-1.5">
                      <button
                        onClick={() => handleMetricChange('users')}
                        className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors ${
                          selectedMetric === 'users'
                            ? 'bg-green-600 text-white shadow-sm'
                            : 'bg-gray-100 dark:bg-gray-600 text-gray-600 dark:text-gray-200 hover:bg-gray-200 dark:hover:bg-gray-500'
                        }`}
                      >
                        Users
                      </button>
                      <button
                        onClick={() => handleMetricChange('sessions')}
                        className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors ${
                          selectedMetric === 'sessions'
                            ? 'bg-green-600 text-white shadow-sm'
                            : 'bg-gray-100 dark:bg-gray-600 text-gray-600 dark:text-gray-200 hover:bg-gray-200 dark:hover:bg-gray-500'
                        }`}
                      >
                        Sessions
                      </button>
                      {customMetricExpression && (
                        <button
                          onClick={() => handleMetricChange('custom')}
                          className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors ${
                            selectedMetric === 'custom'
                              ? 'bg-green-600 text-white shadow-sm'
                              : 'bg-gray-100 dark:bg-gray-600 text-gray-600 dark:text-gray-200 hover:bg-gray-200 dark:hover:bg-gray-500'
                          }`}
                          title={customMetricLabel || 'Custom Metric'}
                        >
                          {customMetricLabel || 'Custom'}
                        </button>
                      )}
                    </div>
                  </div>

                  {selectedVisualizationType !== 'side_by_side' &&
                    selectedVisualizationType !== 'trend_line' && (
                      <>
                        <div className="w-px h-10 bg-gray-200 dark:bg-gray-600"></div>
                        <div className="pl-8 ml-1">
                          <label className="block text-xs font-medium text-gray-500 dark:text-gray-400 mb-1.5">
                            {partitionSelectorLabel}
                          </label>
                          <select
                            value={currentPartition}
                            onChange={(e) =>
                              handlePartitionChange(e.target.value)
                            }
                            className="px-2.5 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md shadow-sm focus:outline-none focus:ring-1 focus:ring-blue-500 focus:border-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                          >
                            {availablePartitionValues.map((value) => (
                              <option key={value} value={value}>
                                {value}
                              </option>
                            ))}
                          </select>
                        </div>
                      </>
                    )}

                  {/* Side-by-Side Partition Selection */}
                  {selectedVisualizationType === 'side_by_side' && (
                    <>
                      <div className="w-px h-10 bg-gray-200 dark:bg-gray-600"></div>
                      <div className="flex gap-3 pl-8 ml-1 pt-2">
                        <div>
                          <label className="block text-xs font-medium text-gray-500 dark:text-gray-400 mb-1.5">
                            Left Chart
                          </label>
                          <div className="flex gap-1.5">
                            <select
                              value={leftPartition}
                              onChange={(e) =>
                                handleSideBySidePartitionChange(
                                  'left',
                                  e.target.value,
                                )
                              }
                              className="px-2 py-1.5 text-xs border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                            >
                              {availablePartitionValues.map((value) => (
                                <option key={value} value={value}>
                                  {value}
                                </option>
                              ))}
                            </select>
                            <select
                              value={leftChartType}
                              onChange={(e) =>
                                handleSideBySideChartTypeChange(
                                  'left',
                                  e.target.value as 'sankey' | 'funnel',
                                )
                              }
                              className="px-2 py-1.5 text-xs border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                            >
                              <option value="sankey">Sankey</option>
                              <option value="funnel">Funnel</option>
                            </select>
                          </div>
                        </div>
                        <div>
                          <label className="block text-xs font-medium text-gray-500 dark:text-gray-400 mb-1.5">
                            Right Chart
                          </label>
                          <div className="flex gap-1.5">
                            <select
                              value={rightPartition}
                              onChange={(e) =>
                                handleSideBySidePartitionChange(
                                  'right',
                                  e.target.value,
                                )
                              }
                              className="px-2 py-1.5 text-xs border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                            >
                              {availablePartitionValues.map((value) => (
                                <option key={value} value={value}>
                                  {value}
                                </option>
                              ))}
                            </select>
                            <select
                              value={rightChartType}
                              onChange={(e) =>
                                handleSideBySideChartTypeChange(
                                  'right',
                                  e.target.value as 'sankey' | 'funnel',
                                )
                              }
                              className="px-2 py-1.5 text-xs border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                            >
                              <option value="sankey">Sankey</option>
                              <option value="funnel">Funnel</option>
                            </select>
                          </div>
                        </div>
                      </div>
                    </>
                  )}

                  {/* Trend Line extra controls */}
                  {selectedVisualizationType === 'trend_line' &&
                    trendLineData && (
                      <>
                        <div className="w-px h-10 bg-gray-200 dark:bg-gray-600"></div>
                        <div className="flex gap-6 pl-6 pt-2">
                          <div>
                            <label className="block text-xs font-medium text-gray-500 dark:text-gray-400 mb-1.5">
                              Granularity
                            </label>
                            <select
                              value={trendGranularity}
                              onChange={(e) =>
                                setTrendGranularity(
                                  e.target.value as
                                    | 'daily'
                                    | 'weekly'
                                    | 'monthly'
                                    | 'yearly',
                                )
                              }
                              className="px-2.5 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md shadow-sm focus:outline-none focus:ring-1 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                            >
                              <option value="daily">Daily</option>
                              <option value="weekly">Weekly</option>
                              <option value="monthly">Monthly</option>
                              <option value="yearly">Yearly</option>
                            </select>
                          </div>
                          <div>
                            <label className="block text-xs font-medium text-gray-500 dark:text-gray-400 mb-1.5">
                              {partitionSelectorLabel}
                            </label>
                            <select
                              value={
                                trendSelectedPartitions.length > 0
                                  ? trendSelectedPartitions[0]
                                  : 'Overall'
                              }
                              onChange={(e) =>
                                setTrendSelectedPartitions(
                                  e.target.value && e.target.value !== 'Overall'
                                    ? [e.target.value]
                                    : [],
                                )
                              }
                              className="px-2.5 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md shadow-sm focus:outline-none focus:ring-1 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                            >
                              <option value="Overall">Overall</option>
                              {(
                                trendLineData.available_partition_values ||
                                trendLineData.available_countries ||
                                []
                              )
                                .map((value: any) =>
                                  normalizePartitionValue(value, 'All'),
                                )
                                .filter((c: string) => c !== 'All')
                                .map((value: string) => (
                                  <option key={value} value={value}>
                                    {value}
                                  </option>
                                ))}
                            </select>
                          </div>
                          <div>
                            <label className="block text-xs font-medium text-gray-500 dark:text-gray-400 mb-1.5">
                              Pairs
                            </label>
                            <select
                              value={
                                trendLineData.pair_summaries &&
                                selectedTrendPairs.length ===
                                  trendLineData.pair_summaries.length
                                  ? 'all'
                                  : selectedTrendPairs.length > 0
                                    ? selectedTrendPairs[0]
                                    : 'all'
                              }
                              onChange={(e) => {
                                if (e.target.value === 'all') {
                                  setSelectedTrendPairs(
                                    trendLineData.pair_summaries?.map(
                                      (s) => s.pair_id,
                                    ) || [],
                                  );
                                } else {
                                  setSelectedTrendPairs([e.target.value]);
                                }
                              }}
                              className="px-2.5 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md shadow-sm focus:outline-none focus:ring-1 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                            >
                              <option value="all">All Pairs</option>
                              {trendLineData.pair_summaries?.map((summary) => (
                                <option
                                  key={summary.pair_id}
                                  value={summary.pair_id}
                                >
                                  Step {summary.pair_id.split('_')[1]} -{' '}
                                  {summary.pair_label}
                                </option>
                              ))}
                            </select>
                          </div>
                        </div>
                      </>
                    )}
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Content - Full Width */}
      <div className="w-full px-6 pt-6 pb-6">
        <div className="space-y-6">
          {/* Visualization Section with Embedded Funnel Steps + AI Chat */}
          <div className="bg-white dark:bg-gray-800 rounded-lg border border-gray-200 dark:border-gray-700 shadow-sm">
            <div className="px-4 py-3 border-b border-gray-200 dark:border-gray-700 bg-blue-50 dark:bg-blue-900/20">
              <h3 className="font-medium text-blue-800 dark:text-blue-200 flex items-center">
                <PresentationChartLineIcon className="w-5 h-5 mr-2" />
                {selectedVisualizationType === 'side_by_side'
                  ? 'Side-by-Side'
                  : selectedVisualizationType === 'trend_line'
                    ? 'Trend Line'
                    : selectedVisualizationType.charAt(0).toUpperCase() +
                      selectedVisualizationType.slice(1)}{' '}
                - {selectedMetric} - {partitionDisplayName}:{' '}
                {selectedVisualizationType === 'side_by_side'
                  ? `${leftPartition} | ${rightPartition}`
                  : selectedVisualizationType === 'trend_line'
                    ? trendSelectedPartitions[0] || 'Overall'
                    : currentPartition}
              </h3>
            </div>

            <div className="p-4">
              <div
                className="flex gap-3 items-start"
                style={{ minHeight: '500px' }}
              >
                {/* Visualization - Center ~70% */}
                <div
                  className="min-w-0 overflow-auto bg-gray-50 dark:bg-gray-900/50"
                  style={{ flex: '1 1 70%' }}
                >
                  {isLoadingVisualization && (
                    <div className="flex items-center justify-center h-full">
                      <div className="flex flex-col items-center space-y-4">
                        <ArrowPathIcon className="w-8 h-8 text-blue-500 animate-spin" />
                        <p className="text-sm text-gray-600 dark:text-gray-300">
                          Generating visualization...
                        </p>
                      </div>
                    </div>
                  )}

                  {visualizationError && (
                    <div className="bg-yellow-50 dark:bg-yellow-900/20 border border-yellow-200 dark:border-yellow-800 rounded-lg p-4">
                      <div className="flex items-start">
                        <InformationCircleIcon className="w-5 h-5 text-yellow-600 dark:text-yellow-400 mt-0.5 mr-3" />
                        <div>
                          <p className="text-sm text-yellow-800 dark:text-yellow-200">
                            {visualizationError}
                          </p>
                          <p className="text-xs text-yellow-600 dark:text-yellow-300 mt-1">
                            Check the data table below for raw results.
                          </p>
                        </div>
                      </div>
                    </div>
                  )}

                  {/* Screenshots Panel - always shown regardless of chart type */}
                  {screenshotPanelSteps.length > 0 && (
                    <FunnelStepScreenshotsPanel
                      steps={screenshotPanelSteps}
                      labelOverrides={labelOverrides}
                      hoveredScreenKeys={hoveredScreenKeys}
                    />
                  )}

                  {/* D3 Visualization - Sankey */}
                  {!isLoadingVisualization &&
                    !visualizationError &&
                    selectedVisualizationType === 'sankey' &&
                    d3SankeyData &&
                    d3SankeyData.nodes?.length > 0 && (
                      <div className="overflow-x-auto w-full">
                        <D3SankeyChart
                          nodes={d3SankeyData.nodes}
                          links={d3SankeyData.links}
                          title=""
                          metricType={d3SankeyData.metricType}
                          width={1200}
                          height={620}
                          labelOverrides={labelOverrides}
                          onNodeHover={handleSankeyNodeHover}
                          onLinkHover={handleSankeyLinkHover}
                        />
                      </div>
                    )}

                  {/* D3 Visualization - Funnel */}
                  {!isLoadingVisualization &&
                    !visualizationError &&
                    selectedVisualizationType === 'funnel' &&
                    d3FunnelData &&
                    d3FunnelData.steps?.length > 0 && (
                      <div className="overflow-x-auto w-full">
                        <D3FunnelChart
                          steps={d3FunnelData.steps}
                          title=""
                          metricType={d3FunnelData.metricType}
                          width={1000}
                          height={500}
                          labelOverrides={labelOverrides}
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
                          hideScreenshots
                        />
                      </div>
                    )}

                  {/* D3 Visualization - Side by Side */}
                  {!isLoadingVisualization &&
                    !visualizationError &&
                    selectedVisualizationType === 'side_by_side' &&
                    (leftD3Data || rightD3Data) && (
                      <div className="grid grid-cols-2 gap-4 min-w-0">
                        {/* Left Chart - scrollable when funnel has many images */}
                        <div className="border border-gray-200 dark:border-gray-700 rounded-lg p-2 min-w-0 overflow-x-auto overflow-y-visible bg-gray-50 dark:bg-gray-900/50">
                          <h4 className="text-sm font-medium text-gray-700 dark:text-gray-300 text-center mb-2">
                            {leftPartition}
                          </h4>
                          {leftD3Data &&
                          leftChartType === 'sankey' &&
                          'nodes' in leftD3Data ? (
                            <D3SankeyChart
                              nodes={(leftD3Data as D3SankeyData).nodes}
                              links={(leftD3Data as D3SankeyData).links}
                              title=""
                              metricType={
                                (leftD3Data as D3SankeyData).metricType
                              }
                              width={560}
                              height={500}
                              labelOverrides={labelOverrides}
                              onNodeHover={handleSankeyNodeHover}
                              onLinkHover={handleSankeyLinkHover}
                              compact={true}
                            />
                          ) : leftD3Data && 'steps' in leftD3Data ? (
                            <D3FunnelChart
                              steps={(leftD3Data as D3FunnelData).steps}
                              title=""
                              metricType={
                                (leftD3Data as D3FunnelData).metricType
                              }
                              width={430}
                              height={400}
                              labelOverrides={labelOverrides}
                              onStepHover={(idx) => {
                                if (idx === null) {
                                  setHoveredScreenKeys([]);
                                  return;
                                }
                                const label =
                                  (leftD3Data as any)?.steps?.[idx]?.label ||
                                  '';
                                const key = buildScreenKeyFromLabel(label);
                                setHoveredScreenKeys(key ? [key] : []);
                              }}
                              compact={true}
                              hideScreenshots
                            />
                          ) : (
                            <div className="text-center text-gray-500 py-10">
                              <p>No data available</p>
                            </div>
                          )}
                        </div>

                        {/* Right Chart */}
                        <div className="border border-gray-200 dark:border-gray-700 rounded-lg p-2 min-w-0 overflow-x-auto overflow-y-visible bg-gray-50 dark:bg-gray-900/50">
                          <h4 className="text-sm font-medium text-gray-700 dark:text-gray-300 text-center mb-2">
                            {rightPartition}
                          </h4>
                          {rightD3Data &&
                          rightChartType === 'sankey' &&
                          'nodes' in rightD3Data ? (
                            <D3SankeyChart
                              nodes={(rightD3Data as D3SankeyData).nodes}
                              links={(rightD3Data as D3SankeyData).links}
                              title=""
                              metricType={
                                (rightD3Data as D3SankeyData).metricType
                              }
                              width={560}
                              height={500}
                              labelOverrides={labelOverrides}
                              onNodeHover={handleSankeyNodeHover}
                              onLinkHover={handleSankeyLinkHover}
                              compact={true}
                            />
                          ) : rightD3Data && 'steps' in rightD3Data ? (
                            <D3FunnelChart
                              steps={(rightD3Data as D3FunnelData).steps}
                              title=""
                              metricType={
                                (rightD3Data as D3FunnelData).metricType
                              }
                              width={430}
                              height={400}
                              labelOverrides={labelOverrides}
                              onStepHover={(idx) => {
                                if (idx === null) {
                                  setHoveredScreenKeys([]);
                                  return;
                                }
                                const label =
                                  (rightD3Data as any)?.steps?.[idx]?.label ||
                                  '';
                                const key = buildScreenKeyFromLabel(label);
                                setHoveredScreenKeys(key ? [key] : []);
                              }}
                              compact={true}
                              hideScreenshots
                            />
                          ) : (
                            <div className="text-center text-gray-500 py-10">
                              <p>No data available</p>
                            </div>
                          )}
                        </div>
                      </div>
                    )}

                  {/* D3 Visualization - Trend Line */}
                  {!isLoadingVisualization &&
                    !visualizationError &&
                    selectedVisualizationType === 'trend_line' &&
                    trendLineData &&
                    trendLineData.data_points?.length > 0 && (
                      <div className="overflow-x-auto w-full">
                        <D3TrendLineChart
                          dataPoints={getFilteredTrendData()}
                          pairSummaries={trendLineData.pair_summaries || []}
                          selectedPairs={selectedTrendPairs}
                          width={900}
                          height={500}
                          title={`Conversion Rate Trend (${selectedMetric})`}
                          granularity={trendGranularity}
                          metric={selectedMetric}
                          onPairHover={handleTrendLineHover}
                        />
                      </div>
                    )}

                  {/* Empty state */}
                  {!isLoadingVisualization &&
                    !visualizationError &&
                    !d3SankeyData &&
                    !d3FunnelData &&
                    !leftD3Data &&
                    !rightD3Data &&
                    !(
                      selectedVisualizationType === 'trend_line' &&
                      trendLineData
                    ) && (
                      <div className="bg-gray-50 dark:bg-gray-900/40 border border-gray-200 dark:border-gray-700 rounded-lg p-12 text-center h-full flex flex-col items-center justify-center">
                        <PresentationChartLineIcon className="w-16 h-16 text-gray-400 mx-auto mb-4" />
                        <p className="text-sm text-gray-600 dark:text-gray-300">
                          No visualization data available
                        </p>
                      </div>
                    )}
                </div>

                {/* AI Chat Panel - Right ~18%, height matched to siblings via stretch */}
                <div
                  className="border-l border-gray-200 dark:border-gray-700 pl-3 flex flex-col overflow-hidden"
                  style={{ width: '18%', flexShrink: 0 }}
                >
                  <div className="flex items-center mb-3">
                    <h4 className="font-medium text-purple-800 dark:text-purple-200 flex items-center text-sm">
                      <LightBulbIcon className="w-4 h-4 mr-1.5" />
                      AI Chat
                      {chatLoading && (
                        <div className="animate-spin rounded-full h-3 w-3 border-b-2 border-purple-600 ml-2"></div>
                      )}
                    </h4>
                  </div>

                  <div className="flex-1 overflow-y-auto bg-gray-50 dark:bg-gray-700/50 border border-gray-200 dark:border-gray-600 rounded-md p-3 space-y-3 mb-3">
                    {analysis.ai_insights && chatMessages.length === 0 && (
                      <div className="p-3 rounded-md text-sm bg-white dark:bg-gray-800 border border-purple-200 dark:border-purple-700">
                        <div className="flex items-center mb-1 text-xs uppercase tracking-wide text-gray-500 dark:text-gray-400">
                          AI
                        </div>
                        <div className="prose prose-sm dark:prose-invert max-w-none">
                          <ReactMarkdown
                            remarkPlugins={[remarkGfm, remarkBreaks]}
                          >
                            {preprocessLatex(analysis.ai_insights)}
                          </ReactMarkdown>
                        </div>
                      </div>
                    )}
                    {chatMessages.map((msg, idx) => (
                      <div
                        key={`${msg.role}-${idx}`}
                        className={`p-3 rounded-md text-sm ${
                          msg.role === 'assistant'
                            ? 'bg-white dark:bg-gray-800 border border-purple-200 dark:border-purple-700'
                            : 'bg-blue-50 dark:bg-blue-900/30 border border-blue-200 dark:border-blue-700'
                        }`}
                      >
                        <div className="flex items-center mb-1 text-xs uppercase tracking-wide text-gray-500 dark:text-gray-400">
                          {msg.role === 'assistant' ? 'AI' : 'You'}
                        </div>
                        <div className="prose prose-sm dark:prose-invert max-w-none">
                          <ReactMarkdown
                            remarkPlugins={[remarkGfm, remarkBreaks]}
                          >
                            {preprocessLatex(msg.content)}
                          </ReactMarkdown>
                        </div>
                      </div>
                    ))}
                  </div>

                  {chatError && (
                    <div className="text-sm text-red-600 dark:text-red-400 mb-2">
                      {chatError}
                    </div>
                  )}

                  <div className="mt-auto space-y-2">
                    <textarea
                      value={chatInput}
                      onChange={(e) => setChatInput(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' && !e.shiftKey) {
                          e.preventDefault();
                          handleSendChat();
                        }
                      }}
                      rows={2}
                      placeholder="Ask a question about this funnel..."
                      className="w-full px-3 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-purple-500 focus:border-purple-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-500 dark:placeholder-gray-400"
                    />
                    <button
                      onClick={handleSendChat}
                      disabled={chatLoading || !chatInput.trim()}
                      className="w-full inline-flex items-center justify-center px-3 py-2 text-sm font-medium text-white bg-purple-600 hover:bg-purple-700 rounded-md transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                    >
                      {chatLoading ? 'Thinking...' : 'Send'}
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Analysis Results Table - collapsed by default, expandable */}
          <div
            ref={baseDataTableRef}
            className="bg-white dark:bg-gray-800 rounded-lg border border-gray-200 dark:border-gray-700 shadow-sm"
          >
            <div
              role="button"
              tabIndex={0}
              onClick={() =>
                setAnalysisResultsExpanded(!analysisResultsExpanded)
              }
              onKeyDown={(e) =>
                e.key === 'Enter' &&
                setAnalysisResultsExpanded(!analysisResultsExpanded)
              }
              className="px-4 py-3 flex items-center justify-between border-b border-gray-200 dark:border-gray-700 bg-green-50 dark:bg-green-900/20 hover:bg-green-100 dark:hover:bg-green-900/30 transition-colors cursor-pointer rounded-t-lg"
              aria-expanded={analysisResultsExpanded}
            >
              <div className="flex items-center min-w-0">
                <ChevronDownIcon
                  className={`w-5 h-5 text-green-800 dark:text-green-200 transition-transform flex-shrink-0 mr-2 ${
                    analysisResultsExpanded ? 'rotate-180' : ''
                  }`}
                />
                <h3 className="font-medium text-green-800 dark:text-green-200 flex items-center">
                  <DocumentDuplicateIcon className="w-5 h-5 mr-2" />
                  Base Data Table
                </h3>
              </div>
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  fetchDebugQueries();
                }}
                disabled={isFetchingDebug}
                className={`flex items-center px-2 py-1 text-xs transition-colors border rounded flex-shrink-0 ml-2 ${
                  showDebugQueries
                    ? 'bg-green-100 dark:bg-green-900 text-green-700 dark:text-green-300 border-green-400 dark:border-green-600'
                    : 'text-gray-600 dark:text-gray-400 hover:text-gray-800 dark:hover:text-gray-200 border-gray-300 dark:border-gray-600'
                } ${isFetchingDebug ? 'opacity-50 cursor-not-allowed' : ''}`}
              >
                {isFetchingDebug
                  ? 'Loading...'
                  : showDebugQueries
                    ? 'Hide Debug'
                    : 'Debug'}
              </button>
            </div>

            {analysisResultsExpanded && (
              <>
                {/* Debug Queries Section */}
                {showDebugQueries && debugQueryHtml && (
                  <div className="p-4 border-b border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-900/50">
                    <div
                      className="prose dark:prose-invert max-w-none text-sm overflow-x-auto"
                      dangerouslySetInnerHTML={{ __html: debugQueryHtml }}
                    />
                  </div>
                )}

                <div className="p-4">
                  <EnhancedDataTable
                    data={queryResults}
                    title="Funnel Analysis Data"
                    statusMessage={
                      showingRerunResults
                        ? `Re-run results with ${queryResults.length} data points`
                        : `Shared analysis with ${queryResults.length} data points`
                    }
                  />
                </div>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default SharedFunnelPage;

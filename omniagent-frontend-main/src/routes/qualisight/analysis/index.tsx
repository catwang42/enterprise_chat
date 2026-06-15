import { useState, useEffect, useRef, useCallback } from 'react';
import { createPortal } from 'react-dom';
import { useNavigate } from 'react-router-dom';
import {
  ChevronDownIcon,
  ChevronUpIcon,
  MagnifyingGlassIcon,
  PlayIcon,
  CheckCircleIcon,
  ExclamationCircleIcon,
  ClockIcon,
  ArrowPathIcon,
  Bars3Icon,
  LanguageIcon,
  XMarkIcon,
} from '@heroicons/react/24/outline';
import { CITIES_DATA, getCitiesByCountry } from '@data/cities';
import { getBaseUrl } from '@helpers/utilsHelper';
import { QUALISIGHT_PATH } from '..';
import { BackendAnalysis, getQualiSightApiPath } from '../api';
import { QualiSightHeader } from '../components/QualiSightHeader';

export const QUALISIGHT_ANALYSIS_PATH = `${QUALISIGHT_PATH}/analysis`;

// ─── Types ────────────────────────────────────────────────────────────────────

type ServiceType = 'TRANSPORT' | 'FOOD';
type FeedbackSource =
  | 'CHAT'
  | 'PAX_FEEDBACK'
  | 'DAX_FEEDBACK'
  | 'SUPPORT_TICKETS'
  | 'FOOD_CHAT'
  | 'PAX_FEEDBACK_FOR_MERCHANT'
  | 'FOOD_SUPPORT';
type AnalysisMethod = 'CLUSTERING' | 'THEMATIC';

interface PreviewMessage {
  message_index: number;
  original_message: string;
  translated_message?: string | null;
  booking_code: string | null;
  feedback_source: string;
  created_at: string | null;
}

interface DataPreview {
  preview_id: string;
  total_messages_found: number;
  sampled_messages_count: number;
  is_sampled: boolean;
  sample_data: PreviewMessage[];
}

interface AnalysisResult {
  analysis_id: string;
  name: string;
  status: string;
  analysis_method: string;
  error_message?: string | null;
  progress_percentage?: number | null;
}

interface CityOption {
  city_name: string;
  country_code: string;
  country_name: string;
}

interface ChatReplayMessage {
  sender: string;
  message: string;
  time?: string | null;
  translated_message?: string | null;
}

interface ChatReplayTimelineEvent {
  label: string;
  time?: string | null;
  icon?: string | null;
}

interface ChatReplayMetadata {
  pax_chat_count?: number;
  dax_chat_count?: number;
  pax_call_count?: number;
  dax_call_count?: number;
  product?: string;
  traveller?: string;
  country_id?: string | number | null;
  city_id?: string | number | null;
  pu_name?: string | null;
  do_name?: string | null;
  booking_source?: string | null;
  dax_os?: string | null;
  cancel_reason?: string | null;
  created_at_local?: string | null;
  passenger_id?: string | number | null;
  driver_id?: string | number | null;
  time_zone?: string | null;
  error?: string | null;
}

interface ChatReplayData {
  transaction_id?: string;
  booking_code?: string;
  order_id?: string;
  status?: string;
  timeline_events?: ChatReplayTimelineEvent[];
  messages?: ChatReplayMessage[];
  metadata?: ChatReplayMetadata;
}

interface FilterState {
  service_type: ServiceType;
  start_date: string;
  end_date: string;
  booking_codes: string;
  country_ids: string[];
  city_ids: string[];
  taxi_types: string[];
  status_filters: string[];
  transport_product_filters: string[];
  order_status: string[];
  merchant_ids: string;
  food_product_filters: string[];
  max_records: number;
  chat_severity: string[];
  custom_sql_conditions: string;
}

interface PersistedPreviewCache {
  filters: FilterState;
  selectedSources: FeedbackSource[];
  preview: DataPreview;
  filtersCollapsed: boolean;
  previewPageSize: number;
}

// ─── Constants ────────────────────────────────────────────────────────────────

const QUALISIGHT_PREVIEW_CACHE_KEY = 'qualisight.analysis.preview-cache.v1';

const BOOKING_STATUSES = [
  'COMPLETED',
  'CANCELLED_DRIVER',
  'CANCELLED_PASSENGER',
  'CANCELLED_OPERATOR',
  'CANCELLED_PASSENGER_PRE_ALLOCATION',
  'UNALLOCATED',
];

const ORDER_STATUSES = [
  'COMPLETED',
  'PARTIAL_COMPLETED',
  'CANCELLED_PASSENGER',
  'CANCELLED_PASSENGER_PRE_ALLOCATION',
  'CANCELLED_PASSENGER_PRE_MEX_ACCEPTANCE',
  'CANCELLED_MERCHANT',
  'CANCELLED_MERCHANT_PRE_ALLOCATION',
  'CANCELLED_DRIVER',
  'CANCELLED_OPERATOR',
  'CANCELLED_OPERATOR_PRE_ALLOCATION',
  'UNALLOCATED',
  'ORDER_EXPIRED_PRE_MEX_ACCEPTANCE',
  'AUTH_FAILED',
  'MFA_AUTH_FAILED',
];

const TRANSPORT_PRODUCTS = [
  'AB',
  'AB Airport PU',
  'QuickAB',
  'Enterprise Share',
  'Rent',
  'AnyRide',
  'Intercity',
  'Multistop Rides',
  'Hitch',
  'High quality fleet',
  'Group Ride',
];

const FOOD_PRODUCTS = [
  'Meal For One',
  'Group Order',
  'Saver',
  'Standard',
  'Priority',
  'Drone Delivery',
];

const TRANSPORT_SOURCES: {
  id: FeedbackSource;
  label: string;
  description: string;
  icon: string;
}[] = [
  {
    id: 'SUPPORT_TICKETS',
    label: 'Support Ticket',
    description:
      'Customer support tickets text feedback (only support support form for now)',
    icon: '🎫',
  },
  {
    id: 'CHAT',
    label: 'PAX DAX Chat',
    description:
      'Customer conversations and messages from the PAX DAX chat platform',
    icon: '💬',
  },
  {
    id: 'PAX_FEEDBACK',
    label: 'Pax Feedback',
    description:
      'Passenger feedback—either cancelled trip feedback or post-trip feedback',
    icon: '🗣️',
  },
  {
    id: 'DAX_FEEDBACK',
    label: 'Dax Feedback',
    description: 'Feedback given by drivers about transport rides',
    icon: '🚗',
  },
];

const FOOD_SOURCES: {
  id: FeedbackSource;
  label: string;
  description: string;
  icon: string;
}[] = [
  {
    id: 'FOOD_SUPPORT',
    label: 'Support Tickets',
    description:
      'Customer support tickets text feedback (only support support form for now)',
    icon: '🎫',
  },
  {
    id: 'FOOD_CHAT',
    label: 'Customer Chat',
    description:
      'Customer conversations and messages related to food orders and inquiries',
    icon: '💬',
  },
  {
    id: 'PAX_FEEDBACK_FOR_MERCHANT',
    label: 'Pax Feedback for Merchant',
    description: 'Feedback given by passengers about merchants for food orders',
    icon: '⭐',
  },
  {
    id: 'PAX_FEEDBACK',
    label: 'Pax Feedback',
    description: 'Feedback given by passengers about food orders and delivery',
    icon: '🗣️',
  },
  {
    id: 'DAX_FEEDBACK',
    label: 'Dax Feedback',
    description: 'Feedback given by drivers about food orders and delivery',
    icon: '🚗',
  },
];

const CHAT_SEVERITY_OPTIONS = [
  { id: 'no_comms', label: 'No Communication' },
  { id: 'call_only', label: 'Call Only' },
  { id: 'handshake', label: 'Handshake (1–4 msgs)' },
  { id: 'low', label: 'Low (5–7 msgs)' },
  { id: 'mid', label: 'Mid (8–12 msgs)' },
  { id: 'high', label: 'High (13–16 msgs)' },
  { id: 'very_high', label: 'Very High (17+ msgs)' },
];

/** Statuses the backend actually sets during analysis (no misleading steps). */
const CLUSTERING_STATUS_STEPS = [
  'PENDING',
  'EXTRACTING_DATA',
  'GENERATING_EMBEDDINGS',
  'COMPLETED',
];

const THEMATIC_STATUS_STEPS = [
  'PENDING',
  'EXTRACTING_DATA',
  'THEMATIC_ANALYZING',
  'COMPLETED',
];

function uniquePreserveOrder<T>(items: T[]): T[] {
  return Array.from(new Set(items));
}

function statusLabel(s: string): string {
  return s
    .replace(/_/g, ' ')
    .toLowerCase()
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

function formatMessageDate(value: string | null | undefined): string {
  if (!value) return 'Unknown';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleString();
}

function getChatRole(sender: unknown): 'pax' | 'dax' | 'sys' | 'other' {
  const normalized = String(sender ?? 'UNKNOWN')
    .trim()
    .toUpperCase();
  if (normalized.includes('PAX')) return 'pax';
  if (normalized.includes('DAX')) return 'dax';
  if (normalized.includes('SYS') || normalized.includes('SYSTEM')) return 'sys';
  return 'other';
}

function normalizeChatReplayData(input: unknown): ChatReplayData {
  const raw = (input ?? {}) as Record<string, unknown>;
  const rawMessages = Array.isArray(raw.messages) ? raw.messages : [];
  const rawTimeline = Array.isArray(raw.timeline_events)
    ? raw.timeline_events
    : [];
  const metadata =
    raw.metadata && typeof raw.metadata === 'object'
      ? (raw.metadata as ChatReplayMetadata)
      : {};
  const messages: ChatReplayMessage[] = rawMessages.map((item) => {
    const row = (item ?? {}) as Record<string, unknown>;
    return {
      sender: String(row.sender ?? 'UNKNOWN'),
      message: String(row.message ?? ''),
      time: row.time == null ? null : String(row.time),
      translated_message:
        row.translated_message == null ? null : String(row.translated_message),
    };
  });
  const timeline_events: ChatReplayTimelineEvent[] = rawTimeline.map((item) => {
    const row = (item ?? {}) as Record<string, unknown>;
    return {
      label: String(row.label ?? ''),
      time: row.time == null ? null : String(row.time),
      icon: row.icon == null ? null : String(row.icon),
    };
  });

  return {
    transaction_id:
      raw.transaction_id == null ? undefined : String(raw.transaction_id),
    booking_code:
      raw.booking_code == null ? undefined : String(raw.booking_code),
    order_id: raw.order_id == null ? undefined : String(raw.order_id),
    status: raw.status == null ? undefined : String(raw.status),
    timeline_events,
    messages,
    metadata,
  };
}

function parseTimestampForSort(value: string | null | undefined): number {
  if (!value) return Infinity;
  const raw = String(value);
  const parsed = Date.parse(raw);
  if (!Number.isNaN(parsed)) return parsed;
  const normalized = raw.includes(' ') ? raw.replace(' ', 'T') : raw;
  const utcParsed = Date.parse(
    normalized.endsWith('Z') || /[+-]\d{2}:\d{2}$/.test(normalized)
      ? normalized
      : `${normalized}Z`,
  );
  return Number.isNaN(utcParsed) ? 0 : utcParsed;
}

function formatTimeOnly(value: string | null | undefined): string {
  if (!value) return '';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return '';
  return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

function formatDateSeparator(value: string | null | undefined): string {
  if (!value) return '';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return '';
  return d.toLocaleDateString([], {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });
}

function isImageLikeMessage(value: string): boolean {
  const msg = value.toLowerCase();
  return (
    msg.startsWith('image/') ||
    msg.includes('[photo]') ||
    (msg.startsWith('http') &&
      (msg.includes('.jpg') ||
        msg.includes('.jpeg') ||
        msg.includes('.png') ||
        msg.includes('rich-media')))
  );
}

function defaultEndDate(): string {
  return new Date().toISOString().slice(0, 10);
}

function defaultStartDate(): string {
  const d = new Date();
  d.setDate(d.getDate() - 6);
  return d.toISOString().slice(0, 10);
}

// ─── Sub-components ───────────────────────────────────────────────────────────

function SectionHeader({
  step,
  title,
  subtitle,
}: {
  step: number;
  title: string;
  subtitle?: string;
}) {
  return (
    <div className="flex items-start gap-3 mb-5">
      <div className="flex-shrink-0 w-7 h-7 rounded-full bg-green-600 text-white text-sm font-semibold flex items-center justify-center">
        {step}
      </div>
      <div>
        <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100">
          {title}
        </h2>
        {subtitle && (
          <p className="text-sm text-gray-500 dark:text-gray-400">{subtitle}</p>
        )}
      </div>
    </div>
  );
}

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

  useEffect(() => {
    if (!searchTerm) {
      setFilteredOptions(options);
    } else {
      setFilteredOptions(
        options.filter((option) =>
          option.toLowerCase().includes(searchTerm.toLowerCase()),
        ),
      );
    }
  }, [searchTerm, options]);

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
      onChange([...new Set([...selectedValues, ...filteredOptions])]);
    }
  };

  const clearAll = () => onChange([]);

  const displayText =
    selectedValues.length === 0
      ? placeholder
      : selectedValues.length === 1
        ? selectedValues[0]
        : `${selectedValues.length} selected`;

  return (
    <div className="relative" ref={dropdownRef}>
      <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
        {label}
      </label>

      <button
        type="button"
        className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-green-500 flex items-center justify-between text-left"
        onClick={() => setIsOpen(!isOpen)}
      >
        <span className="text-gray-900 dark:text-gray-100 truncate">
          {displayText}
        </span>
        <ChevronDownIcon
          className={`w-4 h-4 text-gray-400 transition-transform flex-shrink-0 ml-1 ${isOpen ? 'rotate-180' : ''}`}
        />
      </button>

      {isOpen && (
        <div className="absolute z-50 w-full mt-1 bg-white dark:bg-gray-700 border border-gray-300 dark:border-gray-600 rounded shadow-lg overflow-hidden flex flex-col max-h-72">
          <div className="p-2 border-b border-gray-200 dark:border-gray-600">
            <div className="relative">
              <MagnifyingGlassIcon className="absolute left-2 top-1/2 transform -translate-y-1/2 w-4 h-4 text-gray-400" />
              <input
                ref={searchInputRef}
                type="text"
                className="w-full border border-gray-300 dark:border-gray-600 rounded focus:outline-none focus:ring-1 focus:ring-green-500 focus:border-green-500 bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 placeholder-gray-500 dark:placeholder-gray-400 pl-8 pr-6 py-2 text-sm"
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
                  <XMarkIcon className="w-4 h-4 text-gray-400 hover:text-gray-600" />
                </button>
              )}
            </div>
          </div>

          <div className="p-2 border-b border-gray-200 dark:border-gray-600 flex justify-between">
            <button
              type="button"
              className="text-sm text-blue-600 dark:text-blue-400 hover:text-blue-800 dark:hover:text-blue-300 underline"
              onClick={handleSelectAll}
            >
              {selectedValues.length === filteredOptions.length
                ? 'Deselect All'
                : 'Select All'}
            </button>
            <button
              type="button"
              className="text-sm text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-200 underline"
              onClick={clearAll}
            >
              Clear All
            </button>
          </div>

          <div className="h-48 overflow-y-auto">
            {filteredOptions.length === 0 ? (
              <div className="px-3 py-2 text-sm text-gray-500 dark:text-gray-400 text-center">
                No options found
              </div>
            ) : (
              filteredOptions.map((option) => {
                const isSelected = selectedValues.includes(option);
                return (
                  <button
                    key={option}
                    type="button"
                    className="w-full text-left px-3 py-2 text-sm hover:bg-gray-100 dark:hover:bg-gray-600 focus:outline-none focus:bg-gray-100 dark:focus:bg-gray-600 flex items-center"
                    onClick={() => handleToggleOption(option)}
                  >
                    <input
                      type="checkbox"
                      checked={isSelected}
                      onChange={() => {}}
                      className="mr-2 text-green-600 focus:ring-green-500 border-gray-300 dark:border-gray-600 rounded"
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

// ─── Main Component ───────────────────────────────────────────────────────────

export default function QualiSightAnalysisPage() {
  const navigate = useNavigate();
  const baseUrl = getBaseUrl();
  const qualisightPath = getQualiSightApiPath(baseUrl);

  // Wizard step: 'filters' | 'sources' | 'preview' | 'config' | 'progress'
  const [step, setStep] = useState<
    'filters' | 'sources' | 'preview' | 'config' | 'progress'
  >('filters');

  const [filters, setFilters] = useState<FilterState>({
    service_type: 'TRANSPORT',
    start_date: defaultStartDate(),
    end_date: defaultEndDate(),
    booking_codes: '',
    country_ids: [],
    city_ids: [],
    taxi_types: [],
    status_filters: [],
    transport_product_filters: [],
    order_status: [],
    merchant_ids: '',
    food_product_filters: [],
    max_records: 300000,
    chat_severity: [],
    custom_sql_conditions: '',
  });

  const [filtersCollapsed, setFiltersCollapsed] = useState(false);
  const [showMoreFilters, setShowMoreFilters] = useState(false);
  const [selectedSources, setSelectedSources] = useState<FeedbackSource[]>([
    'SUPPORT_TICKETS',
  ]);
  const [cityOptions, setCityOptions] = useState<CityOption[]>([]);
  const [countryOptions, setCountryOptions] = useState<string[]>([]);

  // Preview state
  const [preview, setPreview] = useState<DataPreview | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [previewPageSize, setPreviewPageSize] = useState(25);
  const [previewPage, setPreviewPage] = useState(1);
  const [translatingMessageIndex, setTranslatingMessageIndex] = useState<
    number | null
  >(null);
  const [chatReplayOpen, setChatReplayOpen] = useState(false);
  const [chatReplayLoading, setChatReplayLoading] = useState(false);
  const [chatReplayError, setChatReplayError] = useState<string | null>(null);
  const [chatReplayData, setChatReplayData] = useState<ChatReplayData | null>(
    null,
  );
  const [chatReplayTranslating, setChatReplayTranslating] = useState(false);
  const [chatReplayShowTranslated, setChatReplayShowTranslated] =
    useState(false);
  const chatReplayRequestRef = useRef(0);
  const previewFetchAbortRef = useRef<AbortController | null>(null);
  const restoringPreviewCacheRef = useRef(false);

  // Analysis config
  const [analysisName, setAnalysisName] = useState('');
  const [analysisMethod, setAnalysisMethod] =
    useState<AnalysisMethod>('CLUSTERING');
  const [maxTopics, setMaxTopics] = useState(10);
  const [customFocusPrompt, setCustomFocusPrompt] = useState('');
  const [clusteringGranularity, setClusteringGranularity] =
    useState<string>('balanced');

  // Analysis progress
  const [analysis, setAnalysis] = useState<AnalysisResult | null>(null);
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [analysisSubmitting, setAnalysisSubmitting] = useState(false);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const pf = filters;

  const summarizeList = (items: string[], maxVisible = 2): string => {
    if (items.length <= maxVisible) return items.join(', ');
    const remaining = items.length - maxVisible;
    return `${items.slice(0, maxVisible).join(', ')} +${remaining} more`;
  };

  const sourceNameById: Record<string, string> = {
    SUPPORT_TICKETS: 'Support Ticket',
    CHAT: 'PAX DAX Chat',
    FOOD_SUPPORT: 'Support Tickets',
    FOOD_CHAT: 'Customer Chat',
    PAX_FEEDBACK_FOR_MERCHANT: 'Pax Feedback for Merchant',
    PAX_FEEDBACK: 'Pax Feedback',
    DAX_FEEDBACK: 'Dax Feedback',
  };

  const activeFilterSummary: Array<{
    key: string;
    label: string;
    value: string;
  }> = [];
  activeFilterSummary.push({
    key: 'service',
    label: 'Service',
    value: statusLabel(pf.service_type),
  });
  activeFilterSummary.push({
    key: 'date',
    label: 'Date',
    value: `${pf.start_date} to ${pf.end_date}`,
  });
  if (selectedSources.length) {
    activeFilterSummary.push({
      key: 'sources',
      label: 'Sources',
      value: summarizeList(
        selectedSources.map((s) => sourceNameById[s] || s),
        2,
      ),
    });
  }
  if (pf.booking_codes.trim()) {
    const ids = pf.booking_codes
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);
    if (ids.length) {
      activeFilterSummary.push({
        key: 'booking_codes',
        label:
          pf.service_type === 'FOOD'
            ? 'Booking Code / Order ID'
            : 'Booking Code',
        value: summarizeList(ids, 2),
      });
    }
  }
  if (pf.country_ids.length) {
    activeFilterSummary.push({
      key: 'country',
      label: 'Country',
      value: summarizeList(pf.country_ids, 2),
    });
  }
  if (pf.city_ids.length) {
    activeFilterSummary.push({
      key: 'city',
      label: 'City',
      value: summarizeList(pf.city_ids, 2),
    });
  }
  if (pf.service_type === 'TRANSPORT') {
    if (pf.transport_product_filters.length) {
      activeFilterSummary.push({
        key: 'transport_product',
        label: 'Product',
        value: summarizeList(pf.transport_product_filters, 2),
      });
    }
    if (pf.status_filters.length) {
      activeFilterSummary.push({
        key: 'booking_state',
        label: 'Booking State',
        value: summarizeList(pf.status_filters, 2),
      });
    }
    if (pf.taxi_types.length) {
      activeFilterSummary.push({
        key: 'taxi_type',
        label: 'Taxi Type ID',
        value: summarizeList(pf.taxi_types, 2),
      });
    }
    if (pf.chat_severity.length) {
      activeFilterSummary.push({
        key: 'chat_severity',
        label: 'Chat Severity',
        value: summarizeList(pf.chat_severity.map(statusLabel), 2),
      });
    }
  } else {
    if (pf.food_product_filters.length) {
      activeFilterSummary.push({
        key: 'food_product',
        label: 'Product',
        value: summarizeList(pf.food_product_filters, 2),
      });
    }
    if (pf.order_status.length) {
      activeFilterSummary.push({
        key: 'order_status',
        label: 'Order Status',
        value: summarizeList(pf.order_status, 2),
      });
    }
    if (pf.merchant_ids.trim()) {
      const merchants = pf.merchant_ids
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      if (merchants.length) {
        activeFilterSummary.push({
          key: 'merchant_ids',
          label: 'Merchant IDs',
          value: summarizeList(merchants, 2),
        });
      }
    }
  }
  if (pf.custom_sql_conditions.trim()) {
    activeFilterSummary.push({
      key: 'custom_sql',
      label: 'Custom SQL',
      value: 'Applied',
    });
  }

  const patchFilter = <K extends keyof FilterState>(
    key: K,
    value: FilterState[K],
  ) => setFilters((prev) => ({ ...prev, [key]: value }));

  // Sources depend on service type
  const availableSources =
    filters.service_type === 'TRANSPORT' ? TRANSPORT_SOURCES : FOOD_SOURCES;

  const clearPersistedPreviewCache = useCallback(() => {
    try {
      window.sessionStorage.removeItem(QUALISIGHT_PREVIEW_CACHE_KEY);
    } catch {
      // Ignore storage errors (private mode, quota, etc.)
    }
  }, []);

  const persistPreviewCache = useCallback(
    (
      dataPreview: DataPreview,
      collapsed = filtersCollapsed,
      pageSize = previewPageSize,
    ) => {
      const payload: PersistedPreviewCache = {
        filters,
        selectedSources,
        preview: dataPreview,
        filtersCollapsed: collapsed,
        previewPageSize: pageSize,
      };
      try {
        window.sessionStorage.setItem(
          QUALISIGHT_PREVIEW_CACHE_KEY,
          JSON.stringify(payload),
        );
      } catch {
        // Ignore storage errors (private mode, quota, etc.)
      }
    },
    [filters, selectedSources, filtersCollapsed, previewPageSize],
  );

  useEffect(() => {
    let timerId: number | null = null;
    try {
      const raw = window.sessionStorage.getItem(QUALISIGHT_PREVIEW_CACHE_KEY);
      if (!raw) return () => {};
      const parsed = JSON.parse(raw) as Partial<PersistedPreviewCache>;
      if (
        !parsed.preview ||
        typeof parsed.preview.preview_id !== 'string' ||
        !Array.isArray(parsed.selectedSources) ||
        !parsed.filters
      ) {
        return () => {};
      }

      restoringPreviewCacheRef.current = true;
      setFilters(parsed.filters as FilterState);
      setSelectedSources(parsed.selectedSources as FeedbackSource[]);
      setPreview(parsed.preview as DataPreview);
      setFiltersCollapsed(parsed.filtersCollapsed ?? true);
      setPreviewPageSize(parsed.previewPageSize ?? 25);
      setStep('preview');

      timerId = window.setTimeout(() => {
        restoringPreviewCacheRef.current = false;
      }, 0);
    } catch {
      // Ignore parse/storage errors and continue with fresh state.
    }

    return () => {
      if (timerId != null) window.clearTimeout(timerId);
      restoringPreviewCacheRef.current = false;
    };
  }, []);

  // Reset selected sources when service type changes (default to Support)
  useEffect(() => {
    if (restoringPreviewCacheRef.current) return;
    setSelectedSources(
      filters.service_type === 'TRANSPORT'
        ? ['SUPPORT_TICKETS']
        : ['FOOD_SUPPORT'],
    );
  }, [filters.service_type]);

  useEffect(() => {
    if (!preview) return;
    if (step === 'filters' || step === 'sources') return;
    persistPreviewCache(preview);
  }, [preview, step, persistPreviewCache]);

  useEffect(() => {
    setPreviewPage(1);
  }, [preview?.preview_id, previewPageSize]);

  const totalPreviewPages = preview
    ? Math.max(1, Math.ceil(preview.sample_data.length / previewPageSize))
    : 1;
  const pagedPreviewMessages = preview
    ? preview.sample_data.slice(
        (previewPage - 1) * previewPageSize,
        previewPage * previewPageSize,
      )
    : [];

  const handleTranslateMessage = async (messageIndex: number) => {
    if (!preview) return;
    try {
      setTranslatingMessageIndex(messageIndex);
      const res = await fetch(
        `${qualisightPath}/translate-message/${preview.preview_id}/${messageIndex}`,
        {
          method: 'POST',
          credentials: 'include',
        },
      );
      if (!res.ok) return;
      const data = (await res.json()) as { translated_message?: string };
      if (!data.translated_message) return;
      setPreview((prev) => {
        if (!prev) return prev;
        return {
          ...prev,
          sample_data: prev.sample_data.map((msg) =>
            msg.message_index === messageIndex
              ? { ...msg, translated_message: data.translated_message || null }
              : msg,
          ),
        };
      });
    } finally {
      setTranslatingMessageIndex(null);
    }
  };

  const handleOpenChatReplay = async (msg: PreviewMessage) => {
    if (!msg.booking_code) return;
    chatReplayRequestRef.current += 1;
    const requestId = chatReplayRequestRef.current;
    setChatReplayOpen(true);
    setChatReplayLoading(true);
    setChatReplayError(null);
    setChatReplayData(null);
    setChatReplayShowTranslated(false);
    try {
      const dateParam = (msg.created_at || '').slice(0, 10);
      const query = dateParam ? `?date=${encodeURIComponent(dateParam)}` : '';
      const res = await fetch(
        `${qualisightPath}/chat-replay/${encodeURIComponent(msg.booking_code)}${query}`,
        { credentials: 'include' },
      );
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(
          (err as { detail?: string }).detail || 'Failed to load chat replay',
        );
      }
      const data = await res.json();
      if (requestId !== chatReplayRequestRef.current) return;
      setChatReplayData(normalizeChatReplayData(data));
    } catch (e) {
      if (requestId !== chatReplayRequestRef.current) return;
      setChatReplayError((e as Error).message);
    } finally {
      if (requestId === chatReplayRequestRef.current) {
        setChatReplayLoading(false);
      }
    }
  };

  const closeChatReplay = () => {
    chatReplayRequestRef.current += 1;
    setChatReplayLoading(false);
    setChatReplayShowTranslated(false);
    setChatReplayOpen(false);
  };

  const handleTranslateChatReplay = async () => {
    const messages = chatReplayData?.messages ?? [];
    if (messages.length === 0) return;
    if (chatReplayShowTranslated) {
      setChatReplayShowTranslated(false);
      return;
    }
    const untranslated = messages.filter(
      (m) => m.sender !== 'SYS' && !m.translated_message && m.message,
    );
    if (untranslated.length === 0) {
      setChatReplayShowTranslated(true);
      return;
    }
    try {
      setChatReplayTranslating(true);
      const res = await fetch(`${qualisightPath}/translate-messages-batch`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({ messages: untranslated.map((m) => m.message) }),
      });
      if (!res.ok) return;
      const data = (await res.json()) as { translated_messages?: string[] };
      const translated = data.translated_messages || [];
      setChatReplayData((prev) => {
        if (!prev?.messages) return prev;
        let cursor = 0;
        return {
          ...prev,
          messages: prev.messages.map((m) => {
            if (m.sender !== 'SYS' && !m.translated_message) {
              const val =
                translated[cursor] || m.translated_message || m.message;
              cursor += 1;
              return { ...m, translated_message: val };
            }
            return { ...m };
          }),
        };
      });
      setChatReplayShowTranslated(true);
    } finally {
      setChatReplayTranslating(false);
    }
  };

  // Align with Funnelytics omniagent-web: source cities from static city dataset.
  useEffect(() => {
    setCountryOptions(
      Array.from(
        new Set(CITIES_DATA.map((c) => c.country_code).filter(Boolean)),
      ).sort(),
    );
  }, []);

  useEffect(() => {
    const selectedCountryCodes = Array.from(new Set(pf.country_ids));

    if (selectedCountryCodes.length === 0) {
      setCityOptions(CITIES_DATA);
      return;
    }

    const allCities = selectedCountryCodes.flatMap((countryCode) =>
      getCitiesByCountry(countryCode),
    );
    const uniqueCities = allCities.filter(
      (city, index, self) =>
        index ===
        self.findIndex(
          (c) =>
            c.city_name === city.city_name &&
            c.country_code === city.country_code,
        ),
    );
    setCityOptions(uniqueCities);
  }, [pf.country_ids]);

  // ── API calls ──────────────────────────────────────────────────────────────

  const buildRequestBody = useCallback(
    (sourcesToUse?: FeedbackSource[]) => {
      const sources = sourcesToUse ?? selectedSources;
      const bookingFilter: Record<string, unknown> = {
        service_type: pf.service_type,
        start_date: new Date(pf.start_date).toISOString(),
        end_date: new Date(`${pf.end_date}T23:59:59`).toISOString(),
        max_records: pf.max_records,
        // Backend filter service expects iterable arrays, not null/undefined.
        country: [],
        city: [],
        booking_code: [],
        product_lines: [],
        feedback_sources: sources,
      };

      if (pf.booking_codes.trim()) {
        bookingFilter.booking_code = pf.booking_codes
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean);
      }
      if (pf.country_ids.length) bookingFilter.country = pf.country_ids;
      if (pf.city_ids.length) bookingFilter.city = pf.city_ids;
      if (pf.service_type === 'TRANSPORT') {
        if (pf.taxi_types.length) bookingFilter.taxi_types = pf.taxi_types;
        if (pf.status_filters.length)
          bookingFilter.status_filters = pf.status_filters;
        if (pf.transport_product_filters.length)
          bookingFilter.transport_product_filters =
            pf.transport_product_filters;
        if (pf.chat_severity.length)
          bookingFilter.chat_severity = pf.chat_severity;
      } else {
        if (pf.order_status.length)
          bookingFilter.order_status = pf.order_status;
        if (pf.merchant_ids.trim())
          bookingFilter.merchant_ids = pf.merchant_ids
            .split(',')
            .map((s) => s.trim())
            .filter(Boolean);
        if (pf.food_product_filters.length)
          bookingFilter.food_product_filters = pf.food_product_filters;
      }
      if (pf.custom_sql_conditions.trim())
        bookingFilter.custom_sql_conditions = pf.custom_sql_conditions.trim();

      return {
        filters: bookingFilter,
        feedback_sources: sources,
      };
    },
    [pf, selectedSources],
  );

  const handleFetchPreview = async () => {
    if (previewFetchAbortRef.current) {
      previewFetchAbortRef.current.abort();
    }
    const controller = new AbortController();
    previewFetchAbortRef.current = controller;
    setPreviewLoading(true);
    setPreviewError(null);
    setPreview(null);
    try {
      const body = buildRequestBody();
      const res = await fetch(`${qualisightPath}/get-data`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify(body),
        signal: controller.signal,
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(
          (err as { detail?: string }).detail || `Error ${res.status}`,
        );
      }
      const data: DataPreview = await res.json();
      setPreview(data);
      setFiltersCollapsed(true);
      setStep('preview');
      persistPreviewCache(data, true, previewPageSize);
    } catch (e) {
      if ((e as Error).name !== 'AbortError') {
        setPreviewError((e as Error).message);
      }
    } finally {
      if (previewFetchAbortRef.current === controller) {
        previewFetchAbortRef.current = null;
      }
      setPreviewLoading(false);
    }
  };

  const handleRunAnalysis = async () => {
    if (!preview) return;
    setAnalysisError(null);
    setAnalysis(null);
    setAnalysisSubmitting(true);
    try {
      const body: Record<string, unknown> = {
        name: analysisName || 'My Analysis',
        description: null,
        analysis_method: analysisMethod,
      };
      if (analysisMethod === 'THEMATIC') {
        body.max_topics = maxTopics;
        if (customFocusPrompt.trim())
          body.custom_focus_prompt = customFocusPrompt.trim();
      }
      if (analysisMethod === 'CLUSTERING')
        body.clustering_granularity = clusteringGranularity;
      const res = await fetch(
        `${qualisightPath}/analyze/${preview.preview_id}`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'include',
          body: JSON.stringify(body),
        },
      );
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(
          (err as { detail?: string }).detail || `Error ${res.status}`,
        );
      }
      const result: BackendAnalysis = await res.json();
      const normalized: AnalysisResult = {
        analysis_id: result.analysis_id,
        name: result.name,
        status: result.status ?? 'PENDING',
        analysis_method: result.analysis_method ?? analysisMethod,
        error_message: result.error_message ?? null,
        progress_percentage: result.progress_percentage ?? null,
      };
      setAnalysis(normalized);
      setStep('progress'); // only transition once we have the analysis record

      if (normalized.status !== 'COMPLETED' && normalized.status !== 'FAILED') {
        if (pollRef.current) clearInterval(pollRef.current);
        pollRef.current = setInterval(async () => {
          try {
            const pollRes = await fetch(
              `${qualisightPath}/analyses/${normalized.analysis_id}`,
              {
                credentials: 'include',
              },
            );
            if (!pollRes.ok) return;
            const polled: BackendAnalysis = await pollRes.json();
            const nextState: AnalysisResult = {
              analysis_id: polled.analysis_id,
              name: polled.name,
              status: polled.status ?? 'PENDING',
              analysis_method: polled.analysis_method ?? analysisMethod,
              error_message: polled.error_message ?? null,
              progress_percentage: polled.progress_percentage ?? null,
            };
            setAnalysis(nextState);
            if (
              nextState.status === 'COMPLETED' ||
              nextState.status === 'FAILED'
            ) {
              if (pollRef.current) clearInterval(pollRef.current);
              pollRef.current = null;
            }
          } catch {
            // Continue polling on transient failures.
          }
        }, 3000);
      }
    } catch (e) {
      setAnalysisError((e as Error).message);
    } finally {
      setAnalysisSubmitting(false);
    }
  };

  const handleStopFetchPreview = () => {
    if (previewFetchAbortRef.current) {
      previewFetchAbortRef.current.abort();
      previewFetchAbortRef.current = null;
    }
  };

  const handleClearFilters = () => {
    // If a preview request is in flight, cancel it before resetting state.
    handleStopFetchPreview();

    const defaultServiceType = pf.service_type;
    setFilters({
      service_type: defaultServiceType,
      start_date: defaultStartDate(),
      end_date: defaultEndDate(),
      booking_codes: '',
      country_ids: [],
      city_ids: [],
      taxi_types: [],
      status_filters: [],
      transport_product_filters: [],
      order_status: [],
      merchant_ids: '',
      food_product_filters: [],
      max_records: 300000,
      chat_severity: [],
      custom_sql_conditions: '',
    });

    // Sources are tracked separately from `filters`.
    setSelectedSources(
      defaultServiceType === 'TRANSPORT'
        ? ['SUPPORT_TICKETS']
        : ['FOOD_SUPPORT'],
    );

    setShowMoreFilters(false);
    setPreview(null);
    setPreviewError(null);
    setPreviewPage(1);
    clearPersistedPreviewCache();
  };

  const handleResetToDefaultState = () => {
    // Cancel any in-flight preview fetch before resetting.
    handleStopFetchPreview();

    // Stop analysis polling if user resets in the middle of flow.
    if (pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }

    setFilters({
      service_type: 'TRANSPORT',
      start_date: defaultStartDate(),
      end_date: defaultEndDate(),
      booking_codes: '',
      country_ids: [],
      city_ids: [],
      taxi_types: [],
      status_filters: [],
      transport_product_filters: [],
      order_status: [],
      merchant_ids: '',
      food_product_filters: [],
      max_records: 300000,
      chat_severity: [],
      custom_sql_conditions: '',
    });
    setSelectedSources(['SUPPORT_TICKETS']);

    setFiltersCollapsed(false);
    setShowMoreFilters(false);
    setStep('filters');

    setPreview(null);
    setPreviewError(null);
    setPreviewPage(1);
    setPreviewPageSize(25);

    setTranslatingMessageIndex(null);

    setChatReplayOpen(false);
    setChatReplayLoading(false);
    setChatReplayError(null);
    setChatReplayData(null);
    setChatReplayTranslating(false);
    setChatReplayShowTranslated(false);
    chatReplayRequestRef.current += 1;

    setAnalysis(null);
    setAnalysisError(null);
    setAnalysisSubmitting(false);
    setAnalysisName('');
    setAnalysisMethod('CLUSTERING');
    setMaxTopics(10);
    setClusteringGranularity('balanced');

    clearPersistedPreviewCache();
  };

  useEffect(() => {
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
      if (previewFetchAbortRef.current) {
        previewFetchAbortRef.current.abort();
        previewFetchAbortRef.current = null;
      }
    };
  }, []);

  useEffect(() => {
    if (!chatReplayOpen) return () => {};
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        closeChatReplay();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [chatReplayOpen]);

  // ── Render helpers ─────────────────────────────────────────────────────────

  const stepsToShow =
    (analysis?.analysis_method ?? analysisMethod) === 'CLUSTERING'
      ? CLUSTERING_STATUS_STEPS
      : THEMATIC_STATUS_STEPS;

  const progressStepIndex = analysis
    ? Math.max(stepsToShow.indexOf(analysis.status), 0)
    : 0;

  // ── Render ─────────────────────────────────────────────────────────────────

  return (
    <div className="min-h-screen w-full bg-gray-50 dark:bg-gray-900 overflow-y-auto">
      <div className="w-full px-6 py-8">
        {/* ── QualiSight header with My Analyses */}
        <QualiSightHeader />
        <div className="mb-6">
          <h2 className="text-lg font-semibold text-gray-900 dark:text-white">
            New Analysis
          </h2>
          <p className="text-sm text-gray-500 dark:text-gray-400">
            Configure filters, preview data, then run qualitative analysis
          </p>
        </div>

        {/* ══════════════════════════════════════════════════════════
            Data Filters
        ══════════════════════════════════════════════════════════ */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-200 dark:border-gray-700 p-6 mb-4">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100">
              Data Filters
            </h2>
            <button
              type="button"
              onClick={() => setFiltersCollapsed((c) => !c)}
              className="p-1 rounded text-gray-400 hover:text-gray-600 dark:hover:text-gray-300"
              title={filtersCollapsed ? 'Expand' : 'Collapse'}
            >
              {filtersCollapsed ? (
                <ChevronDownIcon className="w-5 h-5" />
              ) : (
                <ChevronUpIcon className="w-5 h-5" />
              )}
            </button>
          </div>

          {!filtersCollapsed && (
            <div id="filtersContent">
              {/* Common filters row */}
              <div className="mb-6 grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3">
                <div className="w-full">
                  <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                    Start Date
                  </label>
                  <input
                    type="date"
                    value={pf.start_date}
                    onChange={(e) => patchFilter('start_date', e.target.value)}
                    className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-green-500"
                  />
                </div>
                <div className="w-full">
                  <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                    End Date
                  </label>
                  <input
                    type="date"
                    value={pf.end_date}
                    onChange={(e) => patchFilter('end_date', e.target.value)}
                    className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-green-500"
                  />
                </div>
                <div className="w-full">
                  <MultiSelectDropdown
                    label="Country"
                    options={countryOptions}
                    selectedValues={pf.country_ids}
                    onChange={(values) => patchFilter('country_ids', values)}
                    placeholder="All Countries"
                  />
                </div>
                <div className="w-full">
                  <MultiSelectDropdown
                    label="City Name"
                    options={cityOptions.map((city) => city.city_name)}
                    selectedValues={pf.city_ids}
                    onChange={(values) => patchFilter('city_ids', values)}
                    placeholder="All Cities"
                  />
                </div>
              </div>

              {/* Service Type Tabs */}
              <div className="mb-6">
                <div
                  role="tablist"
                  aria-label="Service type"
                  className="flex gap-2"
                >
                  {(['TRANSPORT', 'FOOD'] as ServiceType[]).map((t) => {
                    const isActive = pf.service_type === t;
                    return (
                      <button
                        key={t}
                        role="tab"
                        type="button"
                        aria-selected={isActive}
                        onClick={() => patchFilter('service_type', t)}
                        className={`flex-1 px-4 py-2.5 text-sm font-semibold rounded-lg border transition-all ${
                          isActive
                            ? 'bg-green-600 text-white border-green-600 shadow-sm'
                            : 'bg-white dark:bg-gray-700 border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-300 hover:border-green-300 dark:hover:border-green-600'
                        }`}
                      >
                        {t === 'TRANSPORT' ? 'Transport' : 'Food'}
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Service-specific filters */}
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
                <div>
                  <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                    {pf.service_type === 'FOOD'
                      ? 'Booking Code / Order ID'
                      : 'Booking Code'}
                  </label>
                  <input
                    type="text"
                    value={pf.booking_codes}
                    placeholder={
                      pf.service_type === 'FOOD'
                        ? 'Enter booking codes or order IDs (comma-separated)'
                        : 'Enter booking codes (comma-separated)'
                    }
                    onChange={(e) =>
                      patchFilter('booking_codes', e.target.value)
                    }
                    className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-green-500"
                  />
                </div>
                {pf.service_type === 'TRANSPORT' ? (
                  <div>
                    <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                      Product Filter
                    </label>
                    <div className="relative">
                      <select
                        value={pf.transport_product_filters[0] ?? ''}
                        onChange={(e) =>
                          patchFilter(
                            'transport_product_filters',
                            e.target.value ? [e.target.value] : [],
                          )
                        }
                        className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 px-3 py-2 pr-9 text-sm focus:outline-none focus:ring-2 focus:ring-green-500 appearance-none"
                      >
                        <option value="">All</option>
                        {TRANSPORT_PRODUCTS.map((p) => (
                          <option key={p} value={p}>
                            {p}
                          </option>
                        ))}
                      </select>
                      <ChevronDownIcon className="w-4 h-4 text-gray-400 pointer-events-none absolute right-3 top-1/2 -translate-y-1/2" />
                    </div>
                  </div>
                ) : (
                  <div>
                    <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                      Product Filter
                    </label>
                    <div className="relative">
                      <select
                        value={pf.food_product_filters[0] ?? ''}
                        onChange={(e) =>
                          patchFilter(
                            'food_product_filters',
                            e.target.value ? [e.target.value] : [],
                          )
                        }
                        className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 px-3 py-2 pr-9 text-sm focus:outline-none focus:ring-2 focus:ring-green-500 appearance-none"
                      >
                        <option value="">All</option>
                        {FOOD_PRODUCTS.map((p) => (
                          <option key={p} value={p}>
                            {p}
                          </option>
                        ))}
                      </select>
                      <ChevronDownIcon className="w-4 h-4 text-gray-400 pointer-events-none absolute right-3 top-1/2 -translate-y-1/2" />
                    </div>
                  </div>
                )}
                {pf.service_type === 'TRANSPORT' ? (
                  <>
                    <div className="sm:col-span-2">
                      <MultiSelectDropdown
                        label="Booking State"
                        options={BOOKING_STATUSES}
                        selectedValues={pf.status_filters}
                        onChange={(values) =>
                          patchFilter('status_filters', values)
                        }
                        placeholder="All Booking States"
                      />
                    </div>
                    <div className="sm:col-span-2">
                      <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                        Taxi Type ID
                      </label>
                      <input
                        type="text"
                        value={pf.taxi_types.join(', ')}
                        placeholder="Enter taxi type IDs (comma-separated)"
                        onChange={(e) =>
                          patchFilter(
                            'taxi_types',
                            e.target.value
                              .split(',')
                              .map((s) => s.trim())
                              .filter(Boolean),
                          )
                        }
                        className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-green-500"
                      />
                    </div>
                  </>
                ) : (
                  <>
                    <div className="sm:col-span-2">
                      <MultiSelectDropdown
                        label="Order Status"
                        options={ORDER_STATUSES}
                        selectedValues={pf.order_status}
                        onChange={(values) =>
                          patchFilter('order_status', values)
                        }
                        placeholder="All Order Statuses"
                      />
                    </div>
                    <div className="sm:col-span-2">
                      <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                        Merchant IDs
                      </label>
                      <input
                        type="text"
                        value={pf.merchant_ids}
                        placeholder="Enter merchant IDs (comma-separated)"
                        onChange={(e) =>
                          patchFilter('merchant_ids', e.target.value)
                        }
                        className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-green-500"
                      />
                    </div>
                  </>
                )}
              </div>

              {/* Source of Feedback */}
              <div className="pt-6 mt-6 border-t border-gray-200 dark:border-gray-600">
                <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-3">
                  Source of Feedback (
                  {pf.service_type === 'TRANSPORT' ? 'Transport' : 'Food'}){' '}
                  <span className="font-normal text-gray-500 dark:text-gray-500">
                    (Multiple sources can be selected)
                  </span>
                </label>
                <div
                  className="grid gap-3"
                  style={{ gridTemplateColumns: 'repeat(5, minmax(0, 1fr))' }}
                >
                  {availableSources.map(({ id, label, description, icon }) => {
                    const active = selectedSources.includes(id);
                    return (
                      <button
                        key={id}
                        type="button"
                        onClick={() =>
                          setSelectedSources((prev) =>
                            prev.includes(id)
                              ? prev.filter((s) => s !== id)
                              : [...prev, id],
                          )
                        }
                        className={`flex items-start gap-3 p-4 rounded-xl border-2 text-left transition-all relative min-w-0 ${
                          active
                            ? 'border-green-500 bg-green-50 dark:bg-green-900/20'
                            : 'border-gray-200 dark:border-gray-600 hover:border-green-300 dark:hover:border-green-600'
                        }`}
                      >
                        <div
                          className={`flex-shrink-0 w-10 h-10 rounded-lg flex items-center justify-center text-xl ${
                            active
                              ? 'bg-green-100 dark:bg-green-800/40'
                              : 'bg-gray-100 dark:bg-gray-700'
                          }`}
                        >
                          {icon}
                        </div>
                        <div className="flex-1 min-w-0">
                          <p
                            className={`text-sm font-semibold ${active ? 'text-green-700 dark:text-green-300' : 'text-gray-800 dark:text-gray-200'}`}
                          >
                            {label}
                          </p>
                          <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5 leading-relaxed">
                            {description}
                          </p>
                        </div>
                        {active && (
                          <div className="absolute top-3 right-3 w-6 h-6 rounded-full bg-green-500 flex items-center justify-center text-white text-xs font-bold">
                            ✓
                          </div>
                        )}
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Action Buttons */}
              <div className="flex flex-wrap items-center justify-between gap-4 pt-6 mt-6 border-t border-gray-200 dark:border-gray-600">
                <div className="flex flex-wrap items-center gap-3">
                  <button
                    type="button"
                    disabled={!previewLoading && selectedSources.length === 0}
                    onClick={
                      previewLoading
                        ? handleStopFetchPreview
                        : handleFetchPreview
                    }
                    className={`flex items-center gap-2 px-4 py-2.5 disabled:opacity-50 disabled:cursor-not-allowed text-white rounded-lg text-sm font-medium transition-colors ${
                      previewLoading
                        ? 'bg-red-600 hover:bg-red-700'
                        : 'bg-green-600 hover:bg-green-700'
                    }`}
                  >
                    {previewLoading ? (
                      <>
                        <ArrowPathIcon className="w-4 h-4 animate-spin" />
                        Stop
                      </>
                    ) : (
                      <>
                        <MagnifyingGlassIcon className="w-4 h-4" />
                        Preview Data
                      </>
                    )}
                  </button>
                  <button
                    type="button"
                    disabled={!preview || previewLoading}
                    onClick={() => preview && setStep('config')}
                    className="flex items-center gap-2 px-4 py-2.5 bg-green-600 hover:bg-green-700 disabled:opacity-50 disabled:cursor-not-allowed text-white rounded-lg text-sm font-medium transition-colors"
                  >
                    <>
                      <PlayIcon className="w-4 h-4" />
                      Configure Analysis
                    </>
                  </button>
                  <button
                    type="button"
                    onClick={handleClearFilters}
                    className="text-sm font-medium text-gray-600 dark:text-gray-400 hover:text-green-600 dark:hover:text-green-400"
                  >
                    Clear Filters
                  </button>
                </div>
                <button
                  type="button"
                  onClick={() => setShowMoreFilters(true)}
                  className={`flex items-center gap-2 px-4 py-2 border rounded-lg text-sm font-medium transition-colors ${
                    showMoreFilters ||
                    pf.chat_severity.length > 0 ||
                    pf.custom_sql_conditions.trim()
                      ? 'border-green-500 bg-green-50 dark:bg-green-900/20 text-green-700 dark:text-green-300'
                      : 'border-green-500 text-green-600 dark:text-green-400 hover:bg-green-50 dark:hover:bg-green-900/20'
                  }`}
                >
                  <Bars3Icon className="w-4 h-4" />
                  More Filters
                  {(pf.chat_severity.length > 0 ||
                    pf.custom_sql_conditions.trim()) && (
                    <span className="w-4 h-4 rounded-full bg-green-600 text-white text-[10px] flex items-center justify-center font-bold">
                      {(pf.chat_severity.length > 0 ? 1 : 0) +
                        (pf.custom_sql_conditions.trim() ? 1 : 0)}
                    </span>
                  )}
                </button>
              </div>
            </div>
          )}

          {filtersCollapsed && preview && (
            <div className="rounded-lg border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-900/30 p-3 mb-4">
              <div className="mb-2 flex items-center justify-between gap-3">
                <p className="text-xs font-medium text-gray-600 dark:text-gray-300">
                  Active filters (last preview)
                </p>
                <button
                  type="button"
                  onClick={handleResetToDefaultState}
                  className="text-xs font-medium text-gray-600 dark:text-gray-400 hover:text-green-600 dark:hover:text-green-400"
                >
                  Clear and reset
                </button>
              </div>
              <div className="flex flex-wrap gap-2">
                {activeFilterSummary.map((item) => (
                  <span
                    key={item.key}
                    className="inline-flex items-center gap-1 rounded-full border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 px-2.5 py-1 text-xs text-gray-700 dark:text-gray-200"
                  >
                    <span className="text-gray-500 dark:text-gray-400">
                      {item.label}:
                    </span>
                    <span className="font-medium">{item.value}</span>
                  </span>
                ))}
              </div>
            </div>
          )}

          {previewError && (
            <div className="flex items-center gap-2 p-3 rounded-lg bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 mb-4">
              <ExclamationCircleIcon className="w-4 h-4 text-red-500 flex-shrink-0" />
              <p className="text-sm text-red-700 dark:text-red-300">
                {previewError}
              </p>
            </div>
          )}
        </div>

        {showMoreFilters &&
          createPortal(
            <>
              <button
                type="button"
                aria-label="Dismiss advanced filters"
                className="fixed left-0 right-0 z-[9000] bg-black/50 backdrop-blur-[1px] transition-opacity"
                style={{
                  top: 'calc(var(--message-banner-height, 0px) + 4rem)',
                  height:
                    'calc(100dvh - (var(--message-banner-height, 0px) + 4rem))',
                }}
                onClick={() => setShowMoreFilters(false)}
              />
              <div
                className="fixed right-0 left-auto z-[9001] bg-white dark:bg-gray-800 border-l border-gray-200 dark:border-gray-700 shadow-2xl flex flex-col min-h-0 overflow-hidden"
                style={{
                  top: 'calc(var(--message-banner-height, 0px) + 4rem)',
                  height:
                    'calc(100dvh - (var(--message-banner-height, 0px) + 4rem))',
                  width: '34rem',
                  maxWidth: '94vw',
                }}
              >
                <div className="px-6 py-4 border-b border-gray-200 dark:border-gray-700 flex items-center justify-between">
                  <div>
                    <h3 className="text-base font-semibold text-gray-900 dark:text-gray-100">
                      Advanced Filters
                    </h3>
                    <p className="text-sm text-gray-500 dark:text-gray-400 mt-0.5">
                      Refine preview results with optional filters
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    {(pf.chat_severity.length > 0 ? 1 : 0) +
                      (pf.custom_sql_conditions.trim() ? 1 : 0) >
                      0 && (
                      <span className="inline-flex items-center rounded-full bg-green-50 text-green-700 dark:bg-green-900/30 dark:text-green-300 px-2.5 py-1 text-xs font-semibold border border-green-200 dark:border-green-800">
                        {`${
                          (pf.chat_severity.length > 0 ? 1 : 0) +
                          (pf.custom_sql_conditions.trim() ? 1 : 0)
                        } active`}
                      </span>
                    )}
                    <button
                      type="button"
                      onClick={() => setShowMoreFilters(false)}
                      className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-200"
                      aria-label="Close advanced filters panel"
                    >
                      <XMarkIcon className="w-5 h-5" />
                    </button>
                  </div>
                </div>

                <div className="flex-1 min-h-0 overflow-y-auto p-6 space-y-5 bg-gray-50/70 dark:bg-gray-900/40">
                  {pf.service_type === 'TRANSPORT' && (
                    <section className="rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 p-4">
                      <div className="mb-3">
                        <p className="text-sm font-semibold text-gray-800 dark:text-gray-200">
                          Chat Severity
                        </p>
                        <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                          Filter by number of chat messages in the booking
                        </p>
                      </div>
                      <div className="flex flex-wrap gap-2.5">
                        {CHAT_SEVERITY_OPTIONS.map(({ id, label }) => {
                          const selected = pf.chat_severity.includes(id);
                          return (
                            <button
                              key={id}
                              type="button"
                              onClick={() =>
                                patchFilter(
                                  'chat_severity',
                                  selected
                                    ? pf.chat_severity.filter((s) => s !== id)
                                    : [...pf.chat_severity, id],
                                )
                              }
                              className={`px-3.5 py-1.5 rounded-full text-xs font-medium border transition-colors ${
                                selected
                                  ? 'bg-green-600 border-green-600 text-white shadow-sm'
                                  : 'border-gray-300 dark:border-gray-600 text-gray-600 dark:text-gray-300 hover:border-green-400 bg-white dark:bg-gray-800'
                              }`}
                            >
                              {label}
                            </button>
                          );
                        })}
                        {pf.chat_severity.length > 0 && (
                          <button
                            type="button"
                            onClick={() => patchFilter('chat_severity', [])}
                            className="px-3.5 py-1.5 rounded-full text-xs text-gray-500 hover:text-red-500 border border-dashed border-gray-300 dark:border-gray-600"
                          >
                            Clear
                          </button>
                        )}
                      </div>
                    </section>
                  )}
                  <br />
                  <section className="rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 p-4">
                    <div className="mb-3">
                      <p className="text-sm font-semibold text-gray-800 dark:text-gray-200">
                        Custom SQL Conditions
                      </p>
                      <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                        Optional condition appended to the `WHERE` clause of
                        ocd_adw.f_transport_metrics and ocd_adw.f_food_metrics
                      </p>
                    </div>
                    <textarea
                      value={pf.custom_sql_conditions}
                      onChange={(e) =>
                        patchFilter('custom_sql_conditions', e.target.value)
                      }
                      rows={8}
                      placeholder={`e.g. contains(array_booked_sub_service_ladder, 'Scheduled')`}
                      className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-gray-50 dark:bg-gray-900 text-gray-900 dark:text-gray-100 px-3 py-2.5 text-sm font-mono leading-relaxed focus:outline-none focus:ring-2 focus:ring-green-500 resize-y"
                    />
                    {pf.custom_sql_conditions.trim() && (
                      <p className="text-xs text-amber-600 dark:text-amber-400 mt-2">
                        ⚠ Custom SQL will be injected directly into the query.
                        Ensure it is valid Presto SQL.
                      </p>
                    )}
                  </section>
                </div>

                <div className="px-6 py-4 border-t border-gray-200 dark:border-gray-700 flex items-center justify-between gap-3 bg-white dark:bg-gray-800">
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Changes are applied when you click Apply.
                  </p>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        patchFilter('chat_severity', []);
                        patchFilter('custom_sql_conditions', '');
                      }}
                      className="px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-600 text-sm text-gray-600 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-700"
                    >
                      Clear Advanced
                    </button>
                    <button
                      type="button"
                      onClick={() => setShowMoreFilters(false)}
                      className="px-4 py-2 rounded-lg bg-green-600 hover:bg-green-700 text-white text-sm font-semibold transition-colors"
                    >
                      Apply
                    </button>
                  </div>
                </div>
              </div>
            </>,
            document.body,
          )}

        {/* ══════════════════════════════════════════════════════════
            STEP 3 – Data Preview
        ══════════════════════════════════════════════════════════ */}
        {step === 'preview' && preview && (
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-200 dark:border-gray-700 p-6 mb-4">
            <SectionHeader
              step={3}
              title="Data Preview"
              subtitle="Review the retrieved messages before running analysis"
            />

            <div className="flex items-center gap-6 mb-4 p-3 rounded-lg bg-gray-50 dark:bg-gray-700/50">
              <div className="text-center">
                <p className="text-xl font-bold text-gray-900 dark:text-white">
                  {preview.total_messages_found.toLocaleString()}
                </p>
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  Total found
                </p>
              </div>
              <div className="text-center">
                <p className="text-xl font-bold text-green-600">
                  {preview.sampled_messages_count.toLocaleString()}
                </p>
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  {preview.is_sampled ? 'Sampled for analysis' : 'For analysis'}
                </p>
              </div>
              {preview.is_sampled && (
                <p className="text-xs text-amber-600 dark:text-amber-400">
                  ⚠ Dataset sampled to 1,000 messages for performance
                </p>
              )}
            </div>

            <div className="flex items-center justify-between mb-2">
              <div />
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setStep('config')}
                  className="flex items-center gap-2 px-3 py-1.5 bg-green-600 hover:bg-green-700 text-white rounded-lg text-xs font-medium transition-colors"
                >
                  Configure Analysis
                </button>
              </div>
            </div>

            <div className="rounded-lg border border-gray-200 dark:border-gray-600 overflow-hidden">
              <div className="flex items-center justify-between gap-3 px-3 py-2 bg-gray-50 dark:bg-gray-700/50 border-b border-gray-200 dark:border-gray-600">
                <p className="text-xs text-gray-500 dark:text-gray-300">
                  Showing{' '}
                  {preview.sample_data.length === 0
                    ? 0
                    : (previewPage - 1) * previewPageSize + 1}
                  -
                  {Math.min(
                    previewPage * previewPageSize,
                    preview.sample_data.length,
                  )}{' '}
                  of {preview.sample_data.length} messages
                </p>
                <div className="flex items-center gap-2">
                  <label className="text-xs text-gray-500 dark:text-gray-300">
                    Per page
                  </label>
                  <select
                    value={previewPageSize}
                    onChange={(e) => setPreviewPageSize(Number(e.target.value))}
                    className="rounded border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-800 dark:text-gray-100 text-xs px-2 py-1"
                  >
                    <option value={10}>10</option>
                    <option value={25}>25</option>
                    <option value={50}>50</option>
                    <option value={100}>100</option>
                  </select>
                </div>
              </div>
              <div className="max-h-[28rem] overflow-y-auto p-3 bg-gray-50 dark:bg-gray-900/30">
                <div
                  className="grid gap-3"
                  style={{ gridTemplateColumns: 'repeat(3, minmax(0, 1fr))' }}
                >
                  {pagedPreviewMessages.map((msg) => {
                    const chatReplayAvailable =
                      Boolean(msg.booking_code) &&
                      (msg.feedback_source.toUpperCase().includes('CHAT') ||
                        msg.feedback_source.toUpperCase().includes('COMBINED'));
                    return (
                      <div
                        key={msg.message_index}
                        className="rounded-2xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 p-4 shadow-sm"
                      >
                        <div className="flex items-start justify-between gap-3 mb-3">
                          <p className="text-sm font-semibold text-gray-600 dark:text-gray-300 truncate">
                            {msg.booking_code ?? 'N/A'} |{' '}
                            {formatMessageDate(msg.created_at)}
                          </p>
                          <button
                            type="button"
                            onClick={() =>
                              handleTranslateMessage(msg.message_index)
                            }
                            disabled={
                              translatingMessageIndex === msg.message_index
                            }
                            className="flex-shrink-0 inline-flex items-center justify-center w-8 h-8 rounded-full border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-500 hover:text-green-600 hover:border-green-400 dark:text-gray-300 dark:hover:text-green-300 disabled:opacity-60 leading-none transition-colors"
                            title="Translate message"
                          >
                            {translatingMessageIndex === msg.message_index ? (
                              <ArrowPathIcon className="w-4 h-4 animate-spin" />
                            ) : (
                              <LanguageIcon className="w-4 h-4" />
                            )}
                          </button>
                        </div>

                        <div className="rounded-2xl border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-900/30 p-4 min-h-[8rem]">
                          <p className="text-sm text-gray-800 dark:text-gray-200 whitespace-pre-wrap break-words leading-relaxed">
                            {msg.original_message}
                          </p>
                          {msg.translated_message && (
                            <p className="mt-3 pt-3 border-t border-gray-200 dark:border-gray-700 text-sm text-green-700 dark:text-green-300 whitespace-pre-wrap break-words leading-relaxed">
                              {msg.translated_message}
                            </p>
                          )}
                        </div>

                        <div className="mt-4 flex items-center gap-2 flex-wrap">
                          {msg.booking_code ? (
                            <>
                              <a
                                href={`https://dexter.example.com/bookings/${encodeURIComponent(msg.booking_code)}`}
                                target="_blank"
                                rel="noreferrer"
                                className="px-3 py-1 rounded-full text-sm font-medium border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-200 bg-white dark:bg-gray-800 hover:border-green-500 hover:text-green-700 dark:hover:text-green-300"
                              >
                                Dexter
                              </a>
                              <a
                                href={`https://phoenix.example.com/bookings/${encodeURIComponent(msg.booking_code)}`}
                                target="_blank"
                                rel="noreferrer"
                                className="px-3 py-1 rounded-full text-sm font-medium border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-200 bg-white dark:bg-gray-800 hover:border-green-500 hover:text-green-700 dark:hover:text-green-300"
                              >
                                Phoenix
                              </a>
                            </>
                          ) : (
                            <span className="px-3 py-1 rounded-full text-sm font-semibold border border-gray-300 dark:border-gray-600 text-gray-400 dark:text-gray-500 bg-white dark:bg-gray-800">
                              No booking code
                            </span>
                          )}
                          {chatReplayAvailable && (
                            <button
                              type="button"
                              onClick={() => handleOpenChatReplay(msg)}
                              className="px-3 py-1 rounded-full text-sm font-medium border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-200 hover:border-green-500 hover:text-green-700 dark:hover:text-green-300 bg-white dark:bg-gray-800"
                            >
                              Chat Replay
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>
            <div className="mt-2 flex items-center justify-end gap-2">
              <button
                type="button"
                disabled={previewPage <= 1}
                onClick={() => setPreviewPage((prev) => Math.max(1, prev - 1))}
                className="text-xs px-2.5 py-1 rounded border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-200 disabled:opacity-50"
              >
                Previous
              </button>
              <span className="text-xs text-gray-500 dark:text-gray-400">{`Page ${previewPage} of ${totalPreviewPages}`}</span>
              <button
                type="button"
                disabled={previewPage >= totalPreviewPages}
                onClick={() =>
                  setPreviewPage((prev) =>
                    Math.min(totalPreviewPages, prev + 1),
                  )
                }
                className="text-xs px-2.5 py-1 rounded border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-200 disabled:opacity-50"
              >
                Next
              </button>
            </div>
          </div>
        )}

        {chatReplayOpen &&
          createPortal(
            <>
              <button
                type="button"
                aria-label="Dismiss chat replay"
                className="fixed left-0 right-0 z-[9000] bg-black/40 transition-opacity"
                style={{
                  top: 'calc(var(--message-banner-height, 0px) + 4rem)',
                  height:
                    'calc(100dvh - (var(--message-banner-height, 0px) + 4rem))',
                }}
                onClick={closeChatReplay}
              />
              <div
                className="fixed right-0 left-auto z-[9001] w-[40rem] max-w-[94vw] bg-white/95 dark:bg-gray-800/95 backdrop-blur-sm border-l border-gray-200 dark:border-gray-700 shadow-xl flex flex-col min-h-0 overflow-hidden transition-all duration-300 ease-in-out"
                style={{
                  top: 'calc(var(--message-banner-height, 0px) + 4rem)',
                  height:
                    'calc(100dvh - (var(--message-banner-height, 0px) + 4rem))',
                  width: 'min(72rem, 96vw)',
                }}
              >
                <button
                  type="button"
                  onClick={closeChatReplay}
                  aria-label="Close chat replay panel"
                  className="absolute left-0 top-1/2 -translate-x-1/2 -translate-y-1/2 z-10 h-8 w-8 rounded-full border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 text-gray-600 dark:text-gray-300 shadow-md hover:text-gray-800 dark:hover:text-gray-100 hover:shadow-lg transition-all duration-150"
                >
                  <XMarkIcon className="w-4 h-4 mx-auto" />
                </button>
                <div className="relative px-5 py-4 border-b border-gray-200 dark:border-gray-700 bg-gradient-to-r from-blue-50 to-indigo-50 dark:from-gray-800 dark:to-gray-750 flex items-center justify-between gap-3">
                  <h3 className="text-base font-bold text-gray-900 dark:text-white tracking-tight">
                    Chat Replay
                  </h3>
                  <div className="flex items-center gap-2">
                    {chatReplayData?.messages?.length ? (
                      <button
                        type="button"
                        onClick={handleTranslateChatReplay}
                        disabled={chatReplayTranslating}
                        className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-blue-300 dark:border-blue-600 bg-blue-50 dark:bg-blue-900/40 text-blue-700 dark:text-blue-200 text-sm font-medium hover:bg-blue-100 dark:hover:bg-blue-900/60 disabled:opacity-50 transition-colors"
                      >
                        {chatReplayTranslating ? (
                          <ArrowPathIcon className="w-4 h-4 animate-spin" />
                        ) : (
                          <LanguageIcon className="w-4 h-4" />
                        )}
                        {chatReplayTranslating
                          ? 'Translating...'
                          : chatReplayShowTranslated
                            ? 'Original'
                            : 'Translate'}
                      </button>
                    ) : null}
                    <button
                      type="button"
                      onClick={closeChatReplay}
                      className="p-1 text-gray-500 hover:text-gray-700 dark:text-gray-300 dark:hover:text-gray-100 rounded"
                      aria-label="Close chat replay"
                    >
                      <XMarkIcon className="w-5 h-5" />
                    </button>
                  </div>
                </div>

                <div className="p-4 flex-1 min-h-0 bg-gray-50/70 dark:bg-gray-900/30">
                  {chatReplayLoading && (
                    <div className="h-full flex flex-col animate-pulse">
                      <div className="flex items-center gap-2 text-xs text-gray-500 dark:text-gray-400">
                        <ArrowPathIcon className="w-3.5 h-3.5 animate-spin" />
                        Loading chat replay...
                      </div>
                      <div className="mt-3 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 p-3 space-y-2">
                        <div className="h-3 w-2/3 bg-gray-200 dark:bg-gray-700 rounded" />
                        <div className="h-3 w-4/5 bg-gray-200 dark:bg-gray-700 rounded" />
                      </div>
                      <div className="mt-4 flex-1 flex flex-col justify-between">
                        {[1, 2, 3, 4, 5, 6].map((n) => (
                          <div
                            key={n}
                            className={`flex ${n % 2 === 0 ? 'justify-end' : 'justify-start'}`}
                          >
                            <div className="max-w-[85%] rounded-2xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 px-3 py-2.5 space-y-2">
                              <div className="h-2.5 w-20 bg-gray-200 dark:bg-gray-700 rounded" />
                              <div className="h-3 w-36 bg-gray-200 dark:bg-gray-700 rounded" />
                              <div className="h-3 w-28 bg-gray-200 dark:bg-gray-700 rounded" />
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                  {chatReplayError && (
                    <p className="text-sm text-red-600 dark:text-red-400 px-1">
                      {chatReplayError}
                    </p>
                  )}
                  {!chatReplayLoading &&
                    !chatReplayError &&
                    chatReplayData &&
                    (() => {
                      const metadata = chatReplayData.metadata || {};
                      const bookingCode =
                        chatReplayData.booking_code ||
                        chatReplayData.transaction_id ||
                        'N/A';
                      const status = chatReplayData.status || 'UNKNOWN';
                      const allItems: Array<
                        | {
                            type: 'event';
                            key: string;
                            time: string | null;
                            sortTime: number;
                            label: string;
                            icon: string;
                          }
                        | {
                            type: 'message';
                            key: string;
                            time: string | null;
                            sortTime: number;
                            sender: string;
                            message: string;
                            translated_message?: string | null;
                          }
                      > = [];

                      (chatReplayData.timeline_events || []).forEach(
                        (event, idx) => {
                          const time = event.time ?? null;
                          allItems.push({
                            type: 'event',
                            key: `event-${idx}-${time || ''}`,
                            time,
                            sortTime: parseTimestampForSort(time),
                            label: event.label || 'Timeline Event',
                            icon: event.icon || '📍',
                          });
                        },
                      );

                      (chatReplayData.messages || []).forEach(
                        (message, idx) => {
                          const time = message.time ?? null;
                          allItems.push({
                            type: 'message',
                            key: `msg-${idx}-${time || ''}`,
                            time,
                            sortTime: parseTimestampForSort(time),
                            sender: String(message.sender || 'UNKNOWN'),
                            message: String(message.message || ''),
                            translated_message: message.translated_message,
                          });
                        },
                      );

                      allItems.sort((a, b) => a.sortTime - b.sortTime);

                      let previousDate = '';

                      return (
                        <div className="h-full min-h-0 flex flex-row gap-4 overflow-x-auto">
                          {/* ── Phone mockup ── */}
                          <div className="flex-1 min-w-[320px] flex items-start justify-center min-h-0 overflow-y-auto py-4">
                            <div
                              className="relative flex-shrink-0"
                              style={{ width: '308px' }}
                            >
                              {/* Outer phone body */}
                              <div
                                className="rounded-[3.2rem] border border-white/10 bg-gradient-to-b from-[#2a2d31] via-[#17191d] to-[#0c0d10] ring-1 ring-black/40"
                                style={{
                                  padding: '11px',
                                  boxShadow:
                                    '0 30px 80px rgba(0, 0, 0, 0.5), inset 0 1px 0 rgba(255,255,255,0.2), inset 0 -1px 0 rgba(255,255,255,0.05)',
                                }}
                              >
                                {/* Physical side buttons */}
                                <div
                                  className="absolute"
                                  style={{
                                    left: '-4px',
                                    top: '96px',
                                    width: '4px',
                                    height: '30px',
                                    background: '#5f646f',
                                    borderRadius: '3px 0 0 3px',
                                    boxShadow: '-1px 0 2px rgba(0,0,0,0.35)',
                                  }}
                                />
                                <div
                                  className="absolute"
                                  style={{
                                    left: '-4px',
                                    top: '136px',
                                    width: '4px',
                                    height: '46px',
                                    background: '#5f646f',
                                    borderRadius: '3px 0 0 3px',
                                    boxShadow: '-1px 0 2px rgba(0,0,0,0.35)',
                                  }}
                                />
                                <div
                                  className="absolute"
                                  style={{
                                    left: '-4px',
                                    top: '190px',
                                    width: '4px',
                                    height: '46px',
                                    background: '#5f646f',
                                    borderRadius: '3px 0 0 3px',
                                    boxShadow: '-1px 0 2px rgba(0,0,0,0.35)',
                                  }}
                                />
                                <div
                                  className="absolute"
                                  style={{
                                    right: '-4px',
                                    top: '132px',
                                    width: '4px',
                                    height: '64px',
                                    background: '#5f646f',
                                    borderRadius: '0 3px 3px 0',
                                    boxShadow: '1px 0 2px rgba(0,0,0,0.35)',
                                  }}
                                />

                                {/* Screen */}
                                <div
                                  className="rounded-[2.75rem] overflow-hidden bg-white flex flex-col ring-1 ring-black/5"
                                  style={{
                                    minHeight: '600px',
                                    maxHeight: '680px',
                                  }}
                                >
                                  {/* Status bar */}
                                  <div
                                    className="relative flex-shrink-0 bg-black"
                                    style={{ height: '38px' }}
                                  >
                                    {/* Speaker notch + camera */}
                                    <div
                                      className="absolute left-1/2 -translate-x-1/2 rounded-b-2xl bg-black"
                                      style={{
                                        top: '0px',
                                        width: '110px',
                                        height: '20px',
                                      }}
                                    >
                                      <div
                                        className="absolute left-1/2 -translate-x-1/2 rounded-full bg-zinc-700"
                                        style={{
                                          top: '7px',
                                          width: '48px',
                                          height: '4px',
                                        }}
                                      />
                                      <div
                                        className="absolute rounded-full bg-zinc-600"
                                        style={{
                                          right: '14px',
                                          top: '6px',
                                          width: '7px',
                                          height: '7px',
                                        }}
                                      />
                                    </div>
                                    <div className="relative px-5 h-full flex items-center justify-between text-white">
                                      <span className="text-[12px] font-semibold tracking-[0.02em]">
                                        9:41
                                      </span>
                                      <div className="flex items-center gap-1.5">
                                        {/* Signal bars */}
                                        <div
                                          className="flex items-end gap-[2px]"
                                          style={{ height: '10px' }}
                                        >
                                          {[3, 5, 7, 10].map((h, i) => (
                                            <div
                                              key={i}
                                              className="bg-white/90 rounded-[1px]"
                                              style={{
                                                width: '2.5px',
                                                height: `${h}px`,
                                              }}
                                            />
                                          ))}
                                        </div>
                                        {/* Battery */}
                                        <div className="flex items-center gap-[1px]">
                                          <div
                                            className="relative border border-white/70 rounded-[2px]"
                                            style={{
                                              width: '20px',
                                              height: '10px',
                                              padding: '1.5px',
                                            }}
                                          >
                                            <div
                                              className="bg-white rounded-[1px]"
                                              style={{
                                                width: '75%',
                                                height: '100%',
                                              }}
                                            />
                                          </div>
                                          <div
                                            className="bg-white/50 rounded-r-[1px]"
                                            style={{
                                              width: '2px',
                                              height: '5px',
                                            }}
                                          />
                                        </div>
                                      </div>
                                    </div>
                                  </div>

                                  {/* Enterprise app header */}
                                  <div className="flex-shrink-0 bg-[#00B14F] px-3.5 py-2.5 flex items-center gap-3 shadow-sm">
                                    <svg
                                      viewBox="0 0 24 24"
                                      className="flex-shrink-0"
                                      style={{ width: '16px', height: '16px' }}
                                      fill="none"
                                      stroke="white"
                                      strokeWidth="2.5"
                                      strokeLinecap="round"
                                      strokeLinejoin="round"
                                    >
                                      <polyline points="15 18 9 12 15 6" />
                                    </svg>
                                    <div
                                      className="flex-shrink-0 rounded-full bg-white/25 ring-1 ring-white/40 flex items-center justify-center"
                                      style={{ width: '32px', height: '32px' }}
                                    >
                                      <span className="text-[11px] font-bold text-white">
                                        CS
                                      </span>
                                    </div>
                                    <div className="flex-1 min-w-0">
                                      <p
                                        className="text-white font-semibold leading-none mb-0.5"
                                        style={{ fontSize: '13px' }}
                                      >
                                        Enterprise Support
                                      </p>
                                      <p
                                        className="text-green-100/85 truncate"
                                        style={{ fontSize: '10px' }}
                                      >
                                        {bookingCode}
                                      </p>
                                    </div>
                                    <span
                                      className={`flex-shrink-0 font-semibold rounded-full ${
                                        status === 'COMPLETED'
                                          ? 'bg-white/20 text-white'
                                          : status === 'CANCELLED'
                                            ? 'bg-red-300/60 text-white'
                                            : 'bg-white/20 text-white'
                                      }`}
                                      style={{
                                        fontSize: '10px',
                                        padding: '3px 7px',
                                      }}
                                    >
                                      {status}
                                    </span>
                                  </div>

                                  {/* Messages area */}
                                  <div
                                    className="flex-1 min-h-0 overflow-y-auto px-2.5 py-3 space-y-1.5"
                                    style={{
                                      backgroundColor: '#ece7df',
                                      backgroundImage:
                                        'radial-gradient(rgba(0,0,0,0.03) 0.5px, transparent 0.5px)',
                                      backgroundSize: '8px 8px',
                                    }}
                                  >
                                    {allItems.length === 0 ? (
                                      <div className="flex items-center justify-center h-full">
                                        <p
                                          className="text-gray-500 bg-white/70 rounded-xl px-4 py-2"
                                          style={{ fontSize: '11px' }}
                                        >
                                          No chat messages found.
                                        </p>
                                      </div>
                                    ) : (
                                      allItems.map((item) => {
                                        const dateLabel = formatDateSeparator(
                                          item.time,
                                        );
                                        const shouldRenderDate =
                                          dateLabel &&
                                          dateLabel !== previousDate;
                                        if (shouldRenderDate)
                                          previousDate = dateLabel;

                                        if (item.type === 'event') {
                                          return (
                                            <div key={item.key}>
                                              {shouldRenderDate && (
                                                <div className="text-center my-2">
                                                  <span
                                                    className="text-gray-500 bg-white/80 rounded-full px-3 py-0.5 shadow-sm"
                                                    style={{ fontSize: '10px' }}
                                                  >
                                                    {dateLabel}
                                                  </span>
                                                </div>
                                              )}
                                              <div className="flex justify-center">
                                                <span
                                                  className="text-amber-900 rounded-full px-2.5 py-0.5 shadow-sm"
                                                  style={{
                                                    fontSize: '10px',
                                                    background: '#fffde7',
                                                    border: '1px solid #fde68a',
                                                  }}
                                                >
                                                  <span className="mr-1">
                                                    {item.icon}
                                                  </span>
                                                  {item.label}
                                                </span>
                                              </div>
                                            </div>
                                          );
                                        }

                                        const role = getChatRole(item.sender);
                                        const isPax = role === 'pax';
                                        const isDax = role === 'dax';
                                        const isSys = role === 'sys';
                                        const displayText =
                                          chatReplayShowTranslated &&
                                          item.translated_message &&
                                          !isSys
                                            ? item.translated_message
                                            : item.message;
                                        const isImageMessage =
                                          isImageLikeMessage(displayText);

                                        if (isSys) {
                                          return (
                                            <div key={item.key}>
                                              {shouldRenderDate && (
                                                <div className="text-center my-2">
                                                  <span
                                                    className="text-gray-500 bg-white/80 rounded-full px-3 py-0.5 shadow-sm"
                                                    style={{ fontSize: '10px' }}
                                                  >
                                                    {dateLabel}
                                                  </span>
                                                </div>
                                              )}
                                              <div
                                                className="mx-1 rounded-lg p-2 shadow-sm"
                                                style={{
                                                  background: '#fffde7',
                                                  border: '1px solid #fde68a',
                                                }}
                                              >
                                                <p
                                                  className="font-semibold text-amber-700 uppercase tracking-wide mb-0.5"
                                                  style={{ fontSize: '9px' }}
                                                >
                                                  System
                                                </p>
                                                <p
                                                  className="text-amber-900 leading-relaxed break-words"
                                                  style={{ fontSize: '10px' }}
                                                >
                                                  {isImageMessage
                                                    ? '📷 Image shared'
                                                    : displayText}
                                                </p>
                                                {item.time && (
                                                  <p
                                                    className="text-right text-amber-600/70 mt-0.5"
                                                    style={{ fontSize: '9px' }}
                                                  >
                                                    {formatTimeOnly(item.time)}
                                                  </p>
                                                )}
                                              </div>
                                            </div>
                                          );
                                        }

                                        return (
                                          <div key={item.key}>
                                            {shouldRenderDate && (
                                              <div className="text-center my-2">
                                                <span
                                                  className="text-gray-500 bg-white/80 rounded-full px-3 py-0.5 shadow-sm"
                                                  style={{ fontSize: '10px' }}
                                                >
                                                  {dateLabel}
                                                </span>
                                              </div>
                                            )}
                                            <div
                                              className={`flex items-end gap-1 ${isPax ? 'justify-end' : 'justify-start'}`}
                                            >
                                              {!isPax && (
                                                <div
                                                  className={`flex-shrink-0 rounded-full flex items-center justify-center font-bold text-white mb-0.5 ${isDax ? 'bg-blue-500' : 'bg-gray-400'}`}
                                                  style={{
                                                    width: '22px',
                                                    height: '22px',
                                                    fontSize: '9px',
                                                  }}
                                                >
                                                  {item.sender.charAt(0)}
                                                </div>
                                              )}
                                              <div
                                                className={`shadow-sm ${isPax ? 'rounded-2xl rounded-br-sm' : 'rounded-2xl rounded-bl-sm'}`}
                                                style={{
                                                  maxWidth: '78%',
                                                  padding: '6px 10px',
                                                  background: isPax
                                                    ? '#dcf8c6'
                                                    : '#ffffff',
                                                }}
                                              >
                                                {!isPax && (
                                                  <p
                                                    className={`font-semibold mb-0.5 ${isDax ? 'text-blue-500' : 'text-gray-500'}`}
                                                    style={{ fontSize: '9px' }}
                                                  >
                                                    {item.sender}
                                                  </p>
                                                )}
                                                <p
                                                  className="text-gray-900 leading-relaxed break-words"
                                                  style={{ fontSize: '11px' }}
                                                >
                                                  {isImageMessage
                                                    ? '📷 Image shared'
                                                    : displayText}
                                                </p>
                                                <div
                                                  className={`flex items-center gap-0.5 mt-0.5 ${isPax ? 'justify-end' : 'justify-start'}`}
                                                >
                                                  {item.time && (
                                                    <span
                                                      className="text-gray-400"
                                                      style={{
                                                        fontSize: '9px',
                                                      }}
                                                    >
                                                      {formatTimeOnly(
                                                        item.time,
                                                      )}
                                                    </span>
                                                  )}
                                                </div>
                                              </div>
                                            </div>
                                          </div>
                                        );
                                      })
                                    )}
                                  </div>

                                  {/* Read-only input bar */}
                                  <div
                                    className="flex-shrink-0 flex items-center gap-2 px-3 py-2"
                                    style={{ background: '#e9eaec' }}
                                  >
                                    <div
                                      className="flex-1 rounded-full px-3 py-1.5 text-gray-400 border border-gray-200 shadow-sm"
                                      style={{
                                        background: 'white',
                                        fontSize: '10px',
                                      }}
                                    >
                                      Read-only replay
                                    </div>
                                    <div
                                      className="flex-shrink-0 rounded-full bg-[#00B14F] flex items-center justify-center shadow-[0_6px_14px_rgba(0,177,79,0.35)]"
                                      style={{ width: '30px', height: '30px' }}
                                    >
                                      <svg
                                        viewBox="0 0 24 24"
                                        style={{
                                          width: '13px',
                                          height: '13px',
                                        }}
                                        fill="none"
                                        stroke="white"
                                        strokeWidth="2"
                                        strokeLinecap="round"
                                        strokeLinejoin="round"
                                      >
                                        <line x1="22" y1="2" x2="11" y2="13" />
                                        <polygon points="22 2 15 22 11 13 2 9 22 2" />
                                      </svg>
                                    </div>
                                  </div>

                                  {/* Home indicator */}
                                  <div
                                    className="flex-shrink-0 flex justify-center py-1.5"
                                    style={{ background: '#e9eaec' }}
                                  >
                                    <div
                                      className="rounded-full bg-black/25"
                                      style={{ width: '104px', height: '4px' }}
                                    />
                                  </div>
                                </div>
                              </div>
                            </div>
                          </div>

                          <div className="w-[21rem] flex-shrink-0 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 min-h-0 overflow-y-auto">
                            <div className="px-4 py-3 border-b border-gray-200 dark:border-gray-700">
                              <p className="text-sm font-semibold text-gray-900 dark:text-gray-100">
                                Chat Details
                              </p>
                            </div>
                            <div className="p-3 space-y-3">
                              <div className="rounded-lg border border-gray-200 dark:border-gray-700 p-3">
                                <p className="text-xs font-semibold text-gray-700 dark:text-gray-300 mb-2">
                                  Communication Stats
                                </p>
                                <div className="grid grid-cols-2 gap-2 text-xs">
                                  <div className="rounded border border-gray-200 dark:border-gray-700 p-2">
                                    <p className="text-gray-500 dark:text-gray-400">
                                      PAX Calls
                                    </p>
                                    <p className="font-semibold text-gray-900 dark:text-gray-100">
                                      {metadata.pax_call_count || 0}
                                    </p>
                                  </div>
                                  <div className="rounded border border-gray-200 dark:border-gray-700 p-2">
                                    <p className="text-gray-500 dark:text-gray-400">
                                      DAX Calls
                                    </p>
                                    <p className="font-semibold text-gray-900 dark:text-gray-100">
                                      {metadata.dax_call_count || 0}
                                    </p>
                                  </div>
                                  <div className="rounded border border-gray-200 dark:border-gray-700 p-2">
                                    <p className="text-gray-500 dark:text-gray-400">
                                      PAX Messages
                                    </p>
                                    <p className="font-semibold text-gray-900 dark:text-gray-100">
                                      {metadata.pax_chat_count || 0}
                                    </p>
                                  </div>
                                  <div className="rounded border border-gray-200 dark:border-gray-700 p-2">
                                    <p className="text-gray-500 dark:text-gray-400">
                                      DAX Messages
                                    </p>
                                    <p className="font-semibold text-gray-900 dark:text-gray-100">
                                      {metadata.dax_chat_count || 0}
                                    </p>
                                  </div>
                                </div>
                              </div>

                              <div className="rounded-lg border border-gray-200 dark:border-gray-700 p-3">
                                <p className="text-xs font-semibold text-gray-700 dark:text-gray-300 mb-2">
                                  Booking Information
                                </p>
                                <div className="space-y-1.5 text-xs">
                                  {[
                                    ['Booking Code', bookingCode],
                                    ['Status', status],
                                    ['Product', metadata.product || 'N/A'],
                                    ['Traveller', metadata.traveller || 'N/A'],
                                    ['City ID', metadata.city_id || 'N/A'],
                                    ['Pickup Name', metadata.pu_name || 'N/A'],
                                    ['Dropoff Name', metadata.do_name || 'N/A'],
                                    [
                                      'Booking Source',
                                      metadata.booking_source || 'N/A',
                                    ],
                                    ['Driver OS', metadata.dax_os || 'N/A'],
                                    [
                                      'Passenger ID',
                                      metadata.passenger_id || 'N/A',
                                    ],
                                    ['Driver ID', metadata.driver_id || 'N/A'],
                                    [
                                      'Created At',
                                      metadata.created_at_local || 'N/A',
                                    ],
                                  ].map(([label, value]) => (
                                    <div
                                      key={label}
                                      className="flex items-start justify-between gap-2 border-b border-gray-100 dark:border-gray-700 pb-1"
                                    >
                                      <span className="text-gray-500 dark:text-gray-400">
                                        {label}
                                      </span>
                                      <span className="text-right text-gray-900 dark:text-gray-100 break-all">
                                        {String(value)}
                                      </span>
                                    </div>
                                  ))}
                                  {metadata.cancel_reason && (
                                    <div className="flex items-start justify-between gap-2 border-b border-gray-100 dark:border-gray-700 pb-1">
                                      <span className="text-gray-500 dark:text-gray-400">
                                        Cancel Reason
                                      </span>
                                      <span className="text-right text-gray-900 dark:text-gray-100 break-words">
                                        {metadata.cancel_reason}
                                      </span>
                                    </div>
                                  )}
                                </div>
                              </div>
                            </div>
                          </div>
                        </div>
                      );
                    })()}
                </div>
              </div>
            </>,
            document.body,
          )}

        {/* ══════════════════════════════════════════════════════════
            STEP 4 – Analysis Configuration
        ══════════════════════════════════════════════════════════ */}
        {step === 'config' && (
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-200 dark:border-gray-700 p-6 mb-4">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0 flex-1">
                <SectionHeader
                  step={4}
                  title="Analysis Configuration"
                  subtitle="Name your analysis and choose the method"
                />
              </div>
              <button
                type="button"
                onClick={() => setStep('preview')}
                className="px-4 py-2 rounded-lg border border-gray-300 dark:border-gray-600 text-sm font-medium text-gray-700 dark:text-gray-200 bg-white dark:bg-gray-800 hover:border-green-500 hover:text-green-700 dark:hover:text-green-300 transition-colors"
              >
                Back to Preview
              </button>
            </div>
            <br />
            <div className="mb-5">
              <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1.5">
                Analysis Name <span className="text-red-500">*</span>
              </label>
              <input
                type="text"
                value={analysisName}
                onChange={(e) => setAnalysisName(e.target.value)}
                placeholder="e.g. Transport Complaints – Jan 2026"
                className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-green-500"
              />
            </div>
            <br />
            {/* Method */}
            <p className="text-xs font-medium text-gray-600 dark:text-gray-400 mb-2.5">
              Analysis Method
            </p>
            <div className="grid grid-cols-2 gap-3 mb-5">
              {(
                [
                  {
                    value: 'CLUSTERING',
                    label: 'Clustering',
                    desc: 'Groups similar messages into clusters automatically using ML embeddings',
                  },
                  {
                    value: 'THEMATIC',
                    label: 'Thematic',
                    desc: 'Extracts high-level themes and summaries using LLM reasoning',
                  },
                ] as { value: AnalysisMethod; label: string; desc: string }[]
              ).map(({ value, label, desc }) => (
                <button
                  key={value}
                  type="button"
                  onClick={() => setAnalysisMethod(value)}
                  className={`flex flex-col items-start gap-1.5 p-4 rounded-xl border-2 text-left transition-all ${
                    analysisMethod === value
                      ? 'border-green-500 bg-green-50 dark:bg-green-900/20'
                      : 'border-gray-200 dark:border-gray-600 hover:border-green-300'
                  }`}
                >
                  <p
                    className={`text-sm font-semibold ${analysisMethod === value ? 'text-green-700 dark:text-green-300' : 'text-gray-800 dark:text-gray-200'}`}
                  >
                    {label}
                  </p>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    {desc}
                  </p>
                </button>
              ))}
            </div>

            {/* Method-specific params */}
            {analysisMethod === 'THEMATIC' && (
              <div className="mb-5 space-y-4">
                <div>
                  <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1.5">
                    Max Topics (3 – 25)
                  </label>
                  <input
                    type="number"
                    value={maxTopics}
                    min={3}
                    max={25}
                    onChange={(e) => setMaxTopics(parseInt(e.target.value, 10))}
                    className="w-28 rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-green-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1.5">
                    Custom Focus Prompt{' '}
                    <span className="text-gray-400 font-normal">
                      (optional)
                    </span>
                  </label>
                  <textarea
                    value={customFocusPrompt}
                    onChange={(e) => setCustomFocusPrompt(e.target.value)}
                    placeholder="e.g. Focus on driver behavior, app usability, or cancellation reasons..."
                    rows={3}
                    className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 px-3 py-2 text-sm placeholder-gray-400 dark:placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-green-500 resize-y min-h-[72px]"
                  />
                  <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
                    Guide the AI to focus on specific areas of interest
                  </p>
                </div>
              </div>
            )}
            <br />
            {analysisMethod === 'CLUSTERING' && (
              <div className="mb-5">
                <p className="text-xs font-medium text-gray-600 dark:text-gray-400 mb-2.5">
                  Clustering Granularity
                </p>
                <div className="flex gap-2.5">
                  {['fine', 'balanced', 'coarse'].map((g) => (
                    <button
                      key={g}
                      type="button"
                      onClick={() => setClusteringGranularity(g)}
                      className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors capitalize ${
                        clusteringGranularity === g
                          ? 'bg-green-600 border-green-600 text-white'
                          : 'border-gray-300 dark:border-gray-600 text-gray-600 dark:text-gray-300 hover:border-green-500'
                      }`}
                    >
                      {g}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {analysisError && (
              <div className="flex items-center gap-2 p-3 rounded-lg bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 mb-4">
                <ExclamationCircleIcon className="w-4 h-4 text-red-500 flex-shrink-0" />
                <p className="text-sm text-red-700 dark:text-red-300">
                  {analysisError}
                </p>
              </div>
            )}

            <div className="flex items-center justify-end mt-3">
              <button
                type="button"
                disabled={!analysisName.trim() || analysisSubmitting}
                onClick={handleRunAnalysis}
                className="flex items-center gap-2 px-5 py-2 bg-green-600 hover:bg-green-700 disabled:opacity-50 disabled:cursor-not-allowed text-white rounded-lg text-sm font-semibold transition-colors"
              >
                {analysisSubmitting ? (
                  <>
                    <ArrowPathIcon className="w-4 h-4 animate-spin" />
                    Creating...
                  </>
                ) : (
                  <>
                    <PlayIcon className="w-4 h-4" />
                    Run Analysis
                  </>
                )}
              </button>
            </div>
          </div>
        )}

        {/* ══════════════════════════════════════════════════════════
            STEP 5 – Progress Tracker
        ══════════════════════════════════════════════════════════ */}
        {step === 'progress' && analysis && (
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-200 dark:border-gray-700 p-6">
            <SectionHeader
              step={5}
              title="Analysis Progress"
              subtitle={`Analysis ID: ${analysis.analysis_id}`}
            />

            {/* Progress bar */}
            {(() => {
              const stepIdxInShow = stepsToShow.indexOf(analysis.status);
              const stepBasedPercent =
                stepIdxInShow >= 0
                  ? (stepIdxInShow / Math.max(stepsToShow.length - 1, 1)) * 100
                  : 0;
              const progressPercent =
                analysis.status === 'COMPLETED'
                  ? 100
                  : analysis.status === 'FAILED'
                    ? Math.min(stepBasedPercent, 100)
                    : analysis.progress_percentage != null
                      ? Math.round(analysis.progress_percentage)
                      : Math.min(stepBasedPercent, 100);
              const isIndeterminate =
                analysis.status !== 'COMPLETED' &&
                analysis.status !== 'FAILED' &&
                (analysis.progress_percentage == null || progressPercent <= 0);
              return (
                <div className="mb-6">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
                      {analysis.status === 'COMPLETED'
                        ? 'Complete'
                        : analysis.status === 'FAILED'
                          ? 'Stopped'
                          : 'In progress'}
                    </span>
                    {!isIndeterminate && (
                      <span className="text-sm font-semibold text-gray-900 dark:text-white tabular-nums">
                        {Math.round(progressPercent)}%
                      </span>
                    )}
                  </div>
                  <div className="w-full bg-gray-200 dark:bg-gray-600 rounded-full h-3 overflow-hidden">
                    <div
                      className={`h-3 rounded-full transition-all duration-500 ease-out ${
                        analysis.status === 'COMPLETED'
                          ? 'bg-green-500'
                          : analysis.status === 'FAILED'
                            ? 'bg-red-500'
                            : 'bg-gradient-to-r from-green-500 to-green-400'
                      } ${isIndeterminate ? 'animate-pulse' : ''}`}
                      style={{
                        width: isIndeterminate ? '30%' : `${progressPercent}%`,
                      }}
                    />
                  </div>
                  {/* Step labels (compact) */}
                  <div className="flex flex-wrap gap-x-4 gap-y-1 mt-3">
                    {stepsToShow.map((s) => {
                      const idx = stepsToShow.indexOf(s);
                      const isTerminalCompleted =
                        analysis.status === 'COMPLETED' && s === 'COMPLETED';
                      const isActive =
                        analysis.status === s && !isTerminalCompleted;
                      const isDone =
                        progressStepIndex > idx || isTerminalCompleted;
                      return (
                        <span
                          key={s}
                          className={`text-xs ${
                            analysis.status === 'FAILED' && isActive
                              ? 'text-red-600 dark:text-red-400 font-medium'
                              : isDone
                                ? 'text-green-600 dark:text-green-400'
                                : isActive
                                  ? 'text-blue-600 dark:text-blue-400 font-medium'
                                  : 'text-gray-400 dark:text-gray-500'
                          }`}
                        >
                          {statusLabel(s)}
                        </span>
                      );
                    })}
                  </div>
                </div>
              );
            })()}

            {/* Terminal states */}
            {analysis.status === 'COMPLETED' && (
              <div className="p-4 rounded-lg bg-green-50 dark:bg-green-900/20 border border-green-200 dark:border-green-800 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <CheckCircleIcon className="w-5 h-5 text-green-600" />
                  <p className="text-sm font-medium text-green-700 dark:text-green-300">
                    Analysis complete!
                  </p>
                </div>
                <button
                  onClick={() =>
                    navigate(
                      `${QUALISIGHT_PATH}/results/${analysis.analysis_id}`,
                    )
                  }
                  className="px-4 py-2 bg-green-600 hover:bg-green-700 text-white rounded-lg text-sm font-medium transition-colors"
                >
                  View Results →
                </button>
              </div>
            )}

            {analysis.status === 'FAILED' && (
              <div className="p-4 rounded-lg bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800">
                <div className="flex items-center gap-2 mb-1">
                  <ExclamationCircleIcon className="w-5 h-5 text-red-500" />
                  <p className="text-sm font-medium text-red-700 dark:text-red-300">
                    Analysis failed
                  </p>
                </div>
                {analysis.error_message && (
                  <p className="text-xs text-red-600 dark:text-red-400 mt-1 ml-7">
                    {analysis.error_message}
                  </p>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

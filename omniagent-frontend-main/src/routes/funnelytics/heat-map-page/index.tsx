import React, { useState, useEffect, useRef } from 'react';
import { getCitiesByCountry, CITIES_DATA } from '@data/cities';
import { getBaseUrl } from '@helpers/utilsHelper';
import { funnelyticsPost, funnelyticsGet } from '../utils/apiHelpers';
import {
  ChevronDownIcon,
  MagnifyingGlassIcon,
  XMarkIcon,
  AdjustmentsHorizontalIcon,
  FireIcon,
  ArrowPathIcon,
  DocumentTextIcon,
  ArrowUpIcon,
  ArrowDownIcon,
  ExclamationCircleIcon,
  PhotoIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  EyeIcon,
  EyeSlashIcon,
} from '@heroicons/react/24/outline';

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
      <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
        {label}
      </label>
      <button
        type="button"
        className="w-full px-3 py-2 text-sm text-left border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-orange-500 focus:border-orange-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 flex items-center justify-between transition-colors"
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
          className={`w-4 h-4 text-gray-400 transition-transform ${isOpen ? 'rotate-180' : ''}`}
        />
      </button>

      {isOpen && (
        <div className="absolute z-50 w-full mt-1 bg-white dark:bg-gray-700 border border-gray-300 dark:border-gray-600 rounded-md shadow-lg max-h-72 overflow-hidden flex flex-col">
          <div className="p-2 border-b border-gray-200 dark:border-gray-600">
            <div className="relative">
              <MagnifyingGlassIcon className="absolute left-2 top-1/2 transform -translate-y-1/2 w-4 h-4 text-gray-400" />
              <input
                ref={searchInputRef}
                type="text"
                className="w-full pl-8 pr-6 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded focus:outline-none focus:ring-1 focus:ring-orange-500 focus:border-orange-500 bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 placeholder-gray-500 dark:placeholder-gray-400"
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
                    className="w-full px-3 py-2 text-left text-sm hover:bg-gray-100 dark:hover:bg-gray-600 focus:outline-none focus:bg-gray-100 dark:focus:bg-gray-600 flex items-center transition-colors"
                    onClick={() => handleToggleOption(option)}
                  >
                    <input
                      type="checkbox"
                      checked={isSelected}
                      onChange={() => {}}
                      className="mr-2 text-orange-600 focus:ring-orange-500 border-gray-300 dark:border-gray-600 rounded"
                    />
                    <span
                      className={`flex-1 ${isSelected ? 'font-medium text-orange-700 dark:text-orange-400' : 'text-gray-900 dark:text-gray-100'}`}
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

// Country and OS options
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

const APP_TYPE_OPTIONS = [
  { value: 'pax', label: 'PAX (Passenger)' },
  { value: 'dax', label: 'DAX (Driver)' },
  { value: 'mex', label: 'MEX (Merchant)' },
  { value: 'all', label: 'All Apps' },
];

// Helper function to get API URL
const getHeatMapApiUrl = (endpoint: string): string => {
  if (getBaseUrl()) {
    return `${getBaseUrl()}${endpoint}`;
  }
  return endpoint;
};

// State Select Component - fetches states from unfold-be API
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
  appType?: 'dax' | 'pax' | 'mex' | 'all';
}

function StateSelect({
  value,
  onChange,
  onStateKeyChange,
  placeholder = 'Search for state...',
  className = '',
  id,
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
            app_type: appType === 'all' ? 'pax' : appType,
            limit: '50',
          });

          const response = await fetch(
            `${getHeatMapApiUrl('/api/funnelytics/unfold-screens')}?${params}`,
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
  }, [searchTerm, appType]);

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
      <button
        id={id}
        type="button"
        className="w-full px-3 py-2 text-sm text-left border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-orange-500 focus:border-orange-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 flex items-center justify-between"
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

      {isOpen && (
        <div className="absolute z-50 w-full mt-1 bg-white dark:bg-gray-800 border border-gray-300 dark:border-gray-600 rounded-md shadow-lg">
          <div className="p-2 border-b border-gray-200 dark:border-gray-600">
            <div className="relative">
              <MagnifyingGlassIcon className="absolute left-3 top-1/2 transform -translate-y-1/2 w-4 h-4 text-gray-400" />
              <input
                ref={searchInputRef}
                type="text"
                className="w-full pl-10 pr-8 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded focus:outline-none focus:ring-2 focus:ring-orange-500 focus:border-orange-500 bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 placeholder-gray-500 dark:placeholder-gray-400"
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
                <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-orange-500 mr-2"></div>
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
                      ? 'bg-orange-50 dark:bg-orange-900/20 text-orange-700 dark:text-orange-400 font-medium'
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

// State image detail type
interface StateImageDetail {
  imageURL: string;
  annotation?: string;
  description?: string;
  updatedBy?: string;
  updatedAt?: string;
  source?: string;
}

// Heat map result data type
interface HeatMapEvent {
  event_name: string;
  state_name: string;
  scope: string;
  partition_value: string;
  event_count: number;
  session_count: number;
  user_count: number;
  percentage?: number;
}

type HeatMapMetric = 'event_count' | 'session_count' | 'user_count';

const METRIC_LABELS: Record<HeatMapMetric, string> = {
  event_count: 'Event Count',
  session_count: 'Session Count',
  user_count: 'User Count',
};

export default function HeatMapPage() {
  // State management
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [countryCode, setCountryCode] = useState<string[]>([]);
  const [cityName, setCityName] = useState<string[]>([]);
  const [osType, setOsType] = useState<string[]>([]);
  const [selectedState, setSelectedState] = useState('HOME_SCREEN');
  const [selectedStateKey, setSelectedStateKey] = useState(
    'mobile:pax:HOME_SCREEN',
  );
  const [selectedAppType, setSelectedAppType] = useState<
    'pax' | 'dax' | 'mex' | 'all'
  >('pax');
  const [partitionField, setPartitionField] = useState<
    'country' | 'user_os' | 'pax_segment' | ''
  >('country');

  // Cities dropdown state
  const [cities, setCities] = useState<
    Array<{ city_name: string; country_code: string }>
  >([]);

  // Query state
  const [isLoading, setIsLoading] = useState(false);
  const [results, setResults] = useState<HeatMapEvent[]>([]);
  const [error, setError] = useState<string | null>(null);

  // Sorting state
  const [sortColumn, setSortColumn] = useState<string>('event_count');
  const [sortDirection, setSortDirection] = useState<'asc' | 'desc'>('desc');

  // Metric selector state
  const [selectedMetric, setSelectedMetric] =
    useState<HeatMapMetric>('event_count');

  // State image state
  const [stateImages, setStateImages] = useState<StateImageDetail[]>([]);
  const [currentImageIndex, setCurrentImageIndex] = useState(0);
  const [isLoadingImages, setIsLoadingImages] = useState(false);
  const [hoverEventName, setHoverEventName] = useState<string>('');
  const [boundingBoxes, setBoundingBoxes] = useState<any[]>([]);
  const imageRef = useRef<HTMLImageElement | null>(null);

  // Partition filter state
  const [selectedPartitionFilter, setSelectedPartitionFilter] =
    useState<string>('Overall');
  const [availablePartitions, setAvailablePartitions] = useState<string[]>([
    'Overall',
  ]);

  // Pagination state
  const [currentPage, setCurrentPage] = useState(1);
  const [itemsPerPage, setItemsPerPage] = useState(20);

  // Hidden events state
  const [hiddenEvents, setHiddenEvents] = useState<Set<string>>(new Set());
  const [showHiddenEvents, setShowHiddenEvents] = useState(false);

  // Custom WHERE clause state
  const [whereConditions, setWhereConditions] = useState<string[]>(['']);
  const [whereOperators, setWhereOperators] = useState<string[]>(['AND']);
  const [showWhereConditions, setShowWhereConditions] = useState(false);

  // Fetch state images when state is selected
  const fetchStateImages = async (stateKey: string) => {
    if (!stateKey) {
      setStateImages([]);
      return;
    }

    setIsLoadingImages(true);
    try {
      const response = await fetch(
        `${getHeatMapApiUrl('/api/funnelytics/state-details')}/${encodeURIComponent(stateKey)}`,
        {
          headers: {
            accept: 'application/json',
          },
          credentials: 'include',
        },
      );

      if (!response.ok) {
        console.error('Failed to fetch state details:', response.status);
        setStateImages([]);
        return;
      }

      const data = await response.json();

      if (
        data.state?.stateImageDetails &&
        Array.isArray(data.state.stateImageDetails)
      ) {
        const validImages = data.state.stateImageDetails.filter(
          (img: any) => img.imageURL,
        );
        setStateImages(validImages);
        setCurrentImageIndex(0);
        console.log(
          '📸 Loaded',
          validImages.length,
          'images for state:',
          stateKey,
        );
      } else {
        setStateImages([]);
      }
    } catch (err) {
      console.error('Error fetching state images:', err);
      setStateImages([]);
    } finally {
      setIsLoadingImages(false);
    }
  };

  // Handle state selection change
  const handleStateChange = (stateName: string) => {
    setSelectedState(stateName);
  };

  const handleStateKeyChange = (stateKey: string) => {
    setSelectedStateKey(stateKey);
    fetchStateImages(stateKey);
  };

  const findImageIndexForEvent = (eventName: string) => {
    if (!eventName) return -1;
    return stateImages.findIndex((image) => {
      try {
        return getBoundingBoxesForEvent(image, eventName).length > 0;
      } catch {
        return false;
      }
    });
  };

  // Ensure we have annotations for the hovered event; refetch state details if missing
  const ensureAnnotationsForEvent = async (eventName: string) => {
    if (!eventName || !selectedStateKey || isLoadingImages) return;

    const hasBoxes = stateImages.some((image) => {
      try {
        return getBoundingBoxesForEvent(image, eventName).length > 0;
      } catch {
        return false;
      }
    });

    if (!hasBoxes) {
      await fetchStateImages(selectedStateKey);
    }
  };

  const handleEventHover = (eventName: string) => {
    setHoverEventName(eventName);
    ensureAnnotationsForEvent(eventName);

    const targetIndex = findImageIndexForEvent(eventName);
    if (targetIndex >= 0 && targetIndex !== currentImageIndex) {
      setCurrentImageIndex(targetIndex);
    }
  };

  // Helpers for bounding boxes (from build page)
  const getBoundingBoxesForEvent = (
    imageDetail: StateImageDetail,
    eventName: string,
  ) => {
    if (!imageDetail.annotation || !eventName) return [];
    try {
      const annotations = JSON.parse(imageDetail.annotation);
      return annotations.filter(
        (annotation: any) => annotation.eventName === eventName,
      );
    } catch (error) {
      console.error('Error parsing annotation for bounding boxes:', error);
      return [];
    }
  };

  // Build a set of event names that have bounding boxes across loaded images
  const annotatedEvents = React.useMemo(() => {
    const names = new Set<string>();
    stateImages.forEach((image) => {
      if (!image.annotation) return;
      try {
        const annotations = JSON.parse(image.annotation);
        annotations.forEach((a: any) => {
          const hasBox =
            Number.isFinite(a?.x) &&
            Number.isFinite(a?.y) &&
            Number.isFinite(a?.width) &&
            Number.isFinite(a?.height) &&
            a.width > 0 &&
            a.height > 0;
          if (a?.eventName && hasBox) {
            names.add(a.eventName);
          }
        });
      } catch {
        // ignore malformed annotations
      }
    });
    return names;
  }, [stateImages]);

  const calculateBoundingBoxPosition = (
    imgElement: HTMLImageElement,
    box: any,
  ) => {
    const imageNaturalWidth = imgElement.naturalWidth || box.imageWidth;
    const imageNaturalHeight = imgElement.naturalHeight || box.imageHeight;

    // The image is displayed with object-contain inside a wrapper that matches its rendered size
    // clientWidth/clientHeight gives us the actual rendered dimensions of the image element
    const displayedImageWidth = imgElement.clientWidth;
    const displayedImageHeight = imgElement.clientHeight;

    // Scale factors: annotation box coordinates -> natural image -> displayed image
    // box.imageWidth/imageHeight are the dimensions at which annotations were created
    const annotationImageWidth = box.imageWidth || imageNaturalWidth;
    const annotationImageHeight = box.imageHeight || imageNaturalHeight;

    // Calculate the scale from annotation coordinates to displayed coordinates
    const scaleX = displayedImageWidth / annotationImageWidth;
    const scaleY = displayedImageHeight / annotationImageHeight;

    // No offset needed since overlays are now positioned relative to image wrapper
    const left = box.x * scaleX;
    const top = box.y * scaleY;
    const width = box.width * scaleX;
    const height = box.height * scaleY;

    return { left, top, width, height };
  };

  const computeBoundingBoxes = (eventName: string) => {
    if (!eventName) {
      setBoundingBoxes([]);
      return;
    }
    const image = stateImages[currentImageIndex];
    const imgEl = imageRef.current;
    if (!image || !imgEl) {
      setBoundingBoxes([]);
      return;
    }
    const boxes = getBoundingBoxesForEvent(image, eventName);
    if (!boxes.length) {
      setBoundingBoxes([]);
      return;
    }
    const positioned = boxes.map((box: any, idx: number) => {
      const pos = calculateBoundingBoxPosition(imgEl, box);
      return { id: `${eventName}-${idx}`, ...pos };
    });
    setBoundingBoxes(positioned);
  };

  // Load cities based on selected countries
  const loadCities = (selectedCountries: string[] = []) => {
    try {
      if (selectedCountries.length === 0) {
        setCities(CITIES_DATA);
      } else {
        const allCities = selectedCountries.flatMap((code) =>
          getCitiesByCountry(code),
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
        setCities(uniqueCities);
      }
    } catch (err) {
      console.error('Error loading cities:', err);
      setCities([]);
    }
  };

  useEffect(() => {
    loadCities(countryCode);
  }, [countryCode]);

  // Set default dates (1 day - same start and end date)
  useEffect(() => {
    const today = new Date();
    const todayStr = today.toISOString().split('T')[0];

    setEndDate(todayStr);
    setStartDate(todayStr);
  }, []);

  // Fetch default state images on mount
  useEffect(() => {
    if (selectedStateKey) {
      fetchStateImages(selectedStateKey);
    }
  }, []);

  // Execute the heat map query
  const executeQuery = async () => {
    if (!selectedState) {
      setError('Please select a state to analyze');
      return;
    }

    if (!startDate || !endDate) {
      setError('Please select a date range');
      return;
    }

    setIsLoading(true);
    setError(null);
    setResults([]);
    // Reset hidden events when executing a new query
    setHiddenEvents(new Set());
    setShowHiddenEvents(false);

    try {
      const whereClause = whereConditions
        .map((c, i) => ({
          condition: c.trim(),
          operator: whereOperators[i] || 'AND',
        }))
        .filter((item) => item.condition)
        .map((item, i, arr) =>
          i < arr.length - 1
            ? `${item.condition} ${item.operator}`
            : item.condition,
        )
        .join(' ');

      const queryData = {
        start_date: startDate,
        end_date: endDate,
        country_code: countryCode.length > 0 ? countryCode : [],
        city_names: cityName.length > 0 ? cityName : [],
        ost_type: osType.length > 0 ? osType : [],
        state_name: selectedState,
        state_key: selectedStateKey,
        app_type: selectedAppType,
        partition_field: partitionField || null,
        custom_where: whereClause || null,
      };

      console.log('🔥 Executing heat map query:', queryData);

      const response = await funnelyticsPost(
        '/api/funnelytics/heat-map-query',
        queryData,
      );

      if (!response.ok) {
        const errorData = await response
          .json()
          .catch(() => ({ detail: 'Unknown error' }));
        throw new Error(errorData.detail || `HTTP ${response.status}`);
      }

      const data = await response.json();

      // Debug: Log the raw response to understand its structure
      console.log('🔥 Heat map raw response:', data);
      console.log('🔥 Response keys:', Object.keys(data));

      if (data.error) {
        throw new Error(data.message || data.error);
      }

      // Handle different possible response formats from backend
      // Backend might return: { events: [...] } or { rows: [...] } or { results: [...] } or just [...]
      let eventData: any[] = [];
      if (Array.isArray(data)) {
        eventData = data;
      } else if (data.events && Array.isArray(data.events)) {
        eventData = data.events;
      } else if (data.rows && Array.isArray(data.rows)) {
        eventData = data.rows;
      } else if (data.results && Array.isArray(data.results)) {
        eventData = data.results;
      } else if (data.data && Array.isArray(data.data)) {
        eventData = data.data;
      }

      console.log('🔥 Parsed event data:', eventData.length, 'events');
      console.log('🔥 Sample event:', eventData[0]);

      // Normalize field names (backend might use different naming conventions)
      const normalizedEvents: HeatMapEvent[] = eventData.map((row: any) => ({
        event_name: row.event_name || row.event || row.eventName || '',
        state_name: row.state_name || row.state || row.stateName || '',
        scope: row.scope || '',
        partition_value: row.partition_value || row.partitionValue || 'Overall',
        event_count: Number(
          row.event_count ||
            row.eventCount ||
            row.events ||
            row.total_events ||
            0,
        ),
        session_count: Number(row.session_count || row.sessionCount || 0),
        user_count: Number(row.user_count || row.userCount || 0),
      }));

      // Extract unique partition values for the filter dropdown
      const uniquePartitions = [
        ...new Set(normalizedEvents.map((e) => e.partition_value)),
      ].sort();
      // Ensure "Overall" is first if it exists
      const sortedPartitions = uniquePartitions.includes('Overall')
        ? ['Overall', ...uniquePartitions.filter((p) => p !== 'Overall')]
        : uniquePartitions;
      setAvailablePartitions(sortedPartitions);

      // Reset filter to "Overall" if available, otherwise first partition
      setSelectedPartitionFilter(
        sortedPartitions.includes('Overall')
          ? 'Overall'
          : sortedPartitions[0] || 'Overall',
      );

      setResults(normalizedEvents);
      console.log(
        '✅ Heat map query completed:',
        normalizedEvents.length,
        'events found',
      );
      console.log('📊 Available partitions:', sortedPartitions);
    } catch (err) {
      console.error('❌ Heat map query failed:', err);
      setError(
        err instanceof Error ? err.message : 'An unknown error occurred',
      );
    } finally {
      setIsLoading(false);
    }
  };

  // Get heat color based on percentage (0-100)
  const getHeatColor = (percentage: number): string => {
    // Color gradient from cool (blue) to hot (red)
    if (percentage >= 90) return 'bg-red-600 text-white';
    if (percentage >= 75) return 'bg-orange-500 text-white';
    if (percentage >= 50) return 'bg-yellow-400 text-gray-900';
    if (percentage >= 25) return 'bg-green-400 text-gray-900';
    return 'bg-blue-300 text-gray-900';
  };

  // Toggle hide/unhide event
  const toggleEventVisibility = (eventName: string) => {
    setHiddenEvents((prev) => {
      const newSet = new Set(prev);
      if (newSet.has(eventName)) {
        newSet.delete(eventName);
      } else {
        newSet.add(eventName);
      }
      return newSet;
    });
  };

  // Filter and sort results, computing percentages based on the selected metric
  const filteredAndSortedResults = React.useMemo(() => {
    const filtered = results.filter(
      (event) => event.partition_value === selectedPartitionFilter,
    );

    // Calculate percentages based on visible events only using the selected metric
    const visibleEvents = filtered.filter(
      (event) => !hiddenEvents.has(event.event_name),
    );

    const totalByPartition: Record<string, number> = {};
    visibleEvents.forEach((event: HeatMapEvent) => {
      const partition = event.partition_value;
      const count = event[selectedMetric] || 0;
      totalByPartition[partition] = (totalByPartition[partition] || 0) + count;
    });

    const eventsWithRecalculatedPercentage = filtered.map((event) => {
      const partitionTotal = totalByPartition[event.partition_value] || 1;
      return {
        ...event,
        percentage:
          partitionTotal > 0
            ? ((event[selectedMetric] || 0) / partitionTotal) * 100
            : 0,
      };
    });

    let finalFiltered = eventsWithRecalculatedPercentage;
    if (!showHiddenEvents) {
      finalFiltered = finalFiltered.filter(
        (event) => !hiddenEvents.has(event.event_name),
      );
    }

    return finalFiltered.sort((a, b) => {
      const aVal = a[sortColumn as keyof HeatMapEvent];
      const bVal = b[sortColumn as keyof HeatMapEvent];

      if (aVal == null && bVal == null) return 0;
      if (aVal == null) return 1;
      if (bVal == null) return -1;

      const aNum = Number(aVal);
      const bNum = Number(bVal);

      if (!Number.isNaN(aNum) && !Number.isNaN(bNum)) {
        return sortDirection === 'asc' ? aNum - bNum : bNum - aNum;
      }

      const aStr = String(aVal).toLowerCase();
      const bStr = String(bVal).toLowerCase();

      return sortDirection === 'asc'
        ? aStr.localeCompare(bStr)
        : bStr.localeCompare(aStr);
    });
  }, [
    results,
    sortColumn,
    sortDirection,
    selectedPartitionFilter,
    selectedMetric,
    hiddenEvents,
    showHiddenEvents,
  ]);

  // Paginated results
  const paginatedResults = React.useMemo(() => {
    const startIndex = (currentPage - 1) * itemsPerPage;
    const endIndex = startIndex + itemsPerPage;
    return filteredAndSortedResults.slice(startIndex, endIndex);
  }, [filteredAndSortedResults, currentPage, itemsPerPage]);

  // Calculate total pages
  const totalPages = Math.ceil(filteredAndSortedResults.length / itemsPerPage);

  // Reset to page 1 when partition filter, sorting, metric, or hidden events change
  useEffect(() => {
    setCurrentPage(1);
  }, [
    selectedPartitionFilter,
    selectedMetric,
    sortColumn,
    sortDirection,
    hiddenEvents,
    showHiddenEvents,
  ]);

  // Recompute overlays when hover or image changes
  useEffect(() => {
    computeBoundingBoxes(hoverEventName);
  }, [hoverEventName, currentImageIndex, stateImages]);

  // Compute min/max traffic percentage within the filtered set for relative bar scaling/color
  const partitionTrafficStats = React.useMemo(() => {
    if (!filteredAndSortedResults.length) {
      return { min: 0, max: 0 };
    }
    const values = filteredAndSortedResults.map((e) => e.percentage || 0);
    return {
      min: Math.min(...values),
      max: Math.max(...values),
    };
  }, [filteredAndSortedResults]);

  // Map relative percentage (0-100) to heat colors (green -> yellow -> orange -> red)
  const getRelativeHeatColor = (relativePercent: number): string => {
    if (relativePercent >= 75) return 'bg-red-500 text-white';
    if (relativePercent >= 50) return 'bg-orange-500 text-white';
    if (relativePercent >= 25) return 'bg-yellow-400 text-gray-900';
    return 'bg-green-500 text-white';
  };

  // Map heat color to overlay styling for bounding boxes
  const getOverlayColorClass = (eventName: string): string => {
    const event = filteredAndSortedResults.find(
      (e) => e.event_name === eventName,
    );
    if (!event) return 'border-2 border-blue-400 bg-blue-400/25';

    const pct = event.percentage || 0;
    const { min, max } = partitionTrafficStats;
    const rel = max > min ? ((pct - min) / (max - min)) * 100 : 100;
    const clamped = Math.min(Math.max(rel, 5), 100);
    const base = getRelativeHeatColor(clamped).split(' ')[0];

    const map: Record<string, string> = {
      'bg-red-500': 'border-2 border-red-500 bg-red-500/30',
      'bg-orange-500': 'border-2 border-orange-500 bg-orange-500/30',
      'bg-yellow-400': 'border-2 border-yellow-400 bg-yellow-400/30',
      'bg-green-500': 'border-2 border-green-500 bg-green-500/30',
    };

    return map[base] || 'border-2 border-blue-400 bg-blue-400/25';
  };

  // AI-style concise summary text (percent-based) derived from current results
  const aiSummaryText = React.useMemo(() => {
    if (!results.length) return null;

    const byPartition = results.reduce<Record<string, HeatMapEvent[]>>(
      (acc, row) => {
        const part = row.partition_value || 'Overall';
        acc[part] = acc[part] || [];
        acc[part].push(row);
        return acc;
      },
      {},
    );

    const getTop = (rows: HeatMapEvent[], limit = 3) =>
      [...rows]
        .sort(
          (a, b) =>
            (b.percentage || 0) - (a.percentage || 0) ||
            (b.event_count || 0) - (a.event_count || 0),
        )
        .slice(0, limit);

    const overall = byPartition.Overall || [];
    const overallTop = getTop(overall);
    if (!overallTop.length) return null;

    const fmt = (e: HeatMapEvent) =>
      `${e.event_name || 'Unknown'} (${(e.percentage || 0).toFixed(1)}%)`;
    const overallSentence = (() => {
      if (overallTop.length === 1)
        return `${fmt(overallTop[0])} is the top event overall.`;
      if (overallTop.length === 2)
        return `${fmt(overallTop[0])} and ${fmt(overallTop[1])} are the top events overall.`;
      return `${fmt(overallTop[0])}, ${fmt(overallTop[1])} and ${fmt(overallTop[2])} are the top 3 highly trafficked events overall.`;
    })();

    // Group partitions by their top event to avoid repetitive sentences
    const partitionGroups = new Map<
      string,
      { partitions: string[]; pct: number }
    >();
    Object.entries(byPartition).forEach(([partition, rows]) => {
      if (partition === 'Overall') return;
      const top = getTop(rows, 1);
      if (!top.length) return;
      const topName = top[0].event_name || 'Unknown';
      const topPct = Number((top[0].percentage || 0).toFixed(1));
      if (!partitionGroups.has(topName)) {
        partitionGroups.set(topName, { partitions: [], pct: topPct });
      }
      const entry = partitionGroups.get(topName)!;
      // keep the highest pct seen for that event across partitions for context
      entry.pct = Math.max(entry.pct, topPct);
      entry.partitions.push(partition);
    });

    const partitionSentences: string[] = [];
    partitionGroups.forEach(({ partitions, pct }, eventName) => {
      if (!partitions.length) return;
      // skip if same top as overall top1 and partitions align; still useful to mention? keep it concise
      if (eventName === overallTop[0].event_name) {
        partitionSentences.push(
          `${eventName} leads in ${partitions.join(', ')} (up to ${pct.toFixed(1)}%).`,
        );
        return;
      }
      partitionSentences.push(
        `${eventName} is top in ${partitions.join(', ')} (up to ${pct.toFixed(1)}%).`,
      );
    });

    return [overallSentence, ...partitionSentences].join(' ');
  }, [results]);

  const handleSort = (column: string) => {
    if (sortColumn === column) {
      setSortDirection(sortDirection === 'asc' ? 'desc' : 'asc');
    } else {
      setSortColumn(column);
      setSortDirection('desc');
    }
  };

  // Copy results to clipboard
  const copyToClipboard = async () => {
    try {
      const headers = [
        'Event Name',
        'State',
        'Scope',
        'Partition',
        'Event Count',
        'Session Count',
        'User Count',
        'Traffic %',
      ].join('\t');
      const rows = filteredAndSortedResults
        .map((row) =>
          [
            row.event_name,
            row.state_name,
            row.scope,
            row.partition_value,
            row.event_count,
            row.session_count,
            row.user_count,
            `${(row.percentage || 0).toFixed(1)}%`,
          ].join('\t'),
        )
        .join('\n');

      await navigator.clipboard.writeText(`${headers}\n${rows}`);
      alert('Data copied to clipboard!');
    } catch (err) {
      console.error('Failed to copy:', err);
      alert('Failed to copy data to clipboard');
    }
  };

  return (
    <div className="min-h-screen bg-white dark:from-gray-900 dark:via-gray-800 dark:to-gray-900">
      <div className="w-full px-4 sm:px-6 lg:px-8 py-6 space-y-6">
        {/* Filters Section */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow-lg border border-gray-200 dark:border-gray-700 p-6">
          <div className="flex items-center mb-4">
            <AdjustmentsHorizontalIcon className="w-5 h-5 text-orange-500 mr-2" />
            <h2 className="text-lg font-semibold text-gray-900 dark:text-white">
              Filters
            </h2>
          </div>

          <div className="flex flex-row gap-3">
            {/* Start Date */}
            <div className="flex-1 min-w-0">
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                Start Date
              </label>
              <input
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-orange-500 focus:border-orange-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
              />
            </div>

            {/* End Date */}
            <div className="flex-1 min-w-0">
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                End Date
              </label>
              <input
                type="date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-orange-500 focus:border-orange-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
              />
            </div>

            {/* Funnel Partition Selector */}
            <div className="flex-1 min-w-0">
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                Funnel Partition
              </label>
              <select
                value={partitionField}
                onChange={(e) =>
                  setPartitionField(
                    e.target.value as
                      | 'country'
                      | 'user_os'
                      | 'pax_segment'
                      | '',
                  )
                }
                className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-orange-500 focus:border-orange-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
              >
                <option value="country">Country</option>
                <option value="user_os">User OS</option>
                <option value="pax_segment">PAX Segment</option>
              </select>
            </div>

            {/* Country */}
            <div className="flex-1 min-w-0">
              <MultiSelectDropdown
                options={COUNTRY_OPTIONS.filter((c) => c.value).map(
                  (c) => c.value,
                )}
                selectedValues={countryCode}
                onChange={setCountryCode}
                label="Country"
                placeholder="All Countries"
              />
            </div>

            {/* City */}
            <div className="flex-1 min-w-0">
              <MultiSelectDropdown
                options={cities.map((c) => c.city_name)}
                selectedValues={cityName}
                onChange={setCityName}
                label="City"
                placeholder="All Cities"
              />
            </div>

            {/* OS Type */}
            <div className="flex-1 min-w-0">
              <MultiSelectDropdown
                options={OS_OPTIONS.filter((o) => o.value).map((o) => o.value)}
                selectedValues={osType}
                onChange={setOsType}
                label="Operating System"
                placeholder="All Platforms"
              />
            </div>
          </div>
        </div>

        {/* Error Display */}
        {error && (
          <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-xl p-4">
            <div className="flex items-center">
              <ExclamationCircleIcon className="w-5 h-5 text-red-600 dark:text-red-400 mr-3" />
              <span className="text-red-800 dark:text-red-200 font-medium">
                {error}
              </span>
            </div>
          </div>
        )}

        {/* Side by Side Layout: State Preview + Results */}
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(12, 1fr)',
            gap: '1.5rem',
            width: '100%',
          }}
        >
          {/* State Preview Container (LEFT) - 5 out of 12 columns */}
          <div id="tour-heatmap-state" style={{ gridColumn: 'span 5' }}>
            <div className="lg:sticky lg:top-6 bg-white dark:bg-gray-800 rounded-xl shadow-lg border border-gray-200 dark:border-gray-700 p-6 h-full overflow-visible">
              <div className="flex items-center mb-4">
                <PhotoIcon className="w-5 h-5 text-orange-500 mr-2" />
                <h3 className="text-lg font-semibold text-gray-900 dark:text-white">
                  State Preview
                </h3>
              </div>

              {/* App Type and State Filters - Horizontal Row */}
              <div className="flex flex-row items-start gap-4 mb-4">
                {/* App Type */}
                <div className="flex-1 min-w-0">
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                    App Type
                  </label>
                  <select
                    value={selectedAppType}
                    onChange={(e) => {
                      setSelectedAppType(
                        e.target.value as 'pax' | 'dax' | 'mex' | 'all',
                      );
                      setSelectedState('');
                      setSelectedStateKey('');
                      setStateImages([]);
                      setCurrentImageIndex(0);
                    }}
                    className="w-full px-3 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-orange-500 focus:border-orange-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                  >
                    {APP_TYPE_OPTIONS.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </div>

                {/* State Selection */}
                <div className="flex-1 min-w-0">
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                    State<span className="text-red-500 ml-0.5">*</span>
                  </label>
                  <StateSelect
                    value={selectedState}
                    onChange={handleStateChange}
                    onStateKeyChange={handleStateKeyChange}
                    appType={
                      selectedAppType === 'all' ? 'pax' : selectedAppType
                    }
                    placeholder="Search for a state..."
                  />
                </div>

                {/* Generate Heat Map Button */}
                <div className="flex-shrink-0">
                  {/* Invisible label spacer to align button with inputs */}
                  <div className="block text-sm font-medium mb-2 invisible">
                    &nbsp;
                  </div>
                  <button
                    onClick={executeQuery}
                    disabled={isLoading || !selectedState}
                    className="inline-flex items-center justify-center px-5 py-2 text-sm bg-green-500 text-white font-semibold rounded-md shadow-md hover:bg-green-600 hover:shadow-lg focus:outline-none focus:ring-2 focus:ring-green-500 focus:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed transition-all duration-200"
                  >
                    {isLoading ? (
                      <>
                        <ArrowPathIcon className="w-4 h-4 mr-2 animate-spin" />
                        Analyzing...
                      </>
                    ) : (
                      <>
                        <FireIcon className="w-4 h-4 mr-2" />
                        Generate Heat Map
                      </>
                    )}
                  </button>
                </div>
              </div>

              {/* Custom WHERE Clause */}
              <div className="mt-3">
                <button
                  type="button"
                  onClick={() => setShowWhereConditions(!showWhereConditions)}
                  className="flex items-center gap-2 text-xs text-gray-700 dark:text-gray-300 hover:text-green-600 dark:hover:text-green-400 transition-colors"
                >
                  <svg
                    className={`w-3 h-3 transition-transform ${showWhereConditions ? 'rotate-90' : ''}`}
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
                    Custom <span className="font-bold">WHERE</span>
                  </span>
                  {whereConditions.some((c) => c.trim()) &&
                    !showWhereConditions && (
                      <span className="text-xs text-green-600 dark:text-green-400 font-medium">
                        (Active)
                      </span>
                    )}
                </button>
              </div>

              {showWhereConditions && (
                <div className="mt-2 p-3 bg-gray-50 dark:bg-gray-800/50 border border-gray-200 dark:border-gray-600 rounded-lg">
                  <div className="space-y-2">
                    {whereConditions.map((condition, index) => (
                      <div key={index}>
                        <div className="flex gap-2">
                          <input
                            type="text"
                            value={condition}
                            onChange={(e) => {
                              const newConditions = [...whereConditions];
                              newConditions[index] = e.target.value;
                              setWhereConditions(newConditions);
                            }}
                            placeholder="e.g., element_at(data, 'NAV_TYPE') IN ('2W','4W')"
                            className="flex-1 px-3 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-500 dark:placeholder-gray-400"
                          />
                          {whereConditions.length > 1 && (
                            <button
                              type="button"
                              onClick={() => {
                                setWhereConditions(
                                  whereConditions.filter((_, i) => i !== index),
                                );
                                setWhereOperators(
                                  whereOperators.filter((_, i) => i !== index),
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
                          {index === whereConditions.length - 1 &&
                            whereConditions.length < 5 && (
                              <button
                                type="button"
                                onClick={() => {
                                  setWhereConditions([...whereConditions, '']);
                                  setWhereOperators([...whereOperators, 'AND']);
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
                        {index < whereConditions.length - 1 && (
                          <div className="flex items-center my-1">
                            <select
                              value={whereOperators[index] || 'AND'}
                              onChange={(e) => {
                                const newOperators = [...whereOperators];
                                newOperators[index] = e.target.value;
                                setWhereOperators(newOperators);
                              }}
                              className="px-3 py-2 text-sm font-semibold border border-gray-300 dark:border-gray-600 rounded-md bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-green-500"
                            >
                              <option value="AND">AND</option>
                              <option value="OR">OR</option>
                            </select>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* State Image Preview */}
              {isLoadingImages ? (
                <div className="flex items-center justify-center h-[400px] bg-gray-100 dark:bg-gray-700 rounded-lg">
                  <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-orange-500"></div>
                  <span className="ml-3 text-sm text-gray-500 dark:text-gray-400">
                    Loading state image...
                  </span>
                </div>
              ) : stateImages.length > 0 ? (
                <div className="relative">
                  <div
                    className="relative w-full bg-gray-100 dark:bg-gray-700 rounded-lg overflow-hidden flex items-center justify-center"
                    style={{ height: '400px' }}
                  >
                    {/* Wrapper for image + overlays - positioned relative so overlays align with image */}
                    <div className="relative inline-block max-w-full max-h-full">
                      <img
                        ref={imageRef}
                        src={stateImages[currentImageIndex]?.imageURL}
                        alt={`${selectedState} - Image ${currentImageIndex + 1}`}
                        className="max-w-full max-h-full object-contain block"
                        style={{ maxHeight: '400px' }}
                        onLoad={() => computeBoundingBoxes(hoverEventName)}
                      />
                      {/* Bounding box overlays - positioned relative to the image wrapper */}
                      {boundingBoxes.map((box) => (
                        <div
                          key={box.id}
                          className={`absolute ${getOverlayColorClass(hoverEventName)}`}
                          style={{
                            left: `${box.left}px`,
                            top: `${box.top}px`,
                            width: `${box.width}px`,
                            height: `${box.height}px`,
                            pointerEvents: 'none',
                          }}
                        />
                      ))}
                    </div>
                  </div>

                  {/* Image navigation */}
                  {stateImages.length > 1 && (
                    <div className="flex items-center justify-center mt-3 space-x-4">
                      <button
                        onClick={() =>
                          setCurrentImageIndex((prev) =>
                            prev > 0 ? prev - 1 : stateImages.length - 1,
                          )
                        }
                        className="p-2 rounded-full bg-gray-200 dark:bg-gray-600 hover:bg-gray-300 dark:hover:bg-gray-500 transition-colors"
                      >
                        <ChevronLeftIcon className="w-5 h-5 text-gray-600 dark:text-gray-300" />
                      </button>
                      <span className="text-sm text-gray-600 dark:text-gray-400">
                        {currentImageIndex + 1} / {stateImages.length}
                      </span>
                      <button
                        onClick={() =>
                          setCurrentImageIndex((prev) =>
                            prev < stateImages.length - 1 ? prev + 1 : 0,
                          )
                        }
                        className="p-2 rounded-full bg-gray-200 dark:bg-gray-600 hover:bg-gray-300 dark:hover:bg-gray-500 transition-colors"
                      >
                        <ChevronRightIcon className="w-5 h-5 text-gray-600 dark:text-gray-300" />
                      </button>
                    </div>
                  )}
                </div>
              ) : (
                <div className="flex flex-col items-center justify-center h-[400px] bg-gray-100 dark:bg-gray-700 rounded-lg">
                  <PhotoIcon className="w-12 h-12 text-gray-400 dark:text-gray-500 mb-2" />
                  <span className="text-gray-500 dark:text-gray-400 text-sm">
                    No image available for this state
                  </span>
                </div>
              )}
            </div>
          </div>

          {/* Results Container (RIGHT) - 7 out of 12 columns */}
          <div
            id="tour-heatmap-results"
            style={{ gridColumn: 'span 7' }}
            className="bg-white dark:bg-gray-800 rounded-xl shadow-lg border border-gray-200 dark:border-gray-700 p-6"
          >
            {!selectedState ? (
              <div className="flex flex-col items-center justify-center py-12">
                <FireIcon className="w-16 h-16 text-gray-300 dark:text-gray-600 mb-4" />
                <h3 className="text-lg font-medium text-gray-900 dark:text-gray-100 mb-2">
                  No state selected
                </h3>
                <p className="text-gray-500 dark:text-gray-400 text-center">
                  Select an app type and state to see event traffic analysis
                </p>
              </div>
            ) : results.length > 0 ? (
              <>
                <div className="flex items-center justify-between mb-6">
                  <div className="flex items-center">
                    <FireIcon className="w-5 h-5 text-orange-500 mr-2" />
                    <h2 className="text-lg font-semibold text-gray-900 dark:text-white">
                      Event Traffic for "{selectedState}"
                    </h2>
                    <span className="ml-3 px-3 py-1 text-sm bg-orange-100 dark:bg-orange-900/30 text-orange-800 dark:text-orange-200 rounded-full">
                      {filteredAndSortedResults.length} events
                    </span>
                  </div>
                  <button
                    onClick={copyToClipboard}
                    className="inline-flex items-center px-4 py-2 text-sm bg-gray-100 dark:bg-gray-700 text-gray-700 dark:text-gray-300 rounded-lg hover:bg-gray-200 dark:hover:bg-gray-600 transition-colors"
                  >
                    <DocumentTextIcon className="w-4 h-4 mr-2" />
                    Copy Data
                  </button>
                </div>

                {/* Partition Filter & Metric Selector */}
                <div className="mb-4 flex flex-wrap items-center gap-3">
                  <label className="text-sm font-medium text-gray-700 dark:text-gray-300">
                    Filter by Partition:
                  </label>
                  <select
                    value={selectedPartitionFilter}
                    onChange={(e) => setSelectedPartitionFilter(e.target.value)}
                    className="px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-orange-500 focus:border-orange-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                  >
                    {availablePartitions.map((partition) => (
                      <option key={partition} value={partition}>
                        {partition}
                      </option>
                    ))}
                  </select>

                  <label className="text-sm font-medium text-gray-700 dark:text-gray-300 ml-2">
                    Traffic % Metric:
                  </label>
                  <select
                    value={selectedMetric}
                    onChange={(e) =>
                      setSelectedMetric(e.target.value as HeatMapMetric)
                    }
                    className="px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-orange-500 focus:border-orange-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                  >
                    <option value="event_count">Event Count</option>
                    <option value="session_count">Session Count</option>
                    <option value="user_count">User Count</option>
                  </select>

                  <span className="text-sm text-gray-500 dark:text-gray-400">
                    ({paginatedResults.length} of{' '}
                    {filteredAndSortedResults.length} events
                    {totalPages > 1 &&
                      ` • Page ${currentPage} of ${totalPages}`}
                    )
                  </span>

                  {/* Show Hidden Events Toggle */}
                  {hiddenEvents.size > 0 && (
                    <label className="flex items-center gap-2 ml-auto cursor-pointer">
                      <input
                        type="checkbox"
                        checked={showHiddenEvents}
                        onChange={(e) => setShowHiddenEvents(e.target.checked)}
                        className="w-4 h-4 text-orange-600 border-gray-300 rounded focus:ring-orange-500 focus:ring-2"
                      />
                      <span className="text-sm text-gray-700 dark:text-gray-300">
                        Show hidden events ({hiddenEvents.size})
                      </span>
                    </label>
                  )}
                </div>

                {/* AI Summary */}
                {aiSummaryText && (
                  <div className="mb-4">
                    <h3 className="text-sm font-semibold text-gray-900 dark:text-gray-100 mb-1">
                      AI Summary
                    </h3>
                    <p className="text-sm text-gray-900 dark:text-gray-100 leading-relaxed">
                      {aiSummaryText}
                    </p>
                  </div>
                )}

                {/* Results Table */}
                <div className="overflow-x-auto">
                  <div className="rounded-lg border border-gray-200 dark:border-gray-600">
                    <table className="min-w-full table-auto">
                      <thead className="bg-gray-50 dark:bg-gray-700">
                        <tr>
                          {[
                            {
                              key: 'event_name',
                              label: 'Event Name',
                              align: 'left',
                            },
                            {
                              key: 'partition_value',
                              label: 'Partition',
                              align: 'left',
                            },
                            {
                              key: 'event_count',
                              label: 'Events',
                              align: 'right',
                            },
                            {
                              key: 'session_count',
                              label: 'Sessions',
                              align: 'right',
                            },
                            {
                              key: 'user_count',
                              label: 'Users',
                              align: 'right',
                            },
                            {
                              key: 'percentage',
                              label: `Traffic % (${METRIC_LABELS[selectedMetric]})`,
                              align: 'left',
                            },
                            {
                              key: 'actions',
                              label: 'Actions',
                              align: 'center',
                            },
                          ].map(({ key, label, align }) => (
                            <th
                              key={key}
                              onClick={() =>
                                key !== 'actions' && handleSort(key)
                              }
                              className={`px-4 py-3 text-xs font-medium text-gray-500 dark:text-gray-300 uppercase border-b border-gray-200 dark:border-gray-600 ${key !== 'actions' ? 'cursor-pointer hover:bg-gray-100 dark:hover:bg-gray-600' : ''} select-none transition-colors ${align === 'right' ? 'text-right' : align === 'center' ? 'text-center' : 'text-left'}`}
                            >
                              <div
                                className={`flex items-center space-x-1 ${align === 'right' ? 'justify-end' : ''}`}
                              >
                                <span>{label}</span>
                                <span
                                  className={
                                    sortColumn === key
                                      ? 'text-orange-600 dark:text-orange-400'
                                      : 'text-gray-400 dark:text-gray-500'
                                  }
                                >
                                  {key !== 'actions' &&
                                    (sortColumn === key ? (
                                      sortDirection === 'asc' ? (
                                        <ArrowUpIcon className="w-3 h-3" />
                                      ) : (
                                        <ArrowDownIcon className="w-3 h-3" />
                                      )
                                    ) : (
                                      '↕'
                                    ))}
                                </span>
                              </div>
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-gray-200 dark:divide-gray-600 bg-white dark:bg-gray-800">
                        {paginatedResults.map((event, index) => {
                          const isHidden = hiddenEvents.has(event.event_name);
                          return (
                            <tr
                              key={index}
                              className={`hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors ${
                                isHidden && showHiddenEvents
                                  ? 'opacity-50 bg-gray-50 dark:bg-gray-900'
                                  : ''
                              }`}
                              onMouseEnter={() =>
                                handleEventHover(event.event_name)
                              }
                              onMouseLeave={() => setHoverEventName('')}
                            >
                              <td className="px-4 py-3 text-sm font-medium border-b border-gray-200 dark:border-gray-600">
                                <span
                                  className={
                                    annotatedEvents.has(event.event_name)
                                      ? 'text-orange-600 dark:text-orange-300'
                                      : 'text-gray-900 dark:text-gray-100'
                                  }
                                >
                                  {event.event_name}
                                </span>
                              </td>
                              <td className="px-4 py-3 text-sm text-gray-700 dark:text-gray-300 border-b border-gray-200 dark:border-gray-600">
                                {event.partition_value}
                              </td>
                              <td className="px-4 py-3 text-sm text-gray-900 dark:text-gray-100 border-b border-gray-200 dark:border-gray-600 font-mono text-right">
                                {(event.event_count || 0).toLocaleString()}
                              </td>
                              <td className="px-4 py-3 text-sm text-gray-900 dark:text-gray-100 border-b border-gray-200 dark:border-gray-600 font-mono text-right">
                                {(event.session_count || 0).toLocaleString()}
                              </td>
                              <td className="px-4 py-3 text-sm text-gray-900 dark:text-gray-100 border-b border-gray-200 dark:border-gray-600 font-mono text-right">
                                {(event.user_count || 0).toLocaleString()}
                              </td>
                              <td className="px-4 py-3 text-sm border-b border-gray-200 dark:border-gray-600">
                                <div className="flex items-center space-x-3">
                                  <div className="w-32 bg-gray-200 dark:bg-gray-600 rounded-full h-3 overflow-hidden flex-shrink-0">
                                    {(() => {
                                      const pct = event.percentage || 0;
                                      const { min, max } =
                                        partitionTrafficStats;
                                      const rel =
                                        max > min
                                          ? ((pct - min) / (max - min)) * 100
                                          : 100;
                                      const clamped = Math.min(
                                        Math.max(rel, 5),
                                        100,
                                      );
                                      const color =
                                        getRelativeHeatColor(clamped).split(
                                          ' ',
                                        )[0];
                                      return (
                                        <div
                                          className={`h-full rounded-full ${color}`}
                                          style={{ width: `${clamped}%` }}
                                        />
                                      );
                                    })()}
                                  </div>
                                  <span
                                    className={`px-2 py-1 text-xs font-semibold rounded whitespace-nowrap ${(() => {
                                      const pct = event.percentage || 0;
                                      const { min, max } =
                                        partitionTrafficStats;
                                      const rel =
                                        max > min
                                          ? ((pct - min) / (max - min)) * 100
                                          : 100;
                                      const clamped = Math.min(
                                        Math.max(rel, 5),
                                        100,
                                      );
                                      return getRelativeHeatColor(clamped);
                                    })()}`}
                                  >
                                    {(event.percentage || 0).toFixed(1)}%
                                  </span>
                                </div>
                              </td>
                              <td className="px-4 py-3 text-sm border-b border-gray-200 dark:border-gray-600 text-center">
                                <button
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    toggleEventVisibility(event.event_name);
                                  }}
                                  className="p-1.5 rounded-md hover:bg-gray-100 dark:hover:bg-gray-700 transition-colors"
                                  title={
                                    hiddenEvents.has(event.event_name)
                                      ? 'Show event'
                                      : 'Hide event'
                                  }
                                >
                                  {hiddenEvents.has(event.event_name) ? (
                                    <EyeSlashIcon className="w-5 h-5 text-gray-400 hover:text-gray-600 dark:hover:text-gray-300" />
                                  ) : (
                                    <EyeIcon className="w-5 h-5 text-gray-400 hover:text-gray-600 dark:hover:text-gray-300" />
                                  )}
                                </button>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>

                {/* Pagination Controls */}
                {filteredAndSortedResults.length > 0 && (
                  <div className="mt-6 flex flex-col sm:flex-row items-center justify-between gap-4">
                    {/* Items per page selector */}
                    <div className="flex items-center gap-2">
                      <label className="text-sm text-gray-700 dark:text-gray-300">
                        Items per page:
                      </label>
                      <select
                        value={itemsPerPage}
                        onChange={(e) => {
                          setItemsPerPage(Number(e.target.value));
                          setCurrentPage(1);
                        }}
                        className="px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-orange-500 focus:border-orange-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                      >
                        <option value={10}>10</option>
                        <option value={20}>20</option>
                        <option value={50}>50</option>
                        <option value={100}>100</option>
                      </select>
                    </div>

                    {/* Page info */}
                    <div className="text-sm text-gray-700 dark:text-gray-300">
                      Showing{' '}
                      <span className="font-medium">
                        {(currentPage - 1) * itemsPerPage + 1}
                      </span>{' '}
                      to{' '}
                      <span className="font-medium">
                        {Math.min(
                          currentPage * itemsPerPage,
                          filteredAndSortedResults.length,
                        )}
                      </span>{' '}
                      of{' '}
                      <span className="font-medium">
                        {filteredAndSortedResults.length}
                      </span>{' '}
                      events
                    </div>

                    {/* Pagination buttons */}
                    <div className="flex items-center gap-2">
                      <button
                        onClick={() =>
                          setCurrentPage((prev) => Math.max(1, prev - 1))
                        }
                        disabled={currentPage === 1}
                        className="px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-orange-500 focus:border-orange-500 bg-white dark:bg-gray-700 text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-600 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                      >
                        Previous
                      </button>

                      {/* Page numbers */}
                      <div className="flex items-center gap-1">
                        {Array.from(
                          { length: Math.min(totalPages, 7) },
                          (_, i) => {
                            let pageNum: number;
                            if (totalPages <= 7) {
                              pageNum = i + 1;
                            } else if (currentPage <= 4) {
                              pageNum = i + 1;
                            } else if (currentPage >= totalPages - 3) {
                              pageNum = totalPages - 6 + i;
                            } else {
                              pageNum = currentPage - 3 + i;
                            }

                            return (
                              <button
                                key={pageNum}
                                onClick={() => setCurrentPage(pageNum)}
                                className={`px-3 py-1.5 text-sm rounded-md focus:outline-none focus:ring-2 focus:ring-orange-500 transition-colors ${
                                  currentPage === pageNum
                                    ? 'bg-orange-500 text-white'
                                    : 'border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-600'
                                }`}
                              >
                                {pageNum}
                              </button>
                            );
                          },
                        )}
                      </div>

                      <button
                        onClick={() =>
                          setCurrentPage((prev) =>
                            Math.min(totalPages, prev + 1),
                          )
                        }
                        disabled={currentPage === totalPages}
                        className="px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-orange-500 focus:border-orange-500 bg-white dark:bg-gray-700 text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-600 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                      >
                        Next
                      </button>
                    </div>
                  </div>
                )}
              </>
            ) : (
              <div className="flex flex-col items-center justify-center py-12">
                <FireIcon className="w-16 h-16 text-gray-300 dark:text-gray-600 mb-4" />
                <h3 className="text-lg font-medium text-gray-900 dark:text-gray-100 mb-2">
                  No results yet
                </h3>
                <p className="text-gray-500 dark:text-gray-400 text-center">
                  Click "Generate Heat Map" to see event traffic analysis for "
                  {selectedState}"
                </p>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

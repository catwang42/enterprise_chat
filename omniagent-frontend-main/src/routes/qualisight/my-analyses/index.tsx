import { useState, useEffect, useCallback, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  MagnifyingGlassIcon,
  TrashIcon,
  ArrowDownTrayIcon,
  ClockIcon,
  ExclamationCircleIcon,
  StarIcon,
  GlobeAltIcon,
  LockClosedIcon,
  UserIcon,
  ChevronDownIcon,
  XMarkIcon,
} from '@heroicons/react/24/outline';
import { StarIcon as StarSolidIcon } from '@heroicons/react/24/solid';
import { getBaseUrl } from '@helpers/utilsHelper';
import { QUALISIGHT_PATH } from '..';
import { QUALISIGHT_ANALYSIS_PATH } from '../analysis';
import {
  BackendAnalysis,
  getQualiSightApiPath,
  toUiAnalysis,
} from '../api';
import { QualiSightHeader } from '../components/QualiSightHeader';

export const QUALISIGHT_MY_ANALYSES_PATH = `${QUALISIGHT_PATH}/my-analyses`;

interface Analysis {
  analysis_id: string;
  name: string;
  status: string;
  analysis_method: string;
  total_messages: number | null;
  total_clusters: number | null;
  total_topics: number | null;
  processing_time: number | null;
  created_at: string;
  description: string | null;
  tags: string[] | null;
  is_favorite: boolean;
  is_public: boolean;
  owner_user_id: string | null;
  is_owner: boolean;
}

type TabType = 'all' | 'mine' | 'favorites';

interface MultiSelectDropdownProps {
  label: string;
  options: string[];
  selectedValues: string[];
  placeholder: string;
  onChange: (values: string[]) => void;
  className?: string;
}

function MultiSelectDropdown({
  label,
  options,
  selectedValues,
  placeholder,
  onChange,
  className = '',
}: MultiSelectDropdownProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const [filteredOptions, setFilteredOptions] = useState(options);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setFilteredOptions(
      options.filter((option) =>
        option.toLowerCase().includes(searchTerm.toLowerCase()),
      ),
    );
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
    if (filteredOptions.length === 0) return;
    if (
      filteredOptions.every((option) => selectedValues.includes(option))
    ) {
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

  const allFilteredSelected =
    filteredOptions.length > 0 &&
    filteredOptions.every((option) => selectedValues.includes(option));

  return (
    <div className={`relative ${className}`} ref={dropdownRef}>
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
              {allFilteredSelected ? 'Deselect All' : 'Select All'}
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

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
}

function formatDuration(seconds: number | null): string {
  if (!seconds) return 'N/A';
  if (seconds < 60) return `${Math.round(seconds)}s`;
  return `${Math.round(seconds / 60)}m`;
}

export default function QualiSightMyAnalysesPage() {
  const navigate = useNavigate();
  const [analyses, setAnalyses] = useState<Analysis[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<TabType>('all');
  const [methodFilters, setMethodFilters] = useState<string[]>([]);
  const [ownerFilters, setOwnerFilters] = useState<string[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [exportingId, setExportingId] = useState<string | null>(null);
  const [favoriteUpdatingId, setFavoriteUpdatingId] = useState<string | null>(
    null,
  );
  const [visibilityUpdatingId, setVisibilityUpdatingId] = useState<
    string | null
  >(null);

  const baseUrl = getBaseUrl();
  const qualisightPath = getQualiSightApiPath(baseUrl);

  const toUiAnalysisItem = (analysis: BackendAnalysis): Analysis => {
    const base = toUiAnalysis(analysis);
    return {
      ...base,
      tags: base.tags ?? null,
      is_favorite: base.is_favorite,
      is_public: base.is_public,
      owner_user_id: base.owner_user_id,
      is_owner: base.is_owner,
    };
  };

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({ limit: '100' });
      const analysesRes = await fetch(
        `${qualisightPath}/analyses/explore?${params.toString()}`,
        { credentials: 'include' },
      );
      if (!analysesRes.ok) throw new Error('Failed to load analyses');
      const data: BackendAnalysis[] = await analysesRes.json();
      setAnalyses(data.map(toUiAnalysisItem));
    } catch {
      setError('Could not load analyses. Please check analytics-portal backend.');
    } finally {
      setLoading(false);
    }
  }, [qualisightPath]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleDelete = async (analysisId: string) => {
    if (
      !window.confirm(
        'Are you sure you want to delete this analysis? This cannot be undone.',
      )
    )
      return;
    setDeletingId(analysisId);
    try {
      const res = await fetch(
        `${qualisightPath}/analyses/${analysisId}`,
        { method: 'DELETE', credentials: 'include' },
      );
      if (!res.ok) throw new Error('Delete failed');
      setAnalyses((prev) => prev.filter((a) => a.analysis_id !== analysisId));
    } catch {
      alert('Failed to delete analysis. Please try again.');
    } finally {
      setDeletingId(null);
    }
  };

  const handleExport = async (analysisId: string) => {
    setExportingId(analysisId);
    try {
      const res = await fetch(`${qualisightPath}/analyses/${analysisId}/export`, {
        credentials: 'include',
      });
      if (!res.ok) throw new Error('Export failed');
      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `analysis_${analysisId}.csv`;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch {
      alert('Failed to export analysis. Please try again.');
    } finally {
      setExportingId(null);
    }
  };

  const handleView = (analysisId: string) => {
    navigate(`${QUALISIGHT_PATH}/results/${analysisId}`);
  };

  const handleToggleFavorite = async (analysis: Analysis) => {
    const nextFavorite = !analysis.is_favorite;
    setFavoriteUpdatingId(analysis.analysis_id);

    // Optimistic update for snappy interaction like home page.
    setAnalyses((prev) =>
      prev.map((item) =>
        item.analysis_id === analysis.analysis_id
          ? {
              ...item,
              is_favorite: nextFavorite,
            }
          : item,
      ),
    );

    try {
      const res = await fetch(
        `${qualisightPath}/analyses/${analysis.analysis_id}/favorite`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'include',
          body: JSON.stringify({
            is_favorite: nextFavorite,
          }),
        },
      );

      if (!res.ok) {
        throw new Error('Failed to update favorite');
      }
    } catch {
      // Revert optimistic update on failure.
      setAnalyses((prev) =>
        prev.map((item) =>
          item.analysis_id === analysis.analysis_id
            ? {
                ...item,
                is_favorite: analysis.is_favorite,
              }
            : item,
        ),
      );
      alert('Failed to update favorite. Please try again.');
    } finally {
      setFavoriteUpdatingId(null);
    }
  };

  const handleToggleVisibility = async (analysis: Analysis) => {
    if (!analysis.is_owner) return;
    const nextVisibility = !analysis.is_public;
    setVisibilityUpdatingId(analysis.analysis_id);

    setAnalyses((prev) =>
      prev.map((item) =>
        item.analysis_id === analysis.analysis_id
          ? { ...item, is_public: nextVisibility }
          : item,
      ),
    );

    try {
      const res = await fetch(
        `${qualisightPath}/analyses/${analysis.analysis_id}/save`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'include',
          body: JSON.stringify({
            name: analysis.name,
            description: analysis.description,
            tags: analysis.tags,
            is_favorite: analysis.is_favorite,
            is_public: nextVisibility,
          }),
        },
      );
      if (!res.ok) throw new Error('Failed to update visibility');
    } catch {
      setAnalyses((prev) =>
        prev.map((item) =>
          item.analysis_id === analysis.analysis_id
            ? { ...item, is_public: analysis.is_public }
            : item,
        ),
      );
      alert('Failed to update visibility. Please try again.');
    } finally {
      setVisibilityUpdatingId(null);
    }
  };

  const filtered = analyses
    .filter((a) => {
      if (activeTab === 'mine') return a.is_owner;
      if (activeTab === 'favorites') return a.is_favorite;
      return true;
    })
    .filter(
      (a) =>
        methodFilters.length === 0 || methodFilters.includes(a.analysis_method),
    )
    .filter(
      (a) =>
        ownerFilters.length === 0 ||
        ownerFilters.includes(a.owner_user_id ?? ''),
    )
    .filter((a) => {
      if (!searchQuery) return true;
      const q = searchQuery.toLowerCase();
      return (
        a.name.toLowerCase().includes(q) ||
        (a.description?.toLowerCase().includes(q) ?? false)
      );
    });

  const ownerOptions = Array.from(
    new Set(
      analyses
        .map((a) => a.owner_user_id)
        .filter((owner): owner is string => Boolean(owner && owner.trim())),
    ),
  ).sort((a, b) => a.localeCompare(b));

  const counts = {
    all: analyses.length,
    mine: analyses.filter((a) => a.is_owner).length,
    favorites: analyses.filter((a) => a.is_favorite).length,
  };

  return (
    <div
      className="flex flex-1 text-slate-900 dark:text-white relative overflow-y-auto"
      style={{
        minHeight: 'calc(100vh - 4rem - var(--message-banner-height, 0px))',
      }}
    >
      <div className="w-full px-6 py-8 relative z-10">
        {/* Header */}
        <div className="mb-6">
          <QualiSightHeader />
          <h1 className="text-lg font-semibold text-gray-900 dark:text-white">
            Explore Analyses
          </h1>
          <p className="text-sm text-gray-500 dark:text-gray-400">
            Browse all public analyses, your own analyses, and your favorites.
          </p>
        </div>

        {/* Tabs */}
        <div className="flex gap-1 mb-4 border-b border-gray-200 dark:border-gray-700">
          {(['all', 'mine', 'favorites'] as TabType[]).map((tab) => (
            <button
              key={tab}
              type="button"
              onClick={() => setActiveTab(tab)}
              className={`px-4 py-2 text-xs font-medium transition-colors border-b-2 -mb-px capitalize flex items-center gap-1.5 ${
                activeTab === tab
                  ? 'border-[#00B14F] text-[#00B14F]'
                  : 'border-transparent text-slate-500 dark:text-slate-400 hover:text-slate-700 dark:hover:text-slate-300'
              }`}
            >
              {tab === 'favorites' && (
                <StarSolidIcon className="w-3.5 h-3.5 text-amber-400" />
              )}
              {tab.charAt(0).toUpperCase() + tab.slice(1)}
              <span
                className={`px-1.5 py-0.5 text-[10px] rounded-full ${
                  activeTab === tab
                    ? 'bg-emerald-100 text-[#00B14F] dark:bg-emerald-900/40'
                    : 'bg-gray-100 text-gray-500 dark:bg-gray-700 dark:text-gray-400'
                }`}
              >
                {counts[tab]}
              </span>
            </button>
          ))}
        </div>

        {/* Filters */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-200 dark:border-gray-700 p-6 mb-4 flex flex-wrap gap-3 items-end">
          <MultiSelectDropdown
            label="Method"
            options={['CLUSTERING', 'THEMATIC']}
            selectedValues={methodFilters}
            placeholder="All methods"
            onChange={setMethodFilters}
            className="min-w-[240px]"
          />
          <MultiSelectDropdown
            label="Owner"
            options={ownerOptions}
            selectedValues={ownerFilters}
            placeholder="All owners"
            onChange={setOwnerFilters}
            className="min-w-[320px]"
          />
          <div className="flex flex-col gap-1 flex-1 min-w-[360px]">
            <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
              Search
            </label>
            <div className="relative">
              <MagnifyingGlassIcon className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-400" />
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search by name or description..."
                className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 pl-10 pr-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-green-500"
              />
            </div>
          </div>
        </div>

        {/* Content */}
        {loading ? (
          <div className="flex flex-col items-center justify-center py-20">
            <div className="w-10 h-10 border-4 border-gray-200 border-t-[#00B14F] rounded-full animate-spin mb-4" />
            <p className="text-slate-500 dark:text-slate-400 text-sm">
              Loading analyses...
            </p>
          </div>
        ) : error ? (
          <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-xl p-6 text-center">
            <ExclamationCircleIcon className="w-8 h-8 text-red-400 mx-auto mb-3" />
            <p className="text-red-700 dark:text-red-300 text-sm">{error}</p>
            <button
              type="button"
              onClick={loadData}
              className="mt-3 px-4 py-2 bg-red-600 text-white text-sm rounded-lg hover:bg-red-700 transition-colors"
            >
              Retry
            </button>
          </div>
        ) : filtered.length === 0 ? (
          <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700 p-12 text-center shadow-sm">
            <div className="text-5xl mb-4">📭</div>
            <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-2">
              No analyses found
            </h3>
            <p className="text-gray-500 dark:text-gray-400 mb-6 text-sm">
              {analyses.length === 0
                ? 'Start by creating your first qualitative feedback analysis.'
                : 'Try adjusting your filters or search query.'}
            </p>
            {analyses.length === 0 && (
              <button
                type="button"
                onClick={() => navigate(QUALISIGHT_ANALYSIS_PATH)}
                className="px-5 py-2.5 bg-[#00B14F] text-white text-sm font-medium rounded-lg hover:bg-[#00a046] transition-colors"
              >
                Create New Analysis
              </button>
            )}
          </div>
        ) : (
          <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700 shadow-sm overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[980px]">
                <thead>
                  <tr className="bg-gray-50 dark:bg-gray-700/50 border-b border-gray-200 dark:border-gray-700">
                    <th className="px-6 py-3 text-left text-xs font-medium text-gray-700 dark:text-gray-300 uppercase tracking-wider">
                      Analysis
                    </th>
                    <th className="px-6 py-3 text-left text-xs font-medium text-gray-700 dark:text-gray-300 uppercase tracking-wider">
                      Description
                    </th>
                    <th className="px-6 py-3 text-left text-xs font-medium text-gray-700 dark:text-gray-300 uppercase tracking-wider">
                      Owner
                    </th>
                    <th className="px-6 py-3 text-left text-xs font-medium text-gray-700 dark:text-gray-300 uppercase tracking-wider">
                      Method
                    </th>
                    <th className="px-6 py-3 text-left text-xs font-medium text-gray-700 dark:text-gray-300 uppercase tracking-wider">
                      Created
                    </th>
                    <th className="px-6 py-3 text-left text-xs font-medium text-gray-700 dark:text-gray-300 uppercase tracking-wider">
                      Visibility
                    </th>
                    <th className="px-6 py-3 text-left text-xs font-medium text-gray-700 dark:text-gray-300 uppercase tracking-wider">
                      Actions
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-200 dark:divide-gray-700">
                  {filtered.map((analysis) => {
                    const groups =
                      analysis.analysis_method === 'THEMATIC'
                        ? analysis.total_topics
                        : analysis.total_clusters;

                    return (
                      <tr
                        key={analysis.analysis_id}
                        className="hover:bg-gray-50 dark:hover:bg-gray-700/30 transition-colors"
                      >
                        <td className="px-6 py-4 align-top">
                          <div className="flex items-start gap-2">
                            <div className="min-w-0">
                              <div className="flex items-center gap-1.5">
                                <button
                                  type="button"
                                  onClick={() => handleToggleFavorite(analysis)}
                                  disabled={
                                    favoriteUpdatingId === analysis.analysis_id
                                  }
                                  className={`flex-shrink-0 transition-colors disabled:opacity-50 ${
                                    analysis.is_favorite
                                      ? 'text-amber-400 hover:text-amber-500'
                                      : 'text-gray-300 dark:text-gray-500 hover:text-amber-400'
                                  }`}
                                  aria-label={
                                    analysis.is_favorite
                                      ? 'Remove from favorites'
                                      : 'Add to favorites'
                                  }
                                >
                                  {analysis.is_favorite ? (
                                    <StarSolidIcon className="w-4 h-4" />
                                  ) : (
                                    <StarIcon className="w-4 h-4" />
                                  )}
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleView(analysis.analysis_id)}
                                  className="text-sm font-semibold text-gray-900 dark:text-white truncate max-w-[260px] text-left hover:text-[#00B14F] transition-colors"
                                  title={analysis.name}
                                >
                                  {analysis.name}
                                </button>
                              </div>
                            </div>
                          </div>
                        </td>
                        <td className="px-6 py-4 align-top">
                          <p className="text-sm text-gray-700 dark:text-gray-300 truncate max-w-[320px]" title={analysis.description ?? ''}>
                            {analysis.description || '-'}
                          </p>
                        </td>
                        <td className="px-6 py-4 text-sm text-gray-900 dark:text-gray-100 align-top">
                          <span className="inline-flex items-center gap-1">
                            <UserIcon className="w-3.5 h-3.5 text-gray-400" />
                            {analysis.owner_user_id ?? 'Unknown'}
                          </span>
                        </td>
                        <td className="px-6 py-4 text-sm text-gray-900 dark:text-gray-100 align-top">
                          {analysis.analysis_method === 'THEMATIC'
                            ? 'Thematic'
                            : 'Clustering'}
                        </td>
                        <td className="px-6 py-4 text-sm text-gray-900 dark:text-gray-100 align-top">
                          <span className="inline-flex items-center gap-1">
                            <ClockIcon className="w-3.5 h-3.5 text-gray-400" />
                            {formatDate(analysis.created_at)}
                          </span>
                        </td>
                        <td className="px-6 py-4 align-top">
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs bg-emerald-50 text-emerald-700 dark:bg-emerald-900/20 dark:text-emerald-300">
                            {analysis.is_public ? (
                              <GlobeAltIcon className="w-3.5 h-3.5 text-emerald-600" />
                            ) : (
                              <LockClosedIcon className="w-3.5 h-3.5 text-gray-500" />
                            )}
                            {analysis.is_public ? 'Public' : 'Private'}
                          </span>
                        </td>
                        <td className="px-6 py-4 align-top">
                          <div className="flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => handleExport(analysis.analysis_id)}
                              disabled={exportingId === analysis.analysis_id}
                              className="inline-flex items-center gap-1 px-2 py-1 text-xs font-medium text-slate-700 dark:text-gray-300 border border-gray-200 dark:border-gray-600 rounded-md hover:border-[#00B14F] hover:text-[#00B14F] transition-colors disabled:opacity-50"
                            >
                              <ArrowDownTrayIcon className="w-3.5 h-3.5" />
                              {exportingId === analysis.analysis_id
                                ? '...'
                                : 'Export'}
                            </button>
                            {analysis.is_owner && (
                              <>
                                <button
                                  type="button"
                                  onClick={() => handleToggleVisibility(analysis)}
                                  disabled={
                                    visibilityUpdatingId === analysis.analysis_id
                                  }
                                  className="inline-flex items-center gap-1 px-2 py-1 text-xs font-medium text-slate-700 dark:text-gray-300 border border-gray-200 dark:border-gray-600 rounded-md hover:border-[#00B14F] hover:text-[#00B14F] transition-colors disabled:opacity-50"
                                >
                                  {analysis.is_public ? (
                                    <GlobeAltIcon className="w-3.5 h-3.5" />
                                  ) : (
                                    <LockClosedIcon className="w-3.5 h-3.5" />
                                  )}
                                  {visibilityUpdatingId === analysis.analysis_id
                                    ? '...'
                                    : analysis.is_public
                                      ? 'Private'
                                      : 'Public'}
                                </button>
                                <button
                                  type="button"
                                  onClick={() =>
                                    handleDelete(analysis.analysis_id)
                                  }
                                  disabled={deletingId === analysis.analysis_id}
                                  className="inline-flex items-center gap-1 px-2 py-1 text-xs font-medium text-slate-700 dark:text-gray-300 border border-gray-200 dark:border-gray-600 rounded-md hover:border-red-400 hover:text-red-500 transition-colors disabled:opacity-50"
                                >
                                  <TrashIcon className="w-3.5 h-3.5" />
                                  {deletingId === analysis.analysis_id
                                    ? '...'
                                    : 'Delete'}
                                </button>
                              </>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

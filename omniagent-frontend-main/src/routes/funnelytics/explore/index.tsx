import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { isProdEnv, isStagingEnv, isDevEnv } from '@helpers/envHelper';
import {
  PRD_HOSTNAME,
  STG_HOSTNAME,
  DEV_HOSTNAME,
} from '@constants/appConfigs';
import {
  FunnelIcon,
  UserIcon,
  ClockIcon,
  EyeIcon,
  DocumentDuplicateIcon,
  ExclamationCircleIcon,
  MagnifyingGlassIcon,
  TrashIcon,
  PencilIcon,
  CheckCircleIcon,
} from '@heroicons/react/24/outline';
import { getUserInfo } from '@utils/auth';
import { FUNNELYTICS_PATH } from '..';
import {
  funnelyticsGet,
  funnelyticsPost,
  funnelyticsDelete,
  funnelytticsPatch,
} from '../utils/apiHelpers';
import { buildCloneAnalysisState } from '../utils/cloneHelpers';

interface PublishedFunnel {
  share_token: string;
  share_url: string;
  analysis_id: number;
  query_name: string;
  description?: string | null; // FUN-58
  published_by: string;
  published_at: string;
  access_count: number;
  last_accessed_at: string | null;
  date_range: {
    start_date: string;
    end_date: string;
  } | null;
  funnel_steps_count: number;
  // FUN-78 Certification fields
  is_certified?: boolean;
  certified_at?: string | null;
  pm_pic?: string | null;
  design_pic?: string | null;
  pa_pic?: string | null;
}

/**
 * Get the share URL for a funnel
 * Uses share_url from backend if available (already correct for platform/environment)
 * Falls back to constructing a URL only if share_url is missing
 */
const getShareUrl = (funnel: PublishedFunnel): string => {
  // Use share_url from backend if it exists and is not empty
  // This is already correct for the platform (analytics-portal vs omniagent-web) and environment
  if (funnel.share_url && funnel.share_url.trim().length > 0) {
    return funnel.share_url;
  }

  // Fallback: construct URL if share_url is missing (edge case)
  // Construct environment-aware absolute URL for omniagent-web (no /dashboard prefix)
  let baseUrl: string;
  if (typeof window !== 'undefined' && window.location) {
    const { hostname } = window.location;
    // For localhost, use current origin (local development)
    if (hostname === 'localhost' || hostname === '127.0.0.1') {
      baseUrl = window.location.origin;
    } else if (isProdEnv()) {
      baseUrl = `https://${PRD_HOSTNAME}`;
    } else if (isStagingEnv()) {
      baseUrl = `https://${STG_HOSTNAME}`;
    } else if (isDevEnv()) {
      // Dev environment: https://omniagent-web.example.dev
      baseUrl = `https://${DEV_HOSTNAME}`;
    } else {
      // Fallback to current origin
      baseUrl = window.location.origin;
    }
  } else {
    // Server-side fallback (shouldn't happen in browser)
    baseUrl = isProdEnv()
      ? `https://${PRD_HOSTNAME}`
      : isStagingEnv()
        ? `https://${STG_HOSTNAME}`
        : `https://${DEV_HOSTNAME}`;
  }

  // Brick-web URLs don't have /dashboard prefix
  // Format: https://omniagent-web.example.dev/funnelytics/shared/{token}
  return `${baseUrl}${FUNNELYTICS_PATH}/shared/${funnel.share_token}`;
};

export default function ExplorePage() {
  const navigate = useNavigate();
  const [publishedFunnels, setPublishedFunnels] = useState<PublishedFunnel[]>(
    [],
  );
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [searchTerm, setSearchTerm] = useState('');
  const [currentUsername, setCurrentUsername] = useState<string>('');
  const [deletingToken, setDeletingToken] = useState<string | null>(null);
  const [editingFunnelId, setEditingFunnelId] = useState<number | null>(null);
  const [editingFunnelName, setEditingFunnelName] = useState('');
  const [editingDescriptionId, setEditingDescriptionId] = useState<
    number | null
  >(null);
  const [editingDescriptionText, setEditingDescriptionText] = useState('');

  // Table state
  const [sortField, setSortField] =
    useState<keyof PublishedFunnel>('access_count');
  const [sortDirection, setSortDirection] = useState<'asc' | 'desc'>('desc');
  const [currentPage, setCurrentPage] = useState(1);
  const [itemsPerPage, setItemsPerPage] = useState(10);

  useEffect(() => {
    // Get current user info
    getUserInfo()
      .then((userInfo) => {
        if (userInfo.authenticated) {
          setCurrentUsername(userInfo.username || '');
        }
      })
      .catch((error) => {
        console.error('Error loading user info:', error);
      });

    fetchPublishedFunnels();
  }, []);

  const fetchPublishedFunnels = async () => {
    try {
      setIsLoading(true);
      setError(null);

      const response = await funnelyticsGet(
        '/api/funnelytics/published-funnels',
      );

      if (!response.ok) {
        const errorText = await response.text();
        throw new Error(
          `Failed to fetch published funnels (${response.status}): ${errorText.slice(0, 200)}`,
        );
      }

      const contentType = response.headers.get('content-type');
      if (!contentType || !contentType.includes('application/json')) {
        const responseText = await response.text();
        throw new Error(
          `Unexpected response type: ${contentType ?? 'unknown'} - ${responseText.slice(0, 200)}`,
        );
      }

      const data = await response.json();

      if (data.success) {
        setPublishedFunnels(data.published_funnels || []);
      } else {
        throw new Error('Failed to load published funnels');
      }
    } catch (err) {
      console.error('Error fetching published funnels:', err);
      setError(err instanceof Error ? err.message : 'Unknown error occurred');
    } finally {
      setIsLoading(false);
    }
  };

  const deleteFunnel = async (shareToken: string) => {
    if (
      !window.confirm(
        'Are you sure you want to delete this published funnel? Users will no longer be able to view your funnel but it remains in your query history.',
      )
    ) {
      return;
    }

    try {
      setDeletingToken(shareToken);

      const response = await funnelyticsDelete(
        `/api/funnelytics/shared/${shareToken}`,
      );

      if (!response.ok) {
        const errorData = await response
          .json()
          .catch(async () => ({
            detail: (await response.text()).slice(0, 200),
          }));
        throw new Error(errorData.detail || 'Failed to delete funnel');
      }

      // Remove the funnel from the list
      setPublishedFunnels((prevFunnels) =>
        prevFunnels.filter((f) => f.share_token !== shareToken),
      );

      // Show success message
      alert('Funnel deleted successfully!');
    } catch (err) {
      console.error('Error deleting funnel:', err);
      alert(
        `Failed to delete funnel: ${err instanceof Error ? err.message : 'Unknown error'}`,
      );
    } finally {
      setDeletingToken(null);
    }
  };

  const startEditingFunnelName = (analysisId: number, currentName: string) => {
    setEditingFunnelId(analysisId);
    setEditingFunnelName(currentName);
  };

  const cancelEditingFunnelName = () => {
    setEditingFunnelId(null);
    setEditingFunnelName('');
  };

  const saveFunnelName = async (analysisId: number, newName: string) => {
    if (!newName.trim()) {
      alert('Funnel name cannot be empty');
      return;
    }

    try {
      const response = await funnelyticsPost(
        '/api/funnelytics/update-query-name',
        {
          analysis_id: analysisId.toString(),
          query_name: newName.trim(),
        },
      );

      if (!response.ok) {
        throw new Error('Failed to update funnel name');
      }

      // Update local state
      setPublishedFunnels((prev) =>
        prev.map((f) =>
          f.analysis_id === analysisId
            ? { ...f, query_name: newName.trim() }
            : f,
        ),
      );

      setEditingFunnelId(null);
      setEditingFunnelName('');
    } catch (err) {
      console.error('Error updating funnel name:', err);
      alert(
        `Failed to update funnel name: ${err instanceof Error ? err.message : 'Unknown error'}`,
      );
    }
  };

  const startEditingDescription = (
    analysisId: number,
    currentDescription: string | null,
  ) => {
    setEditingDescriptionId(analysisId);
    setEditingDescriptionText(currentDescription || '');
  };

  const cancelEditingDescription = () => {
    setEditingDescriptionId(null);
    setEditingDescriptionText('');
  };

  const saveDescription = async (
    analysisId: number,
    newDescription: string,
  ) => {
    try {
      const response = await funnelyticsPost(
        '/api/funnelytics/update-description',
        {
          analysis_id: analysisId.toString(),
          description: newDescription.trim(),
        },
      );

      if (!response.ok) {
        throw new Error('Failed to update description');
      }

      // Update local state
      setPublishedFunnels((prev) =>
        prev.map((f) =>
          f.analysis_id === analysisId
            ? { ...f, description: newDescription.trim() || null }
            : f,
        ),
      );

      setEditingDescriptionId(null);
      setEditingDescriptionText('');
    } catch (err) {
      console.error('Error updating description:', err);
      alert(
        `Failed to update description: ${err instanceof Error ? err.message : 'Unknown error'}`,
      );
    }
  };

  const editPublishedFunnel = async (funnel: PublishedFunnel) => {
    try {
      const response = await funnelyticsGet(
        `/api/funnelytics/shared/${funnel.share_token}`,
      );

      if (!response.ok) {
        const errorText = await response.text();
        throw new Error(
          `Failed to load funnel details (${response.status}): ${errorText.slice(0, 200)}`,
        );
      }

      const contentType = response.headers.get('content-type');
      if (!contentType || !contentType.includes('application/json')) {
        const responseText = await response.text();
        throw new Error(
          `Unexpected response type: ${contentType ?? 'unknown'} - ${responseText.slice(0, 200)}`,
        );
      }

      const data = await response.json();

      if (!data.success || !data.analysis) {
        throw new Error('Invalid funnel data');
      }

      const { analysis } = data;
      const analysisState = buildCloneAnalysisState(analysis);

      localStorage.setItem(
        'loadAnalysisParams',
        JSON.stringify(analysisState.queryParams),
      );
      localStorage.setItem('loadAnalysisName', analysisState.queryName);
      localStorage.setItem('loadAnalysisState', JSON.stringify(analysisState));
      // Store the analysis ID so the build page knows to update in-place
      localStorage.setItem(
        'editPublishedAnalysisId',
        funnel.analysis_id.toString(),
      );

      navigate(`${FUNNELYTICS_PATH}/build?load=shared&mode=edit-published`);
    } catch (err) {
      console.error('Error loading funnel for edit:', err);
      alert(
        `Failed to load funnel for editing: ${err instanceof Error ? err.message : 'Unknown error'}`,
      );
    }
  };

  const cloneFunnel = async (funnel: PublishedFunnel) => {
    try {
      // Fetch the full analysis data
      const response = await funnelyticsGet(
        `/api/funnelytics/shared/${funnel.share_token}`,
      );

      if (!response.ok) {
        const errorText = await response.text();
        throw new Error(
          `Failed to load funnel details (${response.status}): ${errorText.slice(0, 200)}`,
        );
      }

      const contentType = response.headers.get('content-type');
      if (!contentType || !contentType.includes('application/json')) {
        const responseText = await response.text();
        throw new Error(
          `Unexpected response type: ${contentType ?? 'unknown'} - ${responseText.slice(0, 200)}`,
        );
      }

      const data = await response.json();

      if (!data.success || !data.analysis) {
        throw new Error('Invalid funnel data');
      }

      const { analysis } = data;

      // Use shared buildCloneAnalysisState helper (aligned with shared/index.tsx)
      const analysisState = buildCloneAnalysisState(analysis);

      // Debug logging for date extraction
      console.log('🔍 Clone analysis - date extraction:', {
        date_range: analysis.date_range,
        filters: analysis.filters,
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
      });

      // Navigate to build page with load parameter
      navigate(`${FUNNELYTICS_PATH}/build?load=shared&mode=edit`);
    } catch (err) {
      console.error('Error cloning funnel:', err);
      alert(
        `Failed to clone funnel: ${err instanceof Error ? err.message : 'Unknown error'}`,
      );
    }
  };

  const formatDate = (dateString: string) => {
    try {
      return new Date(dateString).toLocaleDateString('en-US', {
        year: 'numeric',
        month: 'short',
        day: 'numeric',
      });
    } catch {
      return dateString;
    }
  };

  // Reset to page 1 when search term changes
  useEffect(() => {
    setCurrentPage(1);
  }, [searchTerm]);

  const handleSort = (field: keyof PublishedFunnel) => {
    if (sortField === field) {
      // Toggle direction if clicking same field
      setSortDirection(sortDirection === 'asc' ? 'desc' : 'asc');
    } else {
      // Set new field and default to descending
      setSortField(field);
      setSortDirection('desc');
    }
    setCurrentPage(1); // Reset to first page when sorting changes
  };

  const filteredFunnels = publishedFunnels.filter(
    (funnel) =>
      funnel.query_name.toLowerCase().includes(searchTerm.toLowerCase()) ||
      funnel.published_by.toLowerCase().includes(searchTerm.toLowerCase()) ||
      (funnel.description &&
        funnel.description.toLowerCase().includes(searchTerm.toLowerCase())),
  );

  // Sort filtered funnels
  const sortedFunnels = [...filteredFunnels].sort((a, b) => {
    let aValue = a[sortField];
    let bValue = b[sortField];

    // Handle null/undefined values
    if (aValue === null || aValue === undefined) aValue = '';
    if (bValue === null || bValue === undefined) bValue = '';

    // Handle date strings
    if (sortField === 'published_at' || sortField === 'last_accessed_at') {
      aValue = new Date(aValue as string).getTime();
      bValue = new Date(bValue as string).getTime();
    }

    // Handle booleans
    if (sortField === 'is_certified') {
      aValue = aValue ? 1 : 0;
      bValue = bValue ? 1 : 0;
    }

    if (aValue < bValue) return sortDirection === 'asc' ? -1 : 1;
    if (aValue > bValue) return sortDirection === 'asc' ? 1 : -1;
    return 0;
  });

  // Pagination calculations
  const totalPages = Math.ceil(sortedFunnels.length / itemsPerPage);
  const startIndex = (currentPage - 1) * itemsPerPage;
  const endIndex = startIndex + itemsPerPage;
  const paginatedFunnels = sortedFunnels.slice(startIndex, endIndex);

  const handlePageChange = (page: number) => {
    setCurrentPage(page);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleItemsPerPageChange = (newSize: number) => {
    setItemsPerPage(newSize);
    setCurrentPage(1); // Reset to first page when changing page size
  };

  // Generate page numbers to display
  const getPageNumbers = () => {
    const pages: (number | string)[] = [];
    const maxPagesToShow = 5;

    if (totalPages <= maxPagesToShow + 2) {
      // Show all pages if total is small
      for (let i = 1; i <= totalPages; i += 1) {
        pages.push(i);
      }
    } else {
      // Always show first page
      pages.push(1);

      if (currentPage <= 3) {
        // Near the beginning
        for (let i = 2; i <= maxPagesToShow; i += 1) {
          pages.push(i);
        }
        pages.push('...');
        pages.push(totalPages);
      } else if (currentPage >= totalPages - 2) {
        // Near the end
        pages.push('...');
        for (
          let i = totalPages - (maxPagesToShow - 1);
          i <= totalPages;
          i += 1
        ) {
          pages.push(i);
        }
      } else {
        // In the middle
        pages.push('...');
        for (let i = currentPage - 1; i <= currentPage + 1; i += 1) {
          pages.push(i);
        }
        pages.push('...');
        pages.push(totalPages);
      }
    }

    return pages;
  };

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 p-8">
      <div>
        {/* Header */}
        <div className="mb-6">
          <h1 className="text-3xl font-bold text-gray-900 dark:text-gray-100 mb-2">
            Explore Published Funnels
          </h1>
          <p className="text-gray-600 dark:text-gray-400">
            Discover and clone funnels published by the community
          </p>
        </div>

        {/* Search Bar - always rendered so the site tour can target it */}
        <div className="mb-6">
          <div className="relative">
            <MagnifyingGlassIcon className="absolute left-3 top-1/2 transform -translate-y-1/2 w-5 h-5 text-gray-400" />
            <input
              id="tour-explore-search"
              type="text"
              placeholder="Search by funnel name, author, or description..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="w-full pl-10 pr-4 py-3 border border-gray-300 dark:border-gray-600 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100"
            />
          </div>
        </div>

        {/* Loading State */}
        {isLoading && (
          <div className="flex items-center justify-center py-12">
            <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600"></div>
          </div>
        )}

        {/* Error State */}
        {!isLoading && error && (
          <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg p-4">
            <div className="flex items-center">
              <ExclamationCircleIcon className="w-6 h-6 text-red-600 dark:text-red-400 mr-3" />
              <div>
                <h3 className="text-sm font-medium text-red-800 dark:text-red-200">
                  Error Loading Funnels
                </h3>
                <p className="text-sm text-red-700 dark:text-red-300 mt-1">
                  {error}
                </p>
              </div>
            </div>
            <button
              onClick={fetchPublishedFunnels}
              className="mt-4 px-4 py-2 bg-red-600 hover:bg-red-700 text-white text-sm rounded-md transition-colors"
            >
              Try Again
            </button>
          </div>
        )}

        {/* Stats - only when loaded */}
        {!isLoading && !error && (
          <>
        {/* Stats */}
        <div className="mb-6 text-sm text-gray-600 dark:text-gray-400">
          Showing {startIndex + 1}-{Math.min(endIndex, sortedFunnels.length)} of{' '}
          {sortedFunnels.length} funnels
          {sortedFunnels.length !== publishedFunnels.length &&
            ` (filtered from ${publishedFunnels.length} total)`}
        </div>

        {/* Funnel Table */}
        {sortedFunnels.length === 0 ? (
          <div className="bg-white dark:bg-gray-800 rounded-lg border border-gray-200 dark:border-gray-700 p-12 text-center">
            <FunnelIcon className="w-16 h-16 text-gray-400 mx-auto mb-4" />
            <h3 className="text-lg font-medium text-gray-900 dark:text-gray-100 mb-2">
              {searchTerm ? 'No funnels found' : 'No published funnels yet'}
            </h3>
            <p className="text-gray-600 dark:text-gray-400">
              {searchTerm
                ? 'Try adjusting your search terms'
                : 'Be the first to publish a funnel for others to discover!'}
            </p>
          </div>
        ) : (
          <div id="tour-explore-table" className="bg-white dark:bg-gray-800 rounded-lg border border-gray-200 dark:border-gray-700 shadow-sm overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr className="bg-gray-50 dark:bg-gray-700 border-b border-gray-200 dark:border-gray-600">
                    <th
                      className="px-6 py-3 text-left text-xs font-medium text-gray-700 dark:text-gray-300 uppercase tracking-wider cursor-pointer hover:bg-gray-100 dark:hover:bg-gray-600 transition-colors"
                      onClick={() => handleSort('query_name')}
                    >
                      <div className="flex items-center gap-2">
                        Funnel Name
                        {sortField === 'query_name' && (
                          <span className="text-blue-600 dark:text-blue-400">
                            {sortDirection === 'asc' ? '↑' : '↓'}
                          </span>
                        )}
                      </div>
                    </th>
                    <th
                      className="px-6 py-3 text-left text-xs font-medium text-gray-700 dark:text-gray-300 uppercase tracking-wider cursor-pointer hover:bg-gray-100 dark:hover:bg-gray-600 transition-colors"
                      onClick={() => handleSort('published_by')}
                    >
                      <div className="flex items-center gap-2">
                        Owner
                        {sortField === 'published_by' && (
                          <span className="text-blue-600 dark:text-blue-400">
                            {sortDirection === 'asc' ? '↑' : '↓'}
                          </span>
                        )}
                      </div>
                    </th>
                    <th
                      className="px-6 py-3 text-left text-xs font-medium text-gray-700 dark:text-gray-300 uppercase tracking-wider cursor-pointer hover:bg-gray-100 dark:hover:bg-gray-600 transition-colors"
                      onClick={() => handleSort('access_count')}
                    >
                      <div className="flex items-center gap-2">
                        Views
                        {sortField === 'access_count' && (
                          <span className="text-blue-600 dark:text-blue-400">
                            {sortDirection === 'asc' ? '↑' : '↓'}
                          </span>
                        )}
                      </div>
                    </th>
                    <th className="px-6 py-3 text-left text-xs font-medium text-gray-700 dark:text-gray-300 uppercase tracking-wider">
                      Steps
                    </th>
                    <th className="px-6 py-3 text-left text-xs font-medium text-gray-700 dark:text-gray-300 uppercase tracking-wider">
                      Date Range
                    </th>
                    <th
                      className="px-6 py-3 text-left text-xs font-medium text-gray-700 dark:text-gray-300 uppercase tracking-wider cursor-pointer hover:bg-gray-100 dark:hover:bg-gray-600 transition-colors"
                      onClick={() => handleSort('published_at')}
                    >
                      <div className="flex items-center gap-2">
                        Published Date
                        {sortField === 'published_at' && (
                          <span className="text-blue-600 dark:text-blue-400">
                            {sortDirection === 'asc' ? '↑' : '↓'}
                          </span>
                        )}
                      </div>
                    </th>
                    <th
                      className="px-6 py-3 text-left text-xs font-medium text-gray-700 dark:text-gray-300 uppercase tracking-wider cursor-pointer hover:bg-gray-100 dark:hover:bg-gray-600 transition-colors"
                      onClick={() => handleSort('is_certified')}
                    >
                      <div className="flex items-center gap-2">
                        Certified
                        {sortField === 'is_certified' && (
                          <span className="text-blue-600 dark:text-blue-400">
                            {sortDirection === 'asc' ? '↑' : '↓'}
                          </span>
                        )}
                      </div>
                    </th>
                    <th className="px-6 py-3 text-left text-xs font-medium text-gray-700 dark:text-gray-300 uppercase tracking-wider">
                      Actions
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-200 dark:divide-gray-700">
                  {paginatedFunnels.map((funnel) => (
                    <tr
                      key={funnel.share_token}
                      className="hover:bg-gray-50 dark:hover:bg-gray-700/50 transition-colors"
                    >
                      {/* Funnel Name Column */}
                      <td className="px-6 py-4">
                        <div className="space-y-1">
                          {/* Funnel Name */}
                          {editingFunnelId === funnel.analysis_id ? (
                            <div className="flex items-center gap-2">
                              <input
                                type="text"
                                value={editingFunnelName}
                                onChange={(e) =>
                                  setEditingFunnelName(e.target.value)
                                }
                                onKeyDown={(e) => {
                                  if (e.key === 'Enter') {
                                    saveFunnelName(
                                      funnel.analysis_id,
                                      editingFunnelName,
                                    );
                                  } else if (e.key === 'Escape') {
                                    cancelEditingFunnelName();
                                  }
                                }}
                                className="flex-1 px-2 py-1 text-sm border border-green-300 rounded focus:outline-none focus:ring-2 focus:ring-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
                                autoFocus
                              />
                              <button
                                onClick={() =>
                                  saveFunnelName(
                                    funnel.analysis_id,
                                    editingFunnelName,
                                  )
                                }
                                className="p-1 bg-green-50 dark:bg-green-900/30 border border-green-300 rounded hover:bg-green-100 dark:hover:bg-green-900/50 transition-colors"
                                title="Save"
                              >
                                <CheckCircleIcon className="w-4 h-4 text-green-700 dark:text-green-400" />
                              </button>
                              <button
                                onClick={cancelEditingFunnelName}
                                className="p-1 bg-gray-50 dark:bg-gray-700 border border-gray-300 rounded hover:bg-gray-100 dark:hover:bg-gray-600 transition-colors text-gray-600 dark:text-gray-400"
                                title="Cancel"
                              >
                                ✕
                              </button>
                            </div>
                          ) : (
                            <div className="flex items-center gap-2">
                              <a
                                href={getShareUrl(funnel)}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="text-blue-600 dark:text-blue-400 hover:underline font-medium"
                              >
                                {funnel.query_name}
                              </a>
                              {funnel.is_certified && (
                                <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-gradient-to-r from-yellow-400 to-yellow-600 text-white shadow-sm">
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
                              {currentUsername &&
                                funnel.published_by === currentUsername && (
                                  <button
                                    onClick={() =>
                                      startEditingFunnelName(
                                        funnel.analysis_id,
                                        funnel.query_name,
                                      )
                                    }
                                    className="p-1 text-gray-400 hover:text-blue-600 dark:hover:text-blue-400 transition-colors"
                                    title="Edit name"
                                  >
                                    <PencilIcon className="w-4 h-4" />
                                  </button>
                                )}
                            </div>
                          )}

                          {/* Description */}
                          {editingDescriptionId === funnel.analysis_id ? (
                            <div className="flex items-center gap-2">
                              <textarea
                                value={editingDescriptionText}
                                onChange={(e) =>
                                  setEditingDescriptionText(e.target.value)
                                }
                                onKeyDown={(e) => {
                                  if (e.key === 'Enter' && !e.shiftKey) {
                                    e.preventDefault();
                                    saveDescription(
                                      funnel.analysis_id,
                                      editingDescriptionText,
                                    );
                                  } else if (e.key === 'Escape') {
                                    cancelEditingDescription();
                                  }
                                }}
                                placeholder="Add a description..."
                                rows={2}
                                className="flex-1 px-2 py-1 text-xs border border-green-300 rounded focus:outline-none focus:ring-2 focus:ring-green-500 bg-white dark:bg-gray-700 text-gray-600 dark:text-gray-400 resize-none"
                                autoFocus
                              />
                              <button
                                onClick={() =>
                                  saveDescription(
                                    funnel.analysis_id,
                                    editingDescriptionText,
                                  )
                                }
                                className="p-1 bg-green-50 dark:bg-green-900/30 border border-green-300 rounded hover:bg-green-100 dark:hover:bg-green-900/50 transition-colors"
                                title="Save"
                              >
                                <CheckCircleIcon className="w-4 h-4 text-green-700 dark:text-green-400" />
                              </button>
                              <button
                                onClick={cancelEditingDescription}
                                className="p-1 bg-gray-50 dark:bg-gray-700 border border-gray-300 rounded hover:bg-gray-100 dark:hover:bg-gray-600 transition-colors text-gray-600 dark:text-gray-400"
                                title="Cancel"
                              >
                                ✕
                              </button>
                            </div>
                          ) : (
                            <div className="flex items-center gap-2">
                              {funnel.description ? (
                                <p
                                  className="text-xs text-gray-500 dark:text-gray-400 line-clamp-2"
                                  title={funnel.description}
                                >
                                  {funnel.description}
                                </p>
                              ) : (
                                currentUsername &&
                                funnel.published_by === currentUsername && (
                                  <p className="text-xs text-gray-400 dark:text-gray-500 italic">
                                    No description
                                  </p>
                                )
                              )}
                              {currentUsername &&
                                funnel.published_by === currentUsername && (
                                  <button
                                    onClick={() =>
                                      startEditingDescription(
                                        funnel.analysis_id,
                                        funnel.description ?? null,
                                      )
                                    }
                                    className="p-1 text-gray-400 hover:text-blue-600 dark:hover:text-blue-400 transition-colors flex-shrink-0"
                                    title="Edit description"
                                  >
                                    <PencilIcon className="w-3 h-3" />
                                  </button>
                                )}
                            </div>
                          )}
                        </div>
                      </td>

                      {/* Owner Column */}
                      <td className="px-6 py-4">
                        <div className="flex items-center gap-2 text-sm text-gray-900 dark:text-gray-100">
                          <UserIcon className="w-4 h-4 text-gray-400 flex-shrink-0" />
                          <span className="truncate">
                            {funnel.published_by}
                          </span>
                        </div>
                      </td>

                      {/* Views Column */}
                      <td className="px-6 py-4">
                        <div className="flex items-center gap-2 text-sm text-gray-900 dark:text-gray-100">
                          <EyeIcon className="w-4 h-4 text-gray-400 flex-shrink-0" />
                          <span>{funnel.access_count}</span>
                        </div>
                      </td>

                      {/* Steps Count Column */}
                      <td className="px-6 py-4">
                        <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-200">
                          {funnel.funnel_steps_count} steps
                        </span>
                      </td>

                      {/* Date Range Column */}
                      <td className="px-6 py-4">
                        <span className="text-sm text-gray-900 dark:text-gray-100">
                          {funnel.date_range
                            ? `${funnel.date_range.start_date} - ${funnel.date_range.end_date}`
                            : 'N/A'}
                        </span>
                      </td>

                      {/* Published Date Column */}
                      <td className="px-6 py-4">
                        <div className="flex items-center gap-2 text-sm text-gray-900 dark:text-gray-100">
                          <ClockIcon className="w-4 h-4 text-gray-400 flex-shrink-0" />
                          <span>{formatDate(funnel.published_at)}</span>
                        </div>
                      </td>

                      {/* Certified Column */}
                      <td className="px-6 py-4">
                        {funnel.is_certified ? (
                          <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200">
                            <svg
                              className="w-3.5 h-3.5 mr-1"
                              fill="currentColor"
                              viewBox="0 0 20 20"
                            >
                              <path
                                fillRule="evenodd"
                                d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z"
                                clipRule="evenodd"
                              />
                            </svg>
                            Certified
                          </span>
                        ) : (
                          <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-gray-100 text-gray-600 dark:bg-gray-700 dark:text-gray-400">
                            Uncertified
                          </span>
                        )}
                      </td>

                      {/* Actions Column */}
                      <td className="px-6 py-4">
                        <div id={paginatedFunnels.indexOf(funnel) === 0 ? 'tour-explore-actions' : undefined} className="flex items-center gap-2">
                          <button
                            onClick={() => cloneFunnel(funnel)}
                            className="inline-flex items-center px-3 py-1.5 text-xs font-medium text-gray-700 dark:text-gray-300 bg-white dark:bg-gray-600 hover:bg-gray-100 dark:hover:bg-gray-500 border border-gray-300 dark:border-gray-500 rounded-md transition-colors"
                            title="Clone funnel"
                          >
                            <DocumentDuplicateIcon className="w-4 h-4 mr-1" />
                            Clone
                          </button>
                          {currentUsername &&
                            funnel.published_by === currentUsername && (
                              <button
                                onClick={() => editPublishedFunnel(funnel)}
                                className="inline-flex items-center px-3 py-1.5 text-xs font-medium text-blue-700 dark:text-blue-300 bg-blue-50 dark:bg-blue-900/20 hover:bg-blue-100 dark:hover:bg-blue-900/30 border border-blue-200 dark:border-blue-800 rounded-md transition-colors"
                                title="Edit this published funnel"
                              >
                                <PencilIcon className="w-4 h-4 mr-1" />
                                Edit
                              </button>
                            )}
                          {currentUsername &&
                            funnel.published_by === currentUsername && (
                              <button
                                onClick={() => deleteFunnel(funnel.share_token)}
                                disabled={deletingToken === funnel.share_token}
                                className="inline-flex items-center px-3 py-1.5 text-xs font-medium text-red-700 dark:text-red-300 bg-red-50 dark:bg-red-900/20 hover:bg-red-100 dark:hover:bg-red-900/30 border border-red-200 dark:border-red-800 rounded-md transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                                title="Delete funnel"
                              >
                                {deletingToken === funnel.share_token ? (
                                  <>
                                    <div className="w-4 h-4 border-2 border-red-600 border-t-transparent rounded-full animate-spin mr-1" />
                                    Delete
                                  </>
                                ) : (
                                  <>
                                    <TrashIcon className="w-4 h-4 mr-1" />
                                    Delete
                                  </>
                                )}
                              </button>
                            )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Pagination Controls */}
            {totalPages > 1 && (
              <div className="px-6 py-4 border-t border-gray-200 dark:border-gray-700 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  {/* Previous Arrow */}
                  <button
                    onClick={() => handlePageChange(currentPage - 1)}
                    disabled={currentPage === 1}
                    className="w-10 h-10 flex items-center justify-center text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-md disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
                    aria-label="Previous page"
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
                        d="M15 19l-7-7 7-7"
                      />
                    </svg>
                  </button>

                  {/* Page Numbers */}
                  {getPageNumbers().map((page, index) =>
                    page === '...' ? (
                      <span
                        key={`ellipsis-${index}`}
                        className="w-10 h-10 flex items-center justify-center text-gray-600 dark:text-gray-400"
                      >
                        ...
                      </span>
                    ) : (
                      <button
                        key={page}
                        onClick={() => handlePageChange(page as number)}
                        className={`w-10 h-10 flex items-center justify-center rounded-full text-sm font-medium transition-colors ${
                          currentPage === page
                            ? 'bg-green-600 text-white'
                            : 'text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-700'
                        }`}
                      >
                        {page}
                      </button>
                    ),
                  )}

                  {/* Next Arrow */}
                  <button
                    onClick={() => handlePageChange(currentPage + 1)}
                    disabled={currentPage === totalPages}
                    className="w-10 h-10 flex items-center justify-center text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-md disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
                    aria-label="Next page"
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
                        d="M9 5l7 7-7 7"
                      />
                    </svg>
                  </button>
                </div>

                {/* Items per page selector */}
                <div className="flex items-center gap-2">
                  <select
                    value={itemsPerPage}
                    onChange={(e) =>
                      handleItemsPerPageChange(Number(e.target.value))
                    }
                    className="px-4 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded-md bg-white dark:bg-gray-700 text-gray-700 dark:text-gray-300 focus:outline-none focus:ring-2 focus:ring-green-500 cursor-pointer"
                  >
                    <option value={10}>10 / page</option>
                    <option value={20}>20 / page</option>
                    <option value={50}>50 / page</option>
                    <option value={100}>100 / page</option>
                  </select>
                </div>
              </div>
            )}
          </div>
        )}
          </>
        )}
      </div>
    </div>
  );
}

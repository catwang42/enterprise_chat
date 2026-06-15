import { useState, useEffect } from 'react';
import {
  PlusIcon,
  PencilIcon,
  TrashIcon,
  XMarkIcon,
  ChevronUpIcon,
  ChevronDownIcon,
} from '@heroicons/react/24/outline';
import ReactMarkdown from 'react-markdown';
import { getBaseUrl } from '@helpers/utilsHelper';
import { getBannerStyles } from '@utils/bannerUtils';

interface Banner {
  id: number;
  title: string;
  message: string;
  banner_type: 'info' | 'warning' | 'error';
  is_active: boolean;
  priority: number;
  effective_date: string;
  expiry_date: string;
  created_at: string;
  created_by: string;
  updated_at: string;
  modified_by: string;
}

interface BannerFormData {
  title: string;
  message: string;
  banner_type: 'info' | 'warning' | 'error';
  is_active: boolean;
  priority: number;
  effective_date: string;
  expiry_date: string;
}

type SortField =
  | 'title'
  | 'banner_type'
  | 'priority'
  | 'is_active'
  | 'effective_date'
  | 'expiry_date';
type SortDirection = 'asc' | 'desc';

// Helper function to format date for display (assumes dates are already in SGT)
const formatDateForDisplay = (dateString: string): string => {
  const date = new Date(dateString);
  return date.toLocaleString('en-SG', {
    year: 'numeric',
    month: 'numeric',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: true,
  });
};

// Helper function to get current SGT time formatted for datetime-local input
const getSGTNow = (): string => {
  // Get current UTC time
  const now = new Date();
  // Add 8 hours for SGT (UTC+8)
  const sgtTime = new Date(now.getTime() + 8 * 60 * 60 * 1000);
  // Format as YYYY-MM-DDTHH:mm for datetime-local input
  return sgtTime.toISOString().slice(0, 16);
};

const getDefaultExpiry = (): string => {
  const now = new Date();
  const sgtExpiry = new Date(
    now.getTime() + 8 * 60 * 60 * 1000 + 7 * 24 * 60 * 60 * 1000,
  );
  return sgtExpiry.toISOString().slice(0, 16);
};

export default function MessageBannersPanel() {
  const [banners, setBanners] = useState<Banner[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [editingBanner, setEditingBanner] = useState<Banner | null>(null);
  const [sortField, setSortField] = useState<SortField>('priority');
  const [sortDirection, setSortDirection] = useState<SortDirection>('desc');
  const [formData, setFormData] = useState<BannerFormData>({
    title: '',
    message: '',
    banner_type: 'info',
    is_active: true,
    priority: 0,
    effective_date: getSGTNow(),
    expiry_date: getDefaultExpiry(),
  });

  useEffect(() => {
    fetchBanners();
  }, []);

  const fetchBanners = async () => {
    try {
      setLoading(true);
      const response = await fetch(`${getBaseUrl()}/api/banners/`, {
        credentials: 'include',
      });

      if (response.ok) {
        const data = await response.json();
        setBanners(data);
        setError(null);
      } else if (response.status === 403) {
        setError(
          'You do not have permission to manage message banners. Only Engineering-fedw-admins can access this page.',
        );
      } else {
        setError('Failed to load banners');
      }
    } catch (err) {
      setError('Failed to load banners');
      console.error('Error fetching banners:', err);
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    try {
      const url = editingBanner
        ? `${getBaseUrl()}/api/banners/${editingBanner.id}`
        : `${getBaseUrl()}/api/banners/`;
      const method = editingBanner ? 'PUT' : 'POST';

      const response = await fetch(url, {
        method,
        headers: {
          'Content-Type': 'application/json',
        },
        credentials: 'include',
        body: JSON.stringify(formData),
      });

      if (response.ok) {
        await fetchBanners();
        resetForm();
        setError(null);
      } else {
        const data = await response.json();
        setError(data.detail || 'Failed to save banner');
      }
    } catch (err) {
      setError('Failed to save banner');
      console.error('Error saving banner:', err);
    }
  };

  const handleEdit = (banner: Banner) => {
    setEditingBanner(banner);
    // Dates from DB are already in SGT, just format them for datetime-local input
    const formatForInput = (dateStr: string) => {
      // Parse the date string and format as YYYY-MM-DDTHH:mm
      const date = new Date(dateStr);
      const year = date.getFullYear();
      const month = String(date.getMonth() + 1).padStart(2, '0');
      const day = String(date.getDate()).padStart(2, '0');
      const hours = String(date.getHours()).padStart(2, '0');
      const minutes = String(date.getMinutes()).padStart(2, '0');
      return `${year}-${month}-${day}T${hours}:${minutes}`;
    };

    setFormData({
      title: banner.title,
      message: banner.message,
      banner_type: banner.banner_type,
      is_active: banner.is_active,
      priority: banner.priority,
      effective_date: formatForInput(banner.effective_date),
      expiry_date: formatForInput(banner.expiry_date),
    });
    setShowForm(true);
  };

  const handleDelete = async (id: number) => {
    // eslint-disable-next-line no-restricted-globals
    if (!confirm('Are you sure you want to delete this banner?')) {
      return;
    }

    try {
      const response = await fetch(`${getBaseUrl()}/api/banners/${id}`, {
        method: 'DELETE',
        credentials: 'include',
      });

      if (response.ok) {
        await fetchBanners();
        setError(null);
      } else {
        const data = await response.json();
        setError(data.detail || 'Failed to delete banner');
      }
    } catch (err) {
      setError('Failed to delete banner');
      console.error('Error deleting banner:', err);
    }
  };

  const resetForm = () => {
    setShowForm(false);
    setEditingBanner(null);
    setFormData({
      title: '',
      message: '',
      banner_type: 'info',
      is_active: true,
      priority: 0,
      effective_date: getSGTNow(),
      expiry_date: getDefaultExpiry(),
    });
  };

  const initializeNewForm = () => {
    setEditingBanner(null);
    setFormData({
      title: '',
      message: '',
      banner_type: 'info',
      is_active: true,
      priority: 0,
      effective_date: getSGTNow(),
      expiry_date: getDefaultExpiry(),
    });
    setShowForm(true);
  };

  const getBadgeColor = (type: string) => {
    switch (type) {
      case 'error':
        return 'bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-300';
      case 'warning':
        return 'bg-yellow-100 text-yellow-800 dark:bg-yellow-900/30 dark:text-yellow-300';
      default:
        return 'bg-blue-100 text-blue-800 dark:bg-blue-900/30 dark:text-blue-300';
    }
  };

  const getBannerStatus = (
    banner: Banner,
  ): { label: string; color: string } => {
    if (!banner.is_active) {
      return {
        label: 'Inactive',
        color:
          'bg-gray-100 text-gray-800 dark:bg-gray-700/50 dark:text-gray-300',
      };
    }

    const now = new Date();
    const effectiveDate = new Date(banner.effective_date);
    const expiryDate = new Date(banner.expiry_date);

    // Active but hasn't started yet
    if (now < effectiveDate) {
      return {
        label: 'Scheduled',
        color:
          'bg-blue-100 text-blue-800 dark:bg-blue-900/30 dark:text-blue-300',
      };
    }

    // Active and past expiry date
    if (now > expiryDate) {
      return {
        label: 'Expired',
        color:
          'bg-orange-100 text-orange-800 dark:bg-orange-900/30 dark:text-orange-300',
      };
    }

    // Active and within date range
    return {
      label: 'Active',
      color:
        'bg-green-100 text-green-800 dark:bg-green-900/30 dark:text-green-300',
    };
  };

  const handleSort = (field: SortField) => {
    if (sortField === field) {
      setSortDirection(sortDirection === 'asc' ? 'desc' : 'asc');
    } else {
      setSortField(field);
      setSortDirection('asc');
    }
  };

  const sortedBanners = [...banners].sort((a, b) => {
    let aValue: string | number | boolean = a[sortField];
    let bValue: string | number | boolean = b[sortField];

    // Handle date strings
    if (sortField === 'effective_date' || sortField === 'expiry_date') {
      aValue = new Date(aValue as string).getTime();
      bValue = new Date(bValue as string).getTime();
    }

    // Handle strings
    if (typeof aValue === 'string') {
      aValue = aValue.toLowerCase();
      bValue = (bValue as string).toLowerCase();
    }

    if (aValue < bValue) return sortDirection === 'asc' ? -1 : 1;
    if (aValue > bValue) return sortDirection === 'asc' ? 1 : -1;
    return 0;
  });

  const SortIcon = ({ field }: { field: SortField }) => {
    if (sortField !== field) {
      return (
        <div className="inline-flex flex-col ml-1 opacity-30">
          <ChevronUpIcon className="h-3 w-3 -mb-1" />
          <ChevronDownIcon className="h-3 w-3" />
        </div>
      );
    }
    return sortDirection === 'asc' ? (
      <ChevronUpIcon className="h-4 w-4 inline ml-1" />
    ) : (
      <ChevronDownIcon className="h-4 w-4 inline ml-1" />
    );
  };

  if (loading) {
    return (
      <div className="p-6">
        <div className="max-w-7xl mx-auto">
          <div className="text-center py-12">
            <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-[#00B14F] mx-auto"></div>
            <p className="mt-4 text-gray-600 dark:text-gray-400">
              Loading banners...
            </p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="p-6">
      <div className="max-w-7xl mx-auto">
        {/* Header */}
        <div className="mb-8">
          <h2 className="text-2xl font-bold text-gray-900 dark:text-white mb-2">
            Message Banner Management
          </h2>
          <p className="text-gray-600 dark:text-gray-400">
            Manage site-wide message banners displayed across the portal
          </p>
          <div className="mt-3 inline-flex items-center gap-2 px-3 py-1.5 bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded-md text-sm text-blue-800 dark:text-blue-200">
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
                d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z"
              />
            </svg>
            <span>
              All dates and times are in <strong>SGT (Singapore Time)</strong>
            </span>
          </div>
        </div>

        {/* Error Message */}
        {error && (
          <div className="mb-6 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg p-4">
            <p className="text-red-800 dark:text-red-200">{error}</p>
          </div>
        )}

        {/* Add New Button */}
        {!showForm && (
          <div className="mb-6">
            <button
              onClick={initializeNewForm}
              className="flex items-center gap-2 bg-[#00B14F] hover:bg-[#009640] text-white px-4 py-2 rounded-lg transition-colors"
            >
              <PlusIcon className="h-5 w-5" />
              Create New Banner
            </button>
          </div>
        )}

        {/* Form */}
        {showForm && (
          <div className="mb-6 bg-white dark:bg-gray-800 rounded-lg shadow-md p-6">
            <div className="flex justify-between items-center mb-4">
              <h3 className="text-xl font-semibold text-gray-900 dark:text-white">
                {editingBanner ? 'Edit Banner' : 'Create New Banner'}
              </h3>
              <button
                onClick={resetForm}
                className="text-gray-500 hover:text-gray-700 dark:text-gray-400 dark:hover:text-gray-200"
              >
                <XMarkIcon className="h-6 w-6" />
              </button>
            </div>

            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {/* Title */}
                <div className="md:col-span-2">
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                    Title *
                  </label>
                  <input
                    type="text"
                    required
                    maxLength={200}
                    value={formData.title}
                    onChange={(e) =>
                      setFormData({ ...formData, title: e.target.value })
                    }
                    className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                    placeholder="System Maintenance Notice"
                  />
                </div>

                {/* Message */}
                <div className="md:col-span-2">
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                    Message *
                  </label>
                  <textarea
                    required
                    rows={3}
                    value={formData.message}
                    onChange={(e) =>
                      setFormData({ ...formData, message: e.target.value })
                    }
                    className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                    placeholder="Scheduled maintenance will occur on Sunday from 2-4 AM UTC"
                  />
                </div>

                {/* Banner Type */}
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                    Type *
                  </label>
                  <select
                    required
                    value={formData.banner_type}
                    onChange={(e) =>
                      setFormData({
                        ...formData,
                        banner_type: e.target.value as
                          | 'info'
                          | 'warning'
                          | 'error',
                      })
                    }
                    className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                  >
                    <option value="info">Info</option>
                    <option value="warning">Warning</option>
                    <option value="error">Error</option>
                  </select>
                </div>

                {/* Priority */}
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                    Priority
                  </label>
                  <input
                    type="number"
                    value={formData.priority}
                    onChange={(e) =>
                      setFormData({
                        ...formData,
                        priority: parseInt(e.target.value, 10),
                      })
                    }
                    className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                    placeholder="0"
                  />
                  <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
                    Higher values show first
                  </p>
                </div>

                {/* Effective Date */}
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                    Effective Date *{' '}
                    <span className="text-xs font-normal text-gray-500 dark:text-gray-400">
                      (SGT)
                    </span>
                  </label>
                  <input
                    type="datetime-local"
                    required
                    value={formData.effective_date}
                    onChange={(e) =>
                      setFormData({
                        ...formData,
                        effective_date: e.target.value,
                      })
                    }
                    className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                  />
                </div>

                {/* Expiry Date */}
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                    Expiry Date *{' '}
                    <span className="text-xs font-normal text-gray-500 dark:text-gray-400">
                      (SGT)
                    </span>
                  </label>
                  <input
                    type="datetime-local"
                    required
                    value={formData.expiry_date}
                    onChange={(e) =>
                      setFormData({ ...formData, expiry_date: e.target.value })
                    }
                    className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                  />
                </div>

                {/* Active Status */}
                <div className="md:col-span-2">
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={formData.is_active}
                      onChange={(e) =>
                        setFormData({
                          ...formData,
                          is_active: e.target.checked,
                        })
                      }
                      className="w-4 h-4 text-[#00B14F] border-gray-300 rounded focus:ring-[#00B14F]"
                    />
                    <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
                      Active (uncheck to disable without deleting)
                    </span>
                  </label>
                </div>
              </div>

              {/* Preview Section */}
              {(formData.title || formData.message) && (
                <div className="mt-6 pt-6 border-t border-gray-200 dark:border-gray-700">
                  <h4 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">
                    Banner Preview
                  </h4>
                  <div className="w-full">
                    {(() => {
                      const styles = getBannerStyles(formData.banner_type);
                      const Icon = styles.icon;
                      return (
                        <div
                          className={`${styles.bg} ${styles.border} border rounded-lg`}
                        >
                          <div className="px-4 sm:px-6 py-4">
                            <div className="flex items-center gap-4 relative">
                              <div className="flex items-center gap-3 flex-1">
                                <Icon
                                  className={`h-6 w-6 flex-shrink-0 ${styles.iconColor}`}
                                />
                                <div
                                  className={`text-sm sm:text-base font-medium ${styles.text}`}
                                >
                                  {formData.title && (
                                    <>
                                      <span className="font-bold">
                                        {formData.title}
                                      </span>
                                      {formData.message && ': '}
                                    </>
                                  )}
                                  {formData.message && (
                                    <span className="inline">
                                      <ReactMarkdown
                                        components={{
                                          p: ({ children }) => (
                                            <span>{children}</span>
                                          ),
                                          a: ({ href, children }) => (
                                            <a
                                              href={href}
                                              target="_blank"
                                              rel="noopener noreferrer"
                                              className="underline font-semibold hover:opacity-80"
                                            >
                                              {children}
                                            </a>
                                          ),
                                        }}
                                      >
                                        {formData.message}
                                      </ReactMarkdown>
                                    </span>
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
              )}

              {/* Submit Buttons */}
              <div className="flex gap-3 pt-4">
                <button
                  type="submit"
                  className="bg-[#00B14F] hover:bg-[#009640] text-white px-6 py-2 rounded-lg transition-colors"
                >
                  {editingBanner ? 'Update Banner' : 'Create Banner'}
                </button>
                <button
                  type="button"
                  onClick={resetForm}
                  className="bg-gray-200 hover:bg-gray-300 dark:bg-gray-700 dark:hover:bg-gray-600 text-gray-700 dark:text-gray-300 px-6 py-2 rounded-lg transition-colors"
                >
                  Cancel
                </button>
              </div>
            </form>
          </div>
        )}

        {/* Banners List */}
        <div className="bg-white dark:bg-gray-800 rounded-lg shadow-md overflow-hidden">
          <div className="px-6 py-4 border-b border-gray-200 dark:border-gray-700">
            <h3 className="text-lg font-semibold text-gray-900 dark:text-white">
              All Banners ({banners.length})
            </h3>
          </div>

          {banners.length === 0 ? (
            <div className="p-12 text-center">
              <p className="text-gray-500 dark:text-gray-400">
                No banners created yet
              </p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead className="bg-gray-50 dark:bg-gray-700">
                  <tr>
                    <th
                      className="px-6 py-3 text-left text-xs font-medium text-gray-500 dark:text-gray-300 uppercase tracking-wider cursor-pointer hover:bg-gray-100 dark:hover:bg-gray-600 select-none"
                      onClick={() => handleSort('title')}
                    >
                      <div className="flex items-center">
                        Title
                        <SortIcon field="title" />
                      </div>
                    </th>
                    <th
                      className="px-6 py-3 text-left text-xs font-medium text-gray-500 dark:text-gray-300 uppercase tracking-wider cursor-pointer hover:bg-gray-100 dark:hover:bg-gray-600 select-none"
                      onClick={() => handleSort('banner_type')}
                    >
                      <div className="flex items-center">
                        Type
                        <SortIcon field="banner_type" />
                      </div>
                    </th>
                    <th
                      className="px-6 py-3 text-left text-xs font-medium text-gray-500 dark:text-gray-300 uppercase tracking-wider cursor-pointer hover:bg-gray-100 dark:hover:bg-gray-600 select-none"
                      onClick={() => handleSort('priority')}
                    >
                      <div className="flex items-center">
                        Priority
                        <SortIcon field="priority" />
                      </div>
                    </th>
                    <th
                      className="px-6 py-3 text-left text-xs font-medium text-gray-500 dark:text-gray-300 uppercase tracking-wider cursor-pointer hover:bg-gray-100 dark:hover:bg-gray-600 select-none"
                      onClick={() => handleSort('is_active')}
                    >
                      <div className="flex items-center">
                        Status
                        <SortIcon field="is_active" />
                      </div>
                    </th>
                    <th
                      className="px-6 py-3 text-left text-xs font-medium text-gray-500 dark:text-gray-300 uppercase tracking-wider cursor-pointer hover:bg-gray-100 dark:hover:bg-gray-600 select-none"
                      onClick={() => handleSort('effective_date')}
                    >
                      <div className="flex items-center">
                        Effective Date (SGT)
                        <SortIcon field="effective_date" />
                      </div>
                    </th>
                    <th
                      className="px-6 py-3 text-left text-xs font-medium text-gray-500 dark:text-gray-300 uppercase tracking-wider cursor-pointer hover:bg-gray-100 dark:hover:bg-gray-600 select-none"
                      onClick={() => handleSort('expiry_date')}
                    >
                      <div className="flex items-center">
                        Expiry Date (SGT)
                        <SortIcon field="expiry_date" />
                      </div>
                    </th>
                    <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 dark:text-gray-300 uppercase tracking-wider">
                      Actions
                    </th>
                  </tr>
                </thead>
                <tbody className="bg-white dark:bg-gray-800 divide-y divide-gray-200 dark:divide-gray-700">
                  {sortedBanners.map((banner) => (
                    <tr
                      key={banner.id}
                      className="hover:bg-gray-50 dark:hover:bg-gray-700/50"
                    >
                      <td className="px-6 py-4">
                        <div>
                          <div className="text-sm font-medium text-gray-900 dark:text-white">
                            {banner.title}
                          </div>
                          <div className="text-sm text-gray-500 dark:text-gray-400 line-clamp-2">
                            {banner.message}
                          </div>
                        </div>
                      </td>
                      <td className="px-6 py-4 whitespace-nowrap">
                        <span
                          className={`px-2 py-1 text-xs font-medium rounded-full ${getBadgeColor(banner.banner_type)}`}
                        >
                          {banner.banner_type}
                        </span>
                      </td>
                      <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900 dark:text-white">
                        {banner.priority}
                      </td>
                      <td className="px-6 py-4 whitespace-nowrap">
                        {(() => {
                          const status = getBannerStatus(banner);
                          return (
                            <span
                              className={`px-2 py-1 text-xs font-medium rounded-full ${status.color}`}
                            >
                              {status.label}
                            </span>
                          );
                        })()}
                      </td>
                      <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900 dark:text-white">
                        {formatDateForDisplay(banner.effective_date)}
                      </td>
                      <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900 dark:text-white">
                        {formatDateForDisplay(banner.expiry_date)}
                      </td>
                      <td className="px-6 py-4 whitespace-nowrap text-sm">
                        <div className="flex gap-2">
                          <button
                            onClick={() => handleEdit(banner)}
                            className="text-blue-600 hover:text-blue-800 dark:text-blue-400 dark:hover:text-blue-300"
                            title="Edit"
                          >
                            <PencilIcon className="h-5 w-5" />
                          </button>
                          <button
                            onClick={() => handleDelete(banner.id)}
                            className="text-red-600 hover:text-red-800 dark:text-red-400 dark:hover:text-red-300"
                            title="Delete"
                          >
                            <TrashIcon className="h-5 w-5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

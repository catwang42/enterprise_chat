import { useState, useEffect } from 'react';
import {
  IoClose,
  IoDocumentOutline,
  IoImageOutline,
  IoFolderOutline,
  IoGridOutline,
} from 'react-icons/io5';
import { FaGoogleDrive } from 'react-icons/fa';
import { formatFileSize as coreFormatFileSize } from '@src/types/chat';
import { getBaseUrl } from '@helpers/utilsHelper';

interface GoogleDriveFile {
  id: string;
  name: string;
  mimeType: string;
  size?: number;
  thumbnailLink?: string;
  webViewLink: string;
  modifiedTime: string;
}

interface AuthError {
  error: string;
  message: string;
  action: 'connect' | 'reconnect';
}

interface GoogleDriveFilePickerProps {
  isOpen: boolean;
  onClose: () => void;
  onFileSelect: (file: GoogleDriveFile) => void;
  /** Optional MIME type to filter files (e.g. 'application/vnd.google-apps.spreadsheet') */
  mimeTypeFilter?: string;
}

export default function GoogleDriveFilePicker({
  isOpen,
  onClose,
  onFileSelect,
  mimeTypeFilter,
}: GoogleDriveFilePickerProps) {
  const [files, setFiles] = useState<GoogleDriveFile[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string>('');
  const [authError, setAuthError] = useState<AuthError | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchTimeout, setSearchTimeout] = useState<NodeJS.Timeout | null>(
    null,
  );

  useEffect(() => {
    if (isOpen) {
      fetchGoogleDriveFiles();
    }
  }, [isOpen]);

  // Cleanup timeout on unmount
  useEffect(() => {
    return () => {
      if (searchTimeout) {
        clearTimeout(searchTimeout);
      }
    };
  }, [searchTimeout]);

  // Handle search with debouncing
  const handleSearch = (query: string) => {
    setSearchQuery(query);

    // Clear existing timeout
    if (searchTimeout) {
      clearTimeout(searchTimeout);
    }

    // Set new timeout for debounced search
    const newTimeout = setTimeout(() => {
      if (query.trim()) {
        fetchGoogleDriveFiles(query);
      } else {
        fetchGoogleDriveFiles(); // Fetch all files when search is cleared
      }
    }, 500); // 500ms delay

    setSearchTimeout(newTimeout);
  };

  const fetchGoogleDriveFiles = async (searchTerm?: string) => {
    setLoading(true);
    setError('');
    setAuthError(null);

    try {
      const baseUrl = getBaseUrl();
      const url = new URL(`${baseUrl}/api/google-drive/files`);
      if (searchTerm && searchTerm.trim()) {
        url.searchParams.append('q', searchTerm.trim());
      }
      if (mimeTypeFilter) {
        url.searchParams.append('mime_type', mimeTypeFilter);
      }

      const response = await fetch(url.toString(), {
        method: 'GET',
        credentials: 'include',
      });

      if (!response.ok) {
        // Try to parse error response
        try {
          const errorData = await response.json();

          // Check if it's an authentication error
          if (
            errorData.detail &&
            typeof errorData.detail === 'object' &&
            errorData.detail.error === 'google_auth_required'
          ) {
            setAuthError(errorData.detail);
            return;
          }

          // Handle other structured errors
          const errorMessage =
            errorData.detail?.message ||
            errorData.detail ||
            'Failed to fetch Google Drive files';
          throw new Error(errorMessage);
        } catch (parseError) {
          // If we can't parse the error, throw a generic one
          throw new Error('Failed to fetch Google Drive files');
        }
      }

      const data = await response.json();
      setFiles(data.files || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load files');
    } finally {
      setLoading(false);
    }
  };

  const handleGoogleReconnect = async () => {
    try {
      const baseUrl = getBaseUrl();
      console.log('[Google OAuth] Starting reconnect flow...');

      const popupWidth = 500;
      const popupHeight = 600;
      const left = window.screenX + (window.outerWidth - popupWidth) / 2;
      const top = window.screenY + (window.outerHeight - popupHeight) / 2;

      const popup = window.open(
        `${baseUrl}/auth/google/login?popup=true&frontend=omniagent-web&return_to=file_picker`,
        'google-auth',
        `width=${popupWidth},height=${popupHeight},left=${left},top=${top},toolbar=no,menubar=no,location=no,scrollbars=yes,resizable=yes`,
      );

      if (!popup) {
        setError(
          'Failed to open popup window. Please allow popups for this site.',
        );
        return;
      }

      // Poll for authentication completion via API
      const maxAttempts = 120; // 2 minutes
      let attempts = 0;
      let popupClosed = false;

      const pollForAuth = setInterval(async () => {
        attempts += 1;

        // Check if popup was closed
        try {
          if (popup.closed) {
            popupClosed = true;
          }
        } catch (e) {
          // COOP may block this check
        }

        // Poll the status endpoint
        try {
          const response = await fetch(`${baseUrl}/auth/google/status`, {
            method: 'GET',
            credentials: 'include',
          });

          if (response.ok) {
            const status = await response.json();
            if (status.connected) {
              console.log('[Google OAuth] Reconnect successful!');
              clearInterval(pollForAuth);
              try {
                popup.close();
              } catch (e) {
                /* ignore */
              }
              setAuthError(null);
              setError('');
              fetchGoogleDriveFiles();
              return;
            }
          }
        } catch (e) {
          // Ignore fetch errors during polling
        }

        // Check for timeout or popup closed
        if (popupClosed || attempts >= maxAttempts) {
          clearInterval(pollForAuth);

          // Final status check
          try {
            const response = await fetch(`${baseUrl}/auth/google/status`, {
              method: 'GET',
              credentials: 'include',
            });
            if (response.ok) {
              const status = await response.json();
              if (status.connected) {
                console.log(
                  '[Google OAuth] Reconnect confirmed on final check',
                );
                setAuthError(null);
                setError('');
                fetchGoogleDriveFiles();
                return;
              }
            }
          } catch (e) {
            /* ignore */
          }

          if (attempts >= maxAttempts) {
            setError('Authentication timeout');
          } else {
            setError('Authentication was cancelled');
          }
        }
      }, 1000);
    } catch (err) {
      setError('Failed to reconnect to Google Drive');
    }
  };

  const getFileIcon = (mimeType: string) => {
    if (mimeType === 'application/vnd.google-apps.spreadsheet') {
      return <IoGridOutline className="w-5 h-5 text-green-600" />;
    }
    if (mimeType.startsWith('image/')) {
      return <IoImageOutline className="w-5 h-5 text-blue-500" />;
    }
    if (mimeType === 'application/vnd.google-apps.folder') {
      return <IoFolderOutline className="w-5 h-5 text-yellow-500" />;
    }
    return <IoDocumentOutline className="w-5 h-5 text-gray-500" />;
  };

  const formatFileSize = (bytes?: number) => {
    if (!bytes) return 'Unknown size';
    return coreFormatFileSize(bytes);
  };

  const formatDate = (dateString: string) => {
    return new Date(dateString).toLocaleDateString();
  };

  // Use server-side search instead of client-side filtering
  const filteredFiles = files; // All files are already filtered by server

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-[10000]">
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-xl w-full max-w-4xl max-h-[80vh] overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between p-6 border-b border-gray-200 dark:border-gray-700">
          <div className="flex items-center gap-3">
            <FaGoogleDrive className="w-6 h-6 text-green-600" />
            <h2 className="text-xl font-semibold text-gray-900 dark:text-white">
              {mimeTypeFilter === 'application/vnd.google-apps.spreadsheet'
                ? 'Select a Google Sheet'
                : 'Select from Google Drive'}
            </h2>
          </div>
          <button
            onClick={onClose}
            className="p-2 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-lg transition-colors"
          >
            <IoClose className="w-5 h-5 text-gray-500" />
          </button>
        </div>

        {/* Search */}
        <div className="p-4 border-b border-gray-200 dark:border-gray-700">
          <input
            type="text"
            placeholder="Search files..."
            value={searchQuery}
            onChange={(e) => handleSearch(e.target.value)}
            className="w-full px-4 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-green-500"
          />
        </div>

        {/* Content */}
        <div className="flex-1 overflow-y-auto max-h-96">
          {loading ? (
            <div className="flex items-center justify-center py-12">
              <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-green-600"></div>
              <span className="ml-3 text-gray-600 dark:text-gray-400">
                Loading files...
              </span>
            </div>
          ) : authError ? (
            <div className="flex flex-col items-center justify-center py-12">
              <FaGoogleDrive className="w-12 h-12 text-gray-400 mb-3" />
              <p className="text-gray-600 dark:text-gray-400 text-center mb-4">
                {authError.message}
              </p>
              <button
                onClick={handleGoogleReconnect}
                className="px-6 py-2 bg-green-600 text-white rounded-lg hover:bg-green-700 transition-colors flex items-center gap-2"
              >
                <FaGoogleDrive className="w-4 h-4" />
                {authError.action === 'reconnect'
                  ? 'Reconnect Google Drive'
                  : 'Connect Google Drive'}
              </button>
            </div>
          ) : error ? (
            <div className="flex flex-col items-center justify-center py-12">
              <div className="text-red-500 mb-2">⚠️</div>
              <p className="text-gray-600 dark:text-gray-400 text-center">
                {error}
              </p>
              <button
                onClick={() => fetchGoogleDriveFiles()}
                className="mt-3 px-4 py-2 bg-green-600 text-white rounded-lg hover:bg-green-700 transition-colors"
              >
                Retry
              </button>
            </div>
          ) : filteredFiles.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-12">
              <FaGoogleDrive className="w-12 h-12 text-gray-400 mb-3" />
              <p className="text-gray-600 dark:text-gray-400 text-center mb-4">
                {searchQuery
                  ? 'No files found matching your search.'
                  : 'No files found in your Google Drive.'}
              </p>
              {!searchQuery && (
                <button
                  onClick={handleGoogleReconnect}
                  className="px-6 py-2 bg-green-600 text-white rounded-lg hover:bg-green-700 transition-colors flex items-center gap-2"
                >
                  <FaGoogleDrive className="w-4 h-4" />
                  Try Different Account
                </button>
              )}
            </div>
          ) : (
            <div className="divide-y divide-gray-200 dark:divide-gray-700">
              {filteredFiles.map((file) => (
                <div
                  key={file.id}
                  onClick={() => {
                    onFileSelect(file);
                    onClose();
                  }}
                  className="p-4 hover:bg-gray-50 dark:hover:bg-gray-700 cursor-pointer transition-colors"
                >
                  <div className="flex items-center gap-3">
                    {getFileIcon(file.mimeType)}
                    <div className="flex-1 min-w-0">
                      <h3 className="text-sm font-medium text-gray-900 dark:text-white truncate">
                        {file.name}
                      </h3>
                      <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                        {formatFileSize(file.size)} • Modified{' '}
                        {formatDate(file.modifiedTime)}
                      </p>
                    </div>
                    <div className="text-xs text-gray-400 dark:text-gray-500">
                      Select
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="p-4 border-t border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-800">
          <div className="flex items-center justify-between">
            <p className="text-xs text-gray-500 dark:text-gray-400">
              {mimeTypeFilter === 'application/vnd.google-apps.spreadsheet'
                ? 'Select a spreadsheet to use as a data source'
                : 'Select a file to attach to your message'}
            </p>
            <button
              onClick={onClose}
              className="px-4 py-2 text-gray-600 dark:text-gray-400 hover:text-gray-800 dark:hover:text-gray-200 transition-colors"
            >
              Cancel
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

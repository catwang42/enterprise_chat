import { useState, useEffect } from 'react';
import { useParams } from 'react-router-dom';
import { getBaseUrl } from '@helpers/utilsHelper';

export const SHARED_FILES_PATH = '/shared/files/:token';

interface FileInfo {
  filename: string;
  content_type: string;
  file_size: number;
  created_at: string;
  expires_at: string;
  access_count: number;
  file_category: string;
  viewer_count: number;
  viewer_summary: string;
}

export default function SharedFilesPage() {
  const { token } = useParams<{ token: string }>();

  const [fileInfo, setFileInfo] = useState<FileInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [downloading, setDownloading] = useState(false);

  // Helper function to format file size
  const formatFileSize = (bytes: number): string => {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return `${parseFloat((bytes / k ** i).toFixed(2))} ${sizes[i]}`;
  };

  // Helper function to format date
  const formatDate = (dateString: string): string => {
    const date = new Date(dateString);
    return date.toLocaleString();
  };

  // Get file type icon
  const getFileIcon = (contentType: string): string => {
    if (contentType === 'text/csv') return '📊';
    if (contentType === 'text/markdown') return '📝';
    return '📄';
  };

  useEffect(() => {
    const fetchFileInfo = async () => {
      if (!token) {
        setError('Invalid file link');
        setLoading(false);
        return;
      }

      try {
        setLoading(true);
        setError(null);

        const response = await fetch(`${getBaseUrl()}/api/user-files/shared/${token}/info`, {
          method: 'GET',
          credentials: 'include', // Include authentication cookies
          headers: {
            'Content-Type': 'application/json',
          },
        });

        if (response.status === 401) {
          // Redirect to login with return URL
          const currentUrl = encodeURIComponent(window.location.pathname);
          window.location.href = `/login?redirectTo=${currentUrl}`;
          return;
        } if (response.status === 404) {
          throw new Error('File not found. The link may be incorrect or expired.');
        } else if (response.status === 410) {
          throw new Error('This shared file has expired.');
        } else if (!response.ok) {
          throw new Error(`Failed to load file information (${response.status})`);
        }

        const data = await response.json();
        setFileInfo(data);

      } catch (err) {
        console.error('Error fetching file info:', err);
        setError(err instanceof Error ? err.message : 'Failed to load file information');
      } finally {
        setLoading(false);
      }
    };

    fetchFileInfo();
  }, [token]);

  const handleDownload = async () => {
    if (!token || !fileInfo) return;

    try {
      setDownloading(true);

      const response = await fetch(`${getBaseUrl()}/api/user-files/shared/${token}`, {
        method: 'GET',
        credentials: 'include', // Include authentication cookies
      });

      if (response.status === 401) {
        // Redirect to login with return URL
        const currentUrl = encodeURIComponent(window.location.pathname);
        window.location.href = `/login?redirectTo=${currentUrl}`;
        return;
      }

      if (!response.ok) {
        throw new Error('Failed to download file');
      }

      // Create download link
      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = fileInfo.filename;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.URL.revokeObjectURL(url);

    } catch (err) {
      console.error('Error downloading file:', err);
      alert('Failed to download file. Please try again.');
    } finally {
      setDownloading(false);
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-900">
        <div className="flex items-center justify-center min-h-screen">
          <div className="text-center">
            <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600 mx-auto mb-4"></div>
            <p className="text-gray-600 dark:text-gray-300">Loading shared file...</p>
          </div>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-900">
        <div className="flex items-center justify-center min-h-screen">
          <div className="max-w-md mx-auto text-center">
            <div className="text-6xl mb-4">❌</div>
            <h1 className="text-2xl font-bold text-gray-900 dark:text-white mb-2">
              File Not Available
            </h1>
            <p className="text-gray-600 dark:text-gray-300 mb-6">
              {error}
            </p>
          </div>
        </div>
      </div>
    );
  }

  if (!fileInfo) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-900">
        <div className="flex items-center justify-center min-h-screen">
          <div className="text-center">
            <p className="text-gray-600 dark:text-gray-300">File information not available</p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen h-screen bg-gray-50 dark:bg-gray-900 overflow-y-auto">
      <div className="max-w-4xl mx-auto py-8 px-4 pb-16">
        {/* Header */}
        <div className="text-center mb-8">
          <div className="mb-6" style={{ fontSize: '4rem' }}>
            {getFileIcon(fileInfo.content_type)}
          </div>
          <div className="px-4">
            <h1 className="text-2xl font-bold text-gray-900 dark:text-white mb-3">
              Shared File:
            </h1>
            <p className="text-2xl font-bold text-gray-900 dark:text-white mb-4 break-all">
              {fileInfo.filename}
            </p>
          </div>
          <p className="text-gray-600 dark:text-gray-300 mt-2">
            This file has been shared with you
          </p>
        </div>

        {/* File Info Card */}
        <div className="bg-white dark:bg-gray-800 rounded-lg shadow-lg p-6 mb-6">
          <h2 className="text-xl font-semibold text-gray-900 dark:text-white mb-4">
            File Information
          </h2>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="md:col-span-2">
              <div className="text-sm text-gray-500 dark:text-gray-400">Filename</div>
              <div className="font-medium text-gray-900 dark:text-white break-all">
                {fileInfo.filename}
              </div>
            </div>

            <div>
              <div className="text-sm text-gray-500 dark:text-gray-400">File Type</div>
              <div className="font-medium text-gray-900 dark:text-white">
                {fileInfo.content_type === 'text/csv' ? 'CSV File' :
                 fileInfo.content_type === 'text/markdown' ? 'Markdown File' :
                 fileInfo.content_type}
              </div>
            </div>

            <div>
              <div className="text-sm text-gray-500 dark:text-gray-400">File Size</div>
              <div className="font-medium text-gray-900 dark:text-white">
                {formatFileSize(fileInfo.file_size)}
              </div>
            </div>

            <div>
              <div className="text-sm text-gray-500 dark:text-gray-400">Category</div>
              <div className="font-medium text-gray-900 dark:text-white capitalize">
                {fileInfo.file_category}
              </div>
            </div>

            <div>
              <div className="text-sm text-gray-500 dark:text-gray-400">Created</div>
              <div className="font-medium text-gray-900 dark:text-white">
                {formatDate(fileInfo.created_at)}
              </div>
            </div>

            <div>
              <div className="text-sm text-gray-500 dark:text-gray-400">Downloads</div>
              <div className="font-medium text-gray-900 dark:text-white">
                {fileInfo.access_count} times
              </div>
            </div>

            {fileInfo.viewer_count > 0 && (
              <div>
                <div className="text-sm text-gray-500 dark:text-gray-400">Viewers</div>
                <div className="font-medium text-gray-900 dark:text-white">
                  {fileInfo.viewer_summary}
                </div>
              </div>
            )}

            <div className="md:col-span-2">
              <div className="text-sm text-gray-500 dark:text-gray-400">Expires</div>
              <div className="font-medium text-gray-900 dark:text-white">
                {formatDate(fileInfo.expires_at)}
              </div>
            </div>
          </div>
        </div>

        {/* Download Section */}
        <div className="bg-white dark:bg-gray-800 rounded-lg shadow-lg p-6">
          <div className="text-center">
            <h2 className="text-xl font-semibold text-gray-900 dark:text-white mb-4">
              Download File
            </h2>
            <p className="text-gray-600 dark:text-gray-300 mb-6">
              Click the button below to download the shared file
            </p>

            <button
              onClick={handleDownload}
              disabled={downloading}
              className="bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white font-bold py-3 px-6 rounded-lg transition-colors duration-200 flex items-center justify-center mx-auto max-w-full"
            >
              {downloading ? (
                <>
                  <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2 flex-shrink-0"></div>
                  <span>Downloading...</span>
                </>
              ) : (
                <>
                  <svg
                    className="w-5 h-5 mr-2 flex-shrink-0"
                    fill="none"
                    stroke="currentColor"
                    viewBox="0 0 24 24"
                  >
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      strokeWidth={2}
                      d="M12 10v6m0 0l-3-3m3 3l3-3m2 8H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"
                    />
                  </svg>
                  <span className="truncate">Download {fileInfo.filename}</span>
                </>
              )}
            </button>
          </div>
        </div>

        {/* Footer */}
        <div className="text-center mt-8">
          <p className="text-sm text-gray-500 dark:text-gray-400">
            This file was shared via OmniAgent
          </p>
        </div>
      </div>
    </div>
  );
}

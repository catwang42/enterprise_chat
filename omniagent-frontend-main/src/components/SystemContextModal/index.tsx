'use client';

import { useState, useEffect, useRef } from 'react';
import {
  IoClose,
  IoCloudUpload,
  IoDocument,
  IoTrash,
  IoWarning,
  IoCheckmark,
  IoDownload,
  IoEye,
} from 'react-icons/io5';
import { formatFileSize } from '@utils/chat/ChatUtils';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import rehypeRaw from 'rehype-raw';

import { getBaseUrl } from '@helpers/utilsHelper';

interface SystemContextFile {
  filename: string;
  size_bytes: number;
  last_modified: string;
  content_type: string;
  s3_key: string;
  is_active: boolean;
}

interface SystemContextFilesList {
  agent_name: string;
  files: SystemContextFile[];
  total_files: number;
  total_size_bytes: number;
}

interface ConflictFile {
  file: File;
  existingFile: SystemContextFile;
  action: 'overwrite' | 'skip' | null;
}

interface SystemContextModalProps {
  isOpen: boolean;
  onClose: () => void;
  agentName: string;
  agentDisplayName: string;
}

interface UserPermissions {
  can_edit: boolean;
  can_edit_context: boolean;
  can_view: boolean;
  username: string;
}

const SUPPORTED_FILE_TYPES = {
  'text/plain': ['.txt', '.tsv'],
  'text/csv': ['.csv'],
  'text/tab-separated-values': ['.tsv'],
  'text/markdown': ['.md'],
  'application/pdf': ['.pdf'],
  'application/json': ['.json'],
  'application/sql': ['.sql'],
  'text/x-sql': ['.sql'],
  'application/x-sql': ['.sql'],
  'application/x-ipynb+json': ['.ipynb'],
  'text/x-python': ['.py'],
  'text/x-r-source': ['.r', '.R'],
  'text/yaml': ['.yaml', '.yml'],
  'application/toml': ['.toml'],
  'text/xml': ['.xml'],
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document': [
    '.docx',
  ],
  'application/msword': ['.doc'],
  'image/jpeg': ['.jpg', '.jpeg'],
  'image/png': ['.png'],
  'image/gif': ['.gif'],
  'image/webp': ['.webp'],
};

const MAX_FILE_SIZE = 10 * 1024 * 1024; // 10MB

export default function SystemContextModal({
  isOpen,
  onClose,
  agentName,
  agentDisplayName,
}: SystemContextModalProps) {
  const [files, setFiles] = useState<SystemContextFile[]>([]);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string>('');
  const [success, setSuccess] = useState<string>('');
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [isDragging, setIsDragging] = useState(false);
  const [conflicts, setConflicts] = useState<ConflictFile[]>([]);
  const [showConflictDialog, setShowConflictDialog] = useState(false);
  const [previewFile, setPreviewFile] = useState<SystemContextFile | null>(
    null,
  );
  const [showPreviewDialog, setShowPreviewDialog] = useState(false);
  const [markdownContent, setMarkdownContent] = useState<string>('');
  const [markdownLoading, setMarkdownLoading] = useState(false);
  const [csvData, setCsvData] = useState<string[][]>([]);
  const [csvLoading, setCsvLoading] = useState(false);
  const [permissions, setPermissions] = useState<UserPermissions | null>(null);
  const [permissionsLoading, setPermissionsLoading] = useState(false);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const successTimeoutRef = useRef<NodeJS.Timeout | null>(null);
  const errorTimeoutRef = useRef<NodeJS.Timeout | null>(null);

  // Clear all messages and load files when modal opens or agent changes
  useEffect(() => {
    if (isOpen && agentName) {
      // Clear all previous messages when switching agents or opening modal
      setError('');
      setSuccess('');
      setSelectedFiles([]);
      setConflicts([]);
      setShowConflictDialog(false);
      setPreviewFile(null);
      setShowPreviewDialog(false);
      setMarkdownContent('');
      setMarkdownLoading(false);
      setCsvData([]);
      setCsvLoading(false);

      // Clear any pending timeouts when switching agents
      if (successTimeoutRef.current) {
        clearTimeout(successTimeoutRef.current);
        successTimeoutRef.current = null;
      }
      if (errorTimeoutRef.current) {
        clearTimeout(errorTimeoutRef.current);
        errorTimeoutRef.current = null;
      }

      loadFiles();
      loadPermissions();
    }
  }, [isOpen, agentName]);

  // Clear messages when modal closes
  useEffect(() => {
    if (!isOpen) {
      setError('');
      setSuccess('');
      setSelectedFiles([]);
      setPreviewFile(null);
      setShowPreviewDialog(false);
      setMarkdownContent('');
      setMarkdownLoading(false);
      setCsvData([]);
      setCsvLoading(false);
      setConflicts([]);
      setShowConflictDialog(false);

      // Clear any pending timeouts
      if (successTimeoutRef.current) {
        clearTimeout(successTimeoutRef.current);
        successTimeoutRef.current = null;
      }
      if (errorTimeoutRef.current) {
        clearTimeout(errorTimeoutRef.current);
        errorTimeoutRef.current = null;
      }
    }
  }, [isOpen]);

  // Auto-dismiss success messages after 10 seconds
  useEffect(() => {
    if (success) {
      // Clear any existing timeout
      if (successTimeoutRef.current) {
        clearTimeout(successTimeoutRef.current);
      }

      // Set new timeout to clear success message
      successTimeoutRef.current = setTimeout(() => {
        setSuccess('');
        successTimeoutRef.current = null;
      }, 10000); // 10 seconds
    }

    return () => {
      if (successTimeoutRef.current) {
        clearTimeout(successTimeoutRef.current);
        successTimeoutRef.current = null;
      }
    };
  }, [success]);

  // Auto-dismiss error messages after 15 seconds
  useEffect(() => {
    if (error) {
      // Clear any existing timeout
      if (errorTimeoutRef.current) {
        clearTimeout(errorTimeoutRef.current);
      }

      // Set new timeout to clear error message
      errorTimeoutRef.current = setTimeout(() => {
        setError('');
        errorTimeoutRef.current = null;
      }, 15000); // 15 seconds
    }

    return () => {
      if (errorTimeoutRef.current) {
        clearTimeout(errorTimeoutRef.current);
        errorTimeoutRef.current = null;
      }
    };
  }, [error]);

  // Cleanup timeouts on component unmount
  useEffect(() => {
    return () => {
      if (successTimeoutRef.current) {
        clearTimeout(successTimeoutRef.current);
      }
      if (errorTimeoutRef.current) {
        clearTimeout(errorTimeoutRef.current);
      }
    };
  }, []);

  const loadFiles = async () => {
    setLoading(true);
    setError('');

    try {
      const response = await fetch(
        `${getBaseUrl()}/api/system-prompts/${agentName}/context/files`,
        {
          credentials: 'include',
        },
      );

      if (response.ok) {
        const data: SystemContextFilesList = await response.json();
        setFiles(data.files);
      } else if (response.status === 403) {
        const errorData = await response.json();
        setError(
          errorData.detail ||
            "You don't have permission to view context files for this tile",
        );
      } else {
        const errorData = await response.json();
        setError(errorData.detail || 'Failed to load files');
      }
    } catch (err) {
      setError('Failed to connect to server');
    } finally {
      setLoading(false);
    }
  };

  const loadPermissions = async () => {
    setPermissionsLoading(true);
    try {
      const response = await fetch(
        `${getBaseUrl()}/api/system-prompts/permissions/${agentName}`,
        {
          credentials: 'include',
        },
      );

      if (response.ok) {
        const perms: UserPermissions = await response.json();
        setPermissions(perms);
      } else {
        console.error('Error loading permissions:', response.status);
        setPermissions({
          can_edit: false,
          can_edit_context: false,
          can_view: false,
          username: 'unknown',
        });
      }
    } catch (error) {
      console.error('Error loading permissions:', error);
      setPermissions({
        can_edit: false,
        can_edit_context: false,
        can_view: false,
        username: 'unknown',
      });
    } finally {
      setPermissionsLoading(false);
    }
  };

  const validateFile = (file: File): string | null => {
    // Check file size
    if (file.size > MAX_FILE_SIZE) {
      return `File "${file.name}" is too large. Maximum size is 10MB.`;
    }

    // Check file type
    const fileExt = `.${file.name.split('.').pop()?.toLowerCase()}`;
    const supportedExtensions = Object.values(SUPPORTED_FILE_TYPES).flat();

    if (!supportedExtensions.includes(fileExt)) {
      return `File type "${fileExt}" is not supported. Supported types: ${supportedExtensions.join(', ')}`;
    }

    return null;
  };

  const handleFileSelection = (selectedFiles: FileList) => {
    const fileArray = Array.from(selectedFiles);
    const validFiles: File[] = [];
    const errors: string[] = [];

    fileArray.forEach((file) => {
      const error = validateFile(file);
      if (error) {
        errors.push(error);
      } else {
        validFiles.push(file);
      }
    });

    if (errors.length > 0) {
      setError(errors.join('\n'));
      return;
    }

    setSelectedFiles((prev) => [...prev, ...validFiles]);
    setError('');
  };

  const handleFileInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files) {
      handleFileSelection(e.target.files);
    }
  };

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault();
    if (!e.currentTarget.contains(e.relatedTarget as Node)) {
      setIsDragging(false);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);

    if (e.dataTransfer.files) {
      handleFileSelection(e.dataTransfer.files);
    }
  };

  const removeSelectedFile = (index: number) => {
    setSelectedFiles((prev) => prev.filter((_, i) => i !== index));
  };

  const checkForConflicts = async (
    filesToUpload: File[],
  ): Promise<ConflictFile[]> => {
    const result: ConflictFile[] = [];
    filesToUpload.forEach((file) => {
      const existingFile = files.find((f) => f.filename === file.name);
      if (existingFile) {
        result.push({ file, existingFile, action: null });
      }
    });

    return result;
  };

  const handleUpload = async () => {
    if (selectedFiles.length === 0) return;

    // Check for conflicts
    const conflictFiles = await checkForConflicts(selectedFiles);

    if (conflictFiles.length > 0) {
      setConflicts(conflictFiles);
      setShowConflictDialog(true);
      return;
    }

    await performUpload(selectedFiles, false);
  };

  const performUpload = async (
    filesToUpload: File[],
    overwrite: boolean = false,
  ) => {
    setUploading(true);
    setError('');
    setSuccess('');

    try {
      const uploadPromises = filesToUpload.map(async (file) => {
        const formData = new FormData();
        formData.append('file', file);
        formData.append('overwrite', overwrite.toString());

        const response = await fetch(
          `${getBaseUrl()}/api/system-prompts/${agentName}/context/upload`,
          {
            method: 'POST',
            credentials: 'include',
            body: formData,
          },
        );

        const result = await response.json();

        if (!response.ok) {
          if (response.status === 403) {
            throw new Error(
              result.detail ||
                "You don't have permission to upload context files for this tile",
            );
          }
          throw new Error(result.detail || `Failed to upload ${file.name}`);
        }

        return result;
      });

      await Promise.all(uploadPromises);

      setSuccess(`Successfully uploaded ${filesToUpload.length} file(s)`);
      setSelectedFiles([]);
      await loadFiles(); // Refresh file list
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Upload failed');
    } finally {
      setUploading(false);
    }
  };

  const handleConflictResolution = async () => {
    const filesToOverwrite: File[] = [];
    const filesToSkip: File[] = [];
    const filesToUpload: File[] = [];

    // Process conflicts
    conflicts.forEach((conflict) => {
      if (conflict.action === 'overwrite') {
        filesToOverwrite.push(conflict.file);
      } else if (conflict.action === 'skip') {
        filesToSkip.push(conflict.file);
      }
    });

    // Add non-conflicting files
    selectedFiles.forEach((file) => {
      const hasConflict = conflicts.some((c) => c.file.name === file.name);
      if (!hasConflict) {
        filesToUpload.push(file);
      }
    });

    setShowConflictDialog(false);

    // Upload overwrite files
    if (filesToOverwrite.length > 0) {
      await performUpload(filesToOverwrite, true);
    }

    // Upload non-conflicting files
    if (filesToUpload.length > 0) {
      await performUpload(filesToUpload, false);
    }

    // Remove skipped and uploaded files from selection
    const remainingFiles = selectedFiles.filter((file) =>
      filesToSkip.some((skipped) => skipped.name === file.name),
    );
    setSelectedFiles(remainingFiles);
    setConflicts([]);
  };

  const updateConflictAction = (
    index: number,
    action: 'overwrite' | 'skip',
  ) => {
    setConflicts((prev) =>
      prev.map((conflict, i) =>
        i === index ? { ...conflict, action } : conflict,
      ),
    );
  };

  const deleteFile = async (filename: string) => {
    if (!window.confirm(`Are you sure you want to delete "${filename}"?`)) {
      return;
    }

    try {
      const response = await fetch(
        `${getBaseUrl()}/api/system-prompts/${agentName}/context/files/${encodeURIComponent(filename)}`,
        {
          method: 'DELETE',
          credentials: 'include',
        },
      );

      if (response.ok) {
        setSuccess(`Successfully deleted ${filename}`);
        await loadFiles(); // Refresh file list
      } else if (response.status === 403) {
        const errorData = await response.json();
        setError(
          errorData.detail ||
            "You don't have permission to delete context files for this tile",
        );
      } else {
        const errorData = await response.json();
        setError(errorData.detail || 'Failed to delete file');
      }
    } catch (err) {
      setError('Failed to connect to server');
    }
  };

  const downloadFile = async (filename: string) => {
    try {
      const response = await fetch(
        `${getBaseUrl()}/api/system-prompts/${agentName}/context/files/${encodeURIComponent(filename)}`,
        {
          method: 'GET',
          credentials: 'include',
        },
      );

      if (response.ok) {
        const blob = await response.blob();
        const url = window.URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = filename;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        window.URL.revokeObjectURL(url);
      } else if (response.status === 403) {
        const errorData = await response.json();
        setError(
          errorData.detail ||
            "You don't have permission to download context files for this tile",
        );
      } else {
        const errorData = await response.json();
        setError(errorData.detail || 'Failed to download file');
      }
    } catch (err) {
      setError('Failed to connect to server');
    }
  };

  const fetchMarkdownContent = async (filename: string) => {
    setMarkdownLoading(true);
    setMarkdownContent('');

    try {
      const response = await fetch(
        `${getBaseUrl()}/api/system-prompts/${agentName}/context/files/${encodeURIComponent(filename)}/preview`,
        {
          credentials: 'include',
        },
      );

      if (response.ok) {
        const content = await response.text();
        setMarkdownContent(content);
      } else if (response.status === 403) {
        setMarkdownContent(
          "You don't have permission to preview context files for this tile",
        );
      } else {
        setMarkdownContent('Error loading markdown content');
      }
    } catch (error) {
      setMarkdownContent('Error loading markdown content');
    } finally {
      setMarkdownLoading(false);
    }
  };

  const parseCsvContent = (csvText: string): string[][] => {
    const lines = csvText.split('\n').filter((line) => line.trim() !== '');
    return lines.map((line) => {
      // Simple CSV parsing - handles basic comma separation
      // For more complex CSV (with quotes, escapes), you'd want a proper CSV parser
      const cells = [];
      let current = '';
      let inQuotes = false;

      for (let i = 0; i < line.length; i += 1) {
        const char = line[i];

        if (char === '"') {
          inQuotes = !inQuotes;
        } else if (char === ',' && !inQuotes) {
          cells.push(current.trim());
          current = '';
        } else {
          current += char;
        }
      }
      cells.push(current.trim());

      return cells;
    });
  };

  const fetchCsvContent = async (filename: string) => {
    setCsvLoading(true);
    setCsvData([]);

    try {
      const response = await fetch(
        `${getBaseUrl()}/api/system-prompts/${agentName}/context/files/${encodeURIComponent(filename)}/preview`,
        {
          credentials: 'include',
        },
      );

      if (response.ok) {
        const content = await response.text();
        const parsedData = parseCsvContent(content);
        setCsvData(parsedData);
      } else {
        setCsvData([['Error loading CSV content']]);
      }
    } catch (error) {
      setCsvData([['Error loading CSV content']]);
    } finally {
      setCsvLoading(false);
    }
  };

  const previewFileClick = (file: SystemContextFile) => {
    setPreviewFile(file);
    setShowPreviewDialog(true);

    // If it's a markdown file, fetch the content for rendering
    if (file.content_type === 'text/markdown') {
      fetchMarkdownContent(file.filename);
    }
    // If it's a CSV file, fetch and parse the content for table rendering
    else if (file.content_type === 'text/csv') {
      fetchCsvContent(file.filename);
    }
  };

  const getPreviewUrl = (filename: string) => {
    return `${getBaseUrl()}/api/system-prompts/${agentName}/context/files/${encodeURIComponent(filename)}/preview`;
  };

  const isPreviewable = (file: SystemContextFile) => {
    const previewableTypes = [
      'text/plain',
      'text/csv',
      'text/markdown',
      'application/json',
      'image/jpeg',
      'image/png',
      'image/gif',
      'image/webp',
      'application/pdf', // PDF files can be previewed in browser
    ];
    return previewableTypes.includes(file.content_type);
  };

  const toggleFileSelection = async (filename: string, isActive: boolean) => {
    try {
      const response = await fetch(
        `${getBaseUrl()}/api/system-prompts/${agentName}/context/files/${encodeURIComponent(filename)}/selection`,
        {
          method: 'PUT',
          credentials: 'include',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({ is_active: isActive }),
        },
      );

      if (response.ok) {
        // Update local state immediately for better UX
        setFiles((prevFiles) =>
          prevFiles.map((file) =>
            file.filename === filename
              ? { ...file, is_active: isActive }
              : file,
          ),
        );

        const action = isActive ? 'activated' : 'deactivated';
        setSuccess(`File ${filename} ${action} successfully`);
      } else if (response.status === 403) {
        const errorData = await response.json();
        setError(
          errorData.detail ||
            "You don't have permission to update file selections for this tile",
        );
      } else {
        const errorData = await response.json();
        setError(errorData.detail || 'Failed to update file selection');
      }
    } catch (err) {
      setError('Failed to connect to server');
    }
  };

  const toggleAllFiles = async (selectAll: boolean) => {
    try {
      const selections: { [key: string]: boolean } = {};
      files.forEach((file) => {
        selections[file.filename] = selectAll;
      });

      const response = await fetch(
        `${getBaseUrl()}/api/system-prompts/${agentName}/context/files/selections`,
        {
          method: 'PUT',
          credentials: 'include',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({ selections }),
        },
      );

      if (response.ok) {
        // Update local state
        setFiles((prevFiles) =>
          prevFiles.map((file) => ({ ...file, is_active: selectAll })),
        );

        const action = selectAll ? 'activated' : 'deactivated';
        setSuccess(`All files ${action} successfully`);
      } else if (response.status === 403) {
        const errorData = await response.json();
        setError(
          errorData.detail ||
            "You don't have permission to update file selections for this tile",
        );
      } else {
        const errorData = await response.json();
        setError(errorData.detail || 'Failed to update file selections');
      }
    } catch (err) {
      setError('Failed to connect to server');
    }
  };

  const formatDate = (dateString: string): string => {
    return `${new Date(dateString).toLocaleDateString()} ${new Date(dateString).toLocaleTimeString()}`;
  };

  if (!isOpen) return null;

  return (
    <>
      {/* Main Modal */}
      <div className="fixed inset-0 bg-black bg-opacity-50 z-[9999] flex items-center justify-center">
        <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-xl w-full max-w-4xl max-h-[80vh] overflow-hidden">
          {/* Header */}
          <div className="flex items-center justify-between p-6 border-b border-gray-200 dark:border-gray-700">
            <div className="flex items-center gap-3">
              <IoDocument className="w-6 h-6 text-blue-600" />
              <div>
                <h2 className="text-xl font-semibold text-gray-900 dark:text-white">
                  System Context - {agentDisplayName}
                </h2>
                <p className="text-sm text-gray-500 dark:text-gray-400">
                  Upload files to provide additional context for this agent tile
                </p>
              </div>
            </div>
            <button
              onClick={onClose}
              className="p-2 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-lg transition-colors"
            >
              <IoClose className="w-5 h-5 text-gray-500" />
            </button>
          </div>

          {/* Content */}
          <div className="p-6 flex-1 overflow-y-auto max-h-[60vh]">
            {/* Upload Section - Only for admins */}
            {permissions?.can_edit_context && (
              <div className="mb-6">
                <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-3">
                  Upload Files
                </h3>

                {/* Drop Zone */}
                <div
                  className={`border-2 border-dashed rounded-lg p-6 text-center transition-colors ${
                    isDragging
                      ? 'border-blue-500 bg-blue-50 dark:bg-blue-900/20'
                      : 'border-gray-300 dark:border-gray-600'
                  }`}
                  onDragOver={handleDragOver}
                  onDragLeave={handleDragLeave}
                  onDrop={handleDrop}
                >
                  <IoCloudUpload className="w-12 h-12 text-gray-400 mx-auto mb-3" />
                  <p className="text-gray-600 dark:text-gray-400 mb-2">
                    Drag and drop files here, or{' '}
                    <button
                      onClick={() => fileInputRef.current?.click()}
                      className="text-blue-600 hover:text-blue-700 font-medium"
                    >
                      browse files
                    </button>
                  </p>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Supported: txt, csv, tsv, sql, ipynb, py, r, yaml, toml,
                    xml, json, md, pdf, docx, doc, images (max 10MB each)
                  </p>
                </div>

                {/* Selected Files */}
                {selectedFiles.length > 0 && (
                  <div className="mt-4">
                    <h4 className="text-sm font-medium text-gray-900 dark:text-white mb-2">
                      Selected Files ({selectedFiles.length})
                    </h4>
                    <div className="space-y-2">
                      {selectedFiles.map((file, index) => (
                        <div
                          key={index}
                          className="flex items-center justify-between p-3 bg-gray-50 dark:bg-gray-700 rounded-lg"
                        >
                          <div className="flex items-center gap-3">
                            <IoDocument className="w-4 h-4 text-gray-500" />
                            <div>
                              <p className="text-sm font-medium text-gray-900 dark:text-white">
                                {file.name}
                              </p>
                              <p className="text-xs text-gray-500 dark:text-gray-400">
                                {formatFileSize(file.size)}
                              </p>
                            </div>
                          </div>
                          <button
                            onClick={() => removeSelectedFile(index)}
                            className="p-1 hover:bg-gray-200 dark:hover:bg-gray-600 rounded"
                          >
                            <IoClose className="w-4 h-4 text-gray-500" />
                          </button>
                        </div>
                      ))}
                    </div>

                    <div className="mt-4 flex gap-3">
                      <button
                        onClick={handleUpload}
                        disabled={uploading}
                        className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:bg-gray-400 disabled:cursor-not-allowed flex items-center gap-2"
                      >
                        <IoCloudUpload className="w-4 h-4" />
                        {uploading ? 'Uploading...' : 'Upload Files'}
                      </button>
                      <button
                        onClick={() => setSelectedFiles([])}
                        className="px-4 py-2 bg-gray-200 text-gray-700 rounded-lg hover:bg-gray-300"
                      >
                        Clear All
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* Permission Notice for Non-Admins */}
            {!permissionsLoading && !permissions?.can_edit_context && (
              <div className="mb-4 p-3 bg-blue-50 border border-blue-200 rounded-lg">
                <div className="flex items-start gap-3">
                  <div className="flex-shrink-0">
                    <svg
                      className="w-5 h-5 text-blue-600 mt-0.5"
                      fill="currentColor"
                      viewBox="0 0 20 20"
                    >
                      <path
                        fillRule="evenodd"
                        d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7-4a1 1 0 11-2 0 1 1 0 012 0zM9 9a1 1 0 000 2v3a1 1 0 001 1h1a1 1 0 100-2v-3a1 1 0 00-1-1H9z"
                        clipRule="evenodd"
                      />
                    </svg>
                  </div>
                  <div>
                    <p className="text-sm text-blue-800 font-medium">
                      View-Only Access
                    </p>
                    <p className="text-sm text-blue-700 mt-1">
                      You can preview and download context files, but only
                      administrators can upload, delete, or modify file
                      selections.
                    </p>
                  </div>
                </div>
              </div>
            )}

            {/* Messages */}
            {error && (
              <div className="mb-4 p-3 bg-red-50 border border-red-200 rounded-lg flex items-start justify-between">
                <p className="text-sm text-red-700 whitespace-pre-line flex-1">
                  {error}
                </p>
                <button
                  onClick={() => {
                    setError('');
                    if (errorTimeoutRef.current) {
                      clearTimeout(errorTimeoutRef.current);
                      errorTimeoutRef.current = null;
                    }
                  }}
                  className="ml-3 p-1 hover:bg-red-100 rounded flex-shrink-0"
                  title="Dismiss"
                >
                  <IoClose className="w-4 h-4 text-red-500" />
                </button>
              </div>
            )}

            {success && (
              <div className="mb-4 p-3 bg-green-50 border border-green-200 rounded-lg flex items-start justify-between">
                <p className="text-sm text-green-700 flex-1">{success}</p>
                <button
                  onClick={() => {
                    setSuccess('');
                    if (successTimeoutRef.current) {
                      clearTimeout(successTimeoutRef.current);
                      successTimeoutRef.current = null;
                    }
                  }}
                  className="ml-3 p-1 hover:bg-green-100 rounded flex-shrink-0"
                  title="Dismiss"
                >
                  <IoClose className="w-4 h-4 text-green-500" />
                </button>
              </div>
            )}

            {/* Current Files */}
            <div>
              <div className="flex items-center justify-between mb-3">
                <h3 className="text-lg font-semibold text-gray-900 dark:text-white">
                  Current Files ({files.length})
                  {files.length > 0 && (
                    <span className="ml-2 text-sm font-normal text-gray-500">
                      ({files.filter((f) => f.is_active).length} active)
                    </span>
                  )}
                </h3>
                <div className="flex items-center gap-2">
                  {files.length > 0 && (
                    <>
                      {permissions?.can_edit_context && (
                        <>
                          <button
                            onClick={() => toggleAllFiles(true)}
                            disabled={files.every((f) => f.is_active)}
                            className="px-2 py-1 text-xs bg-green-100 hover:bg-green-200 text-green-700 rounded disabled:opacity-50 disabled:cursor-not-allowed"
                          >
                            Select All
                          </button>
                          <button
                            onClick={() => toggleAllFiles(false)}
                            disabled={files.every((f) => !f.is_active)}
                            className="px-2 py-1 text-xs bg-gray-100 hover:bg-gray-200 text-gray-700 rounded disabled:opacity-50 disabled:cursor-not-allowed"
                          >
                            Deselect All
                          </button>
                        </>
                      )}
                      <button
                        onClick={loadFiles}
                        disabled={loading}
                        className="px-3 py-1 text-sm bg-gray-100 hover:bg-gray-200 dark:bg-gray-700 dark:hover:bg-gray-600 rounded"
                      >
                        {loading ? 'Loading...' : 'Refresh'}
                      </button>
                    </>
                  )}
                </div>
              </div>

              {loading ? (
                <div className="flex items-center justify-center py-8">
                  <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600"></div>
                  <span className="ml-3 text-gray-600 dark:text-gray-400">
                    Loading files...
                  </span>
                </div>
              ) : files.length === 0 ? (
                <div className="text-center py-8">
                  <IoDocument className="w-12 h-12 text-gray-400 mx-auto mb-3" />
                  <p className="text-gray-600 dark:text-gray-400">
                    No files uploaded yet
                  </p>
                </div>
              ) : (
                <div className="space-y-2">
                  {files.map((file) => (
                    <div
                      key={file.filename}
                      className={`flex items-center justify-between p-3 border rounded-lg transition-all ${
                        file.is_active
                          ? 'border-green-200 bg-green-50/50 dark:border-green-700 dark:bg-green-900/20'
                          : 'border-gray-200 bg-gray-50/50 dark:border-gray-700 dark:bg-gray-800/50'
                      }`}
                    >
                      <div className="flex items-center gap-3">
                        {permissions?.can_edit_context && (
                          <label className="flex items-center cursor-pointer">
                            <input
                              type="checkbox"
                              checked={file.is_active}
                              onChange={(e) =>
                                toggleFileSelection(
                                  file.filename,
                                  e.target.checked,
                                )
                              }
                              className="w-4 h-4 text-green-600 border-gray-300 rounded focus:ring-green-500 focus:ring-2"
                            />
                          </label>
                        )}
                        <IoDocument
                          className={`w-5 h-5 ${file.is_active ? 'text-green-600' : 'text-gray-400'}`}
                        />
                        <div>
                          <div className="flex items-center gap-2">
                            <p
                              className={`text-sm font-medium ${file.is_active ? 'text-gray-900 dark:text-white' : 'text-gray-500 dark:text-gray-400'}`}
                            >
                              {file.filename}
                            </p>
                            {file.is_active && (
                              <span className="px-1.5 py-0.5 text-xs bg-green-100 text-green-700 rounded">
                                Active
                              </span>
                            )}
                          </div>
                          <p className="text-xs text-gray-500 dark:text-gray-400">
                            {formatFileSize(file.size_bytes)} •{' '}
                            {formatDate(file.last_modified)}
                          </p>
                        </div>
                      </div>
                      <div className="flex items-center gap-1">
                        {isPreviewable(file) && (
                          <button
                            onClick={() => previewFileClick(file)}
                            className="p-2 hover:bg-green-50 dark:hover:bg-green-900/20 rounded-lg transition-colors group"
                            title="Preview file"
                          >
                            <IoEye className="w-4 h-4 text-gray-400 group-hover:text-green-600" />
                          </button>
                        )}
                        <button
                          onClick={() => downloadFile(file.filename)}
                          className="p-2 hover:bg-blue-50 dark:hover:bg-blue-900/20 rounded-lg transition-colors group"
                          title="Download file"
                        >
                          <IoDownload className="w-4 h-4 text-gray-400 group-hover:text-blue-600" />
                        </button>
                        {permissions?.can_edit_context && (
                          <button
                            onClick={() => deleteFile(file.filename)}
                            className="p-2 hover:bg-red-50 dark:hover:bg-red-900/20 rounded-lg transition-colors group"
                            title="Delete file"
                          >
                            <IoTrash className="w-4 h-4 text-gray-400 group-hover:text-red-600" />
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Hidden file input */}
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept=".txt,.csv,.tsv,.md,.pdf,.json,.sql,.ipynb,.py,.r,.R,.yaml,.yml,.toml,.xml,.docx,.doc,.jpg,.jpeg,.png,.gif,.webp"
            onChange={handleFileInputChange}
            className="hidden"
          />
        </div>
      </div>

      {/* Conflict Resolution Dialog */}
      {showConflictDialog && (
        <div className="fixed inset-0 bg-black bg-opacity-50 z-[10000] flex items-center justify-center">
          <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-xl w-full max-w-2xl">
            <div className="p-6 border-b border-gray-200 dark:border-gray-700">
              <div className="flex items-center gap-3">
                <IoWarning className="w-6 h-6 text-yellow-600" />
                <h3 className="text-lg font-semibold text-gray-900 dark:text-white">
                  File Conflicts Detected
                </h3>
              </div>
              <p className="text-sm text-gray-600 dark:text-gray-400 mt-2">
                Some files already exist. Choose an action for each file:
              </p>
            </div>

            <div className="p-6 max-h-96 overflow-y-auto">
              <div className="space-y-4">
                {conflicts.map((conflict, index) => (
                  <div
                    key={index}
                    className="border border-gray-200 dark:border-gray-700 rounded-lg p-4"
                  >
                    <div className="flex items-center justify-between mb-3">
                      <h4 className="font-medium text-gray-900 dark:text-white">
                        {conflict.file.name}
                      </h4>
                      <span className="text-xs text-gray-500 dark:text-gray-400">
                        New: {formatFileSize(conflict.file.size)} | Existing:{' '}
                        {formatFileSize(conflict.existingFile.size_bytes)}
                      </span>
                    </div>

                    <div className="flex gap-2">
                      <button
                        onClick={() => updateConflictAction(index, 'overwrite')}
                        className={`flex-1 px-3 py-2 rounded-lg text-sm font-medium ${
                          conflict.action === 'overwrite'
                            ? 'bg-yellow-100 text-yellow-800 border border-yellow-300'
                            : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
                        }`}
                      >
                        🔄 Overwrite
                      </button>
                      <button
                        onClick={() => updateConflictAction(index, 'skip')}
                        className={`flex-1 px-3 py-2 rounded-lg text-sm font-medium ${
                          conflict.action === 'skip'
                            ? 'bg-blue-100 text-blue-800 border border-blue-300'
                            : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
                        }`}
                      >
                        ⏭️ Skip
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="p-6 border-t border-gray-200 dark:border-gray-700 flex justify-end gap-3">
              <button
                onClick={() => {
                  setShowConflictDialog(false);
                  setConflicts([]);
                }}
                className="px-4 py-2 text-gray-600 hover:text-gray-800 dark:text-gray-400 dark:hover:text-gray-200"
              >
                Cancel
              </button>
              <button
                onClick={handleConflictResolution}
                disabled={conflicts.some((c) => c.action === null)}
                className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:bg-gray-400 disabled:cursor-not-allowed flex items-center gap-2"
              >
                <IoCheckmark className="w-4 h-4" />
                Apply Actions
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Preview Dialog */}
      {showPreviewDialog && previewFile && (
        <div className="fixed inset-0 bg-black bg-opacity-50 z-[10000] flex items-center justify-center">
          <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-xl w-full max-w-4xl max-h-[90vh] overflow-hidden">
            <div className="p-6 border-b border-gray-200 dark:border-gray-700">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <IoEye className="w-6 h-6 text-green-600" />
                  <div>
                    <h3 className="text-lg font-semibold text-gray-900 dark:text-white">
                      Preview: {previewFile.filename}
                    </h3>
                    <p className="text-sm text-gray-600 dark:text-gray-400">
                      {formatFileSize(previewFile.size_bytes)} •{' '}
                      {previewFile.content_type}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => downloadFile(previewFile.filename)}
                    className="p-2 hover:bg-blue-50 dark:hover:bg-blue-900/20 rounded-lg transition-colors group"
                    title="Download file"
                  >
                    <IoDownload className="w-4 h-4 text-gray-400 group-hover:text-blue-600" />
                  </button>
                  <button
                    onClick={() => {
                      setShowPreviewDialog(false);
                      setPreviewFile(null);
                      setMarkdownContent('');
                      setMarkdownLoading(false);
                      setCsvData([]);
                      setCsvLoading(false);
                    }}
                    className="p-2 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-lg transition-colors"
                  >
                    <IoClose className="w-5 h-5 text-gray-500" />
                  </button>
                </div>
              </div>
            </div>

            <div className="p-6 flex-1 overflow-y-auto max-h-[70vh]">
              {previewFile.content_type.startsWith('image/') ? (
                <div className="flex justify-center">
                  <img
                    src={getPreviewUrl(previewFile.filename)}
                    alt={previewFile.filename}
                    className="max-w-full max-h-full object-contain rounded-lg"
                  />
                </div>
              ) : previewFile.content_type === 'application/pdf' ? (
                <div className="bg-gray-50 dark:bg-gray-900 rounded-lg p-4 overflow-auto">
                  <iframe
                    src={getPreviewUrl(previewFile.filename)}
                    className="w-full h-[600px] border-none"
                    title={`PDF Preview of ${previewFile.filename}`}
                  />
                </div>
              ) : previewFile.content_type === 'text/markdown' ? (
                <div className="bg-white dark:bg-gray-900 rounded-lg p-6 overflow-auto">
                  {markdownLoading ? (
                    <div className="flex items-center justify-center py-8">
                      <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600"></div>
                      <span className="ml-3 text-gray-600 dark:text-gray-400">
                        Loading markdown...
                      </span>
                    </div>
                  ) : (
                    <div className="prose prose-base max-w-none text-gray-700 dark:text-gray-300 prose-gray dark:prose-invert">
                      <ReactMarkdown
                        remarkPlugins={[remarkGfm]}
                        rehypePlugins={[rehypeRaw]}
                        components={{
                          p: ({ children }) => (
                            <p className="mb-4 leading-relaxed">{children}</p>
                          ),
                          ol: ({ children }) => (
                            <ol className="mb-4 ml-6 list-decimal space-y-2">
                              {children}
                            </ol>
                          ),
                          ul: ({ children }) => (
                            <ul className="mb-4 ml-6 list-disc space-y-2">
                              {children}
                            </ul>
                          ),
                          li: ({ children }) => (
                            <li className="leading-relaxed">{children}</li>
                          ),
                          h1: ({ children }) => (
                            <h1 className="text-2xl font-bold mb-4 mt-6 text-gray-900 dark:text-gray-100">
                              {children}
                            </h1>
                          ),
                          h2: ({ children }) => (
                            <h2 className="text-xl font-bold mb-3 mt-5 text-gray-900 dark:text-gray-100">
                              {children}
                            </h2>
                          ),
                          h3: ({ children }) => (
                            <h3 className="text-lg font-bold mb-3 mt-4 text-gray-900 dark:text-gray-100">
                              {children}
                            </h3>
                          ),
                          h4: ({ children }) => (
                            <h4 className="text-base font-bold mb-2 mt-3 text-gray-900 dark:text-gray-100">
                              {children}
                            </h4>
                          ),
                          h5: ({ children }) => (
                            <h5 className="text-sm font-bold mb-2 mt-3 text-gray-900 dark:text-gray-100">
                              {children}
                            </h5>
                          ),
                          h6: ({ children }) => (
                            <h6 className="text-sm font-bold mb-2 mt-3 text-gray-900 dark:text-gray-100">
                              {children}
                            </h6>
                          ),
                          code: ({ children }) => (
                            <code className="bg-gray-200 dark:bg-gray-700 px-2 py-1 rounded text-sm font-mono">
                              {children}
                            </code>
                          ),
                          pre: ({ children }) => (
                            <pre className="bg-gray-200 dark:bg-gray-700 p-4 rounded mb-4 overflow-x-auto text-sm font-mono">
                              {children}
                            </pre>
                          ),
                          blockquote: ({ children }) => (
                            <blockquote className="border-l-4 border-gray-300 dark:border-gray-600 pl-4 italic mb-4 text-gray-600 dark:text-gray-400">
                              {children}
                            </blockquote>
                          ),
                          strong: ({ children }) => (
                            <strong className="font-bold text-gray-900 dark:text-gray-100">
                              {children}
                            </strong>
                          ),
                          em: ({ children }) => (
                            <em className="italic text-gray-800 dark:text-gray-200">
                              {children}
                            </em>
                          ),
                          a: ({ children, href }) => (
                            <a
                              href={href}
                              className="text-blue-600 dark:text-blue-400 hover:underline"
                              target="_blank"
                              rel="noopener noreferrer"
                            >
                              {children}
                            </a>
                          ),
                        }}
                      >
                        {markdownContent}
                      </ReactMarkdown>
                    </div>
                  )}
                </div>
              ) : previewFile.content_type === 'text/csv' ? (
                <div className="bg-white dark:bg-gray-900 rounded-lg p-6 overflow-auto">
                  {csvLoading ? (
                    <div className="flex items-center justify-center py-8">
                      <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600"></div>
                      <span className="ml-3 text-gray-600 dark:text-gray-400">
                        Loading CSV data...
                      </span>
                    </div>
                  ) : csvData.length > 0 ? (
                    <div className="overflow-x-auto">
                      <table className="min-w-full border-collapse border border-gray-300 dark:border-gray-600">
                        <thead>
                          <tr className="bg-gray-50 dark:bg-gray-800">
                            {csvData[0]?.map((header, index) => (
                              <th
                                key={index}
                                className="border border-gray-300 dark:border-gray-600 px-4 py-2 text-left text-sm font-medium text-gray-900 dark:text-gray-100"
                              >
                                {header}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {csvData.slice(1).map((row, rowIndex) => (
                            <tr
                              key={rowIndex}
                              className={
                                rowIndex % 2 === 0
                                  ? 'bg-white dark:bg-gray-900'
                                  : 'bg-gray-50 dark:bg-gray-800'
                              }
                            >
                              {row.map((cell, cellIndex) => (
                                <td
                                  key={cellIndex}
                                  className="border border-gray-300 dark:border-gray-600 px-4 py-2 text-sm text-gray-700 dark:text-gray-300"
                                >
                                  {cell}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                      {csvData.length > 1 && (
                        <div className="mt-4 text-sm text-gray-500 dark:text-gray-400">
                          Showing {csvData.length - 1} rows ×{' '}
                          {csvData[0]?.length || 0} columns
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="text-center py-8">
                      <IoDocument className="w-12 h-12 text-gray-400 mx-auto mb-3" />
                      <p className="text-gray-600 dark:text-gray-400">
                        No CSV data found
                      </p>
                    </div>
                  )}
                </div>
              ) : previewFile.content_type.startsWith('text/') ||
                previewFile.content_type === 'application/json' ? (
                <div className="bg-gray-50 dark:bg-gray-900 rounded-lg p-4 overflow-auto">
                  <iframe
                    src={getPreviewUrl(previewFile.filename)}
                    className="w-full h-96 border-none"
                    title={`Preview of ${previewFile.filename}`}
                  />
                </div>
              ) : (
                <div className="text-center py-8">
                  <IoDocument className="w-12 h-12 text-gray-400 mx-auto mb-3" />
                  <p className="text-gray-600 dark:text-gray-400 mb-4">
                    Preview not available for this file type
                  </p>
                  <button
                    onClick={() => downloadFile(previewFile.filename)}
                    className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 flex items-center gap-2 mx-auto"
                  >
                    <IoDownload className="w-4 h-4" />
                    Download File
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </>
  );
}

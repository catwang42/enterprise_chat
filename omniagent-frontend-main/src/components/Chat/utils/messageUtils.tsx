/* eslint-disable no-cond-assign, no-plusplus, react-hooks/rules-of-hooks */
import React, { useState, useRef } from 'react';

import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkGemoji from 'remark-gemoji';
import rehypeRaw from 'rehype-raw';
import { IoDownloadOutline } from 'react-icons/io5';
import { getBaseUrl } from '@src/helpers/utilsHelper';
import {
  Message,
  MessageVote,
  convertSandboxPathToBackendUrl,
  formatTime,
  MessageTypeDetector,
  TextProcessor,
  ThinkingProcessor,
  ToolProcessor,
} from '../../../types/chat';
import ExportButton from '../ExportButton';
import { shouldShowExport } from './exportUtils';

// Preprocess markdown to normalize list spacing
// Removes blank lines between list items to create "tight" lists without <p> wrappers
const normalizeMarkdownLists = (markdown: string): string => {
  if (!markdown) return markdown;

  // Split into lines
  const lines = markdown.split('\n');
  const result: string[] = [];

  for (let i = 0; i < lines.length; i++) {
    const currentLine = lines[i];
    const nextLine = lines[i + 1];
    const prevLine = result[result.length - 1];

    // Check if adjacent lines are list items (starts with -, *, +, or number.)
    const nextIsListItem = nextLine && /^(\s*[-*+]|\s*\d+\.)\s/.test(nextLine);
    const prevIsListItem = prevLine && /^(\s*[-*+]|\s*\d+\.)\s/.test(prevLine);

    // Only add the line if it's NOT a blank line between list items
    const isBlankLineBetweenListItems =
      currentLine.trim() === '' && prevIsListItem && nextIsListItem;
    if (!isBlankLineBetweenListItems) {
      result.push(currentLine);
    }
  }

  return result.join('\n');
};

// Helper function to get API URL
const getApiUrl = (endpoint: string): string => {
  const baseUrl = getBaseUrl();
  if (baseUrl) {
    return `${baseUrl}${endpoint}`;
  }
  return endpoint; // Fallback for local development
};

// Helper: normalise image src coming from backend/tool responses
// Ensures relative paths like "/api/plots/..." are routed to the analytics backend
const normalizeImageSrc = (src: string): string => {
  if (!src) return src;

  // Keep absolute URLs and data URIs as-is
  if (/^https?:\/\//i.test(src) || src.startsWith('data:')) {
    return src;
  }

  // Route proxy image paths through the backend API host
  // This includes /api/plots URLs with s3_url parameters - let the backend handle S3 authentication
  if (src.startsWith('/api/')) {
    return getApiUrl(src);
  }

  // Legacy "/plots/..." paths – mirror Next.js rewrite to "/api/plots/..."
  if (src.startsWith('/plots/')) {
    return getApiUrl(`/api${src}`);
  }

  return src;
};

// Copy button component
const CopyButton: React.FC<{
  text: string;
  messageId: string;
  size?: 'sm' | 'md';
  title?: string;
}> = ({ text, messageId, size = 'md', title }) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    const success = await copyToClipboard(text);
    if (success) {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000); // Reset after 2 seconds
    }
  };

  const iconSize = size === 'sm' ? 'h-3 w-3' : 'h-4 w-4';
  const buttonSize = size === 'sm' ? 'p-1' : 'p-1';

  return (
    <div className="relative">
      <button
        onClick={handleCopy}
        className={`${buttonSize} rounded-full transition-colors text-gray-400 hover:text-gray-600 dark:text-gray-500 dark:hover:text-gray-400`}
        title={title || (copied ? 'Copied!' : 'Copy message')}
      >
        {copied ? (
          <svg
            xmlns="http://www.w3.org/2000/svg"
            className={`${iconSize} text-green-500`}
            viewBox="0 0 20 20"
            fill="currentColor"
          >
            <path
              fillRule="evenodd"
              d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z"
              clipRule="evenodd"
            />
          </svg>
        ) : (
          <svg
            xmlns="http://www.w3.org/2000/svg"
            className={iconSize}
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            strokeWidth={2}
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z"
            />
          </svg>
        )}
      </button>
      {copied && (
        <div className="absolute -top-8 left-1/2 transform -translate-x-1/2 bg-gray-800 text-white text-xs px-2 py-1 rounded-md whitespace-nowrap z-10">
          Copied!
        </div>
      )}
    </div>
  );
};

// Enhanced table component with copy functionality
const CopyableTable: React.FC<{
  children: React.ReactNode;
  isUser?: boolean;
  tableRef?: React.RefObject<HTMLTableElement>;
  appName?: string; // Add app name context
}> = ({ children, isUser = false, tableRef, appName }) => {
  const tableElementRef = useRef<HTMLTableElement>(null);
  const actualRef = tableRef || tableElementRef;
  const [copied, setCopied] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [exported, setExported] = useState(false);

  const extractTableData = () => {
    const table = actualRef.current;
    if (!table) return '';

    const rows = Array.from(table.rows);
    return rows
      .map((row) =>
        Array.from(row.cells)
          .map((cell) => cell.textContent?.trim() || '')
          .join('\t'),
      )
      .join('\n');
  };

  const handleTableCopy = async () => {
    const tableData = extractTableData();
    const success = await copyToClipboard(tableData);
    if (success) {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  const extractTableDataAsJson = () => {
    const table = actualRef.current;
    if (!table) return [];

    const rows = Array.from(table.rows);
    if (rows.length < 2) return [];

    // Get headers from first row
    const headers = Array.from(rows[0].cells).map(
      (cell) => cell.textContent?.trim() || '',
    );

    // Convert data rows to objects
    return rows.slice(1).map((row) => {
      const rowData: { [key: string]: string } = {};
      Array.from(row.cells).forEach((cell, index) => {
        if (headers[index]) {
          rowData[headers[index]] = cell.textContent?.trim() || '';
        }
      });
      return rowData;
    });
  };

  const handleTableExport = async () => {
    if (exporting) return;

    setExporting(true);
    try {
      const jsonData = extractTableDataAsJson();
      if (jsonData.length === 0) {
        alert('No table data to export');
        return;
      }

      // Generate unique filename with app context, timestamp, and user info
      const generateFilename = () => {
        // High precision timestamp with seconds and milliseconds
        const now = new Date();
        const timestamp = now
          .toISOString()
          .slice(0, 19) // Get YYYY-MM-DDTHH:mm:ss
          .replace(/[:-]/g, '') // Remove colons and hyphens
          .replace('T', '_'); // Replace T with underscore
        const milliseconds = now.getMilliseconds().toString().padStart(3, '0');

        // Sanitize app name
        const sanitizedAppName = appName
          ? appName
              .toLowerCase()
              .replace(/[^a-z0-9]/g, '_')
              .replace(/_+/g, '_')
              .replace(/^_|_$/g, '')
          : 'table';

        // Add random suffix for extra uniqueness (4 characters)
        const randomSuffix = Math.random().toString(36).substring(2, 6);

        return `${sanitizedAppName}_export_${timestamp}${milliseconds}_${randomSuffix}.csv`;
      };

      const response = await fetch(getApiUrl('/api/user-files/create-csv'), {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        credentials: 'include',
        body: JSON.stringify({
          data: jsonData,
          filename: generateFilename(),
          source_context: {
            export_method: 'table_export',
            app_name: appName || 'Unknown',
            table_rows: jsonData.length,
            table_columns: Object.keys(jsonData[0] || {}).length,
            exported_at: new Date().toISOString(),
          },
        }),
      });

      if (!response.ok) {
        throw new Error(`Export failed: ${response.statusText}`);
      }

      const result = await response.json();

      // Show success and open popup window to download
      setExported(true);
      setTimeout(() => setExported(false), 3000);

      const shareUrl = `${window.location.origin}${result.shareable_url}`;

      // Open popup window for download
      const popup = window.open(
        shareUrl,
        '_blank',
        'width=800,height=600,scrollbars=yes,resizable=yes,toolbar=no,location=no,menubar=no',
      );

      // Also copy to clipboard as backup
      try {
        await navigator.clipboard.writeText(shareUrl);
      } catch (err) {
        console.log('Could not copy to clipboard:', err);
      }
    } catch (error: any) {
      console.error('Export failed:', error);
      alert(`Export failed: ${error.message}`);
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="relative group mb-4">
      <div className="overflow-x-auto">
        <table
          ref={actualRef}
          className={`min-w-full border-collapse border ${
            isUser
              ? 'border-white/50 dark:border-gray-400/50'
              : 'border-gray-300 dark:border-gray-600'
          }`}
        >
          {children}
        </table>
      </div>
      <div className="absolute top-2 right-2 opacity-0 group-hover:opacity-100 transition-opacity">
        <div className="flex items-center gap-1 bg-white dark:bg-gray-800 rounded-full shadow-md p-1">
          {/* Copy Button */}
          <button
            onClick={handleTableCopy}
            className="p-1 rounded-full transition-colors text-gray-400 hover:text-gray-600 dark:text-gray-500 dark:hover:text-gray-400"
            title={copied ? 'Copied!' : 'Copy table data'}
          >
            {copied ? (
              <svg
                xmlns="http://www.w3.org/2000/svg"
                className="h-3 w-3 text-green-500"
                viewBox="0 0 20 20"
                fill="currentColor"
              >
                <path
                  fillRule="evenodd"
                  d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z"
                  clipRule="evenodd"
                />
              </svg>
            ) : (
              <svg
                xmlns="http://www.w3.org/2000/svg"
                className="h-3 w-3"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
                strokeWidth={2}
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z"
                />
              </svg>
            )}
          </button>

          {/* Export Button */}
          <button
            onClick={handleTableExport}
            disabled={exporting}
            className="p-1 rounded-full transition-colors text-gray-400 hover:text-gray-600 dark:text-gray-500 dark:hover:text-gray-400 disabled:opacity-50"
            title={
              exported
                ? 'Exported! Link copied to clipboard'
                : exporting
                  ? 'Exporting...'
                  : 'Export table as CSV'
            }
          >
            {exported ? (
              <svg
                xmlns="http://www.w3.org/2000/svg"
                className="h-3 w-3 text-green-500"
                viewBox="0 0 20 20"
                fill="currentColor"
              >
                <path
                  fillRule="evenodd"
                  d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z"
                  clipRule="evenodd"
                />
              </svg>
            ) : exporting ? (
              <svg
                className="animate-spin h-3 w-3"
                xmlns="http://www.w3.org/2000/svg"
                fill="none"
                viewBox="0 0 24 24"
              >
                <circle
                  className="opacity-25"
                  cx="12"
                  cy="12"
                  r="10"
                  stroke="currentColor"
                  strokeWidth="4"
                ></circle>
                <path
                  className="opacity-75"
                  fill="currentColor"
                  d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
                ></path>
              </svg>
            ) : (
              <IoDownloadOutline className="h-3 w-3" />
            )}
          </button>
        </div>

        {/* Tooltips */}
        {copied && (
          <div className="absolute -top-8 left-4 transform -translate-x-1/2 bg-gray-800 text-white text-xs px-2 py-1 rounded-md whitespace-nowrap z-10">
            Copied!
          </div>
        )}
        {exported && (
          <div className="absolute -top-8 right-4 transform translate-x-1/2 bg-gray-800 text-white text-xs px-2 py-1 rounded-md whitespace-nowrap z-10">
            Exported! Link copied
          </div>
        )}
      </div>
    </div>
  );
};

// Enhanced code block component with copy functionality
const CopyableCodeBlock: React.FC<{
  children: React.ReactNode;
  isUser?: boolean;
}> = ({ children, isUser = false }) => {
  const codeRef = useRef<HTMLPreElement>(null);
  const [copied, setCopied] = useState(false);

  const extractCodeText = () => {
    const codeElement = codeRef.current;
    if (!codeElement) return '';
    return codeElement.textContent || '';
  };

  const handleCodeCopy = async () => {
    const codeData = extractCodeText();
    const success = await copyToClipboard(codeData);
    if (success) {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  return (
    <div className="relative group">
      <pre
        ref={codeRef}
        className={`px-4 py-3 rounded-xl text-xs font-mono whitespace-pre-wrap overflow-x-auto mb-3 leading-relaxed ${
          isUser
            ? 'bg-white/20 text-white/90'
            : 'bg-gray-200 dark:bg-gray-700 text-gray-800 dark:text-gray-200'
        }`}
      >
        {children}
      </pre>
      <div className="absolute top-2 right-2 opacity-0 group-hover:opacity-100 transition-opacity bg-white dark:bg-gray-800 rounded-full shadow-md">
        <button
          onClick={handleCodeCopy}
          className="p-1 rounded-full transition-colors text-gray-400 hover:text-gray-600 dark:text-gray-500 dark:hover:text-gray-400"
          title={copied ? 'Copied!' : 'Copy code'}
        >
          {copied ? (
            <svg
              xmlns="http://www.w3.org/2000/svg"
              className="h-3 w-3 text-green-500"
              viewBox="0 0 20 20"
              fill="currentColor"
            >
              <path
                fillRule="evenodd"
                d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z"
                clipRule="evenodd"
              />
            </svg>
          ) : (
            <svg
              xmlns="http://www.w3.org/2000/svg"
              className="h-3 w-3"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
              strokeWidth={2}
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z"
              />
            </svg>
          )}
        </button>
        {copied && (
          <div className="absolute -top-8 left-1/2 transform -translate-x-1/2 bg-gray-800 text-white text-xs px-2 py-1 rounded-md whitespace-nowrap z-10">
            Copied!
          </div>
        )}
      </div>
    </div>
  );
};

// Enhanced inline code component with copy functionality
const CopyableInlineCode: React.FC<{
  children: React.ReactNode;
  isUser?: boolean;
}> = ({ children, isUser = false }) => {
  const codeRef = useRef<HTMLElement>(null);
  const [copied, setCopied] = useState(false);

  const extractCodeText = () => {
    const codeElement = codeRef.current;
    if (!codeElement) return '';
    return codeElement.textContent || '';
  };

  const handleInlineCodeCopy = async () => {
    const codeData = extractCodeText();
    const success = await copyToClipboard(codeData);
    if (success) {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  return (
    <span className="relative group inline-block">
      <code
        ref={codeRef}
        className={`px-2 py-1 rounded-lg text-xs font-mono leading-relaxed ${
          isUser
            ? 'bg-white/20 text-white/90'
            : 'bg-gray-200 dark:bg-gray-700 text-gray-800 dark:text-gray-200'
        }`}
      >
        {children}
      </code>
      <span className="absolute -top-6 -right-6 opacity-0 group-hover:opacity-100 transition-opacity bg-white dark:bg-gray-800 rounded-full shadow-md z-10">
        <button
          onClick={handleInlineCodeCopy}
          className="p-1 rounded-full transition-colors text-gray-400 hover:text-gray-600 dark:text-gray-500 dark:hover:text-gray-400"
          title={copied ? 'Copied!' : 'Copy code'}
        >
          {copied ? (
            <svg
              xmlns="http://www.w3.org/2000/svg"
              className="h-3 w-3 text-green-500"
              viewBox="0 0 20 20"
              fill="currentColor"
            >
              <path
                fillRule="evenodd"
                d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z"
                clipRule="evenodd"
              />
            </svg>
          ) : (
            <svg
              xmlns="http://www.w3.org/2000/svg"
              className="h-3 w-3"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
              strokeWidth={2}
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2 2v8a2 2 0 002 2z"
              />
            </svg>
          )}
        </button>
        {copied && (
          <div className="absolute -top-8 left-1/2 transform -translate-x-1/2 bg-gray-800 text-white text-xs px-2 py-1 rounded-md whitespace-nowrap z-10">
            Copied!
          </div>
        )}
      </span>
    </span>
  );
};

// Enhanced blockquote component with copy functionality
const CopyableBlockquote: React.FC<{
  children: React.ReactNode;
  isUser?: boolean;
}> = ({ children, isUser = false }) => {
  const quoteRef = useRef<HTMLQuoteElement>(null);
  const [copied, setCopied] = useState(false);

  const extractQuoteText = () => {
    const quoteElement = quoteRef.current;
    if (!quoteElement) return '';
    return quoteElement.textContent || '';
  };

  const handleQuoteCopy = async () => {
    const quoteData = extractQuoteText();
    const success = await copyToClipboard(quoteData);
    if (success) {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  return (
    <div className="relative group">
      <blockquote
        ref={quoteRef}
        className={`border-l-4 pl-4 italic rounded-r-lg py-2 mb-3 ${
          isUser
            ? 'border-green-300 bg-white/10'
            : 'border-[#00B14F] bg-green-50 dark:bg-green-900/20'
        }`}
      >
        {children}
      </blockquote>
      <div className="absolute top-2 right-2 opacity-0 group-hover:opacity-100 transition-opacity bg-white dark:bg-gray-800 rounded-full shadow-md">
        <button
          onClick={handleQuoteCopy}
          className="p-1 rounded-full transition-colors text-gray-400 hover:text-gray-600 dark:text-gray-500 dark:hover:text-gray-400"
          title={copied ? 'Copied!' : 'Copy quote'}
        >
          {copied ? (
            <svg
              xmlns="http://www.w3.org/2000/svg"
              className="h-3 w-3 text-green-500"
              viewBox="0 0 20 20"
              fill="currentColor"
            >
              <path
                fillRule="evenodd"
                d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z"
                clipRule="evenodd"
              />
            </svg>
          ) : (
            <svg
              xmlns="http://www.w3.org/2000/svg"
              className="h-3 w-3"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
              strokeWidth={2}
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2 2v8a2 2 0 002 2z"
              />
            </svg>
          )}
        </button>
        {copied && (
          <div className="absolute -top-8 left-1/2 transform -translate-x-1/2 bg-gray-800 text-white text-xs px-2 py-1 rounded-md whitespace-nowrap z-10">
            Copied!
          </div>
        )}
      </div>
    </div>
  );
};

// Summarization collapsible component
interface SummarizationCollapsibleProps {
  messagesCount: number;
  tokensBefore: number;
  tokensAfter?: number;
  summaryContent: string;
  status: 'in_progress' | 'completed';
  timestamp: Date;
}

export function SummarizationCollapsible({
  messagesCount,
  tokensBefore,
  tokensAfter,
  summaryContent,
  status,
  timestamp,
}: SummarizationCollapsibleProps) {
  const [isExpanded, setIsExpanded] = useState(false);

  // Format token count with k suffix
  const formatTokens = (tokens: number): string => {
    if (!tokens || tokens === 0) return '0';
    if (tokens >= 1000) {
      return `${(tokens / 1000).toFixed(1)}k`;
    }
    return tokens.toString();
  };

  const isInProgress = status === 'in_progress';
  const isCompleted =
    status === 'completed' && tokensAfter !== undefined && tokensAfter > 0;

  return (
    <div className="my-2">
      <button
        onClick={() => isCompleted && setIsExpanded(!isExpanded)}
        disabled={isInProgress}
        className={`flex items-center gap-3 w-full text-left px-4 py-3 rounded-lg border transition-all duration-200 ${
          isInProgress
            ? 'bg-blue-50 dark:bg-blue-900/20 border-blue-200 dark:border-blue-800 cursor-wait'
            : 'bg-blue-50 dark:bg-blue-900/20 border-blue-200 dark:border-blue-800 hover:bg-blue-100 dark:hover:bg-blue-900/30 hover:shadow-sm cursor-pointer'
        }`}
      >
        {/* Status icon */}
        <span className="flex-shrink-0">
          {isInProgress && (
            <svg
              className="animate-spin h-5 w-5 text-blue-600 dark:text-blue-400"
              xmlns="http://www.w3.org/2000/svg"
              fill="none"
              viewBox="0 0 24 24"
            >
              <circle
                className="opacity-25"
                cx="12"
                cy="12"
                r="10"
                stroke="currentColor"
                strokeWidth="4"
              ></circle>
              <path
                className="opacity-75"
                fill="currentColor"
                d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
              ></path>
            </svg>
          )}
          {isCompleted && (
            <span
              className={`transform transition-transform duration-200 ${isExpanded ? 'rotate-90' : ''} text-blue-600 dark:text-blue-400 font-bold text-sm`}
            >
              ▶
            </span>
          )}
        </span>

        {/* Main content */}
        <div className="flex items-center gap-3 flex-1 min-w-0">
          <span className="text-lg" title="Summary">
            📝
          </span>
          <span className="font-semibold text-blue-700 dark:text-blue-300">
            {isInProgress ? 'Optimizing context...' : 'Summarized conversation'}
          </span>
        </div>

        {/* Metadata badges */}
        <div className="flex items-center gap-2 flex-shrink-0">
          {/* Message count badge */}
          {messagesCount > 0 && (
            <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-blue-100 dark:bg-blue-900/40 border border-blue-200 dark:border-blue-800">
              <span className="text-xs font-medium text-blue-700 dark:text-blue-300">
                {messagesCount}
              </span>
              <span className="text-xs text-blue-600 dark:text-blue-400">
                msg{messagesCount !== 1 ? 's' : ''}
              </span>
            </div>
          )}

          {/* Token count badge */}
          {tokensBefore > 0 && (
            <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-blue-100 dark:bg-blue-900/40 border border-blue-200 dark:border-blue-800">
              <span className="text-xs font-medium text-blue-700 dark:text-blue-300">
                {formatTokens(tokensBefore)}
              </span>
              <span className="text-xs text-blue-600 dark:text-blue-400">
                tokens
              </span>
            </div>
          )}

          {/* Completion status */}
          {isCompleted && (
            <div className="flex items-center gap-1">
              <span className="text-green-500 dark:text-green-400">✓</span>
              <span className="text-xs text-green-500 dark:text-green-400">
                completed
              </span>
            </div>
          )}
        </div>
      </button>

      {isCompleted && isExpanded && summaryContent && (
        <div className="mt-2 p-4 rounded-lg border max-h-96 overflow-y-auto bg-blue-50/50 dark:bg-blue-900/10 border-blue-200 dark:border-blue-800">
          <div className="text-sm space-y-4">
            {/* Summary Content */}
            <div>
              <div className="flex items-center gap-2 mb-3">
                <div className="h-px flex-1 bg-blue-200 dark:bg-blue-800"></div>
                <span className="text-xs font-semibold uppercase tracking-wider text-blue-700 dark:text-blue-300">
                  Summary
                </span>
                <div className="h-px flex-1 bg-blue-200 dark:bg-blue-800"></div>
              </div>
              <div className="markdown-content prose prose-sm dark:prose-invert max-w-none text-gray-800 dark:text-gray-200">
                <ReactMarkdown
                  remarkPlugins={[remarkGfm, remarkGemoji]}
                  rehypePlugins={[rehypeRaw]}
                >
                  {normalizeMarkdownLists(summaryContent)}
                </ReactMarkdown>
              </div>
            </div>

            {/* Token Reduction Stats */}
            {isCompleted && (
              <div className="pt-3 border-t border-blue-200 dark:border-blue-800">
                <div className="flex items-center justify-between text-xs">
                  <div className="flex items-center gap-4">
                    <div className="flex items-center gap-1.5">
                      <span className="text-gray-500 dark:text-gray-400">
                        Before:
                      </span>
                      <span className="font-semibold text-gray-700 dark:text-gray-300">
                        {formatTokens(tokensBefore)} tokens
                      </span>
                    </div>
                    <span className="text-gray-400 dark:text-gray-600">→</span>
                    <div className="flex items-center gap-1.5">
                      <span className="text-gray-500 dark:text-gray-400">
                        After:
                      </span>
                      <span className="font-semibold text-gray-700 dark:text-gray-300">
                        {formatTokens(tokensAfter)} tokens
                      </span>
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5 px-2 py-1 rounded bg-blue-100 dark:bg-blue-900/40">
                    <span className="text-blue-600 dark:text-blue-400 font-medium">
                      ↓ {formatTokens(tokensBefore - tokensAfter)}
                    </span>
                    <span className="text-blue-600 dark:text-blue-400">
                      (
                      {(
                        ((tokensBefore - tokensAfter) / tokensBefore) *
                        100
                      ).toFixed(1)}
                      %)
                    </span>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

// Tool collapsible components (moved from ChatUtils.tsx)
interface CombinedToolCollapsibleProps {
  toolName: string;
  args: any;
  status?: string;
  timestamp: Date;
  metadata?: any; // ToolExecutionMetadata from chat.ts
  result?: string; // Tool execution result
}

export function CombinedToolCollapsible({
  toolName,
  args,
  status,
  timestamp,
  metadata,
  result,
}: CombinedToolCollapsibleProps) {
  const [isExpanded, setIsExpanded] = useState(false);

  // Safely access metadata, handling various structures
  const safeMetadata =
    metadata && typeof metadata === 'object' ? metadata : undefined;
  const isError = safeMetadata?.status === 'error';

  return (
    <div className="my-2">
      <button
        onClick={() => setIsExpanded(!isExpanded)}
        className={`flex items-center gap-2 w-full text-left p-3 rounded-lg border transition-colors ${
          isError
            ? 'bg-red-50 dark:bg-red-900/20 border-red-200 dark:border-red-800 hover:bg-red-100 dark:hover:bg-red-900/30'
            : 'bg-blue-50 dark:bg-blue-900/20 border-blue-200 dark:border-blue-800 hover:bg-blue-100 dark:hover:bg-blue-900/30'
        }`}
      >
        <span
          className={`transform transition-transform ${isExpanded ? 'rotate-90' : ''} ${
            isError
              ? 'text-red-600 dark:text-red-400'
              : 'text-blue-600 dark:text-blue-400'
          }`}
        >
          ▶
        </span>
        <span
          className={`font-medium ${
            isError
              ? 'text-red-700 dark:text-red-300'
              : 'text-blue-700 dark:text-blue-300'
          }`}
        >
          Calling tool: {toolName}
        </span>

        {/* Metadata badges */}
        <div className="flex items-center gap-2 ml-auto">
          {safeMetadata?.execution_time_ms !== undefined && (
            <span className="text-xs px-2 py-1 rounded-full bg-gray-100 dark:bg-gray-700 text-gray-600 dark:text-gray-300">
              {safeMetadata.execution_time_ms.toFixed(0)}ms
            </span>
          )}

          {status && !isError && (
            <div className="flex items-center gap-1">
              <span className="text-green-600 dark:text-green-400">✓</span>
              <span className="text-xs text-green-600 dark:text-green-400">
                {status}
              </span>
            </div>
          )}

          {isError && (
            <div className="flex items-center gap-1">
              <span className="text-red-600 dark:text-red-400">✗</span>
              <span className="text-xs text-red-600 dark:text-red-400">
                Failed
              </span>
            </div>
          )}
        </div>
      </button>

      {isExpanded && (
        <div
          className={`mt-2 p-3 rounded-lg border max-h-96 overflow-y-auto ${
            isError
              ? 'bg-red-50/50 dark:bg-red-900/10 border-red-200 dark:border-red-800'
              : 'bg-blue-50/50 dark:bg-blue-900/10 border-blue-200 dark:border-blue-800'
          }`}
        >
          <div className="text-sm space-y-3">
            {/* Arguments */}
            <div>
              <div
                className={`font-semibold mb-2 ${
                  isError
                    ? 'text-red-800 dark:text-red-200'
                    : 'text-blue-800 dark:text-blue-200'
                }`}
              >
                Arguments:
              </div>
              <pre
                className={`text-xs font-mono p-3 rounded border overflow-auto whitespace-pre-wrap break-words max-h-48 ${
                  isError
                    ? 'bg-red-50 dark:bg-gray-800 text-gray-800 dark:text-gray-200 border-red-200 dark:border-gray-600'
                    : 'bg-blue-50 dark:bg-gray-800 text-gray-800 dark:text-gray-200 border-blue-200 dark:border-gray-600'
                }`}
              >
                {(() => {
                  try {
                    return JSON.stringify(args || {}, null, 2);
                  } catch (e) {
                    return String(args || 'No arguments');
                  }
                })()}
              </pre>
            </div>

            {/* Result */}
            {result && (
              <div>
                <div
                  className={`font-semibold mb-2 ${
                    isError
                      ? 'text-red-800 dark:text-red-200'
                      : 'text-blue-800 dark:text-blue-200'
                  }`}
                >
                  Result:
                </div>
                <pre
                  className={`text-xs font-mono p-3 rounded border overflow-auto whitespace-pre-wrap break-words max-h-48 ${
                    isError
                      ? 'bg-red-50 dark:bg-gray-800 text-gray-800 dark:text-gray-200 border-red-200 dark:border-gray-600'
                      : 'bg-blue-50 dark:bg-gray-800 text-gray-800 dark:text-gray-200 border-blue-200 dark:border-gray-600'
                  }`}
                >
                  {result}
                </pre>
              </div>
            )}

            {/* Error Details */}
            {isError && safeMetadata && (
              <div>
                <div className="font-semibold mb-2 text-red-800 dark:text-red-200">
                  Error Details:
                </div>
                <div className="space-y-2">
                  {safeMetadata.error_type && (
                    <div className="text-xs">
                      <span className="font-semibold">Type:</span>{' '}
                      <code className="bg-red-100 dark:bg-red-900/30 px-2 py-0.5 rounded">
                        {safeMetadata.error_type}
                      </code>
                    </div>
                  )}
                  {safeMetadata.error_message && (
                    <div className="text-xs">
                      <span className="font-semibold">Message:</span>
                      <pre className="mt-1 bg-red-100 dark:bg-red-900/30 p-2 rounded text-red-900 dark:text-red-100 max-h-32 overflow-auto whitespace-pre-wrap break-words">
                        {safeMetadata.error_message}
                      </pre>
                    </div>
                  )}
                  {safeMetadata.stack_trace && (
                    <details className="text-xs">
                      <summary className="font-semibold cursor-pointer hover:text-red-900 dark:hover:text-red-100">
                        Stack Trace
                      </summary>
                      <pre className="mt-1 bg-red-100 dark:bg-red-900/30 p-2 rounded text-red-900 dark:text-red-100 overflow-auto whitespace-pre-wrap break-words text-[10px] max-h-40">
                        {safeMetadata.stack_trace}
                      </pre>
                    </details>
                  )}
                </div>
              </div>
            )}

            {/* Execution Metadata */}
            {safeMetadata && (
              <div className="text-xs text-gray-600 dark:text-gray-400 pt-2 border-t border-gray-200 dark:border-gray-700">
                <div className="flex flex-wrap gap-x-4 gap-y-1">
                  {safeMetadata.execution_time_ms !== undefined && (
                    <span>
                      Execution: {safeMetadata.execution_time_ms.toFixed(2)}ms
                    </span>
                  )}
                  {safeMetadata.result_type && (
                    <span>Result: {safeMetadata.result_type}</span>
                  )}
                  {safeMetadata.result_length !== undefined && (
                    <span>Size: {safeMetadata.result_length} chars</span>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

interface ToolResponseCollapsibleProps {
  toolName: string;
  status?: string;
  timestamp: Date;
  metadata?: any; // ToolExecutionMetadata from chat.ts
}

export function ToolResponseCollapsible({
  toolName,
  status,
  timestamp,
  metadata,
}: ToolResponseCollapsibleProps) {
  const isError = metadata?.status === 'error';

  return (
    <div className="my-2">
      <div
        className={`flex items-center gap-2 p-3 rounded-lg border ${
          isError
            ? 'bg-red-50 dark:bg-red-900/20 border-red-200 dark:border-red-800'
            : 'bg-green-50 dark:bg-green-900/20 border-green-200 dark:border-green-800'
        }`}
      >
        <span
          className={
            isError
              ? 'text-red-600 dark:text-red-400'
              : 'text-green-600 dark:text-green-400'
          }
        >
          {isError ? '✗' : '✓'}
        </span>
        <span
          className={`font-medium ${
            isError
              ? 'text-red-700 dark:text-red-300'
              : 'text-green-700 dark:text-green-300'
          }`}
        >
          {isError ? 'Tool failed:' : 'Tool responded:'} {toolName}
        </span>

        {metadata?.execution_time_ms !== undefined && (
          <span className="text-xs px-2 py-1 rounded-full bg-gray-100 dark:bg-gray-700 text-gray-600 dark:text-gray-300 ml-auto">
            {metadata.execution_time_ms.toFixed(0)}ms
          </span>
        )}

        <span
          className={`text-xs ml-auto ${
            isError
              ? 'text-red-600 dark:text-red-400'
              : 'text-green-600 dark:text-green-400'
          }`}
        >
          {status || 'completed'}
        </span>
      </div>
    </div>
  );
}

// Use process.env if available (Next.js build-time), otherwise fallback to window for browser context
declare const process: any;
const ROUTE_SERVER_ENDPOINT =
  (typeof process !== 'undefined' &&
  process.env &&
  process.env.NEXT_PUBLIC_ROUTE_SERVER_ENDPOINT
    ? process.env.NEXT_PUBLIC_ROUTE_SERVER_ENDPOINT
    : typeof window !== 'undefined' &&
      (window as any).NEXT_PUBLIC_ROUTE_SERVER_ENDPOINT) || '';
const ROUTE_SERVER_ENDPOINT_CLEAN = ROUTE_SERVER_ENDPOINT.replace(/\/$/, '');

// Message type detection functions (using unified processors)
export const isToolCallMessage = (messageText: string): boolean => {
  return MessageTypeDetector.isToolCallMessage(messageText);
};

export const isToolResponseMessage = (messageText: string): boolean => {
  return MessageTypeDetector.isToolResponseMessage(messageText);
};

export const isSummarizationStartMessage = (messageText: string): boolean => {
  return MessageTypeDetector.isSummarizationStartMessage(messageText);
};

export const isSummarizationResultMessage = (messageText: string): boolean => {
  return MessageTypeDetector.isSummarizationResultMessage(messageText);
};

export const isThinkingMessage = (message: Message): boolean => {
  return MessageTypeDetector.isThinkingMessage(message);
};

export const containsThinkingTags = (messageText: string): boolean => {
  return MessageTypeDetector.containsThinkingTags(messageText);
};

export const containsThinkingBlocks = (messageText: string): boolean => {
  return MessageTypeDetector.containsThinkingBlocks(messageText);
};

export const isMultimodalMessage = (messageText: string): boolean => {
  return MessageTypeDetector.isMultimodalMessage(messageText);
};

// DISABLED: Iframe functionality temporarily disabled due to production issues
// export const containsSupersetUrls = (messageText: string): boolean => {
//   return MessageTypeDetector.containsSupersetUrls(messageText);
// };

export const containsSupersetUrls = (messageText: string): boolean => {
  // Iframe functionality disabled - always return false
  return false;
};

// Message type determination
export const determineMessageType = (message: Message): string => {
  return MessageTypeDetector.determineMessageType(message);
};

export const shouldCombineWithPrevious = (
  message: Message,
  allMessages: Message[],
  currentIndex: number,
): boolean => {
  return MessageTypeDetector.shouldCombineWithPrevious(
    message,
    allMessages,
    currentIndex,
  );
};

// Helper function to download an image
export const downloadImage = async (imageUrl: string, filename: string) => {
  return TextProcessor.downloadImage(imageUrl, filename);
};

// DISABLED: Iframe functionality temporarily disabled due to production issues
// Helper function to extract Superset URLs from message text
export const extractSupersetUrls = (messageText: string): string[] => {
  // Iframe functionality disabled - return empty array
  return [];

  // const { EnvironmentUtils } = require('../../../utils/chat/ChatUtils');
  //
  // // Get environment-specific Superset domain patterns
  // const supersetDomains = EnvironmentUtils.getSupersetDomainPatterns();
  //
  // const urls: string[] = [];
  //
  // // Create regex patterns for each possible domain
  // supersetDomains.forEach((domain: string) => {
  //   // Escape special regex characters in domain
  //   const escapedDomain = domain.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  //
  //   // Create regex for both http and https
  //   const httpRegex = new RegExp(`https?://${escapedDomain}/superset/explore/p/[^\\s)]+`, 'g');
  //   const matches = messageText.match(httpRegex);
  //
  //   if (matches) {
  //     urls.push(...matches);
  //   }
  // });
  //
  // // Remove duplicates and return
  // return [...new Set(urls)];
};

// Helper function to copy text to clipboard
export const copyToClipboard = async (text: string): Promise<boolean> => {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch (err) {
    console.error('Failed to copy text to clipboard:', err);
    return false;
  }
};

// Helper function to detect and render HTML img tags with download buttons
export const renderHtmlImages = (text: string) => {
  // Check if text contains HTML img tags
  if (!text.includes('<img')) {
    return null;
  }

  // More robust regex to handle img tags with any attributes in any order
  // This will match any img tag and extract src and alt from anywhere within the tag
  const imgTagRegex = /<img[^>]*>/g;
  const parts = [];
  let lastIndex = 0;
  let match;

  while ((match = imgTagRegex.exec(text)) !== null) {
    // Add text before the img tag
    if (match.index > lastIndex) {
      const beforeText = text.substring(lastIndex, match.index);
      if (beforeText.trim()) {
        parts.push(
          <div key={`text-${lastIndex}`} className="markdown-content">
            <ReactMarkdown
              remarkPlugins={[remarkGfm, remarkGemoji]}
              components={{
                p: ({ children }) => (
                  <p className="mb-2 last:mb-0">{children}</p>
                ),
                code: ({ children }) => (
                  <CopyableInlineCode isUser={false}>
                    {children}
                  </CopyableInlineCode>
                ),
              }}
            >
              {normalizeMarkdownLists(beforeText.trim())}
            </ReactMarkdown>
          </div>,
        );
      }
    }

    // Extract src and alt from the matched img tag
    const imgTag = match[0];
    const srcMatch = imgTag.match(/src="([^"]*)"/);
    const altMatch = imgTag.match(/alt="([^"]*)"/);

    const rawSrc = srcMatch ? srcMatch[1] : '';
    const src = normalizeImageSrc(rawSrc);
    const alt = altMatch ? altMatch[1] : 'Generated Chart';

    if (src) {
      // Extract filename from src for download
      const filename = src.split('/').pop() || 'image.png';

      // Add the image element with download button
      parts.push(
        <div key={`img-${match.index}`} className="relative inline-block my-2">
          <img
            src={src}
            alt={alt}
            className="max-w-full rounded-xl border border-gray-200/50 dark:border-gray-700/50 shadow-md"
            style={{ maxHeight: 400 }}
          />
          <button
            onClick={() => downloadImage(src, filename)}
            className="absolute top-2 right-2 p-2 bg-[#00B14F] text-white rounded-full hover:bg-green-700 transition-colors shadow-lg"
            title="Download image"
          >
            <IoDownloadOutline className="w-4 h-4" />
          </button>
        </div>,
      );
    }

    lastIndex = imgTagRegex.lastIndex;
  }

  // Add any remaining text after the last img tag
  if (lastIndex < text.length) {
    const remainingText = text.substring(lastIndex);
    if (remainingText.trim()) {
      parts.push(
        <div key={`text-${lastIndex}`} className="markdown-content">
          <ReactMarkdown
            remarkPlugins={[remarkGfm, remarkGemoji]}
            components={{
              p: ({ children }) => <p className="mb-2 last:mb-0">{children}</p>,
              code: ({ children }) => (
                <CopyableInlineCode isUser={false}>
                  {children}
                </CopyableInlineCode>
              ),
            }}
          >
            {normalizeMarkdownLists(remainingText.trim())}
          </ReactMarkdown>
        </div>,
      );
    }
  }

  return parts.length > 0 ? <div>{parts}</div> : null;
};

// Process thinking tags
export const processThinkingTags = (messageText: string): React.ReactNode[] => {
  const parts = [];
  const regex = /<thinking>([\s\S]*?)<\/thinking>/g;
  let lastIndex = 0;
  let match;
  let partIndex = 0;

  // Find all thinking blocks
  while ((match = regex.exec(messageText)) !== null) {
    // Add text before thinking tag
    if (match.index > lastIndex) {
      const beforeText = messageText.substring(lastIndex, match.index).trim();
      if (beforeText) {
        parts.push(
          <div key={`text-${partIndex++}`} className="mb-3">
            <div className="px-5 py-4 rounded-2xl shadow-lg border backdrop-blur-sm transition-all duration-200 bg-gradient-to-br from-white to-gray-50 dark:from-gray-800 dark:to-gray-900 text-gray-900 dark:text-gray-100 border-gray-200/50 dark:border-gray-700/50">
              <div className="markdown-content text-sm leading-normal">
                <ReactMarkdown
                  remarkPlugins={[remarkGfm, remarkGemoji]}
                  components={{
                    table: ({ children }) => (
                      <CopyableTable isUser={false}>{children}</CopyableTable>
                    ),
                    thead: ({ children }) => (
                      <thead className="bg-gray-100/70 dark:bg-gray-700/50">
                        {children}
                      </thead>
                    ),
                    tbody: ({ children }) => (
                      <tbody className="divide-y divide-gray-300/40 dark:divide-gray-600/40">
                        {children}
                      </tbody>
                    ),
                    tr: ({ children }) => (
                      <tr className="hover:bg-gray-100/60 dark:hover:bg-gray-700/40 transition-colors">
                        {children}
                      </tr>
                    ),
                    th: ({ children }) => (
                      <th className="px-4 py-3 text-left font-semibold text-sm text-gray-900 dark:text-gray-100 border-r border-gray-300 dark:border-gray-600 last:border-r-0">
                        {children}
                      </th>
                    ),
                    td: ({ children }) => (
                      <td className="px-4 py-3 text-sm text-gray-800 dark:text-gray-200 border-r border-gray-300 dark:border-gray-600 last:border-r-0">
                        {children}
                      </td>
                    ),
                    code: ({ children }) => (
                      <CopyableInlineCode isUser={false}>
                        {children}
                      </CopyableInlineCode>
                    ),
                    pre: ({ children }) => (
                      <CopyableCodeBlock isUser={false}>
                        {children}
                      </CopyableCodeBlock>
                    ),
                    blockquote: ({ children }) => (
                      <CopyableBlockquote isUser={false}>
                        {children}
                      </CopyableBlockquote>
                    ),
                  }}
                >
                  {normalizeMarkdownLists(beforeText)}
                </ReactMarkdown>
              </div>
            </div>
          </div>,
        );
      }
    }

    // Add thinking block
    const thinkingContent = match[1].trim();
    if (thinkingContent) {
      parts.push(
        <div
          key={`thinking-${partIndex++}`}
          className="px-4 py-3 rounded-xl bg-blue-50/80 dark:bg-blue-900/20 text-blue-700 dark:text-blue-300 border border-blue-200/50 dark:border-blue-700/50 backdrop-blur-sm mb-3"
        >
          <div className="flex items-start gap-2">
            <div className="w-2 h-2 bg-blue-400 rounded-full animate-pulse mt-2 flex-shrink-0"></div>
            <div className="text-sm font-mono whitespace-pre-wrap text-blue-700 dark:text-blue-200 opacity-90">
              {thinkingContent}
            </div>
          </div>
        </div>,
      );
    }

    lastIndex = match.index + match[0].length;
  }

  // Add remaining text after last thinking tag
  if (lastIndex < messageText.length) {
    const remainingText = messageText.substring(lastIndex).trim();
    if (remainingText) {
      parts.push(
        <div key={`text-final-${partIndex++}`} className="mb-3">
          <div className="px-5 py-4 rounded-2xl shadow-lg border backdrop-blur-sm transition-all duration-200 bg-gradient-to-br from-white to-gray-50 dark:from-gray-800 dark:to-gray-900 text-gray-900 dark:text-gray-100 border-gray-200/50 dark:border-gray-700/50">
            <div className="markdown-content text-sm leading-normal">
              <ReactMarkdown
                remarkPlugins={[remarkGfm, remarkGemoji]}
                components={{
                  table: ({ children }) => (
                    <CopyableTable isUser={false}>{children}</CopyableTable>
                  ),
                  thead: ({ children }) => (
                    <thead className="bg-gray-100/70 dark:bg-gray-700/50">
                      {children}
                    </thead>
                  ),
                  tbody: ({ children }) => (
                    <tbody className="divide-y divide-gray-300/40 dark:divide-gray-600/40">
                      {children}
                    </tbody>
                  ),
                  tr: ({ children }) => (
                    <tr className="hover:bg-gray-100/60 dark:hover:bg-gray-700/40 transition-colors">
                      {children}
                    </tr>
                  ),
                  th: ({ children }) => (
                    <th className="px-4 py-3 text-left font-semibold text-sm text-gray-900 dark:text-gray-100 border-r border-gray-300 dark:border-gray-600 last:border-r-0">
                      {children}
                    </th>
                  ),
                  td: ({ children }) => (
                    <td className="px-4 py-3 text-sm text-gray-800 dark:text-gray-200 border-r border-gray-300 dark:border-gray-600 last:border-r-0">
                      {children}
                    </td>
                  ),
                  code: ({ children }) => (
                    <CopyableInlineCode isUser={false}>
                      {children}
                    </CopyableInlineCode>
                  ),
                  pre: ({ children }) => (
                    <CopyableCodeBlock isUser={false}>
                      {children}
                    </CopyableCodeBlock>
                  ),
                  blockquote: ({ children }) => (
                    <CopyableBlockquote isUser={false}>
                      {children}
                    </CopyableBlockquote>
                  ),
                }}
              >
                {normalizeMarkdownLists(remainingText)}
              </ReactMarkdown>
            </div>
          </div>
        </div>,
      );
    }
  }

  return parts;
};

// Process plot URLs
export const processPlotUrls = (messageText: string): React.ReactNode => {
  // First clean up incomplete markdown image syntax
  let cleanedText = messageText;

  // Remove complete markdown image patterns like "![Daily Refunds Plot](URL)" and replace with just the URL
  const endpointRegex = ROUTE_SERVER_ENDPOINT_CLEAN.replace(
    /[.*+?^${}()|[\]\\]/g,
    '\\$&',
  );
  cleanedText = cleanedText.replace(
    new RegExp(
      `!\\[[^\\]]*\\]\\((https://${endpointRegex}/static/plots/[^)]+)\\)`,
      'g',
    ),
    '$1',
  );

  // Remove incomplete markdown image patterns like "![Daily Refunds Plot]("
  cleanedText = cleanedText.replace(/!\[[^\]]*\]\(\s*/g, '');

  // Also remove incomplete markdown link patterns like "[View Chart]("
  cleanedText = cleanedText.replace(/\[[^\]]*\]\(\s*/g, '');

  // NOTE: Removed aggressive parentheses cleanup that was corrupting SQL queries and code
  // The regex /\s*\)\s*/g was removing ALL closing parentheses, including those in SQL, JSON, etc.

  // Split text by full plot URLs and render images in place
  const plotUrlRegex = new RegExp(
    `(${endpointRegex}/static/plots/plot_\\d{8}_\\d{6}_[a-f0-9]+\\.png)`,
    'g',
  );
  const parts = cleanedText.split(plotUrlRegex);
  const hasPlots = plotUrlRegex.test(cleanedText);

  if (hasPlots) {
    const elements: React.ReactNode[] = [];
    for (let i = 0; i < parts.length; i++) {
      const part = parts[i];
      // Check if this part is a full plot URL
      if (
        part &&
        part.startsWith(`${ROUTE_SERVER_ENDPOINT_CLEAN}/static/plots/`)
      ) {
        const plotPath = part.replace(
          `${ROUTE_SERVER_ENDPOINT_CLEAN}/static`,
          '',
        );
        const imageSrc = convertSandboxPathToBackendUrl(plotPath);
        const originalUrl = part;
        elements.push(
          <div key={i} className="my-3">
            <img
              src={imageSrc}
              alt={originalUrl}
              className="max-w-full rounded-lg border cursor-pointer hover:opacity-80 transition-opacity"
              style={{ maxHeight: 400 }}
              onClick={() => {
                window.open(originalUrl, '_blank', 'noopener,noreferrer');
              }}
              title={`Click to open: ${originalUrl}`}
            />
          </div>,
        );
      } else if (part && part.trim()) {
        // Regular text part - render with markdown
        elements.push(
          <div key={i} className="markdown-content">
            <ReactMarkdown
              remarkPlugins={[remarkGfm, remarkGemoji]}
              components={{
                p: ({ children }) => (
                  <p className="mb-2 last:mb-0">{children}</p>
                ),
                code: ({ children }) => (
                  <CopyableInlineCode isUser={false}>
                    {children}
                  </CopyableInlineCode>
                ),
              }}
            >
              {normalizeMarkdownLists(part.trim())}
            </ReactMarkdown>
          </div>,
        );
      }
    }
    return <div className="text-sm">{elements}</div>;
  }

  return null;
};

// DISABLED: Iframe functionality temporarily disabled due to production issues
// Render Superset Chart Message
// eslint-disable-next-line @typescript-eslint/no-unused-vars
export const renderSupersetChartMessage = (message: Message): JSX.Element => {
  const [copiedStates, setCopiedStates] = useState<Record<number, boolean>>({});
  const supersetUrls = extractSupersetUrls(message.text);

  // Remove all detected Superset URLs from the text
  let textWithoutUrls = message.text;
  supersetUrls.forEach((url) => {
    // Escape special regex characters in URL
    const escapedUrl = url.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    textWithoutUrls = textWithoutUrls.replace(new RegExp(escapedUrl, 'g'), '');
  });
  textWithoutUrls = textWithoutUrls.trim();

  const handleCopyUrl = async (url: string, index: number) => {
    const success = await copyToClipboard(url);
    if (success) {
      setCopiedStates((prev) => ({ ...prev, [index]: true }));
      setTimeout(() => {
        setCopiedStates((prev) => ({ ...prev, [index]: false }));
      }, 2000);
    }
  };

  return (
    <div className="px-5 py-4 rounded-2xl shadow-lg border backdrop-blur-sm transition-all duration-200 bg-gradient-to-br from-white to-gray-50 dark:from-gray-800 dark:to-gray-900 text-gray-900 dark:text-gray-100 border-gray-200/50 dark:border-gray-700/50">
      {textWithoutUrls && (
        <div className="markdown-content text-sm mb-4 leading-relaxed">
          <ReactMarkdown
            key={message.isStreaming ? textWithoutUrls.length : 'final'}
            remarkPlugins={[remarkGfm, remarkGemoji]}
            components={createMarkdownComponents(false)}
          >
            {normalizeMarkdownLists(textWithoutUrls)}
          </ReactMarkdown>
        </div>
      )}

      {supersetUrls.map((url, index) => (
        <div
          key={index}
          className="mb-4 last:mb-0 border rounded-lg overflow-hidden shadow-sm bg-white dark:bg-gray-900 border-gray-200 dark:border-gray-700"
        >
          {/* Chart Header */}
          <div className="bg-gradient-to-r from-blue-50 to-indigo-50 dark:from-blue-900/20 dark:to-indigo-900/20 px-4 py-3 border-b border-blue-200 dark:border-blue-800">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <span className="text-xl">📊</span>
                <span className="font-semibold text-blue-800 dark:text-blue-200 text-sm">
                  Interactive Superset Chart{' '}
                  {supersetUrls.length > 1 ? `${index + 1}` : ''}
                </span>
              </div>
              <div className="flex items-center gap-2">
                <span className="text-xs text-blue-600 dark:text-blue-400 bg-blue-100 dark:bg-blue-900/30 px-2 py-1 rounded-full">
                  Live Data
                </span>
                <span className="text-xs text-gray-600 dark:text-gray-400 bg-gray-100 dark:bg-gray-800 px-2 py-1 rounded-full capitalize">
                  {(() => {
                    const {
                      EnvironmentUtils,
                    } = require('../../../utils/chat/ChatUtils');
                    return EnvironmentUtils.detectEnvironment();
                  })()}
                </span>
              </div>
            </div>
          </div>

          {/* Chart iframe */}
          <div className="relative">
            <iframe
              src={url}
              className="w-full h-96 border-none bg-white"
              title={`Superset Chart ${index + 1}`}
              sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-popups-to-escape-sandbox"
              loading="lazy"
            />

            {/* Loading overlay */}
            <div
              className="absolute inset-0 bg-gray-100 dark:bg-gray-800 flex items-center justify-center pointer-events-none opacity-0 transition-opacity duration-300"
              style={{ zIndex: -1 }}
            >
              <div className="flex items-center gap-2 text-gray-500 dark:text-gray-400">
                <div className="animate-spin w-4 h-4 border-2 border-gray-300 border-t-blue-500 rounded-full"></div>
                <span className="text-sm">Loading chart...</span>
              </div>
            </div>
          </div>

          {/* Chart Footer */}
          <div className="bg-gray-50 dark:bg-gray-800/50 px-4 py-3 border-t border-gray-200 dark:border-gray-700">
            <div className="flex justify-between items-center">
              <a
                href={url}
                target="_blank"
                rel="noopener noreferrer"
                className="flex items-center gap-1 text-blue-600 hover:text-blue-800 dark:text-blue-400 dark:hover:text-blue-200 text-sm font-medium transition-colors"
              >
                <span>Open in Superset</span>
                <svg
                  className="w-3 h-3"
                  fill="none"
                  stroke="currentColor"
                  viewBox="0 0 24 24"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14"
                  />
                </svg>
              </a>

              <button
                onClick={() => handleCopyUrl(url, index)}
                className="flex items-center gap-1 text-gray-500 hover:text-gray-700 dark:text-gray-400 dark:hover:text-gray-200 text-sm transition-colors"
              >
                {copiedStates[index] ? (
                  <>
                    <svg
                      className="w-3 h-3"
                      fill="none"
                      stroke="currentColor"
                      viewBox="0 0 24 24"
                    >
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth={2}
                        d="M5 13l4 4L19 7"
                      />
                    </svg>
                    <span>Copied!</span>
                  </>
                ) : (
                  <>
                    <svg
                      className="w-3 h-3"
                      fill="none"
                      stroke="currentColor"
                      viewBox="0 0 24 24"
                    >
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth={2}
                        d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z"
                      />
                    </svg>
                    <span>Copy URL</span>
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      ))}
    </div>
  );
};

// Markdown Components Factory
export const createMarkdownComponents = (
  isUser: boolean,
  appName?: string,
) => ({
  // Customize paragraph styling
  p: ({ children }: any) => {
    // Filter out empty paragraphs (whitespace only)
    const hasContent = React.Children.toArray(children).some((child) => {
      if (typeof child === 'string') {
        return child.trim().length > 0;
      }
      return true; // Keep non-string children (components, etc.)
    });

    if (!hasContent) {
      return null; // Don't render empty paragraphs
    }

    return <p className="mb-2.5 last:mb-0">{children}</p>;
  },
  // Customize list styling
  ul: ({ children }: any) => {
    // Filter out whitespace-only text nodes
    const filteredChildren = React.Children.toArray(children).filter(
      (child) => {
        if (typeof child === 'string') {
          return child.trim() !== '';
        }
        return true;
      },
    );
    return (
      <ul
        style={{ marginTop: '0.25rem', marginBottom: '1rem' }}
        className="list-disc list-inside ml-2"
      >
        {filteredChildren}
      </ul>
    );
  },
  ol: ({ children }: any) => {
    // Filter out whitespace-only text nodes
    const filteredChildren = React.Children.toArray(children).filter(
      (child) => {
        if (typeof child === 'string') {
          return child.trim() !== '';
        }
        return true;
      },
    );
    return (
      <ol
        style={{ marginTop: '0.25rem', marginBottom: '1rem' }}
        className="list-decimal list-inside ml-2"
      >
        {filteredChildren}
      </ol>
    );
  },
  li: ({ children }: any) => {
    // Recursively extract all text content and preserve formatting elements
    const extractContent = (node: any): any => {
      if (typeof node === 'string') {
        // Filter out whitespace-only strings (newlines, spaces, tabs)
        return node.trim() === '' ? null : node;
      }

      if (typeof node === 'number') {
        return node;
      }

      if (!React.isValidElement(node)) {
        return node;
      }

      const props = node.props as any;
      const { type } = node as any;

      // For paragraph tags, just return their children
      if (type === 'p') {
        return extractContent(props.children);
      }

      // For formatting tags (strong, em, code, etc), preserve them but extract their children
      if (
        type === 'strong' ||
        type === 'em' ||
        type === 'code' ||
        type === 'a'
      ) {
        const children = React.Children.map(props.children, extractContent);
        return React.cloneElement(node, {}, children);
      }

      // For other elements with children, extract recursively
      if (props?.children) {
        return React.Children.map(props.children, extractContent);
      }

      return node;
    };

    // Extract content and filter out null values (whitespace-only strings)
    const content = React.Children.toArray(
      React.Children.map(children, extractContent),
    ).filter((child) => child !== null);

    return (
      <li
        style={{ margin: 0, padding: 0, lineHeight: 1.5 }}
        className="leading-tight"
      >
        {content}
      </li>
    );
  },
  // Customize heading styling
  h1: ({ children }: any) => (
    <h1
      style={{ marginTop: '1rem', marginBottom: '0.75rem' }}
      className="text-lg font-bold first:mt-0"
    >
      {children}
    </h1>
  ),
  h2: ({ children }: any) => (
    <h2
      style={{ marginTop: '1rem', marginBottom: '0.75rem' }}
      className="text-base font-bold first:mt-0"
    >
      {children}
    </h2>
  ),
  h3: ({ children }: any) => (
    <h3
      style={{ marginTop: '0.75rem', marginBottom: '0.5rem' }}
      className="text-sm font-bold first:mt-0"
    >
      {children}
    </h3>
  ),
  // Customize code styling with copy functionality
  code: ({ children }: any) => (
    <CopyableInlineCode isUser={isUser}>{children}</CopyableInlineCode>
  ),
  // Customize code block styling with copy functionality
  pre: ({ children }: any) => (
    <CopyableCodeBlock isUser={isUser}>{children}</CopyableCodeBlock>
  ),
  // Customize blockquote styling with copy functionality
  blockquote: ({ children }: any) => {
    // Filter out empty blockquotes (whitespace only)
    const hasContent = React.Children.toArray(children).some((child) => {
      if (typeof child === 'string') {
        return child.trim().length > 0;
      }
      return true; // Keep non-string children (components, etc.)
    });

    if (!hasContent) {
      return null; // Don't render empty blockquotes
    }

    return <CopyableBlockquote isUser={isUser}>{children}</CopyableBlockquote>;
  },
  // Customize table styling with copy functionality
  table: ({ children }: any) => (
    <CopyableTable isUser={isUser} appName={appName}>
      {children}
    </CopyableTable>
  ),
  thead: ({ children }: any) => (
    <thead
      className={`${
        isUser
          ? 'bg-black/15 dark:bg-black/25'
          : 'bg-gray-100/70 dark:bg-gray-700/50'
      }`}
    >
      {children}
    </thead>
  ),
  tbody: ({ children }: any) => (
    <tbody
      className={`${
        isUser
          ? 'divide-y divide-white/40 dark:divide-gray-300/40'
          : 'divide-y divide-gray-300/40 dark:divide-gray-600/40'
      }`}
    >
      {children}
    </tbody>
  ),
  tr: ({ children }: any) => (
    <tr
      className={`transition-colors ${
        isUser
          ? 'hover:bg-black/8 dark:hover:bg-black/15'
          : 'hover:bg-gray-100/60 dark:hover:bg-gray-700/40'
      }`}
    >
      {children}
    </tr>
  ),
  th: ({ children }: any) => (
    <th
      className={`px-4 py-3 text-left font-semibold text-sm border-r ${
        isUser
          ? 'text-white dark:text-gray-100 border-white/50 dark:border-gray-400/50 last:border-r-0'
          : 'text-gray-900 dark:text-gray-100 border-gray-300 dark:border-gray-600 last:border-r-0'
      }`}
    >
      {children}
    </th>
  ),
  td: ({ children }: any) => (
    <td
      className={`px-4 py-3 text-sm border-r ${
        isUser
          ? 'text-white/95 dark:text-gray-100 border-white/50 dark:border-gray-400/50 last:border-r-0'
          : 'text-gray-800 dark:text-gray-200 border-gray-300 dark:border-gray-600 last:border-r-0'
      }`}
    >
      {children}
    </td>
  ),
  // Customize link styling
  a: ({ children, href }: any) => (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className={`underline underline-offset-2 transition-colors ${
        isUser
          ? 'text-green-100 hover:text-white'
          : 'text-[#00B14F] dark:text-green-400 hover:text-green-800 dark:hover:text-green-200'
      }`}
    >
      {children}
    </a>
  ),
  // Customize image styling
  img: ({ src, alt }: any) => (
    <img
      src={src}
      alt={alt}
      className="max-w-full rounded-xl border border-gray-200/50 dark:border-gray-700/50 my-3 shadow-md"
      style={{ maxHeight: 400 }}
    />
  ),
});

// Message rendering functions
export const renderThinkingMessage = (message: Message): JSX.Element => (
  <div className="relative">
    <div className="px-4 py-3 rounded-xl bg-blue-50/80 dark:bg-blue-900/20 text-blue-700 dark:text-blue-300 border border-blue-200/50 dark:border-blue-700/50 backdrop-blur-sm">
      <div className="flex items-start gap-2">
        <div className="w-2 h-2 bg-blue-400 rounded-full animate-pulse mt-2 flex-shrink-0"></div>
        <div className="text-sm font-mono whitespace-pre-wrap text-blue-700 dark:text-blue-200 opacity-90">
          {message.text}
        </div>
      </div>
    </div>
  </div>
);

// Component for dynamically sized Plotly iframe
// Memoized to prevent unnecessary re-renders and flickering

export const renderToolCallMessage = (
  message: Message,
  index: number,
  messages: Message[],
): JSX.Element | null => {
  const toolData = ToolProcessor.parseToolCall(message.text);
  if (!toolData) return null;

  // Search forward for matching tool response
  const matchingResponse = ToolProcessor.findMatchingToolResponse(
    messages,
    index,
    toolData.tool,
  );

  return (
    <CombinedToolCollapsible
      toolName={toolData.tool}
      args={toolData.args}
      status={matchingResponse?.data.status}
      timestamp={message.timestamp}
      metadata={matchingResponse?.data.metadata}
      result={matchingResponse?.data.result}
    />
  );
};

export const renderToolResponseMessage = (
  message: Message,
): JSX.Element | null => {
  try {
    // Handle structured toolResponse property (live events from EventProcessor)
    if (message.toolResponse) {
      const toolData = message.toolResponse;
      return (
        <ToolResponseCollapsible
          toolName={toolData.tool}
          status={toolData.status}
          timestamp={message.timestamp}
          metadata={toolData.metadata}
        />
      );
    }

    // Handle XML-formatted tool response (historical data)
    const toolResponseMatch = message.text.match(
      /<tool-response>(.+?)<\/tool-response>/,
    );
    if (toolResponseMatch) {
      const toolData = JSON.parse(toolResponseMatch[1]);

      return (
        <ToolResponseCollapsible
          toolName={toolData.tool}
          status={toolData.status}
          timestamp={message.timestamp}
          metadata={toolData.metadata} // Pass metadata
        />
      );
    }
  } catch (e) {
    console.error('Error parsing tool response:', e);
  }
  return null;
};

export const renderSummarizationMessage = (
  message: Message,
  index: number,
  messages: Message[],
): JSX.Element | null => {
  try {
    const summarizationStartMatch = message.text.match(
      /<summarization-start>(.+?)<\/summarization-start>/,
    );
    if (summarizationStartMatch) {
      const startData = JSON.parse(summarizationStartMatch[1]);

      // Check if there's a result in the same message (updated) or next message (separate)
      let resultData = null;
      let summaryContent = '';

      // Try to find result in the same message first (after update)
      const resultInSameMessage = message.text.match(
        /<summarization-result>(.+?)<\/summarization-result>/,
      );

      if (resultInSameMessage) {
        resultData = JSON.parse(resultInSameMessage[1]);
        summaryContent = resultData.content;
      } else {
        // Look for the next message to see if it's a summarization result (legacy)
        const nextMessage = messages[index + 1];
        if (nextMessage && isSummarizationResultMessage(nextMessage.text)) {
          try {
            const summarizationResultMatch = nextMessage.text.match(
              /<summarization-result>(.+?)<\/summarization-result>/,
            );
            if (summarizationResultMatch) {
              resultData = JSON.parse(summarizationResultMatch[1]);
              summaryContent = resultData.content;
            }
          } catch (e) {
            console.error('Error parsing summarization result:', e);
          }
        }
      }

      // Determine status: if result exists, it's completed; otherwise use startData status
      const status = resultData
        ? 'completed'
        : startData.status || 'in_progress';

      return (
        <SummarizationCollapsible
          messagesCount={startData.messages_count}
          tokensBefore={startData.tokens_before}
          tokensAfter={resultData?.tokens_after || startData.tokens_after}
          summaryContent={summaryContent}
          status={status}
          timestamp={message.timestamp}
        />
      );
    }
  } catch (e) {
    console.error('Error parsing summarization message:', e);
  }
  return null;
};

export const renderThinkingBlocksMessage = (
  message: Message,
  index: number,
): JSX.Element | null => {
  const thinkingMatch = message.text.match(
    /\[THINKING_BLOCK\]([\s\S]*?)\[\/THINKING_BLOCK\]/,
  );
  if (thinkingMatch) {
    const thinkingContent = thinkingMatch[1].trim();
    return (
      <div key={index} className="mb-3">
        <div className="px-4 py-3 rounded-2xl shadow-sm border bg-gradient-to-br from-blue-50 to-indigo-50 dark:from-blue-900/20 dark:to-indigo-900/20 border-blue-200/50 dark:border-blue-700/50">
          <div className="flex items-center gap-2 mb-2">
            <div className="w-4 h-4 bg-blue-500 rounded-full animate-pulse flex-shrink-0"></div>
            <div className="text-xs font-medium text-blue-600 dark:text-blue-400">
              Thinking
            </div>
          </div>
          <div className="flex items-start gap-2">
            <div className="w-2 h-2 bg-blue-400 rounded-full animate-pulse mt-2 flex-shrink-0"></div>
            <div className="text-sm font-mono whitespace-pre-wrap text-blue-700 dark:text-blue-200 opacity-90">
              {thinkingContent}
            </div>
          </div>
        </div>
      </div>
    );
  }
  return null;
};

export const renderSimpleThinkingMessage = (message: Message): JSX.Element => {
  // Extract content after [THINKING] prefix
  const thinkingContent = message.text.replace(/^\[THINKING\]\s*/, '').trim();

  return (
    <div className="mb-3">
      <div className="px-4 py-3 rounded-2xl shadow-sm border bg-gradient-to-br from-blue-50 to-indigo-50 dark:from-blue-900/20 dark:to-indigo-900/20 border-blue-200/50 dark:border-blue-700/50">
        <div className="flex items-center gap-2 mb-2">
          <div className="w-4 h-4 bg-blue-500 rounded-full animate-pulse flex-shrink-0"></div>
          <div className="text-xs font-medium text-blue-600 dark:text-blue-400">
            Thinking
          </div>
        </div>
        <div className="flex items-start gap-2">
          <div className="w-2 h-2 bg-blue-400 rounded-full animate-pulse mt-2 flex-shrink-0"></div>
          <div className="text-sm font-mono whitespace-pre-wrap text-blue-700 dark:text-blue-200 opacity-90">
            {thinkingContent}
          </div>
        </div>
      </div>
    </div>
  );
};

// Component for rendering simple tool calls (shared chat format)
export const renderSimpleToolCallMessage = (
  message: Message,
  index: number,
  messages: Message[],
): JSX.Element => {
  // Extract tool name and content from [TOOL:name] prefix
  const match = message.text.match(/^\[TOOL:([^\]]+)\]\s*([\s\S]*)$/);

  if (!match) {
    // Fallback if format doesn't match
    return renderRegularMessage(message);
  }

  const toolName = match[1].trim();
  const toolContent = match[2].trim();

  // Parse arguments - try JSON first, fallback to raw string
  let args: any = {};
  try {
    // Try to parse as JSON
    args = JSON.parse(toolContent);
  } catch {
    // If not valid JSON, treat as string
    args = { content: toolContent };
  }

  // Check if the next message is also a tool call for the same tool (result)
  const nextMessage = index < messages.length - 1 ? messages[index + 1] : null;
  let result: string | undefined;

  if (nextMessage && MessageTypeDetector.isSimpleToolCall(nextMessage.text)) {
    const nextMatch = nextMessage.text.match(/^\[TOOL:([^\]]+)\]\s*([\s\S]*)$/);
    if (nextMatch && nextMatch[1].trim() === toolName) {
      // This is the result message for the same tool
      result = nextMatch[2].trim();
    }
  }

  // Use the same CombinedToolCollapsible component as live chat
  return (
    <CombinedToolCollapsible
      toolName={toolName}
      args={args}
      status="completed"
      timestamp={message.timestamp || new Date()}
      metadata={undefined}
      result={result}
    />
  );
};

export const renderThinkingTagsMessage = (message: Message): JSX.Element => {
  const parts = processThinkingTags(message.text);
  return <>{parts}</>;
};

export const renderMultimodalMessage = (message: Message): JSX.Element => {
  const multimodalData = TextProcessor.processMultimodalMessage(message.text);

  if (!multimodalData || !multimodalData.segments.length) {
    return renderRegularMessage(message);
  }

  return (
    <div className="relative">
      <div
        className={`px-5 py-4 rounded-2xl shadow-lg border backdrop-blur-sm transition-all duration-200 ${
          message.isUser
            ? 'bg-gradient-to-br from-[#00B14F] to-green-700 text-white border-green-400/30 shadow-[#00B14F]/25 ml-auto max-w-[85%]'
            : 'bg-gradient-to-br from-white to-gray-50 dark:from-gray-800 dark:to-gray-900 text-gray-900 dark:text-gray-100 border-gray-200/50 dark:border-gray-700/50'
        }`}
      >
        <div className="text-sm leading-normal">
          {multimodalData.segments.map((segment, index) => {
            if (segment.type === 'text') {
              const displayContent = segment.content;
              return (
                <div
                  key={`text-${index}`}
                  className="markdown-content mb-2 last:mb-0"
                >
                  <ReactMarkdown
                    key={
                      message.isStreaming
                        ? `${index}-${displayContent.length}`
                        : `${index}-final`
                    }
                    remarkPlugins={[remarkGfm, remarkGemoji]}
                    components={createMarkdownComponents(message.isUser)}
                  >
                    {normalizeMarkdownLists(displayContent)}
                  </ReactMarkdown>
                </div>
              );
            }
            if (segment.type === 'image' && segment.src) {
              const normalizedSrc = normalizeImageSrc(segment.src);
              return (
                <div
                  key={`img-${index}`}
                  className="relative inline-block my-2"
                >
                  <img
                    src={normalizedSrc}
                    alt={segment.alt}
                    className="max-w-full rounded-xl border border-gray-200/50 dark:border-gray-700/50 shadow-md"
                    style={{ maxHeight: 400 }}
                  />
                  <button
                    onClick={() =>
                      downloadImage(normalizedSrc, segment.filename!)
                    }
                    className="absolute top-2 right-2 p-2 bg-[#00B14F] text-white rounded-full hover:bg-green-700 transition-colors shadow-lg"
                    title="Download image"
                  >
                    <IoDownloadOutline className="w-4 h-4" />
                  </button>
                </div>
              );
            }
            return null;
          })}
        </div>
      </div>
    </div>
  );
};

export const renderRegularMessage = (
  message: Message,
  appName?: string,
): JSX.Element => {
  const displayText = message.text;

  return (
    <div className="relative">
      <div
        className={`px-5 py-4 rounded-2xl shadow-lg border backdrop-blur-sm transition-all duration-200 ${
          message.isUser
            ? 'bg-gradient-to-br from-[#00B14F] to-green-700 text-white border-green-400/30 shadow-[#00B14F]/25 ml-auto max-w-[85%]'
            : 'bg-gradient-to-br from-white to-gray-50 dark:from-gray-800 dark:to-gray-900 text-gray-900 dark:text-gray-100 border-gray-200/50 dark:border-gray-700/50'
        }`}
      >
        <div className="markdown-content text-sm leading-normal">
          <ReactMarkdown
            key={message.isStreaming ? displayText.length : 'final'}
            remarkPlugins={[remarkGfm, remarkGemoji]}
            components={createMarkdownComponents(message.isUser, appName)}
          >
            {normalizeMarkdownLists(displayText)}
          </ReactMarkdown>
        </div>
      </div>
    </div>
  );
};

export const renderToolResponseVisualization = (
  message: Message,
  index: number,
  messages: Message[],
): JSX.Element => {
  try {
    let visualizationUrl: string | undefined;
    let toolName = 'Visualization';
    // Use pre-paired title from message grouping, or default to 'Visualization'
    const title = message.visualizationTitle || 'Visualization';

    // Try structured format: message.toolResponse property (live messages)
    const { toolResponse } = message;
    if (toolResponse && toolResponse.result !== undefined) {
      visualizationUrl = ToolProcessor.extractVisualizationUrl(toolResponse);
      toolName = toolResponse.tool || 'Visualization';
    } else {
      // Try legacy text format: [TOOL:tool_name] URL (historical messages)
      const vizToolMatch = ToolProcessor.VISUALIZATION_TOOLS.find((vizTool) => {
        const match = message.text.match(
          new RegExp(`^\\[TOOL:${vizTool}\\]\\s+(.+)$`),
        );
        if (match) {
          toolName = vizTool;
          visualizationUrl = match[1].trim();
          return true;
        }
        return false;
      });

      // If no [TOOL:...] format, check if the entire text is a plot URL
      if (!vizToolMatch) {
        const trimmed = message.text.trim();
        if (ToolProcessor.isValidVisualizationUrl(trimmed)) {
          visualizationUrl = trimmed;
        }
      }
    }

    if (!visualizationUrl) {
      return renderRegularMessage(message);
    }

    // Normalize the URL to use full path if needed
    const normalizedUrl = normalizeImageSrc(visualizationUrl);

    return (
      <div className="relative group my-3">
        <div className="rounded-xl overflow-hidden shadow-md bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-700">
          {/* Header with tool info */}
          <div className="bg-gradient-to-r from-blue-50 to-indigo-50 dark:from-blue-900/20 dark:to-indigo-900/20 px-4 py-3 border-b border-blue-200 dark:border-blue-800">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <span className="text-lg">📊</span>
                <span className="font-semibold text-blue-700 dark:text-blue-300 text-sm">
                  {title}
                </span>
              </div>
            </div>
          </div>

          {/* Iframe container */}
          <div
            className="relative w-full"
            style={{ minHeight: '600px', aspectRatio: '16 / 9' }}
          >
            <iframe
              src={normalizedUrl}
              className="w-full h-full border-none"
              title={title}
              sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-popups-to-escape-sandbox"
              loading="lazy"
            />
          </div>

          {/* Footer with actions */}
          <div className="bg-gray-50 dark:bg-gray-800/50 px-4 py-3 border-t border-gray-200 dark:border-gray-700 flex justify-between items-center">
            <a
              href={normalizedUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-1 text-blue-600 hover:text-blue-800 dark:text-blue-400 dark:hover:text-blue-200 text-sm font-medium transition-colors"
              title="Open visualization in new tab"
            >
              <span>Open in New Tab</span>
              <svg
                className="w-3 h-3"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14"
                />
              </svg>
            </a>
          </div>
        </div>
      </div>
    );
  } catch (error) {
    console.error('[renderToolResponseVisualization] Error:', error);
    return renderRegularMessage(message);
  }
};

export const renderMessageContent = (
  message: Message,
  index: number,
  messages: Message[],
  currentThreadId: string | null,
  messageVotes: Record<string, MessageVote>,
  onVote: (messageId: string, voteType: 'up' | 'down') => void,
  appName?: string,
): JSX.Element => {
  const messageType = determineMessageType(message);

  const renderContent = (): JSX.Element | null => {
    switch (messageType) {
      case 'thinking':
        return renderThinkingMessage(message);

      case 'simpleThinking':
        return renderSimpleThinkingMessage(message);

      case 'simpleToolCall':
        return renderSimpleToolCallMessage(message, index, messages);

      case 'toolCall':
        return renderToolCallMessage(message, index, messages);

      case 'toolResponseVisualization':
        return renderToolResponseVisualization(message, index, messages);

      case 'toolResponse':
        return renderToolResponseMessage(message);

      case 'summarizationStart':
        return renderSummarizationMessage(message, index, messages);

      case 'summarizationResult':
        // Skip rendering standalone summarization result - it's combined with start
        return null;

      case 'thinkingBlocks':
        return renderThinkingBlocksMessage(message, index);

      case 'thinkingTags':
        return renderThinkingTagsMessage(message);

      case 'multimodal':
        return renderMultimodalMessage(message);

      // DISABLED: Superset iframe functionality temporarily disabled
      // case 'supersetChart':
      //   return renderSupersetChartMessage(message);

      default: {
        // Handle special cases not covered by determineMessageType
        const htmlImages = renderHtmlImages(message.text);
        if (htmlImages) {
          return (
            <div
              className={`px-5 py-4 rounded-2xl shadow-lg border backdrop-blur-sm transition-all duration-200 ${
                message.isUser
                  ? 'bg-gradient-to-br from-[#00B14F] to-green-700 text-white border-green-400/30 shadow-[#00B14F]/25 ml-auto max-w-[85%]'
                  : 'bg-gradient-to-br from-white to-gray-50 dark:from-gray-800 dark:to-gray-900 text-gray-900 dark:text-gray-100 border-gray-200/50 dark:border-gray-700/50'
              }`}
            >
              <div className="text-sm leading-normal">{htmlImages}</div>
            </div>
          );
        }

        // Handle JSON plot messages
        try {
          const parsed = JSON.parse(message.text);
          if (parsed.plotPath && parsed.label) {
            return (
              <div className="my-2">
                <div className="text-xs text-gray-500 mb-1">{parsed.label}</div>
                <img
                  src={parsed.plotPath}
                  alt="Visualization"
                  className="max-w-full rounded-lg border"
                  style={{ maxHeight: 400 }}
                />
              </div>
            );
          }
        } catch (e) {
          /* not a JSON plot message, continue */
        }

        return renderRegularMessage(message, appName);
      }
    }
  };

  const content = renderContent();
  if (!content) return renderRegularMessage(message, appName);

  // For regular messages, add timestamp and tools (copy/export)
  if (messageType === 'regular' || messageType === 'default') {
    return (
      <>
        {content}
        <div
          className={`flex items-center gap-4 mt-1 ${message.isUser ? 'justify-end' : 'justify-start'}`}
        >
          <span className="text-xs text-gray-500 px-1">
            {formatTime(message.timestamp)}
          </span>
          {currentThreadId && (
            <div className="flex items-center gap-2">
              <CopyButton
                text={message.text}
                messageId={`${currentThreadId}-${index}`}
              />
              {!message.isUser && shouldShowExport(message, appName) && (
                <ExportButton
                  message={message}
                  messageId={`${currentThreadId}-${index}`}
                  agentName={appName}
                />
              )}
            </div>
          )}
        </div>
      </>
    );
  }

  return content;
};

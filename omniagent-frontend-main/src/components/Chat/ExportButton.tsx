import React, { useState, useRef, useEffect } from 'react';
import { IoDownloadOutline, IoChevronDown } from 'react-icons/io5';
import { Message } from '@src/types/chat';
import { exportAsMarkdown, exportAsHtml, exportAsPdf, ExportFormat } from '@src/components/Chat/utils/exportUtils';

interface ExportButtonProps {
  message: Message;
  messageId: string;
  agentName?: string;
}

const ExportButton: React.FC<ExportButtonProps> = ({ message, messageId, agentName }) => {
  const [isOpen, setIsOpen] = useState(false);
  const [isExporting, setIsExporting] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  const handleExport = async (format: ExportFormat) => {
    setIsOpen(false);
    setIsExporting(true);
    try {
      switch (format) {
        case 'markdown':
          exportAsMarkdown(message, agentName);
          break;
        case 'html':
          exportAsHtml(message, agentName);
          break;
        case 'pdf':
          await exportAsPdf(message, agentName);
          break;
        default:
          // eslint-disable-next-line no-console
          console.warn('Unknown export format:', format);
      }
    } finally {
      setIsExporting(false);
    }
  };

  // Close dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setIsOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, []);

  return (
    <div className="relative" ref={dropdownRef}>
      <button
        type="button"
        onClick={() => setIsOpen(!isOpen)}
        className="p-1.5 rounded-full transition-colors text-gray-400 hover:text-gray-600 dark:text-gray-500 dark:hover:text-gray-400 flex items-center gap-1"
        title="Export message"
        aria-expanded={isOpen}
        aria-haspopup="true"
        disabled={isExporting}
      >
        {isExporting ? (
          <svg className="animate-spin h-5 w-5 text-[#00B14F]" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
            <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
            <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
          </svg>
        ) : (
          <IoDownloadOutline className="h-5 w-5" />
        )}
        <IoChevronDown className="h-3 w-3" />
      </button>

      {isOpen && (
        <div
          className="absolute bottom-full mb-1 right-0 bg-white dark:bg-gray-800 rounded-xl shadow-xl border border-gray-200 dark:border-gray-700 py-1 min-w-[240px] z-10"
          role="menu"
          aria-orientation="vertical"
        >
          <button
            type="button"
            onClick={() => handleExport('markdown')}
            className="flex w-full items-center gap-2 px-4 py-2 text-sm text-gray-700 dark:text-gray-200 hover:bg-gray-100 dark:hover:bg-gray-700"
            role="menuitem"
          >
            <span className="text-lg">📄</span>
            <span className="whitespace-nowrap">Export as Markdown</span>
          </button>
          <button
            type="button"
            onClick={() => handleExport('html')}
            className="flex w-full items-center gap-2 px-4 py-2 text-sm text-gray-700 dark:text-gray-200 hover:bg-gray-100 dark:hover:bg-gray-700"
            role="menuitem"
          >
            <span className="text-lg">🌐</span>
            <span className="whitespace-nowrap">Export as HTML</span>
          </button>
          <button
            type="button"
            onClick={() => handleExport('pdf')}
            className="flex w-full items-center gap-2 px-4 py-2 text-sm text-gray-700 dark:text-gray-200 hover:bg-gray-100 dark:hover:bg-gray-700"
            role="menuitem"
          >
            <span className="text-lg">📕</span>
            <span className="whitespace-nowrap">Export as PDF</span>
          </button>
        </div>
      )}
    </div>
  );
};

export default ExportButton;

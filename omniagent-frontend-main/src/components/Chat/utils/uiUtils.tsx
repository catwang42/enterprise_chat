import React from 'react';
import {
  FaLightbulb,
  FaGoogleDrive
} from 'react-icons/fa';
import {
  IoClose,
  IoImageOutline,
  IoAttach,
  IoSend,
  IoPencil,
  IoStop,
  IoDownloadOutline
} from 'react-icons/io5';
import { FileAttachment, formatTime, formatFileSize, SetFileAttachments, SetBoolean } from '@src/types/chat';

// Utility: Get appropriate icon for file attachment (moved from ChatUtils.tsx)
export function getAttachmentIcon(type: string, mimeType?: string) {
  if (type === 'image') return <IoImageOutline className="w-5 h-5 text-green-600" />;
  if (type === 'drive') return <FaGoogleDrive className="w-5 h-5 text-green-600" />;

  // For file type, check if it's actually an image by mime type
  if (type === 'file' && mimeType?.startsWith('image/')) {
    return <IoImageOutline className="w-5 h-5 text-green-600" />;
  }

  // Default file icon for all other file types
  return <IoAttach className="w-5 h-5 text-green-600" />;
}

// Helper function to get the bot icon based on the selected app
export const getBotIcon = (selectedApp?: { name: string; icon: JSX.Element; description?: React.ReactNode } | null) => {
  if (selectedApp?.icon) {
    return selectedApp.icon;
  }
  // Default fallback icon
  return <FaLightbulb className="w-6 h-6 text-[#00B14F] dark:text-green-400" />;
};

// Helper function to get container classes based on selected app
export const getBotIconContainer = (selectedApp?: { name: string; icon: JSX.Element; description?: React.ReactNode } | null) => {
  if (selectedApp?.icon) {
    // For custom app icons, use minimal container styling
    return "w-10 h-10 flex items-center justify-center";
  }
  // Default container with Enterprise green background for FaLightbulb
  return "w-10 h-10 rounded-full bg-green-100 dark:bg-green-900 flex items-center justify-center";
};

// Upload option interface
export interface UploadOption {
  icon: JSX.Element;
  label: string;
  action: () => void;
}

// Create upload options
export const createUploadOptions = (
  imageInputRef: React.RefObject<HTMLInputElement>,
  fileInputRef: React.RefObject<HTMLInputElement>,
  setShowUploadOptions: React.Dispatch<React.SetStateAction<boolean>>,
  setShowGoogleDrivePicker: React.Dispatch<React.SetStateAction<boolean>>,
  handleDriveUpload: (
    setShowUploadOptions: React.Dispatch<React.SetStateAction<boolean>>,
    setShowGoogleDrivePicker: React.Dispatch<React.SetStateAction<boolean>>
  ) => Promise<void>
): UploadOption[] => [
  {
    icon: <IoImageOutline className="w-5 h-5" />,
    label: 'Image',
    action: () => imageInputRef.current?.click(),
  },
  {
    icon: <IoAttach className="w-5 h-5" />,
    label: 'Files (csv, json, txt, md, sql, py, yaml, etc.)',
    action: () => fileInputRef.current?.click(),
  },
  {
    icon: <FaGoogleDrive className="w-5 h-5" />,
    label: 'Add from Drive',
    action: () => handleDriveUpload(setShowUploadOptions, setShowGoogleDrivePicker),
  },
];

// Loading Indicator Component with blinking "Thinking" text (Cursor-style)
export const renderLoadingIndicator = (selectedApp?: { name: string; icon: JSX.Element; description?: React.ReactNode } | null) => (
  <div className="flex items-start gap-3">
    <div className="flex flex-col items-center gap-1 min-w-[60px]">
      <div className={getBotIconContainer(selectedApp)}>
        {getBotIcon(selectedApp)}
      </div>
      <span className="text-xs font-medium text-gray-700 dark:text-gray-300 whitespace-nowrap">
        BRI<span className="text-[#00B14F]">X</span> Bot
      </span>
    </div>
    <div className="flex flex-col items-start">
      <div className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-emerald-50/60 dark:bg-emerald-900/20 shadow-sm border border-emerald-200/50 dark:border-emerald-700/30 backdrop-blur-md w-fit">
        <span className="animate-blink text-sm font-medium text-emerald-700 dark:text-emerald-300 whitespace-nowrap">
          Thinking
        </span>
        <svg
          className="w-3 h-3 text-emerald-500 dark:text-emerald-400 animate-pulse flex-shrink-0"
          fill="currentColor"
          viewBox="0 0 24 24"
        >
          {/* Large sparkle */}
          <path d="M12 2l1.5 4.5L18 8l-4.5 1.5L12 14l-1.5-4.5L6 8l4.5-1.5L12 2z" />
          {/* Small sparkle top right */}
          <path d="M19 4l0.75 2.25L22 7l-2.25 0.75L19 10l-0.75-2.25L16 7l2.25-0.75L19 4z" />
          {/* Tiny sparkle bottom */}
          <path d="M8 17l0.5 1.5L10 19l-1.5 0.5L8 21l-0.5-1.5L6 19l1.5-0.5L8 17z" />
        </svg>
      </div>
      <span className="text-xs text-gray-500 mt-1 px-1">
        {formatTime(new Date())}
      </span>
    </div>
  </div>
);

// Attachment Rendering Functions
export const renderAttachments = (attachments: FileAttachment[]) => (
  <div className="mb-2 rounded-lg overflow-hidden">
    {attachments.map((attachment: FileAttachment, i: number) => (
      <div key={i} className="mb-2 last:mb-0">
        {attachment.type === 'image' ? (
          <div className="rounded-lg overflow-hidden">
            <img
              src={attachment.content}
              alt={attachment.name}
              className="max-w-full h-auto rounded-lg"
              style={{ maxHeight: '200px' }}
            />
            {/* Show filename with icon below image */}
            <div className="flex items-center gap-2 bg-gray-100 dark:bg-gray-800 rounded-lg p-2 text-sm text-gray-700 dark:text-gray-300 mt-1">
              {getAttachmentIcon(attachment.type, attachment.mimeType)}
              <span>{attachment.name}</span>
              {attachment.size && <span className="text-gray-500 dark:text-gray-400">({attachment.size})</span>}
            </div>
          </div>
        ) : (
          <div className="flex items-center gap-2 bg-gray-100 dark:bg-gray-800 rounded-lg p-2 text-sm text-gray-700 dark:text-gray-300">
            {getAttachmentIcon(attachment.type, attachment.mimeType)}
            <span>{attachment.name}</span>
            {attachment.size && <span className="text-gray-500 dark:text-gray-400">({attachment.size})</span>}
          </div>
        )}
      </div>
    ))}
  </div>
);

export const renderAttachmentPreview = (
  attachments: FileAttachment[],
  setAttachments: SetFileAttachments,
  removeAttachment: (
    index: number,
    setAttachments: SetFileAttachments
  ) => void,
  isEncoding?: boolean
) => (
  <div className="flex flex-wrap gap-2 mb-3">
    {isEncoding && (
      <div className="flex items-center gap-2 bg-white/80 dark:bg-gray-800/80 backdrop-blur-sm rounded-xl px-3 py-2 text-sm text-gray-500 dark:text-gray-400 border border-gray-200/50 dark:border-gray-700/50 shadow-sm">
        <svg
          className="w-4 h-4 animate-spin text-[#00B14F]"
          viewBox="0 0 24 24"
          fill="none"
        >
          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
        </svg>
        <span>Processing file…</span>
      </div>
    )}
    {attachments.map((attachment, index) => (
      <div
        key={index}
        className="flex items-center gap-2 bg-white/80 dark:bg-gray-800/80 backdrop-blur-sm rounded-xl px-3 py-2 text-sm text-gray-700 dark:text-gray-300 border border-gray-200/50 dark:border-gray-700/50 shadow-sm"
      >
        {getAttachmentIcon(attachment.type, attachment.mimeType)}
        <span>{attachment.name}</span>
        {attachment.size && <span className="text-gray-500 dark:text-gray-400">({attachment.size})</span>}
        <button
          type="button"
          onClick={() => removeAttachment(index, setAttachments)}
          className="text-gray-400 dark:text-gray-500 hover:text-red-500 dark:hover:text-red-400 transition-colors"
        >
          <IoClose />
        </button>
      </div>
    ))}
  </div>
);

// UI Helper Components
export const renderNewChatButton = (onNewChat?: () => void) => {
  if (!onNewChat) return null;

  return (
    <div className="relative pl-3 mb-2 group">
      <button
        type="button"
        onClick={onNewChat}
        className="p-2 hover:text-green-700 text-[#00B14F] transition-all duration-200 hover:bg-green-50 dark:hover:bg-green-900/20 rounded-xl hover:scale-110"
        title="New Chat"
      >
        <IoPencil className="w-5 h-5" />
      </button>

      {/* Tooltip */}
      <div className="absolute bottom-full left-0 mb-2 px-2 py-1 bg-gray-900 dark:bg-gray-700 text-white text-xs rounded-lg opacity-0 group-hover:opacity-100 transition-opacity duration-200 pointer-events-none whitespace-nowrap">
        New Chat
        <div className="absolute top-full left-2 w-0 h-0 border-l-2 border-r-2 border-t-4 border-transparent border-t-gray-900 dark:border-t-gray-700"></div>
      </div>
    </div>
  );
};

export const renderAttachButton = (
  buttonRef: React.RefObject<HTMLButtonElement>,
  showUploadOptions: boolean,
  setShowUploadOptions: React.Dispatch<React.SetStateAction<boolean>>,
  dropdownRef: React.RefObject<HTMLDivElement>,
  uploadOptions: UploadOption[]
) => (
  <div className="relative pl-3 mb-2">
    <button
      ref={buttonRef}
      type="button"
      onClick={() => setShowUploadOptions(!showUploadOptions)}
      className="p-2 hover:text-green-700 text-[#00B14F] transition-all duration-200 hover:bg-green-50 dark:hover:bg-green-900/20 rounded-xl"
    >
      <IoAttach className="w-5 h-5" />
    </button>

    {/* Upload options dropdown */}
    {showUploadOptions && (
      <div
        ref={dropdownRef}
        className="absolute bottom-full left-0 mb-2 w-48 bg-white/95 dark:bg-gray-800/95 backdrop-blur-sm rounded-2xl shadow-xl py-2 border border-gray-200/50 dark:border-gray-700/50 z-50"
      >
        {uploadOptions.map((option, index) => (
          <button
            key={index}
            type="button"
            onClick={() => {
              option.action();
              setShowUploadOptions(false);
            }}
            className="w-full text-left px-4 py-3 text-sm text-gray-700 dark:text-gray-300 hover:bg-green-50 dark:hover:bg-green-900/20 transition-colors flex items-center gap-3 rounded-xl mx-1"
          >
            <div className="text-[#00B14F]">
              {option.icon}
            </div>
            <span className="text-sm font-medium">{option.label}</span>
          </button>
        ))}
      </div>
    )}
  </div>
);

export const renderSendStopButton = (
  canInterrupt: boolean,
  onInterrupt: (() => void) | undefined,
  input: string,
  attachments: FileAttachment[],
  isEncoding?: boolean
) => {
  if (canInterrupt) {
    // Stop button (when request is in progress and can be interrupted)
    return (
      <div className="relative pr-3 pl-2 mb-2 group">
        <button
          type="button"
          onClick={onInterrupt}
          className="p-2 rounded-xl transition-all duration-300 bg-gradient-to-r from-red-500 to-red-600 hover:from-red-600 hover:to-red-700 shadow-lg shadow-red-500/25 hover:shadow-xl hover:shadow-red-500/40 hover:scale-105 active:scale-95"
          title="Stop generation"
        >
          <IoStop className="w-5 h-5 text-white transition-transform duration-200 group-hover:scale-110" />
        </button>

        {/* Enhanced tooltip */}
        <div className="absolute bottom-full right-0 mb-3 px-3 py-2 bg-gray-900/95 dark:bg-gray-800/95 backdrop-blur-sm text-white text-sm rounded-lg opacity-0 group-hover:opacity-100 transition-all duration-300 pointer-events-none whitespace-nowrap shadow-lg border border-gray-700/50">
          <div className="flex items-center gap-2">
            <IoStop className="w-3 h-3" />
            <span className="font-medium">Stop generation</span>
          </div>

          {/* Tooltip arrow */}
          <div className="absolute top-full right-4 w-0 h-0 border-l-4 border-r-4 border-t-4 border-transparent border-t-gray-900/95 dark:border-t-gray-800/95"></div>
        </div>
      </div>
    );
  }

  // Send button (when no request is in progress)
  const canSend = (input.trim() || attachments.length > 0) && !isEncoding;
  return (
    <div className="relative pr-3 pl-2 mb-2 group">
      <button
        type="submit"
        disabled={!canSend}
        className={`p-2 rounded-xl transition-all duration-300 ${canSend
          ? 'bg-gradient-to-r from-[#00B14F] to-green-700 hover:from-green-600 hover:to-green-800 shadow-lg shadow-green-500/25 hover:shadow-xl hover:shadow-green-500/40 hover:scale-105 active:scale-95'
          : 'bg-gray-200 dark:bg-gray-700'
          }`}
        title={isEncoding ? 'Processing file…' : 'Send message'}
      >
        <IoSend className={`w-5 h-5 transition-transform duration-200 ${canSend
          ? 'text-white group-hover:scale-110 group-hover:translate-x-0.5'
          : 'text-gray-400 dark:text-gray-500'
          }`} />
      </button>

      {/* Send button tooltip */}
      {canSend && (
        <div className="absolute bottom-full left-1/2 transform -translate-x-1/2 mb-3 px-3 py-2 bg-gray-900/95 dark:bg-gray-800/95 backdrop-blur-sm text-white text-sm rounded-lg opacity-0 group-hover:opacity-100 transition-all duration-300 pointer-events-none whitespace-nowrap shadow-lg border border-gray-700/50">
          <div className="flex items-center gap-2">
            <IoSend className="w-3 h-3" />
            <span className="font-medium">Send message</span>
          </div>

          {/* Tooltip arrow */}
          <div className="absolute top-full left-1/2 transform -translate-x-1/2 w-0 h-0 border-l-4 border-r-4 border-t-4 border-transparent border-t-gray-900/95 dark:border-t-gray-800/95"></div>
        </div>
      )}
    </div>
  );
};

// UI State Management Functions
export const setupOutsideClickHandler = (
  showUploadOptions: boolean,
  dropdownRef: React.RefObject<HTMLDivElement>,
  buttonRef: React.RefObject<HTMLButtonElement>,
  setShowUploadOptions: React.Dispatch<React.SetStateAction<boolean>>
) => {
  const handleClickOutside = (event: MouseEvent) => {
    if (
      showUploadOptions &&
      dropdownRef.current &&
      buttonRef.current &&
      !dropdownRef.current.contains(event.target as Node) &&
      !buttonRef.current.contains(event.target as Node)
    ) {
      setShowUploadOptions(false);
    }
  };

  if (showUploadOptions) {
    document.addEventListener('mousedown', handleClickOutside);
  }

  return () => {
    document.removeEventListener('mousedown', handleClickOutside);
  };
};

export const updateTextareaHeight = (textareaRef: React.RefObject<HTMLTextAreaElement>) => {
  const textarea = textareaRef.current;
  if (textarea) {
    textarea.style.height = 'auto';
    const {scrollHeight} = textarea;
    // Limit max height to 150px (about 6 lines)
    textarea.style.height = `${Math.min(scrollHeight, 150)  }px`;
  }
};

export const setupClipboardHandler = (
  setAttachments: SetFileAttachments,
  handleClipboardPasteEvent: (
    e: ClipboardEvent,
    setAttachments: SetFileAttachments
  ) => Promise<void>
) => {
  const handlePaste = async (e: ClipboardEvent) => {
    await handleClipboardPasteEvent(e, setAttachments);
  };

  document.addEventListener('paste', handlePaste);
  return () => document.removeEventListener('paste', handlePaste);
};

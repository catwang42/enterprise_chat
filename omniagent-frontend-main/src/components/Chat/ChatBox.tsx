'use client';

import React, { useState, useRef, useEffect } from 'react';
import { createPortal } from 'react-dom';
import { IoAttach, IoShareSocialOutline, IoCopyOutline } from 'react-icons/io5';
import {
  FileAttachment,
  MessageVote,
  Message,
  ModelSelection,
  ModelSelectionPermission,
  MessageTypeDetector,
  EnvironmentUtils,
  AgentType,
  ToolSelectionsMap,
} from '@src/types/chat';
import SystemNotification from './SystemNotification';
import WelcomeScreen from './WelcomeScreen';
import { ConversationStats } from './ConversationStats';
import ModelSelector, {
  ModelOption,
  DEFAULT_MODEL,
} from '@src/components/ModelSelector';
import TemperatureSelector, {
  TemperatureSelectionPermission,
} from '@src/components/TemperatureSelector';
import UnifiedLockButton from '@src/components/UnifiedLockButton';
import GoogleDriveFilePicker from '@src/components/GoogleDriveFilePicker';
import SettingsModal from '@src/components/SettingsModal';
import { UnifiedLockStatus } from '@src/services/unifiedLockService';
import {
  buildTextRequestBody,
  buildMultimodalRequestBody,
  buildDataAgentRequestBody,
  ChatRequestParams,
} from '@src/services/chatService';
import { getAgentTypeFromApp } from '@src/hooks/useChatPage';
import { useFileConfig } from '@src/hooks/useFileConfig';

// Import extracted utilities
import {
  processFiles,
  handleFileChange,
  handleClipboardPasteEvent,
  handleDriveUpload,
  handleGoogleDriveFileSelect,
  removeAttachment,
} from './utils/fileUtils';

import {
  fetchModelSelectionPermissions,
  fetchExtendedThinkingPermissions,
  fetchTemperaturePermissions,
} from './utils/permissionUtils';

import {
  renderMessageContent,
  determineMessageType,
} from './utils/messageUtils';

import {
  getBotIcon,
  getBotIconContainer,
  createUploadOptions,
  renderLoadingIndicator,
  renderAttachments,
  renderAttachmentPreview,
  renderNewChatButton,
  renderAttachButton,
  renderSendStopButton,
  setupOutsideClickHandler,
  updateTextareaHeight,
  setupClipboardHandler,
} from './utils/uiUtils';

import {
  getMaxTemperatureForProvider,
  convertToModelSelection,
  resetInputState,
  modelSupportsTemperatureChanges,
} from './utils/modelUtils';

import MarkdownDescription from '@components/MarkdownDescription';

// Environment access now unified through EnvironmentUtils

interface SamplePrompt {
  icon: string;
  text: string;
  description: string;
}

interface QuickAction {
  icon: string;
  label: string;
  action: string;
  isFileUpload?: boolean;
  isExternalLink?: boolean;
}

interface WelcomeConfig {
  agentName: string;
  agentDescription: string;
  samplePrompts: SamplePrompt[];
  quickActions: QuickAction[];
  iconComponent: React.ReactNode;
  layoutVariant: 'grid' | 'centered';
  samplePromptsTitle?: string;
  isTextOnly?: boolean;
  customSection?: {
    description: string;
    buttonLabel: string;
    onButtonClick?: () => void;
  };
  /** Optional custom class for icon container. If provided, replaces default styling. */
  iconContainerClassName?: string;
}

interface ChatBoxProps {
  messages: Message[];
  isLoading: boolean;
  onSendMessage: (
    text: string,
    attachments: FileAttachment[],
    modelSelection?: ModelSelection,
    mcpSelection?: string[],
  ) => Promise<void>;
  onNewChat?: () => void;
  currentThreadId: string | null;
  messageVotes: Record<string, MessageVote>;
  onVote: (messageId: string, voteType: 'up' | 'down') => void;
  userProfile: {
    username: string;
    profileImage: string;
  };
  showWelcome?: boolean;
  welcomeConfig?: WelcomeConfig;
  selectedApp?: {
    name: string;
    icon: JSX.Element;
    description?: React.ReactNode;
  } | null;
  agentName?: string; // Agent name for model selection permissions
  mcpSelection?: string[]; // MCP selection from sidebar
  mcpRanking?: { id: string; rank: number }[]; // Ranking information for enabled MCPs
  toolSelections?: ToolSelectionsMap; // Tool selections for each MCP server (null value means all tools)
  cumulativeTokenCount: number; // Token count tracking
  systemTokens?: number; // System prompt tokens separately
  toolsTokens?: number; // Tools overhead tokens separately
  summarizationCount?: number; // Number of times conversation has been summarized
  latestActualInputTokens?: number; // Actual input_tokens from the most recent API call
  latestActualOutputTokens?: number; // Actual output_tokens from the most recent API call
  // Interrupt functionality
  canInterrupt?: boolean;
  isBackgroundRunning?: boolean;
  onInterrupt?: () => void;
  shareSessionId?: string;
  onShareClick?: (
    sessionId: string,
    e: React.MouseEvent<HTMLButtonElement>,
  ) => void;
  /** When true, shows "Data Agent Locked" indicator instead of model selector */
  useDataAgentLockedDisplay?: boolean;
  /** When true, hides the temperature selector */
  hideTemperature?: boolean;
  onAddMessage?: (text: string, isUser?: boolean) => void;
  /** When provided, the "System Context" option in the dropdown is enabled */
  onOpenSystemContext?: () => void;
}

// Note: Message rendering functions moved to messageUtils.tsx
// All message rendering functions moved to messageUtils.tsx

// Helper function to get user initials from username
const getUserInitials = (username: string): string => {
  const parts = username.split(/[.@_-]/);
  if (parts.length >= 2) {
    return (parts[0][0] + parts[1][0]).toUpperCase();
  }
  return username.substring(0, 2).toUpperCase();
};

// Add color cycling animation styles and custom scrollbar
const customStyles = `
  @keyframes colorCycle {
    0% { color: #00B14F; }  /* Enterprise green */
    33% { color: #4A90E2; } /* Blue */
    66% { color: #F5A623; } /* Orange */
    100% { color: #00B14F; } /* Back to Enterprise green */
  }

  .chat-scroll-container {
    scrollbar-width: thin;
    scrollbar-color: rgba(156, 163, 175, 0.5) transparent;
  }

  .chat-scroll-container::-webkit-scrollbar {
    width: 6px;
  }

  .chat-scroll-container::-webkit-scrollbar-track {
    background: transparent;
  }

  .chat-scroll-container::-webkit-scrollbar-thumb {
    background-color: rgba(156, 163, 175, 0.5);
    border-radius: 3px;
    border: none;
  }

  .chat-scroll-container::-webkit-scrollbar-thumb:hover {
    background-color: rgba(156, 163, 175, 0.7);
  }

  .dark .chat-scroll-container {
    scrollbar-color: rgba(75, 85, 99, 0.5) transparent;
  }

  .dark .chat-scroll-container::-webkit-scrollbar-thumb {
    background-color: rgba(75, 85, 99, 0.5);
  }

  .dark .chat-scroll-container::-webkit-scrollbar-thumb:hover {
    background-color: rgba(75, 85, 99, 0.7);
  }
`;

export default function ChatBox({
  messages,
  isLoading,
  onSendMessage,
  onNewChat,
  currentThreadId,
  messageVotes,
  onVote,
  userProfile,
  showWelcome = false,
  welcomeConfig,
  selectedApp,
  agentName,
  mcpSelection,
  mcpRanking,
  toolSelections,
  cumulativeTokenCount,
  systemTokens,
  toolsTokens,
  summarizationCount,
  latestActualInputTokens,
  latestActualOutputTokens,
  // Interrupt functionality
  canInterrupt,
  isBackgroundRunning,
  onInterrupt,
  shareSessionId,
  onShareClick,
  useDataAgentLockedDisplay = false,
  hideTemperature = false,
  onAddMessage,
  onOpenSystemContext,
}: ChatBoxProps) {
  const [input, setInput] = useState('');
  const [attachments, setAttachments] = useState<FileAttachment[]>([]);
  const [isEncoding, setIsEncoding] = useState(false);
  const [showUploadOptions, setShowUploadOptions] = useState(false);
  const fileConfig = useFileConfig();
  const [isDragging, setIsDragging] = useState(false);
  const [isSystemMenuOpen, setIsSystemMenuOpen] = useState(false);
  const [isSettingsModalOpen, setIsSettingsModalOpen] = useState(false);
  const [menuPosition, setMenuPosition] = useState({ top: 0, right: 0 });
  const systemMenuButtonRef = useRef<HTMLButtonElement>(null);
  const [selectedModel, setSelectedModel] =
    useState<ModelOption>(DEFAULT_MODEL);
  const [modelSelectionPermissions, setModelSelectionPermissions] =
    useState<ModelSelectionPermission | null>(null);
  const [permissionsLoading, setPermissionsLoading] = useState(false);
  const [showGoogleDrivePicker, setShowGoogleDrivePicker] = useState(false);

  // Extended thinking state - TEMPORARILY DISABLED
  const [enableExtendedThinking, setEnableExtendedThinking] = useState(false);
  const [thinkingBudgetTokens, setThinkingBudgetTokens] = useState(10000);

  // Extended thinking permissions
  const [canChangeExtendedThinking, setCanChangeExtendedThinking] =
    useState(true);

  const [isAdmin, setIsAdmin] = useState(false);

  // Temperature state
  const [selectedTemperature, setSelectedTemperature] = useState(0.0);
  const [temperatureSelectionPermissions, setTemperatureSelectionPermissions] =
    useState<TemperatureSelectionPermission | null>(null);
  const [canChangeTemperature, setCanChangeTemperature] = useState(true);

  // Unified lock state
  const [unifiedLockStatus, setUnifiedLockStatus] = useState<UnifiedLockStatus>(
    {
      model_locked: false,
      temperature_locked: false,
      extended_thinking_locked: false,
      any_locked: false,
      all_locked: false,
    },
  );

  // Pagination for messages: show last N by default, load older on scroll up
  const PAGE_SIZE = 20;
  const [visibleCount, setVisibleCount] = useState<number>(PAGE_SIZE);

  // Clamp temperature when provider changes (Anthropic/Google max=1.0; OpenAI/Azure up to 2.0)
  useEffect(() => {
    const max = getMaxTemperatureForProvider(selectedModel.provider);
    setSelectedTemperature((prev) => Math.min(prev, max));
  }, [selectedModel.provider]);

  // Note: Using popup-based OAuth flow instead of URL parameters for better UX

  const chatEndRef = useRef<HTMLDivElement>(null);
  const chatAreaRef = useRef<HTMLDivElement | null>(null);
  const isUserScrollingRef = useRef<boolean>(false);
  const scrollTimeoutRef = useRef<NodeJS.Timeout | null>(null);
  const prevScrollHeightRef = useRef<number>(0);
  const prevScrollTopRef = useRef<number>(0);
  const shouldRestoreScrollRef = useRef<boolean>(false);
  const loadingOlderRef = useRef<boolean>(false);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const imageInputRef = useRef<HTMLInputElement>(null);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const dropZoneRef = useRef<HTMLDivElement>(null);

  // Callback ref to set both chatAreaRef and dropZoneRef
  const setChatAreaRef = (element: HTMLDivElement | null) => {
    chatAreaRef.current = element;
    (dropZoneRef as React.MutableRefObject<HTMLDivElement | null>).current =
      element;
  };

  // Add style tag for color cycling animation and custom scrollbar
  useEffect(() => {
    const style = document.createElement('style');
    style.innerHTML = customStyles;
    document.head.appendChild(style);
    return () => {
      document.head.removeChild(style);
    };
  }, []);

  // Detect user scrolling + load older messages when near top
  useEffect(() => {
    const chatArea = chatAreaRef.current;
    if (!chatArea) return undefined;

    const handleScroll = () => {
      // Clear any existing timeout
      if (scrollTimeoutRef.current) {
        clearTimeout(scrollTimeoutRef.current);
      }

      // Check if user is near the bottom (within 100px)
      const isNearBottom =
        chatArea.scrollHeight - chatArea.scrollTop - chatArea.clientHeight <
        100;

      // If user scrolls up from bottom, mark as manually scrolling
      if (!isNearBottom) {
        isUserScrollingRef.current = true;
      } else {
        // If user scrolls back to bottom, reset the flag after a short delay
        scrollTimeoutRef.current = setTimeout(() => {
          isUserScrollingRef.current = false;
        }, 150);
      }

      // Load older messages when near top
      const nearTop = chatArea.scrollTop <= 100;
      if (
        nearTop &&
        !loadingOlderRef.current &&
        visibleCount < messages.length
      ) {
        loadingOlderRef.current = true;
        prevScrollHeightRef.current = chatArea.scrollHeight;
        prevScrollTopRef.current = chatArea.scrollTop;
        shouldRestoreScrollRef.current = true;
        setVisibleCount((prev) => Math.min(prev + PAGE_SIZE, messages.length));
      }
    };

    chatArea.addEventListener('scroll', handleScroll);
    return () => {
      chatArea.removeEventListener('scroll', handleScroll);
      if (scrollTimeoutRef.current) {
        clearTimeout(scrollTimeoutRef.current);
      }
    };
  }, [messages.length, visibleCount]);

  // Smart auto-scroll: only scroll if user hasn't manually scrolled up
  useEffect(() => {
    // Don't auto-scroll if user has manually scrolled up
    if (isUserScrollingRef.current) {
      return;
    }

    // Auto-scroll to bottom
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  // Fetch model selection permissions when component mounts or agentName changes
  useEffect(() => {
    fetchModelSelectionPermissions(
      agentName,
      setModelSelectionPermissions,
      setSelectedModel,
      setPermissionsLoading,
    );
  }, [agentName]);

  // Fetch extended thinking permissions when agentName changes
  useEffect(() => {
    fetchExtendedThinkingPermissions(
      agentName,
      setCanChangeExtendedThinking,
      setIsAdmin,
      setEnableExtendedThinking,
      setThinkingBudgetTokens,
    );
  }, [agentName]);

  // Fetch temperature permissions when agentName changes
  useEffect(() => {
    fetchTemperaturePermissions(
      agentName,
      setTemperatureSelectionPermissions,
      setCanChangeTemperature,
      setSelectedTemperature,
    );
  }, [agentName]);

  // Individual lock/unlock functions removed - using unified locking system

  // Handle click outside for upload dropdown
  useEffect(() => {
    return setupOutsideClickHandler(
      showUploadOptions,
      dropdownRef,
      buttonRef,
      setShowUploadOptions,
    );
  }, [showUploadOptions]);

  // Clipboard paste handler for images
  useEffect(() => {
    return setupClipboardHandler(setAttachments, (e, setAtts) =>
      handleClipboardPasteEvent(e, setAtts, { config: fileConfig }),
    );
  }, [fileConfig]);

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    const currentInput = input.trim();
    if (!currentInput && attachments.length === 0) return;

    // Reset scroll flag when user sends a message - they want to see the response
    isUserScrollingRef.current = false;

    // Clear input and attachments immediately
    const currentAttachments = [...attachments];
    resetInputState(setInput, setAttachments);

    // Convert selected model to model selection format
    const modelSelection = convertToModelSelection(
      selectedModel,
      selectedTemperature,
      enableExtendedThinking,
      thinkingBudgetTokens,
    );

    // Call the parent's send message handler
    await onSendMessage(
      currentInput,
      currentAttachments,
      modelSelection,
      mcpSelection,
    );
  };

  const handleCopyPayload = () => {
    // Build the exact payload using the shared builder function
    const requestParams: ChatRequestParams = {
      text: input,
      attachments,
      sessionId: currentThreadId || '',
      userId: userProfile.username,
      title: input,
      isFirstMessage: true,
      agentType: getAgentTypeFromApp(
        selectedApp as any,
        AgentType.INSIGHTS_GENERATION,
      ),
      modelSelection: convertToModelSelection(
        selectedModel,
        selectedTemperature,
        enableExtendedThinking,
        thinkingBudgetTokens,
      ) as ModelSelection,
      mcpSelection,
      mcpRanking,
      toolSelections,
      abortSignal: undefined,
    };

    // Use appropriate builder based on agent type
    const { agentType } = requestParams;
    const isDataAgent = agentType === AgentType.INSIGHTS_DATA_AGENT;

    const payload = isDataAgent
      ? buildDataAgentRequestBody(requestParams)
      : attachments.length > 0
        ? buildMultimodalRequestBody(requestParams)
        : buildTextRequestBody(requestParams);

    // Copy to clipboard
    navigator.clipboard
      .writeText(JSON.stringify(payload, null, 2))
      .then(() => {
        // Optional: Show a toast notification or temporary success message
        console.log('Payload copied to clipboard');
      })
      .catch((err) => {
        console.error('Failed to copy payload:', err);
      });
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (input.trim() || attachments.length > 0) {
        handleSend(e);
      }
    }
  };

  // Auto-resize textarea
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // Auto-resize when input changes
  useEffect(() => {
    updateTextareaHeight(textareaRef);
  }, [input]);

  // Drag and drop handlers
  const handleDragEnter = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(true);
  };

  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.currentTarget.contains(e.relatedTarget as Node)) return;
    setIsDragging(false);
  };

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
  };

  const handleDrop = async (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);

    const files = Array.from(e.dataTransfer.files);
    const newAttachments = await processFiles(files, {
      config: fileConfig,
      onEncodingStart: () => setIsEncoding(true),
      onEncodingEnd: () => setIsEncoding(false),
    });
    if (newAttachments) {
      setAttachments((prev) => [...prev, ...newAttachments]);
    }
  };

  const uploadOptions = createUploadOptions(
    imageInputRef,
    fileInputRef,
    setShowUploadOptions,
    setShowGoogleDrivePicker,
    handleDriveUpload,
  );

  // Handle welcome screen interactions
  const handlePromptClick = (promptText: string) => {
    // Reset scroll flag when user interacts with prompts
    isUserScrollingRef.current = false;
    setInput(promptText);
    // Focus the textarea after a short delay to ensure it's rendered
    setTimeout(() => {
      textareaRef.current?.focus();
    }, 100);
  };

  const handleQuickActionClick = (action: string) => {
    // Reset scroll flag when user interacts with quick actions
    isUserScrollingRef.current = false;
    // Handle quick actions - for now just set as input
    setInput(action);
    setTimeout(() => {
      textareaRef.current?.focus();
    }, 100);
  };

  const visibleMessages = messages.slice(-visibleCount);

  // Reset pagination when thread changes
  useEffect(() => {
    setVisibleCount(PAGE_SIZE);
  }, [currentThreadId]);

  // Preserve scroll position when loading older messages
  useEffect(() => {
    if (shouldRestoreScrollRef.current && chatAreaRef.current) {
      const chatArea = chatAreaRef.current;
      const newScrollHeight = chatArea.scrollHeight;
      const delta = newScrollHeight - (prevScrollHeightRef.current || 0);
      chatArea.scrollTop = (prevScrollTopRef.current || 0) + delta;
      shouldRestoreScrollRef.current = false;
      loadingOlderRef.current = false;
    }
  }, [visibleCount]);

  return (
    <div
      id="chat-box"
      className="flex flex-col text-[15px] min-h-0 flex-1 overflow-hidden"
    >
      {/* Chat Header */}
      <div
        id="chat-header"
        className="w-full bg-gradient-to-r from-white/95 via-white/90 to-gray-50/95 dark:from-gray-900/95 dark:via-gray-800/90 dark:to-gray-900/95 backdrop-blur-xl border-b border-gray-200/50 dark:border-gray-700/50 px-6 py-4 flex-shrink-0"
      >
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            {selectedApp?.icon}
            <div>
              <h1 className="text-xl font-bold text-gray-900 dark:text-gray-100">
                {selectedApp?.name || 'Analytics Chat'}
              </h1>
              {selectedApp?.description &&
                (typeof selectedApp.description === 'string' ? (
                  <MarkdownDescription className="text-sm text-gray-600 dark:text-gray-400 mt-0.5">
                    {selectedApp.description}
                  </MarkdownDescription>
                ) : (
                  <div className="text-sm text-gray-600 dark:text-gray-400 mt-0.5">
                    {selectedApp.description}
                  </div>
                ))}
            </div>
          </div>

          {/* Right side buttons */}
          <div className="flex items-center gap-2">
            {/* System Prompt / System Context dropdown */}
            <div className="relative">
              <button
                ref={systemMenuButtonRef}
                type="button"
                onClick={() => {
                  if (!isSystemMenuOpen && systemMenuButtonRef.current) {
                    const rect =
                      systemMenuButtonRef.current.getBoundingClientRect();
                    setMenuPosition({
                      top: rect.bottom + 8,
                      right: window.innerWidth - rect.right,
                    });
                  }
                  setIsSystemMenuOpen((prev) => !prev);
                }}
                className={`flex items-center gap-1.5 px-3 h-9 rounded-xl border border-transparent shadow-sm transition active:scale-95 focus-visible:outline focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:ring-[#00B14F] text-sm font-medium text-gray-700 dark:text-gray-200 ${
                  isSystemMenuOpen
                    ? 'bg-white shadow-md dark:bg-gray-700'
                    : 'bg-white/80 hover:bg-white hover:shadow-md dark:bg-gray-800 dark:hover:bg-gray-700'
                }`}
              >
                <span className="select-none">System Setup</span>
                <span className="text-base leading-none select-none">⚙️</span>
              </button>
            </div>

            {/* Dropdown portal — rendered at document.body so z-index works
                regardless of any stacking contexts (e.g. backdrop-blur) */}
            {isSystemMenuOpen &&
              createPortal(
                <>
                  {/* Transparent overlay catches outside clicks */}
                  <div
                    className="fixed inset-0 z-[9990]"
                    onClick={() => setIsSystemMenuOpen(false)}
                  />
                  {/* Menu panel — styled to match NavigationHeader dropdown */}
                  <div
                    className="fixed w-48 rounded-md shadow-lg bg-white dark:bg-gray-800 ring-1 ring-black ring-opacity-5 z-[9995]"
                    style={{
                      top: menuPosition.top,
                      right: menuPosition.right,
                    }}
                  >
                    <div className="py-1" role="menu">
                      <button
                        type="button"
                        onClick={() => {
                          setIsSystemMenuOpen(false);
                          setIsSettingsModalOpen(true);
                        }}
                        className="group flex items-center w-full px-4 py-2 text-sm text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-700"
                        role="menuitem"
                      >
                        <svg
                          xmlns="http://www.w3.org/2000/svg"
                          fill="none"
                          viewBox="0 0 24 24"
                          strokeWidth={1.5}
                          stroke="currentColor"
                          className="mr-3 h-4 w-4"
                        >
                          <path
                            strokeLinecap="round"
                            strokeLinejoin="round"
                            d="M6.75 7.5l3 2.25-3 2.25m4.5 0h3m-9 8.25h13.5A2.25 2.25 0 0021 18V6a2.25 2.25 0 00-2.25-2.25H5.25A2.25 2.25 0 003 6v12a2.25 2.25 0 002.25 2.25z"
                          />
                        </svg>
                        System Prompt
                      </button>
                      {onOpenSystemContext && (
                        <button
                          type="button"
                          onClick={() => {
                            setIsSystemMenuOpen(false);
                            onOpenSystemContext();
                          }}
                          className="group flex items-center w-full px-4 py-2 text-sm text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-700"
                          role="menuitem"
                        >
                          <svg
                            xmlns="http://www.w3.org/2000/svg"
                            fill="none"
                            viewBox="0 0 24 24"
                            strokeWidth={1.5}
                            stroke="currentColor"
                            className="mr-3 h-4 w-4"
                          >
                            <path
                              strokeLinecap="round"
                              strokeLinejoin="round"
                              d="M19.5 14.25v-2.625a3.375 3.375 0 00-3.375-3.375h-1.5A1.125 1.125 0 0113.5 7.125v-1.5a3.375 3.375 0 00-3.375-3.375H8.25m0 12.75h7.5m-7.5 3H12M10.5 2.25H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 00-9-9z"
                            />
                          </svg>
                          System Context
                        </button>
                      )}
                    </div>
                  </div>
                </>,
                document.body,
              )}
            {/* Share Button - only visible when a session exists */}
            {shareSessionId && onShareClick && (
              <button
                type="button"
                onClick={(event) => onShareClick(shareSessionId, event)}
                title="Share conversation"
                className="flex items-center gap-1 px-3 py-1.5 rounded-full border border-transparent bg-white/80 text-sm font-semibold text-gray-700 shadow-sm transition hover:bg-white dark:bg-gray-800 dark:text-gray-100 dark:hover:bg-gray-700 focus-visible:outline focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:ring-[#00B14F]"
              >
                <IoShareSocialOutline className="w-4 h-4" />
                <span className="hidden sm:inline">Share</span>
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Chat area with drag and drop zone */}
      <div
        id="chat-area"
        ref={setChatAreaRef}
        className={`flex-1 min-h-0 w-full overflow-y-auto relative px-6 chat-scroll-container ${isDragging ? 'bg-gray-100 dark:bg-gray-800' : ''}`}
        onDragEnter={handleDragEnter}
        onDragLeave={handleDragLeave}
        onDragOver={handleDragOver}
        onDrop={handleDrop}
      >
        {isDragging && (
          <div className="absolute inset-0 bg-gray-100 dark:bg-gray-800 bg-opacity-90 dark:bg-opacity-90 flex items-center justify-center border-2 border-dashed border-gray-300 dark:border-gray-600 rounded-lg z-10">
            <div className="text-center">
              <IoAttach className="mx-auto h-12 w-12 text-gray-400 dark:text-gray-500" />
              <p className="mt-2 text-sm text-gray-600 dark:text-gray-400">
                Drop your files here
              </p>
            </div>
          </div>
        )}

        {/* Welcome Screen or Messages */}
        {showWelcome && messages.length === 0 && welcomeConfig ? (
          <WelcomeScreen
            agentName={welcomeConfig.agentName}
            agentDescription={welcomeConfig.agentDescription}
            samplePrompts={welcomeConfig.samplePrompts}
            quickActions={welcomeConfig.quickActions}
            onPromptClick={handlePromptClick}
            onQuickActionClick={handleQuickActionClick}
            fileInputRef={fileInputRef}
            iconComponent={welcomeConfig.iconComponent}
            layoutVariant={welcomeConfig.layoutVariant}
            samplePromptsTitle={welcomeConfig.samplePromptsTitle}
            isTextOnly={welcomeConfig.isTextOnly}
            customSection={welcomeConfig.customSection}
            iconContainerClassName={welcomeConfig.iconContainerClassName}
          />
        ) : (
          <div id="chat-messages" className="space-y-6 w-full pt-6 pb-4">
            {visibleMessages.map((message, index) => {
              // Skip tool response messages that should be combined with previous tool call
              if (
                MessageTypeDetector.shouldCombineWithPrevious(
                  message,
                  visibleMessages,
                  index,
                )
              ) {
                return null;
              }

              // Handle system notifications with special styling
              if (message.isNotification) {
                return (
                  <SystemNotification
                    key={index}
                    message={message}
                    onDismiss={(dismissedMessage) => {
                      // Optional: Remove the message from the messages array
                      // This would require a callback to the parent component
                      console.log('Notification dismissed:', dismissedMessage);
                    }}
                  />
                );
              }

              return (
                <div
                  key={index}
                  className={`flex items-start gap-3 ${message.isUser ? 'flex-row-reverse' : 'flex-row'}`}
                >
                  {/* User/Bot Icon with Name */}
                  <div className="flex flex-col items-center gap-1 min-w-[60px]">
                    {message.isUser ? (
                      <>
                        <div className="w-10 h-10 rounded-full bg-white border-2 border-[#00B14F] flex items-center justify-center overflow-hidden">
                          {userProfile.profileImage ? (
                            <img
                              src={userProfile.profileImage}
                              alt={userProfile.username}
                              className="w-full h-full object-cover"
                            />
                          ) : (
                            <span className="text-lg font-medium text-[#00B14F]">
                              {getUserInitials(userProfile.username)}
                            </span>
                          )}
                        </div>
                        <span className="text-xs font-medium text-gray-700 dark:text-gray-300">
                          {userProfile.username}
                        </span>
                      </>
                    ) : (
                      <>
                        {message.sender ? (
                          <div
                            className="w-10 h-10 rounded-full bg-gray-100 dark:bg-gray-700 border-2 border-gray-400 dark:border-gray-500 flex items-center justify-center"
                            aria-label={message.sender}
                          >
                            <span className="text-sm font-medium text-gray-600 dark:text-gray-300">
                              {getUserInitials(message.sender)}
                            </span>
                          </div>
                        ) : (
                          <div className={getBotIconContainer(selectedApp)}>
                            {getBotIcon(selectedApp)}
                          </div>
                        )}
                        <span className="text-xs font-medium text-gray-700 dark:text-gray-300 whitespace-nowrap">
                          {message.sender ?? (
                            <>
                              BRI<span className="text-[#00B14F]">X</span> Bot
                            </>
                          )}
                        </span>
                      </>
                    )}
                  </div>

                  {/* Message Content */}
                  <div
                    className={`flex flex-col w-full ${
                      // Give more space to visualization messages (iframes, charts)
                      !message.isUser &&
                      (message.text?.includes('<iframe') ||
                        determineMessageType(message) === 'htmlImages' ||
                        determineMessageType(message) ===
                          'toolResponseVisualization')
                        ? 'max-w-[95%]'
                        : 'max-w-[80%]'
                    } ${message.isUser ? 'items-end' : 'items-start'}`}
                  >
                    {message.attachments &&
                      message.attachments.length > 0 &&
                      renderAttachments(message.attachments)}

                    {(message.text || (message as any).toolResponse) &&
                      renderMessageContent(
                        message,
                        index,
                        visibleMessages,
                        currentThreadId,
                        messageVotes,
                        onVote,
                        selectedApp?.name,
                      )}
                  </div>
                </div>
              );
            })}
            <div ref={chatEndRef} />

            {/* Loading indicator */}
            {isLoading && renderLoadingIndicator(selectedApp)}
          </div>
        )}
      </div>

      {/* Background-run indicator: the previous turn is still executing on
          the backend after the user navigated away and came back. */}
      {isBackgroundRunning && (
        <div className="w-full bg-amber-50 dark:bg-amber-950/40 border-t border-amber-200 dark:border-amber-800 px-6 py-2 text-sm text-amber-800 dark:text-amber-200 flex items-center gap-2">
          <span className="inline-block h-2 w-2 rounded-full bg-amber-500 animate-pulse" />
          Still working on the previous response… messages will refresh when it
          completes.
        </div>
      )}

      {/* Input area */}
      <div className="w-full border-t border-gray-200/50 dark:border-gray-700/50 bg-gradient-to-r from-white/95 via-white/90 to-gray-50/95 dark:from-gray-900/95 dark:via-gray-800/90 dark:to-gray-900/95 backdrop-blur-xl px-6 py-4 flex-shrink-0">
        <form onSubmit={handleSend} className="relative">
          {/* Attachments preview / encoding spinner */}
          {(attachments.length > 0 || isEncoding) &&
            renderAttachmentPreview(
              attachments,
              setAttachments,
              removeAttachment,
              isEncoding,
            )}

          <div className="flex items-end bg-white/80 dark:bg-gray-800/80 backdrop-blur-sm rounded-2xl border border-gray-200/50 dark:border-gray-600/50 hover:border-[#00B14F] dark:hover:border-[#00B14F] focus-within:border-[#00B14F] focus-within:ring-2 focus-within:ring-[#00B14F]/20 transition-all duration-300 shadow-lg">
            {/* Clip icon button */}
            {renderAttachButton(
              buttonRef,
              showUploadOptions,
              setShowUploadOptions,
              dropdownRef,
              uploadOptions,
            )}

            <textarea
              ref={textareaRef}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={`Enter a prompt for ${
                selectedApp?.name || 'Insights Lab'
              }...`}
              className="flex-1 px-2 py-3 bg-transparent text-gray-900 dark:text-gray-100 focus:outline-none text-[15px] placeholder-gray-400 dark:placeholder-gray-500 resize-none overflow-y-auto min-h-[20px] max-h-[150px]"
              rows={1}
            />

            {/* Send/Stop button */}
            {renderSendStopButton(
              canInterrupt || false,
              onInterrupt,
              input,
              attachments,
              isEncoding,
            )}
          </div>
        </form>

        {/* Model/temperature/extended panel - unified layout with consistent styling */}
        <div className="flex items-center justify-between mt-2">
          <div className="flex items-center gap-2">
            {/* Data Agent Locked Display - shown when useDataAgentLockedDisplay is true */}
            {useDataAgentLockedDisplay ? (
              <div className="relative z-[100] !min-w-[220px]">
                <div
                  className="flex items-center gap-2 px-2 py-1.5 text-sm backdrop-blur-sm border rounded-xl shadow-sm transition-all duration-200 ease-out bg-orange-100/20 dark:bg-orange-900/30 border-orange-200 dark:border-orange-700 cursor-not-allowed"
                  title="Locked by Data Agent"
                >
                  <span className="flex-shrink-0">
                    <div className="w-4 h-4 rounded-full bg-gradient-to-br from-purple-400 to-blue-500 flex items-center justify-center shadow-sm">
                      <span className="text-white text-[10px] font-bold">
                        DA
                      </span>
                    </div>
                  </span>
                  <span className="font-medium tracking-wide text-orange-700 dark:text-orange-300">
                    Data Agent
                  </span>
                  <div className="flex items-center gap-1">
                    <span className="text-orange-600 dark:text-orange-400 text-xs">
                      🔒
                    </span>
                    <span className="text-orange-600 dark:text-orange-400 text-xs font-medium">
                      Locked
                    </span>
                  </div>
                </div>
                <div className="absolute top-full left-0 mt-1 px-2 py-1 bg-orange-100/90 dark:bg-orange-900/50 border border-orange-200/50 dark:border-orange-700/50 rounded-lg text-xs text-orange-700 dark:text-orange-300 whitespace-nowrap z-[9999] opacity-0 hover:opacity-100 transition-opacity pointer-events-none">
                  Locked by Data Agent
                </div>
              </div>
            ) : (
              /* Standard Model Selector - For Insights Lab, always show ModelSelector (user-level locks use unifiedLockStatus)
                  For other tiles, show if can_change_model or locked_model exists */
              (agentName === 'insights_generation' ||
                modelSelectionPermissions?.can_change_model ||
                modelSelectionPermissions?.locked_model) && (
                <div id="tour-model-selector">
                  <ModelSelector
                    selectedModel={selectedModel}
                    onModelChange={setSelectedModel}
                    className="!min-w-[220px]"
                    isLocked={unifiedLockStatus.model_locked}
                    lockedBy={
                      agentName === 'insights_generation'
                        ? unifiedLockStatus.model_locked_by || 'you'
                        : unifiedLockStatus.model_locked_by || 'admin'
                    }
                    canChangeModel={
                      agentName === 'insights_generation'
                        ? !unifiedLockStatus.model_locked // User can change if not locked
                        : modelSelectionPermissions?.can_change_model || false
                    }
                    agentName={agentName}
                  />
                </div>
              )
            )}

            {/* Temperature Selector - Hide for models that don't support temperature changes or when hideTemperature is true */}
            {!hideTemperature &&
              modelSupportsTemperatureChanges(selectedModel) &&
              (temperatureSelectionPermissions?.can_change_temperature ||
                temperatureSelectionPermissions?.locked_temperature) && (
                <div id="tour-temperature-selector">
                  <TemperatureSelector
                    selectedTemperature={selectedTemperature}
                    onTemperatureChange={setSelectedTemperature}
                    className=""
                    isLocked={unifiedLockStatus.temperature_locked}
                    lockedBy={
                      agentName === 'insights_generation'
                        ? unifiedLockStatus.temperature_locked_by || 'you'
                        : unifiedLockStatus.temperature_locked_by || 'admin'
                    }
                    canChangeTemperature={
                      agentName === 'insights_generation'
                        ? !unifiedLockStatus.temperature_locked // User can change if not locked
                        : canChangeTemperature
                    }
                    agentName={agentName}
                    scaleMax={
                      selectedModel.provider === 'anthropic' ||
                      selectedModel.provider === 'google'
                        ? 1.0
                        : 2.0
                    }
                  />
                </div>
              )}

            {/* Extended Thinking Controls - TEMPORARILY HIDDEN */}
            {/* TODO: Re-enable this when Extended Thinking is ready
            {selectedModel.supportsExtendedThinking && (
              <div className={`rounded-xl border shadow-sm backdrop-blur-sm transition-all duration-200 flex items-center gap-2 px-2 py-1.5 opacity-50 cursor-not-allowed border-gray-300 dark:border-gray-500 bg-gray-100/50 dark:bg-gray-700/50`}
                title="🚧 Extended Thinking is temporarily under maintenance and unavailable">
                <label className="flex items-center gap-2 cursor-not-allowed">
                  <input
                    type="checkbox"
                    checked={false}
                    onChange={() => { }} // Disabled functionality
                    disabled={true}
                    className="w-4 h-4 text-gray-400 bg-gray-100 border-gray-300 rounded cursor-not-allowed opacity-50"
                  />
                  <span className="text-sm font-medium flex items-center gap-1 text-gray-500 dark:text-gray-400">
                    <span className="relative">
                      <span className="text-orange-400 text-[14px]">🚧</span>
                    </span>
                    <span className="hidden sm:inline">Extended Thinking</span>
                    <span className="text-xs text-orange-500">(Under Maintenance)</span>
                  </span>
                </label>

                {false && (
                  <div className="flex items-center gap-1">
                    <select
                      value={thinkingBudgetTokens}
                      onChange={(e) => setThinkingBudgetTokens(Number(e.target.value))}
                      disabled={unifiedLockStatus.extended_thinking_locked && !canChangeExtendedThinking}
                      className="ml-2 px-2 py-1 text-xs bg-gray-50 dark:bg-gray-700 border border-gray-300 dark:border-gray-600 rounded focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500 disabled:opacity-50 disabled:cursor-not-allowed"
                      title="Thinking Budget: Controls how deeply the AI can reason before responding. Higher = more thorough analysis but slower response."
                    >
                      <option value={5000}>5k - Quick</option>
                      <option value={10000}>10k - Balanced</option>
                      <option value={20000}>20k - Deep</option>
                      <option value={50000}>50k - Maximum</option>
                    </select>
                    <div className="group relative">
                      <span className="text-gray-400 hover:text-gray-600 cursor-help text-xs">ℹ️</span>
                      <div className="absolute bottom-full left-1/2 transform -translate-x-1/2 mb-2 px-3 py-2 bg-gray-900 text-white text-xs rounded-lg opacity-0 invisible group-hover:opacity-100 group-hover:visible transition-all duration-200 whitespace-nowrap z-50 shadow-lg">
                        <div className="font-semibold mb-1">Thinking Budget</div>
                        <div className="space-y-1 text-left">
                          <div>5k: Quick responses</div>
                          <div>10k: Balanced (default)</div>
                          <div>20k: Deeper analysis</div>
                          <div>50k: Maximum reasoning</div>
                        </div>
                        <div className="absolute top-full left-1/2 transform -translate-x-1/2 w-0 h-0 border-l-4 border-r-4 border-t-4 border-transparent border-t-gray-900"></div>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            )}
            */}
          </div>

          {/* Right side with lock button and Enter instructions */}
          <div className="flex items-center gap-3">
            {/* Copy payload button */}
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={handleCopyPayload}
                title="Copy payload to clipboard"
                className="p-1 text-gray-500 hover:text-gray-700 dark:text-gray-400 dark:hover:text-gray-200 transition-colors rounded hover:bg-gray-100 dark:hover:bg-gray-700"
              >
                <IoCopyOutline className="w-4 h-4" />
              </button>
            </div>
            {/* Token Usage Display */}
            <div className="flex items-center gap-1">
              <ConversationStats
                cumulativeTokenCount={cumulativeTokenCount}
                systemTokens={systemTokens}
                toolsTokens={toolsTokens}
                summarizationCount={summarizationCount}
                latestActualInputTokens={latestActualInputTokens}
                latestActualOutputTokens={latestActualOutputTokens}
                contextLimit={selectedModel.contextWindow || 128000}
                sessionId={shareSessionId}
                modelId={selectedModel.id}
                onSummarizationStart={(text) => onAddMessage?.(text, true)}
                onSummarizeComplete={(summaryText) => {
                  onSendMessage(
                    summaryText,
                    [],
                    convertToModelSelection(
                      selectedModel,
                      selectedTemperature,
                      enableExtendedThinking,
                      thinkingBudgetTokens,
                    ),
                  );
                }}
              />
            </div>

            {/* Unified Lock Button - positioned on the right side */}
            {agentName && (
              <UnifiedLockButton
                agentName={agentName}
                currentConfiguration={{
                  model_provider: selectedModel.provider,
                  model_name: selectedModel.name,
                  model_id: selectedModel.id,
                  temperature: selectedTemperature,
                  enable_extended_thinking: false, // Temporarily disabled for maintenance
                  thinking_budget_tokens: thinkingBudgetTokens,
                }}
                onLockStateChange={setUnifiedLockStatus}
                className=""
                size="sm"
              />
            )}

            {/* Enter instructions */}
            <div className="text-xs text-gray-500 dark:text-gray-400">
              <span className="font-semibold text-[#00B14F] dark:text-green-400">
                Enter
              </span>{' '}
              to send •{' '}
              <span className="font-semibold text-[#00B14F] dark:text-green-400">
                Shift+Enter
              </span>{' '}
              for new line
            </div>
          </div>
        </div>
      </div>

      {/* Hidden file inputs */}
      <div>
        <input
          ref={fileInputRef}
          type="file"
          multiple
          accept=".csv,.tsv,.json,.txt,.md,.log,.pdf,.sql,.ipynb,.py,.r,.R,.jl,.scala,.yaml,.yml,.toml,.ini,.properties,.sh,.bash,.xml,.html,.htm,.js,.ts,.parquet,.avro,.feather,.arrow,.xlsx,.xls,.docx,.doc,.pptx,.ppt,.jpg,.jpeg,.png,.gif,.webp,.svg,.bmp,.tiff,.tif"
          onChange={(e) =>
            handleFileChange(e, 'file', setAttachments, setShowUploadOptions, {
              config: fileConfig,
              onEncodingStart: () => setIsEncoding(true),
              onEncodingEnd: () => setIsEncoding(false),
            })
          }
          className="hidden"
        />
        <input
          ref={imageInputRef}
          type="file"
          multiple
          accept="image/*"
          onChange={(e) =>
            handleFileChange(e, 'image', setAttachments, setShowUploadOptions, {
              config: fileConfig,
              onEncodingStart: () => setIsEncoding(true),
              onEncodingEnd: () => setIsEncoding(false),
            })
          }
          className="hidden"
        />
      </div>

      {/* Google Drive File Picker Modal */}
      <GoogleDriveFilePicker
        isOpen={showGoogleDrivePicker}
        onClose={() => setShowGoogleDrivePicker(false)}
        onFileSelect={(file) =>
          handleGoogleDriveFileSelect(file, setAttachments)
        }
      />

      {/* Settings Modal - rendered via portal at document.body to avoid any CSS stacking context issues */}
      {isSettingsModalOpen &&
        createPortal(
          <SettingsModal
            isOpen={true}
            onClose={() => setIsSettingsModalOpen(false)}
            initialSection="system-prompts"
            initialAgent={agentName}
          />,
          document.body,
        )}
    </div>
  );
}

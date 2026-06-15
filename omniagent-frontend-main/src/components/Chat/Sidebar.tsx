'use client';

import { useState, useEffect, useMemo, useRef } from 'react';
import { HiOutlineMenu } from 'react-icons/hi';
import {
  IoClose,
  IoPencil,
  IoCheckmark,
  IoSearchOutline,
  IoShareSocialOutline,
  IoDownloadOutline,
} from 'react-icons/io5';
import { BiTime, BiCalendar, BiHistory } from 'react-icons/bi';

// Shared App interface compatible with ChatBox
export interface App {
  name: string;
  icon: JSX.Element;
  active: boolean;
  description?: React.ReactNode;
  suggested?: string[];
}

interface ADKSession {
  id: number;
  session_id: string;
  title: string; // app_name (agent type) - used as fallback display
  conversation_title?: string | null; // user-editable custom title
  created_at: string | null;
  metadata_json?: { source?: string; permalink?: string; channel_name?: string } | null;
}

interface SidebarProps {
  selectedApp: App | null;
  onAppClick: (app: App) => void;
  adkSessions: ADKSession[];
  selectedAdkSession: ADKSession | null;
  onSessionClick: (session: ADKSession) => void;
  onDelete: (sessionId: string, e: React.MouseEvent) => void;
  onShare?: (sessionId: string, e: React.MouseEvent) => void;
  onExport?: (sessionId: string, e: React.MouseEvent) => void;
  onRename?: (sessionId: string, newTitle: string) => Promise<void>;
  onNewChat?: () => void;
}

// Helper function to group sessions by time
const groupSessionsByTime = (sessions: ADKSession[]) => {
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const yesterday = new Date(today.getTime() - 24 * 60 * 60 * 1000);
  const lastWeek = new Date(today.getTime() - 7 * 24 * 60 * 60 * 1000);

  const groups = {
    today: [] as ADKSession[],
    yesterday: [] as ADKSession[],
    lastWeek: [] as ADKSession[],
    earlier: [] as ADKSession[],
  };

  sessions.forEach((session) => {
    if (!session.created_at) {
      groups.earlier.push(session);
      return;
    }

    const sessionDate = new Date(session.created_at);
    const sessionDay = new Date(
      sessionDate.getFullYear(),
      sessionDate.getMonth(),
      sessionDate.getDate(),
    );

    if (sessionDay.getTime() === today.getTime()) {
      groups.today.push(session);
    } else if (sessionDay.getTime() === yesterday.getTime()) {
      groups.yesterday.push(session);
    } else if (sessionDate.getTime() >= lastWeek.getTime()) {
      groups.lastWeek.push(session);
    } else {
      groups.earlier.push(session);
    }
  });

  return groups;
};

interface SessionGroupProps {
  title: string;
  icon: JSX.Element;
  sessions: ADKSession[];
  isCollapsed: boolean;
  onToggle: () => void;
  selectedAdkSessionId: string | undefined;
  onSessionClick: (session: ADKSession) => void;
  isRenaming: string | null;
  renameValue: string;
  onRenameChange: (value: string) => void;
  onRenameSave: (
    sessionId: string,
    e: React.KeyboardEvent | React.MouseEvent,
  ) => void;
  onRenameCancel: (e: React.KeyboardEvent | React.MouseEvent) => void;
  onRenameStart: (
    sessionId: string,
    currentTitle: string,
    e: React.MouseEvent,
  ) => void;
  onShare?: (sessionId: string, e: React.MouseEvent) => void;
  onExport?: (sessionId: string, e: React.MouseEvent) => void;
  onDelete: (sessionId: string, e: React.MouseEvent) => void;
  getDisplayTitle: (session: ADKSession) => string;
  appIcon: JSX.Element;
}

function SessionGroup({
  title,
  icon,
  sessions,
  isCollapsed,
  onToggle,
  selectedAdkSessionId,
  onSessionClick,
  isRenaming,
  renameValue,
  onRenameChange,
  onRenameSave,
  onRenameCancel,
  onRenameStart,
  onShare,
  onExport,
  onDelete,
  getDisplayTitle,
  appIcon,
}: SessionGroupProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [hoveredId, setHoveredId] = useState<string | null>(null);

  return (
    <div>
      <button
        onClick={onToggle}
        className="flex items-center gap-2 mb-3 px-1 w-full hover:bg-gray-50/50 dark:hover:bg-gray-800/30 rounded-md py-1 transition-colors duration-200 group"
      >
        <span className="text-gray-400 dark:text-gray-500 group-hover:text-gray-500 dark:group-hover:text-gray-400 transition-colors">
          {icon}
        </span>
        <h3 className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider group-hover:text-gray-600 dark:group-hover:text-gray-300 transition-colors">
          {title} ({sessions.length})
        </h3>
        <div
          className={`ml-auto transform transition-transform duration-200 ${isCollapsed ? '-rotate-90' : 'rotate-0'}`}
        >
          <svg
            className="w-3 h-3 text-gray-400"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2}
              d="M19 9l-7 7-7-7"
            />
          </svg>
        </div>
      </button>
      <div
        className={`overflow-hidden transition-all duration-300 ${isCollapsed ? 'max-h-0 opacity-0' : 'max-h-[2000px] opacity-100'}`}
      >
        {sessions.length === 0 ? (
          <div className="px-3 py-4 text-center">
            <p className="text-xs text-gray-400 dark:text-gray-500 italic">
              No conversations yet
            </p>
          </div>
        ) : (
          <div className="space-y-1">
            {sessions.map((session) => (
              <div
                key={session.session_id}
                className={`flex items-center gap-3 px-3 h-10 rounded-xl text-sm transition-all duration-200 cursor-pointer border
               ${
                 selectedAdkSessionId === session.session_id
                   ? 'bg-[#00B14F]/8 dark:bg-[#00B14F]/12 border-[#00B14F]/25 dark:border-[#00B14F]/35 shadow-sm ring-1 ring-[#00B14F]/20'
                   : 'hover:bg-gray-100/70 dark:hover:bg-gray-700/50 border-transparent hover:border-gray-200/60 dark:hover:border-gray-600/60 hover:shadow-sm'
               }
               text-gray-900 dark:text-gray-100`}
                onClick={() => onSessionClick(session)}
                onMouseEnter={() => setHoveredId(session.session_id)}
                onMouseLeave={() => setHoveredId(null)}
              >
                {isRenaming === session.session_id ? (
                  <div
                    className="flex items-center gap-2 w-full"
                    onClick={(e) => e.stopPropagation()}
                  >
                    <span className="flex-shrink-0 w-5 h-5">{appIcon}</span>
                    <input
                      ref={inputRef}
                      className="flex-1 bg-transparent border-b border-gray-300 dark:border-gray-600 text-gray-900 dark:text-gray-100 px-1 py-0.5 focus:outline-none focus:border-[#00B14F]"
                      value={renameValue}
                      onChange={(e) => onRenameChange(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter')
                          onRenameSave(session.session_id, e);
                        if (e.key === 'Escape') onRenameCancel(e);
                      }}
                      autoFocus
                    />
                    <button
                      className="text-[#00B14F] hover:text-[#00B14F]/80 p-1 rounded transition-colors"
                      onClick={(e) => onRenameSave(session.session_id, e)}
                      title="Save"
                    >
                      <IoCheckmark size={16} />
                    </button>
                    <button
                      className="text-gray-400 hover:text-gray-600 dark:text-gray-500 dark:hover:text-gray-400 p-1 rounded transition-colors"
                      onClick={onRenameCancel}
                      title="Cancel"
                    >
                      <IoClose size={14} />
                    </button>
                  </div>
                ) : (
                  <>
                    <span className="flex items-center gap-3 flex-1 min-w-0">
                      <span className="flex-shrink-0 w-5 h-5 opacity-80">
                        {appIcon}
                      </span>
                      <span className="truncate font-medium">
                        {getDisplayTitle(session)}
                      </span>
                    </span>
                    <div className={`${hoveredId === session.session_id ? 'flex' : 'hidden'} items-center gap-1 flex-shrink-0`}>
                      {session.metadata_json?.source?.toLowerCase() === 'slack' &&
                        session.metadata_json?.permalink && (
                          <a
                            href={session.metadata_json.permalink}
                            target="_blank"
                            rel="noreferrer"
                            onClick={(e) => e.stopPropagation()}
                            title={`Open in Slack${session.metadata_json.channel_name ? ` · ${session.metadata_json.channel_name}` : ''}`}
                            className="p-1.5 rounded-md hover:bg-gray-100 dark:hover:bg-gray-600 transition-all duration-200"
                          >
                            <img
                              src="/images/slack-icon.svg"
                              alt="Slack"
                              className="w-3.5 h-3.5 opacity-70 hover:opacity-100"
                            />
                          </a>
                        )}
                      {onShare && (
                        <button
                          className="text-gray-400 hover:text-blue-500 dark:text-gray-500 dark:hover:text-blue-400 p-1.5 rounded-md hover:bg-gray-100 dark:hover:bg-gray-600 transition-all duration-200"
                          onClick={(e) => onShare(session.session_id, e)}
                          title="Share"
                        >
                          <IoShareSocialOutline size={14} />
                        </button>
                      )}
                      <button
                        className="text-gray-400 hover:text-[#00B14F] dark:text-gray-500 dark:hover:text-[#00B14F] p-1.5 rounded-md hover:bg-gray-100 dark:hover:bg-gray-600 transition-all duration-200"
                        onClick={(e) =>
                          onRenameStart(
                            session.session_id,
                            getDisplayTitle(session),
                            e,
                          )
                        }
                        title="Rename"
                      >
                        <IoPencil size={14} />
                      </button>
                      {onExport && (
                        <button
                          className="text-gray-400 hover:text-purple-500 dark:text-gray-500 dark:hover:text-purple-400 p-1.5 rounded-md hover:bg-gray-100 dark:hover:bg-gray-600 transition-all duration-200"
                          onClick={(e) => onExport(session.session_id, e)}
                          title="Export"
                        >
                          <IoDownloadOutline size={14} />
                        </button>
                      )}
                      <button
                        className="text-gray-400 hover:text-red-500 dark:text-gray-500 dark:hover:text-red-400 p-1.5 rounded-md hover:bg-gray-100 dark:hover:bg-gray-600 transition-all duration-200"
                        onClick={(e) => onDelete(session.session_id, e)}
                        title="Delete"
                      >
                        <IoClose size={14} />
                      </button>
                    </div>
                  </>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export default function Sidebar({
  selectedApp,
  onAppClick,
  adkSessions,
  selectedAdkSession,
  onSessionClick,
  onDelete,
  onShare,
  onExport,
  onRename,
  onNewChat,
}: SidebarProps) {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [hamburgerHovered, setHamburgerHovered] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [isSearchFocused, setIsSearchFocused] = useState(false);

  const [isRenaming, setIsRenaming] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState('');

  // Helper to get display title: conversation_title if set, otherwise app_name (title)
  const getDisplayTitle = (session: ADKSession) => {
    return session.conversation_title || session.title;
  };

  // Persistent collapsed state for each group
  const [groupCollapsedState, setGroupCollapsedState] = useState({
    today: false,
    yesterday: true,
    lastWeek: true,
    earlier: true,
  });

  // Auto-collapse on small screens
  useEffect(() => {
    const handleResize = () => {
      if (window.innerWidth < 768) {
        setSidebarCollapsed(true);
      }
    };

    handleResize(); // Check on mount
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []);

  const handleRename = (
    sessionId: string,
    currentDisplayTitle: string,
    e: React.MouseEvent,
  ) => {
    e.stopPropagation();
    setIsRenaming(sessionId);
    // Initialize with the custom title if it exists, otherwise use the display title
    setRenameValue(currentDisplayTitle);
  };

  const handleRenameSave = async (
    sessionId: string,
    e: React.KeyboardEvent | React.MouseEvent,
  ) => {
    e.stopPropagation();
    if (!renameValue.trim()) return;

    if (onRename) {
      try {
        await onRename(sessionId, renameValue.trim());
      } catch (error) {
        console.error('Failed to rename session:', error);
      }
    }

    setIsRenaming(null);
    setRenameValue('');
  };

  const handleRenameCancel = (e: React.KeyboardEvent | React.MouseEvent) => {
    e.stopPropagation();
    setIsRenaming(null);
    setRenameValue('');
  };

  // Filter and group sessions
  const { filteredSessions, groupedSessions } = useMemo(() => {
    // Filter sessions by search query - search in both conversation_title and app_name
    const filtered = adkSessions.filter((session) =>
      getDisplayTitle(session)
        .toLowerCase()
        .includes(searchQuery.toLowerCase()),
    );

    // Group the filtered sessions
    const grouped = groupSessionsByTime(filtered);

    return { filteredSessions: filtered, groupedSessions: grouped };
  }, [adkSessions, searchQuery]);

  const appIcon = selectedApp?.icon || (
    <span
      className="inline-flex items-center justify-center text-lg bg-[#00B14F]/10 rounded-full border border-[#00B14F]/20 mr-1 align-middle"
      style={{
        color: '#00B14F',
        width: 22,
        height: 22,
        lineHeight: '22px',
      }}
    >
      💬
    </span>
  );

  return (
    <>
      {/* Mobile overlay backdrop */}
      {!sidebarCollapsed && (
        <div
          className="fixed inset-0 bg-black bg-opacity-50 z-[9000] md:hidden"
          onClick={() => setSidebarCollapsed(true)}
        />
      )}

      <aside
        className={`h-full flex flex-col text-[15px] bg-gradient-to-b from-white/95 via-white/90 to-gray-50/95 dark:from-gray-900/95 dark:via-gray-800/90 dark:to-gray-900/95 backdrop-blur-xl border-r border-gray-200/50 dark:border-gray-700/50 shadow-xl transition-all duration-300 ease-in-out ${
          sidebarCollapsed ? 'w-16' : 'w-64 sm:w-72 lg:w-80 xl:w-96'
        } ${
          // On mobile, use fixed positioning when expanded
          !sidebarCollapsed
            ? 'md:relative fixed md:translate-x-0 z-[9001]'
            : 'relative'
        }`}
      >
        {/* Header Section */}
        <div className="flex items-center justify-between px-4 py-4 border-b border-gray-200/30 dark:border-gray-700/30 mb-2 relative">
          <div className="flex items-center gap-3">
            <button
              className="flex items-center justify-center h-9 w-9 rounded-lg hover:bg-gray-100/80 dark:hover:bg-gray-700/80 transition-all duration-200 hover:shadow-sm border border-transparent hover:border-gray-200/50 dark:hover:border-gray-600/50"
              onClick={() => setSidebarCollapsed((v) => !v)}
              aria-label="Toggle sidebar"
              onMouseEnter={() => setHamburgerHovered(true)}
              onMouseLeave={() => setHamburgerHovered(false)}
            >
              <HiOutlineMenu
                size={18}
                className="text-gray-600 dark:text-gray-400"
              />
            </button>
            {!sidebarCollapsed && (
              <h1 className="font-semibold text-gray-900 dark:text-gray-100 tracking-tight">
                Conversations
              </h1>
            )}
          </div>

          {/* Suggestion tooltip */}
          {hamburgerHovered && (
            <div className="absolute left-16 top-4 z-50 bg-gray-900 dark:bg-gray-700 text-white text-xs px-2 py-1 rounded-md shadow-lg whitespace-nowrap animate-in fade-in-0 slide-in-from-left-2 duration-200">
              {sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              <div className="absolute left-0 top-1/2 -translate-y-1/2 -translate-x-1 w-0 h-0 border-t-2 border-b-2 border-r-4 border-transparent border-r-gray-900 dark:border-r-gray-700"></div>
            </div>
          )}
        </div>

        {/* Only show sidebar content if expanded */}
        {!sidebarCollapsed && (
          <>
            {/* Scrollable content area */}
            <div className="flex-1 flex flex-col min-h-0 px-4">
              {/* New Chat Button */}
              {onNewChat && (
                <div id="tour-new-chat" className="flex-shrink-0 mb-3">
                  <button
                    type="button"
                    onClick={onNewChat}
                    className="w-full flex items-center justify-center gap-3 px-4 py-3 rounded-xl border border-gray-200/60 dark:border-gray-700/60 bg-gray-50/50 dark:bg-gray-800/50 hover:bg-[#00B14F]/5 hover:border-[#00B14F]/30 dark:hover:bg-[#00B14F]/10 dark:hover:border-[#00B14F]/40 transition-all duration-200 group"
                  >
                    <svg
                      xmlns="http://www.w3.org/2000/svg"
                      viewBox="0 0 24 24"
                      width="16"
                      height="16"
                      className="text-gray-600 dark:text-gray-400 group-hover:text-[#00B14F] transition-colors"
                    >
                      <path
                        d="M20.548 3.452a1.542 1.542 0 0 1 0 2.182l-7.636 7.636-3.273 1.091 1.091-3.273 7.636-7.636a1.542 1.542 0 0 1 2.182 0zM4 21h15a1 1 0 0 0 1-1v-8a1 1 0 0 0-2 0v7H5V6h7a1 1 0 0 0 0-2H4a1 1 0 0 0-1 1v15a1 1 0 0 0 1 1z"
                        fill="currentColor"
                      />
                    </svg>
                    <span className="text-sm font-medium text-gray-900 dark:text-gray-100 group-hover:text-[#00B14F] transition-colors">
                      New chat
                    </span>
                  </button>
                </div>
              )}

              {/* Search Section */}
              <div className="flex-shrink-0 mb-6">
                <div className="relative">
                  <div
                    className={`flex items-center gap-3 px-4 py-3 rounded-xl border transition-all duration-200 ${
                      isSearchFocused
                        ? 'border-[#00B14F]/30 bg-white/90 dark:bg-gray-800/90 shadow-md ring-2 ring-[#00B14F]/10'
                        : 'border-gray-200/60 dark:border-gray-700/60 bg-gray-50/50 dark:bg-gray-800/50 hover:border-gray-300/80 dark:hover:border-gray-600/80'
                    }`}
                  >
                    <IoSearchOutline
                      className={`w-4 h-4 transition-colors duration-200 ${
                        isSearchFocused
                          ? 'text-[#00B14F]'
                          : 'text-gray-400 dark:text-gray-500'
                      }`}
                    />
                    <input
                      type="text"
                      placeholder="Search conversations..."
                      className="flex-1 bg-transparent text-sm text-gray-900 dark:text-gray-100 placeholder-gray-500 dark:placeholder-gray-400 focus:outline-none"
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      onFocus={() => setIsSearchFocused(true)}
                      onBlur={() => setIsSearchFocused(false)}
                    />
                    {searchQuery && (
                      <button
                        onClick={() => setSearchQuery('')}
                        className="text-gray-400 hover:text-gray-600 dark:text-gray-500 dark:hover:text-gray-300 transition-colors"
                      >
                        <IoClose className="w-4 h-4" />
                      </button>
                    )}
                  </div>
                </div>
              </div>

              {/* Sessions Content */}
              <div className="flex-1 overflow-y-auto">
                {filteredSessions.length === 0 ? (
                  <div className="flex flex-col items-center justify-center py-12 text-center">
                    <div className="w-16 h-16 rounded-full bg-gray-100 dark:bg-gray-800 flex items-center justify-center mb-4">
                      <BiHistory className="w-8 h-8 text-gray-400 dark:text-gray-500" />
                    </div>
                    <h3 className="font-medium text-gray-900 dark:text-gray-100 mb-1">
                      {searchQuery
                        ? 'No matching conversations'
                        : 'No conversations yet'}
                    </h3>
                    <p className="text-sm text-gray-500 dark:text-gray-400">
                      {searchQuery
                        ? 'Try a different search term'
                        : 'Start a new conversation to get going'}
                    </p>
                  </div>
                ) : (
                  <div className="space-y-6">
                    {(
                      [
                        {
                          key: 'today',
                          title: 'Today',
                          icon: <BiTime className="w-4 h-4" />,
                          sessions: groupedSessions.today,
                        },
                        {
                          key: 'yesterday',
                          title: 'Yesterday',
                          icon: <BiCalendar className="w-4 h-4" />,
                          sessions: groupedSessions.yesterday,
                        },
                        {
                          key: 'lastWeek',
                          title: 'Last 7 days',
                          icon: <BiCalendar className="w-4 h-4" />,
                          sessions: groupedSessions.lastWeek,
                        },
                        {
                          key: 'earlier',
                          title: 'Earlier',
                          icon: <BiHistory className="w-4 h-4" />,
                          sessions: groupedSessions.earlier,
                        },
                      ] as const
                    ).map(({ key, title, icon, sessions }) => (
                      <SessionGroup
                        key={key}
                        title={title}
                        icon={icon}
                        sessions={sessions}
                        isCollapsed={groupCollapsedState[key]}
                        onToggle={() =>
                          setGroupCollapsedState((prev) => ({
                            ...prev,
                            [key]: !prev[key],
                          }))
                        }
                        selectedAdkSessionId={selectedAdkSession?.session_id}
                        onSessionClick={onSessionClick}
                        isRenaming={isRenaming}
                        renameValue={renameValue}
                        onRenameChange={setRenameValue}
                        onRenameSave={handleRenameSave}
                        onRenameCancel={handleRenameCancel}
                        onRenameStart={handleRename}
                        onShare={onShare}
                        onExport={onExport}
                        onDelete={onDelete}
                        getDisplayTitle={getDisplayTitle}
                        appIcon={appIcon}
                      />
                    ))}
                  </div>
                )}
              </div>
            </div>
          </>
        )}
      </aside>
    </>
  );
}

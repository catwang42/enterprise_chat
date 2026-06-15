import {
  Outlet,
  useMatches,
  useSearchParams,
  useParams,
  useNavigate,
} from 'react-router-dom';
import { useState, useEffect, useRef, useMemo } from 'react';
import NavigationHeader from '@src/components/NavigationHeader';
import Sidebar from '@src/components/Chat/Sidebar';
import RightSidebar from '@src/components/Chat/RightSidebar';
import ChatBox from '@src/components/Chat/ChatBox';
import ShareConversationDialog from '@src/components/ShareConversationDialog';
import SystemContextModal from '@src/components/SystemContextModal';
import { Tour } from '@duxton-web/ui';
import { AgentType } from '@src/types/chat';
import { useChatPage } from '@src/hooks/useChatPage';
import { useMCPSelection } from '@src/hooks/useMCPSelection';
import { insightsLabTourSteps } from '@src/context/TourContext';
import MessageBanner from '@components/MessageBanner';
import { useLayoutWithBannerHeight } from '@components/BaseLayout';
import {
  useAgentTypeByRoute,
  useAgentType,
  useYamlConfig,
} from '@hooks/useAgentType';
import { transformAgentConfig } from '@utils/agentConfigTransformer';
import { useTilePermissions } from '@hooks/useTilePermissions';
// Config is provided via route handles on matched child routes OR fetched dynamically

const INSIGHTS_TOUR_COOKIE = 'insights_tour_shown';

type ChatWelcomeConfig = {
  agentName: string;
  agentDescription: string;
  iconComponent: React.ReactNode;
  layoutVariant: 'grid' | 'centered';
  samplePrompts: Array<{
    icon: string;
    icon_image?: string;
    text: string;
    description: string;
  }>;
  quickActions: Array<{
    icon: string;
    icon_image?: string;
    label: string;
    action: string;
    isFileUpload?: boolean;
  }>;
  samplePromptsTitle?: string;
  isTextOnly?: boolean;
  customSection?: {
    description: string;
    buttonLabel: string;
    onButtonClick?: () => void;
  };
};

type ChatRouteConfig = {
  appName: string;
  agentName: string; // API agent name for permissions (e.g. 'insights_generation', 'marketmuse')
  defaultAgentType: AgentType;
  recentSessionsKey: string;
  adkSessionIdsKey: string;
  pageType: string;
  // defaultApp type is defined in Sidebar; keep unknown here to avoid circular deps
  defaultApp: unknown;
  welcomeConfig: ChatWelcomeConfig;
  /** When true, shows "Data Agent Locked" indicator instead of model selector */
  useDataAgentLockedDisplay?: boolean;
  /** When true, hides the temperature selector */
  hideTemperature?: boolean;
  /** When true, requires permission check even without DB config */
  restricted?: boolean;
};

type ChatHandle = { chatConfig?: ChatRouteConfig };

// Loading component for dynamic routing
const ChatLayoutLoading = () => (
  <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-slate-100 via-blue-50 to-emerald-50 dark:from-slate-900 dark:via-slate-800 dark:to-emerald-950">
    <div className="text-center">
      <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-[#00B14F] mx-auto mb-4" />
      <p className="text-slate-600 dark:text-slate-400">Loading agent...</p>
    </div>
  </div>
);

// Error component for dynamic routing
const ChatLayoutError = ({ message }: { message: string }) => (
  <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-slate-100 via-blue-50 to-emerald-50 dark:from-slate-900 dark:via-slate-800 dark:to-emerald-950">
    <div className="text-center max-w-md">
      <h2 className="text-xl font-semibold text-red-600 mb-2">
        Agent Not Found
      </h2>
      <p className="text-slate-600 dark:text-slate-400">{message}</p>
      <a href="/" className="mt-4 inline-block text-[#00B14F] hover:underline">
        Return to Home
      </a>
    </div>
  </div>
);

export default function ChatLayout() {
  // Get routePath from URL params (for dynamic routing)
  const { routePath } = useParams<{ routePath: string }>();

  // Get local handle config first (to extract agentName for DB lookup)
  const matches = useMatches();
  const last = matches[matches.length - 1];
  const { chatConfig: handleChatConfig } = (last?.handle as ChatHandle) || {};
  const localAgentName = handleChatConfig?.agentName;

  // IMPORTANT: Both hooks MUST be called unconditionally (React Rules of Hooks)
  // They use internal `enabled` flags to avoid unnecessary fetches

  // Fetch config from DB via route path (for dynamic routes like /:routePath)
  const {
    data: dynamicAgentConfig,
    isLoading: isDynamicLoading,
    isNotFound,
  } = useAgentTypeByRoute(routePath);

  // Fetch config from DB via agent name (for explicit routes like /insights)
  // Only enabled when routePath is undefined AND localAgentName exists
  const { data: agentConfigByName, isLoading: isAgentNameLoading } =
    useAgentType(!routePath ? localAgentName : undefined);

  // Use whichever DB config is available
  const dbAgentConfig = dynamicAgentConfig || agentConfigByName;

  // Determine loading state based on route type
  // - Dynamic routes: wait for useAgentTypeByRoute
  // - Explicit routes with local config: wait for useAgentType
  const isDbLoading = routePath
    ? isDynamicLoading
    : localAgentName
      ? isAgentNameLoading
      : false;

  // Transform DB config to ChatRouteConfig format
  const dbChatConfig = useMemo(() => {
    if (!dbAgentConfig) return undefined;
    return transformAgentConfig(dbAgentConfig);
  }, [dbAgentConfig]);

  // Permission checking for dynamic routes
  const {
    canEditTile,
    canAccessTile,
    isAdmin,
    loading: permissionsLoading,
  } = useTilePermissions();

  // Fetch YAML config for access_control on restricted agents
  // Only enabled when the route handle marks the agent as restricted
  const { data: yamlConfig, isLoading: isYamlConfigLoading } = useYamlConfig(
    handleChatConfig?.restricted ? localAgentName : undefined,
  );

  // PRIORITY: DB config > local handle config
  // This ensures admin changes in the database are reflected on the frontend
  const chatConfig = dbChatConfig || handleChatConfig;

  // All hooks must be called before any early returns
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const loadSessionParam = searchParams.get('load_session');
  const sessionLoadAttemptsRef = useRef(0);
  const MAX_LOAD_ATTEMPTS = 10;

  const [shareDialogOpen, setShareDialogOpen] = useState(false);
  const [shareSessionId, setShareSessionId] = useState<string>('');
  const [shareConversationTitle, setShareConversationTitle] =
    useState<string>('');
  const [isTourOpen, setIsTourOpen] = useState(false);
  const [isSystemContextModalOpen, setIsSystemContextModalOpen] =
    useState(false);

  // Height calculations accounting for banner
  const containerHeightStyles = useLayoutWithBannerHeight('fixed');

  const {
    rightSidebarProps,
    mcpSelectionForChat,
    mcpRankingForChat,
    toolSelectionsForChat,
  } = useMCPSelection({
    pageType: chatConfig?.pageType ?? 'chat',
    agentType: chatConfig?.defaultAgentType ?? AgentType.INSIGHTS_GENERATION,
    agentName: chatConfig?.agentName,
    isDataAgentLocked: chatConfig?.useDataAgentLockedDisplay ?? false,
  });

  const {
    selectedApp,
    messages,
    userProfile,
    currentThreadId,
    showWelcome,
    loadingThreads,
    messageVotes,
    adkSessions,
    selectedAdkSession,
    adkSessionIds,
    cumulativeTokenCount,
    systemTokens,
    toolsTokens,
    summarizationCount,
    latestActualInputTokens,
    latestActualOutputTokens,
    canInterrupt,
    isBackgroundRunning,
    handleAppClick,
    sendMessage,
    addMessageToThread,
    handleNewChat,
    handleSessionClick,
    handleDelete,
    handleShare,
    handleDeleteShare,
    getExistingShareLink,
    handleExport,
    handleRename,
    handleVote,
    interruptChat,
  } = useChatPage({
    // @ts-expect-error defaultApp is provided by route handle with correct shape
    defaultApp: chatConfig?.defaultApp,
    recentSessionsKey: chatConfig?.recentSessionsKey ?? 'chat_recent_sessions',
    adkSessionIdsKey: chatConfig?.adkSessionIdsKey ?? 'chat_adk_session_ids',
    appName: chatConfig?.appName ?? 'Chat',
    agentName: chatConfig?.agentName,
    defaultAgentType:
      chatConfig?.defaultAgentType ?? AgentType.INSIGHTS_GENERATION,
  });

  // Auto-start tour for first-time Insights Lab visitors
  useEffect(() => {
    if (chatConfig?.agentName !== 'insights_generation') {
      return undefined;
    }

    const hasSeenTour = document.cookie
      .split('; ')
      .find((row) => row.startsWith(`${INSIGHTS_TOUR_COOKIE}=`));

    if (hasSeenTour) {
      return undefined;
    }

    // Small delay to ensure UI is ready
    const timer = setTimeout(() => {
      setIsTourOpen(true);
    }, 500);

    return () => clearTimeout(timer);
  }, [chatConfig?.agentName]);

  // Auto-load session from URL query parameter
  useEffect(() => {
    if (!loadSessionParam || selectedAdkSession) {
      sessionLoadAttemptsRef.current = 0;
      return;
    }

    if (adkSessions.length === 0) {
      return;
    }

    const sessionToLoad = adkSessions.find(
      (s) => s.session_id === loadSessionParam,
    );

    if (sessionToLoad) {
      console.log(
        '[ChatLayout] Auto-loading session from URL:',
        loadSessionParam,
      );
      handleSessionClick(sessionToLoad);
      setSearchParams((params) => {
        params.delete('load_session');
        return params;
      });
      sessionLoadAttemptsRef.current = 0;
    } else {
      sessionLoadAttemptsRef.current += 1;

      if (sessionLoadAttemptsRef.current >= MAX_LOAD_ATTEMPTS) {
        console.error(
          '[ChatLayout] Session load timeout - session not found after',
          MAX_LOAD_ATTEMPTS,
          'attempts:',
          loadSessionParam,
        );
        setSearchParams((params) => {
          params.delete('load_session');
          return params;
        });
        sessionLoadAttemptsRef.current = 0;
      } else {
        console.log(
          `[ChatLayout] Session not found yet (attempt ${sessionLoadAttemptsRef.current}/${MAX_LOAD_ATTEMPTS}):`,
          loadSessionParam,
        );
      }
    }
  }, [
    loadSessionParam,
    adkSessions,
    selectedAdkSession,
    handleSessionClick,
    setSearchParams,
  ]);

  // Handle tour close - set cookie so it doesn't show again
  const handleInsightsTourClose = () => {
    setIsTourOpen(false);
    // Set cookie to expire in 1 year
    const expires = new Date();
    expires.setFullYear(expires.getFullYear() + 1);
    document.cookie = `${INSIGHTS_TOUR_COOKIE}=true; expires=${expires.toUTCString()}; path=/`;
  };

  // Compute current session ID for Share button:
  // Use selectedAdkSession if available (sidebar click), otherwise use the mapping for new chats
  const currentSessionId =
    selectedAdkSession?.session_id ||
    (currentThreadId ? adkSessionIds[currentThreadId] : undefined);

  const onShareClick = async (sessionId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    const session = adkSessions.find((s) => s.session_id === sessionId);
    if (session) {
      setShareSessionId(sessionId);
      setShareConversationTitle(session.title);
      setShareDialogOpen(true);
    }
  };

  const onShareSubmit = async (shareData: {
    conversation_title?: string;
    expires_in_hours: number;
    share_description?: string;
  }) => {
    const shareFunction = await handleShare(shareSessionId);
    return shareFunction(shareData);
  };

  // Restricted-agent permission check — runs asynchronously so the chat UI
  // renders optimistically while permissions load in the background.
  // Unauthorized users are redirected once the check completes.
  const isRestricted =
    dbAgentConfig?.features?.restricted || handleChatConfig?.restricted;
  const agentNameForPermission = dbAgentConfig?.agent_name || localAgentName;

  useEffect(() => {
    if (!isRestricted || !agentNameForPermission) return;
    if (permissionsLoading || isYamlConfigLoading) return;

    const accessControl =
      dbAgentConfig?.access_control || yamlConfig?.access_control;
    const accessRoles = [
      ...(accessControl?.tile_admin_roles || []),
      ...(accessControl?.user_only_roles || []),
    ];
    const hasAccess =
      isAdmin ||
      canEditTile(agentNameForPermission) ||
      canAccessTile(accessRoles);

    if (!hasAccess) {
      navigate('/', { replace: true });
    }
  }, [
    isRestricted,
    agentNameForPermission,
    permissionsLoading,
    isYamlConfigLoading,
    isAdmin,
    canEditTile,
    canAccessTile,
    dbAgentConfig?.access_control,
    yamlConfig?.access_control,
    navigate,
  ]);

  // Handle error state for dynamic routing - agent not found
  if (routePath && isNotFound && !handleChatConfig) {
    return (
      <ChatLayoutError message={`No agent found for route: /${routePath}`} />
    );
  }

  return (
    <div
      id="chat-layout"
      className="min-h-screen flex-1 flex flex-col bg-gradient-to-br from-gray-50 via-white to-gray-100 dark:from-gray-900 dark:via-gray-800 dark:to-gray-900"
    >
      <MessageBanner />
      <NavigationHeader />
      <div
        id="chat-container"
        className="container mx-auto flex w-screen max-w-none bg-gray-50 dark:bg-gray-900"
        style={containerHeightStyles}
      >
        <div id="chat-sidebar" className="shrink-0">
          <Sidebar
            selectedApp={selectedApp}
            onAppClick={handleAppClick}
            adkSessions={adkSessions}
            selectedAdkSession={selectedAdkSession}
            onSessionClick={handleSessionClick}
            onDelete={handleDelete}
            onShare={onShareClick}
            onExport={handleExport}
            onRename={handleRename}
            onNewChat={handleNewChat}
          />
        </div>
        <div
          id="chat-box"
          className="min-w-0 min-h-0 flex flex-col flex-1 shrink-0"
        >
          <ChatBox
            messages={messages}
            isLoading={loadingThreads.has(currentThreadId)}
            onSendMessage={(text, attachments, modelSelection) =>
              sendMessage(
                text,
                attachments,
                modelSelection,
                mcpSelectionForChat,
                mcpRankingForChat,
                toolSelectionsForChat,
              )
            }
            onAddMessage={addMessageToThread}
            onNewChat={handleNewChat}
            currentThreadId={currentThreadId}
            messageVotes={messageVotes}
            onVote={handleVote}
            userProfile={userProfile}
            cumulativeTokenCount={cumulativeTokenCount}
            systemTokens={systemTokens}
            toolsTokens={toolsTokens}
            summarizationCount={summarizationCount}
            latestActualInputTokens={latestActualInputTokens}
            latestActualOutputTokens={latestActualOutputTokens}
            showWelcome={showWelcome}
            welcomeConfig={
              chatConfig?.welcomeConfig
                ? {
                    ...chatConfig.welcomeConfig,
                    customSection: chatConfig.welcomeConfig.customSection
                      ? {
                          ...chatConfig.welcomeConfig.customSection,
                          onButtonClick: () => setIsTourOpen(true),
                        }
                      : undefined,
                  }
                : undefined
            }
            selectedApp={selectedApp}
            agentName={chatConfig?.agentName ?? 'chat'}
            mcpSelection={mcpSelectionForChat}
            mcpRanking={mcpRankingForChat}
            toolSelections={toolSelectionsForChat}
            canInterrupt={canInterrupt}
            isBackgroundRunning={isBackgroundRunning}
            onInterrupt={interruptChat}
            shareSessionId={currentSessionId}
            onShareClick={onShareClick}
            useDataAgentLockedDisplay={chatConfig?.useDataAgentLockedDisplay}
            hideTemperature={chatConfig?.hideTemperature}
            onOpenSystemContext={() => setIsSystemContextModalOpen(true)}
          />
          <Outlet />
        </div>
        <div id="chat-right-sidebar" className="shrink-0">
          <RightSidebar
            {...rightSidebarProps}
            isDataAgentLocked={chatConfig?.useDataAgentLockedDisplay}
          />
        </div>
      </div>

      {shareSessionId && (
        <ShareConversationDialog
          isOpen={shareDialogOpen}
          onClose={() => setShareDialogOpen(false)}
          sessionId={shareSessionId}
          conversationTitle={shareConversationTitle}
          onShare={onShareSubmit}
          onDeleteShare={handleDeleteShare}
          onGetExistingShare={() => getExistingShareLink(shareSessionId)}
        />
      )}

      {/* Insights Lab Tour */}
      <Tour
        open={isTourOpen}
        onClose={handleInsightsTourClose}
        steps={insightsLabTourSteps}
      />

      {isSystemContextModalOpen && (
        <SystemContextModal
          isOpen={isSystemContextModalOpen}
          onClose={() => setIsSystemContextModalOpen(false)}
          agentName={chatConfig?.agentName ?? 'chat'}
          agentDisplayName={chatConfig?.appName ?? 'Chat'}
        />
      )}
    </div>
  );
}

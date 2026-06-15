import { useState, useRef, useEffect, useMemo } from 'react';

// removed flushSync usage
import { App } from '@components/Chat/Sidebar';
import {
  FileAttachment,
  MessageVote,
  Message,
  AgentType,
  ModelSelection,
  ToolSelectionsMap,
  reconstructMessagesFromEvents,
  reconstructMessagesFromHistoryFormat,
  ConversationHistoryResponse,
} from '@src/types/chat';
import { ToolProcessor } from '@src/utils/chat/ToolUtils';
import {
  sendChatMessage,
  cancelChat,
  getChatStatus,
  attachChatStream,
} from '@src/services/chatService';
import { getUserInfo, getUsername } from '@src/utils/auth';
import { useStreamingMessages } from '@hooks/useStreamingMessages';
import { getBaseUrl } from '@src/helpers/utilsHelper';

// Extract a user-readable message from API errors.
// The chatService throws: `HTTP error! status: NNN, details: {"detail":"..."}`
function extractUserFacingErrorMessage(error: unknown): string {
  if (error instanceof Error) {
    const match = error.message.match(/"detail"\s*:\s*"([^"]+)"/);
    if (match) return match[1];
  }
  return 'Sorry, there was an error processing your request. Please try again.';
}

interface ChatThread {
  id: string;
  firstMessage: string;
  messages: Message[];
  timestamp: Date;
}

interface ADKSession {
  id: number;
  session_id: string;
  title: string;
  conversation_title?: string | null;
  created_at: string | null;
  metadata_json?: {
    source?: string;
    permalink?: string;
    channel_name?: string;
  } | null;
}

interface ChatPageConfig {
  defaultApp: App;
  recentSessionsKey: string;
  adkSessionIdsKey: string;
  appName: string;
  agentName?: string;
  defaultAgentType: AgentType;
  username?: string; // ✅ Add username to avoid redundant auth calls
}

// Shared utility functions
export function getAgentTypeFromApp(
  app: App | null,
  defaultType: AgentType,
): AgentType {
  if (!app) return defaultType;

  switch (app.name) {
    case 'Insights Lab':
      return AgentType.INSIGHTS_GENERATION;
    case 'MarketMuse':
      return AgentType.MARKETMUSE;
    case 'Geo POI':
      return AgentType.GEO_POI;
    case 'Finsight':
      return AgentType.FINSIGHT;
    case 'Enigma':
      return AgentType.COUNTRY_INSIGHTS;
    case 'StatSig':
      return AgentType.STATSIG;
    case 'Jarvis Thailand':
      return AgentType.JARVIS_THAILAND;
    case 'Jarvis':
      return AgentType.JARVIS;
    case 'MI6':
      return AgentType.MI6;
    case 'Cortana Test':
      return AgentType.CORTANA_TEST;
    case 'Cortana':
      return AgentType.CORTANA;
    default:
      return defaultType;
  }
}

// Minimal ChatEventCallbacks for the "attach to in-flight run" flow. Appends
// incoming events to the thread's messages so the user sees progressive
// updates. Any imperfect streaming merges are corrected by a full history
// reload once the stream closes (see the session-open useEffect).
function buildAttachCallbacks(
  threadId: string,
  setChatThreads: React.Dispatch<
    React.SetStateAction<{ [key: string]: ChatThread }>
  >,
  setCumulativeTokenCount: React.Dispatch<React.SetStateAction<number>>,
  setSystemTokens: React.Dispatch<React.SetStateAction<number | undefined>>,
  setToolsTokens: React.Dispatch<React.SetStateAction<number | undefined>>,
  setSummarizationCount: React.Dispatch<React.SetStateAction<number>>,
): import('@src/types/chat').ChatEventCallbacks {
  const appendMessage = (message: Message) => {
    setChatThreads((prev) => {
      const thread = prev[threadId];
      const messages = thread?.messages || [];
      return {
        ...prev,
        [threadId]: {
          ...(thread || {
            id: threadId,
            firstMessage: '',
            messages: [],
            timestamp: new Date(),
          }),
          messages: [...messages, message],
        },
      };
    });
  };

  return {
    onMessage: (message) => {
      // For token-chunk streaming onto the last assistant message, merge into
      // the tail when the tail is a non-user streaming message. Otherwise
      // push a new message.
      setChatThreads((prev) => {
        const thread = prev[threadId];
        const messages = thread?.messages || [];
        const tail = messages[messages.length - 1];
        const canMerge =
          tail &&
          !tail.isUser &&
          (tail.isStreaming === true || tail.isStreaming === undefined) &&
          !(tail as any).toolResponse;
        if (canMerge) {
          const updated = [...messages];
          updated[updated.length - 1] = {
            ...tail,
            text: (tail.text || '') + message.text,
            isStreaming:
              message.isStreaming !== undefined ? message.isStreaming : true,
            token_count: message.token_count,
            cumulative_token_count: message.cumulative_token_count,
          };
          return {
            ...prev,
            [threadId]: { ...(thread as ChatThread), messages: updated },
          };
        }
        return {
          ...prev,
          [threadId]: {
            ...(thread || {
              id: threadId,
              firstMessage: '',
              messages: [],
              timestamp: new Date(),
            }),
            messages: [...messages, message],
          },
        };
      });
      if (message.cumulative_token_count !== undefined) {
        setCumulativeTokenCount(message.cumulative_token_count);
      }
      if (message.system_tokens !== undefined) {
        setSystemTokens(message.system_tokens);
      }
      if (message.tools_tokens !== undefined) {
        setToolsTokens(message.tools_tokens);
      }
      if (message.summarization_count !== undefined) {
        setSummarizationCount(message.summarization_count);
      }
    },
    onToolCall: appendMessage,
    onToolResponse: appendMessage,
    onSummarizationStart: appendMessage,
    onSummarizationResult: appendMessage,
    onTokenCountUpdate: ({
      cumulativeTokenCount,
      systemTokens,
      toolsTokens,
      summarizationCount,
    }) => {
      setCumulativeTokenCount(cumulativeTokenCount);
      if (systemTokens !== undefined) setSystemTokens(systemTokens);
      if (toolsTokens !== undefined) setToolsTokens(toolsTokens);
      if (summarizationCount !== undefined)
        setSummarizationCount(summarizationCount);
    },
  };
}

export async function fetchSessionStateAndEvents(
  sessionId: string,
  userId: string,
  appName: string,
) {
  const res = await fetch(
    `${getBaseUrl()}/api/session/${sessionId}/state?user_id=${encodeURIComponent(userId)}&app_name=${encodeURIComponent(appName)}`,
  );
  if (!res.ok) throw new Error('Failed to fetch session state');
  return res.json();
}

// Helper: Extract visualization title from tool call message and apply to visualization result
// For live streaming messages, tool calls and results come in separate events
function extractVisualizationTitle(
  currentMessages: Message[],
  newMessageIndex: number,
): string | null {
  const newMessage = currentMessages[newMessageIndex];

  // Check if this is a visualization result message
  const isVisualization =
    (newMessage as any).toolResponse ||
    (newMessage.text &&
      ToolProcessor.VISUALIZATION_TOOLS.some((tool) =>
        newMessage.text.startsWith(`[TOOL:${tool}]`),
      ));

  if (!isVisualization || newMessageIndex === 0) {
    return null;
  }

  // Use flexible backward search (up to 5 messages back)
  // Handles token_count events and other messages between tool call and response
  const maxDistance = 5;
  const searchStart = Math.max(0, newMessageIndex - maxDistance);

  for (let i = newMessageIndex - 1; i >= searchStart; i -= 1) {
    const candidateMessage = currentMessages[i];

    // Stop if we hit another tool response
    if ((candidateMessage as any).toolResponse) {
      break;
    }

    // Skip messages with no text or empty text
    if (candidateMessage.text && candidateMessage.text.trim() !== '') {
      // Try structured format (XML tool-call from streaming)
      let titleMatch = candidateMessage.text.match(
        /<tool-call>(.+?)<\/tool-call>/,
      );
      if (titleMatch) {
        try {
          const parsed = JSON.parse(titleMatch[1]);
          const title = parsed.args?.title;
          if (title) {
            return title;
          }
        } catch {
          // Continue searching
        }
      }

      // Try legacy format ([TOOL:...] with Python dict)
      titleMatch = candidateMessage.text.match(/'title':\s*'([^']+)'/);
      if (titleMatch) {
        return titleMatch[1];
      }
    }
  }

  return null;
}

export function useChatPage(config: ChatPageConfig) {
  const [selectedApp, setSelectedApp] = useState<App | null>(config.defaultApp);

  // Sync selectedApp when config.defaultApp changes (e.g., after async fetch for DB-loaded agents)
  useEffect(() => {
    if (config.defaultApp) {
      setSelectedApp(config.defaultApp);
    }
  }, [config.defaultApp]);

  // isLoading and canInterrupt are derived per-thread from loadingThreads +
  // backgroundRunningSessions — see the return block at the bottom of this
  // hook. This lets a user start a chat in one session, switch to another,
  // and only see the generation UI in the session that's actually running.
  const [recentSessions, setRecentSessions] = useState<string[]>([]);
  const [recentLoaded, setRecentLoaded] = useState(false);
  const [userProfile, setUserProfile] = useState({
    username: 'anonymous', // Will be loaded from backend session
    profileImage: '',
  });

  const [chatThreads, setChatThreads] = useState<{ [key: string]: ChatThread }>(
    {},
  );
  const [currentThreadId, setCurrentThreadId] = useState<string | null>(null);
  const [showWelcome, setShowWelcome] = useState(true);
  const [loadingThreads, setLoadingThreads] = useState<Set<string | null>>(
    new Set(),
  );
  const [messageVotes, setMessageVotes] = useState<Record<string, MessageVote>>(
    {},
  );
  const [adkSessionIds, setAdkSessionIds] = useState<{
    [threadId: string]: string;
  }>({});
  const adkSessionIdsRef = useRef<{ [threadId: string]: string }>({});
  const [adkSessions, setAdkSessions] = useState<ADKSession[]>([]);
  const [selectedAdkSession, setSelectedAdkSession] =
    useState<ADKSession | null>(null);
  const [isInitialized, setIsInitialized] = useState(false);
  const [sessionsLoaded, setSessionsLoaded] = useState(false);

  // Token count tracking
  const [cumulativeTokenCount, setCumulativeTokenCount] = useState<number>(0);
  const [systemTokens, setSystemTokens] = useState<number | undefined>(
    undefined,
  );
  const [toolsTokens, setToolsTokens] = useState<number | undefined>(undefined);
  const [summarizationCount, setSummarizationCount] = useState<number>(0);
  // Actuals from the most recent API call. When set, ConversationStats uses these
  // for the top-level "X / limit" display instead of the estimation-based cumulative.
  const [latestActualInputTokens, setLatestActualInputTokens] = useState<
    number | undefined
  >(undefined);
  const [latestActualOutputTokens, setLatestActualOutputTokens] = useState<
    number | undefined
  >(undefined);

  // Per-thread AbortControllers. Map, not state, because we read imperatively
  // in interruptChat and don't need a re-render when it mutates.
  const abortControllersRef = useRef<Map<string, AbortController>>(new Map());
  const [isInterrupted, setIsInterrupted] = useState(false);
  // True only when the user hit Stop. Navigation-aborts leave this false so
  // we don't misreport "stopped by user" for a run that is still going.
  const userInitiatedStopRef = useRef(false);
  // Tracks sessions the UI has observed as still running on the backend after
  // a reload/navigation. Lets the hook show a "still working…" indicator and
  // refresh messages when the run completes.
  const [backgroundRunningSessions, setBackgroundRunningSessions] = useState<
    Set<string>
  >(new Set());

  // Streaming message management
  const {
    shouldUpdateLastMessage,
    finalizeStreamingMessage,
    resetStreamingState,
  } = useStreamingMessages();

  // Derive messages from the active thread (single source of truth)
  const messages = useMemo<Message[]>(
    () => (currentThreadId ? chatThreads[currentThreadId]?.messages || [] : []),
    [chatThreads, currentThreadId],
  );

  // Debug: Log messages state changes
  // useEffect(() => {
  //   console.log('[DEBUG] Messages state changed:', messages.length, 'messages');
  //   console.log(
  //     '[DEBUG] Tool call messages in state:',
  //     messages.filter(
  //       (m) =>
  //         m.text.includes('<tool-call>') || m.text.includes('<tool-response>'),
  //     ).length,
  //   );
  //   if (messages.length > 0) {
  //     console.log(
  //       '[DEBUG] First message:',
  //       `${messages[0].text.substring(0, 50)}...`,
  //     );
  //     console.log(
  //       '[DEBUG] Last message:',
  //       `${messages[messages.length - 1].text.substring(0, 50)}...`,
  //     );
  //   }
  // }, [messages]);

  // Debug: Log selectedApp changes
  useEffect(() => {
    console.log('[DEBUG] selectedApp changed to:', selectedApp?.name);
  }, [selectedApp]);

  // Load from localStorage on mount (client only)
  useEffect(() => {
    if (typeof window !== 'undefined') {
      const stored = localStorage.getItem(config.recentSessionsKey);
      setRecentSessions(stored ? JSON.parse(stored) : []);
      setRecentLoaded(true);
    }
  }, [config.recentSessionsKey]);

  // Save to localStorage when recentSessions changes
  useEffect(() => {
    if (recentLoaded && typeof window !== 'undefined') {
      localStorage.setItem(
        config.recentSessionsKey,
        JSON.stringify(recentSessions),
      );
    }
  }, [recentSessions, recentLoaded, config.recentSessionsKey]);

  // Initialize or restore ADK session IDs from localStorage
  useEffect(() => {
    if (typeof window !== 'undefined') {
      const stored = localStorage.getItem(config.adkSessionIdsKey);
      if (stored) {
        const parsedIds = JSON.parse(stored);
        setAdkSessionIds(parsedIds);
        adkSessionIdsRef.current = { ...parsedIds };
      }
    }
  }, [config.adkSessionIdsKey]);

  // Persist ADK session IDs to localStorage
  useEffect(() => {
    if (typeof window !== 'undefined') {
      localStorage.setItem(
        config.adkSessionIdsKey,
        JSON.stringify(adkSessionIds),
      );
    }
  }, [adkSessionIds, config.adkSessionIdsKey]);

  // Fetch ADK sessions for the current user on mount
  useEffect(() => {
    const fetchSessions = async () => {
      try {
        const username = await getUsername();
        const userId = username || 'anonymous';
        const appParam = config.agentName || config.appName;
        const response = await fetch(
          `${getBaseUrl()}/api/sessions?user_id=${userId}&app=${encodeURIComponent(appParam)}`,
        );
        const sessions = await response.json();
        setAdkSessions(sessions);
        setSessionsLoaded(true);
      } catch (error) {
        console.error('Error fetching sessions:', error);
        setAdkSessions([]);
        setSessionsLoaded(true);
      }
    };

    fetchSessions();
  }, [config.agentName, config.appName]);

  // Interrupt function to stop the current thread's generation, whether it
  // was started in this tab (local AbortController present) or somewhere
  // else (backend detached run — cancel via DB signal).
  const interruptChat = () => {
    if (!currentThreadId) return;
    console.log('Interrupting chat for thread', currentThreadId);
    userInitiatedStopRef.current = true;

    // Always tell the backend to cancel the detached runner for this
    // specific thread. Closing the fetch does not stop the agent.
    cancelChat(currentThreadId).catch((err) =>
      console.warn('cancelChat failed:', err),
    );

    // If this tab has an active AbortController for this thread, close the
    // local fetch too so the streaming callbacks stop firing.
    const controller = abortControllersRef.current.get(currentThreadId);
    if (controller) {
      controller.abort();
      abortControllersRef.current.delete(currentThreadId);
    }

    setIsInterrupted(true);

    // Remove loading / background-running flags for this thread so its UI
    // exits the "generating" state immediately.
    setLoadingThreads((prev) => {
      const newSet = new Set(prev);
      newSet.delete(currentThreadId);
      return newSet;
    });
    setBackgroundRunningSessions((prev) => {
      if (!prev.has(currentThreadId)) return prev;
      const next = new Set(prev);
      next.delete(currentThreadId);
      return next;
    });
  };

  // Restore chat history when a session is selected
  useEffect(() => {
    if (selectedAdkSession) {
      console.log(
        '[DEBUG] Session restoration effect triggered for:',
        selectedAdkSession.session_id,
      );
      console.log('[DEBUG] Current selectedApp:', selectedApp?.name);
      console.log(
        '[DEBUG] Current messages count before clear:',
        messages.length,
      );

      const restoreHistory = async () => {
        try {
          const username = await getUsername();
          const userId = username || 'anonymous';
          const data = await fetchSessionStateAndEvents(
            selectedAdkSession.session_id,
            userId,
            config.appName,
          );

          // Fetch conversation history to get total_tokens (more reliable for token counts)
          let conversationData: ConversationHistoryResponse | null = null;
          try {
            const historyResponse = await fetch(
              `${getBaseUrl()}/api/conversations/history/${selectedAdkSession.session_id}`,
            );
            if (historyResponse.ok) {
              conversationData = await historyResponse.json();
            }
          } catch (error) {
            console.warn(
              'Could not fetch conversation history for token counts:',
              error,
            );
          }

          // Use conversation history messages if available, otherwise use session state events
          // Conversation history format has direct messages with role/content
          // Session state format has events that need processing
          const restoredMessages = conversationData?.messages
            ? reconstructMessagesFromHistoryFormat(conversationData.messages)
            : reconstructMessagesFromEvents(data.events || []);

          // Use cumulative token count from backend (authoritative)
          // Priority: conversation history API > session state API > default to 0
          const totalTokens =
            conversationData?.total_tokens ?? data.total_tokens ?? 0;
          const summarizationCountFromHistory =
            conversationData?.summarization_count ?? 0;

          setCumulativeTokenCount(totalTokens);
          setSummarizationCount(summarizationCountFromHistory);

          // Hydrate persisted token metadata so the panel shows the full breakdown
          // immediately on reload (not just after new streaming fires).
          // Null for fresh sessions, pre-deploy sessions, or Anthropic-only sessions —
          // panel falls back to estimation in those cases.
          setLatestActualInputTokens(
            conversationData?.latest_actual_input_tokens ?? undefined,
          );
          setLatestActualOutputTokens(
            conversationData?.latest_actual_output_tokens ?? undefined,
          );
          setSystemTokens(conversationData?.latest_system_tokens ?? undefined);
          setToolsTokens(conversationData?.latest_tools_tokens ?? undefined);

          setChatThreads((prev) => ({
            ...prev,
            [selectedAdkSession.session_id]: {
              ...(prev[selectedAdkSession.session_id] || {
                id: selectedAdkSession.session_id,
                firstMessage: selectedAdkSession.title,
                messages: [],
                timestamp: new Date(
                  selectedAdkSession.created_at || Date.now(),
                ),
              }),
              firstMessage: selectedAdkSession.title,
              messages: restoredMessages,
            },
          }));

          // CRITICAL: Ensure currentThreadId is properly set to prevent first message logic
          setCurrentThreadId(selectedAdkSession.session_id);

          // Hide welcome screen if there are messages to show
          if (restoredMessages.length > 0) {
            setShowWelcome(false);
          }

          console.log('[DEBUG] Session restoration completed successfully');
        } catch (error) {
          console.error('[DEBUG] Error restoring chat history:', error);
          setChatThreads((prev) => ({
            ...prev,
            [selectedAdkSession.session_id]: {
              ...(prev[selectedAdkSession.session_id] || {
                id: selectedAdkSession.session_id,
                firstMessage: selectedAdkSession.title,
                messages: [],
                timestamp: new Date(
                  selectedAdkSession.created_at || Date.now(),
                ),
              }),
              firstMessage: selectedAdkSession.title,
              messages: [],
            },
          }));
        }
      };

      restoreHistory().then(async () => {
        if (!selectedAdkSession) return;
        const sid = selectedAdkSession.session_id;
        // If the backend says this session still has a run in flight (e.g.
        // user navigated away mid-response), try to attach to the live
        // stream so the user sees progressive events. On 404 (run on a
        // different pod), fall back to polling until terminal state, then
        // reload persisted history.
        try {
          const status = await getChatStatus(sid);
          if (status.chat_status !== 'running') return;

          const attachCallbacks = buildAttachCallbacks(
            sid,
            setChatThreads,
            setCumulativeTokenCount,
            setSystemTokens,
            setToolsTokens,
            setSummarizationCount,
          );
          try {
            const outcome = await attachChatStream(sid, attachCallbacks);
            if (outcome === 'not-found') {
              // Run is on another pod — fall back to polling.
              setBackgroundRunningSessions((prev) => {
                const next = new Set(prev);
                next.add(sid);
                return next;
              });
              return;
            }
            // Stream closed cleanly: reload history so final persisted
            // assistant message replaces our progressive view.
            const username = await getUsername();
            const userId = username || 'anonymous';
            const data = await fetchSessionStateAndEvents(
              sid,
              userId,
              config.appName,
            );
            const restored = reconstructMessagesFromEvents(data.events || []);
            setChatThreads((prev) => ({
              ...prev,
              [sid]: {
                ...(prev[sid] || {
                  id: sid,
                  firstMessage: '',
                  messages: [],
                  timestamp: new Date(),
                }),
                messages: restored,
              },
            }));
          } catch (attachErr) {
            console.warn(
              'attachChatStream failed, polling fallback:',
              attachErr,
            );
            setBackgroundRunningSessions((prev) => {
              const next = new Set(prev);
              next.add(sid);
              return next;
            });
          }
        } catch (e) {
          console.warn('getChatStatus failed on session open:', e);
        }
      });
    }
  }, [selectedAdkSession]);

  // Poll run status for any session that is known to be running on the
  // backend. When it reaches a terminal state, reload the conversation so
  // the assistant's final message appears.
  useEffect(() => {
    if (backgroundRunningSessions.size === 0) return undefined;
    let cancelled = false;

    const probeSession = async (sid: string, userId: string): Promise<void> => {
      try {
        const status = await getChatStatus(sid);
        if (cancelled) return;
        if (!status.chat_status || status.chat_status === 'running') return;

        try {
          const data = await fetchSessionStateAndEvents(
            sid,
            userId,
            config.appName,
          );
          const restored = reconstructMessagesFromEvents(data.events || []);
          setChatThreads((prev) => ({
            ...prev,
            [sid]: {
              ...(prev[sid] || {
                id: sid,
                firstMessage: '',
                messages: [],
                timestamp: new Date(),
              }),
              messages: restored,
            },
          }));
        } catch (reloadErr) {
          console.warn(
            'Failed to reload messages after background run finished:',
            reloadErr,
          );
        }
        setBackgroundRunningSessions((prev) => {
          const next = new Set(prev);
          next.delete(sid);
          return next;
        });
      } catch (e) {
        console.warn('status poll failed for', sid, e);
      }
    };

    const tick = async () => {
      const username = await getUsername();
      const userId = username || 'anonymous';
      const sessionIds = Array.from(backgroundRunningSessions);
      await Promise.all(sessionIds.map((sid) => probeSession(sid, userId)));
    };

    const interval = setInterval(tick, 3000);
    tick();
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [backgroundRunningSessions, config.appName]);

  // Load user profile from backend session
  useEffect(() => {
    const loadUserProfile = async () => {
      try {
        const userInfo = await getUserInfo();
        if (userInfo.authenticated) {
          setUserProfile((prev) => ({
            ...prev,
            username: userInfo.username || 'anonymous',
          }));
        }
      } catch (error) {
        console.error('Error loading user profile:', error);
        setUserProfile((prev) => ({
          ...prev,
          username: 'anonymous',
        }));
      }
    };

    loadUserProfile();
  }, []);

  // Initialize with a new chat (changed from restoring last session)
  useEffect(() => {
    console.log('[DEBUG] Initialization effect triggered:', {
      isInitialized,
      sessionsLoaded,
      selectedAdkSession: selectedAdkSession?.session_id,
      currentThreadId,
      adkSessionsLength: adkSessions.length,
    });

    // Only initialize after sessions have been loaded
    if (
      typeof window !== 'undefined' &&
      !isInitialized &&
      !selectedAdkSession &&
      !currentThreadId &&
      sessionsLoaded
    ) {
      console.log(
        '[DEBUG] Initialization effect conditions met - always creating new chat',
      );

      // Always create a new thread instead of restoring the last session
      const newThreadId = new Date().getTime().toString();
      setChatThreads((prev) => ({
        ...prev,
        [newThreadId]: {
          id: newThreadId,
          firstMessage: '',
          messages: [],
          timestamp: new Date(),
        },
      }));
      setCurrentThreadId(newThreadId);
      setShowWelcome(true);
      setIsInitialized(true);
    }
  }, [
    isInitialized,
    selectedAdkSession,
    currentThreadId,
    adkSessions,
    sessionsLoaded,
  ]);

  const handleAppClick = (app: App) => {
    console.log('[DEBUG] handleAppClick called for app:', app.name);
    console.log(
      '[DEBUG] handleAppClick - current selectedAdkSession:',
      selectedAdkSession?.session_id,
    );
    console.log(
      '[DEBUG] handleAppClick - current messages count:',
      messages.length,
    );
    console.log('[DEBUG] handleAppClick - call stack:', new Error().stack);

    if (!app.active) return;

    const newThreadId = new Date().getTime().toString();
    setChatThreads((prev) => ({
      ...prev,
      [newThreadId]: {
        id: newThreadId,
        firstMessage: '',
        messages: [],
        timestamp: new Date(),
      },
    }));

    setCurrentThreadId(newThreadId);
    setSelectedApp(app);
    setSelectedAdkSession(null);
    console.log('[DEBUG] handleAppClick clearing messages');
    setShowWelcome(true);
    setIsInitialized(true);
  };

  const addMessageToThread = (text: string, isUser: boolean = false) => {
    const threadId = currentThreadId;
    if (!threadId) return;
    setChatThreads((prev) => ({
      ...prev,
      [threadId]: {
        ...prev[threadId],
        messages: [
          ...(prev[threadId]?.messages || []),
          { text, isUser, timestamp: new Date() },
        ],
      },
    }));
  };

  const sendMessage = async (
    text: string,
    attachments: FileAttachment[],
    modelSelection?: ModelSelection,
    mcpSelection?: string[],
    mcpRanking?: { id: string; rank: number }[],
    toolSelections?: ToolSelectionsMap,
  ) => {
    const threadId = currentThreadId;
    if (!threadId) return;

    // Per-thread AbortController — one per active send. Enables interruptChat
    // to target the specific thread instead of a global pending call.
    const abortController = new AbortController();
    abortControllersRef.current.set(threadId, abortController);
    setIsInterrupted(false);

    try {
      setLoadingThreads((prev) => {
        const newSet = new Set(prev);
        newSet.add(threadId);
        return newSet;
      });

      const adkSessionId =
        adkSessionIdsRef.current[threadId] || adkSessionIds[threadId] || '';
      const username = await getUsername();
      const userId = username || 'anonymous';
      const thread = chatThreads[threadId];
      const title = thread?.firstMessage || selectedApp?.name || config.appName;
      const isFirstMessage = !thread || !thread.firstMessage;

      const userMessage = {
        text,
        isUser: true,
        timestamp: new Date(),
        attachments: [...attachments],
      };

      if (isFirstMessage) {
        setChatThreads((prev) => ({
          ...prev,
          [threadId]: {
            id: threadId,
            firstMessage: text,
            messages: [userMessage],
            timestamp: new Date(),
          },
        }));

        setRecentSessions((prev) => {
          if (prev.includes(text)) return prev;
          return [text, ...prev].slice(0, 10);
        });

        setAdkSessions((prev) => {
          if (prev.some((s) => s.session_id === threadId)) return prev;
          return [
            {
              id: -1,
              session_id: threadId,
              title: text,
              created_at: new Date().toISOString(),
            },
            ...prev,
          ];
        });
      } else {
        setChatThreads((prev) => ({
          ...prev,
          [threadId]: {
            ...prev[threadId],
            messages: [...(prev[threadId]?.messages || []), userMessage],
          },
        }));
      }

      setShowWelcome(false);

      await sendChatMessage(
        {
          text,
          attachments,
          sessionId: adkSessionId,
          userId,
          title,
          isFirstMessage,
          agentType: getAgentTypeFromApp(selectedApp, config.defaultAgentType),
          agentName: config.agentName,
          modelSelection,
          mcpSelection,
          mcpRanking,
          toolSelections,
          abortSignal: abortController.signal, // Pass the abort signal
        },
        {
          onSessionId: (sessionId: string) => {
            adkSessionIdsRef.current[threadId] = sessionId;
            setAdkSessionIds((prev) => ({ ...prev, [threadId]: sessionId }));

            // Update adkSessions so share/export/delete work with the real backend session ID
            setAdkSessions((prev) => {
              const tempSessionIndex = prev.findIndex(
                (s) => s.session_id === threadId,
              );
              if (tempSessionIndex !== -1) {
                const updatedSessions = [...prev];
                updatedSessions[tempSessionIndex] = {
                  ...updatedSessions[tempSessionIndex],
                  session_id: sessionId,
                };
                return updatedSessions;
              }
              return prev;
            });
          },
          onMessage: (message: Message) => {
            setChatThreads((prev) => {
              if (!threadId) return prev;
              const currentMessages = prev[threadId]?.messages || [];

              // Check if we should update the last message (for streaming) or add a new one
              const shouldUpdate = shouldUpdateLastMessage(
                currentMessages,
                message,
                threadId,
              );

              let updatedMessages: Message[];
              if (shouldUpdate) {
                // Update the last message by appending the new text
                updatedMessages = [...currentMessages];
                const lastIndex = updatedMessages.length - 1;
                updatedMessages[lastIndex] = {
                  ...updatedMessages[lastIndex],
                  text: updatedMessages[lastIndex].text + message.text,
                  isStreaming:
                    message.isStreaming !== undefined
                      ? message.isStreaming
                      : true,
                  token_count: message.token_count, // Update token count when finalizing
                  cumulative_token_count: message.cumulative_token_count, // Update cumulative count
                  summarization_count: message.summarization_count, // Update summarization count
                };
              } else {
                // Add as a new message
                updatedMessages = [...currentMessages, message];
              }

              // Extract visualization title if this is a visualization result message
              const newMessageIndex = updatedMessages.length - 1;
              const title = extractVisualizationTitle(
                updatedMessages,
                newMessageIndex,
              );
              if (title) {
                updatedMessages[newMessageIndex] = {
                  ...updatedMessages[newMessageIndex],
                  visualizationTitle: title,
                };
              }

              const updated = {
                ...prev,
                [threadId]: {
                  ...prev[threadId],
                  messages: updatedMessages,
                },
              };
              return updated;
            });

            // Update cumulative token count from backend (authoritative source)
            if (message.cumulative_token_count !== undefined) {
              setCumulativeTokenCount(message.cumulative_token_count);
            }

            // Update separate system and tools tokens if available
            if (message.system_tokens !== undefined) {
              setSystemTokens(message.system_tokens);
            }
            if (message.tools_tokens !== undefined) {
              setToolsTokens(message.tools_tokens);
            }

            // Update summarization count
            if (message.summarization_count !== undefined) {
              setSummarizationCount(message.summarization_count);
            }
          },
          onToolCall: (message: Message) => {
            setChatThreads((prev) => {
              if (!threadId) return prev;
              const thread = prev[threadId];
              const messages = thread?.messages || [];
              const updated = {
                ...prev,
                [threadId]: {
                  ...thread,
                  messages: [...messages, message],
                },
              };
              return updated;
            });
          },
          onToolResponse: (message: Message) => {
            console.log('[DEBUG] onToolResponse received:', {
              hasToolResponse: !!(message as any).toolResponse,
              toolTool: (message as any).toolResponse?.tool,
              textPreview: message.text?.substring(0, 50),
            });
            setChatThreads((prev) => {
              if (!threadId) return prev;
              const thread = prev[threadId];
              const messages = thread?.messages || [];
              const updatedMessages = [...messages, message];

              // Extract visualization title if this is a visualization result message
              const newMessageIndex = updatedMessages.length - 1;
              const title = extractVisualizationTitle(
                updatedMessages,
                newMessageIndex,
              );
              console.log('[DEBUG] onToolResponse title extraction:', {
                foundTitle: !!title,
                title,
                newMessageIndex,
                totalMessages: updatedMessages.length,
              });
              if (title) {
                updatedMessages[newMessageIndex] = {
                  ...updatedMessages[newMessageIndex],
                  visualizationTitle: title,
                };
                console.log('[DEBUG] After adding title, message has:', {
                  hasToolResponse: !!(updatedMessages[newMessageIndex] as any)
                    .toolResponse,
                  toolResponseTool: (updatedMessages[newMessageIndex] as any)
                    .toolResponse?.tool,
                  visualizationTitle:
                    updatedMessages[newMessageIndex].visualizationTitle,
                });
              }

              const updated = {
                ...prev,
                [threadId]: {
                  ...thread,
                  messages: updatedMessages,
                },
              };
              return updated;
            });
          },
          onTokenCountUpdate: (tokenData: {
            cumulativeTokenCount: number;
            systemTokens?: number;
            toolsTokens?: number;
            summarizationCount?: number;
            latestActualInputTokens?: number;
            latestActualOutputTokens?: number;
          }) => {
            setCumulativeTokenCount(tokenData.cumulativeTokenCount);

            // Update separate system and tools tokens if available
            if (tokenData.systemTokens !== undefined) {
              setSystemTokens(tokenData.systemTokens);
            }
            if (tokenData.toolsTokens !== undefined) {
              setToolsTokens(tokenData.toolsTokens);
            }

            // Update summarization count
            if (tokenData.summarizationCount !== undefined) {
              setSummarizationCount(tokenData.summarizationCount);
            }

            // Update API-reported actuals (persist across turns on the backend,
            // so fields only arrive when there's a new value to update).
            if (tokenData.latestActualInputTokens !== undefined) {
              setLatestActualInputTokens(tokenData.latestActualInputTokens);
            }
            if (tokenData.latestActualOutputTokens !== undefined) {
              setLatestActualOutputTokens(tokenData.latestActualOutputTokens);
            }
          },
          onSummarizationStart: (message: Message) => {
            setChatThreads((prev) => {
              if (!threadId) return prev;
              const thread = prev[threadId];
              const messages = thread?.messages || [];
              return {
                ...prev,
                [threadId]: { ...thread, messages: [...messages, message] },
              };
            });
          },
          onSummarizationResult: (message: Message) => {
            setChatThreads((prev) => {
              if (!threadId) return prev;
              const thread = prev[threadId];
              const messages = thread?.messages || [];
              return {
                ...prev,
                [threadId]: { ...thread, messages: [...messages, message] },
              };
            });
          },
          onInterrupted: () => {
            // AbortError fires for BOTH user-initiated stops and browser
            // navigation. The detached runner keeps executing on the backend
            // in the navigation case, so we only surface a "stopped" message
            // when the user actually clicked Stop.
            if (!userInitiatedStopRef.current) {
              console.log(
                'Chat stream disconnected (navigation) — run continues on backend',
              );
              setBackgroundRunningSessions((prev) => {
                const next = new Set(prev);
                next.add(threadId);
                return next;
              });
              return;
            }
            console.log('Chat was stopped by user');
            setIsInterrupted(true);
            userInitiatedStopRef.current = false;

            const interruptedMessage = {
              text: '⚠️ Generation was stopped by user.',
              isUser: false,
              timestamp: new Date(),
            };

            setChatThreads((prev) => ({
              ...prev,
              [threadId]: {
                ...prev[threadId],
                messages: [
                  ...(prev[threadId]?.messages || []),
                  interruptedMessage,
                ],
              },
            }));
          },
        },
      );
    } catch (error) {
      // Check if error is due to interruption
      if (error instanceof DOMException && error.name === 'AbortError') {
        console.log('Request was aborted');
        setIsInterrupted(true);
      } else {
        console.error('Error in sendMessage:', error);
        const errorMessage = {
          text: extractUserFacingErrorMessage(error),
          isUser: false,
          timestamp: new Date(),
        };

        setChatThreads((prev) => ({
          ...prev,
          [threadId]: {
            ...prev[threadId],
            messages: [...(prev[threadId]?.messages || []), errorMessage],
          },
        }));
      }
    } finally {
      // Finalize any streaming messages
      finalizeStreamingMessage((updater) => {
        setChatThreads((prev) => {
          if (!threadId) return prev;
          const currentMessages = prev[threadId]?.messages || [];
          const finalizedMessages = updater(currentMessages);

          const updated = {
            ...prev,
            [threadId]: {
              ...prev[threadId],
              messages: finalizedMessages,
            },
          };
          return updated;
        });
      });

      // Clear this thread's abort controller
      abortControllersRef.current.delete(threadId);

      setLoadingThreads((prev) => {
        const newSet = new Set(prev);
        newSet.delete(threadId);
        return newSet;
      });
    }
  };

  const handleNewChat = () => {
    console.log('[DEBUG] handleNewChat called');
    console.log(
      '[DEBUG] handleNewChat - current selectedAdkSession:',
      selectedAdkSession?.session_id,
    );
    console.log(
      '[DEBUG] handleNewChat - current messages count:',
      messages.length,
    );
    console.log('[DEBUG] handleNewChat - call stack:', new Error().stack);

    // Reset streaming state
    resetStreamingState();

    // Reset token count for new conversation
    setCumulativeTokenCount(0);
    setSystemTokens(undefined);
    setToolsTokens(undefined);
    setSummarizationCount(0);
    setLatestActualInputTokens(undefined);
    setLatestActualOutputTokens(undefined);

    const newThreadId = new Date().getTime().toString();
    setChatThreads((prev) => ({
      ...prev,
      [newThreadId]: {
        id: newThreadId,
        firstMessage: '',
        messages: [],
        timestamp: new Date(),
      },
    }));

    setCurrentThreadId(newThreadId);
    setSelectedApp(config.defaultApp);
    setSelectedAdkSession(null);
    console.log('[DEBUG] handleNewChat clearing messages');
    setShowWelcome(true);
    setIsInitialized(true);
  };

  const handleSessionClick = async (session: ADKSession) => {
    console.log(
      '[DEBUG] handleSessionClick called for session:',
      session.session_id,
    );
    setSelectedAdkSession(session);
    setCurrentThreadId(session.session_id);
    adkSessionIdsRef.current[session.session_id] = session.session_id;
    setAdkSessionIds((prev) => ({
      ...prev,
      [session.session_id]: session.session_id,
    }));

    // Ensure thread exists with proper firstMessage to prevent first message logic from clearing messages
    setChatThreads((prev) => ({
      ...prev,
      [session.session_id]: {
        ...(prev[session.session_id] || {
          id: session.session_id,
          firstMessage: session.title,
          messages: [],
          timestamp: new Date(session.created_at || Date.now()),
        }),
        firstMessage: session.title, // Always ensure firstMessage is set
      },
    }));

    console.log(
      '[DEBUG] handleSessionClick - letting selectedAdkSession effect handle restoration',
    );
    setIsInitialized(true);

    // Let the selectedAdkSession effect handle message restoration
    // No need to duplicate the restoration logic here
  };

  const handleDelete = async (sessionId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    const session = adkSessions.find((s) => s.session_id === sessionId);
    if (session) {
      await fetch(`${getBaseUrl()}/api/session/${session.session_id}/delete`, {
        method: 'POST',
      });
      setAdkSessions((prev) =>
        prev.filter((s) => s.session_id !== session.session_id),
      );
      if (selectedAdkSession?.session_id === session.session_id) {
        setSelectedAdkSession(null);
        setShowWelcome(true);
      }
      setRecentSessions((prev) => prev.filter((s) => s !== session.title));
    }
  };

  const getExistingShareLink = async (sessionId: string) => {
    try {
      const response = await fetch(
        `${getBaseUrl()}/api/conversations/${sessionId}/share`,
        {
          method: 'GET',
          headers: {
            'Content-Type': 'application/json',
          },
          credentials: 'include',
        },
      );

      if (response.ok) {
        const result = await response.json();
        // If there's an existing share link, return it
        if (result.share_token) {
          return result;
        }
      }

      return null;
    } catch (error) {
      console.warn('Could not fetch existing share link:', error);
      return null;
    }
  };

  const handleShare = async (sessionId: string) => {
    const session = adkSessions.find((s) => s.session_id === sessionId);
    if (session) {
      // This function will be called by the ShareConversationDialog
      // Returns a function that creates the share link
      return async (shareData: {
        conversation_title?: string;
        expires_in_hours: number;
        share_description?: string;
      }) => {
        try {
          const response = await fetch(
            `${getBaseUrl()}/api/conversations/${sessionId}/share`,
            {
              method: 'POST',
              headers: {
                'Content-Type': 'application/json',
              },
              credentials: 'include',
              body: JSON.stringify(shareData),
            },
          );

          if (!response.ok) {
            throw new Error('Failed to create share link');
          }

          const result = await response.json();
          return result;
        } catch (error) {
          console.error('Error sharing conversation:', error);
          throw error;
        }
      };
    }

    throw new Error('Session not found');
  };

  const handleDeleteShare = async (shareToken: string) => {
    try {
      const response = await fetch(
        `${getBaseUrl()}/api/conversations/shared/${shareToken}`,
        {
          method: 'DELETE',
          headers: {
            'Content-Type': 'application/json',
          },
          credentials: 'include',
        },
      );

      if (!response.ok) {
        const errorData = await response.json().catch(async () => ({
          detail: (await response.text()).slice(0, 200),
        }));
        throw new Error(errorData.detail || 'Failed to delete shared link');
      }
    } catch (error) {
      console.error('Error deleting shared conversation:', error);
      throw error;
    }
  };

  const handleExport = async (sessionId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    const session = adkSessions.find((s) => s.session_id === sessionId);
    if (!session) return;

    try {
      // Fetch conversation messages
      const response = await fetch(
        `${getBaseUrl()}/api/conversations/history/${sessionId}`,
      );
      if (!response.ok) {
        throw new Error('Failed to fetch conversation');
      }

      const data = await response.json();

      // Format as markdown similar to Cursor export
      const now = new Date();
      const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
      const formattedDate = now.toLocaleDateString('en-GB', {
        day: '2-digit',
        month: '2-digit',
        year: 'numeric',
      });
      const formattedTime = now.toLocaleTimeString('en-GB', {
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: false,
      });

      let markdown = `# ${session.title}\n`;
      markdown += `_Exported on ${formattedDate} at ${formattedTime} ${timezone} from OmniAgent_\n\n`;
      markdown += `---\n\n`;

      // Add messages
      data.messages.forEach((msg: any, index: number) => {
        const role = msg.role === 'user' ? 'User' : 'Assistant';
        markdown += `**${role}**\n\n`;
        markdown += `${msg.content}\n\n`;

        if (index < data.messages.length - 1) {
          markdown += `---\n\n`;
        }
      });

      // Create and download file
      const blob = new Blob([markdown], {
        type: 'text/markdown;charset=utf-8',
      });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;

      // Create filename: conversation-title-date.md
      const safeTitle = session.title.replace(/[^a-z0-9]/gi, '_').toLowerCase();
      const dateStr = now.toISOString().split('T')[0];
      link.download = `conversation-${safeTitle}-${dateStr}.md`;

      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);
    } catch (error) {
      console.error('Error exporting conversation:', error);
      // Could show a toast notification here
    }
  };

  const handleRename = async (sessionId: string, newTitle: string) => {
    try {
      const response = await fetch(
        `${getBaseUrl()}/api/session/${sessionId}/rename?new_title=${encodeURIComponent(newTitle)}`,
        {
          method: 'PUT',
        },
      );

      if (!response.ok) {
        throw new Error('Failed to rename session');
      }

      const result = await response.json();

      // Update local state with conversation_title (NOT title/app_name)
      setAdkSessions((prev) =>
        prev.map((s) =>
          s.session_id === sessionId
            ? { ...s, conversation_title: result.conversation_title }
            : s,
        ),
      );

      // Update selected session if it's the one being renamed
      if (selectedAdkSession?.session_id === sessionId) {
        setSelectedAdkSession((prev) =>
          prev
            ? { ...prev, conversation_title: result.conversation_title }
            : null,
        );
      }
    } catch (error) {
      console.error('Error renaming session:', error);
      throw error;
    }
  };

  const handleVote = (messageId: string, voteType: 'up' | 'down') => {
    setMessageVotes((prev) => {
      const currentVote = prev[messageId] || {
        upvoted: false,
        downvoted: false,
      };

      if (voteType === 'up') {
        return {
          ...prev,
          [messageId]: {
            upvoted: !currentVote.upvoted,
            downvoted: false,
          },
        };
      }
      return {
        ...prev,
        [messageId]: {
          upvoted: false,
          downvoted: !currentVote.downvoted,
        },
      };
    });
  };

  // Per-thread generation state: true when the currently-viewed thread is
  // either (a) actively streaming in this tab or (b) running in the
  // background on the server. Drives isLoading, canInterrupt, and the Stop
  // button visibility — all tied to the selected thread, not global.
  const isCurrentThreadGenerating = currentThreadId
    ? loadingThreads.has(currentThreadId) ||
      backgroundRunningSessions.has(currentThreadId)
    : false;

  return {
    // State
    selectedApp,
    messages,
    isLoading: isCurrentThreadGenerating,
    recentSessions,
    userProfile,
    chatThreads,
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

    // Interrupt functionality
    canInterrupt: isCurrentThreadGenerating,
    isInterrupted,
    // True when the currently-viewed session is still running on the backend
    // after the client disconnected (e.g. user navigated away and came back).
    isBackgroundRunning: currentThreadId
      ? backgroundRunningSessions.has(currentThreadId)
      : false,

    // Handlers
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
  };
}

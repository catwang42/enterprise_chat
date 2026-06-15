'use client';

import { useEffect, useRef, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  IoShareSocialOutline,
  IoTimeOutline,
  IoPersonOutline,
  IoEyeOutline,
} from 'react-icons/io5';
import { ChartBarIcon } from '@heroicons/react/24/outline';

import { renderMessageContent } from '@src/components/Chat/utils/messageUtils';
import type { Message } from '@src/types/chat';
import { fetchSessionStateAndEvents } from '@src/hooks/useChatPage';
import { getBaseUrl } from '@src/helpers/utilsHelper';
import { reconstructMessagesFromEvents } from '@src/types/chat';
import { useTheme } from '@src/context/ThemeContext';
import { getUserInfo } from '@src/utils/auth';
import CloneConversationButton from '@components/CloneConversationButton';
import { useAllAgentTypes } from '@hooks/useAgentType';
import type { AgentTypeConfig } from '@services/agentTypeService';

export const SHARED_CHAT_PATH = '/shared/chat/:token';

interface ConversationMessage {
  role: string;
  content: string;
  timestamp: number;
  formatted_time: string;
}

interface SharedConversation {
  session_id: string;
  conversation_title: string | null;
  shared_by_user_id: string;
  share_description: string | null;
  messages: ConversationMessage[];
  created_at: string;
  app_name: string | null;
  viewer_count: number;
  viewer_summary: string;
}

const getAppIcon = (
  appName: string | null,
  agentTypes?: AgentTypeConfig[],
): JSX.Element => {
  // Look up icon from backend agent types (dynamic, always up-to-date)
  const match = agentTypes?.find((a) => a.app_name === appName);
  const iconPath = match?.icon_path || '/images/insights_icon.png';

  return (
    <img
      src={iconPath}
      alt={appName || 'OmniAgent Bot'}
      className="w-5 h-5 object-contain"
    />
  );
};

const getApiUrl = (endpoint: string): string => {
  const baseUrl = getBaseUrl();
  if (baseUrl) {
    return `${baseUrl}${endpoint}`;
  }
  return endpoint;
};

const getUserInitials = (userId: string) => {
  const parts = userId.split(/[.@_-]/);
  if (parts.length >= 2) {
    return (parts[0][0] + parts[1][0]).toUpperCase();
  }
  return userId.substring(0, 2).toUpperCase();
};

const getMessageAvatar = (
  role: string,
  userId?: string,
  appName?: string | null,
  agentTypes?: AgentTypeConfig[],
) => {
  if (role === 'user') {
    const initials = userId ? getUserInitials(userId) : 'U';
    return (
      <div className="w-8 h-8 bg-blue-500 rounded-full flex items-center justify-center text-white text-xs font-semibold">
        {initials}
      </div>
    );
  }
  return (
    <div className="w-8 h-8 bg-blue-100 dark:bg-blue-900/50 rounded-full flex items-center justify-center">
      {getAppIcon(appName || null, agentTypes)}
    </div>
  );
};

export default function SharedConversationPage() {
  const { token } = useParams<{ token: string }>();
  const navigate = useNavigate();
  const { data: agentTypes } = useAllAgentTypes();

  const [conversation, setConversation] = useState<SharedConversation | null>(
    null,
  );
  const [messages, setMessages] = useState<Message[]>([]);
  const [loading, setLoading] = useState(true);
  const [messagesLoading, setMessagesLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [messagesError, setMessagesError] = useState<string | null>(null);
  const authCheckStarted = useRef(false); // Track if auth check has started (survives StrictMode re-renders)

  const loadEvents = async (
    sessionId: string,
    userId: string,
    appName: string | null,
  ) => {
    setMessagesLoading(true);
    setMessagesError(null);
    try {
      const payload = await fetchSessionStateAndEvents(
        sessionId,
        userId,
        appName || 'OmniAgent',
      );
      const reconstructed = reconstructMessagesFromEvents(payload.events || []);
      setMessages(reconstructed);
    } catch (err) {
      console.error('Error loading shared conversation events:', err);
      setMessagesError('Unable to load conversation messages.');
    } finally {
      setMessagesLoading(false);
    }
  };

  useEffect(() => {
    // Prevent multiple fetches (using ref to survive StrictMode double renders)
    if (authCheckStarted.current) {
      return;
    }

    const fetchConversation = async () => {
      if (!token) {
        setError('Missing share token.');
        setLoading(false);
        return;
      }

      // Check authentication first (with retry for timing issues after login redirect)
      const checkAuth = async () => {
        const maxAttempts = 3;

        for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
          if (attempt > 0) {
            // eslint-disable-next-line no-await-in-loop
            await new Promise((resolve) => setTimeout(resolve, 500));
          }

          try {
            // eslint-disable-next-line no-await-in-loop
            const userInfo = await getUserInfo();

            if (userInfo.authenticated) {
              return true;
            }
          } catch {
            // Continue to next attempt
          }
        }

        return false;
      };

      const authenticated = await checkAuth();

      if (!authenticated) {
        const currentUrl = encodeURIComponent(window.location.pathname);
        window.location.href = `/login?redirectTo=${currentUrl}`;
        return;
      }

      // Fetch shared conversation
      try {
        const response = await fetch(
          getApiUrl(`/api/conversations/shared/${token}`),
          {
            credentials: 'include',
          },
        );

        if (!response.ok) {
          if (response.status === 401) {
            // Backend requires authentication, redirect to login
            const currentUrl = encodeURIComponent(window.location.pathname);
            window.location.href = `/login?redirectTo=${currentUrl}`;
            return;
          }
          if (response.status === 404) {
            setError('This shared conversation was not found.');
          } else if (response.status === 410) {
            setError('This shared conversation has expired.');
          } else if (response.status === 403) {
            setError('This conversation is not publicly accessible.');
          } else {
            setError('Failed to load the shared conversation.');
          }
          return;
        }

        const data = (await response.json()) as SharedConversation;
        setConversation(data);
        loadEvents(data.session_id, data.shared_by_user_id, data.app_name);
      } catch (err) {
        // eslint-disable-next-line no-console
        console.error('Error fetching shared conversation:', err);
        setError('Failed to load the shared conversation.');
      } finally {
        setLoading(false);
      }
    };

    authCheckStarted.current = true; // Mark as started
    fetchConversation();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  useEffect(() => {
    // Scroll to top when conversation loads
    if (!loading && !messagesLoading) {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  }, [loading, messagesLoading]);

  const formatMessageContent = (
    message: Message,
    index: number,
    allMessages: Message[],
  ) =>
    renderMessageContent(
      message,
      index,
      allMessages,
      conversation?.session_id || null,
      {},
      () => {},
      conversation?.app_name || undefined,
    );

  if (loading || messagesLoading) {
    return (
      <div className="w-screen min-h-screen bg-gray-50 dark:bg-gray-900 flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-4 border-blue-500 border-t-transparent mx-auto mb-4" />
          <p className="text-gray-600 dark:text-gray-400">
            Loading shared conversation...
          </p>
        </div>
      </div>
    );
  }

  if (error || messagesError) {
    return (
      <div className="w-screen min-h-screen bg-gray-50 dark:bg-gray-900 flex items-center justify-center">
        <div className="text-center max-w-md mx-auto p-6">
          <div className="w-16 h-16 bg-red-500/20 dark:bg-red-900/30 rounded-full flex items-center justify-center mx-auto mb-6">
            <IoShareSocialOutline className="w-8 h-8 text-red-600 dark:text-red-400" />
          </div>
          <h1 className="text-2xl font-semibold text-gray-900 dark:text-white mb-3">
            Unable to Load Conversation
          </h1>
          <p className="text-gray-600 dark:text-gray-400 mb-6">
            {error === 'This shared conversation was not found.' ||
            error === 'This shared conversation has expired.'
              ? 'This shared conversation was not found or has been deleted.'
              : error || messagesError}
          </p>
          <button
            type="button"
            onClick={() => navigate('/')}
            className="px-6 py-3 bg-blue-600 hover:bg-blue-700 text-white text-base font-medium rounded-lg transition-colors"
          >
            Go to OmniAgent Home
          </button>
        </div>
      </div>
    );
  }

  if (!conversation) {
    return null;
  }

  return (
    <div className="w-screen h-full min-h-screen bg-gray-50 dark:bg-gray-900 overflow-y-auto">
      <div className="max-w-5xl mx-auto px-4 py-6 pb-16">
        {/* Header Card */}
        <div className="bg-white dark:bg-gray-800 rounded-lg shadow-sm border border-gray-200 dark:border-gray-700 p-6 mb-6">
          <div className="flex items-start justify-between gap-4 mb-4">
            <div className="flex items-start gap-4 flex-1 min-w-0">
              <div className="w-12 h-12 bg-blue-50 dark:bg-blue-900/20 rounded-lg flex items-center justify-center flex-shrink-0">
                <IoShareSocialOutline className="w-6 h-6 text-blue-600 dark:text-blue-400" />
              </div>
              <div className="flex-1 min-w-0">
                <h1 className="text-xl font-semibold text-gray-900 dark:text-gray-100 mb-3">
                  {conversation.conversation_title || 'Shared Conversation'}
                </h1>
              </div>
            </div>
            {token && (
              <div className="flex-shrink-0">
                <CloneConversationButton
                  shareToken={token}
                  appName={conversation.app_name}
                />
              </div>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-4 text-sm text-gray-600 dark:text-gray-400 ml-16">
            <div className="flex items-center gap-1.5">
              <IoPersonOutline className="w-4 h-4" />
              <span>Shared by {conversation.shared_by_user_id}</span>
            </div>
            <div className="flex items-center gap-1.5">
              <IoTimeOutline className="w-4 h-4" />
              <span>
                {new Date(conversation.created_at).toLocaleDateString()}
              </span>
            </div>
            {conversation.viewer_count > 0 && (
              <div className="flex items-center gap-1.5">
                <IoEyeOutline className="w-4 h-4" />
                <span>{conversation.viewer_summary}</span>
              </div>
            )}
          </div>
        </div>

        {/* Messages Section */}
        <div className="space-y-6 pb-8">
          {messages.map((message, index) => {
            // Check if this message is a tool response that should be skipped
            // Handle both old [TOOL:name] format and new <tool-response> format

            // Check for old format [TOOL:name]
            const simpleToolMatch = message.text.match(/^\[TOOL:([^\]]+)\]/);
            if (simpleToolMatch && index > 0) {
              const prevMessage = messages[index - 1];
              const prevMatch = prevMessage.text.match(/^\[TOOL:([^\]]+)\]/);
              if (
                prevMatch &&
                prevMatch[1].trim() === simpleToolMatch[1].trim()
              ) {
                return null; // Skip - will be combined with previous
              }
            }

            // Check for new format <tool-response>
            const isToolResponse = message.text.includes('<tool-response>');
            if (isToolResponse && index > 0) {
              const prevMessage = messages[index - 1];
              const isToolCall = prevMessage.text.includes('<tool-call>');
              if (isToolCall) {
                // Extract tool names to compare
                try {
                  const toolCallMatch = prevMessage.text.match(
                    /<tool-call>(.+?)<\/tool-call>/,
                  );
                  const toolResponseMatch = message.text.match(
                    /<tool-response>(.+?)<\/tool-response>/,
                  );
                  if (toolCallMatch && toolResponseMatch) {
                    const callData = JSON.parse(toolCallMatch[1]);
                    const responseData = JSON.parse(toolResponseMatch[1]);
                    if (callData.tool === responseData.tool) {
                      return null; // Skip - will be combined with previous
                    }
                  }
                } catch (e) {
                  // If parsing fails, don't skip
                }
              }
            }

            // For tool calls/responses, render with avatar and label like regular messages
            const isToolMessage =
              simpleToolMatch !== null ||
              message.text.includes('<tool-call>') ||
              message.text.includes('<tool-response>');

            if (isToolMessage && !message.isUser) {
              return (
                <div key={index} className="flex items-start gap-3 w-full">
                  {/* Avatar and Name Column */}
                  <div className="flex flex-col items-center gap-1 min-w-[60px]">
                    {getMessageAvatar(
                      'assistant',
                      conversation.shared_by_user_id,
                      conversation.app_name,
                      agentTypes,
                    )}
                    <span className="text-xs font-medium text-gray-700 dark:text-gray-300 text-center whitespace-nowrap">
                      BRI<span className="text-[#00B14F]">X</span> Bot
                    </span>
                  </div>
                  {/* Tool Call Content - inline-block to fit content width */}
                  <div className="inline-block">
                    {formatMessageContent(message, index, messages)}
                  </div>
                </div>
              );
            }

            return (
              <div
                key={index}
                className={`flex items-start gap-3 w-full ${message.isUser ? 'flex-row-reverse' : 'flex-row'}`}
              >
                {/* Avatar and Name Column */}
                <div className="flex flex-col items-center gap-1 min-w-[60px]">
                  {getMessageAvatar(
                    message.isUser ? 'user' : 'assistant',
                    conversation.shared_by_user_id,
                    conversation.app_name,
                    agentTypes,
                  )}
                  <span className="text-xs font-medium text-gray-700 dark:text-gray-300 text-center whitespace-nowrap">
                    {message.isUser ? (
                      conversation.shared_by_user_id
                    ) : (
                      <>
                        BRI<span className="text-[#00B14F]">X</span> Bot
                      </>
                    )}
                  </span>
                </div>
                {/* Message Content Column */}
                <div
                  className={`flex flex-col ${message.isUser ? 'items-end' : 'items-start max-w-[75%]'}`}
                >
                  {formatMessageContent(message, index, messages)}
                </div>
              </div>
            );
          })}

          {messages.length === 0 && (
            <div className="text-center py-12">
              <div className="w-16 h-16 bg-gray-100 dark:bg-gray-800 rounded-full flex items-center justify-center mx-auto mb-4">
                <IoShareSocialOutline className="w-8 h-8 text-gray-400" />
              </div>
              <h3 className="text-lg font-medium text-gray-900 dark:text-gray-100 mb-2">
                No Messages
              </h3>
              <p className="text-gray-500 dark:text-gray-400">
                This conversation does not contain any messages yet.
              </p>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="mt-8 pt-6 border-t border-gray-200 dark:border-gray-700 text-center">
          <p className="text-sm text-gray-500 dark:text-gray-400">
            This is a read-only view of a shared conversation.
          </p>
          <p className="text-xs text-gray-400 dark:text-gray-500 mt-2">
            Powered by OmniAgent
          </p>
        </div>
      </div>
    </div>
  );
}

// https://omniagent-web.example.dev/shared/chat/67b84545-cdc2-400f-9840-8b505346e41f
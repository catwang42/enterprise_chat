import React, { useState, useEffect, useRef } from 'react';
import Message from './Message';
import {
  PageContext,
  streamChatMessage,
  submitFeedback,
  fetchSessionState,
  getOrCreateSessionId,
  resetSessionId,
} from '../../services/topxChatService';

interface ChatPanelProps {
  pageContext: PageContext;
  onClose: () => void;
}

interface ChatMessage {
  text: string;
  isUser: boolean;
  timestamp: Date;
  messageId?: string;
  feedbackRating?: 'up' | 'down';
  feedbackLocked?: boolean;
  showFollowUpInput?: boolean;
}

const ChatPanel: React.FC<ChatPanelProps> = ({ pageContext, onClose }) => {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [inputText, setInputText] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [streamingMessage, setStreamingMessage] = useState('');
  const [loadingStatus, setLoadingStatus] = useState('');
  const [sessionId, setSessionId] = useState<string>('');
  const [isExpanded, setIsExpanded] = useState(false);
  // Per-message follow-up input text: keyed by message index
  const [followUpTexts, setFollowUpTexts] = useState<Record<number, string>>({});
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  // Initialise session ID and load prior history (or show greeting) on mount
  useEffect(() => {
    const id = getOrCreateSessionId();
    setSessionId(id);

    fetchSessionState(id).then((history) => {
      if (history && history.length > 0) {
        setMessages(history);
      } else {
        setMessages([
          {
            text: generateGreeting(pageContext),
            isUser: false,
            timestamp: new Date(),
          },
        ]);
      }
    });
  }, []);

  // Auto-scroll to bottom when messages change
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, streamingMessage]);

  // Handle Escape key to close
  useEffect(() => {
    const handleEscape = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };
    document.addEventListener('keydown', handleEscape);
    return () => document.removeEventListener('keydown', handleEscape);
  }, [onClose]);

  // Focus input on mount
  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  // Rotate loading status messages while processing
  useEffect(() => {
    if (!isLoading) {
      setLoadingStatus('');
      return undefined;
    }

    const statusMessages = [
      'Thinking',
      'Analyzing data',
      'Collecting information',
      'Processing your request',
    ];

    let currentIndex = 0;
    setLoadingStatus(statusMessages[0]);

    const interval = setInterval(() => {
      currentIndex = (currentIndex + 1) % statusMessages.length;
      setLoadingStatus(statusMessages[currentIndex]);
    }, 2000);

    return () => clearInterval(interval);
  }, [isLoading]);

  const generateGreeting = (ctx: PageContext): string => {
    const { initiatives, cycleName } = ctx;
    const atRiskCount = initiatives.filter(
      (i) => i.impactHealthFlag === 'At Risk',
    ).length;
    const achievedCount = initiatives.filter(
      (i) => i.impactHealthFlag === 'Achieved',
    ).length;
    const onTrackCount = initiatives.filter(
      (i) => i.impactHealthFlag === 'On Track',
    ).length;

    return `Hi, I'm **Re-knew!** 👋

I'm here to help you explore the TopX Impact Score Card.

**Current snapshot:** ${initiatives.length} initiatives in ${cycleName}
${achievedCount > 0 ? `✅ ${achievedCount} Achieved` : ''}
${onTrackCount > 0 ? `🟢 ${onTrackCount} On Track` : ''}
${atRiskCount > 0 ? `⚠️ ${atRiskCount} At Risk` : ''}

Just type your question below!`;
  };

  const getErrorMessage = (error: Error): string => {
    const errorMsg = error.message.toLowerCase();

    if (errorMsg.includes('404') || errorMsg.includes('not found')) {
      return "Hmm, I couldn't find what you're looking for. The service might be under maintenance. Mind trying again in a bit?";
    }
    if (errorMsg.includes('403') || errorMsg.includes('forbidden')) {
      return "Oops! Looks like I don't have permission to access that right now. Please contact your admin if this persists.";
    }
    if (errorMsg.includes('401') || errorMsg.includes('unauthorized')) {
      return "Your session may have expired. Try refreshing the page and asking again!";
    }
    if (errorMsg.includes('500') || errorMsg.includes('internal server')) {
      return "Yikes! Something went wrong on my end. Our team has been notified. Please try again in a moment.";
    }
    if (errorMsg.includes('network') || errorMsg.includes('fetch')) {
      return "Hmm, I'm having trouble connecting. Check your internet connection and give it another shot!";
    }
    if (errorMsg.includes('timeout')) {
      return "That took longer than expected! Let's try again—maybe with a simpler question?";
    }
    return "Oops! I hit a snag processing that. Could you try asking in a different way?";
  };

  const handleNewChat = () => {
    const newId = resetSessionId();
    setSessionId(newId);
    setMessages([
      {
        text: generateGreeting(pageContext),
        isUser: false,
        timestamp: new Date(),
      },
    ]);
    setStreamingMessage('');
    setInputText('');
    setFollowUpTexts({});
    setTimeout(() => inputRef.current?.focus(), 50);
  };

  const sendMessage = async (text: string) => {
    if (!text || isLoading) return;

    const userMessage: ChatMessage = {
      text,
      isUser: true,
      timestamp: new Date(),
    };
    setMessages((prev) => [...prev, userMessage]);
    setInputText('');
    setIsLoading(true);
    setStreamingMessage('');

    let accumulatedText = '';
    let capturedMessageId: string | undefined;

    try {
      await streamChatMessage(
        text,
        pageContext,
        {
          onChunk: (chunk: string) => {
            accumulatedText += chunk;
            setStreamingMessage(accumulatedText);
          },
          onMessageId: (id: string) => {
            capturedMessageId = id;
          },
          onComplete: () => {
            if (accumulatedText) {
              setMessages((prev) => [
                ...prev,
                {
                  text: accumulatedText,
                  isUser: false,
                  timestamp: new Date(),
                  messageId: capturedMessageId,
                },
              ]);
            }
            setStreamingMessage('');
            setIsLoading(false);
          },
          onError: (error: Error) => {
            console.error('Chat error:', error);
            setMessages((prev) => [
              ...prev,
              {
                text: getErrorMessage(error),
                isUser: false,
                timestamp: new Date(),
              },
            ]);
            setStreamingMessage('');
            setIsLoading(false);
          },
        },
        sessionId,
      );
    } catch (error) {
      console.error('Unexpected error:', error);
      setMessages((prev) => [
        ...prev,
        {
          text: getErrorMessage(
            error instanceof Error ? error : new Error('Unknown error'),
          ),
          isUser: false,
          timestamp: new Date(),
        },
      ]);
      setStreamingMessage('');
      setIsLoading(false);
    }
  };

  const handleSendMessage = async () => {
    const trimmedText = inputText.trim();
    if (!trimmedText || isLoading) return;
    await sendMessage(trimmedText);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSendMessage();
    }
  };

  const handleSamplePromptClick = async (prompt: string) => {
    if (isLoading) return;
    await sendMessage(prompt);
  };

  // --- Feedback handlers ---

  const handleThumbsUp = async (msgIndex: number) => {
    const msg = messages[msgIndex];
    if (!msg.messageId || msg.feedbackLocked) return;

    // Lock immediately to prevent double-click
    setMessages((prev) =>
      prev.map((m, i) =>
        i === msgIndex ? { ...m, feedbackRating: 'up', feedbackLocked: true } : m,
      ),
    );

    try {
      await submitFeedback(msg.messageId, 'up', {
        onError: (error: Error) => {
          console.error('Feedback error:', error);
          // Unlock on error so user can try again
          setMessages((prev) =>
            prev.map((m, i) =>
              i === msgIndex ? { ...m, feedbackRating: undefined, feedbackLocked: false } : m,
            ),
          );
        },
      });
    } catch (error) {
      console.error('Unexpected feedback error:', error);
    }
  };

  const handleThumbsDown = (msgIndex: number) => {
    const msg = messages[msgIndex];
    if (!msg.messageId || msg.feedbackLocked) return;

    // Show follow-up input
    setMessages((prev) =>
      prev.map((m, i) =>
        i === msgIndex ? { ...m, feedbackRating: 'down', showFollowUpInput: true } : m,
      ),
    );
  };

  const handleSubmitFollowUp = async (msgIndex: number) => {
    const msg = messages[msgIndex];
    if (!msg.messageId || isLoading) return;

    const followUpText = followUpTexts[msgIndex] || '';

    // Lock the feedback row and hide follow-up input
    setMessages((prev) =>
      prev.map((m, i) =>
        i === msgIndex ? { ...m, feedbackLocked: true, showFollowUpInput: false } : m,
      ),
    );
    setFollowUpTexts((prev) => {
      const next = { ...prev };
      delete next[msgIndex];
      return next;
    });

    setIsLoading(true);
    setStreamingMessage('');

    let accumulatedText = '';
    let capturedMessageId: string | undefined;

    try {
      await submitFeedback(
        msg.messageId,
        'down',
        {
          onChunk: (chunk: string) => {
            accumulatedText += chunk;
            setStreamingMessage(accumulatedText);
          },
          onComplete: (newMessageId?: string) => {
            capturedMessageId = newMessageId;
            if (accumulatedText) {
              setMessages((prev) => [
                ...prev,
                {
                  text: accumulatedText,
                  isUser: false,
                  timestamp: new Date(),
                  messageId: capturedMessageId,
                },
              ]);
            }
            setStreamingMessage('');
            setIsLoading(false);
          },
          onError: (error: Error) => {
            console.error('Feedback stream error:', error);
            setMessages((prev) => [
              ...prev,
              {
                text: getErrorMessage(error),
                isUser: false,
                timestamp: new Date(),
              },
            ]);
            setStreamingMessage('');
            setIsLoading(false);
          },
        },
        followUpText || undefined,
      );
    } catch (error) {
      console.error('Unexpected feedback stream error:', error);
      setMessages((prev) => [
        ...prev,
        {
          text: getErrorMessage(
            error instanceof Error ? error : new Error('Unknown error'),
          ),
          isUser: false,
          timestamp: new Date(),
        },
      ]);
      setStreamingMessage('');
      setIsLoading(false);
    }
  };

  const samplePrompts = [
    'Which initiatives are at risk this cycle?',
    'What are the factors driving the top performing initiatives for current period?',
    'Show initiatives with manual actuals',
    'How is the overall portfolio growth compared to previous period?',
  ];

  // Panel dimensions
  const panelWidth = isExpanded ? '720px' : '420px';
  const panelHeight = isExpanded ? '80vh' : '600px';

  return (
    <>
      {/* Click-outside overlay */}
      <div
        style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          zIndex: 9998,
        }}
        className="bg-black/20"
        onClick={onClose}
        aria-hidden="true"
      />

      {/* Chat panel */}
      <div
        ref={panelRef}
        style={{
          position: 'fixed',
          bottom: '96px',
          right: '32px',
          width: panelWidth,
          height: panelHeight,
          zIndex: 9999,
          transition: 'width 0.25s ease, height 0.25s ease',
        }}
        className="bg-white dark:bg-gray-900
                   border border-gray-200 dark:border-gray-700
                   rounded-2xl shadow-2xl
                   flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-4 py-3 border-b border-gray-100 dark:border-gray-800
                       bg-gray-50 dark:bg-gray-800/50">
          <div className="flex items-center gap-3">
            <img
              src="/images/ask-re-knew_bot_icon.png"
              alt="Re-knew"
              className="w-9 h-9 rounded-full ring-2 ring-gray-200 dark:ring-gray-700"
            />
            <div>
              <h3 className="font-semibold text-gray-900 dark:text-gray-100 text-sm">
                Re-knew
              </h3>
              <p className="text-xs text-gray-500 dark:text-gray-400">
                TopX Assistant
              </p>
            </div>
          </div>
          <div className="flex items-center gap-1">
            <button
              onClick={handleNewChat}
              disabled={isLoading}
              className="flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium
                         text-gray-500 dark:text-gray-400
                         hover:text-gray-700 dark:hover:text-gray-200
                         hover:bg-gray-100 dark:hover:bg-gray-800
                         disabled:opacity-40 disabled:cursor-not-allowed
                         rounded-lg transition-colors"
              title="Start a new conversation"
              aria-label="New chat"
            >
              <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                  d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
              </svg>
              New Chat
            </button>

            {/* Expand / Collapse toggle */}
            <button
              onClick={() => setIsExpanded((v) => !v)}
              className="text-gray-400 hover:text-gray-600 dark:text-gray-500 dark:hover:text-gray-300
                         transition-colors p-1 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-800"
              aria-label={isExpanded ? 'Collapse chat' : 'Expand chat'}
              title={isExpanded ? 'Collapse' : 'Expand'}
            >
              {isExpanded ? (
                // Compress icon
                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                    d="M9 9L4 4m0 0l5 0M4 4l0 5M15 9l5-5m0 0l-5 0m5 0l0 5M9 15l-5 5m0 0l5 0m-5 0l0-5M15 15l5 5m0 0l-5 0m5 0l0-5" />
                </svg>
              ) : (
                // Expand icon
                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                    d="M4 8V4m0 0h4M4 4l5 5M20 8V4m0 0h-4m4 0l-5 5M4 16v4m0 0h4m-4 0l5-5M20 16v4m0 0h-4m4 0l-5-5" />
                </svg>
              )}
            </button>

            <button
              onClick={onClose}
              className="text-gray-400 hover:text-gray-600 dark:text-gray-500 dark:hover:text-gray-300
                         transition-colors p-1 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-800"
              aria-label="Close chat"
            >
              <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                  d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          </div>
        </div>

        {/* Messages area */}
        <div className="flex-1 overflow-y-auto px-4 py-4 space-y-2 bg-gradient-to-b from-gray-50/50 to-white dark:from-gray-900/50 dark:to-gray-900">
          {messages.map((msg, idx) => (
            <div key={idx}>
              <Message
                text={msg.text}
                isUser={msg.isUser}
                timestamp={msg.timestamp}
              />

              {/* Feedback row — only for completed bot messages with a messageId */}
              {!msg.isUser && msg.messageId && (
                <div className="mt-1 ml-1">
                  {!msg.feedbackLocked ? (
                    <div className="flex items-center gap-1">
                      <button
                        onClick={() => handleThumbsUp(idx)}
                        disabled={isLoading}
                        className={`p-1 rounded transition-colors disabled:opacity-40 disabled:cursor-not-allowed
                          ${msg.feedbackRating === 'up'
                            ? 'text-green-500'
                            : 'text-gray-400 hover:text-green-500 dark:text-gray-500 dark:hover:text-green-400'
                          }`}
                        aria-label="Helpful"
                        title="Helpful"
                      >
                        <svg className="w-3.5 h-3.5" fill={msg.feedbackRating === 'up' ? 'currentColor' : 'none'} stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                            d="M14 10h4.764a2 2 0 011.789 2.894l-3.5 7A2 2 0 0115.263 21h-4.017c-.163 0-.326-.02-.485-.06L7 20m7-10V5a2 2 0 00-2-2h-.095c-.5 0-.905.405-.905.905a3.61 3.61 0 01-.608 2.006L7 11v9m7-10h-2M7 20H5a2 2 0 01-2-2v-6a2 2 0 012-2h2.5" />
                        </svg>
                      </button>
                      <button
                        onClick={() => handleThumbsDown(idx)}
                        disabled={isLoading}
                        className={`p-1 rounded transition-colors disabled:opacity-40 disabled:cursor-not-allowed
                          ${msg.feedbackRating === 'down'
                            ? 'text-red-500'
                            : 'text-gray-400 hover:text-red-500 dark:text-gray-500 dark:hover:text-red-400'
                          }`}
                        aria-label="Not helpful"
                        title="Not helpful"
                      >
                        <svg className="w-3.5 h-3.5" fill={msg.feedbackRating === 'down' ? 'currentColor' : 'none'} stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                            d="M10 14H5.236a2 2 0 01-1.789-2.894l3.5-7A2 2 0 018.736 3h4.018c.163 0 .326.02.485.06L17 4m-7 10v5a2 2 0 002 2h.095c.5 0 .905-.405.905-.905a3.61 3.61 0 01.608-2.006L17 13V4m-7 10h2m5-10h2a2 2 0 012 2v6a2 2 0 01-2 2h-2.5" />
                        </svg>
                      </button>
                    </div>
                  ) : (
                    <span className="text-xs text-gray-400 dark:text-gray-500">
                      {msg.feedbackRating === 'up' ? 'Thanks for your feedback!' : 'Thanks, I\'ll do better!'}
                    </span>
                  )}

                  {/* Follow-up input for thumbs-down */}
                  {msg.showFollowUpInput && (
                    <div className="mt-2 flex gap-2">
                      <input
                        type="text"
                        value={followUpTexts[idx] || ''}
                        onChange={(e) =>
                          setFollowUpTexts((prev) => ({ ...prev, [idx]: e.target.value }))
                        }
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') {
                            e.preventDefault();
                            handleSubmitFollowUp(idx);
                          }
                        }}
                        placeholder="What went wrong? (optional)"
                        className="flex-1 px-2.5 py-1.5 text-xs border border-gray-200 dark:border-gray-700
                                   rounded-lg bg-white dark:bg-gray-900
                                   text-gray-900 dark:text-gray-100
                                   placeholder-gray-400 dark:placeholder-gray-500
                                   focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                        autoFocus
                      />
                      <button
                        onClick={() => handleSubmitFollowUp(idx)}
                        disabled={isLoading}
                        className="px-2.5 py-1.5 text-xs bg-blue-500 text-white rounded-lg
                                   hover:bg-blue-600 disabled:opacity-40 disabled:cursor-not-allowed
                                   transition-colors whitespace-nowrap"
                      >
                        Send
                      </button>
                      <button
                        onClick={() => {
                          setMessages((prev) =>
                            prev.map((m, i) =>
                              i === idx
                                ? { ...m, feedbackRating: undefined, showFollowUpInput: false }
                                : m,
                            ),
                          );
                          setFollowUpTexts((prev) => {
                            const next = { ...prev };
                            delete next[idx];
                            return next;
                          });
                        }}
                        className="px-2 py-1.5 text-xs text-gray-500 dark:text-gray-400
                                   hover:text-gray-700 dark:hover:text-gray-200
                                   rounded-lg transition-colors"
                      >
                        Cancel
                      </button>
                    </div>
                  )}
                </div>
              )}
            </div>
          ))}

          {/* Streaming message */}
          {streamingMessage && (
            <Message
              text={streamingMessage}
              isUser={false}
              timestamp={new Date()}
            />
          )}

          {/* Loading indicator with animated status */}
          {isLoading && !streamingMessage && loadingStatus && (
            <div className="flex items-start mb-4">
              <div className="max-w-[80%] px-4 py-3 rounded-2xl rounded-bl-none bg-gray-50 dark:bg-gray-800 border border-gray-100 dark:border-gray-700">
                <div className="flex items-center gap-2 text-gray-600 dark:text-gray-300">
                  <span className="text-sm">{loadingStatus}</span>
                  <div className="flex gap-1">
                    <span className="w-1.5 h-1.5 bg-gray-400 dark:bg-gray-500 rounded-full animate-bounce" style={{ animationDelay: '0ms' }}></span>
                    <span className="w-1.5 h-1.5 bg-gray-400 dark:bg-gray-500 rounded-full animate-bounce" style={{ animationDelay: '150ms' }}></span>
                    <span className="w-1.5 h-1.5 bg-gray-400 dark:bg-gray-500 rounded-full animate-bounce" style={{ animationDelay: '300ms' }}></span>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Sample prompts (show only if no messages yet except greeting) */}
          {messages.length === 1 && !isLoading && (
            <div className="mt-4 space-y-2">
              <p className="text-xs text-gray-400 dark:text-gray-500 mb-3 font-medium">
                Suggested questions
              </p>
              {samplePrompts.map((prompt, idx) => (
                <button
                  key={idx}
                  onClick={() => handleSamplePromptClick(prompt)}
                  className="block w-full text-left px-3.5 py-2.5 text-sm text-gray-700 dark:text-gray-300
                             bg-gray-50 dark:bg-gray-800/50
                             hover:bg-gray-100 dark:hover:bg-gray-700/50
                             border border-gray-200 dark:border-gray-700
                             rounded-lg transition-all duration-150
                             hover:border-gray-300 dark:hover:border-gray-600
                             hover:shadow-sm"
                >
                  {prompt}
                </button>
              ))}
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* Input area */}
        <div className="border-t border-gray-100 dark:border-gray-800 p-4 bg-gray-50 dark:bg-gray-800/50">
          <div className="flex gap-2">
            <textarea
              ref={inputRef}
              value={inputText}
              onChange={(e) => setInputText(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask about initiatives..."
              disabled={isLoading}
              className="flex-1 px-3.5 py-2.5 border border-gray-200 dark:border-gray-700
                         rounded-lg resize-none
                         bg-white dark:bg-gray-900
                         text-gray-900 dark:text-gray-100
                         placeholder-gray-400 dark:placeholder-gray-500
                         focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent
                         disabled:opacity-50 disabled:cursor-not-allowed
                         text-sm"
              rows={2}
            />
            <button
              onClick={handleSendMessage}
              disabled={!inputText.trim() || isLoading}
              className="px-4 py-2 bg-blue-500 text-white rounded-lg
                         hover:bg-blue-600 disabled:opacity-40 disabled:cursor-not-allowed
                         transition-colors flex items-center justify-center
                         shadow-sm hover:shadow-md disabled:shadow-none"
              aria-label="Send message"
            >
              {isLoading ? (
                <svg className="animate-spin h-5 w-5" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                  <path className="opacity-75" fill="currentColor"
                    d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
                </svg>
              ) : (
                <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"
                  style={{ transform: 'rotate(90deg)' }}>
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                    d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" />
                </svg>
              )}
            </button>
          </div>
          <p className="text-xs text-gray-400 dark:text-gray-500 mt-2">
            Press Enter to send · Shift+Enter for new line
          </p>
        </div>
      </div>
    </>
  );
};

export default ChatPanel;

import { useState, useRef, useEffect, useCallback } from 'react';
import { Send, Loader2, Square, SquarePen } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkGemoji from 'remark-gemoji';
import { useGraphStore } from '../../store/graphStore';
import { useSimulationStore } from '../../store/simulationStore';
import { aiApi, aiConversationApi } from '../../api/client';
import { getUserInfo, UserInfo } from '@utils/auth';
import { useMonteLogoSrc } from '../../utils/monteLogo';

interface Message {
  role: 'user' | 'assistant';
  content: string;
}

function parseSSEEvents(raw: string): Array<{ type: string; data: unknown }> {
  const results: Array<{ type: string; data: unknown }> = [];
  raw
    .split('\n\n')
    .filter(Boolean)
    .forEach((block) => {
      const eventLine = block.split('\n').find((l) => l.startsWith('event: '));
      const dataLine = block.split('\n').find((l) => l.startsWith('data: '));
      if (!eventLine || !dataLine) return;
      try {
        results.push({
          type: eventLine.slice(7).trim(),
          data: JSON.parse(dataLine.slice(6)),
        });
      } catch {
        /* skip malformed */
      }
    });
  return results;
}

function extractErrorMessage(response: Response, bodyText: string): string {
  try {
    const parsed = JSON.parse(bodyText) as {
      detail?: string | { message?: string };
    };
    if (typeof parsed?.detail === 'string') return parsed.detail;
    if (typeof parsed?.detail === 'object' && parsed?.detail?.message)
      return parsed.detail.message;
  } catch {
    /* fall through */
  }
  if (bodyText.trim()) return bodyText.slice(0, 300);
  return `Request failed with status ${response.status}`;
}

function processSSEBuffer(
  buffer: string,
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  applyGraphOp: (op: any) => void,
  setMessages: React.Dispatch<React.SetStateAction<Message[]>>,
): string {
  const completeBlocks = buffer.split('\n\n');
  const remaining = completeBlocks.pop() || '';

  parseSSEEvents(completeBlocks.join('\n\n')).forEach((evt) => {
    const payload = evt.data as Record<string, unknown>;
    if (evt.type === 'token') {
      setMessages((m) => {
        const updated = [...m];
        const last = updated[updated.length - 1];
        if (last?.role === 'assistant') {
          updated[updated.length - 1] = {
            ...last,
            content: last.content + (payload.text as string),
          };
        }
        return updated;
      });
    } else if (evt.type === 'graph_ops') {
      ((payload.ops as Array<{ op: string }>) || []).forEach((op) =>
        applyGraphOp(op),
      );
    } else if (evt.type === 'error') {
      setMessages((m) => {
        const updated = [...m];
        const last = updated[updated.length - 1];
        if (last?.role === 'assistant') {
          updated[updated.length - 1] = {
            ...last,
            content: `**Error:** ${(payload.message as string) || 'Unknown error from Monte AI.'}`,
          };
        }
        return updated;
      });
    }
  });

  return remaining;
}

// Minimal prose styles applied inline so they work without Tailwind typography plugin
const proseClass =
  'text-sm leading-relaxed [&_p]:mb-2 [&_p:last-child]:mb-0 ' +
  '[&_ul]:list-disc [&_ul]:pl-4 [&_ul]:mb-2 [&_ol]:list-decimal [&_ol]:pl-4 [&_ol]:mb-2 ' +
  '[&_li]:mb-0.5 [&_strong]:font-semibold [&_em]:italic ' +
  '[&_code]:bg-black/10 [&_code]:rounded [&_code]:px-1 [&_code]:py-0.5 [&_code]:text-xs [&_code]:font-mono ' +
  '[&_pre]:bg-black/10 [&_pre]:rounded-lg [&_pre]:p-3 [&_pre]:overflow-x-auto [&_pre]:mb-2 [&_pre_code]:bg-transparent [&_pre_code]:p-0 ' +
  '[&_blockquote]:border-l-2 [&_blockquote]:border-gray-400 [&_blockquote]:pl-3 [&_blockquote]:text-gray-500 [&_blockquote]:mb-2 ' +
  '[&_h1]:text-base [&_h1]:font-bold [&_h1]:mb-1 [&_h2]:text-sm [&_h2]:font-bold [&_h2]:mb-1 [&_h3]:text-sm [&_h3]:font-semibold [&_h3]:mb-1 ' +
  '[&_hr]:border-gray-300 [&_hr]:my-2 [&_a]:text-blue-500 [&_a]:underline';

const GREETING_TEXT =
  'Hi! I\'m your causal simulation assistant. Tell me what business question you want to answer — for example, "Will this new checkout feature increase revenue?" — and I\'ll help you build a model.';

function getInitials(name: string): string {
  return name
    .split(' ')
    .map((w) => w[0])
    .filter(Boolean)
    .slice(0, 2)
    .join('')
    .toUpperCase();
}

/** Monte wordmark avatar (theme-aware opaque PNG). */
function MonteAvatarWithLabel() {
  const src = useMonteLogoSrc();
  return (
    <div className="w-12 h-12 rounded-lg overflow-hidden flex-shrink-0 shadow bg-gray-100 dark:bg-gray-700 ring-1 ring-gray-200 dark:ring-gray-600 flex items-center justify-center p-0.5">
      <img
        src={src}
        alt="Monte"
        className="max-w-full max-h-full object-contain"
      />
    </div>
  );
}

/** Monte wordmark for the panel header (compact). */
function MonteAvatar({ size = 28 }: { size?: number }) {
  const src = useMonteLogoSrc();
  const height = Math.round(size * 1.15);
  const width = Math.round(size * 2.35);
  return (
    <div
      className="rounded-lg flex-shrink-0 overflow-hidden bg-gray-100 dark:bg-gray-700 ring-1 ring-gray-200 dark:ring-gray-600 flex items-center justify-center p-0.5"
      style={{ width, height }}
    >
      <img
        src={src}
        alt="Monte"
        className="max-w-full max-h-full object-contain"
      />
    </div>
  );
}

/** User initials avatar — clean green circle, no label. */
function UserAvatarWithLabel({ initials }: { initials: string }) {
  return (
    <div
      className="rounded-full flex items-center justify-center shadow flex-shrink-0"
      style={{
        width: 36,
        height: 36,
        minWidth: 36,
        backgroundColor: '#22c55e',
      }}
    >
      <span
        style={{
          color: '#fff',
          fontWeight: 600,
          fontSize: 14,
          lineHeight: 1,
          userSelect: 'none',
          letterSpacing: '0.02em',
        }}
      >
        {initials || '?'}
      </span>
    </div>
  );
}

export function AIChatPanel() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [userInfo, setUserInfo] = useState<UserInfo | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const abortControllerRef = useRef<AbortController | null>(null);
  const { graphId, applyGraphOp } = useGraphStore(); // graphId still passed per-request for live graph context
  const { currentRun } = useSimulationStore();

  const userInitials = userInfo?.name
    ? getInitials(userInfo.name)
    : (userInfo?.username?.slice(0, 2).toUpperCase() ?? '?');

  // Load user info + latest persisted conversation on mount
  useEffect(() => {
    let cancelled = false;

    async function init() {
      getUserInfo().then((info) => {
        if (!cancelled && info.authenticated) setUserInfo(info as UserInfo);
      });

      try {
        const conv = await aiConversationApi.getOrCreate();
        if (cancelled) return;
        setConversationId(conv.id);
        if (conv.messages && conv.messages.length > 0) {
          setMessages(conv.messages as Message[]);
        }
      } catch {
        // Non-fatal — chat still works without persistence
      }
    }

    init();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  /** Persist current messages to DB. */
  const persistConversation = useCallback(
    (msgs: Message[]) => {
      if (!conversationId) return;
      aiConversationApi.update(conversationId, msgs).catch(() => {
        /* non-fatal */
      });
    },
    [conversationId],
  );

  const stopStream = () => {
    abortControllerRef.current?.abort();
  };

  const startNewChat = async () => {
    if (isStreaming) return;
    try {
      const conv = await aiConversationApi.newConversation();
      setConversationId(conv.id);
      setMessages([]);
    } catch {
      // Non-fatal
    }
  };

  const sendMessage = async () => {
    if (!input.trim() || isStreaming) return;

    const userMsg: Message = { role: 'user', content: input };
    const nextMessages = [
      ...messages,
      userMsg,
      { role: 'assistant' as const, content: '' },
    ];
    setMessages(nextMessages);
    setInput('');
    setIsStreaming(true);

    abortControllerRef.current = new AbortController();
    const { signal } = abortControllerRef.current;

    try {
      const response = await aiApi.streamChat(
        {
          graph_id: graphId || undefined,
          message: input,
          conversation_history: messages.map((m) => ({
            role: m.role,
            content: m.content,
          })),
          last_run_id: currentRun?.run_id || undefined,
        },
        signal,
      );

      if (!response.ok) {
        const bodyText = await response.text();
        throw new Error(extractErrorMessage(response, bodyText));
      }

      const contentType = response.headers.get('content-type') || '';
      if (!contentType.includes('text/event-stream')) {
        const bodyText = await response.text();
        throw new Error(
          `Expected SSE but got "${contentType}". ${extractErrorMessage(response, bodyText)}`,
        );
      }

      if (!response.body) throw new Error('No response body received.');

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let done = false;
      let pendingBuffer = '';

      while (!done) {
        // eslint-disable-next-line no-await-in-loop
        const chunk = await reader.read();
        done = chunk.done;
        if (chunk.value) {
          pendingBuffer += decoder.decode(chunk.value, { stream: true });
          pendingBuffer = processSSEBuffer(
            pendingBuffer,
            applyGraphOp,
            setMessages,
          );
        }
      }

      if (pendingBuffer.trim()) {
        processSSEBuffer(`${pendingBuffer}\n\n`, applyGraphOp, setMessages);
      }

      // Replace empty assistant bubble with fallback, then persist
      setMessages((m) => {
        const updated = [...m];
        const last = updated[updated.length - 1];
        if (last?.role === 'assistant' && !last.content.trim()) {
          updated[updated.length - 1] = {
            role: 'assistant',
            content:
              'No response received. Please check the backend route `/api/monte/ai/stream`.',
          };
        }
        persistConversation(updated);
        return updated;
      });
    } catch (err) {
      if ((err as Error)?.name === 'AbortError') {
        setMessages((m) => {
          const updated = [...m];
          const last = updated[updated.length - 1];
          if (last?.role === 'assistant' && !last.content.trim()) {
            updated[updated.length - 1] = {
              role: 'assistant',
              content: '_Response stopped._',
            };
          }
          persistConversation(updated);
          return updated;
        });
      } else {
        const message =
          err instanceof Error && err.message
            ? err.message
            : 'Unknown error. Please check your configuration.';
        setMessages((m) => {
          const updated = [...m];
          updated[updated.length - 1] = {
            role: 'assistant',
            content: `**Error:** ${message}`,
          };
          persistConversation(updated);
          return updated;
        });
      }
    } finally {
      setIsStreaming(false);
      abortControllerRef.current = null;
    }
  };

  return (
    <div className="flex flex-col h-full bg-white dark:bg-gray-900">
      {/* Header */}
      <div className="px-4 py-2.5 flex items-center gap-2 flex-shrink-0 bg-white dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700">
        <MonteAvatar size={28} />
        <div className="flex flex-col leading-tight">
          <span className="font-semibold text-sm leading-none text-gray-900 dark:text-white">
            Monte
          </span>
          <span className="text-[10px] leading-tight mt-0.5 text-gray-400 dark:text-gray-400">
            Causal AI Assistant
          </span>
        </div>

        <button
          onClick={startNewChat}
          disabled={isStreaming}
          title="New chat"
          className="ml-auto p-1.5 rounded-lg transition-colors disabled:opacity-40 disabled:cursor-not-allowed text-gray-400 dark:text-gray-500 hover:text-gray-700 dark:hover:text-gray-200 hover:bg-gray-100 dark:hover:bg-gray-800"
        >
          <SquarePen size={15} />
        </button>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-4 space-y-5">
        {/* Greeting — shown only when there are no messages yet */}
        {messages.length === 0 && (
          <div className="flex gap-3 items-start justify-start">
            <MonteAvatarWithLabel />
            <div className="max-w-[75%] rounded-2xl px-3.5 py-2.5 text-sm bg-gray-100 dark:bg-gray-800 text-gray-800 dark:text-gray-100">
              {GREETING_TEXT}
            </div>
          </div>
        )}

        {messages.map((msg, i) => (
          <div
            key={i}
            className={`flex gap-3 items-start ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
          >
            {msg.role === 'assistant' && <MonteAvatarWithLabel />}

            <div
              className={`max-w-[75%] rounded-2xl px-3.5 py-2.5 text-sm ${
                msg.role === 'user'
                  ? 'bg-green-600 text-white'
                  : 'bg-gray-100 dark:bg-gray-800 text-gray-800 dark:text-gray-100'
              }`}
            >
              {msg.role === 'assistant' ? (
                msg.content ? (
                  <div className={proseClass}>
                    <ReactMarkdown remarkPlugins={[remarkGfm, remarkGemoji]}>
                      {msg.content}
                    </ReactMarkdown>
                  </div>
                ) : (
                  <span className="flex items-center gap-1.5 text-gray-400 dark:text-gray-500 text-xs">
                    <Loader2 size={11} className="animate-spin" />
                    Thinking…
                  </span>
                )
              ) : (
                msg.content
              )}
            </div>

            {msg.role === 'user' && (
              <UserAvatarWithLabel initials={userInitials} />
            )}
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <div className="p-3 border-t border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 flex-shrink-0">
        <div className="flex gap-2">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) =>
              e.key === 'Enter' && !e.shiftKey && !isStreaming && sendMessage()
            }
            placeholder="Ask about your simulation…"
            disabled={isStreaming}
            className="flex-1 bg-gray-100 dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg px-3 py-2 text-gray-900 dark:text-white placeholder-gray-400 dark:placeholder-gray-500 text-sm focus:outline-none focus:ring-1 focus:ring-blue-500 focus:border-blue-500 disabled:opacity-50"
          />

          {isStreaming ? (
            <button
              onClick={stopStream}
              title="Stop response"
              className="bg-red-500 hover:bg-red-400 text-white rounded-lg p-2 transition-colors"
            >
              <Square size={15} />
            </button>
          ) : (
            <button
              onClick={sendMessage}
              disabled={!input.trim()}
              title="Send message"
              className="bg-blue-600 hover:bg-blue-500 disabled:opacity-50 disabled:cursor-not-allowed text-white rounded-lg p-2 transition-colors"
            >
              <Send size={15} />
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

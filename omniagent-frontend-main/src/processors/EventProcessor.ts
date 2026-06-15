/* eslint-disable max-classes-per-file, class-methods-use-this, no-param-reassign, no-restricted-syntax, no-continue, no-await-in-loop, no-cond-assign */
import {
  TextProcessor,
  ThinkingProcessor,
} from '@src/processors/MessageProcessor';
import { ToolProcessor } from '@src/utils/chat/ToolUtils';
import { convertSandboxPathToBackendUrl } from '@src/utils/chat/ChatUtils';

// Types
export interface Message {
  text: string;
  isUser: boolean;
  timestamp: Date;
  attachments?: any[];
  vote?: any;
  isThinking?: boolean;
  isNotification?: boolean;
  notificationType?: 'success' | 'info' | 'warning' | 'error';
  dismissible?: boolean;
  isStreaming?: boolean;
  token_count?: number | null;
  cumulative_token_count?: number;
  system_tokens?: number;
  tools_tokens?: number;
  summarization_count?: number;
  visualizationTitle?: string;
  toolResponse?: {
    tool: string;
    result: any;
    status?: string;
    metadata?: any;
  };
  /**
   * Only set for slack_thread_context rows where is_invoker === false.
   * ChatBox branches on this field to show an initials avatar instead of the bot icon.
   */
  sender?: string;
}

export interface FileAttachment {
  type: 'file' | 'image' | 'drive';
  name: string;
  content: string;
  size?: string;
  mimeType?: string;
}

export interface ChatEventCallbacks {
  onSessionId?: (sessionId: string) => void;
  onMessage?: (message: Message) => void;
  onToolCall?: (message: Message) => void;
  onToolResponse?: (message: Message) => void;
  onInterrupted?: () => void;
  onTokenCountUpdate?: (tokenData: {
    cumulativeTokenCount: number;
    systemTokens?: number;
    toolsTokens?: number;
    summarizationCount?: number;
    // Actuals from the most recent API call — present only when the provider reported usage.
    // Together they give the true context-window state (input = prompt seen, output = last response).
    latestActualInputTokens?: number;
    latestActualOutputTokens?: number;
  }) => void;
  onSummarizationStart?: (message: Message) => void;
  onSummarizationResult?: (message: Message) => void;
}

interface ProcessingContext {
  isStreaming: boolean;
  sessionIdSet?: boolean;
  lastUserMsg?: { text: string; timestamp: number } | null;
  callbacks?: ChatEventCallbacks;
  messages?: Message[];
  currentThinkingBuffer?: string;
  isInThinkingBlock?: boolean;
  thinkingMessageCreated?: boolean;
}

// Helper functions for cleanup
function cleanupMessageText(
  text: string,
  preserveWhitespace: boolean = false,
): string {
  // Remove complete markdown image patterns like "![Daily Refunds Plot](URL)" and replace with just the URL
  text = text.replace(
    /!\[[^\]]*\]\((https:\/\/mcp-server\.example\.com\/static\/plots\/[^)]+)\)/g,
    '$1',
  );

  // Remove incomplete markdown image patterns like "![Daily Refunds Plot]("
  text = text.replace(/!\[[^\]]*\]\(\s*/g, '');

  // Also remove incomplete markdown link patterns like "[View Chart]("
  text = text.replace(/\[[^\]]*\]\(\s*/g, '');

  // NOTE: Removed aggressive parentheses cleanup that was corrupting SQL queries and code
  // The regex /\s*\)\s*/g was removing ALL closing parentheses, including those in SQL, JSON, etc.

  // Convert sandbox: paths to backend URLs inline
  text = text.replace(
    /sandbox:\/plots\/plot_\d{8}_\d{6}_[a-f0-9]+\.png/g,
    (match: string) => convertSandboxPathToBackendUrl(match),
  );

  // CRITICAL: Preserve whitespace for thinking chunks to avoid word merging (e.g. "using any" becoming "usingany")
  // Only trim for regular messages
  return preserveWhitespace ? text : text.trim();
}

// Helper: Extract visualization title from a tool call message
// Format: [TOOL:tool_name] Called with args: {'title': 'Actual Title', ...}
function extractTitleFromToolCall(toolCallText: string): string | null {
  if (!toolCallText?.startsWith('[TOOL:')) return null;

  const argsMatch = toolCallText.match(/'title':\s*'([^']+)'/);
  return argsMatch ? argsMatch[1] : null;
}

// Helper: Extract JSON title from structured tool call
// Format: <tool-call>{"tool":"python_visualization","args":{"title":"Actual Title",...}}</tool-call>
function extractTitleFromStructuredToolCall(
  toolCallText: string,
): string | null {
  if (!toolCallText?.includes('<tool-call>')) return null;

  try {
    const match = toolCallText.match(/<tool-call>(.+?)<\/tool-call>/);
    if (!match) return null;

    const parsed = JSON.parse(match[1]);
    return parsed.args?.title || null;
  } catch (e) {
    console.error('[extractTitleFromStructuredToolCall] Error parsing:', e);
  }
  return null;
}

// Helper: Group tool calls with their visualization results
// Goes through messages chronologically and pairs tool calls with their immediate results
// For visualizations, also extracts the title from the tool call
function groupToolCallsWithResults(messages: Message[]): Message[] {
  const result: Message[] = [];

  for (let i = 0; i < messages.length; i += 1) {
    const message = messages[i];

    // Detect visualization result (both formats)
    // IMPORTANT: Only check structured toolResponse if it's a known visualization tool
    const isStructuredVisualization =
      (message as any).toolResponse &&
      ToolProcessor.VISUALIZATION_TOOLS.includes(
        (message as any).toolResponse.tool,
      );

    const isLegacyVisualization =
      message.text &&
      ToolProcessor.VISUALIZATION_TOOLS.some((tool) =>
        message.text.startsWith(`[TOOL:${tool}]`),
      );

    if (isStructuredVisualization || isLegacyVisualization) {
      // Use flexible backward search (up to 5 messages back)
      // This handles cases where token_count or other messages appear between tool call and response
      let title: string | null = null;
      const maxDistance = 5;

      for (let j = i - 1; j >= Math.max(0, i - maxDistance); j -= 1) {
        const candidateMessage = messages[j];

        // Stop if we hit another tool response (responses pair with most recent call)
        if ((candidateMessage as any).toolResponse) {
          break;
        }

        // Skip messages with empty text (token count updates, etc.)
        if (candidateMessage.text && candidateMessage.text.trim() !== '') {
          // Check for structured format first (XML tool-call from streaming)
          title = extractTitleFromStructuredToolCall(candidateMessage.text);

          // Fall back to legacy format
          if (!title) {
            title = extractTitleFromToolCall(candidateMessage.text);
          }

          // If we found a title, stop searching
          if (title) {
            break;
          }
        }
      }

      if (title) {
        message.visualizationTitle = title;
      }
    }

    result.push(message);
  }

  return result;
}

// Helper: Process tool call events and return messages
export function processToolCallEvent(
  functionCall: any,
  timestamp: Date,
): Message[] {
  const messages: Message[] = [];
  const func = functionCall;

  // Create a structured tool call message with proper JSON formatting
  const toolCallData = {
    tool: func.name,
    args: func.args || {},
  };

  const toolCallText = `<tool-call>${JSON.stringify(toolCallData)}</tool-call>`;

  messages.push({
    text: toolCallText,
    isUser: false,
    timestamp,
  });

  return messages;
}

// Helper: Process tool response events and return message(s)
export function processToolResponseEvent(
  functionResponse: any,
  timestamp: Date,
): Message {
  // Extract metadata and result from the response
  const metadata = functionResponse.response?.metadata;
  const result = functionResponse.response?.result || '';

  const toolResponseData = {
    tool: functionResponse.name,
    status: metadata?.status || 'completed',
    metadata,
    result,
  };

  // Create the structured tool response message
  // Store tool response data as structured object, not XML-wrapped string
  const toolResponseMessage: Message = {
    text: '', // Empty text, data is in toolResponse property
    isUser: false,
    timestamp,
    toolResponse: toolResponseData,
  };

  return toolResponseMessage;
}

// Helper: Process summarization start events and return message
export function processSummarizationStartEvent(
  metadata: any,
  timestamp: Date,
): Message {
  const summarizationStartData = {
    messages_count: metadata.messages_count,
    tokens_before: metadata.tokens_before,
    status: metadata.status || 'in_progress', // Default to in_progress for live events
    timestamp: metadata.timestamp,
  };

  const summarizationStartText = `<summarization-start>${JSON.stringify(summarizationStartData)}</summarization-start>`;

  return {
    text: summarizationStartText,
    isUser: false,
    timestamp,
  };
}

// Helper: Process summarization result events and return message
export function processSummarizationResultEvent(
  content: string,
  metadata: any,
  timestamp: Date,
): Message {
  const summarizationResultData = {
    content,
    tokens_after: metadata.tokens_after,
    status: 'completed',
    timestamp: metadata.timestamp,
  };

  const summarizationResultText = `<summarization-result>${JSON.stringify(summarizationResultData)}</summarization-result>`;

  return {
    text: summarizationResultText,
    isUser: false,
    timestamp,
  };
}

// ============== MESSAGE FACTORY ==============

class MessageFactory {
  static createMessage(
    text: string,
    isUser: boolean = false,
    additionalProps: Partial<Message> = {},
  ): Message {
    // For streaming messages, skip cleanup to preserve whitespace
    const { isStreaming } = additionalProps;
    const processedText = isStreaming
      ? TextProcessor.processPlotUrlsInText(text)
      : cleanupMessageText(TextProcessor.processPlotUrlsInText(text));

    return {
      text: processedText,
      isUser,
      timestamp: new Date(),
      ...additionalProps,
    };
  }

  static createThinkingMessage(content: string, timestamp?: Date): Message {
    return {
      text: content,
      isUser: false,
      timestamp: timestamp || new Date(),
      isThinking: true,
    };
  }

  static createNotificationMessage(
    content: string,
    type: string = 'info',
    dismissible: boolean = true,
  ): Message {
    return {
      text: content,
      isUser: false,
      timestamp: new Date(),
      isNotification: true,
      notificationType: type as any,
      dismissible,
    };
  }
}

// ============== UNIFIED CHAT EVENT PROCESSOR ==============

class UnifiedChatEventProcessor {
  processEvent(event: any, context: ProcessingContext): ProcessingContext {
    if (context.isStreaming) {
      return this.processStreamingEvent(event, context);
    }
    return this.processHistoricalEvent(event, context);
  }

  private processStreamingEvent(
    event: any,
    context: ProcessingContext,
  ): ProcessingContext {
    const {
      callbacks,
      sessionIdSet = false,
      currentThinkingBuffer = '',
      isInThinkingBlock = false,
    } = context;

    // Handle session ID
    let newSessionIdSet = sessionIdSet;
    if (!sessionIdSet && event.session_id && callbacks?.onSessionId) {
      callbacks.onSessionId(event.session_id);
      newSessionIdSet = true;
    }

    // Handle real-time token count events
    if (event.type === 'token_count') {
      const systemTokens = event.system_tokens;
      const toolsTokens = event.tools_tokens;
      const summarizationCount = event.summarization_count;
      const latestActualInputTokens = event.latest_actual_input_tokens;
      const latestActualOutputTokens = event.latest_actual_output_tokens;

      callbacks?.onTokenCountUpdate?.({
        cumulativeTokenCount: event.cumulative_token_count,
        ...(systemTokens !== undefined ? { systemTokens } : {}),
        ...(toolsTokens !== undefined ? { toolsTokens } : {}),
        ...(summarizationCount !== undefined ? { summarizationCount } : {}),
        ...(latestActualInputTokens !== undefined
          ? { latestActualInputTokens }
          : {}),
        ...(latestActualOutputTokens !== undefined
          ? { latestActualOutputTokens }
          : {}),
      });
      return { ...context, sessionIdSet: newSessionIdSet };
    }

    // Handle streaming thinking events
    if (event.type === 'thinking_start') {
      // Start a new thinking block - just track state, first chunk will create the message
      return {
        ...context,
        sessionIdSet: newSessionIdSet,
        currentThinkingBuffer: '',
        isInThinkingBlock: true,
        thinkingMessageCreated: false,
      };
    }

    if (event.type === 'thinking_chunk' && event.content) {
      // Extract text from content parts
      const texts = extractAllTextsFromEvent(event);
      const chunkText = texts.join('');
      const newBuffer = currentThinkingBuffer + chunkText;

      // For the first chunk, create a new thinking message
      // For subsequent chunks, they will be appended to the last thinking message
      if (!context.thinkingMessageCreated) {
        // First chunk - create the thinking message with this content
        callbacks?.onMessage?.(
          MessageFactory.createMessage(chunkText, false, {
            isThinking: true,
            isStreaming: true,
          }),
        );
        return {
          ...context,
          sessionIdSet: newSessionIdSet,
          currentThinkingBuffer: newBuffer,
          isInThinkingBlock: true,
          thinkingMessageCreated: true,
        };
      }
      // Subsequent chunks - append to existing thinking message
      callbacks?.onMessage?.(
        MessageFactory.createMessage(chunkText, false, {
          isThinking: true,
          isStreaming: true,
        }),
      );
      return {
        ...context,
        sessionIdSet: newSessionIdSet,
        currentThinkingBuffer: newBuffer,
        isInThinkingBlock: true,
      };
    }

    if (event.type === 'thinking_end') {
      // End the thinking block
      // Create a finalization marker message with empty text to mark the thinking as complete
      if (context.thinkingMessageCreated) {
        // Mark the thinking message as complete by sending an empty update with isStreaming: false
        callbacks?.onMessage?.(
          MessageFactory.createMessage('', false, {
            isThinking: true,
            isStreaming: false,
          }),
        );
      }

      return {
        ...context,
        sessionIdSet: newSessionIdSet,
        currentThinkingBuffer: '',
        isInThinkingBlock: false,
        thinkingMessageCreated: false,
      };
    }

    // Handle structured_output events (from Pydantic structured output models)
    if (event.type === 'structured_output') {
      // Structured output contains both thinking_block and response
      const thinkingBlock = event.thinking_block;
      const { response } = event;

      // Create thinking message if thinking content exists
      if (thinkingBlock && thinkingBlock.content) {
        const thinkingTexts = extractAllTextsFromEvent(thinkingBlock);
        let thinkingContent = thinkingTexts.join('');

        // Strip [THINKING_BLOCK] markers if present
        const { content: cleanedContent } =
          ThinkingProcessor.processThinkingBlocks(thinkingContent);
        if (cleanedContent) {
          thinkingContent = cleanedContent;
        }

        if (thinkingContent.trim()) {
          callbacks?.onMessage?.(
            MessageFactory.createMessage(thinkingContent, false, {
              isThinking: true,
              isStreaming: false,
            }),
          );
        }
      }

      // Create response message if response content exists
      if (response && response.content) {
        const responseTexts = extractAllTextsFromEvent(response);
        const responseContent = responseTexts.join('');

        if (responseContent.trim()) {
          callbacks?.onMessage?.(
            MessageFactory.createMessage(responseContent, false, {
              isStreaming: false,
            }),
          );
        }
      }

      return { ...context, sessionIdSet: newSessionIdSet };
    }

    // Handle thinking_block events (from structured output at end of generation)
    if (event.type === 'thinking_block' && event.content) {
      const thinkingTexts = extractAllTextsFromEvent(event);
      let thinkingContent = thinkingTexts.join('');

      // Strip [THINKING_BLOCK] markers if present
      const { content: cleanedContent, hasThinking } =
        ThinkingProcessor.processThinkingBlocks(thinkingContent);
      if (cleanedContent) {
        thinkingContent = cleanedContent;
      }

      if (thinkingContent.trim()) {
        callbacks?.onMessage?.(
          MessageFactory.createMessage(thinkingContent, false, {
            isThinking: true,
            isStreaming: false,
          }),
        );
      }

      return { ...context, sessionIdSet: newSessionIdSet };
    }

    // Legacy thinking_stream event (keep for backward compatibility)
    if (event.type === 'thinking_stream' && event.content) {
      callbacks?.onMessage?.(
        MessageFactory.createMessage(event.content, false, {
          isThinking: true,
        }),
      );
      return { ...context, sessionIdSet: newSessionIdSet };
    }

    if (event.type === 'system_notification' && event.content) {
      callbacks?.onMessage?.(
        MessageFactory.createNotificationMessage(
          event.content,
          event.notification_type || 'info',
          event.dismissible || true,
        ),
      );
      return { ...context, sessionIdSet: newSessionIdSet };
    }

    // Handle summarization start events
    if (event.type === 'summarization_start' && event.metadata) {
      const summarizationStartMessage = processSummarizationStartEvent(
        event.metadata,
        new Date(),
      );
      callbacks?.onSummarizationStart?.(summarizationStartMessage);
      return { ...context, sessionIdSet: newSessionIdSet };
    }

    // Handle summarization result events
    if (event.type === 'summarization_result' && event.content) {
      const summarizationResultMessage = processSummarizationResultEvent(
        event.content,
        event.metadata || {},
        new Date(),
      );
      callbacks?.onSummarizationResult?.(summarizationResultMessage);
      return { ...context, sessionIdSet: newSessionIdSet };
    }

    // Process tool events
    this.processToolEvents(event, callbacks);

    // Process text content - mark as streaming for agent_response events
    this.processTextContent(event, callbacks);

    return { ...context, sessionIdSet: newSessionIdSet };
  }

  private processHistoricalEvent(
    event: any,
    context: ProcessingContext,
  ): ProcessingContext {
    const { messages = [], lastUserMsg } = context;
    const parts = event.content?.parts || [];
    const ts = event.timestamp ? new Date(event.timestamp * 1000) : new Date();

    // Handle thinking blocks
    if (event.type === 'thinking_block') {
      // Extract text and strip [THINKING_BLOCK] markers
      const thinkingTexts = extractAllTextsFromEvent(event);
      let thinkingContent = thinkingTexts.join('');

      // Strip [THINKING_BLOCK] markers if present
      const { content: cleanedContent } =
        ThinkingProcessor.processThinkingBlocks(thinkingContent);
      if (cleanedContent) {
        thinkingContent = cleanedContent;
      }

      if (thinkingContent.trim()) {
        messages.push({
          text: thinkingContent,
          isUser: false,
          timestamp: ts,
          isThinking: true,
          isStreaming: false,
        });
      }
      return { ...context, messages };
    }

    // Handle structured_output events (from Pydantic structured output models)
    if (event.type === 'structured_output') {
      const thinkingBlock = event.thinking_block;
      const { response } = event;

      // Create thinking message if thinking content exists
      if (thinkingBlock && thinkingBlock.content) {
        const thinkingTexts = extractAllTextsFromEvent(thinkingBlock);
        let thinkingContent = thinkingTexts.join('');

        // Strip [THINKING_BLOCK] markers if present
        const { content: cleanedContent } =
          ThinkingProcessor.processThinkingBlocks(thinkingContent);
        if (cleanedContent) {
          thinkingContent = cleanedContent;
        }

        if (thinkingContent.trim()) {
          messages.push({
            text: thinkingContent,
            isUser: false,
            timestamp: ts,
            isThinking: true,
            isStreaming: false,
          });
        }
      }

      // Create response message if response content exists
      if (response && response.content) {
        const responseTexts = extractAllTextsFromEvent(response);
        const responseContent = responseTexts.join('');

        if (responseContent.trim()) {
          messages.push({
            text: responseContent,
            isUser: false,
            timestamp: ts,
            isStreaming: false,
            ...(event.metadata?.token_count !== undefined && {
              token_count: event.metadata.token_count,
            }),
          });
        }
      }

      return { ...context, messages };
    }

    // Handle summarization start events (historical)
    if (event.type === 'summarization_start' && event.metadata) {
      const summarizationStartMessage = processSummarizationStartEvent(
        event.metadata,
        ts,
      );
      messages.push(summarizationStartMessage);
      return { ...context, messages };
    }

    // Handle summarization result events (historical)
    if (event.type === 'summarization_result' && event.content) {
      const summarizationResultMessage = processSummarizationResultEvent(
        event.content,
        event.metadata || {},
        ts,
      );
      messages.push(summarizationResultMessage);
      return { ...context, messages };
    }

    // Process tool calls
    this.processToolCallsHistorical(parts, ts, messages);

    // Process regular text
    const newLastUserMsg = this.processRegularTextHistorical(
      parts,
      event,
      ts,
      messages,
      lastUserMsg || null,
    );

    return { ...context, messages, lastUserMsg: newLastUserMsg };
  }

  private processToolEvents(event: any, callbacks?: ChatEventCallbacks): void {
    if (event.content?.parts?.[0]?.function_call) {
      const toolMessages = processToolCallEvent(
        event.content.parts[0].function_call,
        new Date(),
      );
      toolMessages.forEach((message) => callbacks?.onToolCall?.(message));
    } else if (event.content?.parts?.[0]?.function_response) {
      const responseMessage = processToolResponseEvent(
        event.content.parts[0].function_response,
        new Date(),
      );
      // Send the tool response message - check for toolResponse property
      if (responseMessage.toolResponse) {
        callbacks?.onToolResponse?.(responseMessage);
      } else {
        callbacks?.onMessage?.(responseMessage);
      }
    }
  }

  private processTextContent(event: any, callbacks?: ChatEventCallbacks): void {
    const texts = extractAllTextsFromEvent(event);
    const isAgentResponse = event.type === 'agent_response';

    // Extract token count from metadata if present (final response)
    const tokenCount = event.metadata?.token_count;
    const cumulativeTokenCount = event.metadata?.cumulative_token_count;
    const systemTokens = event.metadata?.system_tokens;
    const toolsTokens = event.metadata?.tools_tokens;
    const summarizationCount = event.metadata?.summarization_count;
    const isFinal = event.final === true;

    // If this is a final event with metadata but no text, send empty message with token metadata
    // useChatPage will detect this and update the last message instead of creating a new one
    if (
      isFinal &&
      (tokenCount !== undefined || cumulativeTokenCount !== undefined) &&
      texts.every((t) => t.length === 0)
    ) {
      const messageProps = {
        isStreaming: false,
        ...(tokenCount !== undefined ? { token_count: tokenCount } : {}),
        ...(cumulativeTokenCount !== undefined
          ? { cumulative_token_count: cumulativeTokenCount }
          : {}),
        ...(systemTokens !== undefined ? { system_tokens: systemTokens } : {}),
        ...(toolsTokens !== undefined ? { tools_tokens: toolsTokens } : {}),
        ...(summarizationCount !== undefined
          ? { summarization_count: summarizationCount }
          : {}),
      };

      callbacks?.onMessage?.(
        MessageFactory.createMessage('', false, messageProps),
      );
      return;
    }

    texts.forEach((text) => {
      // For streaming, preserve all text including whitespace-only chunks (newlines are critical for markdown)
      // For non-streaming, skip empty text
      const shouldProcess = isAgentResponse
        ? text.length > 0
        : text.trim().length > 0;

      if (shouldProcess) {
        // Mark agent_response messages as streaming
        // Add token_count, cumulative_token_count, system_tokens, tools_tokens, and summarization_count to final messages
        const messageProps = isAgentResponse
          ? {
              isStreaming: !isFinal, // Not streaming if this is the final event
              ...(isFinal && tokenCount !== undefined
                ? { token_count: tokenCount }
                : {}),
              ...(isFinal && cumulativeTokenCount !== undefined
                ? { cumulative_token_count: cumulativeTokenCount }
                : {}),
              ...(isFinal && systemTokens !== undefined
                ? { system_tokens: systemTokens }
                : {}),
              ...(isFinal && toolsTokens !== undefined
                ? { tools_tokens: toolsTokens }
                : {}),
              ...(isFinal && summarizationCount !== undefined
                ? { summarization_count: summarizationCount }
                : {}),
            }
          : {};

        callbacks?.onMessage?.(
          MessageFactory.createMessage(text, false, messageProps),
        );
      }
    });
  }

  private processToolCallsHistorical(
    parts: any[],
    timestamp: Date,
    messages: Message[],
  ): void {
    const firstPart = parts[0];
    if (firstPart?.function_call) {
      const toolMessages = processToolCallEvent(
        firstPart.function_call,
        timestamp,
      );
      messages.push(...toolMessages);
    } else if (firstPart?.function_response) {
      const responseMessage = processToolResponseEvent(
        firstPart.function_response,
        timestamp,
      );
      messages.push(responseMessage);
    }
  }

  private processRegularTextHistorical(
    parts: any[],
    event: any,
    timestamp: Date,
    messages: Message[],
    lastUserMsg: { text: string; timestamp: number } | null,
  ): { text: string; timestamp: number } | null {
    let updatedLastUserMsg = lastUserMsg;

    for (const part of parts) {
      if (!part.text || part.function_call || part.function_response) continue;

      const isUser = event.content?.role === 'user' || event.author === 'user';
      const { cleanedText, attachments } = isUser
        ? extractFileAttachmentsFromText(part.text)
        : { cleanedText: part.text, attachments: [] };

      // Deduplicate user messages
      if (
        isUser &&
        this.shouldDeduplicateUserMessage(cleanedText, timestamp, lastUserMsg)
      ) {
        continue;
      }

      // Check if this text contains summarization XML markers (fallback for backends that store as regular messages)
      if (!isUser) {
        // Check for summarization start marker
        if (cleanedText.includes('<summarization-start>')) {
          const summarizationStartMatch = cleanedText.match(
            /<summarization-start>(.+?)<\/summarization-start>/,
          );
          if (summarizationStartMatch) {
            try {
              const startData = JSON.parse(summarizationStartMatch[1]);
              const summarizationStartMessage = processSummarizationStartEvent(
                startData,
                timestamp,
              );
              messages.push(summarizationStartMessage);
              continue;
            } catch (e) {
              console.error('Error parsing summarization start from text:', e);
            }
          }
        }

        // Check for summarization result marker
        if (cleanedText.includes('<summarization-result>')) {
          const summarizationResultMatch = cleanedText.match(
            /<summarization-result>(.+?)<\/summarization-result>/,
          );
          if (summarizationResultMatch) {
            try {
              const resultData = JSON.parse(summarizationResultMatch[1]);
              const summarizationResultMessage =
                processSummarizationResultEvent(
                  resultData.content,
                  {
                    tokens_after: resultData.tokens_after,
                    timestamp: resultData.timestamp,
                  },
                  timestamp,
                );
              messages.push(summarizationResultMessage);
              continue;
            } catch (e) {
              console.error('Error parsing summarization result from text:', e);
            }
          }
        }
      }

      const message: Message = {
        text: cleanedText,
        isUser,
        timestamp,
        ...(attachments.length > 0 && { attachments }),
        ...(event.metadata?.token_count !== undefined && {
          token_count: event.metadata.token_count,
        }),
      };

      messages.push(message);

      if (isUser) {
        updatedLastUserMsg = {
          text: cleanedText,
          timestamp: timestamp.getTime(),
        };
      }
    }

    return updatedLastUserMsg;
  }

  private shouldDeduplicateUserMessage(
    text: string,
    timestamp: Date,
    lastUserMsg: { text: string; timestamp: number } | null,
  ): boolean {
    return (
      lastUserMsg !== null &&
      lastUserMsg.text === text &&
      Math.abs(timestamp.getTime() - lastUserMsg.timestamp) < 2000
    );
  }
}

// Helper functions
function extractAllTextsFromEvent(event: any): string[] {
  const texts: string[] = [];
  if (event.content && event.content.parts) {
    for (const part of event.content.parts) {
      if (part.text) {
        texts.push(part.text);
      }
      if (
        part.functionResponse &&
        part.functionResponse.response &&
        part.functionResponse.response.result &&
        Array.isArray(part.functionResponse.response.result.content)
      ) {
        for (const c of part.functionResponse.response.result.content) {
          if (c.text) {
            texts.push(c.text);
          }
        }
      }
    }
  }
  return texts;
}

function extractFileAttachmentsFromText(text: string): {
  cleanedText: string;
  attachments: FileAttachment[];
} {
  // Simplified version - return text as-is for now
  return { cleanedText: text, attachments: [] };
}

// ============== PUBLIC API ==============

export function processStreamingEvents(
  reader: ReadableStreamDefaultReader<Uint8Array>,
  decoder: TextDecoder,
  callbacks: ChatEventCallbacks,
  abortSignal?: AbortSignal,
): Promise<void> {
  const processor = new UnifiedChatEventProcessor();
  const context: ProcessingContext = {
    isStreaming: true,
    sessionIdSet: false,
    callbacks,
  };

  return processStreamWithUnifiedProcessor(
    reader,
    decoder,
    processor,
    context,
    abortSignal,
  );
}

// Stream processing with unified processor
async function processStreamWithUnifiedProcessor(
  reader: ReadableStreamDefaultReader<Uint8Array>,
  decoder: TextDecoder,
  processor: UnifiedChatEventProcessor,
  context: ProcessingContext,
  abortSignal?: AbortSignal,
): Promise<void> {
  let buffer = '';
  let done = false;
  let readerCancelled = false;

  try {
    while (!done) {
      const { value, done: doneReading } = await reader.read();
      done = doneReading;

      if (abortSignal?.aborted) {
        if (!readerCancelled) {
          await reader.cancel().catch((err) => {
            console.warn('Error canceling stream reader during abort:', err);
          });
          readerCancelled = true;
        }
        context.callbacks?.onInterrupted?.();
        return;
      }

      if (value) {
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          if (!line.trim()) continue;

          if (abortSignal?.aborted) {
            if (!readerCancelled) {
              await reader.cancel().catch((err) => {
                console.warn(
                  'Error canceling stream reader during abort:',
                  err,
                );
              });
              readerCancelled = true;
            }
            context.callbacks?.onInterrupted?.();
            return;
          }

          try {
            const event = JSON.parse(line);
            context = processor.processEvent(event, context);
          } catch (err) {
            console.error('Error parsing event line:', err, line);
          }
        }
      }
    }

    // Process any remaining buffer content
    if (buffer.trim()) {
      try {
        const event = JSON.parse(buffer);
        processor.processEvent(event, context);
      } catch (err) {
        console.error('Error parsing final buffer:', err, buffer);
      }
    }
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      console.log('Stream processing was aborted');
      context.callbacks?.onInterrupted?.();
      return;
    }

    console.error('Stream processing error:', error);
    throw error;
  } finally {
    // ✅ MEMORY LEAK FIX: Always ensure reader is cancelled to prevent resource leaks
    if (!readerCancelled) {
      try {
        await reader.cancel();
      } catch (err) {
        console.warn('Error canceling stream reader during cleanup:', err);
      }
    }
  }
}

export function reconstructMessagesFromEvents(events: any[]): Message[] {
  const sortedEvents = [...events].sort(
    (a, b) => (a.timestamp || 0) - (b.timestamp || 0),
  );
  const processor = new UnifiedChatEventProcessor();
  let context: ProcessingContext = {
    isStreaming: false,
    messages: [],
    lastUserMsg: null,
  };

  for (const event of sortedEvents) {
    context = processor.processEvent(event, context);
  }

  // Group tool calls with their results to extract titles
  const groupedMessages = groupToolCallsWithResults(context.messages || []);

  return groupedMessages;
}

/**
 * Reconstruct messages directly from conversation history format
 * Used when loading conversations via /api/conversations/history endpoint
 * which returns messages array instead of events
 */
export function reconstructMessagesFromHistoryFormat(
  historyMessages: any[],
): Message[] {
  const messages: Message[] = historyMessages.map((msg) => {
    const timestamp = msg.timestamp
      ? typeof msg.timestamp === 'string'
        ? new Date(msg.timestamp)
        : new Date(msg.timestamp * 1000)
      : new Date();

    let isUser = msg.role === 'user';
    let text = msg.content || '';
    let sender: string | undefined;

    const isSlackContext = msg.message_type === 'slack_thread_context';

    if (isSlackContext) {
      const speakerLabel = msg.sender as string | undefined;
      if (speakerLabel && text.startsWith(`${speakerLabel}: `)) {
        text = text.slice(speakerLabel.length + 2);
      } else {
        const colonIdx = text.indexOf(': ');
        if (
          colonIdx > 0 &&
          colonIdx <= 40 &&
          !text.slice(0, colonIdx).includes(' ')
        ) {
          text = text.slice(colonIdx + 2);
        }
      }

      if (msg.is_invoker !== null && msg.is_invoker !== undefined) {
        isUser = msg.is_invoker as boolean;
      }

      if (!isUser && speakerLabel) {
        sender = speakerLabel;
      }
    }

    return {
      text,
      isUser,
      timestamp,
      ...(sender !== undefined && { sender }),
      ...(msg.token_count !== undefined && { token_count: msg.token_count }),
    };
  });

  // Group tool calls with their results to extract titles
  const groupedMessages = groupToolCallsWithResults(messages);

  return groupedMessages;
}

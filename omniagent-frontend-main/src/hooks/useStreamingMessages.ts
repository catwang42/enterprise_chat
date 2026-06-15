import { useRef, useCallback } from 'react';
import { Message } from '@src/types/chat';

interface StreamingMessageState {
  threadId: string | null;
  messageIndex: number;
  accumulatedText: string;
}

/**
 * Hook to manage streaming message accumulation with debouncing
 * Batches rapid chunks for smooth rendering performance
 */
export function useStreamingMessages() {
  const streamingStateRef = useRef<StreamingMessageState | null>(null);
  const debounceTimerRef = useRef<number | null>(null);
  const pendingChunkRef = useRef<string>('');

  /**
   * Check if we should update the last message or create a new one
   *
   * CRITICAL: This function enforces strict separation between thinking and non-thinking messages
   */
  const shouldUpdateLastMessage = useCallback(
    (
      messages: Message[],
      incomingMessage: Message,
      threadId: string | null,
    ): boolean => {
      if (messages.length === 0) return false;

      const lastMessage = messages[messages.length - 1];

      // Don't update if the last message is from user
      if (lastMessage.isUser) return false;

      // Don't update if the last message is a tool call or response
      if (
        lastMessage.text.includes('<tool-call>') ||
        lastMessage.text.includes('<tool-response>')
      ) {
        return false;
      }

      // Don't update notifications (they're always complete)
      if (lastMessage.isNotification) return false;

      // Don't update if the incoming message is from user
      if (incomingMessage.isUser) return false;

      // Don't update if the incoming message is a tool call or response
      if (
        incomingMessage.text.includes('<tool-call>') ||
        incomingMessage.text.includes('<tool-response>')
      ) {
        return false;
      }

      // === CRITICAL TYPE GUARD: Thinking and non-thinking messages MUST be separate ===
      const lastIsThinking = lastMessage.isThinking === true;
      const incomingIsThinking = incomingMessage.isThinking === true;

      if (lastIsThinking !== incomingIsThinking) {
        return false;
      }

      // === THINKING MESSAGE HANDLING ===
      if (lastIsThinking && incomingIsThinking) {
        // Both are thinking messages

        // Allow thinking messages to accumulate while both are streaming
        if (lastMessage.isStreaming && incomingMessage.isStreaming) {
          return true;
        }

        // Special case: Finalize thinking message with empty non-streaming marker
        if (
          lastMessage.isStreaming &&
          !incomingMessage.isStreaming &&
          incomingMessage.text === ''
        ) {
          return true;
        }

        // Don't combine complete (non-streaming) thinking messages
        return false;
      }

      // === NON-THINKING MESSAGE HANDLING ===
      // At this point, both messages are confirmed to be non-thinking

      // Update if last message is streaming and incoming message is also streaming
      if (lastMessage.isStreaming && incomingMessage.isStreaming) {
        return true;
      }

      // Special case: Empty message with token metadata should update the last message
      // This is how the backend sends token count updates without creating empty bubbles
      if (
        incomingMessage.text === '' &&
        (incomingMessage.token_count !== undefined ||
          incomingMessage.cumulative_token_count !== undefined)
      ) {
        return true;
      }

      return false;
    },
    [],
  );

  /**
   * Add a streaming chunk to the current message
   * Uses micro-debouncing to batch rapid updates
   */
  const addStreamingChunk = useCallback(
    (
      chunk: string,
      updateMessages: (updater: (messages: Message[]) => Message[]) => void,
    ) => {
      // Accumulate the chunk
      pendingChunkRef.current += chunk;

      // Clear existing timer
      if (debounceTimerRef.current !== null) {
        cancelAnimationFrame(debounceTimerRef.current);
      }

      // Schedule update with requestAnimationFrame for smooth rendering
      debounceTimerRef.current = requestAnimationFrame(() => {
        const textToAdd = pendingChunkRef.current;
        pendingChunkRef.current = '';

        updateMessages((prevMessages) => {
          if (prevMessages.length === 0) return prevMessages;

          const updatedMessages = [...prevMessages];
          const lastIndex = updatedMessages.length - 1;
          const lastMessage = updatedMessages[lastIndex];

          // Update the last message with accumulated text
          updatedMessages[lastIndex] = {
            ...lastMessage,
            text: lastMessage.text + textToAdd,
            isStreaming: true,
          };

          return updatedMessages;
        });

        debounceTimerRef.current = null;
      });
    },
    [],
  );

  /**
   * Finalize the streaming message (remove streaming flag and trim final text)
   */
  const finalizeStreamingMessage = useCallback(
    (updateMessages: (updater: (messages: Message[]) => Message[]) => void) => {
      // Flush any pending chunks immediately
      if (debounceTimerRef.current !== null) {
        cancelAnimationFrame(debounceTimerRef.current);
        debounceTimerRef.current = null;
      }

      const pendingText = pendingChunkRef.current;
      pendingChunkRef.current = '';

      updateMessages((prevMessages) => {
        if (prevMessages.length === 0) return prevMessages;

        const updatedMessages = [...prevMessages];
        const lastIndex = updatedMessages.length - 1;
        const lastMessage = updatedMessages[lastIndex];

        // Only finalize if it's actually streaming
        if (lastMessage.isStreaming) {
          const finalText = pendingText
            ? lastMessage.text + pendingText
            : lastMessage.text;
          // Preserve all whitespace - markdown needs trailing spaces/newlines
          updatedMessages[lastIndex] = {
            ...lastMessage,
            text: finalText,
            isStreaming: false,
          };
        }

        return updatedMessages;
      });

      // Reset state
      streamingStateRef.current = null;
    },
    [],
  );

  /**
   * Reset streaming state (call when switching threads or starting new message)
   */
  const resetStreamingState = useCallback(() => {
    if (debounceTimerRef.current !== null) {
      cancelAnimationFrame(debounceTimerRef.current);
      debounceTimerRef.current = null;
    }
    pendingChunkRef.current = '';
    streamingStateRef.current = null;
  }, []);

  return {
    shouldUpdateLastMessage,
    addStreamingChunk,
    finalizeStreamingMessage,
    resetStreamingState,
  };
}

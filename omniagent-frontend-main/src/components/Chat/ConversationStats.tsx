import { useState, useRef, useEffect } from 'react';
import { getBaseUrl } from '@helpers/utilsHelper';

interface ConversationStatsProps {
  cumulativeTokenCount: number;
  systemTokens?: number;
  toolsTokens?: number;
  summarizationCount?: number;
  contextLimit?: number;
  sessionId?: string;
  modelId?: string;
  // Actuals from the most recent API call. When both are set, the panel shows the
  // true context-window state (input_tokens the model just saw + output_tokens it
  // produced) instead of the estimation-based cumulative count.
  latestActualInputTokens?: number;
  latestActualOutputTokens?: number;
  onSummarizationStart?: (text: string) => void; // Adds in_progress message to chat UI only
  onSummarizeComplete?: (summaryText: string) => void; // Sends completed summary to agent
}

export function ConversationStats({
  cumulativeTokenCount,
  systemTokens,
  toolsTokens,
  summarizationCount = 0,
  contextLimit = 200000,
  sessionId,
  modelId,
  latestActualInputTokens,
  latestActualOutputTokens,
  onSummarizationStart,
  onSummarizeComplete,
}: ConversationStatsProps) {
  const [showBreakdown, setShowBreakdown] = useState(false);
  const [isSummarizing, setIsSummarizing] = useState(false);
  const [summarizationError, setSummarizationError] = useState<string | null>(
    null,
  );
  const dialogRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);

  // Close dialog when clicking outside
  useEffect(() => {
    if (!showBreakdown) {
      return undefined;
    }

    function handleClickOutside(event: MouseEvent) {
      if (
        dialogRef.current &&
        !dialogRef.current.contains(event.target as Node) &&
        buttonRef.current &&
        !buttonRef.current.contains(event.target as Node)
      ) {
        setShowBreakdown(false);
      }
    }

    document.addEventListener('mousedown', handleClickOutside);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, [showBreakdown]);

  const handleSummarize = async () => {
    if (!sessionId) {
      setSummarizationError('Session ID not available');
      return;
    }

    setIsSummarizing(true);
    setSummarizationError(null);

    try {
      const response = await fetch(
        `${getBaseUrl()}/api/conversations/${sessionId}/summarize`,
        {
          method: 'POST',
          credentials: 'include',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ model_id: modelId }),
        },
      );

      if (!response.ok || !response.body) {
        const errorData = await response.json().catch(() => ({}));
        setSummarizationError(
          errorData.error || 'Failed to summarize conversation',
        );
        return;
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();

      const processStream = async (
        buffer: string,
        startData: any,
      ): Promise<void> => {
        const result = await reader.read();
        if (result.done) {
          return undefined;
        }

        const { value } = result;
        let newBuffer = buffer + decoder.decode(value, { stream: true });
        const lines = newBuffer.split('\n');
        newBuffer = lines.pop() || '';

        lines.forEach((line) => {
          if (!line.trim()) {
            // skip empty lines
            return;
          }

          try {
            const event = JSON.parse(line);

            if (event.type === 'summarization_start' && event.metadata) {
              // eslint-disable-next-line no-param-reassign
              startData = event.metadata;
              // Add in_progress message to chat UI only (not sent to agent)
              onSummarizationStart?.(
                `<summarization-start>${JSON.stringify({
                  messages_count: startData.messages_count,
                  tokens_before: startData.tokens_before,
                  status: 'in_progress',
                })}</summarization-start>`,
              );
            }

            if (event.type === 'summarization_result' && event.content) {
              const summaryText = `<summarization-start>${JSON.stringify({
                messages_count:
                  startData?.messages_count ||
                  event.metadata?.messages_count ||
                  0,
                tokens_before:
                  startData?.tokens_before ||
                  event.metadata?.tokens_before ||
                  0,
                status: 'completed',
              })}</summarization-start><summarization-result>${JSON.stringify({
                tokens_after: event.metadata?.tokens_after || 0,
                content: event.content,
              })}</summarization-result>

Conversation has been summarized to reduce token usage. The summarized content has been added to the context. Please wait for the next user instruction or question.`;
              onSummarizeComplete?.(summaryText);
            }
          } catch {
            // skip unparseable lines
          }
        });

        await processStream(newBuffer, startData);
        return undefined;
      };

      await processStream('', null);

      setShowBreakdown(false);
    } catch (error) {
      setSummarizationError(
        error instanceof Error
          ? error.message
          : 'An error occurred during summarization',
      );
    } finally {
      setIsSummarizing(false);
    }
  };

  // Format with precision tuned so nearby values don't collapse to the same bucket
  // (e.g. input 10.6k vs total 10.7k remain distinguishable). Numbers under 1k show
  // exact so small outputs (e.g. 53 tokens) read clearly.
  const formatTokenCount = (tokens: number): string => {
    if (tokens >= 1_000_000) {
      return `${(tokens / 1_000_000).toFixed(1)}M`;
    }
    if (tokens >= 100_000) {
      return `${Math.round(tokens / 1000)}k`;
    }
    if (tokens >= 1_000) {
      return `${(tokens / 1000).toFixed(1)}k`;
    }
    return tokens.toLocaleString('en-US');
  };

  // System/tools are only populated during active streaming (token_count event).
  const hasSeparateBreakdown =
    systemTokens !== undefined && toolsTokens !== undefined;
  const effectiveOverhead = (systemTokens ?? 0) + (toolsTokens ?? 0);

  // Derive Input/Output/Total with graceful fallback to estimation so the layout stays
  // the same across states (fresh chat, old chat, active pre-actuals, active with actuals).
  // Output is unknown until the first API call reports usage — shown as "—" in that case.
  const hasActualInput = latestActualInputTokens !== undefined;
  const hasActualOutput = latestActualOutputTokens !== undefined;
  const inputTokens = hasActualInput
    ? (latestActualInputTokens ?? 0)
    : cumulativeTokenCount;
  const outputTokens = hasActualOutput ? (latestActualOutputTokens ?? 0) : null;
  const totalTokens = hasActualInput
    ? inputTokens + (outputTokens ?? 0)
    : cumulativeTokenCount;

  const usedFormatted = formatTokenCount(totalTokens);
  const limitFormatted = formatTokenCount(contextLimit);
  const percentage = (totalTokens / contextLimit) * 100;

  // Show nested estimated breakdown when streaming data has populated system/tools.
  const showNestedBreakdown = hasSeparateBreakdown && effectiveOverhead > 0;

  return (
    <div className="relative">
      <button
        ref={buttonRef}
        onClick={() => setShowBreakdown(!showBreakdown)}
        className="inline-flex items-center gap-2 px-2 py-1 rounded-full bg-gray-100 dark:bg-gray-800 border border-gray-200 dark:border-gray-700 text-xs hover:bg-gray-150 dark:hover:bg-gray-750 transition-colors"
      >
        <div className="flex items-center gap-1.5 text-gray-600 dark:text-gray-400">
          <span className="font-medium">Context</span>
          <span className="text-gray-900 dark:text-gray-100">
            {hasActualInput ? '' : '~'}
            {usedFormatted}/{limitFormatted}
          </span>
        </div>
        <span
          className={`font-medium ${percentage > 70 ? 'text-red-500' : percentage > 50 ? 'text-amber-500' : 'text-emerald-500'}`}
        >
          ({percentage.toFixed(0)}%)
        </span>
      </button>

      {/* Breakdown Tooltip */}
      {showBreakdown && (
        <div
          ref={dialogRef}
          className="absolute bottom-full right-0 mb-2 z-50 w-64 p-3 rounded-lg bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 shadow-lg"
        >
          <div className="text-xs space-y-2">
            {/* Header */}
            <div className="font-semibold text-gray-900 dark:text-gray-100 pb-2 border-b border-gray-200 dark:border-gray-700">
              Token usage breakdown
            </div>

            {/* Input row — actual when available, cumulative estimation otherwise */}
            <div className="flex items-center justify-between">
              <span className="text-gray-600 dark:text-gray-400 font-semibold">
                Input{' '}
                <span className="text-[10px] font-normal text-gray-500 dark:text-gray-400">
                  (incl. history)
                </span>
                :
              </span>
              <span className="font-semibold text-gray-900 dark:text-gray-100">
                {hasActualInput ? '' : '~'}
                {formatTokenCount(inputTokens)}
              </span>
            </div>

            {/* Nested estimated component breakdown (shown once streaming populates it) */}
            {showNestedBreakdown && (
              <div className="ml-2 pl-3 border-l border-gray-200 dark:border-gray-700 space-y-1">
                <div className="flex items-center justify-between">
                  <span className="text-gray-600 dark:text-gray-400">
                    System Prompt:
                  </span>
                  <span className="font-medium text-gray-600 dark:text-gray-400">
                    ~{formatTokenCount(systemTokens || 0)}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-gray-600 dark:text-gray-400">
                    Tools Overhead:
                  </span>
                  <span className="font-medium text-gray-600 dark:text-gray-400">
                    ~{formatTokenCount(toolsTokens || 0)}
                  </span>
                </div>
                <div className="text-[10px] text-gray-500 dark:text-gray-400 italic">
                  * Estimated breakdowns
                </div>
              </div>
            )}

            {/* Output row — "—" until the first API call reports usage */}
            <div className="flex items-center justify-between">
              <span className="text-gray-600 dark:text-gray-400 font-semibold">
                Output{' '}
                <span className="text-[10px] font-normal text-gray-500 dark:text-gray-400">
                  (latest response)
                </span>
                :
              </span>
              <span className="font-semibold text-gray-900 dark:text-gray-100">
                {outputTokens === null ? (
                  <span className="text-gray-400 dark:text-gray-500">—</span>
                ) : (
                  formatTokenCount(outputTokens)
                )}
              </span>
            </div>

            {/* Total row */}
            <div className="flex items-center justify-between pt-1 border-t border-gray-100 dark:border-gray-700">
              <span className="font-semibold text-gray-900 dark:text-gray-100">
                Total:
              </span>
              <span className="font-semibold text-gray-900 dark:text-gray-100">
                {hasActualInput ? '' : '~'}
                {formatTokenCount(totalTokens)}
              </span>
            </div>

            {/* Summarization Count */}
            <div className="flex items-center justify-between pt-2 border-t border-gray-200 dark:border-gray-700">
              <span className="text-gray-600 dark:text-gray-400 font-semibold">
                Chat summaries:
              </span>
              <span className="font-semibold text-blue-600 dark:text-blue-400">
                {summarizationCount}x
              </span>
            </div>
          </div>

          {/* Action Buttons */}
          <div className="flex gap-2 mt-3 pt-3 border-t border-gray-200 dark:border-gray-700">
            <button
              onClick={handleSummarize}
              disabled={isSummarizing || !sessionId}
              className="flex-1 px-2 py-1.5 rounded text-xs font-medium bg-blue-600 hover:bg-blue-700 disabled:bg-blue-600 disabled:opacity-50 text-white transition-colors"
            >
              {isSummarizing ? 'Summarizing...' : 'Summarize Chat'}
            </button>
          </div>

          {/* Error Message */}
          {summarizationError && (
            <div className="mt-2 p-2 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded text-[10px] text-red-700 dark:text-red-400">
              Failed to summarize chat. Please try again.
            </div>
          )}
        </div>
      )}
    </div>
  );
}

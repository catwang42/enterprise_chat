/**
 * useBrickExecution - Hook for executing bricks with streaming progress.
 *
 * Manages execution state, progress tracking, abort functionality,
 * and result handling for custom UI brick execution.
 */

import { useState, useCallback, useRef } from 'react';
import { brickUIService } from '@src/services/brickUIService';
import {
  BrickExecutionRequest,
  BrickExecutionResponse,
  ExecutionProgress,
  StreamEvent,
  UseBrickExecutionOptions,
  UseBrickExecutionState,
} from '@src/types/brickUI';

/**
 * Hook for executing bricks with streaming progress updates.
 *
 * @param options - Optional callbacks for progress, errors, and completion
 * @returns State object with execute, abort, isExecuting, progress, result, error
 *
 * @example
 * ```tsx
 * const { execute, abort, isExecuting, progress, result, error } = useBrickExecution({
 *   onProgress: (p) => console.log('Progress:', p.percentage),
 *   onComplete: (r) => console.log('Done:', r),
 * });
 *
 * // Execute with streaming
 * await execute({
 *   brick_name: 'evals_agent',
 *   parameters: { target_brick: 'jarvis', dataset_name: 'test-dataset' },
 * });
 * ```
 */
export function useBrickExecution(
  options: UseBrickExecutionOptions = {},
): UseBrickExecutionState {
  const [isExecuting, setIsExecuting] = useState(false);
  const [progress, setProgress] = useState<ExecutionProgress | null>(null);
  const [result, setResult] = useState<BrickExecutionResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const abortControllerRef = useRef<AbortController | null>(null);
  const optionsRef = useRef(options);
  optionsRef.current = options;

  const execute = useCallback(async (request: BrickExecutionRequest) => {
    // Reset state
    setIsExecuting(true);
    setProgress(null);
    setResult(null);
    setError(null);

    // Create new abort controller
    abortControllerRef.current = new AbortController();

    try {
      // Use streaming execution
      const eventStream = brickUIService.executeStreaming(
        request,
        abortControllerRef.current.signal,
      );

      const handleEvent = (event: StreamEvent) => {
        switch (event.type) {
          case 'progress': {
            const progressData = event.data as ExecutionProgress;
            setProgress(progressData);
            optionsRef.current.onProgress?.(progressData);
            break;
          }

          case 'partial_result': {
            optionsRef.current.onPartialResult?.(event.data);
            break;
          }

          case 'final_result': {
            const finalResult: BrickExecutionResponse = {
              status: 'completed',
              result: event.data as Record<string, unknown>,
            };
            setResult(finalResult);
            optionsRef.current.onComplete?.(finalResult);
            break;
          }

          case 'error': {
            const errorData = event.data as { error: string };
            setError(errorData.error);
            optionsRef.current.onError?.(errorData.error);
            break;
          }

          case 'done': {
            // Stream completed
            break;
          }

          default: {
            break;
          }
        }
      };

      const consumeStream = async (): Promise<void> => {
        const nextEvent = await eventStream.next();
        if (nextEvent.done || !nextEvent.value) {
          return;
        }

        handleEvent(nextEvent.value);
        await consumeStream();
      };

      await consumeStream();
    } catch (err) {
      // Handle abort
      if (err instanceof Error && err.name === 'AbortError') {
        setError('Execution cancelled');
        return;
      }

      // Handle other errors
      const errorMessage =
        err instanceof Error ? err.message : 'Execution failed';
      setError(errorMessage);
      optionsRef.current.onError?.(errorMessage);
    } finally {
      setIsExecuting(false);
      abortControllerRef.current = null;
    }
  }, []);

  const abort = useCallback(() => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    setIsExecuting(false);
    setProgress(null);
  }, []);

  return {
    execute,
    abort,
    isExecuting,
    progress,
    result,
    error,
  };
}

/**
 * Brick UI Service - API client for custom UI execution.
 *
 * Provides methods for:
 * - Executing bricks with form-based inputs
 * - Streaming execution with progress updates
 * - Fetching dynamic dropdown options
 */

import { getBaseUrl } from '@helpers/utilsHelper';
import {
  BrickConfig,
  BrickExecutionRequest,
  BrickExecutionResponse,
  OptionItem,
  StreamEvent,
} from '@src/types/brickUI';

const API_BASE = `${getBaseUrl()}/api/brick`;

/**
 * Execute a brick (non-streaming).
 *
 * @param request - Execution request with brick_name and parameters
 * @returns Promise resolving to execution response
 */
export async function executeBrick(
  request: BrickExecutionRequest,
): Promise<BrickExecutionResponse> {
  const response = await fetch(`${API_BASE}/execute`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    credentials: 'include',
    body: JSON.stringify(request),
  });

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));
    throw new Error(errorData.detail || `Request failed: ${response.status}`);
  }

  return response.json();
}

/**
 * Execute a brick with streaming progress updates.
 *
 * @param request - Execution request with brick_name and parameters
 * @param signal - AbortSignal for cancellation
 * @returns AsyncGenerator yielding StreamEvent objects
 */
export async function* executeStreaming(
  request: BrickExecutionRequest,
  signal?: AbortSignal,
): AsyncGenerator<StreamEvent, void, unknown> {
  const response = await fetch(`${API_BASE}/execute/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    credentials: 'include',
    body: JSON.stringify(request),
    signal,
  });

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));
    throw new Error(errorData.detail || `Request failed: ${response.status}`);
  }

  if (!response.body) {
    throw new Error('Response body is null');
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let currentEvent: { type?: string; data?: string } = {};

  const parseLine = (line: string): StreamEvent | null => {
    if (line.startsWith('event: ')) {
      currentEvent.type = line.slice(7).trim();
      return null;
    }

    if (line.startsWith('data: ')) {
      currentEvent.data = line.slice(6);
      return null;
    }

    if (line === '' && currentEvent.type && currentEvent.data) {
      try {
        const data = JSON.parse(currentEvent.data);
        const parsedEvent: StreamEvent = {
          type: currentEvent.type as StreamEvent['type'],
          data,
        };
        currentEvent = {};
        return parsedEvent;
      } catch (e) {
        console.warn('Failed to parse SSE data:', currentEvent.data);
        currentEvent = {};
        return null;
      }
    }

    return null;
  };

  const readAndParse = async function* (): AsyncGenerator<StreamEvent, void, unknown> {
    const { done, value } = await reader.read();
    if (done) {
      return;
    }

    buffer += decoder.decode(value, { stream: true });

    // Parse SSE events from buffer
    const lines = buffer.split('\n');
    buffer = lines.pop() || ''; // Keep incomplete line in buffer

    for (let index = 0; index < lines.length; index += 1) {
      const parsedEvent = parseLine(lines[index]);
      if (parsedEvent) {
        yield parsedEvent;
      }
    }

    yield* readAndParse();
  };

  try {
    yield* readAndParse();
  } finally {
    reader.releaseLock();
  }
}

/**
 * Fetch dynamic dropdown options for a brick's form field.
 *
 * @param brickName - Name of the brick (e.g., 'evals_agent')
 * @param field - Field name to get options for (e.g., 'target_brick')
 * @returns Promise resolving to array of OptionItem
 */
export async function fetchOptions(
  brickName: string,
  field: string,
): Promise<OptionItem[]> {
  const params = new URLSearchParams({ field });
  const response = await fetch(`${API_BASE}/${brickName}/options?${params}`, {
    method: 'GET',
    credentials: 'include',
  });

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));
    throw new Error(errorData.detail || `Request failed: ${response.status}`);
  }

  return response.json();
}

/**
 * Fetch the current configuration of a brick (model, temperature, system prompt, etc.).
 *
 * @param brickName - Name of the brick/agent (e.g., 'jarvis', 'finsight')
 * @returns Promise resolving to BrickConfig
 */
export async function fetchBrickConfig(brickName: string): Promise<BrickConfig> {
  const response = await fetch(`${API_BASE}/${brickName}/config`, {
    method: 'GET',
    credentials: 'include',
  });

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));
    throw new Error(errorData.detail || `Request failed: ${response.status}`);
  }

  return response.json();
}

// Export as a service object for consistency with other services
export const brickUIService = {
  execute: executeBrick,
  executeStreaming,
  fetchOptions,
  fetchBrickConfig,
};

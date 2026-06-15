import { getBaseUrl } from '@helpers/utilsHelper';
import { getUsername } from '@src/utils/auth';

const SESSION_KEY = 'topx_reknew_session_id';

/**
 * Get or create a persistent session UUID.
 * Stored in localStorage so Re-knew resumes the same conversation on return visits.
 */
export function getOrCreateSessionId(): string {
  const existing = localStorage.getItem(SESSION_KEY);
  if (existing) return existing;
  const newId = crypto.randomUUID();
  localStorage.setItem(SESSION_KEY, newId);
  return newId;
}

/**
 * Generate a fresh session UUID, overwriting the stored one.
 * Called when the user clicks "New Chat".
 */
export function resetSessionId(): string {
  const newId = crypto.randomUUID();
  localStorage.setItem(SESSION_KEY, newId);
  return newId;
}

export interface PageContext {
  currentCycle: string;
  cycleName: string;
  initiatives: any[];
  filters: {
    initiative: string;
    tfLead: string;
    impactHealth: string;
  };
  viewMode: string;
  isHistorical: boolean;
}

export interface StreamCallbacks {
  onChunk?: (chunk: string) => void;
  onComplete?: (messageId?: string) => void;
  onMessageId?: (id: string) => void;
  onError?: (error: Error) => void;
}

/**
 * Build context string from dashboard page data
 */
export function buildPageContext(pageContext: PageContext): string {
  const {
    cycleName,
    currentCycle,
    initiatives,
    filters,
    viewMode,
    isHistorical,
  } = pageContext;

  // Count initiatives by health status
  const atRiskCount = initiatives.filter(
    (i) => i.impactHealthFlag === 'At Risk',
  ).length;
  const achievedCount = initiatives.filter(
    (i) => i.impactHealthFlag === 'Achieved',
  ).length;
  const onTrackCount = initiatives.filter(
    (i) => i.impactHealthFlag === 'On Track',
  ).length;

  // Build initiative summaries (limit to first 20 for context size)
  const initiativeSummaries = initiatives
    .slice(0, 20)
    .map(
      (i) =>
        `- ${i.initiative}: ${i.impactHealthFlag || 'Unknown'} | TF Lead: ${i.tfLead || 'N/A'} | PA: ${i.pa || 'N/A'}`,
    )
    .join('\n');

  // Build active filters summary
  const activeFilters = [];
  if (filters.initiative) activeFilters.push(`Initiative: ${filters.initiative}`);
  if (filters.tfLead) activeFilters.push(`TF Lead: ${filters.tfLead}`);
  if (filters.impactHealth)
    activeFilters.push(`Health: ${filters.impactHealth}`);
  const filtersSummary =
    activeFilters.length > 0 ? activeFilters.join(', ') : 'None';

  return `
Current Dashboard Context:
- Reporting Cycle: ${cycleName} (${currentCycle})
- View Mode: ${viewMode}
- Data Mode: ${isHistorical ? 'Historical snapshot' : 'Live data'}
- Total Initiatives: ${initiatives.length}
- Active Filters: ${filtersSummary}

Health Status Summary:
- ✅ Achieved: ${achievedCount}
- 🟢 On Track: ${onTrackCount}
- ⚠️ At Risk: ${atRiskCount}

Initiative Details (showing first ${Math.min(20, initiatives.length)} of ${initiatives.length}):
${initiativeSummaries}

Available data: Initiative health flags, metrics, monthly actuals, Midas dimensions, TF leads, PAs, historical snapshots, trends.
  `.trim();
}

/**
 * Stream chat message to backend and handle response
 */
export async function streamChatMessage(
  userMessage: string,
  pageContext: PageContext,
  callbacks: StreamCallbacks = {},
  sessionId?: string,
): Promise<void> {
  const { onChunk, onComplete, onMessageId, onError } = callbacks;

  try {
    const baseUrl = getBaseUrl();
    const endpoint = `${baseUrl}/api/top40/chat`;

    // Build the context
    const context = buildPageContext(pageContext);

    // Prepare request body
    const requestBody: Record<string, unknown> = {
      message: userMessage,
      context,
      stream: true,
    };

    if (sessionId) {
      requestBody.session_id = sessionId;
    }

    // Make the API request
    const response = await fetch(endpoint, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      credentials: 'include',
      body: JSON.stringify(requestBody),
    });

    // Handle response errors
    if (!response.ok) {
      let errorMessage = `HTTP error! status: ${response.status}`;
      try {
        const errorData = await response.json();
        errorMessage = errorData.error || errorData.message || errorMessage;
      } catch {
        // Ignore JSON parse errors
      }
      throw new Error(errorMessage);
    }

    if (!response.body) {
      throw new Error('No response body received');
    }

    // Process the streaming response
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    const processLine = (line: string) => {
      if (line.startsWith('data: ')) {
        const dataStr = line.slice(6); // Remove "data: " prefix
        if (dataStr.trim() === '') {
          return false; // Skip empty data
        }

        try {
          const data = JSON.parse(dataStr);

          if (data.type === 'text' && data.content) {
            onChunk?.(data.content);
          } else if (data.type === 'done') {
            const messageId: string | undefined = data.message_id;
            if (messageId) {
              onMessageId?.(messageId);
            }
            onComplete?.(messageId);
            return true; // Signal completion
          } else if (data.type === 'error') {
            throw new Error(data.message || 'Unknown streaming error');
          }
        } catch (parseError) {
          console.warn('Failed to parse SSE data:', dataStr, parseError);
        }
      }
      return false;
    };

    const readStream = async () => {
      try {
        let isDone = false;

        // eslint-disable-next-line no-constant-condition
        while (!isDone) {
          // eslint-disable-next-line no-await-in-loop
          const { done, value } = await reader.read();

          if (done) {
            onComplete?.();
            break;
          }

          // Decode the chunk
          const chunk = decoder.decode(value, { stream: true });
          buffer += chunk;

          // Process SSE events (format: "data: {...}\n\n")
          const lines = buffer.split('\n');
          buffer = lines.pop() || ''; // Keep incomplete line in buffer

          // Process each line
          for (let i = 0; i < lines.length; i += 1) {
            if (processLine(lines[i])) {
              isDone = true;
              break;
            }
          }

          if (isDone) {
            break;
          }
        }
      } finally {
        reader.cancel();
      }
    };

    await readStream();
  } catch (error) {
    console.error('Error in streamChatMessage:', error);
    onError?.(error instanceof Error ? error : new Error(String(error)));
  }
}

export interface HistoricalMessage {
  text: string;
  isUser: boolean;
  timestamp: Date;
}

/**
 * Load prior conversation messages from the backend session state.
 * Returns null if there is no prior session or the session has no messages.
 */
export async function fetchSessionState(
  sessionId: string,
): Promise<HistoricalMessage[] | null> {
  try {
    const baseUrl = getBaseUrl();
    const userId = (await getUsername()) || 'anonymous';
    const endpoint = `${baseUrl}/api/session/${sessionId}/state?user_id=${encodeURIComponent(userId)}&app_name=topx_reknew`;

    const response = await fetch(endpoint, {
      method: 'GET',
      credentials: 'include',
    });

    if (!response.ok) {
      // 404 means no prior session — not an error, just start fresh
      if (response.status === 404) return null;
      console.warn(`fetchSessionState: HTTP ${response.status}`);
      return null;
    }

    const data = await response.json();
    const events: any[] = data.events ?? [];

    if (events.length === 0) return null;

    // Extract plain user/assistant text messages from the events array.
    // Events are sorted by timestamp (ascending).
    const sorted = [...events].sort(
      (a, b) => (a.timestamp ?? 0) - (b.timestamp ?? 0),
    );

    const messages: HistoricalMessage[] = sorted.flatMap((event) => {
      const parts: any[] = event.content?.parts ?? [];
      const isUser =
        event.content?.role === 'user' || event.author === 'user';
      const ts = event.timestamp ? new Date(event.timestamp * 1000) : new Date();

      return parts
        .filter(
          (part) => part.text && !part.function_call && !part.function_response,
        )
        .map((part) => part.text.trim())
        .filter((text: string) => text.length > 0)
        .map((text: string) => ({ text, isUser, timestamp: ts }));
    });

    return messages.length > 0 ? messages : null;
  } catch (error) {
    console.warn('fetchSessionState failed — starting fresh session:', error);
    return null;
  }
}

export interface FeedbackCallbacks {
  onChunk?: (chunk: string) => void;
  onComplete?: (newMessageId?: string) => void;
  onError?: (error: Error) => void;
}

/**
 * Submit thumbs-up/down feedback for a completed bot message.
 * Thumbs-up returns a plain JSON {status:"ok"} response (no stream).
 * Thumbs-down returns a new SSE stream (same format as /chat) with a follow-up response.
 */
export async function submitFeedback(
  messageId: string,
  rating: 'up' | 'down',
  callbacks: FeedbackCallbacks = {},
  followUp?: string,
): Promise<void> {
  const { onChunk, onComplete, onError } = callbacks;

  try {
    const baseUrl = getBaseUrl();
    const endpoint = `${baseUrl}/api/top40/chat/feedback`;

    const requestBody: Record<string, unknown> = {
      message_id: messageId,
      rating,
    };
    if (followUp) {
      requestBody.follow_up = followUp;
    }

    const response = await fetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'include',
      body: JSON.stringify(requestBody),
    });

    if (!response.ok) {
      let errorMessage = `HTTP error! status: ${response.status}`;
      try {
        const errorData = await response.json();
        errorMessage = errorData.error || errorData.message || errorMessage;
      } catch {
        // Ignore JSON parse errors
      }
      throw new Error(errorMessage);
    }

    // Thumbs-up: plain JSON response
    if (rating === 'up') {
      onComplete?.();
      return;
    }

    // Thumbs-down: SSE stream
    if (!response.body) {
      throw new Error('No response body received');
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    const processLine = (line: string): boolean => {
      if (line.startsWith('data: ')) {
        const dataStr = line.slice(6);
        if (dataStr.trim() === '') return false;

        try {
          const data = JSON.parse(dataStr);

          if (data.type === 'text' && data.content) {
            onChunk?.(data.content);
          } else if (data.type === 'done') {
            onComplete?.(data.message_id);
            return true;
          } else if (data.type === 'error') {
            throw new Error(data.message || 'Unknown streaming error');
          }
        } catch (parseError) {
          console.warn('Failed to parse SSE data:', dataStr, parseError);
        }
      }
      return false;
    };

    const readStream = async () => {
      try {
        let isDone = false;
        // eslint-disable-next-line no-constant-condition
        while (!isDone) {
          // eslint-disable-next-line no-await-in-loop
          const { done, value } = await reader.read();
          if (done) {
            onComplete?.();
            break;
          }
          const chunk = decoder.decode(value, { stream: true });
          buffer += chunk;
          const lines = buffer.split('\n');
          buffer = lines.pop() || '';
          for (let i = 0; i < lines.length; i += 1) {
            if (processLine(lines[i])) {
              isDone = true;
              break;
            }
          }
        }
      } finally {
        reader.cancel();
      }
    };

    await readStream();
  } catch (error) {
    console.error('Error in submitFeedback:', error);
    onError?.(error instanceof Error ? error : new Error(String(error)));
  }
}

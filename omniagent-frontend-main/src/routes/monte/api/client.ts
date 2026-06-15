/**
 * Monte API client — calls the analytics-portal backend at /api/monte/*.
 * Uses the same axios instance (with auth headers) as the rest of omniagent-web.
 */
import api from '@helpers/apiHelper';
import { isDevEnv, isStagingEnv } from '@helpers/envHelper';
import {
  DEV_API_ENDPOINT,
  STG_API_ENDPOINT,
  PRD_API_ENDPOINT,
} from '@constants/appConfigs';
import { getGoogleAccessToken } from '../lib/googleAccessToken';

const BASE = '/api/monte';

/**
 * Resolve the absolute backend base URL (mirrors logic in apiHelper).
 * Native fetch() uses a relative path by default, which hits the webpack dev
 * server instead of the FastAPI backend — so we must make URLs absolute.
 */
export const getBackendBase = (): string => {
  if (isDevEnv()) return DEV_API_ENDPOINT;
  if (isStagingEnv()) return STG_API_ENDPOINT;
  return PRD_API_ENDPOINT;
};

// Graphs
export const graphsApi = {
  list: () => api.get(`${BASE}/graphs`).then((r) => r.data),
  get: (id: string) => api.get(`${BASE}/graphs/${id}`).then((r) => r.data),
  create: (body: {
    name: string;
    description: string;
    nodes: unknown[];
    edges: unknown[];
  }) => api.post(`${BASE}/graphs`, body).then((r) => r.data),
  update: (
    id: string,
    body: {
      name?: string;
      description?: string;
      nodes?: unknown[];
      edges?: unknown[];
    },
  ) => api.put(`${BASE}/graphs/${id}`, body).then((r) => r.data),
  delete: (id: string) => api.delete(`${BASE}/graphs/${id}`),
  validate: (id: string) =>
    api.get(`${BASE}/graphs/${id}/validate`).then((r) => r.data),
  duplicate: (id: string) =>
    api.post(`${BASE}/graphs/${id}/duplicate`).then((r) => r.data),
};

// Simulation runs (graph-based)
export const simulationsApi = {
  enqueue: (graphId: string, nIterations: number, seed?: number) =>
    api
      .post(`${BASE}/runs`, {
        graph_id: graphId,
        n_iterations: nIterations,
        seed,
      })
      .then((r) => r.data),
  get: (runId: string) => api.get(`${BASE}/runs/${runId}`).then((r) => r.data),
  sensitivity: (runId: string) =>
    api.get(`${BASE}/runs/${runId}/sensitivity`).then((r) => r.data),
};

// Distributions
export const distributionsApi = {
  list: () => api.get(`${BASE}/distributions`).then((r) => r.data),
  sample: (name: string, params: Record<string, number>, n = 1000) =>
    api
      .post(`${BASE}/distributions/sample`, { name, params, n })
      .then((r) => r.data),
  fit: (data: number[], topN = 5) =>
    api
      .post(`${BASE}/distributions/fit`, { data, top_n: topN })
      .then((r) => r.data),
};

// Connectors
export const connectorsApi = {
  inspect: (csv_url: string, google_access_token?: string | null) =>
    api
      .post(`${BASE}/connectors/inspect`, {
        csv_url,
        google_access_token:
          google_access_token ?? getGoogleAccessToken() ?? '',
      })
      .then((r) => r.data),
  inspectHubble: (query: string) =>
    api
      .post(`${BASE}/connectors/inspect/hubble`, { query }, { timeout: 120000 })
      .then((r) => r.data) as Promise<{
      columns: string[];
      preview: Record<string, unknown>[];
      row_count: number;
    }>,
  listSheetTabs: (spreadsheetId: string) =>
    api
      .get(`${BASE}/connectors/sheets/${spreadsheetId}/tabs`)
      .then((r) => r.data) as Promise<{
      spreadsheet_id: string;
      tabs: { gid: number; title: string; index: number }[];
    }>,
  create: (body: {
    graph_id: string;
    node_id: string;
    connector_type: string;
    config: unknown;
  }) => api.post(`${BASE}/connectors`, body).then((r) => r.data),
  get: (id: string) => api.get(`${BASE}/connectors/${id}`).then((r) => r.data),
  preview: (id: string) => {
    const tok = getGoogleAccessToken();
    const headers: Record<string, string> = {};
    if (tok) headers['X-Google-OAuth-Access-Token'] = tok;
    return api
      .get(`${BASE}/connectors/${id}/preview`, { headers, timeout: 120000 })
      .then((r) => r.data);
  },
  fit: (id: string) => {
    const tok = getGoogleAccessToken();
    const headers: Record<string, string> = {};
    if (tok) headers['X-Google-OAuth-Access-Token'] = tok;
    return api
      .get(`${BASE}/connectors/${id}/fit`, { headers, timeout: 120000 })
      .then((r) => r.data);
  },
  refresh: (id: string) => {
    const tok = getGoogleAccessToken();
    const headers: Record<string, string> = {};
    if (tok) headers['X-Google-OAuth-Access-Token'] = tok;
    return api
      .post(`${BASE}/connectors/${id}/refresh`, undefined, {
        headers,
        timeout: 120000,
      })
      .then((r) => r.data);
  },
};

// AI Conversations (persisted chat history)
export interface MonteConversation {
  id: string;
  user_id: string;
  graph_id: string | null;
  model: string;
  messages: Array<{ role: string; content: string }>;
  created_at: string | null;
  updated_at: string | null;
}

export const aiConversationApi = {
  /** Fetch the latest conversation for the current user, creating one if none exists. */
  getOrCreate: (): Promise<MonteConversation> =>
    api.get(`${BASE}/ai/conversation`).then((r) => r.data),

  /** Persist the updated messages array for a conversation. */
  update: (
    conversationId: string,
    messages: Array<{ role: string; content: string }>,
  ): Promise<MonteConversation> =>
    api
      .put(`${BASE}/ai/conversation/${conversationId}`, { messages })
      .then((r) => r.data),

  /** Create a fresh conversation; old ones remain in DB. */
  newConversation: (): Promise<MonteConversation> =>
    api.post(`${BASE}/ai/conversation/new`).then((r) => r.data),
};

// AI
export const aiApi = {
  streamChat: (
    body: {
      graph_id?: string;
      message: string;
      conversation_history?: unknown[];
      last_run_id?: string;
      model?: string;
    },
    signal?: AbortSignal,
  ) => {
    // Use native fetch for SSE streaming (axios doesn't support streaming well).
    // Must use an absolute URL so the request goes to the FastAPI backend
    // rather than the webpack dev server.
    return fetch(`${getBackendBase()}${BASE}/ai/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(body),
      credentials: 'include',
      signal,
    });
  },
  interpret: (runId: string, question: string, graphId?: string) =>
    api
      .post(`${BASE}/ai/interpret/${runId}`, { question, graph_id: graphId })
      .then((r) => r.data),
};

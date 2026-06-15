import axios from 'axios';

/** Human-readable message for failed save/run/simulation API calls. */
export function formatApiError(err: unknown): string {
  if (axios.isAxiosError(err)) {
    const status = err.response?.status;
    const data = err.response?.data as { detail?: unknown } | undefined;
    let detail: string | undefined;
    if (data?.detail != null) {
      detail =
        typeof data.detail === 'string'
          ? data.detail
          : JSON.stringify(data.detail);
    }
    const parts = [
      status != null ? `HTTP ${status}` : null,
      detail || err.message || 'Request failed',
    ].filter(Boolean);
    return parts.join(' — ');
  }
  if (err instanceof Error) return err.message;
  return String(err);
}

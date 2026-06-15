/**
 * In-memory Google OAuth access token for Google Sheets API (spreadsheets.readonly).
 * Not persisted — OmniAgent can inject via postMessage or user uses Sign in with Google.
 */

type Listener = () => void;
const listeners = new Set<Listener>();

let token: string | null = null;

export function getGoogleAccessToken(): string | null {
  return token;
}

export function setGoogleAccessToken(accessToken: string | null) {
  const next = accessToken?.trim() || null;
  token = next;
  listeners.forEach((l) => l());
}

export function subscribeGoogleAccessToken(listener: Listener) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

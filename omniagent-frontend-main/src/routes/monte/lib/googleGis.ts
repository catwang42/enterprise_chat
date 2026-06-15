/** Load Google Identity Services and request a Sheets read-only access token. */

export function loadGsiScript(): Promise<void> {
  if (typeof window === 'undefined') return Promise.resolve();
  const w = window as unknown as {
    google?: { accounts?: { oauth2?: unknown } };
  };
  if (w.google?.accounts?.oauth2) return Promise.resolve();

  return new Promise((resolve, reject) => {
    const existing = document.querySelector('script[data-monte-gsi="1"]');
    if (existing) {
      existing.addEventListener('load', () => resolve(), { once: true });
      existing.addEventListener(
        'error',
        () => reject(new Error('GSI load failed')),
        { once: true },
      );
      return;
    }
    const s = document.createElement('script');
    s.src = 'https://accounts.google.com/gsi/client';
    s.async = true;
    s.dataset.monteGsi = '1';
    s.onload = () => resolve();
    s.onerror = () => reject(new Error('Failed to load Google Sign-In script'));
    document.head.appendChild(s);
  });
}

export async function requestGoogleSheetsAccessToken(
  clientId: string,
): Promise<string> {
  await loadGsiScript();
  const { google } = window as unknown as {
    google: {
      accounts: {
        oauth2: {
          initTokenClient: (c: unknown) => {
            requestAccessToken: (o?: object) => void;
          };
        };
      };
    };
  };

  return new Promise((resolve, reject) => {
    const client = google.accounts.oauth2.initTokenClient({
      client_id: clientId,
      scope: 'https://www.googleapis.com/auth/spreadsheets.readonly',
      callback: (resp: {
        access_token?: string;
        error?: string;
        error_description?: string;
      }) => {
        if (resp.access_token) {
          resolve(resp.access_token);
          return;
        }
        const msg =
          resp.error_description || resp.error || 'No access token from Google';
        reject(new Error(msg));
      },
    });
    client.requestAccessToken({ prompt: 'consent' });
  });
}

/**
 * Glean OAuth Utility Functions
 * Handles Glean MCP authentication via OAuth popup flow
 */

import { getBaseUrl } from '@helpers/utilsHelper';

/**
 * Start OAuth flow for an MCP server in a popup window
 * Resolves when OAuth completes successfully for the given server, rejects on error or cancellation.
 *
 * Success is detected via two mechanisms (whichever fires first):
 *  1. postMessage — the callback page sends { type: "<serverId>-oauth-success" } before closing.
 *     This is the fast path: resolves immediately without waiting for the popup to close.
 *  2. Polling — falls back to checking popup.closed every 500ms, then verifying /auth/<id>/status.
 *     Handles servers that don't send a postMessage signal.
 */
export const startMCPOAuthPopup = (serverId: string): Promise<void> => {
  return new Promise((resolve, reject) => {
    const baseUrl = getBaseUrl();
    const popupWidth = 600;
    const popupHeight = 700;
    const left = window.screenX + (window.outerWidth - popupWidth) / 2;
    const top = window.screenY + (window.outerHeight - popupHeight) / 2;

    // Open popup window
    const popup = window.open(
      `${baseUrl}/auth/${serverId}/login?popup=true`,
      'MCP OAuth',
      `width=${popupWidth},height=${popupHeight},left=${left},top=${top},toolbar=no,menubar=no,location=no`,
    );

    if (!popup) {
      reject(
        new Error(
          'Failed to open popup window. Please allow popups for this site.',
        ),
      );
      return;
    }

    let settled = false;

    const cleanup = () => {
      clearInterval(checkInterval);
      clearTimeout(timeout);
      window.removeEventListener('message', handlePostMessage);
    };

    const settleSuccess = () => {
      if (settled) return;
      settled = true;
      cleanup();
      resolve();
    };

    const settleError = (err: Error) => {
      if (settled) return;
      settled = true;
      cleanup();
      reject(err);
    };

    // Set a timeout to prevent hanging indefinitely (10 minutes max)
    const timeout = setTimeout(() => {
      if (!popup.closed) popup.close();
      settleError(
        new Error(
          'Authentication timeout. Please try again and complete the authentication within 10 minutes.',
        ),
      );
    }, 10 * 60 * 1000);

    // Primary: postMessage listener — convention: "<serverId>-oauth-success"
    // e.g. gitlab-mcp → "gitlab-mcp-oauth-success"
    const successMessageType = `${serverId}-oauth-success`;
    const handlePostMessage = (event: MessageEvent) => {
      if (event.data?.type === successMessageType) {
        settleSuccess();
      }
    };
    window.addEventListener('message', handlePostMessage);

    // Fallback: poll for popup closure every 500ms
    // Use try-catch to handle CORS errors when reading popup.closed
    const checkInterval = setInterval(async () => {
      if (settled) {
        clearInterval(checkInterval);
        return;
      }

      let isPopupClosed = false;
      try {
        isPopupClosed = popup.closed;
      } catch {
        // CORS error when checking popup.closed — assume closed
        isPopupClosed = true;
      }

      if (isPopupClosed) {
        clearInterval(checkInterval);
        clearTimeout(timeout);
        window.removeEventListener('message', handlePostMessage);

        if (settled) return;

        // Wait for backend to finish storing the token
        await new Promise((res) => setTimeout(res, 2000));

        if (settled) return;

        // Verify authentication was actually successful
        try {
          const status = await checkMCPConnection(serverId);
          if (status.connected) {
            settleSuccess();
          } else {
            const reason = status.reason || 'unknown';
            settleError(
              new Error(
                `OAuth was cancelled or failed. Reason: ${reason}. Please try again.`,
              ),
            );
          }
        } catch (error) {
          settleError(
            new Error(
              `Failed to verify authentication status: ${
                error instanceof Error ? error.message : 'Unknown error'
              }`,
            ),
          );
        }
      }
    }, 500);
  });
};

/**
 * Check if user is authenticated with a given MCP server
 * Returns connection status
 */
export const checkMCPConnection = async (
  serverId: string,
): Promise<{
  connected: boolean;
  reason?: string;
}> => {
  try {
    const baseUrl = getBaseUrl();
    const response = await fetch(`${baseUrl}/auth/${serverId}/status`, {
      method: 'GET',
      credentials: 'include',
    });

    if (!response.ok) {
      return { connected: false, reason: `HTTP ${response.status}: ${response.statusText}` };
    }

    const status = await response.json();
    return status;
  } catch (error) {
    console.error(`Error checking ${serverId} connection:`, error);
    return { connected: false, reason: error instanceof Error ? error.message : 'Network error' };
  }
};

/**
 * Logout from a given MCP server (clear tokens)
 */
export const logoutMCP = async (serverId: string): Promise<boolean> => {
  try {
    const baseUrl = getBaseUrl();
    const response = await fetch(`${baseUrl}/auth/${serverId}/logout`, {
      method: 'POST',
      credentials: 'include',
    });

    if (!response.ok) {
      throw new Error('Logout failed');
    }

    return true;
  } catch (error) {
    console.error(`Error logging out from ${serverId}:`, error);
    return false;
  }
};

/**
 * Backward-compatible wrapper for Glean
 */
export const logoutGlean = async (): Promise<boolean> => {
  return logoutMCP('glean');
};

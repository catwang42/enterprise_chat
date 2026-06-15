/**
 * Glean OAuth Utility Functions
 * Handles Glean MCP authentication via OAuth popup flow
 */

import { getBaseUrl } from '@helpers/utilsHelper';

/**
 * Start Glean OAuth flow in a popup window
 * Resolves when OAuth completes successfully, rejects on error or cancellation
 */
export const startGleanOAuthPopup = (): Promise<void> => {
  return new Promise((resolve, reject) => {
    const baseUrl = getBaseUrl();
    const popupWidth = 600;
    const popupHeight = 700;
    const left = window.screenX + (window.outerWidth - popupWidth) / 2;
    const top = window.screenY + (window.outerHeight - popupHeight) / 2;

    // Open popup window
    const popup = window.open(
      `${baseUrl}/auth/glean/login?popup=true`,
      'Glean OAuth',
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

    // Poll for popup closure (more reliable than postMessage)
    const checkInterval = setInterval(async () => {
      if (popup.closed) {
        clearInterval(checkInterval);

        // Wait for backend to finish storing the token
        await new Promise((res) => setTimeout(res, 1500));

        // Popup closed - check if authentication was successful
        try {
          const status = await checkGleanConnection();
          if (status.connected) {
            resolve();
          } else {
            reject(new Error('OAuth was cancelled or failed'));
          }
        } catch (error) {
          reject(new Error('Failed to verify authentication status'));
        }
      }
    }, 500); // Check every 500ms
  });
};

/**
 * Check if user is authenticated with Glean
 * Returns connection status
 */
export const checkGleanConnection = async (): Promise<{
  connected: boolean;
  reason?: string;
}> => {
  try {
    const baseUrl = getBaseUrl();
    const response = await fetch(`${baseUrl}/auth/glean/status`, {
      method: 'GET',
      credentials: 'include',
    });

    if (!response.ok) {
      return { connected: false, reason: 'error' };
    }

    const status = await response.json();
    return status;
  } catch (error) {
    console.error('Error checking Glean connection:', error);
    return { connected: false, reason: 'error' };
  }
};

/**
 * Logout from Glean (clear tokens)
 */
export const logoutGlean = async (): Promise<boolean> => {
  try {
    const baseUrl = getBaseUrl();
    const response = await fetch(`${baseUrl}/auth/glean/logout`, {
      method: 'POST',
      credentials: 'include',
    });

    if (!response.ok) {
      throw new Error('Logout failed');
    }

    return true;
  } catch (error) {
    console.error('Error logging out from Glean:', error);
    return false;
  }
};

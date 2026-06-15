import Cookies from 'js-cookie';
import { removeToken } from '@web-platform/oauth-client';
import { getBaseUrl } from '@helpers/utilsHelper';
import { clearDismissedBanners } from '@utils/bannerUtils';

export interface UserInfo {
  authenticated: boolean;
  username: string;
  email: string;
  name: string;
  exp?: number;
  iat?: number;
  iss: string;
  aud: string;
  is_admin?: boolean;
  is_superadmin?: boolean;
}

export interface AuthError {
  error: string;
  authenticated: false;
}

/**
 * Get the session ID from the auth-session cookie
 */
export function getSessionId(): string | null {
  return Cookies.get('auth-session') || null;
}

/**
 * Clear session ID from cookie
 */
export function clearSessionId(): void {
  Cookies.remove('auth-session');

  // Clear dismissed banners so they reappear on next login
  clearDismissedBanners();
}

/**
 * Check if user has an active session
 */
export function hasActiveSession(): boolean {
  return getSessionId() !== null;
}

/**
 * Fetch user information from the backend using session-based authentication
 */
export async function getUserInfo(): Promise<UserInfo | AuthError> {
  try {
    const baseUrl = getBaseUrl();
    if (!baseUrl) {
      console.error('Base URL is not configured');
      return { error: 'Backend URL not configured', authenticated: false };
    }

    const response = await fetch(`${baseUrl}/auth/user-info`, {
      method: 'GET',
      credentials: 'include', // Include cookies in the request
      // Add timeout and other resilience options
      signal: AbortSignal.timeout(10000), // 10 second timeout
    });

    if (!response.ok) {
      if (response.status === 401) {
        // Session expired or invalid, clear the cookie
        clearSessionId();
        return { error: 'Session expired', authenticated: false };
      }
      if (response.status === 503) {
        // Service unavailable (likely Redis issues) - don't clear session
        console.warn('Authentication service temporarily unavailable - keeping session');
        return { error: 'Authentication service temporarily unavailable', authenticated: false };
      }
      throw new Error(`HTTP ${response.status}`);
    }

    const userInfo = await response.json();
    return userInfo;
  } catch (error) {
    console.error('Error fetching user info:', error);

    // Check if it's a timeout or network error
    if (error instanceof Error) {
      if (error.name === 'TimeoutError' || error.name === 'AbortError') {
        console.warn('Authentication service timeout - keeping session');
        return { error: 'Authentication service timeout', authenticated: false };
      }
      if (error.message.includes('fetch')) {
        console.warn('Network error during authentication - keeping session');
        return { error: 'Network error during authentication', authenticated: false };
      }
    }

    // DON'T clear session on network errors - only on actual auth failures (401)
    // Network errors, timeouts, server unavailability should not log users out
    return { error: 'Failed to fetch user info', authenticated: false };
  }
}

/**
 * Check if the user is authenticated with a valid session
 */
export async function isAuthenticated(): Promise<boolean> {
  // Quick check: do we have a session ID?
  if (!hasActiveSession()) {
    return false;
  }

  // Verify session with backend
  const userInfo = await getUserInfo();
  return userInfo.authenticated;
}

/**
 * Get the username from the session via backend verification
 */
export async function getUsername(): Promise<string | null> {
  const userInfo = await getUserInfo();

  if (!userInfo.authenticated) {
    return null;
  }

  return (userInfo as UserInfo).username;
}

/**
 * Clear authentication state and redirect to login
 */
export async function logout(): Promise<void> {
  // Clear the session cookie first (so user appears logged out immediately)
  clearSessionId();

  // Clear dismissed banners so they reappear on next login
  clearDismissedBanners();

  // Call backend logout endpoint with retry and timeout
  const baseUrl = getBaseUrl();
  let backendLogoutSuccess = false;

  if (baseUrl) {
    try {
      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), 5000); // 5 second timeout

      const response = await fetch(`${baseUrl}/auth/oidc/logout`, {
        method: 'POST',
        credentials: 'include',
        signal: controller.signal,
      });

      clearTimeout(timeoutId);

      if (response.ok) {
        backendLogoutSuccess = true;
        removeToken();
        console.log('Backend logout completed successfully');
      } else {
        console.warn(`Backend logout returned ${response.status}: ${response.statusText}`);
      }

    } catch (error) {
      if (error instanceof Error && error.name === 'AbortError') {
        console.warn('Backend logout timed out after 5 seconds - continuing with frontend logout');
      } else {
        console.warn('Backend logout failed:', error);
      }
    }
  }

  // Brief delay to ensure backend cleanup completes before redirect
  if (backendLogoutSuccess) {
    // Give backend time to complete cleanup
    await new Promise(resolve => setTimeout(resolve, 500));
  }

  // Redirect to login
  window.location.href = '/login';
}

/**
 * Synchronous logout for compatibility (calls async version)
 * @deprecated Use async logout() instead for better error handling
 */
export function logoutSync(): void {
  logout().catch(error => {
    console.error('Error during logout:', error);
    // Still redirect even if logout fails
    window.location.href = '/login';
  });
}

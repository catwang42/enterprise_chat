/* eslint-disable no-await-in-loop, no-continue */
/**
 * Session utility functions for better session management and debugging
 */

import Cookies from 'js-cookie';

export interface SessionDebugInfo {
  hasCookie: boolean;
  cookieValue?: string;
  cookieLength?: number;
  timestamp: number;
  userAgent: string;
  url: string;
}

/**
 * Get detailed session debug information
 */
export function getSessionDebugInfo(): SessionDebugInfo {
  const cookieValue = Cookies.get('auth-session');

  return {
    hasCookie: !!cookieValue,
    cookieValue: cookieValue ? `${cookieValue.substring(0, 8)}...` : undefined,
    cookieLength: cookieValue?.length,
    timestamp: Date.now(),
    userAgent: typeof navigator !== 'undefined' ? navigator.userAgent : 'unknown',
    url: typeof window !== 'undefined' ? window.location.href : 'unknown',
  };
}

/**
 * Enhanced session validation with retry logic
 */
export async function validateSessionWithRetry(
  maxRetries: number = 2,
  retryDelay: number = 1000
): Promise<boolean> {
  const { getUserInfo } = await import('@utils/auth');

  for (let attempt = 1; attempt <= maxRetries; attempt += 1) {
    try {
      console.log(`[SessionUtils] Validation attempt ${attempt}/${maxRetries}`);

      const userInfo = await getUserInfo();

      if (userInfo.authenticated) {
        console.log('[SessionUtils] Session validation successful');
        return true;
      }

      // Check if it's a retryable error
      if (!userInfo.authenticated && 'error' in userInfo) {
        const {error} = userInfo;
        if (error?.includes('timeout') ||
            error?.includes('temporarily unavailable') ||
            error?.includes('Network error')) {

          if (attempt < maxRetries) {
            console.warn(`[SessionUtils] Retryable error on attempt ${attempt}: ${error}`);
            await new Promise(resolve => setTimeout(resolve, retryDelay));
            continue;
          }
        }

        console.warn('[SessionUtils] Session validation failed:', error);
      }
      return false;

    } catch (error) {
      console.error(`[SessionUtils] Validation attempt ${attempt} error:`, error);

      if (attempt < maxRetries &&
          error instanceof Error &&
          (error.name === 'AbortError' || error.name === 'TimeoutError')) {
        await new Promise(resolve => setTimeout(resolve, retryDelay));
        continue;
      }

      return false;
    }
  }

  return false;
}

/**
 * Check if we should attempt session recovery
 */
export function shouldAttemptSessionRecovery(error: string): boolean {
  const retryableErrors = [
    'timeout',
    'temporarily unavailable',
    'Network error',
    'Failed to fetch',
    'AbortError',
    'TimeoutError'
  ];

  return retryableErrors.some(retryableError =>
    error.toLowerCase().includes(retryableError.toLowerCase())
  );
}

/**
 * Log session state for debugging
 */
export function logSessionState(context: string): void {
  const debugInfo = getSessionDebugInfo();
  console.log(`[SessionState:${context}]`, debugInfo);

  // Also log to localStorage for debugging in production
  if (typeof localStorage !== 'undefined') {
    const logEntry = {
      context,
      timestamp: new Date().toISOString(),
      debugInfo
    };

    try {
      const logs = JSON.parse(localStorage.getItem('sessionDebugLogs') || '[]');
      logs.push(logEntry);

      // Keep only last 50 entries
      if (logs.length > 50) {
        logs.splice(0, logs.length - 50);
      }

      localStorage.setItem('sessionDebugLogs', JSON.stringify(logs));
    } catch (e) {
      console.warn('[SessionUtils] Failed to save debug logs:', e);
    }
  }
}

/**
 * Clear session debug logs
 */
export function clearSessionDebugLogs(): void {
  if (typeof localStorage !== 'undefined') {
    localStorage.removeItem('sessionDebugLogs');
  }
}

/**
 * Get session debug logs
 */
export function getSessionDebugLogs(): any[] {
  if (typeof localStorage !== 'undefined') {
    try {
      return JSON.parse(localStorage.getItem('sessionDebugLogs') || '[]');
    } catch (e) {
      console.warn('[SessionUtils] Failed to parse debug logs:', e);
      return [];
    }
  }
  return [];
}

import { useState, useEffect, useCallback } from 'react';

export interface NetworkStatus {
  isOnline: boolean;
  /** True if the connection was lost and has since been restored in this session */
  wasOffline: boolean;
  /** True if the error looks like a transient network / sleep-wake issue */
  isNetworkError: (error: unknown) => boolean;
}

const NETWORK_ERROR_PATTERNS = [
  'failed to fetch',
  'networkerror',
  'err_internet_disconnected',
  'err_network_changed',
  'err_name_not_resolved',
  'load failed',
  'network request failed',
];

export function isNetworkError(error: unknown): boolean {
  if (!error) return false;
  const msg =
    error instanceof Error
      ? error.message.toLowerCase()
      : String(error).toLowerCase();
  return NETWORK_ERROR_PATTERNS.some((pattern) => msg.includes(pattern));
}

/**
 * Tracks browser online/offline state and fires a callback when the
 * connection is restored — useful for auto-retrying stale fetches after
 * laptop wake-from-sleep or network change.
 */
export function useNetworkStatus(onReconnect?: () => void): NetworkStatus {
  const [isOnline, setIsOnline] = useState(() => navigator.onLine);
  const [wasOffline, setWasOffline] = useState(false);

  const handleOnline = useCallback(() => {
    setIsOnline(true);
    setWasOffline(true);
    onReconnect?.();
    // Reset the "was offline" flag after a short delay so the banner fades
    setTimeout(() => setWasOffline(false), 4000);
  }, [onReconnect]);

  const handleOffline = useCallback(() => {
    setIsOnline(false);
  }, []);

  useEffect(() => {
    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);
    return () => {
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
    };
  }, [handleOnline, handleOffline]);

  return {
    isOnline,
    wasOffline,
    isNetworkError,
  };
}

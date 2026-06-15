/**
 * Hook to manage Glean OAuth connection state
 */

import { useState, useEffect, useCallback } from 'react';
import {
  checkGleanConnection,
  startGleanOAuthPopup,
  logoutGlean,
} from '../utils/gleanOAuth';

interface GleanConnectionState {
  connected: boolean;
  loading: boolean;
  error?: string;
}

export function useGleanConnection() {
  const [state, setState] = useState<GleanConnectionState>({
    connected: false,
    loading: true,
  });

  // Check connection status
  const checkStatus = useCallback(async () => {
    setState((prev) => ({ ...prev, loading: true, error: undefined }));

    try {
      const status = await checkGleanConnection();
      setState({
        connected: status.connected,
        loading: false,
        error: status.reason && !status.connected ? status.reason : undefined,
      });
    } catch (error) {
      console.error('Error checking Glean connection:', error);
      setState({
        connected: false,
        loading: false,
        error: 'Failed to check connection status',
      });
    }
  }, []);

  // Connect to Glean
  const connect = useCallback(async (): Promise<boolean> => {
    setState((prev) => ({ ...prev, loading: true, error: undefined }));

    try {
      await startGleanOAuthPopup();
      await checkStatus(); // Refresh status after connection
      return true;
    } catch (error) {
      console.error('Glean connection failed:', error);
      setState((prev) => ({
        ...prev,
        loading: false,
        error: error instanceof Error ? error.message : 'Connection failed',
      }));
      return false;
    }
  }, [checkStatus]);

  // Disconnect from Glean
  const disconnect = useCallback(async (): Promise<boolean> => {
    setState((prev) => ({ ...prev, loading: true, error: undefined }));

    try {
      const success = await logoutGlean();
      if (success) {
        setState({
          connected: false,
          loading: false,
        });
      } else {
        setState((prev) => ({
          ...prev,
          loading: false,
          error: 'Failed to disconnect',
        }));
      }
      return success;
    } catch (error) {
      console.error('Glean disconnection failed:', error);
      setState((prev) => ({
        ...prev,
        loading: false,
        error: 'Failed to disconnect',
      }));
      return false;
    }
  }, []);

  // Check status on mount
  useEffect(() => {
    checkStatus();
  }, [checkStatus]);

  return {
    ...state,
    checkStatus,
    connect,
    disconnect,
  };
}

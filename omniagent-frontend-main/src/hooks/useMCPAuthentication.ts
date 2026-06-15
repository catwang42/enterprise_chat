import { useCallback, useMemo, useRef, useState } from 'react';
import {
  startMCPOAuthPopup,
  checkMCPConnection,
  logoutMCP,
} from '@src/utils/mcpOAuth';

interface MCPConnectionState {
  connected: boolean;
  loading: boolean;
  error?: string;
}

export function useMCPAuthentication() {
  const [connections, setConnections] = useState<Record<string, MCPConnectionState>>(
    {},
  );
  const [connectingServers, setConnectingServers] = useState<Record<string, boolean>>(
    {},
  );
  const pendingChecksRef = useRef<Record<string, Promise<void>>>({});

  const getStatus = useCallback(
    (serverId: string): MCPConnectionState => {
      return (
        connections[serverId] || {
          connected: false,
          loading: false,
        }
      );
    },
    [connections],
  );

  const isConnecting = useCallback(
    (serverId: string): boolean => {
      return !!connectingServers[serverId];
    },
    [connectingServers],
  );

  const checkStatus = useCallback(async (serverId: string): Promise<boolean> => {
    if (!serverId) return false;

    if (!pendingChecksRef.current[serverId]) {
      setConnections((prev) => ({
        ...prev,
        [serverId]: { ...(prev[serverId] || { connected: false }), loading: true, error: undefined },
      }));

      pendingChecksRef.current[serverId] = (async () => {
        try {
          const status = await checkMCPConnection(serverId);
          setConnections((prev) => ({
            ...prev,
            [serverId]: { connected: status.connected, loading: false, error: status.reason },
          }));
        } catch (error) {
          setConnections((prev) => ({
            ...prev,
            [serverId]: {
              connected: false,
              loading: false,
              error: 'Failed to check connection status',
            },
          }));
        } finally {
          delete pendingChecksRef.current[serverId];
        }
      })();
    }

    try {
      await pendingChecksRef.current[serverId];
      return getStatus(serverId).connected;
    } catch {
      return false;
    }
  }, [getStatus]);

  const checkAllStatus = useCallback(async (serverIds: string[]): Promise<void> => {
    const uniqueIds = Array.from(new Set(serverIds.filter(Boolean)));
    await Promise.all(uniqueIds.map((id) => checkStatus(id)));
  }, [checkStatus]);

  const connect = useCallback(async (serverId: string): Promise<boolean> => {
    if (!serverId) return false;
    setConnectingServers((prev) => ({ ...prev, [serverId]: true }));
    setConnections((prev) => ({
      ...prev,
      [serverId]: { ...(prev[serverId] || { connected: false }), loading: true, error: undefined },
    }));
    try {
      await startMCPOAuthPopup(serverId);
      // If popup OAuth succeeds, trust it - don't check again
      // Double-checking can cause false negatives due to backend timing issues
      setConnections((prev) => ({
        ...prev,
        [serverId]: { connected: true, loading: false, error: undefined },
      }));

      return true;
    } catch (error) {
      setConnections((prev) => ({
        ...prev,
        [serverId]: {
          ...(prev[serverId] || { connected: false }),
          loading: false,
          error: error instanceof Error ? error.message : 'Connection failed',
        },
      }));
      return false;
    } finally {
      setConnectingServers((prev) => {
        const next = { ...prev };
        delete next[serverId];
        return next;
      });
    }
  }, []);

  const disconnect = useCallback(async (serverId: string): Promise<boolean> => {
    if (!serverId) return false;
    setConnections((prev) => ({
      ...prev,
      [serverId]: { ...(prev[serverId] || { connected: false }), loading: true, error: undefined },
    }));
    try {
      const success = await logoutMCP(serverId);
      if (success) {
        setConnections((prev) => ({
          ...prev,
          [serverId]: { connected: false, loading: false },
        }));
      } else {
        setConnections((prev) => ({
          ...prev,
          [serverId]: {
            ...(prev[serverId] || { connected: false }),
            loading: false,
            error: 'Failed to disconnect',
          },
        }));
      }
      return success;
    } catch {
      setConnections((prev) => ({
        ...prev,
        [serverId]: {
          ...(prev[serverId] || { connected: false }),
          loading: false,
          error: 'Failed to disconnect',
        },
      }));
      return false;
    }
  }, []);

  const connectionMap = useMemo(() => connections, [connections]);

  return {
    connections: connectionMap,
    getStatus,
    isConnecting,
    checkStatus,
    checkAllStatus,
    connect,
    disconnect,
  };
}

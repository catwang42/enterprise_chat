import { useState, useRef, useCallback, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  cloneSharedConversation,
  getCloneErrorMessage,
} from '@helpers/sharedConversationHelper';
import { getRouteForAppName } from '@helpers/routeHelper';
import { useAllAgentTypes } from '@hooks/useAgentType';

interface UseCloneConversationResult {
  isCloning: boolean;
  error: string | null;
  cloneConversation: (
    shareToken: string,
    appName: string | null,
    conversationTitle?: string | null,
  ) => Promise<void>;
  clearError: () => void;
}

export function useCloneConversation(): UseCloneConversationResult {
  const navigate = useNavigate();
  const { data: agentTypes } = useAllAgentTypes();
  const [isCloning, setIsCloning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const isMountedRef = useRef(true);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      isMountedRef.current = false;
    };
  }, []);

  const cloneConversation = useCallback(
    async (
      shareToken: string,
      appName: string | null,
      conversationTitle?: string | null,
    ) => {
      setIsCloning(true);
      setError(null);

      try {
        const result = await cloneSharedConversation(
          shareToken,
          conversationTitle,
        );

        if (!isMountedRef.current) {
          console.log(
            '[useCloneConversation] Component unmounted, skipping navigation',
          );
          return;
        }

        console.log(
          `[useCloneConversation] Successfully cloned: ${result.message_count} messages`,
        );
        console.log('[useCloneConversation] Result:', JSON.stringify(result, null, 2));
        console.log('[useCloneConversation] App Name:', appName);

        const route = getRouteForAppName(
          result.app_name || appName || 'insights-lab',
          agentTypes,
        );
        console.log('[useCloneConversation] Route:', route);

        navigate(`${route}?load_session=${result.new_session_id}`);
      } catch (err) {
        if (!isMountedRef.current) {
          return;
        }

        const errorMessage =
          err instanceof Error ? err.message : 'Unknown error';
        setError(getCloneErrorMessage(errorMessage));
        setIsCloning(false);
      }
    },
    [navigate, agentTypes],
  );

  const clearError = useCallback(() => {
    setError(null);
  }, []);

  return {
    isCloning,
    error,
    cloneConversation,
    clearError,
  };
}

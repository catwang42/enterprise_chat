/**
 * useBrickConfig - Hook for fetching a brick's current configuration.
 *
 * Fetches model, temperature, system prompt, and extended thinking config
 * for a given brick, with caching via TanStack Query.
 */

import { useQuery } from '@tanstack/react-query';
import { brickUIService } from '@src/services/brickUIService';
import { BrickConfig } from '@src/types/brickUI';

export interface UseBrickConfigState {
  config: BrickConfig | null;
  isLoading: boolean;
  error: string | null;
  refetch: () => void;
}

/**
 * Hook for fetching a brick's configuration.
 *
 * @param brickName - Name of the brick/agent (e.g., 'jarvis'). Pass empty string to skip.
 * @returns State object with config, isLoading, error, refetch
 *
 * @example
 * ```tsx
 * const { config, isLoading } = useBrickConfig(selectedBrick);
 *
 * if (config) {
 *   console.log('Model:', config.model.model);
 *   console.log('Temperature:', config.temperature.temperature);
 * }
 * ```
 */
export function useBrickConfig(brickName: string): UseBrickConfigState {
  const { data, isLoading, error, refetch } = useQuery<BrickConfig, Error>({
    queryKey: ['brick-config', brickName],
    queryFn: () => brickUIService.fetchBrickConfig(brickName),
    enabled: !!brickName,
    staleTime: 2 * 60 * 1000,  // 2 minutes
    gcTime: 5 * 60 * 1000,
    retry: 1,
  });

  return {
    config: data || null,
    isLoading,
    error: error?.message || null,
    refetch: () => { refetch(); },
  };
}

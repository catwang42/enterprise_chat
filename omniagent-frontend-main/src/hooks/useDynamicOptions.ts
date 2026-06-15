/**
 * useDynamicOptions - Hook for fetching dynamic dropdown options.
 *
 * Fetches options for form fields from the backend, with caching
 * and refetch support via TanStack Query.
 */

import { useQuery } from '@tanstack/react-query';
import { brickUIService } from '@src/services/brickUIService';
import { OptionItem, UseDynamicOptionsState } from '@src/types/brickUI';

/**
 * Hook for fetching dynamic dropdown options for a brick's form field.
 *
 * @param brickName - Name of the brick (e.g., 'evals_agent')
 * @param field - Field name to get options for (e.g., 'target_brick')
 * @param enabled - Whether to fetch (default: true)
 * @returns State object with options, isLoading, error, refetch
 *
 * @example
 * ```tsx
 * const { options, isLoading, error } = useDynamicOptions('evals_agent', 'target_brick');
 *
 * return (
 *   <select disabled={isLoading}>
 *     {options.map(opt => (
 *       <option key={opt.value} value={opt.value}>{opt.label}</option>
 *     ))}
 *   </select>
 * );
 * ```
 */
export function useDynamicOptions(
  brickName: string,
  field: string,
  enabled: boolean = true,
): UseDynamicOptionsState {
  const queryKey = ['brick-options', brickName, field];

  const { data, isLoading, error, refetch } = useQuery<OptionItem[], Error>({
    queryKey,
    queryFn: () => brickUIService.fetchOptions(brickName, field),
    enabled: enabled && !!brickName && !!field,
    staleTime: 5 * 60 * 1000, // 5 minutes
    gcTime: 10 * 60 * 1000, // 10 minutes (formerly cacheTime)
    retry: 2,
  });

  return {
    options: data || [],
    isLoading,
    error: error?.message || null,
    refetch: () => {
      refetch();
    },
  };
}

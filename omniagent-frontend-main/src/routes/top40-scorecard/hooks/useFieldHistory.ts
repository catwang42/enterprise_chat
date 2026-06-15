import { useQuery } from '@tanstack/react-query';
import { top40Service, HistoryEntry } from '@services/top40Service';

/**
 * Hook to fetch initiative field history (e.g., Impact Health Flag, Impact Summary).
 * Admin only - requires OAuth role. Returns 403 if user lacks permissions.
 * Defaults to 10 most recent changes.
 * Set limit to a high value (e.g., 1000) to fetch full history.
 */
export function useInitiativeHistory(
  initiativeId: number,
  fieldName?: string,
  limit = 10,
  enabled = true
) {
  return useQuery<{ data: HistoryEntry[]; total: number }>({
    queryKey: ['initiative-history', initiativeId, fieldName, limit],
    queryFn: () => top40Service.fetchInitiativeHistory(initiativeId, fieldName, limit),
    enabled,
    staleTime: 10 * 1000, // Consider data fresh for 10 seconds
    retry: false, // Don't retry on 403 permission errors
  });
}

/**
 * Hook to fetch metric field history (e.g., Baseline, Target, Name, Midas URL).
 * Admin only - requires OAuth role. Returns 403 if user lacks permissions.
 * Defaults to 10 most recent changes.
 */
export function useMetricHistory(
  initiativeId: number,
  metricId: number,
  fieldName?: string,
  limit = 10,
  enabled = true
) {
  return useQuery<{ data: HistoryEntry[]; total: number }>({
    queryKey: ['metric-history', initiativeId, metricId, fieldName, limit],
    queryFn: () => top40Service.fetchMetricHistory(initiativeId, metricId, fieldName, limit),
    enabled,
    staleTime: 10 * 1000,
    retry: false, // Don't retry on 403 permission errors
  });
}

/**
 * Hook to fetch actual value history.
 * Admin only - requires OAuth role. Returns 403 if user lacks permissions.
 * Defaults to 10 most recent changes.
 */
export function useActualHistory(
  initiativeId: number,
  metricId: number,
  period?: string,
  limit = 10,
  enabled = true
) {
  return useQuery<{ data: HistoryEntry[]; total: number }>({
    queryKey: ['actual-history', initiativeId, metricId, period, limit],
    queryFn: () => top40Service.fetchActualHistory(initiativeId, metricId, period, limit),
    enabled,
    staleTime: 10 * 1000,
    retry: false, // Don't retry on 403 permission errors
  });
}

/**
 * Hook to check if history exists for a field (only fetches count).
 * Used to determine whether to show the history button.
 * Fetches with limit=1 for efficiency.
 */
export function useHasHistory(
  fieldType: 'initiative' | 'metric' | 'actual',
  initiativeId: number,
  metricId?: number,
  fieldName?: string,
  period?: string,
  enabled = true
) {
  return useQuery<boolean>({
    queryKey: ['has-history', fieldType, initiativeId, metricId, fieldName, period],
    queryFn: async () => {
      try {
        let result;
        if (fieldType === 'initiative') {
          result = await top40Service.fetchInitiativeHistory(initiativeId, fieldName, 1);
        } else if (fieldType === 'metric') {
          result = await top40Service.fetchMetricHistory(initiativeId, metricId!, fieldName, 1);
        } else {
          result = await top40Service.fetchActualHistory(initiativeId, metricId!, period, 1);
        }
        return (result?.total ?? 0) > 0;
      } catch (error) {
        // Log error but don't show button if fetch fails
        console.warn('Failed to check history:', error);
        return false;
      }
    },
    enabled,
    staleTime: 60 * 1000, // Consider data fresh for 60 seconds to reduce API calls
    retry: 1, // Retry once on network error
    gcTime: 5 * 60 * 1000, // Keep cached data for 5 minutes
  });
}

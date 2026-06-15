import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { top40Service, MonthlyRefreshStatus, EmergencyRefreshResult } from '@services/top40Service';

/**
 * Hook to check monthly refresh status.
 * Polls every 60 seconds when enabled (typically when Admin Panel is open).
 * Returns whether manual intervention is needed for monthly data clearing.
 */
export function useMonthlyRefreshStatus(enabled = true) {
  return useQuery<MonthlyRefreshStatus>({
    queryKey: ['monthlyRefreshStatus'],
    queryFn: () => top40Service.fetchMonthlyRefreshStatus(),
    refetchInterval: 60 * 1000, // Poll every 60 seconds
    staleTime: 30 * 1000, // Consider data fresh for 30 seconds
    enabled, // Can be disabled when Admin Panel is closed
    retry: 1, // Only retry once on failure
  });
}

/**
 * Hook to trigger emergency monthly refresh.
 * Provides mutation for manual snapshot + data clearing when automated process fails.
 */
export function useEmergencyMonthlyRefresh() {
  const queryClient = useQueryClient();

  return useMutation<
    EmergencyRefreshResult,
    Error,
    { takeSnapshotFirst?: boolean; forceWithoutSnapshot?: boolean }
  >({
    mutationFn: (options) => top40Service.emergencyMonthlyRefresh(options),
    onSuccess: () => {
      // Invalidate status query to hide alert banner
      queryClient.invalidateQueries({ queryKey: ['monthlyRefreshStatus'] });
      // Invalidate snapshots list to show new snapshot
      queryClient.invalidateQueries({ queryKey: ['top40-snapshots'] });
      // Invalidate initiatives to reflect cleared health flags/summaries
      queryClient.invalidateQueries({ queryKey: ['top40-initiatives'] });
    },
  });
}

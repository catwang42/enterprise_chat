import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Metric } from '@src/routes/top40-scorecard/components/MetricsTable';
import { top40Service } from '@services/top40Service';
import { mockMetrics } from '@src/routes/top40-scorecard/mockData';
import { useState, useMemo } from 'react';

interface UseTop40DataReturn {
  initiatives: Metric[];
  isLoading: boolean;
  error: Error | null;
  updateInitiative: (params: { id: number; updates: { impactHealthFlag?: string; impactSummary?: string } }) => void;
  isUpdating: boolean;
  refetch: () => void;
  midasStatus: 'idle' | 'loading' | 'success' | 'error';
  midasError: string | null;
  lastUpdated: Date | null;
  triggerManualRefresh: () => Promise<void>;
  isRefreshing: boolean;
}

/**
 * React Query hook for Top40 data management
 *
 * Strategy:
 * 1. Start with mock data → UI renders IMMEDIATELY
 * 2. Fetch database in background → Replace mock when ready (database has cached Midas values)
 * 3. Midas data is refreshed by backend on schedule (11 AM, 6 PM, 11 PM SGT)
 * 4. Manual refresh available for admins via button
 */
export const useTop40Data = (): UseTop40DataReturn => {
  const queryClient = useQueryClient();
  const [midasStatus, setMidasStatus] = useState<'idle' | 'loading' | 'success' | 'error'>('idle');
  const [midasError, setMidasError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const [isRefreshing, setIsRefreshing] = useState(false);

  // Fetch initiatives from database (includes cached Midas values from scheduled refresh)
  const {
    data: initiatives = mockMetrics,
    isLoading,
    error,
    refetch,
  } = useQuery<Metric[], Error>({
    queryKey: ['top40-initiatives'],
    queryFn: async () => {
      const data = await top40Service.fetchInitiatives();
      return data;
    },
    initialData: mockMetrics, // Start with mock data for immediate render
    staleTime: 0, // Consider data always stale so queries refetch
    refetchOnMount: 'always', // CRITICAL: Force fetch on every page load
    retry: 3,
    retryDelay: (attemptIndex) => Math.min(1000 * 2 ** attemptIndex, 30000),
  });

  // Compute max(updated_at) across all success metrics and their monthlyActuals entries.
  // The backend only populates updated_at inside monthlyActuals[].updatedAt,
  // not at the metric level, so we must scan both.
  const dataLastUpdated = useMemo(() => {
    if (!initiatives || initiatives.length === 0) return null;

    let maxDate: Date | null = null;
    const tryUpdate = (ts: string | null | undefined) => {
      if (!ts) return;
      const date = new Date(ts);
      if (!Number.isNaN(date.getTime()) && (!maxDate || date > maxDate)) {
        maxDate = date;
      }
    };

    initiatives.forEach(initiative => {
      (initiative.successMetrics || []).forEach(metric => {
        tryUpdate(metric.updated_at || metric.updatedAt);
        (metric.monthlyActuals || []).forEach(ma => tryUpdate(ma.updatedAt));
      });
    });
    return maxDate;
  }, [initiatives]);

  // Use manual refresh timestamp if available, otherwise use data's max(updated_at)
  const effectiveLastUpdated = lastUpdated || dataLastUpdated;

  // Mutation for updating initiatives
  const mutation = useMutation({
    mutationFn: ({ id, updates }: { id: number; updates: { impactHealthFlag?: string; impactSummary?: string } }) =>
      top40Service.updateInitiative(id, updates),
    onMutate: async ({ id, updates }) => {
      await queryClient.cancelQueries({ queryKey: ['top40-initiatives'] });
      const previousInitiatives = queryClient.getQueryData<Metric[]>(['top40-initiatives']);

      if (previousInitiatives) {
        queryClient.setQueryData<Metric[]>(['top40-initiatives'], (old) =>
          old?.map((initiative) => {
            if (initiative.id === id) {
              const updatedInitiative = { ...initiative };
              if (updates.impactHealthFlag) {
                updatedInitiative.impactHealthFlag = updates.impactHealthFlag as any;
              }
              if (updates.impactSummary) {
                updatedInitiative.impactSummary = updates.impactSummary;
              }
              return updatedInitiative;
            }
            return initiative;
          }) || []
        );
      }

      return { previousInitiatives };
    },
    onError: (err, _variables, context) => {
      if (context?.previousInitiatives) {
        queryClient.setQueryData(['top40-initiatives'], context.previousInitiatives);
      }
      console.error('Failed to update initiative:', err);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['top40-initiatives'] });
    },
  });

  // Manual refresh trigger
  const triggerManualRefresh = async () => {
    setIsRefreshing(true);
    try {
      await top40Service.triggerMidasRefresh();
      // Refetch initiatives to get updated data
      await refetch();
      setMidasStatus('success');
      setLastUpdated(new Date());
      setMidasError(null);
    } catch (error) {
      console.error('[useTop40Data] Manual refresh failed:', error);

      // Provide specific error message based on error type
      let errorMessage = 'Failed to refresh metrics';
      if (error instanceof Error) {
        if (error.message.includes('Failed to fetch') || error.name === 'TypeError') {
          errorMessage = 'Unable to connect to Midas refresh service. Please check your network connection and VPN status. If the issue persists, contact the platform team.';
        } else if (error.message.includes('permission')) {
          errorMessage = error.message;
        } else if (error.message.includes('Rate limit')) {
          errorMessage = error.message;
        } else {
          errorMessage = error.message;
        }
      }

      setMidasError(errorMessage);
      setMidasStatus('error');
    } finally {
      setIsRefreshing(false);
    }
  };

  return {
    initiatives,
    isLoading,
    error,
    updateInitiative: mutation.mutate,
    isUpdating: mutation.isPending,
    refetch,
    midasStatus,
    midasError,
    lastUpdated: effectiveLastUpdated,
    triggerManualRefresh,
    isRefreshing,
  };
};

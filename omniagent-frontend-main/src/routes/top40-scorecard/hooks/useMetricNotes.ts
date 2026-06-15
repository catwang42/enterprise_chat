import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { top40Service, MetricNote } from '@services/top40Service';

/**
 * Hook to fetch all notes for a specific metric.
 * Available to all authenticated users (read-only for non-admins).
 */
export function useMetricNotes(
  initiativeId: number,
  metricId: number,
  enabled = true
) {
  return useQuery<MetricNote[]>({
    queryKey: ['metric-notes', initiativeId, metricId],
    queryFn: () => top40Service.fetchMetricNotes(initiativeId, metricId),
    enabled,
    staleTime: 30 * 1000, // Consider data fresh for 30 seconds
  });
}

/**
 * Hook to save (create or update) a note for a specific metric field.
 * Admin only - requires OAuth role or OmniAgent super admin.
 */
export function useSaveMetricNote(initiativeId: number, metricId: number) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (params: { fieldName: string; noteText: string }) =>
      top40Service.saveMetricNote(initiativeId, metricId, params.fieldName, params.noteText),
    onSuccess: (savedNote) => {
      // Update cache directly with the saved note
      queryClient.setQueryData<MetricNote[]>(
        ['metric-notes', initiativeId, metricId],
        (oldNotes = []) => {
          // Remove existing note for this field if it exists, then add the new one
          const filtered = oldNotes.filter((n) => n.fieldName !== savedNote.fieldName);
          return [...filtered, savedNote];
        }
      );
    },
  });
}

/**
 * Hook to delete a note for a specific metric field.
 * Admin only - requires OAuth role or OmniAgent super admin.
 */
export function useDeleteMetricNote(initiativeId: number, metricId: number) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (fieldName: string) =>
      top40Service.deleteMetricNote(initiativeId, metricId, fieldName),
    onSuccess: (_, deletedFieldName) => {
      // Update cache by removing the deleted note
      queryClient.setQueryData<MetricNote[]>(
        ['metric-notes', initiativeId, metricId],
        (oldNotes = []) => {
          return oldNotes.filter((n) => n.fieldName !== deletedFieldName);
        }
      );
    },
  });
}

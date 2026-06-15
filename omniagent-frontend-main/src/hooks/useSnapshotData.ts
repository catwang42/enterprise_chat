import { useQuery } from '@tanstack/react-query';
import { top40Service, SnapshotSummary, transformInitiative } from '@services/top40Service';
import { Metric } from '@src/routes/top40-scorecard/components/MetricsTable';

export interface UseSnapshotDataReturn {
  initiatives: Metric[] | null;
  isLoading: boolean;
  error: Error | null;
  snapshotDate: string | null;
  snapshots: SnapshotSummary[];
  activeSnapshot: SnapshotSummary | null;
}

/**
 * Fetches snapshots for a given (past) reporting cycle.
 *
 * - When `snapshotId` is provided, loads that specific snapshot.
 * - When `snapshotId` is null, loads the most recent snapshot for the cycle.
 * - Returns the full list of available snapshots so the caller can render a picker.
 */
export const useSnapshotData = (cycleId: number | null, snapshotId: number | null = null): UseSnapshotDataReturn => {
  // Step 1: fetch the snapshot list for this cycle
  const { data: snapshots = [], isLoading: isLoadingList } = useQuery({
    queryKey: ['top40-snapshots', cycleId],
    queryFn: () => top40Service.fetchSnapshots(cycleId!),
    enabled: cycleId != null,
    staleTime: 5 * 60 * 1000,
    retry: 1,
  });

  // Resolve which snapshot to load: explicit ID first, else latest
  const activeSnapshot = snapshotId != null
    ? (snapshots.find(s => s.id === snapshotId) ?? null)
    : (snapshots[0] ?? null); // backend should return sorted desc by date

  // Step 2: fetch the full snapshot payload when we have an id
  const { data: snapshotPayload, isLoading: isLoadingPayload, error } = useQuery({
    queryKey: ['top40-snapshot-data', activeSnapshot?.id],
    queryFn: () => top40Service.fetchSnapshotById(activeSnapshot!.id),
    enabled: activeSnapshot != null,
    staleTime: 10 * 60 * 1000, // historical data doesn't change
    retry: 1,
  });

  const isLoading = isLoadingList || isLoadingPayload;

  // Deserialize snapshot JSONB — use the same transform as the live endpoint
  // so monthlyActuals, timestamps, health flags etc. are all normalised.
  const rawInitiatives: any[] = snapshotPayload?.data
    ? (snapshotPayload.data.initiatives || snapshotPayload.data || [])
    : [];

  const initiatives: Metric[] | null = snapshotPayload
    ? rawInitiatives.map((raw: any) => {
        const m = transformInitiative(raw);
        // Mark all metrics as non-live — snapshots are frozen in time
        return {
          ...m,
          successMetrics: m.successMetrics.map(sm => ({ ...sm, isLive: false })),
        };
      })
    : null;

  return {
    initiatives,
    isLoading,
    error: error as Error | null,
    snapshotDate: activeSnapshot?.snapshotDate ?? null,
    snapshots,
    activeSnapshot,
  };
};

import {
  useQuery,
  useQueryClient,
  QueryClient,
  keepPreviousData,
} from '@tanstack/react-query';
import { getBaseUrl } from '@helpers/utilsHelper';
import { isNetworkError } from './useNetworkStatus';

/**
 * Tile permissions response from backend API
 */
interface TilePermissions {
  viewable_agent_names: string[];
  admin_agent_names: string[]; // NEW: Agents the user has admin permissions for
  editable_agent_names?: string[];
  username: string;
  is_admin: boolean;
  groups: string[];
  tile_mappings?: Record<string, string>; // Tile ID -> Agent name mapping
  always_visible_tiles?: string[]; // Tiles that don't require permission checks
}

/**
 * Return type for useTilePermissions hook
 */
interface UseTilePermissionsResult {
  permissions: TilePermissions | null;
  loading: boolean;
  error: string | null;
  /** True when there is cached data available even if a re-fetch is failing */
  hasCachedData: boolean;
  canViewTile: (agentName: string) => boolean;
  canAccessTile: (agentGroups: string[]) => boolean;
  canEditTile: (agentName: string) => boolean;
  isAdmin: boolean;
  getAgentNameForTile: (tileId: number) => string | null;
  isAlwaysVisibleTile: (tileId: number) => boolean;
  refetch: () => Promise<void>;
}

/**
 * Query key for tile permissions
 */
const TILE_PERMISSIONS_QUERY_KEY = ['tilePermissions'];

const PERMISSIONS_STORAGE_KEY = 'tile_permissions_cache';

function getCachedPermissions(): TilePermissions | undefined {
  try {
    const raw = localStorage.getItem(PERMISSIONS_STORAGE_KEY);
    if (!raw) return undefined;
    return JSON.parse(raw) as TilePermissions;
  } catch {
    return undefined;
  }
}

function setCachedPermissions(data: TilePermissions): void {
  try {
    localStorage.setItem(PERMISSIONS_STORAGE_KEY, JSON.stringify(data));
  } catch {
    // Storage full or unavailable — non-critical
  }
}

/**
 * Fetch tile permissions from the backend API
 */
const fetchTilePermissions = async (): Promise<TilePermissions> => {
  const response = await fetch(`${getBaseUrl()}/api/tiles/visibility`, {
    credentials: 'include',
    signal: AbortSignal.timeout(10000), // 10 second timeout
  });

  if (!response.ok) {
    throw new Error(`Failed to fetch permissions: ${response.statusText}`);
  }

  const data: TilePermissions = await response.json();
  setCachedPermissions(data);
  return data;
};

/**
 * Prefetch tile permissions into the query cache
 * Use this to preload permissions before user navigates to dashboard
 *
 * @param queryClient - TanStack Query client instance
 * @returns Promise that resolves when prefetch completes
 */
export const prefetchTilePermissions = (queryClient: QueryClient) => {
  return queryClient.prefetchQuery({
    queryKey: TILE_PERMISSIONS_QUERY_KEY,
    queryFn: fetchTilePermissions,
    staleTime: 5 * 60 * 1000, // 5 minutes
  });
};

/**
 * Custom React hook to fetch and manage tile permissions
 *
 * This hook fetches tile visibility permissions from the backend API
 * and provides helper functions to check user access to specific tiles.
 * Uses TanStack Query for automatic caching and background refresh.
 *
 * @returns {UseTilePermissionsResult} Permissions state and helper functions
 *
 * @example
 * ```tsx
 * const { permissions, loading, error, canViewTile, isAdmin } = useTilePermissions();
 *
 * if (loading) return <Spinner />;
 * if (error) return <Error message={error} />;
 *
 * const hasAccess = canViewTile('insights_generation');
 * ```
 */
export function useTilePermissions(): UseTilePermissionsResult {
  const {
    data: permissions,
    isLoading,
    error,
    refetch,
  } = useQuery({
    queryKey: TILE_PERMISSIONS_QUERY_KEY,
    queryFn: fetchTilePermissions,
    initialData: getCachedPermissions,
    initialDataUpdatedAt: 0, // treat cached data as stale so a background refetch fires immediately
    staleTime: 5 * 60 * 1000, // 5 minutes - data stays fresh
    gcTime: 30 * 60 * 1000, // 30 minutes - keep in cache through sleep/wake cycles
    placeholderData: keepPreviousData, // show stale data while revalidating
    retry: (failureCount, err) => {
      // Don't retry if it's a server-side auth/permission error
      if (err instanceof Error && /4\d\d/.test(err.message)) return false;
      // Retry up to 3 times for network errors (sleep-wake, VPN toggle, etc.)
      return failureCount < 3;
    },
    retryDelay: (attempt) => Math.min(1000 * 2 ** attempt, 10000), // 1s, 2s, 4s
  });

  /**
   * Check if user can view a specific tile
   *
   * @param agentName - Backend agent name (e.g., 'insights_generation')
   * @returns true if user has view access, false otherwise
   */
  const canViewTile = (agentName: string): boolean => {
    if (!permissions) return false;
    return permissions.viewable_agent_names.includes(agentName);
  };

  /**
   * Check if user can edit a specific tile (admin permissions)
   * Admin permissions allow locking/unlocking configurations
   *
   * @param agentName - Backend agent name (e.g., 'insights_generation')
   * @returns true if user has admin/edit access, false otherwise
   */
  const canEditTile = (agentName: string): boolean => {
    if (!permissions) return false;
    // Check both admin_agent_names (new) and editable_agent_names (legacy) for backward compatibility
    return (
      permissions.admin_agent_names?.includes(agentName) ||
      permissions.editable_agent_names?.includes(agentName) ||
      false
    );
  };

  /**
   * Check if user can access a specific tile if the tile is restricted (permission contains group that the )
   *
   * @param agentName - Backend agent name (e.g., 'insights_generation')
   * @returns true if user has access to the tile, false otherwise
   */
  const canAccessTile = (agentGroups: string[]): boolean => {
    if (!permissions) return false;
    return permissions.groups.some((group) => agentGroups.includes(group));
  };

  /**
   * Get agent name for a tile ID from backend mapping
   *
   * @param tileId - Frontend tile/application ID
   * @returns The backend agent name, or null if not found
   */
  const getAgentNameForTile = (tileId: number): string | null => {
    if (!permissions?.tile_mappings) return null;
    return permissions.tile_mappings[tileId.toString()] || null;
  };

  /**
   * Check if a tile is always visible (no permission check needed)
   *
   * @param tileId - Frontend tile/application ID
   * @returns true if tile is always visible, false otherwise
   */
  const isAlwaysVisibleTile = (tileId: number): boolean => {
    if (!permissions?.always_visible_tiles) return false;
    return permissions.always_visible_tiles.includes(tileId.toString());
  };

  return {
    permissions: permissions || null,
    loading: isLoading,
    hasCachedData: permissions != null,
    error: error
      ? error instanceof Error
        ? error.message
        : 'Unknown error'
      : null,
    canViewTile,
    canAccessTile,
    canEditTile,
    isAdmin: permissions?.is_admin || false,
    getAgentNameForTile,
    isAlwaysVisibleTile,
    refetch: async () => {
      await refetch();
    },
  };
}

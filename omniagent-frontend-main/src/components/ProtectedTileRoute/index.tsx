import { useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useTilePermissions } from '@hooks/useTilePermissions';
import { useYamlConfig } from '@hooks/useAgentType';

interface ProtectedTileRouteProps {
  agentName: string;
  children: React.ReactNode;
  fallbackPath?: string;
}

/**
 * ProtectedTileRoute Component
 *
 * Wraps tile routes to enforce permission-based access control.
 * Uses YAML-based config as the source of truth for agent features and access control.
 *
 * Renders children optimistically (no loading spinner) and redirects
 * unauthorized users in the background once the permission check completes.
 */
export default function ProtectedTileRoute({
  agentName,
  children,
  fallbackPath = '/',
}: ProtectedTileRouteProps) {
  const navigate = useNavigate();
  const { data: yamlConfig, isLoading: isYamlLoading } =
    useYamlConfig(agentName);
  const { canEditTile, canAccessTile, isAdmin, loading } = useTilePermissions();

  useEffect(() => {
    if (loading || isYamlLoading) return;

    const isRestricted = yamlConfig?.features?.restricted;
    if (!isRestricted) return;

    const accessRoles = [
      ...(yamlConfig?.access_control?.tile_admin_roles || []),
      ...(yamlConfig?.access_control?.user_only_roles || []),
    ];
    const hasAccess =
      isAdmin || canEditTile(agentName) || canAccessTile(accessRoles);

    if (!hasAccess) {
      console.warn(`User does not have access to tile: ${agentName}`);
      navigate(fallbackPath, { replace: true });
    }
  }, [
    loading,
    isYamlLoading,
    isAdmin,
    canEditTile,
    canAccessTile,
    agentName,
    yamlConfig,
    navigate,
    fallbackPath,
  ]);

  return <>{children}</>;
}

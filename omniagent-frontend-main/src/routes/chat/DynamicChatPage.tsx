import { useParams, Navigate } from 'react-router-dom';
import { useAgentTypeByRoute } from '@hooks/useAgentType';
import { useTilePermissions } from '@hooks/useTilePermissions';

// Loading component
const ChatPageLoading = () => (
  <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-slate-100 via-blue-50 to-emerald-50 dark:from-slate-900 dark:via-slate-800 dark:to-emerald-950">
    <div className="text-center">
      <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-[#00B14F] mx-auto mb-4" />
      <p className="text-slate-600 dark:text-slate-400">Loading agent...</p>
    </div>
  </div>
);

// Error component
const ChatPageError = ({ message }: { message: string }) => (
  <div className="min-h-screen flex items-center justify-center">
    <div className="text-center max-w-md">
      <h2 className="text-xl font-semibold text-red-600 mb-2">Agent Not Found</h2>
      <p className="text-slate-600 dark:text-slate-400">{message}</p>
    </div>
  </div>
);

export default function DynamicChatPage() {
  // routePath from URL (e.g., "insights", "country-insights")
  const { routePath } = useParams<{ routePath: string }>();
  const {
    data: agentConfig,
    isLoading,
    error,
    isNotFound,
  } = useAgentTypeByRoute(routePath);
  const {
    canEditTile,
    canAccessTile,
    isAdmin,
    loading: permissionsLoading,
  } = useTilePermissions();

  // Loading state
  if (isLoading || permissionsLoading) {
    return <ChatPageLoading />;
  }

  // Error state - agent not found
  if (isNotFound || error || !agentConfig) {
    return (
      <ChatPageError
        message={error?.message || `No agent found for route: /${routePath}`}
      />
    );
  }

  // Permission check for restricted agents
  if (agentConfig.features.restricted) {
    const accessRoles = [
      ...(agentConfig.access_control?.tile_admin_roles || []),
      ...(agentConfig.access_control?.user_only_roles || []),
    ];
    const hasAccess =
      isAdmin ||
      canEditTile(agentConfig.agent_name) ||
      canAccessTile(accessRoles);
    if (!hasAccess) {
      return <Navigate to="/" replace />;
    }
  }

  // The actual chat rendering is handled by ChatLayout
  // This component just validates access and passes config
  return null;
}

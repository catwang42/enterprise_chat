import { useState, useEffect } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  Cog6ToothIcon,
  CubeIcon,
  ServerStackIcon,
  ShieldExclamationIcon,
  HomeIcon,
  KeyIcon,
  MegaphoneIcon,
} from '@heroicons/react/24/outline';
import { getUserInfo, type UserInfo } from '@utils/auth';
import Spinner from '@components/Spinner';
import { useLayoutWithBannerHeight } from '@components/BaseLayout';
import AgentTypesPanel from './components/AgentTypesPanel';
import McpServersPanel from './components/McpServersPanel';
import CredentialsPanel from './components/CredentialsPanel';
import MessageBannersPanel from './components/MessageBannersPanel';

export { ADMIN_PATH } from './constants';

type AdminPanel = 'agent-types' | 'mcp-servers' | 'credentials' | 'message-banners';

interface SidebarItem {
  id: AdminPanel;
  name: string;
  icon: React.ComponentType<{ className?: string }>;
  description: string;
}

const sidebarItems: SidebarItem[] = [
  {
    id: 'agent-types',
    name: 'Agent Types',
    icon: CubeIcon,
    description: 'Manage OmniAgent tiles',
  },
  {
    id: 'mcp-servers',
    name: 'MCP Servers',
    icon: ServerStackIcon,
    description: 'Manage MCP configurations',
  },
  {
    id: 'credentials',
    name: 'Credentials',
    icon: KeyIcon,
    description: 'View authentication credentials',
  },
  {
    id: 'message-banners',
    name: 'Message Banners',
    icon: MegaphoneIcon,
    description: 'Manage site-wide banners',
  },
];

export default function AdminPage() {
  const [isAdmin, setIsAdmin] = useState(false);
  const [isSuperadmin, setIsSuperadmin] = useState(false);
  const [username, setUsername] = useState<string>('');
  const [loading, setLoading] = useState(true);
  const [searchParams, setSearchParams] = useSearchParams();
  const containerHeightStyles = useLayoutWithBannerHeight('fixed');
  const navigate = useNavigate();

  // Filter sidebar items based on user permissions
  // Message Banners is superadmin-only
  const visibleSidebarItems = sidebarItems.filter(item => {
    if (item.id === 'message-banners') {
      return isSuperadmin;
    }
    return true;
  });

  // Get active panel from URL or default to 'agent-types'
  const panelParam = searchParams.get('panel') as AdminPanel | null;
  const isValidPanel = panelParam && visibleSidebarItems.some(item => item.id === panelParam);
  const activePanel: AdminPanel = isValidPanel ? panelParam : 'agent-types';

  const setActivePanel = (panel: AdminPanel) => {
    setSearchParams({ panel });
  };

  useEffect(() => {
    const checkAdminAccess = async () => {
      try {
        const userInfo = await getUserInfo();
        if (userInfo.authenticated) {
          const authenticatedUser = userInfo as UserInfo;
          setIsAdmin(authenticatedUser.is_admin || authenticatedUser.is_superadmin || false);
          setIsSuperadmin(authenticatedUser.is_superadmin || false);
          setUsername(authenticatedUser.username || '');
        }
      } catch (error) {
        console.error('[AdminPage] Error checking admin access:', error);
      } finally {
        setLoading(false);
      }
    };

    checkAdminAccess();
  }, []);

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-900 flex items-center justify-center">
        <Spinner />
      </div>
    );
  }

  // Access Denied Content Component
  const AccessDeniedContent = () => (
    <div className="flex-1 flex items-center justify-center p-6 bg-gradient-to-br from-gray-50 to-gray-100 dark:from-gray-900 dark:to-gray-800">
      <div className="max-w-lg w-full">
        {/* Card */}
        <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-xl overflow-hidden">
          {/* Header with gradient */}
          <div className="bg-gradient-to-r from-red-500 to-orange-500 px-8 py-6">
            <div className="flex items-center gap-4">
              <div className="p-3 bg-white/20 rounded-xl backdrop-blur-sm">
                <ShieldExclamationIcon className="h-8 w-8 text-white" />
              </div>
              <div>
                <h1 className="text-2xl font-bold text-white">Access Restricted</h1>
                <p className="text-white/80 text-sm">Admin Access Required</p>
              </div>
            </div>
          </div>

          {/* Content */}
          <div className="px-8 py-6">
            <div className="space-y-4">
              <p className="text-gray-600 dark:text-gray-300 leading-relaxed">
                The Admin Panel is restricted to users with{' '}
                <span className="font-semibold text-gray-900 dark:text-white">
                  admin privileges
                </span>
                . This area contains sensitive system configurations including agent types,
                MCP servers, and access controls.
              </p>

              <div className="bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 rounded-lg p-4">
                <div className="flex gap-3">
                  <svg
                    className="h-5 w-5 text-amber-600 dark:text-amber-400 flex-shrink-0 mt-0.5"
                    fill="none"
                    stroke="currentColor"
                    viewBox="0 0 24 24"
                  >
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      strokeWidth={2}
                      d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
                    />
                  </svg>
                  <div className="text-sm text-amber-800 dark:text-amber-200">
                    <p className="font-medium mb-1">Need access?</p>
                    <p className="text-amber-700 dark:text-amber-300">
                      Contact your system administrator or the OmniAgent team to request
                      superadmin access.
                    </p>
                  </div>
                </div>
              </div>
            </div>

            {/* Action Button */}
            <div className="mt-6 pt-6 border-t border-gray-200 dark:border-gray-700">
              <button
                onClick={() => navigate('/')}
                className="w-full flex items-center justify-center gap-2 bg-[#00B14F] hover:bg-[#009640] text-white px-6 py-3 rounded-lg transition-colors font-medium"
              >
                <HomeIcon className="h-5 w-5" />
                Return to Dashboard
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );

  return (
    <div
      className="bg-gray-100 dark:bg-gray-900 flex w-full overflow-hidden"
      style={containerHeightStyles}
    >
      {/* Sidebar */}
      <aside className="w-64 bg-white dark:bg-gray-800 border-r border-gray-200 dark:border-gray-700 flex flex-col flex-shrink-0">
        {/* Sidebar Header */}
        <div className="p-4 border-b border-gray-200 dark:border-gray-700">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-[#00B14F]/10 rounded-lg">
              <Cog6ToothIcon className="h-6 w-6 text-[#00B14F]" />
            </div>
            <div>
              <h1 className="text-lg font-bold text-gray-900 dark:text-white">
                Admin Panel
              </h1>
              <p className="text-xs text-gray-500 dark:text-gray-400">
                System configuration
              </p>
            </div>
          </div>
        </div>

        {/* Sidebar Navigation - Only show if admin */}
        {isAdmin ? (
          <nav className="flex-1 p-3 space-y-1 overflow-y-auto">
            {visibleSidebarItems.map((item) => {
              const Icon = item.icon;
              const isActive = activePanel === item.id;

              return (
                <button
                  key={item.id}
                  onClick={() => setActivePanel(item.id)}
                  className={`w-full flex items-center gap-3 px-3 py-3 rounded-lg text-left transition-colors ${
                    isActive
                      ? 'bg-[#00B14F]/10 text-[#00B14F] border border-[#00B14F]/20'
                      : 'text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-700/50'
                  }`}
                >
                  <Icon
                    className={`h-5 w-5 flex-shrink-0 ${
                      isActive ? 'text-[#00B14F]' : 'text-gray-500 dark:text-gray-400'
                    }`}
                  />
                  <div className="min-w-0">
                    <div
                      className={`text-sm font-medium ${
                        isActive ? 'text-[#00B14F]' : ''
                      }`}
                    >
                      {item.name}
                    </div>
                    <div
                      className={`text-xs truncate ${
                        isActive
                          ? 'text-[#00B14F]/70'
                          : 'text-gray-500 dark:text-gray-400'
                      }`}
                    >
                      {item.description}
                    </div>
                  </div>
                </button>
              );
            })}
          </nav>
        ) : (
          <div className="flex-1 p-4">
            <div className="flex items-center gap-2 text-gray-400 dark:text-gray-500 text-sm">
              <ShieldExclamationIcon className="h-4 w-4" />
              <span>Admin access required</span>
            </div>
          </div>
        )}

        {/* Sidebar Footer */}
        <div className="p-4 border-t border-gray-200 dark:border-gray-700">
          <p className="text-xs text-gray-500 dark:text-gray-400 text-center">
            OmniAgent Admin v1.0
          </p>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 overflow-y-auto">
        {isAdmin ? (
          <>
            {activePanel === 'agent-types' && (
              <AgentTypesPanel isSuperadmin={isSuperadmin} />
            )}
            {activePanel === 'mcp-servers' && <McpServersPanel />}
            {activePanel === 'credentials' && <CredentialsPanel />}
            {/* Message Banners is superadmin-only */}
            {activePanel === 'message-banners' && isSuperadmin && <MessageBannersPanel />}
            {activePanel === 'message-banners' && !isSuperadmin && <AccessDeniedContent />}
          </>
        ) : (
          <AccessDeniedContent />
        )}
      </main>
    </div>
  );
}

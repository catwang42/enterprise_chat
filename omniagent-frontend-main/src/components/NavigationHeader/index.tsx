import { useState, useRef, useEffect } from 'react';
import { createPortal } from 'react-dom';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { BookOpenIcon, MapIcon } from '@heroicons/react/24/outline';
import { Menu, Button, Avatar } from '@duxton-web/ui';
import type { MenuProps } from '@duxton-web/ui';
import { MoonOutlined, SunOutlined } from '@duxton-web/icons';
import { useQueryClient } from '@tanstack/react-query';

import { useTheme } from '@context/ThemeContext';
import SettingsModal from '@components/SettingsModal';
import { getUserInfo, logout } from '@utils/auth';
import {
  validateSessionWithRetry,
  logSessionState,
  shouldAttemptSessionRecovery,
} from '@utils/sessionUtils';
import {
  prefetchTilePermissions,
  useTilePermissions,
} from '@hooks/useTilePermissions';
import type { UserInfo } from '@utils/auth';

// Helper function to get user initials from username
const getUserInitials = (username: string): string => {
  const parts = username.split(/[.@_-]/);
  if (parts.length >= 2) {
    return (parts[0][0] + parts[1][0]).toUpperCase();
  }
  return username.substring(0, 2).toUpperCase();
};

export default function NavigationHeader() {
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [searchParams] = useSearchParams();
  const redirectTo = searchParams.get('redirectTo');
  const [isDropdownOpen, setIsDropdownOpen] = useState(false);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [mounted, setMounted] = useState(false);
  const [dropdownPosition, setDropdownPosition] = useState({
    top: 0,
    right: 0,
  });
  const [username, setUsername] = useState('OmniAgent User');
  const [userEmail, setUserEmail] = useState('');
  const [isSuperadmin, setIsSuperadmin] = useState(false);
  const [isUserLoaded, setIsUserLoaded] = useState(false);
  const { permissions } = useTilePermissions();
  const hasAdminAgents = (permissions?.admin_agent_names?.length ?? 0) > 0;
  const dropdownRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setMounted(true);

    const loadUserInfo = async () => {
      try {
        logSessionState('dashboard-load-start');

        // Use enhanced session validation with retry logic
        const isValidSession = await validateSessionWithRetry(3, 1500);

        if (isValidSession) {
          // Get user info after successful validation
          const userInfo = await getUserInfo();
          if (userInfo.authenticated) {
            const authenticatedUser = userInfo as UserInfo;
            console.log(
              '[Navigation Header] User authenticated:',
              authenticatedUser.username,
            );
            setUsername(authenticatedUser.username || 'OmniAgent User');
            setUserEmail(authenticatedUser.email || '');
            setIsSuperadmin(authenticatedUser.is_superadmin || false);
            setIsUserLoaded(true);

            // Prefetch tile permissions for instant dashboard load
            prefetchTilePermissions(queryClient);

            logSessionState('dashboard-load-success');
          } else {
            console.warn(
              '[Navigation Header] Session validation succeeded but getUserInfo failed',
            );
            logSessionState('dashboard-validation-mismatch');
            navigate('/login');
          }

          if (redirectTo) {
            navigate(decodeURIComponent(redirectTo));
          }
        } else {
          console.warn(
            '[Dashboard] Session validation failed after retries, redirecting to login',
          );
          logSessionState('dashboard-load-failed');
          navigate('/login');
        }
      } catch (error) {
        console.error(
          '[Dashboard] Unexpected error during user info loading:',
          error,
        );
        logSessionState('dashboard-load-error');

        // Only redirect on genuine errors, not network issues
        if (
          error instanceof Error &&
          shouldAttemptSessionRecovery(error.message)
        ) {
          console.warn(
            '[Dashboard] Network issue detected, retrying in 3 seconds...',
          );
          setTimeout(loadUserInfo, 3000);
        } else {
          console.error('[Dashboard] Genuine error, redirecting to login');
          navigate('/login');
        }
      }
    };

    loadUserInfo();
  }, [navigate, redirectTo]);

  // Handle click outside to close dropdown
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (
        dropdownRef.current &&
        !dropdownRef.current.contains(event.target as Node) &&
        buttonRef.current &&
        !buttonRef.current.contains(event.target as Node)
      ) {
        setIsDropdownOpen(false);
      }
    }

    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  // Calculate dropdown position when opened
  const updateDropdownPosition = () => {
    if (buttonRef.current) {
      const rect = buttonRef.current.getBoundingClientRect();
      setDropdownPosition({
        top: rect.bottom + 8,
        right: window.innerWidth - rect.right,
      });
    }
  };

  const handleDropdownToggle = () => {
    if (!isDropdownOpen) {
      updateDropdownPosition();
    }
    setIsDropdownOpen(!isDropdownOpen);
  };

  const handleLogout = async () => {
    logout(); // This will handle the full logout process including backend call and redirect
  };

  // Start site tour by navigating to home
  const startSiteTour = () => {
    // Clear dashboard tour cookie to restart the tour
    document.cookie =
      'dashboard_tour_shown=; expires=Thu, 01 Jan 1970 00:00:00 UTC; path=/;';
    // Navigate to home to start the tour
    navigate('/');
    // Reload to ensure tour starts fresh
    window.location.reload();
  };

  // Help menu items for navigation
  const helpMenuItems: MenuProps['items'] = [
    {
      key: 'site-tour',
      label: (
        <a
          href="#"
          onClick={(e) => {
            e.preventDefault();
            startSiteTour();
          }}
          className="flex items-center gap-2"
        >
          <MapIcon className="w-4 h-4" />
          <span>Site Tour</span>
        </a>
      ),
    },
    {
      key: 'onboarding',
      label: (
        <a
          href="https://example.atlassian.net/wiki/spaces/AN/pages/1383497920/OmniAgent+User+Guide"
          target="_blank"
          rel="noopener noreferrer"
          className="flex items-center gap-2"
        >
          <BookOpenIcon className="w-4 h-4" />
          <span>User Guide</span>
        </a>
      ),
    },
    {
      key: 'support',
      label: (
        <a
          href="https://example.enterprise.slack.com/archives/C098RTY9RK2"
          target="_blank"
          rel="noopener noreferrer"
          className="flex items-center gap-2"
        >
          <img src="/images/slack-icon.svg" alt="Slack" className="w-4 h-4" />
          <span>#ask-omniagent Support</span>
        </a>
      ),
    },
  ];

  return (
    <div
      id="navigation-header"
      className="w-full sticky z-[9999]"
      style={{ top: 'var(--message-banner-height, 0px)' }}
    >
      <style>{`
                /* Navigation Menu Dark Mode Styles */
                .nav-help-menu {
                    flex-shrink: 0 !important;
                }
                
                .nav-help-menu .dui-menu-item {
                    color: rgb(55 65 81) !important;
                    flex-shrink: 0 !important;
                }
                
                .dark .nav-help-menu .dui-menu-item {
                    color: rgb(209 213 219) !important;
                }
                
                .nav-help-menu .dui-menu-item:hover {
                    color: #00B14F !important;
                }
                
                .nav-help-menu .dui-menu-item a,
                .nav-help-menu .dui-menu-item button {
                    color: inherit !important;
                }
                
                /* Prevent menu from collapsing unnecessarily */
                .nav-help-menu .dui-menu-overflow {
                    flex-shrink: 0 !important;
                }
                
                /* Theme Toggle Button Styling */
                .dui-btn-circle {
                    flex-shrink: 0 !important;
                }
                
                .dark .dui-btn {
                    background-color: transparent !important;
                    border-color: rgb(75 85 99) !important;
                    color: rgb(209 213 219) !important;
                }
                
                .dark .dui-btn:hover {
                    border-color: #00B14F !important;
                    color: #00B14F !important;
                }
                
                /* Avatar Styling */
                .dui-avatar {
                    flex-shrink: 0 !important;
                }
                
                .dui-avatar:hover {
                    opacity: 0.9 !important;
                }
            `}</style>
      <nav
        className="w-full px-4 sm:px-6 lg:px-8 bg-white dark:bg-slate-900 border-b border-gray-200/50 dark:border-gray-700/50"
        style={{
          boxShadow:
            '0 10px 15px -3px rgba(0, 0, 0, 0.2), 0 4px 6px -2px rgba(0, 0, 0, 0.1)',
        }}
      >
        <div
          className="flex justify-between items-center h-16"
          style={{ width: '100%' }}
        >
          <div className="flex-shrink-0 flex items-center space-x-4">
            {/* Enterprise Logo */}
            <Link
              to="/"
              className="cursor-pointer z-[10000] relative"
              onClick={(e: React.MouseEvent<HTMLAnchorElement>) => {
                console.log('Enterprise logo clicked!');
                // Let Link handle navigation
              }}
            >
              <img
                src="/Enterprise-Logo.png"
                alt="Enterprise Logo"
                width={125}
                height={40}
                className="h-8 w-auto hover:opacity-80 transition-opacity"
              />
            </Link>

            {/* Separator */}
            <div className="h-6 w-px bg-gray-300 dark:bg-gray-600"></div>

            {/* OmniAgent Logo and Text */}
            <Link
              to="/"
              className="cursor-pointer flex items-center space-x-2 group z-[10000] relative"
              onClick={(e) => {
                console.log('[Dashboard] OmniAgent logo clicked!');
                logSessionState('omniagent-logo-click');
                // Let Link handle navigation
              }}
            >
              <img
                src="/images/omniagent-logo-3d.png"
                alt="OmniAgent 3D Icon"
                className="h-8 w-8 object-contain flex-shrink-0 group-hover:scale-110 transition-transform duration-200"
              />
              <img
                src={
                  theme === 'dark'
                    ? '/images/omniagent-logo-dark.png'
                    : '/images/omniagent-logo-light.png'
                }
                alt="OmniAgent Logo"
                className="h-6 w-auto object-contain flex-shrink-0 group-hover:scale-105 transition-transform duration-200"
              />
            </Link>
          </div>

          {/* Right Side: Help Menu + Avatar */}
          <div
            className="flex items-center gap-6 flex-shrink-0"
            style={{ minWidth: 'fit-content' }}
          >
            {/* Help Menu - wrapped in a stable width container */}
            <div style={{ minWidth: '425px' }}>
              <Menu
                key={`menu-${isUserLoaded ? 'loaded' : 'loading'}`}
                mode="horizontal"
                items={helpMenuItems}
                className="border-0 bg-transparent nav-help-menu"
                style={{
                  backgroundColor: 'transparent',
                }}
              />
            </div>

            {/* Theme Toggle Button */}
            <Button
              shape="circle"
              icon={
                <span
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                  }}
                >
                  {theme === 'dark' ? <SunOutlined /> : <MoonOutlined />}
                </span>
              }
              onClick={toggleTheme}
              className="flex-shrink-0"
              styles={{
                icon: {
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  margin: 0,
                },
              }}
              title={
                theme === 'dark'
                  ? 'Switch to Light Mode'
                  : 'Switch to Dark Mode'
              }
            />

            {/* User Menu Dropdown */}
            <div ref={dropdownRef} className="relative flex-shrink-0">
              <div
                ref={buttonRef}
                onClick={handleDropdownToggle}
                className="cursor-pointer flex-shrink-0"
                title={userEmail || username}
              >
                <Avatar
                  size={32}
                  style={{
                    backgroundColor: '#00B14F',
                    color: '#fff',
                    cursor: 'pointer',
                  }}
                >
                  {getUserInitials(username)}
                </Avatar>
              </div>
            </div>
          </div>
        </div>
      </nav>

      {/* Settings Modal */}
      <SettingsModal
        isOpen={isSettingsOpen}
        onClose={() => setIsSettingsOpen(false)}
      />

      {/* Dropdown Menu Portal */}
      {isDropdownOpen &&
        mounted &&
        typeof window !== 'undefined' &&
        createPortal(
          <div
            ref={dropdownRef}
            className="fixed w-48 rounded-md shadow-lg bg-white dark:bg-gray-800 ring-1 ring-black ring-opacity-5 z-[9999]"
            style={{
              top: `${dropdownPosition.top}px`,
              right: `${dropdownPosition.right}px`,
            }}
          >
            <div className="py-1" role="menu" aria-orientation="vertical">
              {/* User Info */}
              <div className="px-4 py-2 text-sm text-gray-700 dark:text-gray-300 border-b border-gray-200 dark:border-gray-600">
                <div className="font-medium">{username}</div>
                {userEmail && (
                  <div className="text-xs text-gray-500 dark:text-gray-400">
                    {userEmail}
                  </div>
                )}
              </div>

              {/* Settings */}
              <button
                onClick={() => {
                  setIsSettingsOpen(true);
                  setIsDropdownOpen(false);
                }}
                className="group flex items-center w-full px-4 py-2 text-sm text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-700"
                role="menuitem"
              >
                <svg
                  xmlns="http://www.w3.org/2000/svg"
                  fill="none"
                  viewBox="0 0 24 24"
                  strokeWidth={1.5}
                  stroke="currentColor"
                  className="mr-3 h-4 w-4"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    d="M9.594 3.94c.09-.542.56-.94 1.11-.94h2.593c.55 0 1.02.398 1.11.94l.213 1.281c.063.374.313.686.645.87.074.04.147.083.22.127.324.196.72.257 1.075.124l1.217-.456a1.125 1.125 0 011.37.49l1.296 2.247a1.125 1.125 0 01-.26 1.431l-1.003.827c-.293.24-.438.613-.431.992a6.759 6.759 0 010 .255c-.007.378.138.75.43.99l1.005.828c.424.35.534.954.26 1.43l-1.298 2.247a1.125 1.125 0 01-1.369.491l-1.217-.456c-.355-.133-.75-.072-1.076.124a6.57 6.57 0 01-.22.128c-.331.183-.581.495-.644.869l-.213 1.28c-.09.543-.56.941-1.11.941h-2.594c-.55 0-1.019-.398-1.11-.94l-.213-1.281c-.062-.374-.312-.686-.644-.87a6.52 6.52 0 01-.22-.127c-.325-.196-.72-.257-1.076-.124l-1.217.456a1.125 1.125 0 01-1.369-.49l-1.297-2.247a1.125 1.125 0 01.26-1.431l1.004-.827c.292-.24.437-.613.43-.992a6.932 6.932 0 010-.255c.007-.378-.138-.75-.43-.99l-1.004-.828a1.125 1.125 0 01-.26-1.43l1.297-2.247a1.125 1.125 0 011.37-.491l1.216.456c.356.133.751.072 1.076-.124.072-.044.146-.087.22-.128.332-.183.582-.495.644-.869l.214-1.281z"
                  />
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"
                  />
                </svg>
                Settings
              </button>

              {/* Admin Panel - Visible to admins and superadmins */}
              {isSuperadmin /* || hasAdminAgents */ && (
                <button
                  onClick={() => {
                    navigate('/admin');
                    setIsDropdownOpen(false);
                  }}
                  className="group flex items-center w-full px-4 py-2 text-sm text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-700"
                  role="menuitem"
                >
                  <svg
                    xmlns="http://www.w3.org/2000/svg"
                    fill="none"
                    viewBox="0 0 24 24"
                    strokeWidth={1.5}
                    stroke="currentColor"
                    className="mr-3 h-4 w-4"
                  >
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      d="M10.343 3.94c.09-.542.56-.94 1.11-.94h1.093c.55 0 1.02.398 1.11.94l.149.894c.07.424.384.764.78.93.398.164.855.142 1.205-.108l.737-.527a1.125 1.125 0 011.45.12l.773.774c.39.389.44 1.002.12 1.45l-.527.737c-.25.35-.272.806-.107 1.204.165.397.505.71.93.78l.893.15c.543.09.94.56.94 1.109v1.094c0 .55-.397 1.02-.94 1.11l-.893.149c-.425.07-.765.383-.93.78-.165.398-.143.854.107 1.204l.527.738c.32.447.269 1.06-.12 1.45l-.774.773a1.125 1.125 0 01-1.449.12l-.738-.527c-.35-.25-.806-.272-1.203-.107-.397.165-.71.505-.781.929l-.149.894c-.09.542-.56.94-1.11.94h-1.094c-.55 0-1.019-.398-1.11-.94l-.148-.894c-.071-.424-.384-.764-.781-.93-.398-.164-.854-.142-1.204.108l-.738.527c-.447.32-1.06.269-1.45-.12l-.773-.774a1.125 1.125 0 01-.12-1.45l.527-.737c.25-.35.273-.806.108-1.204-.165-.397-.505-.71-.93-.78l-.894-.15c-.542-.09-.94-.56-.94-1.109v-1.094c0-.55.398-1.02.94-1.11l.894-.149c.424-.07.765-.383.93-.78.165-.398.143-.854-.107-1.204l-.527-.738a1.125 1.125 0 01.12-1.45l.773-.773a1.125 1.125 0 011.45-.12l.737.527c.35.25.807.272 1.204.107.397-.165.71-.505.78-.929l.15-.894z"
                    />
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"
                    />
                  </svg>
                  Admin Panel
                </button>
              )}

              {/* Logout */}
              <button
                onClick={handleLogout}
                className="group flex items-center w-full px-4 py-2 text-sm text-red-600 dark:text-red-400 hover:bg-gray-100 dark:hover:bg-gray-700"
                role="menuitem"
              >
                <svg
                  xmlns="http://www.w3.org/2000/svg"
                  fill="none"
                  viewBox="0 0 24 24"
                  strokeWidth={1.5}
                  stroke="currentColor"
                  className="mr-3 h-4 w-4"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    d="M15.75 9V5.25A2.25 2.25 0 0013.5 3h-6a2.25 2.25 0 00-2.25 2.25v13.5A2.25 2.25 0 007.5 21h6a2.25 2.25 0 002.25-2.25V15M12 9l-3 3m0 0l3 3m-3-3h12.75"
                  />
                </svg>
                Logout
              </button>
            </div>
          </div>,
          document.body,
        )}
      {/* End Dropdown Menu Portal */}
    </div>
  );
}

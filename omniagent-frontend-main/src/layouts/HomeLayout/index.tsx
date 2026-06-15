import { useEffect, useState, useRef } from 'react';
import { createPortal } from 'react-dom';
import { useTheme } from '@context/ThemeContext';
import {
  useNavigate,
  useLocation,
  Link,
  Outlet,
  useSearchParams,
} from 'react-router-dom';
import SettingsModal from '@components/SettingsModal';
import { SunIcon, MoonIcon } from '@heroicons/react/24/outline';
import { getUserInfo, logout } from '@utils/auth';
import {
  validateSessionWithRetry,
  logSessionState,
  shouldAttemptSessionRecovery,
} from '@utils/sessionUtils';
import NavigationHeader from '@src/components/NavigationHeader';
import MessageBanner from '@components/MessageBanner';
import { useLayoutWithBannerHeight } from '@components/BaseLayout';

export default function HomeLayout({
  children,
}: {
  children?: React.ReactNode;
}) {
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const redirectTo = searchParams.get('redirectTo');
  const { pathname } = useLocation();
  const [isDropdownOpen, setIsDropdownOpen] = useState(false);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [mounted, setMounted] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const [dropdownPosition, setDropdownPosition] = useState({
    top: 0,
    right: 0,
  });
  const [username, setUsername] = useState('OmniAgent User');
  const [userEmail, setUserEmail] = useState('');

  // Height calculations accounting for banner
  // Use 'fixed' to set both min and max height, enabling proper scrolling
  const containerHeightStyles = useLayoutWithBannerHeight('fixed');

  // Handle mounted state for theme and fetch user info
  useEffect(() => {
    setMounted(true);
  }, [navigate, redirectTo]);

  if (!mounted) {
    return null;
  }

  return (
    <>
      <div
        id="home-layout"
        className="min-h-screen flex-1 flex flex-col bg-gradient-to-br from-gray-50 via-white to-gray-100 dark:from-gray-900 dark:via-gray-800 dark:to-gray-900"
      >
        <MessageBanner />
        <NavigationHeader />

        {/* Main Content */}
        <div
          id="home-container"
          className="container mx-auto flex flex-1 flex-col w-full max-w-none"
          style={containerHeightStyles}
        >
          <div className="w-full min-w-0 flex-1 overflow-y-auto" style={{ overflowX: 'hidden', scrollbarGutter: 'stable' }}>
            {children ?? <Outlet />}
          </div>
          {/* <main id="home-container" className="container mx-auto flex min-h-[calc(100vh-4rem)] w-screen max-w-none bg-gray-50 dark:bg-gray-900">
						<div className="min-w-dvw w-full pb-8 min-h-[calc(100vh-4rem)] overflow-auto">
							{children ?? <Outlet />}
						</div>
					</main> */}
        </div>
      </div>
    </>
  );
}

import React, { useState, useEffect, useCallback, useRef } from 'react';
import { Link, useLocation, useNavigate, Outlet } from 'react-router-dom';
import { Tour } from '@duxton-web/ui';
import NavigationHeader from '@src/components/NavigationHeader';
import MessageBanner from '@components/MessageBanner';
import { useLayoutWithBannerHeight } from '@components/BaseLayout';
import {
  funnelyticsTourSteps,
  type FunnelyticsTourPhase,
} from '@src/context/TourContext';

const FUNNELYTICS_TOUR_COOKIE = 'funnelytics_tour_shown';

const PHASE_ORDER: FunnelyticsTourPhase[] = [
  'explore',
  'build',
  'heatmap',
];
const PHASE_ROUTES: Record<FunnelyticsTourPhase, string> = {
  explore: '/funnelytics/explore',
  build: '/funnelytics/build',
  heatmap: '/funnelytics/heat-map',
};

export default function FunnelyticsLayout({
  children,
}: {
  children?: React.ReactNode;
}) {
  const location = useLocation();
  const navigate = useNavigate();
  const { pathname } = location;

  const containerHeightStyles = useLayoutWithBannerHeight('fixed');

  const [isTourOpen, setIsTourOpen] = useState(false);
  const [tourPhase, setTourPhase] = useState<FunnelyticsTourPhase>('explore');
  const [currentStep, setCurrentStep] = useState(0);
  const isTransitioningRef = useRef(false);

  const navItems = [
    { name: 'Explore', path: '/funnelytics/explore' },
    { name: 'Build', path: '/funnelytics/build' },
    { name: 'Heat Map', path: '/funnelytics/heat-map' },
    { name: 'Community', path: '/funnelytics/faq' },
  ];

  const isActive = (path: string) => {
    return pathname?.startsWith(path);
  };

  useEffect(() => {
    const hasSeenTour = document.cookie
      .split('; ')
      .find((row) => row.startsWith(`${FUNNELYTICS_TOUR_COOKIE}=`));

    if (!hasSeenTour && pathname?.includes('/funnelytics/explore')) {
      const timer = setTimeout(() => {
        setTourPhase('explore');
        setCurrentStep(0);
        setIsTourOpen(true);
      }, 800);
      return () => clearTimeout(timer);
    }
    return undefined;
  }, []);

  const setTourCookie = useCallback(() => {
    const expires = new Date();
    expires.setFullYear(expires.getFullYear() + 1);
    document.cookie = `${FUNNELYTICS_TOUR_COOKIE}=true; expires=${expires.toUTCString()}; path=/`;
  }, []);

  const advanceToNextPhase = useCallback(() => {
    const currentPhaseIndex = PHASE_ORDER.indexOf(tourPhase);
    const nextPhaseIndex = currentPhaseIndex + 1;

    if (nextPhaseIndex < PHASE_ORDER.length) {
      const nextPhase = PHASE_ORDER[nextPhaseIndex];
      isTransitioningRef.current = true;
      setIsTourOpen(false);

      navigate(PHASE_ROUTES[nextPhase]);

      setTimeout(() => {
        setTourPhase(nextPhase);
        setCurrentStep(0);
        setIsTourOpen(true);
        isTransitioningRef.current = false;
      }, 600);
    } else {
      setIsTourOpen(false);
      setTourCookie();
    }
  }, [tourPhase, navigate, setTourCookie]);

  const handleTourClose = useCallback(() => {
    if (isTransitioningRef.current) return;
    setIsTourOpen(false);
    setTourCookie();
  }, [setTourCookie]);

  const currentSteps = funnelyticsTourSteps[tourPhase] || [];

  const handleStepChange = useCallback(
    (step: number) => {
      setCurrentStep(step);
    },
    [],
  );

  const handleTourFinish = useCallback(() => {
    advanceToNextPhase();
  }, [advanceToNextPhase]);

  const startSiteTour = useCallback(() => {
    document.cookie = `${FUNNELYTICS_TOUR_COOKIE}=; expires=Thu, 01 Jan 1970 00:00:00 UTC; path=/`;
    navigate('/funnelytics/explore');
    setTimeout(() => {
      setTourPhase('explore');
      setCurrentStep(0);
      setIsTourOpen(true);
    }, 400);
  }, [navigate]);

  return (
    <div
      id="funnelytics-layout"
      className="min-h-screen flex-1 flex flex-col bg-gradient-to-br from-gray-50 via-white to-gray-100 dark:from-gray-900 dark:via-gray-800 dark:to-gray-900"
    >
      <MessageBanner />
      <NavigationHeader />

      <div
        id="funnelytics-container"
        className="container mx-auto flex flex-col flex-1 w-screen max-w-none"
        style={containerHeightStyles}
      >
        <nav
          id="funnelytics-nav"
          className="bg-white dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700 sticky top-16 z-40 w-full flex-shrink-0"
        >
          <div className="px-6 py-3 w-full">
            <div className="flex items-center justify-between w-full">
              <div className="flex items-center space-x-3 flex-shrink-0">
                <img
                  src="/funnelytics-logo.png"
                  alt="Funnelytics Logo"
                  className="h-12 w-auto flex-shrink-0"
                />
                <h1 className="text-2xl font-bold text-green-800 dark:text-green-400 flex-shrink-0">
                  FUNNELYTICS
                </h1>
              </div>

              <div className="flex items-center space-x-2 flex-shrink-0">
                {navItems.map((item) => (
                  <Link
                    key={item.name}
                    to={item.path}
                    className={`
                      px-4 py-2 text-sm font-semibold rounded-lg transition-all duration-200 cursor-pointer whitespace-nowrap
                      border-2 shadow-sm hover:shadow-md
                      ${
                        isActive(item.path)
                          ? 'bg-green-600 text-white border-green-600 hover:bg-green-700 hover:border-green-700'
                          : 'bg-white text-gray-700 border-gray-300 hover:bg-gray-50 hover:border-green-500 hover:text-green-700'
                      }
                    `}
                  >
                    {item.name}
                  </Link>
                ))}

                <button
                  onClick={startSiteTour}
                  className="ml-2 px-4 py-2 text-sm font-semibold rounded-lg transition-all duration-200 cursor-pointer whitespace-nowrap border-2 shadow-sm hover:shadow-md bg-blue-50 text-blue-700 border-blue-300 hover:bg-blue-100 hover:border-blue-500"
                  title="Take a guided tour of Funnelytics"
                >
                  <span className="flex items-center gap-1.5">
                    <svg
                      className="w-4 h-4"
                      fill="none"
                      stroke="currentColor"
                      viewBox="0 0 24 24"
                    >
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth={2}
                        d="M14.752 11.168l-3.197-2.132A1 1 0 0010 9.87v4.263a1 1 0 001.555.832l3.197-2.132a1 1 0 000-1.664z"
                      />
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth={2}
                        d="M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
                      />
                    </svg>
                    Site Tour
                  </span>
                </button>
              </div>
            </div>
          </div>
        </nav>

        <div className="flex-1 min-h-0 overflow-auto w-full">
          {children ?? <Outlet />}
        </div>
      </div>

      <Tour
        open={isTourOpen}
        current={currentStep}
        onChange={handleStepChange}
        onClose={handleTourClose}
        onFinish={handleTourFinish}
        steps={currentSteps}
      />
    </div>
  );
}

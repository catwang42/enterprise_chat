import { useEffect, useState, useRef } from 'react';
import { XMarkIcon } from '@heroicons/react/24/outline';
import ReactMarkdown from 'react-markdown';
import { getBaseUrl } from '@helpers/utilsHelper';
import {
  getBannerStyles,
  getDismissedBanners,
  saveDismissedBanners,
} from '@utils/bannerUtils';

interface Banner {
  id: number;
  title: string;
  message: string;
  banner_type: 'info' | 'warning' | 'error';
  priority: number;
}

export default function MessageBanner() {
  const [banners, setBanners] = useState<Banner[]>([]);
  const [dismissedBanners, setDismissedBanners] = useState<Set<number>>(
    new Set(),
  );
  const [mounted, setMounted] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  // Load dismissed banners from sessionStorage on mount
  useEffect(() => {
    setMounted(true);

    // Load dismissed banners from sessionStorage
    setDismissedBanners(getDismissedBanners());

    // Fetch active banners
    fetchBanners();

    // Poll for updates every 5 minutes
    const interval = setInterval(fetchBanners, 5 * 60 * 1000);
    return () => clearInterval(interval);
  }, []);

  // Update CSS variable with banner height for other components to use
  useEffect(() => {
    if (containerRef.current) {
      const height = containerRef.current.offsetHeight;
      document.documentElement.style.setProperty(
        '--message-banner-height',
        `${height}px`,
      );
    } else {
      document.documentElement.style.setProperty(
        '--message-banner-height',
        '0px',
      );
    }
  }, [banners, dismissedBanners]);

  const fetchBanners = async () => {
    try {
      const response = await fetch(`${getBaseUrl()}/api/banners/active`, {
        credentials: 'include',
      });

      if (response.ok) {
        const data = await response.json();
        setBanners(data);
      }
    } catch (error) {
      console.error('Failed to fetch banners:', error);
    }
  };

  const dismissBanner = (bannerId: number) => {
    const newDismissed = new Set(dismissedBanners);
    newDismissed.add(bannerId);
    setDismissedBanners(newDismissed);

    // Save to sessionStorage to persist across page navigation
    // sessionStorage clears on browser close/new login
    saveDismissedBanners(newDismissed);
  };

  // Don't render on server
  if (!mounted) {
    return null;
  }

  const visibleBanners = banners.filter(
    (banner) => !dismissedBanners.has(banner.id),
  );

  if (visibleBanners.length === 0) {
    return null;
  }

  return (
    <div ref={containerRef} className="sticky top-0 z-[10001] w-full">
      {visibleBanners.map((banner) => {
        const styles = getBannerStyles(banner.banner_type);
        const Icon = styles.icon;

        return (
          <div
            key={banner.id}
            className={`${styles.bg} ${styles.border} border-b`}
          >
            <div className="px-4 sm:px-6 lg:px-8 py-4">
              <div className="flex items-center gap-4 relative">
                <div className="flex items-center gap-3 flex-1">
                  <Icon
                    className={`h-6 w-6 flex-shrink-0 ${styles.iconColor}`}
                  />
                  <div
                    className={`text-sm sm:text-base font-medium ${styles.text}`}
                  >
                    <span className="font-bold">{banner.title}</span>:{' '}
                    <span className="inline">
                      <ReactMarkdown
                        components={{
                          p: ({ children }) => <span>{children}</span>,
                          a: ({ href, children }) => (
                            <a
                              href={href}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="underline font-semibold hover:opacity-80"
                            >
                              {children}
                            </a>
                          ),
                        }}
                      >
                        {banner.message}
                      </ReactMarkdown>
                    </span>
                  </div>
                </div>
                <button
                  onClick={() => dismissBanner(banner.id)}
                  className={`flex-shrink-0 ${styles.text} hover:opacity-70 transition-opacity ml-4`}
                  aria-label="Dismiss banner"
                >
                  <XMarkIcon className="h-6 w-6" />
                </button>
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}

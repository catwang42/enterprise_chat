import {
  XCircleIcon,
  ExclamationTriangleIcon,
  InformationCircleIcon,
} from '@heroicons/react/24/outline';

/**
 * Banner type definition
 */
export type BannerType = 'info' | 'warning' | 'error';

/**
 * Banner styling configuration
 */
export interface BannerStyles {
  bg: string;
  border: string;
  text: string;
  icon: typeof InformationCircleIcon;
  iconColor: string;
}

/**
 * Get styling configuration for a banner based on its type
 * Centralized function used by both MessageBanner component and admin page preview
 */
export function getBannerStyles(type: BannerType): BannerStyles {
  switch (type) {
    case 'error':
      return {
        bg: 'bg-red-100 dark:bg-red-800/80',
        border: 'border-red-300 dark:border-red-600',
        text: 'text-red-900 dark:text-red-50',
        icon: XCircleIcon,
        iconColor: 'text-red-700 dark:text-red-300',
      };
    case 'warning':
      return {
        bg: 'bg-yellow-100 dark:bg-yellow-800/80',
        border: 'border-yellow-300 dark:border-yellow-600',
        text: 'text-yellow-900 dark:text-yellow-50',
        icon: ExclamationTriangleIcon,
        iconColor: 'text-yellow-700 dark:text-yellow-300',
      };
    case 'info':
    default:
      return {
        bg: 'bg-blue-100 dark:bg-blue-800/80',
        border: 'border-blue-300 dark:border-blue-600',
        text: 'text-blue-900 dark:text-blue-50',
        icon: InformationCircleIcon,
        iconColor: 'text-blue-700 dark:text-blue-300',
      };
  }
}

/**
 * SessionStorage key for dismissed banners
 */
const DISMISSED_BANNERS_KEY = 'dismissed_banners';

/**
 * Load dismissed banner IDs from sessionStorage
 * @returns Set of dismissed banner IDs
 */
export function getDismissedBanners(): Set<number> {
  try {
    const stored = sessionStorage.getItem(DISMISSED_BANNERS_KEY);
    if (stored) {
      const dismissedIds = JSON.parse(stored);
      return new Set(dismissedIds);
    }
  } catch (error) {
    // eslint-disable-next-line no-console
    console.error('Failed to load dismissed banners:', error);
  }
  return new Set();
}

/**
 * Save dismissed banner IDs to sessionStorage
 * @param dismissedBanners Set of banner IDs to save
 */
export function saveDismissedBanners(dismissedBanners: Set<number>): void {
  try {
    sessionStorage.setItem(
      DISMISSED_BANNERS_KEY,
      JSON.stringify(Array.from(dismissedBanners)),
    );
  } catch (error) {
    // eslint-disable-next-line no-console
    console.error('Failed to save dismissed banners:', error);
  }
}

/**
 * Clear all dismissed banners from sessionStorage
 * Used when user logs out or session expires
 */
export function clearDismissedBanners(): void {
  try {
    sessionStorage.removeItem(DISMISSED_BANNERS_KEY);
  } catch (error) {
    // eslint-disable-next-line no-console
    console.warn('Failed to clear dismissed banners:', error);
  }
}

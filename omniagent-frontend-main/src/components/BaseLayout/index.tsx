import { ReactNode, CSSProperties } from 'react';
import MessageBanner from '@components/MessageBanner';
import NavigationHeader from '@components/NavigationHeader';

interface BaseLayoutProps {
  /**
   * Content to render below the navigation header
   */
  children: ReactNode;

  /**
   * Whether to include the navigation header (default: true)
   */
  includeHeader?: boolean;

  /**
   * Additional CSS classes for the outer wrapper
   */
  wrapperClassName?: string;

  /**
   * Additional CSS classes for the content container
   */
  containerClassName?: string;

  /**
   * Container height behavior
   * - 'fixed': Sets both min and max height (for scrollable content inside)
   * - 'min-only': Sets only min height (content can grow beyond viewport)
   * Default: 'fixed'
   */
  heightBehavior?: 'fixed' | 'min-only';
}

/**
 * Hook that returns height styles accounting for banner and header
 * Use this when building custom layouts that need banner-aware height calculations
 *
 * @param heightBehavior - Whether to use fixed height or min-only
 * @returns CSSProperties object with height calculations
 *
 * @example
 * ```tsx
 * const heightStyles = useLayoutWithBannerHeight('fixed');
 * return <div style={heightStyles}>Content</div>
 * ```
 */
export function useLayoutWithBannerHeight(
  heightBehavior: 'fixed' | 'min-only' = 'fixed'
): CSSProperties {
  const minHeight = 'calc(100vh - 4rem - var(--message-banner-height, 0px))';
  const maxHeight = 'calc(100vh - 4rem - var(--message-banner-height, 0px))';

  if (heightBehavior === 'fixed') {
    return { minHeight, maxHeight };
  }
  return { minHeight };
}

/**
 * Base layout component that provides:
 * - MessageBanner at the top
 * - NavigationHeader with proper positioning
 * - Content container with automatic height adjustments for banner
 *
 * Use this as a wrapper for layouts that need banner support.
 *
 * @example Simple usage:
 * ```tsx
 * <BaseLayout>
 *   <YourContent />
 * </BaseLayout>
 * ```
 *
 * @example With custom styling:
 * ```tsx
 * <BaseLayout
 *   wrapperClassName="bg-gradient-to-br from-gray-50 to-gray-100"
 *   containerClassName="container mx-auto"
 *   heightBehavior="min-only"
 * >
 *   <YourContent />
 * </BaseLayout>
 * ```
 *
 * @example Build your own layout with the hook:
 * ```tsx
 * function CustomLayout() {
 *   const heightStyles = useLayoutWithBannerHeight('fixed');
 *   return (
 *     <div className="custom-wrapper">
 *       <MessageBanner />
 *       <NavigationHeader />
 *       <div className="custom-container" style={heightStyles}>
 *         <YourContent />
 *       </div>
 *     </div>
 *   );
 * }
 * ```
 */
export default function BaseLayout({
  children,
  includeHeader = true,
  wrapperClassName = '',
  containerClassName = '',
  heightBehavior = 'fixed',
}: BaseLayoutProps) {
  const heightStyles = useLayoutWithBannerHeight(heightBehavior);

  return (
    <div className={wrapperClassName}>
      <MessageBanner />
      {includeHeader && <NavigationHeader />}
      <div className={containerClassName} style={heightStyles}>
        {children}
      </div>
    </div>
  );
}

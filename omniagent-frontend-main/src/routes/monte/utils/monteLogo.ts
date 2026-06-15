import { useTheme } from '../../../context/ThemeContext';

/** Opaque-background wordmarks: use light asset on light UI, dark asset on dark UI. */
export const MONTE_LOGO_LIGHT = '/images/monte_logo_light.png';
export const MONTE_LOGO_DARK = '/images/monte_logo_dark.png';

export function monteLogoSrcForTheme(theme: 'light' | 'dark'): string {
  return theme === 'dark' ? MONTE_LOGO_DARK : MONTE_LOGO_LIGHT;
}

export function useMonteLogoSrc(): string {
  const { theme } = useTheme();
  return monteLogoSrcForTheme(theme);
}

export type MarketingAiTheme = 'light' | 'dark';

/** Ant Design `colorPrimary` tuned for contrast on light vs dark surfaces */
export function marketingAiColorPrimary(theme: MarketingAiTheme): string {
  return theme === 'dark' ? '#a78bfa' : '#1F0050';
}

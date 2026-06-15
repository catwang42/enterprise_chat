/** Canonical status color map used across reconciliation UI components. */
export const STATUS_COLORS: Record<string, string> = {
  'Missing in Source A': '#fa8c16',
  'Missing in Source B': '#f5222d',
  'Missing in GDL': '#fa8c16',
  'Missing in BIP': '#f5222d',
  'Data Mismatch': '#ff4d4f',
  'Amount Mismatch': '#ff4d4f',
  'Within Tolerance': '#1890ff',
  'Match': '#52c41a',
};

/** Priority order for sorting: critical issues first, matches last. */
export const STATUS_PRIORITY: Record<string, number> = {
  'Missing in Source A': 0,
  'Missing in GDL': 0,
  'Missing in Source B': 0,
  'Missing in BIP': 0,
  'Data Mismatch': 1,
  'Amount Mismatch': 1,
  'Within Tolerance': 2,
  'Match': 3,
};

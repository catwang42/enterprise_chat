/**
 * Shared types for the Top40 Scorecard feature.
 * Kept here to avoid circular imports between MetricsTable and MonthlyActualsRow.
 */

export interface DimensionActual {
  /** Display label matching actualFormatted lines, e.g. "PAX Food" */
  label: string;
  /** Raw numeric value for MoM delta computation */
  rawValue: number;
  /** Formatted string for display, e.g. "13.72" */
  formatted: string;
}

export interface MonthlyActual {
  period: string;            // 'YYYY-MM'
  expectedValue: number | null;
  expectedFormatted: string;
  actualValue: number | null;
  actualFormatted: string;
  /**
   * Structured per-dimension values for multi-dimension metrics (Path A).
   * null for single-URL metrics (Path B).
   * Used for per-dimension MoM computation — match by label across periods.
   */
  dimensionActuals?: DimensionActual[] | null;
  /**
   * Per-URL dimension actuals when multiple Midas URLs are enabled.
   * Contains separate dimension data for primary and secondary URLs.
   */
  dimensionActualsPerUrl?: {
    primary?: DimensionActual[];
    secondary?: DimensionActual[];
  } | null;
  /** Not included in backend response — defaults to false in transformInitiative */
  isLive?: boolean;
  source: 'midas' | 'manual';
  updatedAt: string;
}

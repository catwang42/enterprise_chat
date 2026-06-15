export interface ReconConfig {
  reportName: string;
  sourceA: SourceConfig;
  sourceB: SourceConfig;
  tolerance?: number;
  standardizeKeys?: boolean;
  standardizeDates?: boolean;
  columnMappings?: ColumnMapping[];
}

export interface ColumnMapping {
  sourceACol: string;
  sourceBCol: string | null; // null = unmatched
  confidence: number;
  isJoinKey: boolean;
  isEnabled: boolean;
  isAmount?: boolean; // New: identifies numeric columns for variance calculation
  isSummary?: boolean; // New: identifies column for macro-level grouping
}

export interface SourceConfig {
  name: string;
  joinKeys: string[]; // Column names to use as composite key
  amountCol: string; // Column name for the amount to compare
  summaryCol: string; // Column name for macro-level grouping
}

export interface MacroVariance {
  summaryLevel: string;
  sourceATotal: number;
  sourceBTotal: number;
  variance: number;
  // Per-amount-column breakdown when multiple Amount columns are selected
  amountTotalsA?: Record<string, number>;
  amountTotalsB?: Record<string, number>;
  amountVariances?: Record<string, number>;
}

export interface MicroVariance {
  concatKey: string;
  summaryLevel?: string;
  sourceAAmount: number;
  sourceBAmount: number;
  variance: number;
  statusReason:
    | 'Match'
    | 'Missing in Source A'
    | 'Missing in Source B'
    | 'Amount Mismatch'
    | 'Within Tolerance'
    | 'Missing in GDL'
    | 'Missing in BIP'
    | 'Data Mismatch';
  originalKeys?: Record<string, string>; // Original key values for display
  standardizedKeys?: Record<string, string>; // Standardized key values (after date/key normalization)
  mismatchedFields?: string[]; // List of fields that don't match between sources
  fieldVariances?: Record<string, number>; // New: per-field numeric deltas
  sourceWithData?: 'A' | 'B'; // Track which source actually has the data (for Missing In scenarios)
  sourceAValues?: Record<string, unknown>; // Full row values from Source A
  sourceBValues?: Record<string, unknown>; // Full row values from Source B
}

export interface ReconResult {
  reportName: string;
  macroVariances: MacroVariance[];
  microVariances: MicroVariance[];
  summary: {
    totalRowsA: number;
    totalRowsB: number;
    matchedRows: number;
    varianceCount: number;
    totalVarianceAmount: number;
    topVariance: number;
    withinToleranceCount: number;
    missingInA: number;
    missingInB: number;
    amountMismatches: number;
  };
  /** When this reconciliation run was executed */
  runAt: Date;
  /** Original filename of Source A */
  sourceAFileName: string;
  /** Original filename of Source B */
  sourceBFileName: string;
  /** Row count of Source A at time of run */
  sourceARowCount: number;
  /** Row count of Source B at time of run */
  sourceBRowCount: number;
  /** File size of Source A in bytes */
  sourceAFileSize: number;
  /** File size of Source B in bytes */
  sourceBFileSize: number;
}

export interface ParsedData {
  /**
   * Preview rows only (max 5). No longer contains all rows.
   * Use rowCount for the total row count.
   */
  data: Record<string, unknown>[];
  headers: string[];
  reportName?: string; // extracted report name from file content
  fileName?: string; // original file name
  metadata?: Record<string, unknown>; // additional metadata (e.g., title row)

  /** Total row count — populated without loading all rows into memory */
  rowCount?: number;

  /**
   * Raw File reference for direct DuckDB ingestion.
   * - CSV: original File (or slice from bipByteOffset if BIP title detected)
   * - Excel: CSV File reconstructed from XLSX parse
   * - Parquet: original File
   */
  rawFile?: File;

  /** File format detected during parse */
  fileType?: 'csv' | 'excel' | 'parquet';
}

export interface VarianceFilters {
  statuses: string[];
  minVariance: number | null;
  maxVariance: number | null;
  searchTerm: string;
  sortBy: 'variance-desc' | 'variance-asc' | 'type';
  groupBy: 'type' | 'flat';
}

export type AggregationType = 'sum' | 'avg' | 'min' | 'max' | 'count';

export interface AggregationField {
  name: string; // Column name to aggregate (e.g., "amount", "qty")
  type: AggregationType; // How to aggregate it
  label: string; // Display label
}

export interface AggregationConfig {
  fields: AggregationField[]; // Fields to aggregate
  groupBy: 'none' | 'type' | 'summaryLevel' | 'amountBucket' | 'customColumn';
  customGroupColumn?: string; // For groupBy='customColumn'
  bucketSize?: number; // For groupBy='amountBucket'
}

export interface AggregatedRow {
  groupKey: string;
  groupLabel: string;
  count: number;
  aggregations: Record<string, number>; // { fieldName: aggregatedValue }
  records: MicroVariance[];
  percentage?: number;
}

export interface AggregationResult {
  config: AggregationConfig;
  rows: AggregatedRow[];
  totals: Record<string, number>; // Grand totals for each aggregation field
}

/** Pagination state for the micro (row-by-row) results from DuckDB-WASM engine  */
export interface ReconCursor {
  /** Total rows matching current filter (or all rows when no filter is active). */
  totalCount: number;
  /** Unfiltered total — set once per run and never changes when filters are applied. */
  rawTotalCount: number;
  loadedCount: number;
  hasMore: boolean;
  pageSize: number;
  /** Rows trimmed from the front of the in-memory buffer to keep memory bounded.
   *  loadedCount - droppedCount = rows currently in result.microVariances. */
  droppedCount?: number;
}

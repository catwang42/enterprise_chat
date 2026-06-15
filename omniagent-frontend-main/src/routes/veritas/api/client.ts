import api from '@helpers/apiHelper';
import type { ReconConfig, ReconResult } from '../types';

export interface TrackValidationRunRequest {
  report_name: string;
  source_a_file_name: string;
  source_b_file_name: string;
  source_a_row_count: number;
  source_b_row_count: number;
  source_a_file_size: number;
  source_b_file_size: number;
  column_mapping_count: number;
  tolerance?: number;
  standardize_keys: boolean;
  standardize_dates: boolean;
  run_at: string;
  summary: {
    total_rows_a: number;
    total_rows_b: number;
    matched_rows: number;
    variance_count: number;
    total_variance_amount: number;
    missing_in_a: number;
    missing_in_b: number;
    amount_mismatches: number;
    within_tolerance_count: number;
  };
}

export interface TrackValidationRunResponse {
  id: string;
  user_id: string;
  report_name: string;
  run_at: string;
  created_at: string;
}

/**
 * Fire-and-forget: persists a completed validation run to the analytics-portal
 * DB for usage analytics. Errors are logged but never surfaced to the user.
 */
export async function trackValidationRun(
  result: ReconResult,
  config: ReconConfig,
): Promise<void> {
  const body: TrackValidationRunRequest = {
    report_name: result.reportName,
    source_a_file_name: result.sourceAFileName,
    source_b_file_name: result.sourceBFileName,
    source_a_row_count: result.sourceARowCount,
    source_b_row_count: result.sourceBRowCount,
    source_a_file_size: result.sourceAFileSize,
    source_b_file_size: result.sourceBFileSize,
    column_mapping_count: config.columnMappings?.length ?? 0,
    tolerance: config.tolerance,
    standardize_keys: config.standardizeKeys ?? false,
    standardize_dates: config.standardizeDates ?? false,
    run_at: result.runAt.toISOString(),
    summary: {
      total_rows_a: result.summary.totalRowsA,
      total_rows_b: result.summary.totalRowsB,
      matched_rows: result.summary.matchedRows,
      variance_count: result.summary.varianceCount,
      total_variance_amount: result.summary.totalVarianceAmount,
      missing_in_a: result.summary.missingInA,
      missing_in_b: result.summary.missingInB,
      amount_mismatches: result.summary.amountMismatches,
      within_tolerance_count: result.summary.withinToleranceCount,
    },
  };

  try {
    await api.post<TrackValidationRunResponse>('/api/veritas/runs', body);
  } catch (err) {
    console.warn('[veritas] Failed to track validation run:', err);
  }
}

import {
  ReconConfig,
  MacroVariance,
  MicroVariance,
  ReconResult,
  ParsedData,
} from '../types';

/**
 * Standardizes a key value by:
 * - Trimming whitespace
 * - Converting to lowercase
 * - Standardizing dates to YYYY-MM-DD (optional, controlled by config)
 */
export function standardizeKey(
  value: string,
  standardize: boolean = true,
  standardizeDates: boolean = false,
): string {
  if (!standardize && !standardizeDates) return value;

  let standardized = String(value || '').trim();

  // Date standardization
  if (standardizeDates) {
    // Try to parse as date if it looks like one
    // Handle space-separated timestamps: "2025-12-01 00:00:00.000" or "2025-12-01 09:35:03"
    if (/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}/.test(standardized)) {
      [standardized] = standardized.split(' ');
      // Handle ISO strings with time/offset (e.g., 2025-11-30T00:00:00.000+00:00)
    } else if (standardized.includes('T')) {
      const [datePart] = standardized.split('T');
      if (/^\d{4}-\d{2}-\d{2}$/.test(datePart)) {
        standardized = datePart;
      }
    } else {
      // Check for MM/DD/YYYY or DD/MM/YYYY or YYYY-MM-DD
      const date = new Date(standardized);
      if (
        !Number.isNaN(date.getTime()) &&
        (standardized.includes('/') ||
          standardized.includes('-') ||
          /^[A-Z]{3}/i.test(standardized))
      ) {
        const yyyy = date.getFullYear();
        const mm = String(date.getMonth() + 1).padStart(2, '0');
        const dd = String(date.getDate()).padStart(2, '0');
        standardized = `${yyyy}-${mm}-${dd}`;
      }
    }
  }

  if (standardize) {
    // ONLY lowercase and trim if it's NOT a standardized date
    // or if we want to ensure the date string is also clean.
    // But we must be careful not to strip leading zeros from date parts like "01"
    if (/^\d{4}-\d{2}-\d{2}$/.test(standardized)) {
      standardized = standardized.trim(); // Just trim, don't remove leading zeros
    } else {
      standardized = standardized.toLowerCase();
    }

    // Normalize float-formatted integer IDs: "513808.0" → "513808", "981000.00" → "981000"
    // Only applies when the entire string is numeric (no letters, no leading zeros that matter)
    const withoutTrailingZeros = standardized.replace(/\.0+$/, '');
    if (
      withoutTrailingZeros !== standardized &&
      !Number.isNaN(Number(standardized)) &&
      !Number.isNaN(Number(withoutTrailingZeros))
    ) {
      standardized = withoutTrailingZeros;
    }
  }

  return standardized;
}

/**
 * Parses a numeric string, handling commas and other formatting
 */
function parseNumeric(value: unknown): number {
  if (value === null || value === undefined || value === '') return 0;
  if (typeof value === 'number') return value;
  const cleaned = String(value).replace(/,/g, '').trim();
  const parsed = parseFloat(cleaned);
  return Number.isNaN(parsed) ? 0 : parsed;
}

/**
 * Creates a composite key from multiple column values
 */
function createCompositeKey(
  row: Record<string, unknown>,
  keyColumns: string[],
  standardize: boolean = true,
  standardizeDates: boolean = false,
): string {
  return keyColumns
    .map((col) =>
      standardizeKey(String(row[col] || ''), standardize, standardizeDates),
    )
    .join('|'); // Use pipe as separator to avoid issues with dashes in values
}

function buildSummaryKey(
  row: Record<string, unknown>,
  columns: string[],
  standardize: boolean,
  standardizeDates: boolean,
): string {
  if (!columns || columns.length === 0) return 'Unknown';
  const segments = columns.map((col) =>
    standardizeKey(String(row[col] || ''), standardize, standardizeDates),
  );
  const joined = segments.join('|');
  return joined || 'Unknown';
}

function buildSummaryLabel(
  row: Record<string, unknown>,
  columns: string[],
): string {
  if (!columns || columns.length === 0) return 'Unknown';
  const segments = columns.map((col) => String(row[col] || '').trim());
  const joined = segments.filter((seg) => seg !== '').join(' | ');
  return joined || 'Unknown';
}

/**
 * Main reconciliation engine
 */
export function runReconciliation(
  dataA: ParsedData,
  dataB: ParsedData,
  config: ReconConfig,
): ReconResult {
  const {
    columnMappings = [],
    tolerance = 0,
    standardizeKeys = true,
    standardizeDates = false,
    sourceA,
    sourceB,
  } = config;

  const enabledMappings = columnMappings.filter(
    (m) => m.isEnabled && m.sourceBCol,
  );
  const joinKeyMappings = enabledMappings.filter((m) => m.isJoinKey);
  const compareMappings = enabledMappings.filter((m) => !m.isJoinKey);

  // Identify amount columns (multi-select supported) and summary/group-by column(s)
  const amountMappings = enabledMappings.filter((m) => m.isAmount);
  const summaryPairs = enabledMappings
    .filter((m) => m.isSummary)
    .map((m) => ({ colA: m.sourceACol, colB: m.sourceBCol as string }));

  // All selected Amount column pairs; fall back to config or first compare mapping
  const amountPairs: { colA: string; colB: string }[] =
    amountMappings.length > 0
      ? amountMappings.map((m) => ({
          colA: m.sourceACol,
          colB: m.sourceBCol as string,
        }))
      : sourceA.amountCol
        ? [{ colA: sourceA.amountCol, colB: sourceB.amountCol }]
        : compareMappings.length > 0
          ? [
              {
                colA: compareMappings[0].sourceACol,
                colB: compareMappings[0].sourceBCol as string,
              },
            ]
          : [];

  // Primary amount (first selected) for backward-compatible single-value variance
  const amountColA = amountPairs[0]?.colA || '';
  const amountColB = amountPairs[0]?.colB || '';

  // If no summary columns explicitly selected, fall back to config or all join keys
  if (summaryPairs.length === 0) {
    if (sourceA.summaryCol && sourceB.summaryCol) {
      // Handle potential multi-column summary from legacy config string
      const colsA = sourceA.summaryCol.split(' | ');
      const colsB = sourceB.summaryCol.split(' | ');
      colsA.forEach((colA, idx) => {
        if (colA) {
          summaryPairs.push({ colA, colB: colsB[idx] || colA });
        }
      });
    }
  }

  if (summaryPairs.length === 0 && joinKeyMappings.length > 0) {
    joinKeyMappings.forEach((m) => {
      summaryPairs.push({
        colA: m.sourceACol,
        colB: m.sourceBCol as string,
      });
    });
  }

  const summaryColsA = summaryPairs.map((pair) => pair.colA);
  const summaryColsB = summaryPairs.map((pair) => pair.colB);

  // CRITICAL: Ensure summaryCols only contains unique columns to avoid duplicate labels
  const uniqueSummaryColsA = Array.from(new Set(summaryColsA));
  const uniqueSummaryColsB = Array.from(new Set(summaryColsB));

  const summaryLabelMap = new Map<string, string>();

  // ==========================================
  // PHASE 1: MACRO COMPARE (Summary Level)
  // ==========================================
  // Per-group totals for each amount column pair
  // Structure: Map<groupKey, Map<colLabel, { a: number, b: number }>>
  // perColTotals: Map<groupKey, Map<colLabel (always BIP/colA name), { a, b }>>
  // Using colA as the shared label ensures both sides are stored/retrieved under the same key
  // even when Source B uses different casing (e.g. entered_dr vs ENTERED_DR).
  const perColTotals = new Map<string, Map<string, { a: number; b: number }>>();

  const accumulateTotals = (
    row: Record<string, unknown>,
    col: string,
    side: 'a' | 'b',
    groupKey: string,
    label: string,
  ) => {
    if (!perColTotals.has(groupKey)) perColTotals.set(groupKey, new Map());
    const groupMap = perColTotals.get(groupKey)!;
    if (!groupMap.has(label)) groupMap.set(label, { a: 0, b: 0 });
    const entry = groupMap.get(label)!;
    entry[side] += parseNumeric(row[col]);
  };

  const summaryA = new Map<string, number>();
  const summaryB = new Map<string, number>();
  const setSummaryLabel = (key: string, label: string) => {
    const existing = summaryLabelMap.get(key);
    if (!existing || existing === 'Unknown') {
      summaryLabelMap.set(key, label);
    }
  };

  dataA.data.forEach((row) => {
    const key = buildSummaryKey(
      row,
      uniqueSummaryColsA,
      standardizeKeys,
      standardizeDates,
    );
    const label = buildSummaryLabel(row, uniqueSummaryColsA);
    setSummaryLabel(key, label);
    summaryA.set(key, (summaryA.get(key) || 0) + parseNumeric(row[amountColA]));
    amountPairs.forEach((p) => accumulateTotals(row, p.colA, 'a', key, p.colA));
  });

  dataB.data.forEach((row) => {
    const key = buildSummaryKey(
      row,
      uniqueSummaryColsB,
      standardizeKeys,
      standardizeDates,
    );
    const label = buildSummaryLabel(row, uniqueSummaryColsB);
    setSummaryLabel(key, label);
    summaryB.set(key, (summaryB.get(key) || 0) + parseNumeric(row[amountColB]));
    amountPairs.forEach((p) => accumulateTotals(row, p.colB, 'b', key, p.colA));
  });

  const allSummaryKeys = new Set([...summaryA.keys(), ...summaryB.keys()]);
  const macroVariances: MacroVariance[] = [];

  allSummaryKeys.forEach((key) => {
    const totalA = summaryA.get(key) || 0;
    const totalB = summaryB.get(key) || 0;
    const variance = totalA - totalB;

    // Build per-column breakdown (keyed by Source A column name for display)
    const amountTotalsA: Record<string, number> = {};
    const amountTotalsB: Record<string, number> = {};
    const amountVariances: Record<string, number> = {};
    const groupMap = perColTotals.get(key);
    amountPairs.forEach((p) => {
      const entry = groupMap?.get(p.colA) || { a: 0, b: 0 };
      amountTotalsA[p.colA] = entry.a;
      amountTotalsB[p.colA] = entry.b;
      amountVariances[p.colA] = entry.a - entry.b;
    });

    const displayLabel = summaryLabelMap.get(key) || key;
    macroVariances.push({
      summaryLevel: displayLabel,
      sourceATotal: totalA,
      sourceBTotal: totalB,
      variance,
      amountTotalsA,
      amountTotalsB,
      amountVariances,
    });
  });

  const sourceAJoinCols =
    joinKeyMappings.length > 0
      ? joinKeyMappings.map((m) => m.sourceACol)
      : sourceA.joinKeys;
  const sourceBJoinCols =
    joinKeyMappings.length > 0
      ? joinKeyMappings.map((m) => m.sourceBCol as string)
      : sourceB.joinKeys;

  // ==========================================
  // PHASE 2: MICRO COMPARE (Row Level)
  // ==========================================

  // Group rows by composite key to handle duplicates
  const keyedA = new Map<string, Record<string, unknown>[]>();
  const keyedB = new Map<string, Record<string, unknown>[]>();

  dataA.data.forEach((row) => {
    const key = createCompositeKey(
      row,
      sourceAJoinCols,
      standardizeKeys,
      standardizeDates,
    );
    if (!keyedA.has(key)) keyedA.set(key, []);
    keyedA.get(key)!.push(row);
  });

  dataB.data.forEach((row) => {
    const key = createCompositeKey(
      row,
      sourceBJoinCols,
      standardizeKeys,
      standardizeDates,
    );
    if (!keyedB.has(key)) keyedB.set(key, []);
    keyedB.get(key)!.push(row);
  });

  const allKeys = new Set([...keyedA.keys(), ...keyedB.keys()]);
  const microVariances: MicroVariance[] = [];

  let matchedRows = 0;
  let withinToleranceCount = 0;
  let missingInA = 0;
  let missingInB = 0;
  let amountMismatches = 0;

  allKeys.forEach((key) => {
    const rowsA = keyedA.get(key) || [];
    const rowsB = keyedB.get(key) || [];

    // Simple 1:1 matching within the same key group
    const maxLen = Math.max(rowsA.length, rowsB.length);

    for (let i = 0; i < maxLen; i += 1) {
      const rowA = rowsA[i];
      const rowB = rowsB[i];

      if (rowA && rowB) {
        // Both exist - compare fields
        const mismatchedFields: string[] = [];
        const fieldVariances: Record<string, number> = {};
        let hasMismatch = false;
        const summaryKeyA = buildSummaryKey(
          rowA,
          uniqueSummaryColsA,
          standardizeKeys,
          standardizeDates,
        );
        const summaryLabelA =
          summaryLabelMap.get(summaryKeyA) ||
          buildSummaryLabel(rowA, uniqueSummaryColsA);
        const summaryKeyB = buildSummaryKey(
          rowB,
          uniqueSummaryColsB,
          standardizeKeys,
          standardizeDates,
        );
        const summaryLabelB =
          summaryLabelMap.get(summaryKeyB) ||
          buildSummaryLabel(rowB, uniqueSummaryColsB);
        const summaryLevelLabel =
          summaryLabelA !== 'Unknown' ? summaryLabelA : summaryLabelB;

        // If we have explicit column mappings, use them
        if (compareMappings.length > 0) {
          compareMappings.forEach((m) => {
            const valA = rowA[m.sourceACol];
            const valB = rowB[m.sourceBCol!];

            const stdA = standardizeKey(
              String(valA || ''),
              standardizeKeys,
              standardizeDates,
            );
            const stdB = standardizeKey(
              String(valB || ''),
              standardizeKeys,
              standardizeDates,
            );

            if (stdA !== stdB) {
              mismatchedFields.push(m.sourceACol);
              hasMismatch = true;

              // If numeric, calculate variance
              const numA = parseNumeric(valA);
              const numB = parseNumeric(valB);
              if (!Number.isNaN(numA) && !Number.isNaN(numB)) {
                fieldVariances[m.sourceACol] = numA - numB;
              }
            }
          });
        } else {
          // Legacy mode: just compare amountCol
          const amtA = parseNumeric(rowA[amountColA]);
          const amtB = parseNumeric(rowB[amountColB]);
          if (Math.abs(amtA - amtB) > tolerance) {
            hasMismatch = true;
            mismatchedFields.push(amountColA);
          }
        }

        const amtA = parseNumeric(rowA[amountColA]);
        const amtB = parseNumeric(rowB[amountColB]);

        // Compute variance across ALL selected amount column pairs so that a difference
        // in any amount column (e.g. NET_ACCOUNTED) is captured even when the primary
        // amount column (e.g. ENTERED_DR) matches.
        const totalAmountVariance =
          amountPairs.length > 0
            ? amountPairs.reduce(
                (sum, p) =>
                  sum +
                  (parseNumeric(rowA[p.colA]) - parseNumeric(rowB[p.colB])),
                0,
              )
            : amtA - amtB;

        // Fall back to sum of all numeric field variances when no Amount col is configured
        const variance =
          Math.abs(totalAmountVariance) > 0.001
            ? totalAmountVariance
            : Object.values(fieldVariances).reduce((s, v) => s + v, 0);

        if (!hasMismatch && Math.abs(variance) <= tolerance) {
          matchedRows += 1;
          const isWithinTolerance = tolerance > 0 && Math.abs(variance) > 0;
          if (isWithinTolerance) withinToleranceCount += 1;
          microVariances.push({
            concatKey: key,
            summaryLevel: summaryLevelLabel,
            sourceAAmount: amtA,
            sourceBAmount: amtB,
            variance,
            statusReason: isWithinTolerance ? 'Within Tolerance' : 'Match',
            originalKeys: rowA as Record<string, string>,
            mismatchedFields: [],
            fieldVariances: {},
            sourceAValues: rowA,
            sourceBValues: rowB,
          });
        } else {
          amountMismatches += 1;
          microVariances.push({
            concatKey: key,
            summaryLevel: summaryLevelLabel,
            sourceAAmount: amtA,
            sourceBAmount: amtB,
            variance,
            statusReason:
              compareMappings.length > 0 ? 'Data Mismatch' : 'Amount Mismatch',
            originalKeys: rowA as Record<string, string>,
            mismatchedFields,
            fieldVariances,
            sourceAValues: rowA,
            sourceBValues: rowB,
          });
        }
      } else if (rowA) {
        // Only in A
        missingInB += 1;
        const summaryKeyA = buildSummaryKey(
          rowA,
          uniqueSummaryColsA,
          standardizeKeys,
          standardizeDates,
        );
        const summaryLabelA =
          summaryLabelMap.get(summaryKeyA) ||
          buildSummaryLabel(rowA, uniqueSummaryColsA);
        microVariances.push({
          concatKey: key,
          summaryLevel: summaryLabelA,
          sourceAAmount: parseNumeric(rowA[amountColA]),
          sourceBAmount: 0,
          variance: parseNumeric(rowA[amountColA]),
          statusReason: 'Missing in Source B',
          originalKeys: rowA as Record<string, string>,
          sourceWithData: 'A',
          sourceAValues: rowA,
        });
      } else if (rowB) {
        // Only in B
        missingInA += 1;
        const summaryKeyB = buildSummaryKey(
          rowB,
          uniqueSummaryColsB,
          standardizeKeys,
          standardizeDates,
        );
        const summaryLabelB =
          summaryLabelMap.get(summaryKeyB) ||
          buildSummaryLabel(rowB, uniqueSummaryColsB);
        microVariances.push({
          concatKey: key,
          summaryLevel: summaryLabelB,
          sourceAAmount: 0,
          sourceBAmount: parseNumeric(rowB[amountColB]),
          variance: -parseNumeric(rowB[amountColB]),
          statusReason: 'Missing in Source A',
          originalKeys: rowB as Record<string, string>,
          sourceWithData: 'B',
          sourceBValues: rowB,
        });
      }
    }
  });

  return {
    reportName: config.reportName,
    macroVariances,
    microVariances,
    summary: {
      totalRowsA: dataA.data.length,
      totalRowsB: dataB.data.length,
      matchedRows,
      varianceCount: microVariances.length,
      withinToleranceCount,
      missingInA,
      missingInB,
      amountMismatches,
      totalVarianceAmount: microVariances.reduce(
        (sum, v) => sum + Math.abs(v.variance),
        0,
      ),
      topVariance: microVariances.reduce(
        (max, v) => Math.max(max, Math.abs(v.variance)),
        0,
      ),
    },
    runAt: new Date(),
    sourceAFileName:
      dataA.fileName ?? dataA.rawFile?.name ?? config.sourceA.name,
    sourceBFileName:
      dataB.fileName ?? dataB.rawFile?.name ?? config.sourceB.name,
    sourceARowCount: dataA.rowCount ?? dataA.data.length,
    sourceBRowCount: dataB.rowCount ?? dataB.data.length,
    sourceAFileSize: dataA.rawFile?.size ?? 0,
    sourceBFileSize: dataB.rawFile?.size ?? 0,
  };
}

/**
 * Legacy wrapper for compatibility if needed, but runReconciliation now handles both.
 */
export function runHashReconciliation(
  dataA: ParsedData,
  dataB: ParsedData,
  config: ReconConfig,
): ReconResult {
  return runReconciliation(dataA, dataB, config);
}

/**
 * Export macro variances to CSV
 */
export function exportMacroToCSV(
  macroVariances: MacroVariance[],
  sourceAName: string,
  sourceBName: string,
  summaryColName?: string,
): string {
  if (macroVariances.length === 0) return '';

  const groupHeader = summaryColName || 'Summary Level';

  // Detect if we have multi-amount breakdown
  const firstMacro = macroVariances[0];
  const amountCols = firstMacro.amountVariances
    ? Object.keys(firstMacro.amountVariances)
    : [];
  const isMultiAmount = amountCols.length > 1;

  if (isMultiAmount) {
    const headers = [groupHeader];
    amountCols.forEach((col) => {
      headers.push(`${col} (${sourceAName})`);
      headers.push(`${col} (${sourceBName})`);
      headers.push(`${col} Variance`);
    });

    const rows = macroVariances.map((v) => {
      const row = [v.summaryLevel];
      amountCols.forEach((col) => {
        row.push((v.amountTotalsA?.[col] ?? 0).toFixed(2));
        row.push((v.amountTotalsB?.[col] ?? 0).toFixed(2));
        row.push((v.amountVariances?.[col] ?? 0).toFixed(2));
      });
      return row;
    });

    // Add Grand Total row for multi-amount
    const grandTotalRow = ['Grand Total'];
    amountCols.forEach((col) => {
      const totalA = macroVariances.reduce(
        (sum, v) => sum + (v.amountTotalsA?.[col] ?? 0),
        0,
      );
      const totalB = macroVariances.reduce(
        (sum, v) => sum + (v.amountTotalsB?.[col] ?? 0),
        0,
      );
      grandTotalRow.push(totalA.toFixed(2));
      grandTotalRow.push(totalB.toFixed(2));
      grandTotalRow.push((totalA - totalB).toFixed(2));
    });
    rows.push(grandTotalRow);

    return [headers, ...rows].map((row) => row.join(',')).join('\n');
  }

  // Fallback for single amount or no breakdown
  const headers = [
    groupHeader,
    `${sourceAName} Total`,
    `${sourceBName} Total`,
    'Variance',
  ];
  const rows = macroVariances.map((v) => [
    v.summaryLevel,
    v.sourceATotal.toFixed(2),
    v.sourceBTotal.toFixed(2),
    v.variance.toFixed(2),
  ]);

  // Add Grand Total row for single amount
  const totalA = macroVariances.reduce((sum, v) => sum + v.sourceATotal, 0);
  const totalB = macroVariances.reduce((sum, v) => sum + v.sourceBTotal, 0);
  rows.push([
    'Grand Total',
    totalA.toFixed(2),
    totalB.toFixed(2),
    (totalA - totalB).toFixed(2),
  ]);

  return [headers, ...rows].map((row) => row.join(',')).join('\n');
}

/**
 * Export micro variances to CSV
 */
export function exportMicroToCSV(
  microVariances: MicroVariance[],
  sourceAName: string,
  sourceBName: string,
  keyNames: string[],
): string {
  if (microVariances.length === 0) return '';

  // 1. Identify all unique columns from Source A across all records
  // We use Source A as the primary schema for the export
  const allCols = new Set<string>();
  microVariances.forEach((v) => {
    if (v.sourceAValues) {
      Object.keys(v.sourceAValues).forEach((col) => allCols.add(col));
    }
  });

  // If no sourceAValues found, fall back to originalKeys or keyNames
  const dataCols = allCols.size > 0 ? Array.from(allCols) : keyNames;

  // 2. Define headers
  const headers = [
    'Status Reason',
    ...dataCols,
    `Variance (${sourceAName} vs ${sourceBName})`,
  ];

  // 3. Generate rows
  const rows = microVariances.map((v) => {
    const rowData: string[] = [];

    // Status
    rowData.push(v.statusReason);

    // Data columns (from Source A primarily, or Source B if A is missing)
    dataCols.forEach((col) => {
      const valA = v.sourceAValues?.[col];
      const valB = v.sourceBValues?.[col]; // Fallback to B if A is missing (e.g. Missing in Source A)

      const finalVal =
        valA !== undefined ? valA : valB !== undefined ? valB : '';
      rowData.push(String(finalVal).replace(/,/g, '')); // Remove commas to avoid CSV breakage
    });

    // Variance
    rowData.push(v.variance.toFixed(2));

    return rowData;
  });

  return [headers, ...rows].map((row) => row.join(',')).join('\n');
}

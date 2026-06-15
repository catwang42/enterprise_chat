import { DuckDBDataProtocol, type AsyncDuckDB, type AsyncDuckDBConnection } from '@duckdb/duckdb-wasm';
import { ReconConfig, MacroVariance, MicroVariance, ColumnMapping } from '../types';

/** Server-side filter options passed to DuckDB queries. */
export interface MicroFilters {
  /** Only rows whose statusReason is in this list. Empty/undefined = all statuses. */
  statuses?: string[];
  /** Case-insensitive text search across join key and value columns. */
  searchTerm?: string;
  minVariance?: number | null;
  maxVariance?: number | null;
  /** Row sort order. Defaults to 'type' (critical issues first, then |variance| desc). */
  sortBy?: 'variance-desc' | 'variance-asc' | 'type';
}

// Fixed table names for the current reconciliation run (one run at a time in this UI)
// Exported so the hook can reference them for Parquet early-ingest path
export const TABLE_A = 'recon_source_a';
export const TABLE_B = 'recon_source_b';

// ---------------------------------------------------------------------------
// SQL helpers
// ---------------------------------------------------------------------------

/** Double-quote a column or table identifier to avoid keyword conflicts */
function esc(name: string): string {
  return `"${name.replace(/"/g, '""')}"`;
}

/**
 * Builds a SQL expression that normalizes a column value, replicating
 * the `standardizeKey()` logic from engine.ts:
 *  - Strips timestamps to YYYY-MM-DD (when standardizeDates)
 *  - Strips trailing .0 from float-formatted integer IDs
 *  - Lowercases and trims the result
 */
function buildNormalizeExpr(
  colRef: string,
  standardize: boolean,
  standardizeDates: boolean
): string {
  if (!standardize && !standardizeDates) return `CAST(${colRef} AS VARCHAR)`;

  const t = `TRIM(CAST(${colRef} AS VARCHAR))`;

  // Strip commas so "981,000.00" → "981000.00" before float-int check
  const tNoComma = `REPLACE(${t}, ',', '')`;

  // Detect float-formatted integers like "513808.0", "981000.00", or "981,000.00"
  const floatIntExpr = `regexp_matches(${tNoComma}, '^-?[0-9]+[.][0]+$')`;
  const floatIntNormalized = `CAST(TRY_CAST(${tNoComma} AS DOUBLE) AS BIGINT)::VARCHAR`;

  if (standardizeDates) {
    // Strip time portion from "YYYY-MM-DD HH:MM..." and "YYYY-MM-DDTHH:MM..." formats
    // Also normalise US date format M/D/YYYY (and M/D/YYYY H:MM AM/PM) → YYYY-MM-DD
    return `CASE
      WHEN LENGTH(${t}) >= 12
        AND SUBSTR(${t}, 1, 10) LIKE '____-__-__'
        AND SUBSTR(${t}, 11, 1) IN (' ', 'T')
      THEN SUBSTR(${t}, 1, 10)
      WHEN ${t} LIKE '%/%/%'
      THEN COALESCE(
        STRFTIME(TRY_STRPTIME(REGEXP_REPLACE(${t}, '[^0-9/].*$', ''), '%m/%d/%Y'), '%Y-%m-%d'),
        LOWER(${t})
      )
      WHEN ${floatIntExpr}
      THEN ${floatIntNormalized}
      ELSE LOWER(${tNoComma})
    END`;
  }

  return `CASE
    WHEN ${floatIntExpr}
    THEN ${floatIntNormalized}
    ELSE LOWER(${tNoComma})
  END`;
}

/**
 * Builds a SQL WHERE clause that filters the FULL OUTER JOIN result to rows where
 * ANY enabled column value contains the search term (case-insensitive ILIKE).
 * Returns an empty string when searchTerm is blank so the clause is simply omitted.
 */
function buildSearchWhereClause(cols: ReconCols, searchTerm: string): string {
  if (!searchTerm.trim()) return '';
  // Escape single quotes to prevent SQL injection.
  const escaped = searchTerm.replace(/'/g, "''");
  const like = `'%${escaped}%'`;

  const conditions: string[] = [];
  const joinKeySet = new Set(cols.joinKeyColsA);

  // Join key columns — COALESCE handles the NULL side of the outer join
  cols.joinKeyColsA.forEach((c) => {
    conditions.push(
      `COALESCE(CAST(a.${esc(c)} AS VARCHAR), CAST(b.${esc(c)} AS VARCHAR)) ILIKE ${like}`
    );
  });

  // All other enabled columns
  cols.allEnabledMappings.forEach(({ colA }) => {
    if (!joinKeySet.has(colA)) {
      conditions.push(`CAST(a.${esc(colA)} AS VARCHAR) ILIKE ${like}`);
      conditions.push(`CAST(b.${esc(colA)} AS VARCHAR) ILIKE ${like}`);
    }
  });

  if (conditions.length === 0) return '';
  return `WHERE (\n    ${conditions.join('\n    OR ')}\n  )`;
}

/** Builds a SQL expression for the composite join key (pipe-separated normalized columns).
 *  Each column is wrapped in COALESCE(..., '') so a NULL value contributes an empty string
 *  rather than poisoning the entire concatenated key to NULL (SQL: anything || NULL = NULL).
 *  This matches the in-memory engine which uses `row[col] || ''` for the same coercion. */
function buildKeyExpr(cols: string[], standardize: boolean, standardizeDates: boolean): string {
  if (cols.length === 0) return "''";
  const parts = cols.map(col => `COALESCE(${buildNormalizeExpr(esc(col), standardize, standardizeDates)}, '')`);
  return parts.join(" || '|' || ");
}

/**
 * Converts an Arrow Table (returned by DuckDB conn.query) to plain JS objects.
 * Uses `any` to avoid coupling to a specific apache-arrow version.
 */
function arrowToRows(table: unknown): Record<string, unknown>[] {
  const t = table as {
    numRows: number;
    schema: { fields: { name: string }[] };
    getChild: (name: string) => { get: (i: number) => unknown } | null;
  };
  const rows: Record<string, unknown>[] = [];
  for (let i = 0; i < t.numRows; i += 1) {
    const row: Record<string, unknown> = {};
    t.schema.fields.forEach((field) => {
      const col = t.getChild(field.name);
      const val = col?.get(i);
      // Arrow represents INT64 as JS BigInt — convert to Number for compatibility
      row[field.name] = typeof val === 'bigint' ? Number(val) : val;
    });
    rows.push(row);
  }
  return rows;
}

/**
 * Async variant of arrowToRows that yields the main thread between chunks.
 * For small tables (≤ chunkSize rows) falls back to the synchronous path to
 * avoid Promise-creation overhead. Use for queries that may return thousands of
 * rows (e.g. macro GROUP BY results with many unique summary levels).
 */
async function arrowToRowsAsync(
  table: unknown,
  chunkSize = 500
): Promise<Record<string, unknown>[]> {
  const t = table as {
    numRows: number;
    schema: { fields: { name: string }[] };
    getChild: (name: string) => { get: (i: number) => unknown } | null;
  };
  const { numRows } = t;

  // Small table — stay synchronous for lowest latency
  if (numRows <= chunkSize) return arrowToRows(table);

  const rows: Record<string, unknown>[] = [];
  for (let i = 0; i < numRows; i += 1) {
    const row: Record<string, unknown> = {};
    t.schema.fields.forEach((field) => {
      const col = t.getChild(field.name);
      const val = col?.get(i);
      row[field.name] = typeof val === 'bigint' ? Number(val) : val;
    });
    rows.push(row);

    // Yield to the main thread at chunk boundaries to keep the UI responsive
    if ((i + 1) % chunkSize === 0) {
      // eslint-disable-next-line no-await-in-loop
      await new Promise<void>((resolve) => { setTimeout(resolve, 0); });
    }
  }
  return rows;
}

/** Extracts column names from an Arrow Table's schema */
function arrowHeaders(table: unknown): string[] {
  return (table as { schema: { fields: { name: string }[] } }).schema.fields.map((f) => f.name);
}

// ---------------------------------------------------------------------------
// Column mapping derivation (matches engine.ts / recon-worker.js logic)
// ---------------------------------------------------------------------------

interface ReconCols {
  joinKeyColsA: string[];
  amountPairs: { colA: string }[];
  summaryColsA: string[];
  compareMappings: ColumnMapping[];
  /** All enabled column pairs — used to include full row values in micro results for display */
  allEnabledMappings: { colA: string; colB: string }[];
  tolerance: number;
  standardizeKeys: boolean;
  standardizeDates: boolean;
}

function deriveReconCols(config: ReconConfig, mappings: ColumnMapping[]): ReconCols {
  const { tolerance = 0, standardizeKeys = true, standardizeDates = false, sourceA, sourceB: _sourceB } = config;
  const enabled = mappings.filter(m => m.isEnabled && m.sourceBCol);
  const joinKeyMappings = enabled.filter(m => m.isJoinKey);
  const compareMappings = enabled.filter(m => !m.isJoinKey);
  const amountMappings = enabled.filter(m => m.isAmount);
  const summaryMappings = enabled.filter(m => m.isSummary);

  const joinKeyColsA =
    joinKeyMappings.length > 0
      ? joinKeyMappings.map(m => m.sourceACol)
      : sourceA.joinKeys;

  const amountPairs: { colA: string }[] =
    amountMappings.length > 0
      ? amountMappings.map(m => ({ colA: m.sourceACol }))
      : sourceA.amountCol
        ? [{ colA: sourceA.amountCol }]
        : compareMappings.length > 0
          ? [{ colA: compareMappings[0].sourceACol }]
          : [];

  let summaryColsA: string[] =
    summaryMappings.length > 0
      ? Array.from(new Set(summaryMappings.map(m => m.sourceACol)))
      : [];

  if (summaryColsA.length === 0 && sourceA.summaryCol) {
    summaryColsA = Array.from(new Set(sourceA.summaryCol.split(' | ').filter(Boolean)));
  }
  if (summaryColsA.length === 0 && joinKeyColsA.length > 0) {
    summaryColsA = [...joinKeyColsA];
  }

  const allEnabledMappings = enabled.map(m => ({ colA: m.sourceACol, colB: m.sourceBCol! }));

  return { joinKeyColsA, amountPairs, summaryColsA, compareMappings, allEnabledMappings, tolerance, standardizeKeys, standardizeDates };
}

// ---------------------------------------------------------------------------
// File ingestion
// ---------------------------------------------------------------------------

/**
 * Registers a File as a DuckDB buffer and creates a table from it.
 * Supports CSV (default) and Parquet (detected by .parquet extension).
 * Returns the inferred column headers.
 *
 * @param onProgress  Optional callback (0–100) for UI progress indication.
 */
export async function ingestFile(
  db: AsyncDuckDB,
  conn: AsyncDuckDBConnection,
  file: File,
  tableName: string,
  onProgress?: (percent: number) => void
): Promise<string[]> {
  onProgress?.(5);

  const isParquet = file.name.toLowerCase().endsWith('.parquet');
  const registeredName = `${tableName}_upload.${isParquet ? 'parquet' : 'csv'}`;

  if (isParquet) {
    // registerFileBuffer copies bytes directly into the WASM heap.
    // Bypasses BROWSER_FILEREADER entirely — avoids re-registration instability
    // that causes Snappy decompression failure on second ingest after dropFiles().
    const buf = await file.arrayBuffer();
    await db.registerFileBuffer(registeredName, new Uint8Array(buf));
  } else {
    await db.registerFileHandle(registeredName, file, DuckDBDataProtocol.BROWSER_FILEREADER, true);
  }
  onProgress?.(10);

  const readFn = isParquet
    ? `read_parquet('${registeredName}')`
    : `read_csv_auto('${registeredName}', header=true, auto_detect=true, sample_size=-1, encoding='UTF-8')`;

  await conn.query(`CREATE OR REPLACE TABLE ${tableName} AS SELECT * FROM ${readFn}`);
  onProgress?.(85);

  const schemaResult = await conn.query(`SELECT * FROM ${tableName} LIMIT 0`);
  onProgress?.(100);

  return arrowHeaders(schemaResult);
}

/**
 * Ingests a Parquet file and returns headers + exact row count.
 * Called during the upload step so column headers are available for
 * the mapping UI before executeReconciliation runs.
 */
export async function ingestParquetForHeaders(
  db: AsyncDuckDB,
  conn: AsyncDuckDBConnection,
  file: File,
  tableName: string,
  onProgress?: (percent: number) => void
): Promise<{ headers: string[]; rowCount: number }> {
  const headers = await ingestFile(db, conn, file, tableName, onProgress);
  const countResult = await conn.query(`SELECT COUNT(*) AS n FROM ${tableName}`);
  const rowCount = (arrowToRows(countResult)[0]?.n as number) ?? 0;
  return { headers, rowCount };
}

// ---------------------------------------------------------------------------
// Large-CSV → Parquet conversion (triggered for files ≥ 100 MB)
// ---------------------------------------------------------------------------

export interface CsvToParquetResult {
  parquetFile: File;  // synthetic File wrapping the Parquet bytes
  headers: string[];  // column names inferred by DuckDB
  rowCount: number;   // exact row count from COUNT(*)
}

/**
 * Converts a CSV File to Parquet (ZSTD) using DuckDB-WASM.
 * Returns a new File object that can be used as a drop-in replacement for
 * `ParsedData.rawFile`, making `ingestFile()` use the faster `read_parquet` path.
 *
 * Uses fixed VFS / table names that never collide with TABLE_A / TABLE_B.
 */
export async function convertCsvToParquet(
  db: AsyncDuckDB,
  conn: AsyncDuckDBConnection,
  csvFile: File,
  onProgress?: (percent: number) => void
): Promise<CsvToParquetResult> {
  const CSV_VFS = '__csv_conv_input__.csv';
  const PARQUET_VFS = '__csv_conv_output__.parquet';
  const CONV_TABLE = '__csv_conv_temp__';

  const cleanup = async () => {
    try {
      await conn.query(`DROP TABLE IF EXISTS ${CONV_TABLE}`);
    } catch { /* ignore */ }
    try { await db.dropFile(CSV_VFS); } catch { /* ignore */ }
    try { await db.dropFile(PARQUET_VFS); } catch { /* ignore */ }
  };

  try {
    onProgress?.(5);

    // 1. Register CSV file with DuckDB via FileReader API (no JS heap copy)
    await db.registerFileHandle(CSV_VFS, csvFile, DuckDBDataProtocol.BROWSER_FILEREADER, true);
    onProgress?.(10);

    // 2. Ingest CSV into a temp table (type inference happens here)
    await conn.query(
      `CREATE OR REPLACE TABLE ${CONV_TABLE} AS
       SELECT * FROM read_csv_auto('${CSV_VFS}', header=true, auto_detect=true, sample_size=-1, encoding='UTF-8')`
    );
    onProgress?.(45);

    // 3. Export to Parquet with ZSTD compression
    await conn.query(
      `COPY ${CONV_TABLE} TO '${PARQUET_VFS}' (FORMAT PARQUET, COMPRESSION SNAPPY)`
    );
    onProgress?.(65);

    // 4. Read schema + row count (parallel), then copy Parquet bytes back to JS
    const [schemaResult, countResult] = await Promise.all([
      conn.query(`SELECT * FROM ${CONV_TABLE} LIMIT 0`),
      conn.query(`SELECT COUNT(*) AS n FROM ${CONV_TABLE}`),
    ]);
    const headers = arrowHeaders(schemaResult);
    const rowCount = (arrowToRows(countResult)[0]?.n as number) ?? 0;
    onProgress?.(80);
    const parquetBytes = await db.copyFileToBuffer(PARQUET_VFS);
    onProgress?.(95);

    // 5. Cleanup temp artifacts
    await cleanup();
    onProgress?.(100);

    // copyFileToBuffer returns Uint8Array<ArrayBufferLike>; slice() to a plain
    // ArrayBuffer so it satisfies the BlobPart constraint for new File([...]).
    const arrayBuffer = (parquetBytes.buffer as ArrayBuffer).slice(
      parquetBytes.byteOffset,
      parquetBytes.byteOffset + parquetBytes.byteLength
    );
    const parquetFile = new File(
      [arrayBuffer],
      csvFile.name.replace(/\.csv$/i, '.parquet'),
      { type: 'application/octet-stream' }
    );

    return { parquetFile, headers, rowCount };
  } catch (err) {
    await cleanup();
    throw err;
  }
}

// ---------------------------------------------------------------------------
// View creation
// ---------------------------------------------------------------------------

/**
 * Materializes `norm_a` and `norm_b` as temp tables on the current connection:
 *  - norm_b_raw:  renames source B columns to their source A equivalents (view — lightweight)
 *  - norm_a / norm_b: adds __key__ and __rn__, stored as tables so ROW_NUMBER() is computed
 *    once and reused across all subsequent queries (macro, summary ×3, micro count, micro page).
 */
async function createNormalizedViews(
  conn: AsyncDuckDBConnection,
  cols: ReconCols,
  mappings: ColumnMapping[]
): Promise<void> {
  const { joinKeyColsA, standardizeKeys, standardizeDates } = cols;

  // norm_b_raw: select source B columns → source A column names
  // We include ALL columns from TABLE_B so that we can still access them for cell rendering
  // but we specifically rename the mapped ones to source A names for join/comparison logic.
  // Only alias columns whose source B name differs from the source A name — adding
  // "col AS col" for same-name mappings creates duplicate column names in the view,
  // which causes ambiguous reference resolution in DuckDB and false mismatches.
  const renames = mappings
    .filter((m) => m.sourceBCol && m.sourceBCol !== m.sourceACol)
    .map((m) => `${esc(m.sourceBCol!)} AS ${esc(m.sourceACol)}`);

  const selectBody = renames.length > 0 ? `*,\n  ${renames.join(',\n  ')}` : '*';

  await conn.query(
    `CREATE OR REPLACE TEMP VIEW norm_b_raw AS SELECT\n  ${selectBody}\nFROM ${TABLE_B}`
  );

  // Materialize norm_a and norm_b as tables so the ROW_NUMBER() window function and
  // __key__ expression are computed once rather than re-evaluated for every query
  // (macro + 3× summary + micro count + micro page = 6 executions per run).
  const keyExpr = buildKeyExpr(joinKeyColsA, standardizeKeys, standardizeDates);

  await conn.query(`CREATE OR REPLACE TEMP TABLE norm_a AS
    SELECT *,
      ${keyExpr} AS __key__,
      ROW_NUMBER() OVER (PARTITION BY (${keyExpr})) AS __rn__
    FROM ${TABLE_A}`);

  await conn.query(`CREATE OR REPLACE TEMP TABLE norm_b AS
    SELECT *,
      ${keyExpr} AS __key__,
      ROW_NUMBER() OVER (PARTITION BY (${keyExpr})) AS __rn__
    FROM norm_b_raw`);
}

// ---------------------------------------------------------------------------
// Macro query → MacroVariance[]
// ---------------------------------------------------------------------------

async function queryMacro(
  conn: AsyncDuckDBConnection,
  cols: ReconCols
): Promise<MacroVariance[]> {
  const { summaryColsA, amountPairs, standardizeKeys, standardizeDates } = cols;

  // Build COALESCE expression for summary label
  const summaryExpr = summaryColsA.length > 0
    ? summaryColsA
        .map(c => `COALESCE(a.${esc(c)}, b.${esc(c)})`)
        .map(expr => `COALESCE(TRIM(CAST(${expr} AS VARCHAR)), '')`)
        .join(` || ' | ' || `)
    : "'Unknown'";

  // Per amount-column SUM lines
  const amountSumLines = amountPairs
    .map(
      ({ colA }) =>
        `COALESCE(SUM(TRY_CAST(REPLACE(TRIM(CAST(a.${esc(colA)} AS VARCHAR)), ',', '') AS DOUBLE)), 0) AS ${esc(`__a_${colA}`)}` +
        `,\n      COALESCE(SUM(TRY_CAST(REPLACE(TRIM(CAST(b.${esc(colA)} AS VARCHAR)), ',', '') AS DOUBLE)), 0) AS ${esc(`__b_${colA}`)}`
    )
    .join(',\n      ');

  const sql = `
    SELECT
      COALESCE(NULLIF(${summaryExpr}, ''), 'Unknown') AS summaryLevel,
      ${amountSumLines}
    FROM norm_a a
    FULL OUTER JOIN norm_b b
      ON a.__key__ = b.__key__ AND a.__rn__ = b.__rn__
    GROUP BY COALESCE(NULLIF(${summaryExpr}, ''), 'Unknown')
    ORDER BY summaryLevel
  `;

  const result = await conn.query(sql);
  const rows = await arrowToRowsAsync(result);

  return rows.map(row => {
    const amountTotalsA: Record<string, number> = {};
    const amountTotalsB: Record<string, number> = {};
    const amountVariances: Record<string, number> = {};
    let sourceATotal = 0;
    let sourceBTotal = 0;

    amountPairs.forEach(({ colA }) => {
      const a = (row[`__a_${colA}`] as number) ?? 0;
      const b = (row[`__b_${colA}`] as number) ?? 0;
      amountTotalsA[colA] = a;
      amountTotalsB[colA] = b;
      amountVariances[colA] = a - b;
      sourceATotal += a;
      sourceBTotal += b;
    });

    return {
      summaryLevel: (row.summaryLevel as string) || 'Unknown',
      sourceATotal,
      sourceBTotal,
      variance: sourceATotal - sourceBTotal,
      amountTotalsA,
      amountTotalsB,
      amountVariances,
    } as MacroVariance;
  });
}

// ---------------------------------------------------------------------------
// Micro query → MicroVariance[] (paginated)
// ---------------------------------------------------------------------------

/**
 * Builds a paginated DuckDB SQL query for micro variances.
 *
 * Uses a CTE so that computed columns (statusReason, absVariance) can be
 * referenced in the outer WHERE clause for server-side status / variance filtering.
 *
 * @param columnSubset  When provided, only includes __av_/__bv_ source value columns
 *   for these sourceACol names. Pass undefined for all columns.
 */
function buildMicroSQL(
  cols: ReconCols,
  countOnly: boolean,
  pageSize: number,
  offset: number,
  columnSubset?: string[],
  filters?: MicroFilters
): string {
  const { amountPairs, summaryColsA, compareMappings, tolerance, standardizeKeys, standardizeDates } = cols;

  const primaryAmt = amountPairs[0]?.colA;

  const amountAExpr = primaryAmt
    ? `COALESCE(TRY_CAST(REPLACE(TRIM(CAST(a.${esc(primaryAmt)} AS VARCHAR)), ',', '') AS DOUBLE), 0)`
    : '0';
  const amountBExpr = primaryAmt
    ? `COALESCE(TRY_CAST(REPLACE(TRIM(CAST(b.${esc(primaryAmt)} AS VARCHAR)), ',', '') AS DOUBLE), 0)`
    : '0';

  const summaryExpr = summaryColsA.length > 0
    ? summaryColsA
        .map(c => `COALESCE(a.${esc(c)}, b.${esc(c)})`)
        .map(expr => `COALESCE(TRIM(CAST(${expr} AS VARCHAR)), '')`)
        .join(` || ' | ' || `)
    : "'Unknown'";

  // Field mismatch check — mirrors engine.ts hasMismatch logic.
  const fieldMismatchOrExpr = compareMappings.length > 0
    ? compareMappings
        .map(m => {
          const stdA = buildNormalizeExpr(`a.${esc(m.sourceACol)}`, standardizeKeys, standardizeDates);
          const stdB = buildNormalizeExpr(`b.${esc(m.sourceACol)}`, standardizeKeys, standardizeDates);
          return `(${stdA} IS DISTINCT FROM ${stdB})`;
        })
        .join(' OR ')
    : 'FALSE';

  const mismatchLabel = compareMappings.length > 0 ? "'Data Mismatch'" : "'Amount Mismatch'";

  const statusExpr = `CASE
      WHEN a.__key__ IS NULL THEN 'Missing in Source A'
      WHEN b.__key__ IS NULL THEN 'Missing in Source B'
      WHEN ${amountAExpr} = ${amountBExpr} AND NOT (${fieldMismatchOrExpr}) THEN 'Match'
      WHEN ABS(${amountAExpr} - ${amountBExpr}) <= ${tolerance} AND NOT (${fieldMismatchOrExpr}) THEN 'Within Tolerance'
      ELSE ${mismatchLabel}
    END`;

  // Text search goes INSIDE the CTE (before column aliases exist)
  const innerWhere = buildSearchWhereClause(cols, filters?.searchTerm ?? '');

  // Status / variance filters go in the OUTER query (can reference computed aliases)
  const outerConditions: string[] = [];
  if (filters?.statuses && filters.statuses.length > 0) {
    const list = filters.statuses.map(s => `'${s.replace(/'/g, "''")}'`).join(', ');
    outerConditions.push(`statusReason IN (${list})`);
  }
  if (filters?.minVariance != null) outerConditions.push(`absVariance >= ${filters.minVariance}`);
  if (filters?.maxVariance != null) outerConditions.push(`absVariance <= ${filters.maxVariance}`);
  const outerWhere = outerConditions.length > 0 ? `WHERE ${outerConditions.join(' AND ')}` : '';

  // ORDER BY strategy
  const sortBy = filters?.sortBy ?? 'type';
  let orderBy: string;
  if (sortBy === 'variance-desc') {
    orderBy = 'absVariance DESC';
  } else if (sortBy === 'variance-asc') {
    orderBy = 'absVariance ASC';
  } else {
    orderBy = `CASE statusReason
        WHEN 'Missing in Source A' THEN 0
        WHEN 'Missing in Source B' THEN 0
        WHEN 'Data Mismatch' THEN 1
        WHEN 'Amount Mismatch' THEN 1
        WHEN 'Within Tolerance' THEN 2
        ELSE 3
      END,
      absVariance DESC`;
  }

  if (countOnly) {
    return `WITH micro_base AS (
      SELECT
        ${statusExpr} AS statusReason,
        ABS(${amountAExpr} - ${amountBExpr}) AS absVariance
      FROM norm_a a
      FULL OUTER JOIN norm_b b ON a.__key__ = b.__key__ AND a.__rn__ = b.__rn__
      ${innerWhere}
    )
    SELECT COUNT(*) AS total_count FROM micro_base ${outerWhere}`;
  }

  // Per-amount-column diff columns (for fieldVariances)
  const amountDiffCols = amountPairs
    .map(({ colA }) => {
      const aExpr = `COALESCE(TRY_CAST(REPLACE(TRIM(CAST(a.${esc(colA)} AS VARCHAR)), ',', '') AS DOUBLE), 0)`;
      const bExpr = `COALESCE(TRY_CAST(REPLACE(TRIM(CAST(b.${esc(colA)} AS VARCHAR)), ',', '') AS DOUBLE), 0)`;
      return `${aExpr} - ${bExpr} AS ${esc(`__diff_${colA}`)}`;
    })
    .join(',\n        ');

  const keyColSelects = cols.joinKeyColsA
    .map(c => `COALESCE(CAST(a.${esc(c)} AS VARCHAR), CAST(b.${esc(c)} AS VARCHAR)) AS ${esc(`__orig_${c}`)}`)
    .join(',\n        ');

  const fieldMismatchSelects = compareMappings
    .map(m => {
      const stdA = buildNormalizeExpr(`a.${esc(m.sourceACol)}`, standardizeKeys, standardizeDates);
      const stdB = buildNormalizeExpr(`b.${esc(m.sourceACol)}`, standardizeKeys, standardizeDates);
      return `(CASE WHEN a.__key__ IS NOT NULL AND b.__key__ IS NOT NULL AND (${stdA} IS DISTINCT FROM ${stdB}) THEN 1 ELSE 0 END) AS ${esc(`__fmm_${m.sourceACol}`)}`;
    })
    .join(',\n        ');

  const mappingsToProject = columnSubset
    ? cols.allEnabledMappings.filter(({ colA }) => columnSubset.includes(colA))
    : cols.allEnabledMappings;

  const sourceValueCols = mappingsToProject
    .flatMap(({ colA }) => [
      `CAST(a.${esc(colA)} AS VARCHAR) AS ${esc(`__av_${colA}`)}`,
      `CAST(b.${esc(colA)} AS VARCHAR) AS ${esc(`__bv_${colA}`)}`,
    ])
    .join(',\n        ');

  const extraCols = [amountDiffCols, keyColSelects, fieldMismatchSelects, sourceValueCols]
    .filter(Boolean)
    .join(',\n        ');

  return `WITH micro_base AS (
    SELECT
      COALESCE(a.__key__, b.__key__) AS concatKey,
      COALESCE(NULLIF(${summaryExpr}, ''), 'Unknown') AS summaryLevel,
      ${amountAExpr} AS sourceAAmount,
      ${amountBExpr} AS sourceBAmount,
      ${amountAExpr} - ${amountBExpr} AS variance,
      ABS(${amountAExpr} - ${amountBExpr}) AS absVariance,
      ${statusExpr} AS statusReason,
      ${extraCols}
    FROM norm_a a
    FULL OUTER JOIN norm_b b ON a.__key__ = b.__key__ AND a.__rn__ = b.__rn__
    ${innerWhere}
  )
  SELECT * FROM micro_base
  ${outerWhere}
  ORDER BY ${orderBy}
  LIMIT ${pageSize} OFFSET ${offset}`;
}

function rowsToMicroVariances(rows: Record<string, unknown>[], cols: ReconCols): MicroVariance[] {
  return rows.map(row => {
    const { joinKeyColsA, amountPairs, compareMappings, allEnabledMappings } = cols;

    // Reconstruct originalKeys from __orig_* columns
    const originalKeys: Record<string, string> = {};
    joinKeyColsA.forEach(c => {
      originalKeys[c] = String(row[`__orig_${c}`] ?? '');
    });

    // fieldVariances from __diff_* columns
    const fieldVariances: Record<string, number> = {};
    amountPairs.forEach(({ colA }) => {
      const diff = row[`__diff_${colA}`];
      if (diff != null) fieldVariances[colA] = diff as number;
    });

    // mismatchedFields from __fmm_* columns
    const mismatchedFields: string[] = [];
    compareMappings.forEach(m => {
      if (row[`__fmm_${m.sourceACol}`] === 1) mismatchedFields.push(m.sourceACol);
    });

    // Full row values for ComparisonTable cell rendering
    // sourceAValues keyed by source A col name; sourceBValues keyed by source B col name
    const sourceAValues: Record<string, unknown> = {};
    const sourceBValues: Record<string, unknown> = {};
    allEnabledMappings.forEach(({ colA, colB }) => {
      sourceAValues[colA] = row[`__av_${colA}`] ?? '';
      sourceBValues[colB] = row[`__bv_${colA}`] ?? '';
    });

    const statusReason = row.statusReason as MicroVariance['statusReason'];

    return {
      concatKey: String(row.concatKey ?? ''),
      summaryLevel: String(row.summaryLevel ?? 'Unknown'),
      sourceAAmount: (row.sourceAAmount as number) ?? 0,
      sourceBAmount: (row.sourceBAmount as number) ?? 0,
      variance: (row.variance as number) ?? 0,
      statusReason,
      originalKeys,
      standardizedKeys: originalKeys,
      mismatchedFields,
      fieldVariances,
      sourceAValues,
      sourceBValues,
      sourceWithData:
        statusReason === 'Missing in Source A'
          ? 'B'
          : statusReason === 'Missing in Source B'
            ? 'A'
            : undefined,
    } as MicroVariance;
  });
}

// ---------------------------------------------------------------------------
// Summary counts query
// ---------------------------------------------------------------------------

async function querySummary(conn: AsyncDuckDBConnection, cols: ReconCols) {
  const { amountPairs, tolerance, compareMappings, standardizeKeys, standardizeDates } = cols;
  const primaryAmt = amountPairs[0]?.colA;

  const amountAExpr = primaryAmt
    ? `COALESCE(TRY_CAST(REPLACE(TRIM(CAST(a.${esc(primaryAmt)} AS VARCHAR)), ',', '') AS DOUBLE), 0)`
    : '0';
  const amountBExpr = primaryAmt
    ? `COALESCE(TRY_CAST(REPLACE(TRIM(CAST(b.${esc(primaryAmt)} AS VARCHAR)), ',', '') AS DOUBLE), 0)`
    : '0';

  // Must mirror the statusExpr logic in buildMicroSQL exactly.
  // Use IS DISTINCT FROM for NULL-safe comparison (NULL IS DISTINCT FROM NULL = FALSE).
  // Uses buildNormalizeExpr so date/number normalization is applied consistently.
  const fieldMismatchOrExpr = compareMappings.length > 0
    ? compareMappings
        .map(m => {
          const stdA = buildNormalizeExpr(`a.${esc(m.sourceACol)}`, standardizeKeys, standardizeDates);
          const stdB = buildNormalizeExpr(`b.${esc(m.sourceACol)}`, standardizeKeys, standardizeDates);
          return `(${stdA} IS DISTINCT FROM ${stdB})`;
        })
        .join(' OR ')
    : 'FALSE';

  // Per-amount-column variance sum and max lines
  const amountVarianceSumLines = amountPairs
    .map(({ colA }) => {
      const aExpr = `COALESCE(TRY_CAST(REPLACE(TRIM(CAST(a.${esc(colA)} AS VARCHAR)), ',', '') AS DOUBLE), 0)`;
      const bExpr = `COALESCE(TRY_CAST(REPLACE(TRIM(CAST(b.${esc(colA)} AS VARCHAR)), ',', '') AS DOUBLE), 0)`;
      return `SUM(ABS(${aExpr} - ${bExpr})) AS ${esc(`__var_${colA}`)}`;
    })
    .join(',\n        ');

  const amountMaxVarianceLines = amountPairs
    .map(({ colA }) => {
      const aExpr = `COALESCE(TRY_CAST(REPLACE(TRIM(CAST(a.${esc(colA)} AS VARCHAR)), ',', '') AS DOUBLE), 0)`;
      const bExpr = `COALESCE(TRY_CAST(REPLACE(TRIM(CAST(b.${esc(colA)} AS VARCHAR)), ',', '') AS DOUBLE), 0)`;
      return `MAX(ABS(${aExpr} - ${bExpr})) AS ${esc(`__max_${colA}`)}`;
    })
    .join(',\n        ');

  const [countA, countB, counts, varianceSum, topVar] = await Promise.all([
    conn.query(`SELECT COUNT(*) AS n FROM ${TABLE_A}`),
    conn.query(`SELECT COUNT(*) AS n FROM ${TABLE_B}`),
    conn.query(`
      SELECT
        COUNT(*) FILTER (WHERE a.__key__ IS NOT NULL AND b.__key__ IS NOT NULL
          AND ABS(${amountAExpr} - ${amountBExpr}) = 0
          AND NOT (${fieldMismatchOrExpr})) AS matched,
        COUNT(*) FILTER (WHERE a.__key__ IS NOT NULL AND b.__key__ IS NOT NULL
          AND ABS(${amountAExpr} - ${amountBExpr}) > 0
          AND ABS(${amountAExpr} - ${amountBExpr}) <= ${tolerance}
          AND NOT (${fieldMismatchOrExpr})) AS within_tol,
        COUNT(*) FILTER (WHERE a.__key__ IS NULL) AS missing_in_a,
        COUNT(*) FILTER (WHERE b.__key__ IS NULL) AS missing_in_b,
        COUNT(*) FILTER (WHERE a.__key__ IS NOT NULL AND b.__key__ IS NOT NULL
          AND (ABS(${amountAExpr} - ${amountBExpr}) > ${tolerance} OR (${fieldMismatchOrExpr}))) AS amount_mismatch,
        COUNT(*) AS total
      FROM norm_a a
      FULL OUTER JOIN norm_b b ON a.__key__ = b.__key__ AND a.__rn__ = b.__rn__
    `),
    conn.query(`
      SELECT
        ${amountVarianceSumLines || '0 AS total_variance'}
      FROM norm_a a
      FULL OUTER JOIN norm_b b ON a.__key__ = b.__key__ AND a.__rn__ = b.__rn__
      WHERE (a.__key__ IS NULL OR b.__key__ IS NULL OR ABS(${amountAExpr} - ${amountBExpr}) > ${tolerance} OR (${fieldMismatchOrExpr}))
    `),
    conn.query(`
      SELECT
        ${amountMaxVarianceLines || '0 AS max_variance'}
      FROM norm_a a
      FULL OUTER JOIN norm_b b ON a.__key__ = b.__key__ AND a.__rn__ = b.__rn__
    `),
  ]);

  const ra = arrowToRows(countA)[0];
  const rb = arrowToRows(countB)[0];
  const rc = arrowToRows(counts)[0];
  const rv = arrowToRows(varianceSum)[0];
  const rtv = arrowToRows(topVar)[0];

  // Sum up all amount column variances for the total and find the overall max
  let totalVarianceAmount = 0;
  let topVariance = 0;
  amountPairs.forEach(({ colA }) => {
    totalVarianceAmount += (rv[`__var_${colA}`] as number) ?? 0;
    const colMax = (rtv[`__max_${colA}`] as number) ?? 0;
    if (colMax > topVariance) topVariance = colMax;
  });

  const matchedRows = ((rc.matched as number) ?? 0) + ((rc.within_tol as number) ?? 0);
  const totalRows = (rc.total as number) ?? 0;

  return {
    totalRowsA: (ra.n as number) ?? 0,
    totalRowsB: (rb.n as number) ?? 0,
    matchedRows,
    // varianceCount = actual issues (total minus clean rows), not total rows
    varianceCount: totalRows - matchedRows,
    totalVarianceAmount,
    topVariance,
    withinToleranceCount: (rc.within_tol as number) ?? 0,
    missingInA: (rc.missing_in_a as number) ?? 0,
    missingInB: (rc.missing_in_b as number) ?? 0,
    amountMismatches: (rc.amount_mismatch as number) ?? 0,
  };
}

// ---------------------------------------------------------------------------
// Public API
// ---------------------------------------------------------------------------

export interface ReconciliationSQLResult {
  macroVariances: MacroVariance[];
  microVariances: MicroVariance[];
  summary: {
    totalRowsA: number;
    totalRowsB: number;
    matchedRows: number;
    varianceCount: number;
    withinToleranceCount: number;
    missingInA: number;
    missingInB: number;
    amountMismatches: number;
    totalVarianceAmount: number;
    topVariance: number;
  };
  totalMicroCount: number;
  hasMoreMicro: boolean;
  pageSize: number;
}

const DEFAULT_PAGE_SIZE = 1000;

/**
 * Main entry point. Ingests both files into DuckDB, runs macro + first micro
 * page, returns results. The DuckDB tables persist on the connection until
 * `cleanupReconciliation` is called.
 */
export type ReconciliationStage =
  | 'loading-files'
  | 'indexing'
  | 'analysing'
  | 'rendering';

export async function runReconciliationSQL(
  db: AsyncDuckDB,
  conn: AsyncDuckDBConnection,
  fileA: File,
  fileB: File,
  config: ReconConfig,
  mappings: ColumnMapping[],
  pageSize: number = DEFAULT_PAGE_SIZE,
  onProgressA?: (percent: number) => void,
  onProgressB?: (percent: number) => void,
  onStageChange?: (stage: ReconciliationStage) => void
): Promise<ReconciliationSQLResult> {
  // 1. Ingest files — pass raw File references directly, no reconstruction needed
  onStageChange?.('loading-files');
  await ingestFile(db, conn, fileA, TABLE_A, onProgressA);
  await ingestFile(db, conn, fileB, TABLE_B, onProgressB);

  // 2. Derive column resolution
  const cols = deriveReconCols(config, mappings);

  // 3. Create normalized views (ROW_NUMBER window — most expensive single step)
  onStageChange?.('indexing');
  await createNormalizedViews(conn, cols, mappings);

  // 4. Run queries in parallel
  onStageChange?.('analysing');
  const [macro, summary] = await Promise.all([
    queryMacro(conn, cols),
    querySummary(conn, cols),
  ]);

  // Drop original source tables — all remaining queries use norm_a / norm_b only.
  // This frees ~50% of DuckDB WASM heap (the two original tables are no longer needed).
  await conn.query(`DROP TABLE IF EXISTS ${TABLE_A}`);
  await conn.query(`DROP TABLE IF EXISTS ${TABLE_B}`);

  // 5. Total micro count + first page
  onStageChange?.('rendering');
  const countResult = await conn.query(buildMicroSQL(cols, true, 0, 0));
  const totalMicroCount = (arrowToRows(countResult)[0]?.total_count as number) ?? 0;

  // 6. First micro page
  const microResult = await conn.query(buildMicroSQL(cols, false, pageSize, 0));
  const microRows = arrowToRows(microResult);
  const microVariances = rowsToMicroVariances(microRows, cols);

  return {
    macroVariances: macro,
    microVariances,
    summary,
    totalMicroCount,
    hasMoreMicro: totalMicroCount > pageSize,
    pageSize,
  };
}

/**
 * Loads a page of micro variances with optional server-side filtering.
 * Must be called on the same connection used for `runReconciliationSQL`.
 */
export async function loadMicroPage(
  conn: AsyncDuckDBConnection,
  config: ReconConfig,
  mappings: ColumnMapping[],
  pageSize: number,
  offset: number,
  filters?: MicroFilters
): Promise<MicroVariance[]> {
  const cols = deriveReconCols(config, mappings);
  const result = await conn.query(buildMicroSQL(cols, false, pageSize, offset, undefined, filters));
  return rowsToMicroVariances(arrowToRows(result), cols);
}

/**
 * Returns the total row count matching the given filters.
 * Use to update cursor.totalCount after a filter change.
 */
export async function getMicroCount(
  conn: AsyncDuckDBConnection,
  config: ReconConfig,
  mappings: ColumnMapping[],
  filters?: MicroFilters
): Promise<number> {
  const cols = deriveReconCols(config, mappings);
  const result = await conn.query(buildMicroSQL(cols, true, 0, 0, undefined, filters));
  const rows = arrowToRows(result);
  return (rows[0]?.total_count as number) ?? 0;
}

/**
 * Drops all tables/views from the previous run to free DuckDB memory.
 * Does NOT call db.dropFiles() — that corrupts DuckDB-WASM's internal VFS
 * mutex, causing "unique_lock::unlock: not locked" on the next run.
 * File handles (registered via registerFileHandle/registerFileBuffer) are
 * implicitly overwritten when new files are registered for the next run.
 */
export async function cleanupReconciliation(db: AsyncDuckDB): Promise<void> {
  try {
    const conn = await db.connect();
    await conn.query(`DROP TABLE IF EXISTS norm_a`);
    await conn.query(`DROP TABLE IF EXISTS norm_b`);
    await conn.query(`DROP VIEW IF EXISTS norm_b_raw`);
    await conn.query(`DROP TABLE IF EXISTS ${TABLE_A}`);
    await conn.query(`DROP TABLE IF EXISTS ${TABLE_B}`);
    await conn.close();
  } catch {
    // best-effort cleanup
  }
}

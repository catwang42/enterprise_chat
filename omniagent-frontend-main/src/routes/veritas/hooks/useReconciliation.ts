import { useState, useCallback, useRef } from 'react';
import {
  ReconConfig,
  ReconResult,
  ParsedData,
  ColumnMapping,
  ReconCursor,
} from '../types';
import { parseFileHeaders, validateColumns } from '../lib/fileParser';
import { fuzzyMapColumns } from '../lib/fuzzyMapper';
import {
  getDuckDB,
  getDuckDBIfReady,
  resetDuckDB,
} from '../lib/duckdb-provider';
import {
  runReconciliationSQL,
  loadMicroPage,
  getMicroCount,
  cleanupReconciliation,
  ingestParquetForHeaders,
  convertCsvToParquet,
  TABLE_A,
  TABLE_B,
  type ReconciliationStage,
  type MicroFilters,
} from '../lib/duckdb-engine';
import type { AsyncDuckDBConnection } from '@duckdb/duckdb-wasm';

const DEFAULT_PAGE_SIZE = 1000;
const CSV_TO_PARQUET_THRESHOLD_BYTES = 100 * 1024 * 1024; // 100 MB
/** Max micro-variance rows kept in JS memory at once. Older pages are dropped
 *  when this limit is exceeded, keeping memory bounded for long Load-More sessions. */
const MAX_MICRO_BUFFER = 10_000;

export function useReconciliation() {
  const [loading, setLoading] = useState(false);
  const [reconStage, setReconStage] = useState<ReconciliationStage | null>(
    null,
  );
  const [result, setResult] = useState<ReconResult | null>(null);
  const [cursor, setCursor] = useState<ReconCursor | null>(null);
  const [sourceAData, setSourceAData] = useState<ParsedData | null>(null);
  const [sourceBData, setSourceBData] = useState<ParsedData | null>(null);
  const [columnMappings, setColumnMappings] = useState<ColumnMapping[]>([]);
  const [ingestProgress, setIngestProgress] = useState<{
    a: number;
    b: number;
  }>({ a: 0, b: 0 });
  const [uploadProgress, setUploadProgress] = useState<{
    a: number;
    b: number;
  }>({ a: 0, b: 0 });
  const [isConverting, setIsConverting] = useState<{ a: boolean; b: boolean }>({
    a: false,
    b: false,
  });

  // Persistent connection kept alive between initial run and load-more calls
  const connRef = useRef<AsyncDuckDBConnection | null>(null);
  // Keep config/mappings in refs so loadMoreMicro doesn't need stale closures
  const reconConfigRef = useRef<ReconConfig | null>(null);
  const reconMappingsRef = useRef<ColumnMapping[]>([]);
  // Active filters — kept in a ref so loadMoreMicro always uses the latest value
  const activeFiltersRef = useRef<MicroFilters>({});

  const generateMappings = useCallback(
    (dataA: ParsedData, dataB: ParsedData) => {
      const mappings = fuzzyMapColumns(dataA.headers, dataB.headers);
      setColumnMappings(mappings);
      return mappings;
    },
    [],
  );

  const updateMapping = (index: number, updates: Partial<ColumnMapping>) => {
    setColumnMappings((prev) => {
      const next = [...prev];
      next[index] = { ...next[index], ...updates };
      return next;
    });
  };

  /** Shared upload logic for both sources. Side 'a' = Source A, 'b' = Source B. */
  const uploadSource = async (
    file: File,
    side: 'a' | 'b',
    onExactCount?: (count: number) => void,
  ): Promise<ParsedData> => {
    const tableId = side === 'a' ? TABLE_A : TABLE_B;

    /** Commit the enriched ParsedData to state and trigger column mapping generation. */
    const finalize = (enriched: ParsedData) => {
      if (side === 'a') {
        setSourceAData(enriched);
        setSourceBData((prev) => {
          if (prev) generateMappings(enriched, prev);
          return prev;
        });
      } else {
        setSourceBData(enriched);
        setSourceAData((prev) => {
          if (prev) generateMappings(prev, enriched);
          return prev;
        });
      }
    };

    try {
      setLoading(true);
      setUploadProgress((prev) => ({ ...prev, [side]: 0 }));

      const parsed = await parseFileHeaders(file, (p) =>
        setUploadProgress((prev) => ({ ...prev, [side]: p })),
      );

      // Large CSV → auto-convert to Parquet for faster reconciliation ingestion
      if (
        parsed.fileType === 'csv' &&
        (parsed.rawFile?.size ?? 0) >= CSV_TO_PARQUET_THRESHOLD_BYTES
      ) {
        const db = await getDuckDB();
        const tempConn = await db.connect();
        try {
          setIsConverting((prev) => ({ ...prev, [side]: true }));
          setUploadProgress((prev) => ({ ...prev, [side]: 0 }));
          const conv = await convertCsvToParquet(
            db,
            tempConn,
            parsed.rawFile!,
            (p) => setUploadProgress((prev) => ({ ...prev, [side]: p })),
          );
          await tempConn.close();
          const enriched: ParsedData = {
            ...parsed,
            rawFile: conv.parquetFile,
            fileType: 'parquet',
            headers: conv.headers,
            rowCount: conv.rowCount,
          };
          finalize(enriched);
          return enriched;
        } catch (err) {
          await tempConn.close();
          throw err;
        } finally {
          setIsConverting((prev) => ({ ...prev, [side]: false }));
        }
      }

      if (parsed.fileType === 'parquet') {
        // Parquet: ingest eagerly to get headers for the column-mapping step.
        // The table created here will be re-ingested in executeReconciliation
        // (closeActiveConnection drops it) — rawFile is preserved on parsed.
        const db = await getDuckDB();
        const tempConn = await db.connect();
        try {
          const { headers, rowCount } = await ingestParquetForHeaders(
            db,
            tempConn,
            file,
            tableId,
            (p) => setUploadProgress((prev) => ({ ...prev, [side]: p })),
          );
          await tempConn.close();
          const enriched: ParsedData = { ...parsed, headers, rowCount };
          finalize(enriched);
          return enriched;
        } catch (err) {
          await tempConn.close();
          const msg = err instanceof Error ? err.message : String(err);
          if (msg.includes('ZSTD') || msg.includes('zstd')) {
            throw new Error(
              'This file format is not supported. Please re-export the file as a CSV and try again.',
            );
          }
          throw err;
        }
      }

      finalize(parsed);

      // The parsed rowCount for small CSVs is a byte-ratio estimate.
      // Do an exact newline count in the background and silently update state.
      const rawForCount = parsed.rawFile ?? file;
      rawForCount
        .arrayBuffer()
        .then((buf) => {
          const bytes = new Uint8Array(buf);
          let newlines = 0;
          for (let i = 0; i < bytes.length; i += 1) {
            if (bytes[i] === 10) newlines += 1; // count \n (covers both LF and CRLF)
          }
          // If file has no trailing newline the last line still counts
          if (bytes.length > 0 && bytes[bytes.length - 1] !== 10) newlines += 1;
          const exactCount = Math.max(0, newlines - 1); // subtract header row
          if (side === 'a') {
            setSourceAData((prev) =>
              prev ? { ...prev, rowCount: exactCount } : prev,
            );
          } else {
            setSourceBData((prev) =>
              prev ? { ...prev, rowCount: exactCount } : prev,
            );
          }
          onExactCount?.(exactCount);
        })
        .catch(() => {
          /* best-effort: keep estimate on failure */
        });

      return parsed;
    } finally {
      setLoading(false);
    }
  };

  const uploadSourceA = (file: File, onExactCount?: (count: number) => void) =>
    uploadSource(file, 'a', onExactCount);
  const uploadSourceB = (file: File, onExactCount?: (count: number) => void) =>
    uploadSource(file, 'b', onExactCount);

  /** Close existing connection and clean up DuckDB tables from previous run.
   *  Uses getDuckDBIfReady() so this path never triggers (or hangs on) a
   *  fresh DuckDB initialisation — critical for the error-catch path in
   *  executeReconciliation where getDuckDB() may already be broken/pending. */
  const closeActiveConnection = useCallback(async () => {
    if (connRef.current) {
      try {
        await connRef.current.close();
      } catch {
        // ignore
      }
      connRef.current = null;
    }
    try {
      const db = getDuckDBIfReady();
      if (db) await cleanupReconciliation(db);
    } catch {
      // best-effort
    }
  }, []);

  const executeReconciliation = useCallback(
    async (config: ReconConfig): Promise<ReconResult> => {
      if (!sourceAData || !sourceBData) {
        throw new Error('Please upload both source files before reconciling');
      }
      if (!sourceAData.rawFile || !sourceBData.rawFile) {
        throw new Error(
          'File references are missing. Please re-upload the source files.',
        );
      }

      setLoading(true);
      setIngestProgress({ a: 0, b: 0 });
      // Clear previous results immediately so the progress spinner is shown
      // instead of stale data while the new reconciliation runs.
      setResult(null);
      setCursor(null);

      try {
        const mappings = config.columnMappings ?? columnMappings;
        if (!mappings || mappings.length === 0) {
          const requiredColsA = [
            ...config.sourceA.joinKeys,
            config.sourceA.amountCol,
            config.sourceA.summaryCol,
          ];
          const requiredColsB = [
            ...config.sourceB.joinKeys,
            config.sourceB.amountCol,
            config.sourceB.summaryCol,
          ];
          const validA = validateColumns(sourceAData, requiredColsA);
          const validB = validateColumns(sourceBData, requiredColsB);
          if (!validA.valid)
            throw new Error(
              `Source A missing columns: ${validA.missing.join(', ')}`,
            );
          if (!validB.valid)
            throw new Error(
              `Source B missing columns: ${validB.missing.join(', ')}`,
            );
        }

        // Close any previous connection (also drops DuckDB tables), then
        // terminate the worker entirely so the WASM heap is fully reclaimed
        // and file registrations are cleared. Parquet files registered via
        // registerFileBuffer on the old instance cause "Snappy decompression
        // failure: Uncompressed data size mismatch" when the same name is
        // re-registered on the same WASM heap. A fresh worker avoids this.
        await closeActiveConnection();
        await resetDuckDB();

        // Get DuckDB + open a fresh connection (kept alive for load-more)
        const db = await getDuckDB();
        const conn = await db.connect();
        connRef.current = conn;
        reconConfigRef.current = config;
        reconMappingsRef.current = mappings;

        // Pass rawFile directly to DuckDB — no reconstruction needed.
        // rawFile is set by parseFileHeaders for all file types:
        //   CSV     → original File (or BIP-sliced File without title row)
        //   Excel   → CSV File built from XLSX parse
        //   Parquet → original File
        const sqlResult = await runReconciliationSQL(
          db,
          conn,
          sourceAData.rawFile,
          sourceBData.rawFile,
          config,
          mappings,
          DEFAULT_PAGE_SIZE,
          (p) => setIngestProgress((prev) => ({ ...prev, a: p })),
          (p) => setIngestProgress((prev) => ({ ...prev, b: p })),
          (stage) => setReconStage(stage),
        );

        const reconResult: ReconResult = {
          reportName: config.reportName,
          macroVariances: sqlResult.macroVariances,
          microVariances: sqlResult.microVariances,
          summary: sqlResult.summary,
          runAt: new Date(),
          sourceAFileName:
            sourceAData.fileName ??
            sourceAData.rawFile?.name ??
            config.sourceA.name,
          sourceBFileName:
            sourceBData.fileName ??
            sourceBData.rawFile?.name ??
            config.sourceB.name,
          sourceARowCount: sourceAData.rowCount ?? 0,
          sourceBRowCount: sourceBData.rowCount ?? 0,
          sourceAFileSize: sourceAData.rawFile?.size ?? 0,
          sourceBFileSize: sourceBData.rawFile?.size ?? 0,
        };

        // Reset active filters for the new run
        activeFiltersRef.current = {};

        setResult(reconResult);
        setCursor({
          totalCount: sqlResult.totalMicroCount,
          rawTotalCount: sqlResult.totalMicroCount,
          loadedCount: sqlResult.microVariances.length,
          hasMore: sqlResult.hasMoreMicro,
          pageSize: sqlResult.pageSize,
        });

        return reconResult;
      } catch (error) {
        await closeActiveConnection();
        throw error;
      } finally {
        setLoading(false);
      }
    },
    [sourceAData, sourceBData, columnMappings, closeActiveConnection],
  );

  /**
   * Re-queries DuckDB from page 0 with new filters, replacing the in-memory buffer
   * and updating the cursor's filtered totalCount.
   */
  const applyMicroFilters = useCallback(
    async (filters: MicroFilters): Promise<void> => {
      const conn = connRef.current;
      const config = reconConfigRef.current;
      const mappings = reconMappingsRef.current;
      if (!conn || !config) return;

      activeFiltersRef.current = filters;
      setLoading(true);
      try {
        const [rows, count] = await Promise.all([
          loadMicroPage(conn, config, mappings, DEFAULT_PAGE_SIZE, 0, filters),
          getMicroCount(conn, config, mappings, filters),
        ]);
        setResult((prev) => (prev ? { ...prev, microVariances: rows } : prev));
        setCursor((prev) =>
          prev
            ? {
                ...prev,
                totalCount: count,
                loadedCount: rows.length,
                hasMore: rows.length < count,
                droppedCount: 0,
              }
            : prev,
        );
      } finally {
        setLoading(false);
      }
    },
    [],
  );

  /**
   * Appends the next page of micro variances to the current result.
   * Uses the active filters so Load More respects the current filter state.
   * The DuckDB connection (and its temp views) must still be open from
   * `executeReconciliation`.
   */
  const loadMoreMicro = useCallback(async () => {
    if (!connRef.current || !result || !cursor || !cursor.hasMore) return;
    if (!reconConfigRef.current) return;

    setLoading(true);
    try {
      const offset = cursor.loadedCount;
      const newRows = await loadMicroPage(
        connRef.current,
        reconConfigRef.current,
        reconMappingsRef.current,
        cursor.pageSize,
        offset,
        activeFiltersRef.current,
      );

      setResult((prev) => {
        if (!prev) return prev;
        const combined = [...prev.microVariances, ...newRows];
        // Keep only the most recent MAX_MICRO_BUFFER rows to bound memory usage.
        // Users see a note in the UI when rows are dropped from the front.
        const trimmed =
          combined.length > MAX_MICRO_BUFFER
            ? combined.slice(combined.length - MAX_MICRO_BUFFER)
            : combined;
        return { ...prev, microVariances: trimmed };
      });

      const newLoadedCount = offset + newRows.length;
      setCursor((prev) =>
        prev
          ? {
              ...prev,
              loadedCount: newLoadedCount,
              hasMore: newLoadedCount < prev.totalCount,
              // droppedCount = how many rows were trimmed from the front of the buffer
              droppedCount: Math.max(0, newLoadedCount - MAX_MICRO_BUFFER),
            }
          : prev,
      );
    } finally {
      setLoading(false);
    }
  }, [result, cursor]);

  /** Max rows returned by a single DuckDB search query — caps JS heap impact. */
  const SEARCH_LIMIT = 5_000;

  /**
   * Runs a full-dataset text search against DuckDB (not just the in-memory buffer).
   * Returns up to SEARCH_LIMIT matching rows. Kept for backward compatibility with
   * the search-only path; prefer applyMicroFilters for combined filtering.
   */
  const searchMicro = useCallback(
    async (term: string): Promise<import('../types').MicroVariance[]> => {
      const conn = connRef.current;
      const config = reconConfigRef.current;
      const mappings = reconMappingsRef.current;
      if (!conn || !config || mappings.length === 0 || !term.trim()) return [];
      return loadMicroPage(conn, config, mappings, SEARCH_LIMIT, 0, {
        searchTerm: term,
      });
    },
    [],
  );

  const reset = useCallback(async () => {
    await closeActiveConnection();
    // Terminate the DuckDB worker so its WASM heap is fully reclaimed before
    // the next run. DROP TABLE alone is not enough — WASM linear memory never
    // shrinks, so a second large reconciliation would OOM against the heap
    // already expanded by the first run.
    await resetDuckDB();
    setSourceAData(null);
    setSourceBData(null);
    setResult(null);
    setCursor(null);
    setColumnMappings([]);
    setIngestProgress({ a: 0, b: 0 });
    setUploadProgress({ a: 0, b: 0 });
    setIsConverting({ a: false, b: false });
    setReconStage(null);
    reconConfigRef.current = null;
    reconMappingsRef.current = [];
  }, [closeActiveConnection]);

  return {
    loading,
    reconStage,
    result,
    cursor,
    sourceAData,
    sourceBData,
    columnMappings,
    setColumnMappings,
    updateMapping,
    uploadSourceA,
    uploadSourceB,
    executeReconciliation,
    loadMoreMicro,
    applyMicroFilters,
    searchMicro,
    reset,
    /** Ingest progress per source (0–100). Shows during executeReconciliation. */
    ingestProgress,
    /** Upload/parse progress per source (0–100). Shows during file upload. */
    uploadProgress,
    /** True while a large CSV is being auto-converted to Parquet. */
    isConverting,
  };
}

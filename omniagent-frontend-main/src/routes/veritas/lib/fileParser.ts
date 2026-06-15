import { ParsedData } from '../types';

// ---------------------------------------------------------------------------
// Inline minimal CSV line parser (handles RFC 4180 quoted fields)
// Used for the header-slice path — avoids PapaParse for the first few lines.
// ---------------------------------------------------------------------------

function parseCSVLine(line: string): string[] {
  const values: string[] = [];
  let current = '';
  let inQuotes = false;
  for (let i = 0; i < line.length; i += 1) {
    const ch = line[i];
    if (inQuotes) {
      if (ch === '"' && line[i + 1] === '"') {
        current += '"';
        i += 1;
      } else if (ch === '"') {
        inQuotes = false;
      } else {
        current += ch;
      }
    } else if (ch === '"') {
      inQuotes = true;
    } else if (ch === ',') {
      values.push(current.trim());
      current = '';
    } else {
      current += ch;
    }
  }
  values.push(current.trim());
  return values;
}

// ---------------------------------------------------------------------------
// CSV string builder (for Excel → CSV conversion)
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// CSV encoding detection + UTF-8 re-encoding
// ---------------------------------------------------------------------------

/**
 * Detects the character encoding of a CSV byte sample.
 *
 * Priority:
 *  1. Explicit BOM (UTF-8, UTF-16 LE/BE, GB18030)
 *  2. Strict UTF-8 validation via TextDecoder fatal mode
 *  3. Byte-pattern heuristic to distinguish GBK from Shift-JIS
 *  4. Fallback: Windows-1252 (covers Latin-1 extended characters)
 *
 * Returns a label accepted by the WHATWG Encoding API / TextDecoder.
 */
function detectCsvEncoding(bytes: Uint8Array): string {
  // 1. BOM checks
  if (bytes[0] === 0xEF && bytes[1] === 0xBB && bytes[2] === 0xBF) return 'utf-8';
  if (bytes[0] === 0xFF && bytes[1] === 0xFE) return 'utf-16le';
  if (bytes[0] === 0xFE && bytes[1] === 0xFF) return 'utf-16be';
  // GB18030 BOM (rare, but unambiguous)
  if (bytes[0] === 0x84 && bytes[1] === 0x31 && bytes[2] === 0x95 && bytes[3] === 0x33) return 'gb18030';

  // 2. Try strict UTF-8 on the sample — if it passes, the file is UTF-8
  try {
    new TextDecoder('utf-8', { fatal: true }).decode(bytes);
    return 'utf-8';
  } catch { /* not valid UTF-8 */ }

  // 3. Byte-frequency heuristic for the two dominant CJK encodings
  //    GBK  : lead 0x81–0xFE, trail 0x40–0xFE (excl. 0x7F)
  //    Shift-JIS: lead 0x81–0x9F or 0xE0–0xFC, trail 0x40–0xFC (excl. 0x7F)
  let gbkScore = 0;
  let sjisScore = 0;
  for (let i = 0; i < bytes.length - 1; i += 1) {
    const b1 = bytes[i];
    const b2 = bytes[i + 1];
    if (b1 >= 0x81 && b1 <= 0xFE && b2 >= 0x40 && b2 <= 0xFE && b2 !== 0x7F) {
      gbkScore += 1;
      i += 1;
    } else if (
      ((b1 >= 0x81 && b1 <= 0x9F) || (b1 >= 0xE0 && b1 <= 0xFC)) &&
      b2 >= 0x40 && b2 <= 0xFC && b2 !== 0x7F
    ) {
      sjisScore += 1;
      i += 1;
    }
  }
  if (gbkScore > 0 && gbkScore >= sjisScore) return 'gbk';
  if (sjisScore > 0) return 'shift-jis';

  // 4. Fallback: Windows-1252 handles ISO-8859-1 and most Latin extended content
  return 'windows-1252';
}

/**
 * If `file` is not UTF-8, decodes it with the detected encoding and returns a
 * new UTF-8 File. Returns the original file unchanged when already UTF-8.
 * Exposed so callers can show a warning when conversion happened.
 */
export async function ensureUtf8CsvFile(
  file: File
): Promise<{ file: File; encoding: string; converted: boolean }> {
  // Sample first 128 KB for detection — sufficient for any realistic header
  // and representative of the file's character repertoire.
  const sampleBuffer = await file.slice(0, Math.min(file.size, 131072)).arrayBuffer();
  const sampleBytes = new Uint8Array(sampleBuffer);
  const encoding = detectCsvEncoding(sampleBytes);

  if (encoding === 'utf-8') {
    return { file, encoding, converted: false };
  }

  // Re-encode the full file as UTF-8
  const fullBuffer = await file.arrayBuffer();
  const decoded = new TextDecoder(encoding).decode(fullBuffer);
  const utf8Bytes = new TextEncoder().encode(decoded);
  const utf8Blob = new Blob([utf8Bytes], { type: 'text/csv' });
  const utf8File = new File([utf8Blob], file.name, { type: 'text/csv' });

  return { file: utf8File, encoding, converted: true };
}

// ---------------------------------------------------------------------------
// BIP title detection
// ---------------------------------------------------------------------------

function looksLikeBipTitle(firstLineValues: string[]): boolean {
  const nonEmpty = firstLineValues.filter(v => v.trim() !== '');
  if (nonEmpty.length <= 1) return true;
  const raw = firstLineValues[0] ?? '';
  return (
    raw.includes('-Report') ||
    raw.includes('(GL Details)') ||
    raw.includes('Report Name') ||
    raw.includes('Oracle')
  );
}

// ---------------------------------------------------------------------------
// Main export: parseFileHeaders
// ---------------------------------------------------------------------------

/**
 * Fast header-and-preview extraction. Primary entry point for uploads.
 *
 * - CSV: reads only the first 64 KB. Never materialises all rows in JS memory.
 *   Sets rawFile = original File (or a byte-slice starting after a BIP title row).
 *
 * - Excel (.xlsx/.xls): performs a full XLSX parse (unavoidable — DuckDB cannot
 *   read Excel), builds a CSV File for DuckDB ingestion, then discards the full
 *   row array. Only 5 preview rows are kept in state.
 *
 * - Parquet: returns a stub with rawFile set. The hook calls
 *   ingestParquetForHeaders() to get headers from DuckDB schema.
 */
export async function parseFileHeaders(
  file: File,
  onProgress?: (percent: number) => void
): Promise<ParsedData> {
  const ext = file.name.split('.').pop()?.toLowerCase() ?? '';

  if (ext === 'parquet') {
    onProgress?.(100);
    return {
      data: [],
      headers: [],
      fileName: file.name,
      fileType: 'parquet',
      rawFile: file,
    };
  }

  if (ext === 'xlsx' || ext === 'xls') {
    return parseExcelHeaders(file, onProgress);
  }

  // Default: treat as CSV
  return parseCSVHeaders(file, onProgress);
}

// ---------------------------------------------------------------------------
// CSV path: header-slice only (the key memory optimisation)
// ---------------------------------------------------------------------------

async function parseCSVHeaders(
  file: File,
  onProgress?: (percent: number) => void
): Promise<ParsedData> {
  onProgress?.(5);

  // Read first 64 KB — sufficient for any realistic header row + 5 preview rows
  const SLICE_SIZE = 65536;
  const initialSliceBuffer = await file.slice(0, SLICE_SIZE).arrayBuffer();
  const initialSliceBytes = new Uint8Array(initialSliceBuffer);

  // Detect encoding. If the file is not UTF-8 (e.g. GBK from Chinese Oracle exports,
  // Shift-JIS from Japanese systems, Windows-1252 from older Oracle), re-encode the
  // full file to UTF-8 so DuckDB always receives valid UTF-8 bytes.
  const detectedEncoding = detectCsvEncoding(initialSliceBytes);
  let workingFile = file;
  let sliceBytes = initialSliceBytes;

  if (detectedEncoding !== 'utf-8') {
    onProgress?.(15);
    const fullBuffer = await file.arrayBuffer();
    const decoded = new TextDecoder(detectedEncoding).decode(fullBuffer);
    const utf8Bytes = new TextEncoder().encode(decoded);
    const utf8Blob = new Blob([utf8Bytes], { type: 'text/csv' });
    workingFile = new File([utf8Blob], file.name, { type: 'text/csv' });
    // Refresh the slice from the re-encoded content so header parsing uses UTF-8 text
    sliceBytes = utf8Bytes.slice(0, SLICE_SIZE);
  }

  onProgress?.(30);

  const text = new TextDecoder('utf-8').decode(sliceBytes);
  const rawLines = text.split(/\r?\n/);
  // Up to 12 non-empty lines is more than enough for BIP detection + 5 preview rows
  const lines = rawLines.filter(l => l.trim() !== '').slice(0, 12);

  if (lines.length === 0) {
    return { data: [], headers: [], fileName: file.name, fileType: 'csv', rawFile: workingFile };
  }

  const firstLineValues = parseCSVLine(lines[0]);
  const isBipTitle = looksLikeBipTitle(firstLineValues);

  let headers: string[];
  let previewLines: string[];
  let reportName: string | undefined;
  let rawFile: File;

  if (isBipTitle && lines.length > 1) {
    // Line 0 = report title; Line 1 = actual column headers
    reportName = firstLineValues[0]?.split(',')[0].trim();
    headers = parseCSVLine(lines[1]).filter(h => h !== '');
    previewLines = lines.slice(2, 7);

    // Find byte offset of line 1 (first '\n' byte + 1) so DuckDB receives
    // a header-first file and does not need a skip= parameter.
    // Uses sliceBytes from the (possibly re-encoded) workingFile.
    const newlineIdx = sliceBytes.indexOf(10); // 0x0A = '\n'
    const bipByteOffset = newlineIdx + 1;
    const slicedBlob = workingFile.slice(bipByteOffset);
    rawFile = new File([slicedBlob], file.name, { type: 'text/csv' });
  } else {
    headers = firstLineValues.filter(h => h !== '');
    previewLines = lines.slice(1, 6);
    rawFile = workingFile;
  }

  // Build preview rows from the sliced lines
  const previewData: Record<string, unknown>[] = previewLines
    .filter((l) => l.trim() !== '')
    .map((line) => {
      const values = parseCSVLine(line);
      const row: Record<string, unknown> = {};
      headers.forEach((h, i) => { row[h] = values[i] ?? ''; });
      return row;
    });

  // Row count estimate: average bytes-per-line ratio applied to total file size.
  // Use workingFile.size (the possibly re-encoded file) for accuracy.
  // For files that fit entirely in the slice, use exact line count.
  const nonEmptySliceLines = rawLines.filter(l => l !== '').length;
  const sliceByteLength = sliceBytes.byteLength;
  const rowCount =
    sliceByteLength < workingFile.size && nonEmptySliceLines > 1
      ? Math.max(0, Math.round((workingFile.size / (sliceByteLength / nonEmptySliceLines)) - 1))
      : Math.max(0, nonEmptySliceLines - 1);

  onProgress?.(100);

  return {
    data: previewData,
    headers,
    fileName: file.name,
    reportName,
    metadata: reportName ? { title: reportName } : undefined,
    fileType: 'csv',
    rawFile,
    rowCount,
  };
}

// ---------------------------------------------------------------------------
// Excel path: offloaded to a Web Worker (keeps the main thread responsive)
// ---------------------------------------------------------------------------

/**
 * Parses an Excel file (.xlsx/.xls) in a dedicated Web Worker so that
 * XLSX.read() + sheet_to_json() — which can block for 3–7 s on 1 M-row
 * workbooks — never freezes the UI.
 *
 * The file ArrayBuffer is *transferred* to the worker (zero-copy).
 * The resulting CSV ArrayBuffer is *transferred* back (zero-copy).
 */
async function parseExcelHeaders(
  file: File,
  onProgress?: (percent: number) => void
): Promise<ParsedData> {
  onProgress?.(5);

  // Read the file into an ArrayBuffer on the main thread (fast I/O, non-blocking)
  const buffer = await file.arrayBuffer();
  onProgress?.(8);

  return new Promise((resolve, reject) => {
    const worker = new Worker(
      new URL('../workers/excel-parser.worker.ts', import.meta.url)
    );

    worker.onmessage = (event: MessageEvent) => {
      const msg = event.data as {
        type: 'progress' | 'result' | 'error';
        percent?: number;
        csvBuffer?: ArrayBuffer;
        fileName?: string;
        headers?: string[];
        rowCount?: number;
        reportName?: string;
        message?: string;
      };

      if (msg.type === 'progress') {
        // Worker progress runs 10–95; map onto 8–95 caller range
        onProgress?.(Math.round(8 + (msg.percent! / 100) * 87));
        return;
      }

      worker.terminate();

      if (msg.type === 'error') {
        reject(new Error(`Excel parsing error: ${msg.message}`));
        return;
      }

      // type === 'result'
      const { csvBuffer, fileName: csvFileName, headers, rowCount, reportName } = msg;

      if (!headers || headers.length === 0) {
        resolve({ data: [], headers: [], fileName: file.name, fileType: 'excel', rawFile: file });
        return;
      }

      // Build 5-row preview by decoding the first few CSV lines
      const csvText = new TextDecoder().decode(csvBuffer!);
      const csvLines = csvText.split('\n').slice(0, 7); // header + up to 5 data rows + safety
      const previewData: Record<string, unknown>[] = csvLines.slice(1)
        .filter((l) => l.trim() !== '')
        .slice(0, 5)
        .map((line) => {
          const values = parseCSVLine(line);
          const row: Record<string, unknown> = {};
          headers!.forEach((h, i) => { row[h] = values[i] ?? ''; });
          return row;
        });

      const csvBlob = new Blob([csvBuffer!], { type: 'text/csv' });
      const rawFile = new File([csvBlob], csvFileName!, { type: 'text/csv' });

      onProgress?.(100);

      resolve({
        data: previewData,
        headers: headers!,
        fileName: file.name,
        reportName,
        metadata: reportName ? { title: reportName } : undefined,
        fileType: 'excel',
        rawFile,
        rowCount,
      });
    };

    worker.onerror = (err) => {
      worker.terminate();
      reject(new Error(`Excel worker error: ${err.message ?? 'Unknown error'}`));
    };

    // Transfer buffer to worker — zero-copy, main thread loses ownership
    worker.postMessage({ type: 'parse', buffer, fileName: file.name }, [buffer]);
  });
}

// ---------------------------------------------------------------------------
// Deprecated: kept for backward compatibility
// ---------------------------------------------------------------------------

/** @deprecated Use parseFileHeaders() instead. */
export async function parseFile(file: File): Promise<ParsedData> {
  return parseFileHeaders(file);
}

// ---------------------------------------------------------------------------
// Utility: column validation
// ---------------------------------------------------------------------------

export function validateColumns(
  data: ParsedData,
  requiredColumns: string[]
): { valid: boolean; missing: string[] } {
  const missing = requiredColumns.filter(col => !data.headers.includes(col));
  return { valid: missing.length === 0, missing };
}

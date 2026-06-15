/// <reference lib="webworker" />

/**
 * Dedicated Web Worker for Excel (xlsx/xls) parsing.
 *
 * Moves XLSX.read() + sheet_to_json() — which can block the main thread for
 * 3–7 seconds on a 1 M-row workbook — off the main thread so the UI stays
 * responsive during large-file uploads.
 *
 * Protocol (main → worker):
 *   { type: 'parse'; buffer: ArrayBuffer; fileName: string }
 *   The ArrayBuffer is *transferred* (zero-copy).
 *
 * Protocol (worker → main):
 *   { type: 'progress'; percent: number }
 *   { type: 'result'; csvBuffer: ArrayBuffer; fileName: string;
 *     headers: string[]; rowCount: number; reportName?: string }
 *   { type: 'error'; message: string }
 *   The csvBuffer ArrayBuffer in the result message is *transferred*.
 */

import * as XLSX from 'xlsx';

// ---------------------------------------------------------------------------
// CSV builder for array-of-arrays rows
// ---------------------------------------------------------------------------

function buildCsvFromArrays(headers: string[], rows: string[][]): string {
  const escape = (val: string): string => {
    // Quote any field containing delimiter, quote, or line-break characters
    if (val.includes(',') || val.includes('"') || val.includes('\n') || val.includes('\r')) {
      return `"${val.replace(/"/g, '""')}"`;
    }
    return val;
  };
  const headerLine = headers.map(escape).join(',');
  const lines = rows.map(row => row.map(escape).join(','));
  return [headerLine, ...lines].join('\n');
}

// ---------------------------------------------------------------------------
// Message handler
// ---------------------------------------------------------------------------

const ctx: Worker = (typeof globalThis !== 'undefined' ? globalThis : {}) as unknown as Worker;

ctx.onmessage = (event: MessageEvent<{ type: string; buffer: ArrayBuffer; fileName: string }>) => {
  const { type, buffer, fileName } = event.data;
  if (type !== 'parse') return;

  try {
    ctx.postMessage({ type: 'progress', percent: 10 });

    // cellDates: true → SheetJS converts date serial numbers to JS Date objects.
    // Combined with raw: false + dateNF below, dates are formatted as 'yyyy-mm-dd'.
    const workbook = XLSX.read(buffer, { type: 'array', cellDates: true });

    ctx.postMessage({ type: 'progress', percent: 30 });

    const firstSheetName = workbook.SheetNames[0];
    const worksheet = workbook.Sheets[firstSheetName];

    // Use header:1 to get rows as plain string[][]  — direct positional access,
    // no __EMPTY_N key indirection that can misalign or drop multi-byte values.
    const allRowsRaw = XLSX.utils.sheet_to_json<unknown[]>(worksheet, {
      header: 1,
      raw: false,      // format dates/numbers as strings
      defval: '',      // empty cells → ''
      dateNF: 'yyyy-mm-dd',
    }) as unknown[][];

    ctx.postMessage({ type: 'progress', percent: 55 });

    // Remove completely empty rows
    const allRows = allRowsRaw
      .map((row) => (row as unknown[]).map((cell) => String(cell ?? '')))
      .filter((row) => row.some((cell) => cell.trim() !== ''));

    if (allRows.length === 0) {
      const emptyBuf = new TextEncoder().encode('').buffer as ArrayBuffer;
      ctx.postMessage(
        { type: 'result', csvBuffer: emptyBuf, fileName, headers: [], rowCount: 0 },
        [emptyBuf]
      );
      return;
    }

    // ── BIP / Oracle title-row detection ──────────────────────────────────
    // BIP reports start with a title row that has only one non-empty cell,
    // or whose first cell contains a report-name marker like "-Report".
    const firstRowCells = allRows[0].map((v) => v.trim());
    const nonEmpty = firstRowCells.filter((v) => v !== '');
    const isTitleRow =
      nonEmpty.length <= 1 ||
      (nonEmpty.length > 0 && (
        nonEmpty[0].includes('-Report') ||
        nonEmpty[0].includes('(GL Details)') ||
        nonEmpty[0].includes('Report Name') ||
        nonEmpty[0].includes('Oracle')
      ));

    let headers: string[];
    let dataRows: string[][];
    let reportName: string | undefined;

    if (isTitleRow && allRows.length > 1) {
      reportName = nonEmpty[0].split(',')[0].trim();

      // Row 1 (index 1) contains the actual column names
      const headerRowCells = allRows[1].map((v) => v.trim());

      // Collect only columns that have a non-empty header name, preserving order
      const colIndices: number[] = [];
      const colNames: string[] = [];
      headerRowCells.forEach((h, i) => {
        if (h !== '') {
          colIndices.push(i);
          colNames.push(h);
        }
      });

      headers = colNames;
      // Data starts at row 2 (skip title row + header row)
      dataRows = allRows.slice(2).map((row) => colIndices.map((i) => row[i] ?? ''));
    } else {
      const headerRowCells = allRows[0].map((v) => v.trim());
      const colIndices: number[] = [];
      const colNames: string[] = [];
      headerRowCells.forEach((h, i) => {
        if (h !== '') {
          colIndices.push(i);
          colNames.push(h);
        }
      });

      headers = colNames;
      dataRows = allRows.slice(1).map((row) => colIndices.map((i) => row[i] ?? ''));
    }

    if (headers.length === 0) {
      const emptyBuf = new TextEncoder().encode('').buffer as ArrayBuffer;
      ctx.postMessage(
        { type: 'result', csvBuffer: emptyBuf, fileName, headers: [], rowCount: 0 },
        [emptyBuf]
      );
      return;
    }

    const rowCount = dataRows.length;

    ctx.postMessage({ type: 'progress', percent: 75 });

    // Build CSV — prepend UTF-8 BOM so DuckDB read_csv_auto unambiguously
    // identifies the encoding, preventing CJK/non-ASCII characters from being
    // silently dropped or mangled during ingestion.
    const csvContent = `\uFEFF${  buildCsvFromArrays(headers, dataRows)}`;

    ctx.postMessage({ type: 'progress', percent: 90 });

    const csvBuffer = new TextEncoder().encode(csvContent).buffer as ArrayBuffer;
    const csvFileName = fileName.replace(/\.(xlsx|xls)$/i, '.csv');

    // Transfer csvBuffer (zero-copy) — worker relinquishes ownership
    ctx.postMessage(
      { type: 'result', csvBuffer, fileName: csvFileName, headers, rowCount, reportName },
      [csvBuffer]
    );

  } catch (err) {
    ctx.postMessage({
      type: 'error',
      message: err instanceof Error ? err.message : 'Excel parsing failed',
    });
  }
};

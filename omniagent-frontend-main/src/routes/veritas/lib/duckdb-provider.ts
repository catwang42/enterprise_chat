import type { AsyncDuckDB, AsyncDuckDBConnection } from '@duckdb/duckdb-wasm';

let dbInstance: AsyncDuckDB | null = null;
let initPromise: Promise<AsyncDuckDB> | null = null;

const INIT_TIMEOUT_MS = 120_000;

/**
 * Returns the singleton DuckDB-WASM instance.
 * Uses a dynamic import so the WASM module is only resolved client-side,
 * preventing the Node.js entry point from being bundled during the Next.js
 * static export build.
 *
 * Uses the MVP (single-threaded) bundle by default — no COOP/COEP headers
 * required, safe for S3 static hosting.
 *
 * A 30s timeout guards against the Worker crashing silently (e.g. WASM OOM
 * or a CDN proxy stalling the .wasm fetch), which would otherwise leave
 * db.instantiate() pending forever and freeze the entire UI.
 * On failure the initPromise is reset so the next call retries cleanly.
 */
export async function getDuckDB(): Promise<AsyncDuckDB> {
  if (dbInstance) return dbInstance;
  if (initPromise) return initPromise;

  initPromise = (async () => {
    const timeout = new Promise<never>((_, reject) =>
      setTimeout(
        () => reject(new Error('The tool took too long to load. Please check your internet connection and refresh the page. If the problem persists, try a different browser.')),
        INIT_TIMEOUT_MS
      )
    );

    const init = (async () => {
      // Dynamic import ensures the browser bundle is resolved at runtime, not
      // at build time (avoids duckdb-node.cjs being pulled in by the SSR pass).
      const duckdb = await import('@duckdb/duckdb-wasm');

      // Use jsDelivr CDN bundles — the WASM files (33-38 MB) are globally
      // cached on jsDelivr and served with correct MIME types and CORS headers.
      // Self-hosting on S3/JustVibe CDN fails because the CDN returns non-200
      // for .wasm files (unsupported MIME type or missing CDN configuration).
      const bundle = await duckdb.selectBundle(duckdb.getJsDelivrBundles());

      // createWorker fetches the worker script and wraps it in a blob URL so
      // the Worker can be constructed from a cross-origin jsDelivr URL without
      // triggering browser same-origin restrictions on Worker scripts.
      const worker = await duckdb.createWorker(bundle.mainWorker!);
      const logger = new duckdb.ConsoleLogger(duckdb.LogLevel.WARNING);
      const db = new duckdb.AsyncDuckDB(logger, worker);
      await db.instantiate(bundle.mainModule, bundle.pthreadWorker);
      return db;
    })();

    try {
      const db = await Promise.race([init, timeout]);
      dbInstance = db;
      return db;
    } catch (err) {
      // Reset so the next getDuckDB() call attempts a fresh initialisation
      // rather than returning this rejected promise forever.
      initPromise = null;
      throw err;
    }
  })();

  return initPromise;
}

/**
 * Returns the already-initialised DuckDB instance, or null if it has not
 * been initialised yet (or failed). Safe to call without triggering init.
 * Used by cleanup paths that must not re-initialise a broken instance.
 */
export function getDuckDBIfReady(): AsyncDuckDB | null {
  return dbInstance;
}

/**
 * Opens a new connection from the singleton DB.
 * Callers are responsible for closing the connection after use.
 */
export async function openConnection(): Promise<AsyncDuckDBConnection> {
  const db = await getDuckDB();
  return db.connect();
}

/**
 * Drops all registered file buffers.
 * Call between reconciliation runs to free memory.
 */
export async function cleanupFiles(fileNames: string[]): Promise<void> {
  const db = await getDuckDB();
  await Promise.all(fileNames.map(async (name) => {
    try {
      await db.dropFile(name);
    } catch {
      // ignore if already gone
    }
  }));
}

/**
 * Terminates the DuckDB worker and resets the singleton so the next
 * getDuckDB() call spawns a fresh worker with a clean WASM heap.
 *
 * DuckDB-WASM's linear memory only ever grows — DROP TABLE frees logical
 * allocations but the WASM heap stays at its peak size. For large datasets
 * (150K+ rows) this can exhaust the available WASM address space before the
 * second reconciliation run finishes ingesting files, causing an
 * "Allocation failure / Out of Memory" error. Terminating the worker is the
 * only reliable way to reclaim that memory.
 */
export async function resetDuckDB(): Promise<void> {
  if (dbInstance) {
    try {
      await dbInstance.terminate();
    } catch {
      // ignore — worker may already be dead
    }
    dbInstance = null;
  }
  initPromise = null;
}

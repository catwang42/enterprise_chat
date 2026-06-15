/**
 * Extract the Midas metric identifier from a URL.
 * Looks for the segment immediately after "/metrics/" in the path.
 * e.g. ".../metrics/merchant_attributable_cancellation_rate_mac/definition" → "merchant_attributable_cancellation_rate_mac"
 * Falls back to the last path segment if "/metrics/" is not found.
 */
export function extractMidasMetricId(url: string): string {
  try {
    const path = new URL(url).pathname;
    const parts = path.split('/').filter(Boolean);
    const metricsIdx = parts.indexOf('metrics');
    if (metricsIdx !== -1 && parts[metricsIdx + 1]) return parts[metricsIdx + 1];
    return parts[parts.length - 1] ?? url;
  } catch {
    return url;
  }
}

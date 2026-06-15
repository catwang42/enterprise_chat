import { Metric, MetricDetail } from '@src/routes/top40-scorecard/components/MetricsTable';
import { mockMetrics } from '@src/routes/top40-scorecard/mockData';
import { getBaseUrl } from '@helpers/utilsHelper';

interface MidasMetricValue {
  value: string;
  rawValue: number;
  unit: string;
  timestamp: string;
}

interface MidasMetricResponse {
  [metricUrl: string]: {
    [period: string]: MidasMetricValue;
  };
}

interface MidasBatchResponse {
  data: MidasMetricResponse;
  errors?: {
    [metricUrl: string]: {
      error: string;
      code: string;
    };
  };
}

interface InitiativeUpdateRequest {
  impactHealthFlag?: string;
  impactSummary?: string;
  initiative?: string;
  tfLead?: string;
  spillover?: string;
  initiativePhase?: string;
  pm?: string;
  pa?: string;
  /** Email address of PA for Slack notifications — maps to pa_email on the backend */
  paEmail?: string;
  /** AOP classification for current year — maps to aop_impact on the backend */
  aopImpact?: 'AOP Critical' | 'AOP Relevant' | 'No AOP Impact' | null;
  /** AOP classification for future years (next year onwards) — maps to aop_future_impact on the backend */
  aopFutureImpact?: 'AOP Critical' | 'AOP Relevant' | 'No AOP Impact' | null;
  /** AOP verticals (shared across all years) — maps to aop_verticals TEXT[] on the backend */
  aopVerticals?: string[];
  /** Impact tracking state — maps to impact_tracking_state on the backend */
  impactTrackingState?: 'Active' | 'Discontinued' | 'Hold';
}

export interface ReportingCycle {
  id: number;
  name: string;
  half: 'H1' | 'H2';
  year: number;
  startMonth: string;
  endMonth: string;
  baselineMonth: string;
  baselineLabel: string;
  targetLabel: string;
  currentPeriod: string;
  lastCompletePeriod: string; // computed by backend: currentPeriod - 1 month
  isActive?: boolean;
}

interface MidasRefreshResponse {
  success: boolean;
  message: string;
  refreshedCount: number;
  failedCount: number;
  timestamp: string;
}

/** Helper to build API URLs */
function getApiUrl(path: string): string {
  const baseUrl = getBaseUrl();
  return `${baseUrl}${path}`;
}

/**
 * Normalize health flag to match expected enum values
 */
function normalizeHealthFlag(value: string | null | undefined): string | null {
  // Preserve null — backend sends null after monthly reset to indicate "not yet filled"
  if (value === null || value === undefined || value.trim() === '') return null;

  // Strip all non-alphanumeric characters except spaces, then normalize
  const stripped = value.replace(/[^\w\s]/g, '').trim();
  const normalized = stripped.toLowerCase().trim();

  if (normalized === 'achieved') return 'Achieved';
  if (normalized === 'on track' || normalized === 'on_track' || normalized === 'ontrack') return 'On Track';
  if (normalized === 'at risk' || normalized === 'at_risk' || normalized === 'atrisk') return 'At Risk';
  if (normalized === 'impact wip' || normalized === 'impact_wip' || normalized === 'impactwip') return 'Impact WIP';
  if (normalized === 'not launched' || normalized === 'not_launched' || normalized === 'notlaunched') return 'Not Launched';

  // Return original if no match (will show as-is)
  console.warn('Unknown impact health flag:', value, '→ normalized:', normalized);
  return value;
}

/**
 * Detect unit type from metric value or name
 */
function detectUnitType(metricName: string, value: string): 'number' | 'percentage' | 'currency' | 'duration' | 'text' {
  const lowerName = metricName.toLowerCase();
  const valueStr = String(value);

  // Check value format first
  if (valueStr.includes('%')) return 'percentage';
  if (valueStr.includes('$') || valueStr.includes('USD')) return 'currency';
  if (valueStr.includes('min') || valueStr.includes('sec') || valueStr.includes('hour')) return 'duration';

  // Check metric name patterns
  if (lowerName.includes('rate') || lowerName.includes('conversion') || lowerName.includes('penetration') || lowerName.includes('ratio')) {
    return 'percentage';
  }
  if (lowerName.includes('gmv') || lowerName.includes('revenue') || lowerName.includes('price') || lowerName.includes('cost')) {
    return 'currency';
  }
  if (lowerName.includes('time') || lowerName.includes('duration') || lowerName.includes('latency')) {
    return 'duration';
  }

  // Default to number
  return 'number';
}

/**
 * Normalize backend timestamps that have both a UTC offset AND a trailing Z,
 * e.g. "2026-03-05T11:58:11.534015+00:00Z" → "2026-03-05T11:58:11.534015Z".
 * Such strings are not valid ISO 8601 and `new Date()` returns Invalid Date for them.
 */
export function normalizeTimestamp(ts: string | null | undefined): string {
  if (!ts) return '';
  // Strip trailing Z when a numeric UTC offset (+HH:MM or -HH:MM) is already present
  return ts.replace(/([+-]\d{2}:\d{2})Z$/, '$1');
}

/**
 * Transform snake_case API response to camelCase for frontend.
 * Exported so snapshot transforms can reuse the same logic.
 */
export function transformInitiative(raw: any): Metric {
  // Normalize impact health flag to match expected values
  // Use ?? (not ||) so null from backend is preserved — signals monthly reset
  const rawHealthFlag = raw.impact_health_flag ?? raw.impactHealthFlag ?? null;
  const normalizedHealthFlag = normalizeHealthFlag(rawHealthFlag);

  return {
    id: raw.id,
    initiative: raw.initiative,
    tfLead: raw.tf_lead || raw.tfLead,
    spillover: raw.spillover,
    initiativePhase: raw.initiative_phase || raw.initiativePhase,
    pm: raw.pm,
    pa: raw.pa,
    paEmail: raw.pa_email || raw.paEmail,
    successMetrics: (raw.success_metrics || raw.successMetrics || []).map((m: any) => {
      const metricUpdatedAt = normalizeTimestamp(m.updated_at || m.updatedAt);

      const rawMonthlyActuals: any[] = m.monthly_actuals || m.monthlyActuals || [];
      const monthlyActuals = rawMonthlyActuals.map((entry: any) => {
        const rawDimActuals = entry.dimension_actuals ?? entry.dimensionActuals ?? null;
        const rawDimActualsPerUrl = entry.dimension_actuals_per_url ?? entry.dimensionActualsPerUrl ?? null;

        return {
          period: entry.period,
          expectedValue: entry.expected_value ?? entry.expectedValue ?? null,
          expectedFormatted: entry.expected_formatted || entry.expectedFormatted || '',
          actualValue: entry.actual_value ?? entry.actualValue ?? null,
          actualFormatted: entry.actual_formatted || entry.actualFormatted || '',
          dimensionActuals: Array.isArray(rawDimActuals)
            ? rawDimActuals.map((d: any) => ({
                label: d.label,
                rawValue: d.raw_value ?? d.rawValue,
                formatted: d.formatted,
              }))
            : null,
          dimensionActualsPerUrl: rawDimActualsPerUrl
            ? {
                primary: Array.isArray(rawDimActualsPerUrl.primary)
                  ? rawDimActualsPerUrl.primary.map((d: any) => ({
                      label: d.label,
                      rawValue: d.raw_value ?? d.rawValue,
                      formatted: d.formatted,
                    }))
                  : undefined,
                secondary: Array.isArray(rawDimActualsPerUrl.secondary)
                  ? rawDimActualsPerUrl.secondary.map((d: any) => ({
                      label: d.label,
                      rawValue: d.raw_value ?? d.rawValue,
                      formatted: d.formatted,
                    }))
                  : undefined,
              }
            : null,
          isLive: entry.is_live ?? entry.isLive ?? false,
          source: entry.source || 'manual',
          updatedAt: normalizeTimestamp(entry.updated_at || entry.updatedAt),
        };
      });

      return {
        name: m.name,
        baseline: m.baseline,
        target: m.target,
        expectedJan26: m.expected_jan_26 || m.expectedJan26,
        actualsJan26: m.actuals_jan_26 || m.actualsJan26,
        midasMetricUrl: m.midas_metric_url || m.midasMetricUrl,
        unit: m.unit_type || m.unitType || m.unit,
        isLive: m.is_live || m.isLive,
        lastUpdated: normalizeTimestamp(m.last_updated || m.lastUpdated),
        updated_at: metricUpdatedAt,
        updatedAt: metricUpdatedAt,
        originalBaseline: m.original_baseline || m.originalBaseline,
        originalTarget: m.original_target || m.originalTarget,
        baselineRevisedAt: m.baseline_revised_at || m.baselineRevisedAt,
        targetRevisedAt: m.target_revised_at || m.targetRevisedAt,
        metricId: m.metric_id || m.metricId,
        monthlyActuals: monthlyActuals.length > 0 ? monthlyActuals : undefined,
        aggregationType: m.aggregation_type || m.aggregationType,
        hasMidasMetric: m.has_midas_metric ?? m.hasMidasMetric,
        midasDimensions: (m.midas_dimensions || m.midasDimensions) ?? undefined,
        midasSecondaryUrl: m.midas_secondary_url || m.midasSecondaryUrl,
        allowMultipleMidasUrls: m.allow_multiple_midas_urls ?? m.allowMultipleMidasUrls ?? false,
        midasDimensionsPerUrl: (() => {
          const raw = m.midas_dimensions_per_url || m.midasDimensionsPerUrl;
          if (!raw) return undefined;
          return {
            primary: raw.primary ? {
              dimensions: raw.primary.dimensions || [],
              dimensionFilters: raw.primary.dimension_filters || raw.primary.dimensionFilters || {},
            } : undefined,
            secondary: raw.secondary ? {
              dimensions: raw.secondary.dimensions || [],
              dimensionFilters: raw.secondary.dimension_filters || raw.secondary.dimensionFilters || {},
            } : undefined,
          };
        })(),
      };
    }),
    impactHealthFlag: normalizedHealthFlag as Metric['impactHealthFlag'],
    previousImpactHealthFlag: normalizeHealthFlag(
      raw.previous_impact_health_flag ?? raw.previousImpactHealthFlag ?? null
    ) as Metric['impactHealthFlag'],
    impactSummary: raw.impact_summary || raw.impactSummary,
    // AOP configuration
    aopImpact: raw.aop_impact ?? raw.aopImpact ?? null,
    aopFutureImpact: raw.aop_future_impact ?? raw.aopFutureImpact ?? null,
    aopVerticals: raw.aop_verticals ?? raw.aopVerticals ?? [],
    // Impact tracking state
    impactTrackingState: (raw.impact_tracking_state ?? raw.impactTrackingState ?? 'Active') as 'Active' | 'Discontinued' | 'Hold',
  };
}

/**
 * Fetch all Top40 initiatives from database
 * Returns immediately with database values
 */
async function fetchInitiatives(): Promise<Metric[]> {
  try {
    const url = getApiUrl('/api/top40/initiatives');

    const response = await fetch(url, {
      method: 'GET',
      credentials: 'include',
      cache: 'no-store', // Prevent browser caching - always get fresh data from backend
      headers: {
        'Content-Type': 'application/json',
      },
    });

    if (!response.ok) {
      console.warn(`API returned ${response.status}, using mock data`);
      return mockMetrics;
    }

    const contentType = response.headers.get('content-type');
    if (!contentType || !contentType.includes('application/json')) {
      console.warn('API returned non-JSON, using mock data');
      return mockMetrics;
    }

    const data = await response.json();

    // Transform snake_case API response to camelCase
    const initiatives = (data.data || []).map((raw: any) => transformInitiative(raw));

    return initiatives.length > 0 ? initiatives : mockMetrics;
  } catch (error) {
    console.error('Database fetch failed, using mock data:', error);
    return mockMetrics;
  }
}

/**
 * Fetch live Midas metrics separately
 * Can fail without affecting database display
 */
async function fetchMidasMetrics(metricUrls: string[]): Promise<MidasBatchResponse> {
  try {
    // Only include actual Midas URLs (not placeholder text like "MIDAS Metric Onboarding WIP...")
    const validUrls = metricUrls.filter(metricUrl => {
      if (!metricUrl || metricUrl.trim().length === 0) return false;
      // Must be a valid URL starting with https://midas
      return metricUrl.startsWith('https://metrics.example.com') || metricUrl.startsWith('http://metrics.example.com');
    });

    if (validUrls.length === 0) {
      return { data: {} };
    }

    const url = getApiUrl('/api/top40/midas/metrics/batch');

    const response = await fetch(url, {
      method: 'POST',
      credentials: 'include',
      cache: 'no-store', // Prevent browser caching
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        metrics: validUrls.map(metricUrl => ({ metricUrl })),
      }),
    });

    if (!response.ok) {
      throw new Error(`Midas API returned ${response.status}`);
    }

    const data = await response.json();
    return data;
  } catch (error) {
    console.error('Midas fetch failed:', error);
    throw error; // Let caller handle the error
  }
}

/**
 * Merge Midas data into initiatives
 */
function mergeMidasData(initiatives: Metric[], midasData: MidasBatchResponse): Metric[] {
  const now = new Date().toISOString();

  return initiatives.map(initiative => ({
    ...initiative,
    successMetrics: (initiative.successMetrics || []).map(metric => {
      const hasMidasUrl = Boolean(metric.midasMetricUrl);
      const midasMetric = hasMidasUrl && midasData?.data?.[metric.midasMetricUrl!];

      // Detect unit type from metric name and current values (if not already set)
      const unit = metric.unit || detectUnitType(metric.name, metric.baseline);

      if (!midasMetric) {
        // No Midas data - mark as cached (preserve updated_at from API for display)
        return {
          ...metric,
          unit,
          isLive: metric.isLive ?? false,
          lastUpdated: metric.lastUpdated || metric.updated_at || metric.updatedAt || now,
        };
      }

      // Has Midas data - mark as live and update values
      return {
        ...metric,
        baseline: midasMetric?.['2025-12']?.rawValue?.toString() || metric.baseline,
        actualsJan26: midasMetric?.['2026-01']?.rawValue?.toString() || metric.actualsJan26,
        unit,
        isLive: true,
        lastUpdated: midasMetric?.['2026-01']?.timestamp || now,
      };
    }),
  }));
}

/**
 * Update an initiative
 */
async function updateInitiative(id: number, updates: InitiativeUpdateRequest): Promise<any> {
  try {
    const url = getApiUrl(`/api/top40/initiatives/${id}`);

    // Map camelCase frontend fields to snake_case backend column names.
    // Other fields (impactHealthFlag, tfLead, etc.) are already accepted by
    // the backend as camelCase via Pydantic aliases, but some fields
    // must be sent as their DB column names.
    const { aopImpact, aopFutureImpact, aopVerticals, impactTrackingState, ...rest } = updates;
    const payload: Record<string, unknown> = { ...rest };
    if (aopImpact !== undefined) payload.aop_impact = aopImpact;
    if (aopFutureImpact !== undefined) payload.aop_future_impact = aopFutureImpact;
    if (aopVerticals !== undefined) payload.aop_verticals = aopVerticals;
    if (impactTrackingState !== undefined) payload.impact_tracking_state = impactTrackingState;

    const response = await fetch(url, {
      method: 'PATCH',
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(payload),
    });

    if (!response.ok) {
      if (response.status === 403) {
        throw new Error('You do not have permission to update this initiative');
      }
      if (response.status === 404) {
        throw new Error('Initiative not found — it may have been removed or the data shown is from a local preview');
      }
      if (response.status === 422 || response.status === 400) {
        throw new Error('Invalid update — check the value you entered and try again');
      }
      if (response.status >= 500) {
        throw new Error('Server error — please try again in a moment');
      }
      throw new Error(`Update failed (${response.status})`);
    }

    // Return the response data so we can update the cache directly
    const data = await response.json();
    return data;
  } catch (error) {
    console.error('Update failed:', error);
    throw error;
  }
}

/**
 * Update a success metric (baseline, target, or midasMetricUrl)
 */
export interface UpdateSuccessMetricRequest {
  /** Legacy fields — still supported by backend during transition */
  baseline?: string;
  target?: string;
  midasMetricUrl?: string;
  name?: string;
  expectedJan26?: string;
  /** Period-aware fields — new backend API */
  period?: string;           // 'YYYY-MM'; defaults to lastCompletePeriod if omitted
  expectedValue?: number | null;   // null clears the expected value for the period
  actualValue?: number | null;
  aggregationType?: 'latest' | 'cumulative_sum' | 'average';
  hasMidasMetric?: boolean;
  unitType?: 'number' | 'percentage' | 'currency' | 'duration' | 'text';
}

async function updateSuccessMetric(
  initiativeId: number,
  metricName: string,
  updates: UpdateSuccessMetricRequest,
  metricId?: number
): Promise<void> {
  try {
    // Prefer the numeric DB ID — name-based lookup is unreliable when names contain spaces/special chars
    const metricKey = metricId != null ? String(metricId) : encodeURIComponent(metricName);
    const url = getApiUrl(`/api/top40/initiatives/${initiativeId}/metrics/${metricKey}`);

    const response = await fetch(url, {
      method: 'PATCH',
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(updates),
    });

    if (!response.ok) {
      if (response.status === 403) {
        throw new Error('You do not have permission to update this metric');
      }
      if (response.status === 404) {
        throw new Error('Metric record not found — the initiative may be from a local preview or the metric name has changed in the database');
      }
      if (response.status === 422 || response.status === 400) {
        // Try to surface the Pydantic / backend validation detail
        let detail = 'Invalid value — check the input and try again';
        try {
          const body = await response.clone().json();
          // FastAPI/Pydantic returns { detail: [...] } or { detail: "..." }
          if (typeof body?.detail === 'string') {
            detail = body.detail;
          } else if (Array.isArray(body?.detail) && body.detail.length > 0) {
            detail = body.detail.map((d: { msg?: string }) => d.msg ?? String(d)).join('; ');
          } else if (typeof body?.message === 'string') {
            detail = body.message;
          }
        } catch { /* ignore parse error, use default */ }
        throw new Error(detail);
      }
      if (response.status >= 500) {
        throw new Error('Server error — please try again in a moment');
      }
      throw new Error(`Failed to update metric (${response.status})`);
    }
  } catch (error) {
    console.error('Update metric failed:', error);
    throw error;
  }
}

/**
 * Trigger manual Midas refresh (Admin only)
 */
async function triggerMidasRefresh(): Promise<MidasRefreshResponse> {
  const url = getApiUrl('/api/top40/midas/refresh');
  console.log('[top40] Attempting Midas refresh:', { url, timestamp: new Date().toISOString() });

  try {
    const response = await fetch(url, {
      method: 'POST',
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
      },
    });

    console.log('[top40] Midas refresh response:', {
      status: response.status,
      statusText: response.statusText,
      headers: Object.fromEntries(response.headers.entries())
    });

    if (!response.ok) {
      if (response.status === 403) {
        throw new Error('You do not have permission to trigger a refresh');
      }
      if (response.status === 429) {
        throw new Error('Rate limit exceeded. Please wait before refreshing again.');
      }
      throw new Error(`Failed to refresh: ${response.statusText}`);
    }

    const data = await response.json();
    console.log('[top40] Midas refresh successful:', data);
    return data;
  } catch (error) {
    // Enhanced error logging
    console.error('[top40] Midas refresh failed:', {
      error,
      errorName: error instanceof Error ? error.name : 'Unknown',
      errorMessage: error instanceof Error ? error.message : String(error),
      url,
      timestamp: new Date().toISOString(),
      navigator: {
        onLine: navigator.onLine,
        userAgent: navigator.userAgent
      }
    });
    throw error;
  }
}

export interface CreateCycleRequest {
  name: string;
  half: 'H1' | 'H2';
  year: number;
  startMonth: string;
  endMonth: string;
  baselineMonth: string;
  baselineLabel: string;
  targetLabel: string;
  currentPeriod: string;
}

export interface SnapshotSummary {
  id: number;
  reportingCycleId: number;
  snapshotType: 'biweekly_2nd' | 'biweekly_16th' | 'monthly_28th' | 'manual';
  snapshotDate: string;
  takenBy: string | null;
  createdAt: string;
}

/**
 * Fetch all reporting cycles (for the period picker dropdown).
 */
async function fetchCycles(): Promise<ReportingCycle[]> {
  const url = getApiUrl('/api/top40/reporting-cycles');
  const response = await fetch(url, {
    method: 'GET',
    credentials: 'include',
    cache: 'no-store',
    headers: { 'Content-Type': 'application/json' },
  });

  if (!response.ok) {
    throw new Error(`Failed to fetch reporting cycles: ${response.status}`);
  }

  const data = await response.json();
  return data.data || [];
}

/**
 * Create a new reporting cycle (Admin only).
 */
async function createReportingCycle(payload: CreateCycleRequest): Promise<ReportingCycle> {
  const url = getApiUrl('/api/top40/reporting-cycles');
  const response = await fetch(url, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    if (response.status === 403) throw new Error('You do not have permission to create a reporting cycle');
    if (response.status === 409) throw new Error('A reporting cycle with this configuration already exists');
    throw new Error(`Failed to create reporting cycle (${response.status})`);
  }

  return response.json();
}

/**
 * Trigger a manual snapshot of the current table state (Admin only).
 */
async function triggerManualSnapshot(): Promise<SnapshotSummary> {
  const url = getApiUrl('/api/top40/metrics-snapshots');
  const response = await fetch(url, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
  });

  if (!response.ok) {
    if (response.status === 403) throw new Error('You do not have permission to take a snapshot');
    throw new Error(`Failed to trigger snapshot (${response.status})`);
  }

  return response.json();
}

/**
 * Fetch snapshot list for a reporting cycle (Admin only).
 */
async function fetchSnapshots(cycleId: number): Promise<SnapshotSummary[]> {
  const url = getApiUrl(`/api/top40/metrics-snapshots?cycle_id=${cycleId}`);
  const response = await fetch(url, {
    method: 'GET',
    credentials: 'include',
    cache: 'no-store',
    headers: { 'Content-Type': 'application/json' },
  });

  if (!response.ok) {
    throw new Error(`Failed to fetch snapshots (${response.status})`);
  }

  const data = await response.json();
  return data.data || [];
}

/**
 * Fetch a single snapshot's full data payload (for historical view).
 */
async function fetchSnapshotById(snapshotId: number): Promise<{ id: number; data: any }> {
  const url = getApiUrl(`/api/top40/metrics-snapshots/${snapshotId}`);
  const response = await fetch(url, {
    method: 'GET',
    credentials: 'include',
    cache: 'no-store',
    headers: { 'Content-Type': 'application/json' },
  });

  if (!response.ok) {
    throw new Error(`Failed to fetch snapshot (${response.status})`);
  }

  return response.json();
}

/**
 * Fetch the currently active reporting cycle.
 * Drives column headers and Midas period range on the frontend.
 */
async function fetchActiveCycle(): Promise<ReportingCycle> {
  const url = getApiUrl('/api/top40/reporting-cycles/active');
  const response = await fetch(url, {
    method: 'GET',
    credentials: 'include',
    cache: 'no-store',
    headers: { 'Content-Type': 'application/json' },
  });

  if (!response.ok) {
    throw new Error(`Failed to fetch active reporting cycle: ${response.status}`);
  }

  return response.json();
}

// ─── Admin stat interfaces ────────────────────────────────────────────────────

export interface MomStatEntry {
  period: string;
  snapshotDate?: string; // Fallback when period is empty
  snapshotId?: number;
  snapshotType?: string;
  achieved: number;
  onTrack: number;
  atRisk: number;
  targetMissed?: number; // NEW: Initiatives that missed their target
  impactWIP: number;
  notLaunched: number;
  notFilled: number;
  total: number;
}

export interface DataProgressEntry {
  pa: string; // PST PA / Owner name
  tfLead?: string; // Tech Family name for Tech Family-level grouping
  totalInitiatives: number;
  healthFlagFilled: number;
  summaryFilled: number;
  // Enhanced compliance tracking fields
  liveFetchCount?: number; // Initiatives using automated/live metrics
  manualUpdateCount?: number; // Initiatives requiring manual updates
  lastUpdated?: string; // ISO timestamp for follow-up timeline
}

async function fetchMomStats(cycleId: number): Promise<MomStatEntry[]> {
  const base = getBaseUrl();
  const response = await fetch(`${base}/api/top40/admin/mom-stats?cycle_id=${cycleId}`, {
    credentials: 'include',
  });
  if (!response.ok) {
    throw new Error(`Failed to fetch MoM stats: ${response.status}`);
  }
  const json = await response.json();
  return json.data ?? json;
}

async function fetchDataProgress(cycleId: number, period: string): Promise<DataProgressEntry[]> {
  const base = getBaseUrl();
  const response = await fetch(
    `${base}/api/top40/admin/data-progress?cycle_id=${cycleId}&period=${period}`,
    { credentials: 'include' }
  );
  if (!response.ok) {
    throw new Error(`Failed to fetch data progress: ${response.status}`);
  }
  const json = await response.json();
  console.log('[top40] fetchDataProgress raw response:', json);
  return json.data ?? json;
}

/**
 * Manually update the actual value for a metric for a given period.
 * Admin-only. Backend rejects if the metric has a Midas source configured.
 *
 * When the user enters multi-dimension text (e.g. "Android: 20.9%\niOS: 17.6%"),
 * the frontend parses it into structured dimension_actuals so MoM can be computed.
 * The backend is expected to persist dimension_actuals when present in the payload.
 */
export interface DimensionActualPayload {
  label: string;
  raw_value: number;
  formatted: string;
}

type ActualPayload =
  | { actualValue: number | null }
  | { actualFormatted: string; dimensionActuals?: DimensionActualPayload[] };

async function updateActualValue(
  initiativeId: number,
  metricId: number,
  payload: ActualPayload,
  period: string,
): Promise<void> {
  const url = getApiUrl(`/api/top40/initiatives/${initiativeId}/metrics/${metricId}`);
  const response = await fetch(url, {
    method: 'PATCH',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      ...payload,
      period,
      source: 'manual',
      // Include structured dimension_actuals when parsed from multi-dim formatted text
      ...('dimensionActuals' in payload && payload.dimensionActuals
        ? { dimension_actuals: payload.dimensionActuals }
        : {}),
    }),
  });
  if (!response.ok) {
    if (response.status === 400) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body?.detail ?? 'Invalid request — actualValue and actualFormatted cannot both be set');
    }
    if (response.status === 403) throw new Error('You do not have permission to update actuals, or this metric uses Midas as its data source');
    if (response.status === 404) throw new Error('Metric not found');
    throw new Error(`Failed to update actual value (${response.status})`);
  }
}

export interface MidasDimension {
  /** Midas dimension parameter name, e.g. "vertical", "metric_time_1mo" */
  key: string;
  displayOrder: number;
}

/**
 * Key-value map of dimension parameter → filter value(s).
 * A string means equality (=); an array means IN — backend treats it as OR.
 * Examples:
 *   { "vertical": "EnterpriseMart" }           → vertical = EnterpriseMart
 *   { "user_type": ["PAX", "DAX"] }      → user_type IN (PAX, DAX)
 *   { "user_type": ["PAX","DAX"], "vertical": "EnterpriseMart" }  → both applied as AND
 */
export type DimensionFilters = Record<string, string | string[]>;


/**
 * Save the dimension config for a metric.
 * The backend uses the metric's existing midasMetricUrl as the base URL,
 * groups results by `dimensions[].key`, and narrows with `dimensionFilters`.
 *
 * Shape sent:
 *   { dimensions: [{ key, displayOrder }], dimensionFilters: { vertical: "EnterpriseMart" } }
 */
async function updateMetricDimensions(
  initiativeId: number,
  metricId: number,
  dimensions: MidasDimension[],
  dimensionFilters: DimensionFilters = {},
): Promise<void> {
  const url = getApiUrl(`/api/top40/initiatives/${initiativeId}/metrics/${metricId}/midas-dimensions`);
  const response = await fetch(url, {
    method: 'PUT',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ dimensions, dimensionFilters }),
  });
  if (!response.ok) {
    if (response.status === 403) throw new Error('You do not have permission to update metric dimensions');
    throw new Error(`Failed to update dimensions (${response.status})`);
  }
}

/**
 * Notification/Deadline Configuration
 */
export interface NotificationConfig {
  id: number;
  monthlyRefreshDay: number;
  deadlineDay: number;
  reminders: {
    days7: boolean;
    days3: boolean;
    days1: boolean;
    dayOf: boolean;
  };
  slackEnabled?: boolean;
  slackAdminChannelId?: string;
  slackReminderChannelId?: string;
  updatedAt: string;
  updatedBy?: string;
}

/**
 * Monthly Refresh Status (for emergency override)
 */
export interface MonthlyRefreshStatus {
  status: 'blocked' | 'healthy' | 'no_active_cycle';
  currentDay: number;
  refreshDay: number;
  isRefreshDay: boolean;
  yesterdayDay: number;
  hasAutomatedSnapshot: boolean;
  automatedSnapshotId: number | null;
  hasManualSnapshot: boolean;
  manualSnapshotId: number | null;
  needsManualIntervention: boolean;
  message: string;
}

/**
 * Emergency Monthly Refresh Result
 */
export interface EmergencyRefreshResult {
  snapshotCreated: boolean;
  snapshotId: number | null;
  cleared: boolean;
  clearedCount: number;
}

/**
 * History Entry for SCD Type 2 Audit Trail
 */
export interface HistoryEntry {
  historyId: number;
  initiativeId?: number;
  metricId?: number;
  period?: string;
  fieldName: string;
  oldValue: string | null;
  newValue: string | null;
  changedBy: string;
  changedAt: string;
  source: string;
}

/**
 * Cell Note for metric fields (Google Sheets-style notes)
 */
export interface MetricNote {
  noteId: number;
  metricId: number;
  initiativeId: number;
  fieldName: string; // 'name', 'baseline', or 'target'
  noteText: string;
  createdBy: string;
  createdAt: string;
  updatedBy: string;
  updatedAt: string;
}

/**
 * Send Reminders Request/Response
 * Reminders are posted to the configured Slack reminder channel (not DMs)
 */
export interface SendRemindersRequest {
  initiativeIds: number[];
  cycleId: number;
}

export interface SendRemindersResponse {
  success: boolean;
  sent: number;
  failed: number;
  channelName?: string;
  failures?: Array<{
    initiativeId: number;
    initiativeName: string;
    error: string;
  }>;
}

/**
 * Notification Templates for Slack messages
 */
export interface NotificationTemplate {
  id: number;
  templateType: 'manual_reminder' | '7d_reminder' | '3d_reminder' | '1d_reminder' | 'dayof_reminder' | 'snapshot_notification' | 'slack_template_reminder' | 'slack_template_snapshot';
  templateContent: string;
  isActive: boolean;
  updatedAt: string;
  updatedBy?: string;
}

export interface UpdateTemplateRequest {
  templateContent: string;
}

/**
 * Snapshot Notification Request/Response
 */
export interface SnapshotNotificationRequest {
  cycleId: number;
  snapshotId: number;
}

export interface SnapshotNotificationResponse {
  success: boolean;
  channelName: string;
}

async function fetchNotificationConfig(): Promise<NotificationConfig> {
  const url = getApiUrl('/api/top40/admin/notification-config');
  const response = await fetch(url, {
    credentials: 'include',
  });
  if (!response.ok) {
    if (response.status === 403) throw new Error('You do not have permission to access notification config');
    throw new Error(`Failed to fetch notification config (${response.status})`);
  }
  return response.json();
}

async function updateNotificationConfig(config: {
  monthlyRefreshDay: number;
  deadlineDay: number;
  reminders: {
    days7: boolean;
    days3: boolean;
    days1: boolean;
    dayOf: boolean;
  };
}): Promise<NotificationConfig> {
  const url = getApiUrl('/api/top40/admin/notification-config');
  const response = await fetch(url, {
    method: 'PUT',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(config),
  });
  if (!response.ok) {
    if (response.status === 403) throw new Error('You do not have permission to update notification config');
    if (response.status === 400) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body?.error ?? 'Invalid configuration');
    }
    throw new Error(`Failed to update notification config (${response.status})`);
  }
  return response.json();
}

/**
 * Check monthly refresh status (Admin only).
 * Returns whether manual intervention is needed for monthly data clearing.
 */
async function fetchMonthlyRefreshStatus(): Promise<MonthlyRefreshStatus> {
  const url = getApiUrl('/api/top40/admin/monthly-refresh-status');
  const response = await fetch(url, {
    method: 'GET',
    credentials: 'include',
    cache: 'no-store',
    headers: { 'Content-Type': 'application/json' },
  });
  if (!response.ok) {
    if (response.status === 403) throw new Error('You do not have permission to check monthly refresh status');
    throw new Error(`Failed to fetch monthly refresh status (${response.status})`);
  }
  return response.json();
}

/**
 * Emergency monthly refresh override (Admin only).
 * Manually triggers monthly data clearing with optional snapshot.
 */
async function emergencyMonthlyRefresh(options: {
  takeSnapshotFirst?: boolean;
  forceWithoutSnapshot?: boolean;
}): Promise<EmergencyRefreshResult> {
  const params = new URLSearchParams();
  if (options.takeSnapshotFirst !== undefined) {
    params.append('take_snapshot_first', String(options.takeSnapshotFirst));
  }
  if (options.forceWithoutSnapshot) {
    params.append('force_without_snapshot', 'true');
  }

  const url = getApiUrl(`/api/top40/admin/emergency-monthly-refresh?${params.toString()}`);
  const response = await fetch(url, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
  });

  if (!response.ok) {
    if (response.status === 403) {
      throw new Error('You do not have permission to perform emergency monthly refresh');
    }
    if (response.status === 400) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body?.detail ?? 'Invalid request or data already cleared today');
    }
    throw new Error(`Failed to perform emergency monthly refresh (${response.status})`);
  }

  return response.json();
}

/**
 * Fetch change history for an initiative field (Admin only - requires OAuth role).
 * Tracks changes to Impact Health Flag, Impact Summary, etc.
 * Defaults to 10 most recent changes.
 */
async function fetchInitiativeHistory(
  initiativeId: number,
  fieldName?: string,
  limit = 10,
  offset = 0
): Promise<{ data: HistoryEntry[]; total: number }> {
  const params = new URLSearchParams();
  if (fieldName) params.append('field_name', fieldName);
  params.append('limit', String(limit));
  params.append('offset', String(offset));

  const url = getApiUrl(`/api/top40/initiatives/${initiativeId}/history?${params}`);
  const response = await fetch(url, {
    method: 'GET',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
  });

  if (!response.ok) {
    if (response.status === 403) throw new Error('Admin access required to view change history');
    if (response.status === 404) throw new Error('Initiative not found');
    throw new Error(`Failed to fetch history (${response.status})`);
  }

  return response.json();
}

/**
 * Fetch change history for a metric field (Admin only - requires OAuth role).
 * Tracks changes to Baseline, Target, Metric Name, Midas URL.
 * Defaults to 10 most recent changes.
 */
async function fetchMetricHistory(
  initiativeId: number,
  metricId: number,
  fieldName?: string,
  limit = 10,
  offset = 0
): Promise<{ data: HistoryEntry[]; total: number }> {
  const params = new URLSearchParams();
  if (fieldName) params.append('field_name', fieldName);
  params.append('limit', String(limit));
  params.append('offset', String(offset));

  const url = getApiUrl(`/api/top40/initiatives/${initiativeId}/metrics/${metricId}/history?${params}`);
  const response = await fetch(url, {
    method: 'GET',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
  });

  if (!response.ok) {
    if (response.status === 403) throw new Error('Admin access required to view change history');
    if (response.status === 404) throw new Error('Metric not found');
    throw new Error(`Failed to fetch metric history (${response.status})`);
  }

  return response.json();
}

/**
 * Fetch change history for actual values (Admin only - requires OAuth role).
 * Tracks changes to manual actuals (numeric and text-based).
 * Defaults to 10 most recent changes.
 */
async function fetchActualHistory(
  initiativeId: number,
  metricId: number,
  period?: string,
  limit = 10,
  offset = 0
): Promise<{ data: HistoryEntry[]; total: number }> {
  const params = new URLSearchParams();
  if (period) params.append('period', period);
  params.append('limit', String(limit));
  params.append('offset', String(offset));

  const url = getApiUrl(`/api/top40/initiatives/${initiativeId}/metrics/${metricId}/actuals/history?${params}`);
  const response = await fetch(url, {
    method: 'GET',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
  });

  if (!response.ok) {
    if (response.status === 403) throw new Error('Admin access required to view change history');
    if (response.status === 404) throw new Error('Metric not found');
    throw new Error(`Failed to fetch actual history (${response.status})`);
  }

  return response.json();
}

/**
 * Fetch all notes for a specific metric.
 * Available to all authenticated users (read-only for non-admins).
 */
async function fetchMetricNotes(
  initiativeId: number,
  metricId: number
): Promise<MetricNote[]> {
  const url = getApiUrl(`/api/top40/initiatives/${initiativeId}/metrics/${metricId}/notes`);
  const response = await fetch(url, {
    method: 'GET',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
  });

  if (!response.ok) {
    if (response.status === 404) throw new Error('Metric not found');
    throw new Error(`Failed to fetch notes (${response.status})`);
  }

  const data = await response.json();

  // Handle various response formats from backend
  if (Array.isArray(data)) {
    // Direct array: [...]
    return data;
  } if (data && Array.isArray(data.data)) {
    // Wrapped in data: { data: [...] }
    return data.data;
  } if (data && Array.isArray(data.notes)) {
    // Wrapped in notes: { notes: [...] }
    return data.notes;
  } if (data && typeof data === 'object' && !Array.isArray(data)) {
    // Check if it's a wrapped object: { data: {...} }
    const innerData = data.data || data;

    // Check if it's an object with field names as keys (e.g., {name: {...}, baseline: {...}, target: {...}})
    if (innerData && typeof innerData === 'object' && !Array.isArray(innerData)) {
      // Transform object of notes into array
      const notesArray: MetricNote[] = Object.entries(innerData)
        .filter(([, noteData]) => noteData && typeof noteData === 'object')
        .map(([fieldName, noteData]) => ({ ...(noteData as MetricNote), fieldName }));

      if (notesArray.length > 0) {
        return notesArray;
      }
    }

    // Fallback: treat as single note object
    return [innerData as MetricNote];
  }

  console.warn('Unexpected notes response format:', data);
  return [];
}

/**
 * Save (create or update) a note for a specific metric field.
 * Admin only - requires OAuth role or OmniAgent super admin.
 */
async function saveMetricNote(
  initiativeId: number,
  metricId: number,
  fieldName: string,
  noteText: string
): Promise<MetricNote> {
  const url = getApiUrl(`/api/top40/initiatives/${initiativeId}/metrics/${metricId}/notes`);
  const response = await fetch(url, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ fieldName, noteText }),
  });

  if (!response.ok) {
    if (response.status === 403) throw new Error('Admin access required to save notes');
    if (response.status === 404) throw new Error('Metric not found');
    if (response.status === 400) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body?.error ?? 'Invalid note data');
    }
    throw new Error(`Failed to save note (${response.status})`);
  }

  return response.json();
}

/**
 * Delete a note for a specific metric field.
 * Admin only - requires OAuth role or OmniAgent super admin.
 */
async function deleteMetricNote(
  initiativeId: number,
  metricId: number,
  fieldName: string
): Promise<void> {
  const url = getApiUrl(`/api/top40/initiatives/${initiativeId}/metrics/${metricId}/notes/${fieldName}`);
  const response = await fetch(url, {
    method: 'DELETE',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
  });

  if (!response.ok) {
    if (response.status === 403) throw new Error('Admin access required to delete notes');
    if (response.status === 404) throw new Error('Note not found');
    throw new Error(`Failed to delete note (${response.status})`);
  }
}

/**
 * Send Slack reminders to selected initiatives.
 * Admin only - requires OAuth role or OmniAgent super admin.
 */
async function sendReminders(payload: SendRemindersRequest): Promise<SendRemindersResponse> {
  const url = getApiUrl('/api/top40/admin/send-reminders');
  const response = await fetch(url, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    if (response.status === 403) throw new Error('Admin access required to send reminders');
    throw new Error(`Failed to send reminders (${response.status})`);
  }

  return response.json();
}

/**
 * Fetch all notification templates.
 * Admin only - requires OAuth role or OmniAgent super admin.
 */
async function fetchNotificationTemplates(): Promise<NotificationTemplate[]> {
  const url = getApiUrl('/api/top40/admin/notification-templates');
  const response = await fetch(url, {
    method: 'GET',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
  });

  if (!response.ok) {
    if (response.status === 403) throw new Error('Admin access required to fetch templates');
    throw new Error(`Failed to fetch templates (${response.status})`);
  }

  const data = await response.json();

  // Backend might return { templates: [...] } or just [...]
  const templates = Array.isArray(data) ? data : (data.templates || []);

  if (!Array.isArray(templates)) {
    throw new Error('Invalid response format: expected array of templates');
  }

  return templates;
}

/**
 * Update a specific notification template.
 * Admin only - requires OAuth role or OmniAgent super admin.
 */
async function updateNotificationTemplate(
  templateType: string,
  data: UpdateTemplateRequest
): Promise<NotificationTemplate> {
  const url = getApiUrl(`/api/top40/admin/notification-templates/${templateType}`);
  const response = await fetch(url, {
    method: 'PUT',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });

  if (!response.ok) {
    if (response.status === 403) throw new Error('Admin access required to update template');
    throw new Error(`Failed to update template (${response.status})`);
  }

  return response.json();
}

/**
 * Send snapshot notification to configured admin Slack channel.
 * Admin only - requires OAuth role or OmniAgent super admin.
 */
async function sendSnapshotNotification(
  payload: SnapshotNotificationRequest
): Promise<SnapshotNotificationResponse> {
  const url = getApiUrl('/api/top40/admin/send-snapshot-notification');
  const response = await fetch(url, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    if (response.status === 403) throw new Error('Admin access required to send snapshot notification');
    throw new Error(`Failed to send snapshot notification (${response.status})`);
  }

  return response.json();
}

/**
 * Update multiple Midas URLs for a metric
 * Can include both primary and secondary URLs
 */
async function updateMidasUrls(
  initiativeId: number,
  metricId: number,
  payload: {
    primaryUrl: string;
    secondaryUrl?: string;
    allowMultipleMidasUrls?: boolean;
  }
): Promise<MetricDetail> {
  const url = getApiUrl(`/api/top40/initiatives/${initiativeId}/metrics/${metricId}/midas-urls`);
  const response = await fetch(url, {
    method: 'PUT',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    if (response.status === 403) throw new Error('You do not have permission to update Midas URLs');
    throw new Error(`Failed to update Midas URLs (${response.status})`);
  }

  return response.json();
}

/**
 * Update Midas dimensions for a specific URL (primary or secondary)
 * When multiple URLs are enabled, dimensions can be configured per URL
 */
async function updateMetricDimensionsPerUrl(
  initiativeId: number,
  metricId: number,
  urlType: 'primary' | 'secondary',
  dimensions: MidasDimension[],
  dimensionFilters: DimensionFilters = {},
): Promise<void> {
  const url = getApiUrl(`/api/top40/initiatives/${initiativeId}/metrics/${metricId}/midas-dimensions-per-url`);
  const response = await fetch(url, {
    method: 'PUT',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ urlType, dimensions, dimensionFilters }),
  });
  if (!response.ok) {
    if (response.status === 403) throw new Error('You do not have permission to update metric dimensions');
    throw new Error(`Failed to update dimensions (${response.status})`);
  }
}

/**
 * Enable or disable multiple Midas URLs for an initiative
 * Admin only - requires topx-impact-score-card-admin LDAP group
 */
async function updateMidasConfig(
  initiativeId: number,
  metricId: number,
  payload: {
    allowMultipleMidasUrls: boolean;
  }
): Promise<Metric | void> {
  const url = getApiUrl(`/api/top40/admin/initiatives/${initiativeId}/metrics/${metricId}/midas-urls/allow-multiple`);
  const response = await fetch(url, {
    method: 'PATCH',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    const errorText = await response.text();
    if (response.status === 403) throw new Error('Admin access required to manage Midas configuration');
    throw new Error(`Failed to update Midas configuration (${response.status}): ${errorText}`);
  }

  // Try to parse response if backend returns updated metric
  try {
    const data = await response.json();
    if (data && data.data) {
      return transformInitiative(data.data);
    }
    return undefined;
  } catch (e) {
    // Response might not be JSON, which is fine - just return void
    return undefined;
  }
}

/**
 * Fetch Midas configuration audit trail
 * Admin only - shows which initiatives have multiple URLs enabled and who enabled them
 */
async function fetchMidasConfigAudit(): Promise<Array<{
  initiativeId: number;
  initiativeName: string;
  allowMultipleMidasUrls: boolean;
  enabledBy: string;
  enabledAt: string;
  disabledAt?: string;
}>> {
  const url = getApiUrl('/api/top40/admin/midas-config-audit');
  const response = await fetch(url, {
    method: 'GET',
    credentials: 'include',
  });

  if (!response.ok) {
    if (response.status === 403) throw new Error('Admin access required to view audit trail');
    throw new Error(`Failed to fetch audit trail (${response.status})`);
  }

  return response.json();
}

async function recordPageVisit(): Promise<void> {
  const url = getApiUrl('/api/top40/page-visit');
  await fetch(url, { method: 'POST', credentials: 'include' });
}

// ─── Re-knew Configuration ────────────────────────────────────────────────────

export interface ReknewSystemPrompt {
  content: string;
  is_override: boolean;
  updated_at: string | null;
  updated_by: string | null;
}

export interface ReknewDocument {
  id: number;
  drive_file_name: string;
  mime_type: string;
  web_view_link: string;
  is_active: boolean;
  last_fetched_at: string | null;
  last_fetch_status: 'ok' | 'error' | null;
  fetch_error: string | null;
  token_estimate: number | null;
  anchor_user_id: string;
  updated_at: string;
}

async function fetchReknewSystemPrompt(): Promise<ReknewSystemPrompt> {
  const url = getApiUrl('/api/top40/admin/reknew-config/system-prompt');
  const response = await fetch(url, { credentials: 'include' });
  if (!response.ok) {
    if (response.status === 403) throw new Error('Admin access required');
    throw new Error(`Failed to fetch system prompt (${response.status})`);
  }
  return response.json();
}

async function updateReknewSystemPrompt(content: string): Promise<ReknewSystemPrompt> {
  const url = getApiUrl('/api/top40/admin/reknew-config/system-prompt');
  const response = await fetch(url, {
    method: 'PUT',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ content }),
  });
  if (!response.ok) {
    if (response.status === 403) throw new Error('Admin access required');
    throw new Error(`Failed to update system prompt (${response.status})`);
  }
  return response.json();
}

async function resetReknewSystemPrompt(): Promise<void> {
  const url = getApiUrl('/api/top40/admin/reknew-config/system-prompt');
  const response = await fetch(url, { method: 'DELETE', credentials: 'include' });
  if (!response.ok) {
    if (response.status === 403) throw new Error('Admin access required');
    throw new Error(`Failed to reset system prompt (${response.status})`);
  }
}

async function fetchReknewDocuments(): Promise<ReknewDocument[]> {
  const url = getApiUrl('/api/top40/admin/reknew-config/documents');
  const response = await fetch(url, { credentials: 'include' });
  if (!response.ok) {
    if (response.status === 403) throw new Error('Admin access required');
    throw new Error(`Failed to fetch documents (${response.status})`);
  }
  const data = await response.json();
  return Array.isArray(data) ? data : (data.data ?? []);
}

export interface GoogleAuthStatus {
  connected: boolean;
  email?: string;
}

async function fetchGoogleAuthStatus(): Promise<GoogleAuthStatus> {
  const url = getApiUrl('/auth/google/status');
  const response = await fetch(url, { credentials: 'include' });
  if (!response.ok) throw new Error(`Failed to check Google auth status (${response.status})`);
  return response.json();
}

function getGoogleOAuthUrl(): string {
  return getApiUrl('/auth/google/login?popup=true&frontend=omniagent-web&return_to=reknew_config');
}

async function addReknewDocument(payload: { drive_url: string }): Promise<ReknewDocument> {
  const url = getApiUrl('/api/top40/admin/reknew-config/documents');
  const response = await fetch(url, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ drive_url: payload.drive_url, max_chars: 30000 }),
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const err = new Error(body?.detail ?? `Failed to add document (${response.status})`);
    if (response.status === 403) (err as any).isGoogleAuthError = true;
    throw err;
  }
  return response.json();
}

async function patchReknewDocument(id: number, is_active: boolean): Promise<ReknewDocument> {
  const url = getApiUrl(`/api/top40/admin/reknew-config/documents/${id}`);
  const response = await fetch(url, {
    method: 'PATCH',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ is_active }),
  });
  if (!response.ok) {
    if (response.status === 403) throw new Error('Admin access required');
    throw new Error(`Failed to update document (${response.status})`);
  }
  return response.json();
}

async function refreshReknewDocument(id: number): Promise<ReknewDocument> {
  const url = getApiUrl(`/api/top40/admin/reknew-config/documents/${id}/refresh`);
  const response = await fetch(url, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
  });
  if (!response.ok) {
    if (response.status === 403) throw new Error('Admin access required');
    throw new Error(`Failed to refresh document (${response.status})`);
  }
  return response.json();
}

async function deleteReknewDocument(id: number): Promise<void> {
  const url = getApiUrl(`/api/top40/admin/reknew-config/documents/${id}`);
  const response = await fetch(url, { method: 'DELETE', credentials: 'include' });
  if (!response.ok) {
    if (response.status === 403) throw new Error('Admin access required');
    throw new Error(`Failed to delete document (${response.status})`);
  }
}

// Export as an object to maintain API compatibility with existing code
export const top40Service = {
  fetchInitiatives,
  fetchMidasMetrics,
  mergeMidasData,
  updateInitiative,
  updateSuccessMetric,
  triggerMidasRefresh,
  fetchActiveCycle,
  fetchCycles,
  createReportingCycle,
  triggerManualSnapshot,
  fetchSnapshots,
  fetchSnapshotById,
  fetchMomStats,
  fetchDataProgress,
  updateActualValue,
  updateMetricDimensions,
  fetchNotificationConfig,
  updateNotificationConfig,
  fetchMonthlyRefreshStatus,
  emergencyMonthlyRefresh,
  fetchInitiativeHistory,
  fetchMetricHistory,
  fetchActualHistory,
  fetchMetricNotes,
  saveMetricNote,
  deleteMetricNote,
  sendReminders,
  fetchNotificationTemplates,
  updateNotificationTemplate,
  sendSnapshotNotification,
  updateMidasUrls,
  updateMetricDimensionsPerUrl,
  updateMidasConfig,
  fetchMidasConfigAudit,
  recordPageVisit,
  fetchReknewSystemPrompt,
  updateReknewSystemPrompt,
  resetReknewSystemPrompt,
  fetchGoogleAuthStatus,
  getGoogleOAuthUrl,
  fetchReknewDocuments,
  addReknewDocument,
  patchReknewDocument,
  refreshReknewDocument,
  deleteReknewDocument,
};

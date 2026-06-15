/**
 * Shared helper functions for cloning funnel analyses
 * Used by both explore/index.tsx and shared/index.tsx
 */

export interface StateEventOption {
  scope: string;
  scopeName: string;
  stateName: string;
  eventName: string;
  eventWhere?: string;
}

export interface FunnelStep {
  id: string;
  // Old single-event fields (backward compatibility)
  sourceScope?: string;
  sourceScopeName?: string;
  sourceStateName?: string;
  sourceEventName?: string;
  sourceEventParam?: string;
  sourceEventWhere?: string;
  targetScope?: string;
  targetScopeName?: string;
  targetStateName?: string;
  targetEventName?: string;
  targetEventParam?: string;
  targetEventWhere?: string;
  // New multi-event fields (multi-state-selection feature)
  sourceEvents?: StateEventOption[];
  targetEvents?: StateEventOption[];
  // Image data for screenshot visualization
  sourceImages?: Array<{
    imageURL: string;
    annotation?: string;
    description?: string;
    updatedBy?: string;
    updatedAt?: number;
    grabDesignID?: string;
    source?: string;
    contentHash?: number;
    aiAnnotationStatus?: string;
  }>;
  targetImages?: Array<{
    imageURL: string;
    annotation?: string;
    description?: string;
    updatedBy?: string;
    updatedAt?: number;
    grabDesignID?: string;
    source?: string;
    contentHash?: number;
    aiAnnotationStatus?: string;
  }>;
}

export interface TableConfig {
  table_name: string;
  user_id_expr: string;
  session_id_expr: string;
  timestamp_expr: string;
  date_partition_expr: string;
  scope_expr: string;
  state_expr: string;
  event_expr: string;
  city_id_expr: string;
  ost_expr?: string;
}

export interface CloneAnalysisState {
  queryParams: {
    startDate: string;
    endDate: string;
    countryCode: string[];
    cityName: string[];
    osType: string[];
    analysisPrompt: string;
    appType: 'dax' | 'pax' | 'mex' | 'all';
    funnelSteps: FunnelStep[];
    selectedTable?: string;
    customTableConfig?: TableConfig;
    partition?: string;
    metric?: 'users' | 'sessions' | 'custom';
    customMetricExpression?: string;
    customMetricLabel?: string;
  };
  queryName: string;
  analysisId: string | undefined;
  funnelSteps: FunnelStep[];
  visualizationType: string;
  metricType: 'users' | 'sessions' | 'custom';
  currentPartition: string;
  queryResults: Record<string, unknown>[];
  aiInsights: string;
  availablePartitions: string[];
  trend_line_results?: {
    data_points?: any[];
    pair_summaries?: any[];
    available_partition_values?: string[];
    available_countries?: string[];
  };
}

/**
 * Normalize date format to YYYY-MM-DD
 */
const normalizeDateFormat = (dateStr: string): string => {
  if (!dateStr) return '';
  try {
    const date = new Date(dateStr);
    if (Number.isNaN(date.getTime())) return dateStr;
    return date.toISOString().split('T')[0];
  } catch (e) {
    console.warn('Failed to normalize date format:', dateStr);
    return dateStr;
  }
};

/**
 * Convert filter value to array format (build page expects arrays)
 * Filters out empty strings to avoid arrays like [""]
 */
const toFilterArray = (value: string | string[] | undefined): string[] => {
  if (!value) return [];
  if (Array.isArray(value)) return value.filter((v: string) => v && v.trim());
  return value.trim() ? [value] : [];
};

/**
 * Extract app type from funnel steps scope
 */
const extractAppType = (
  funnelSteps: FunnelStep[],
): 'dax' | 'pax' | 'mex' | 'all' => {
  if (funnelSteps.length === 0) return 'pax';

  const firstStep = funnelSteps[0];
  let firstScope = '';
  if (firstStep.sourceEvents && firstStep.sourceEvents.length > 0) {
    firstScope = firstStep.sourceEvents[0].scope || '';
  } else {
    firstScope = firstStep.sourceScope || '';
  }

  const appTypePrefix = firstScope.split('.')[0].toLowerCase();
  if (
    appTypePrefix === 'dax' ||
    appTypePrefix === 'pax' ||
    appTypePrefix === 'mex'
  ) {
    return appTypePrefix as 'dax' | 'pax' | 'mex';
  }
  return 'pax';
};

/**
 * Transform funnel steps - handle both old single-event and new multi-event structures
 */
const transformFunnelSteps = (steps: any[]): FunnelStep[] => {
  if (!Array.isArray(steps)) return [];

  return steps.map((step: any) => {
    const transformed: FunnelStep = { id: step.id };

    if (step.sourceEvents && step.sourceEvents.length > 0) {
      transformed.sourceEvents = step.sourceEvents;
    } else {
      transformed.sourceScope = step.sourceScope;
      transformed.sourceScopeName = step.sourceScopeName || step.sourceScope;
      transformed.sourceStateName = step.sourceStateName;
      transformed.sourceEventName = step.sourceEventName;
      transformed.sourceEventParam = step.sourceEventParam || '';
      transformed.sourceEventWhere = step.sourceEventWhere || '';
    }

    if (step.targetEvents && step.targetEvents.length > 0) {
      transformed.targetEvents = step.targetEvents;
    } else {
      transformed.targetScope = step.targetScope;
      transformed.targetScopeName = step.targetScopeName || step.targetScope;
      transformed.targetStateName = step.targetStateName;
      transformed.targetEventName = step.targetEventName;
      transformed.targetEventParam = step.targetEventParam || '';
      transformed.targetEventWhere = step.targetEventWhere || '';
    }

    // Include image data for screenshot visualization
    if (step.sourceImages) {
      transformed.sourceImages = step.sourceImages;
    }
    if (step.targetImages) {
      transformed.targetImages = step.targetImages;
    }

    return transformed;
  });
};

/**
 * Parse query_results if it's a JSON string
 */
const parseQueryResults = (queryResults: any): Record<string, unknown>[] => {
  if (!queryResults) return [];
  if (typeof queryResults === 'string') {
    try {
      return JSON.parse(queryResults);
    } catch (e) {
      console.error('Failed to parse query_results:', e);
      return [];
    }
  }
  return Array.isArray(queryResults) ? queryResults : [];
};

export interface BuildCloneAnalysisStateOptions {
  /** Prefix for the query name (default: "Copy of ") */
  queryNamePrefix?: string;
  /** Default query name if analysis.query_name is empty */
  defaultQueryName?: string;
}

/**
 * Build analysis state for cloning a funnel
 * Used by both Explore page and Shared page clone functionality
 */
export const buildCloneAnalysisState = (
  analysis: any,
  options: BuildCloneAnalysisStateOptions = {},
): CloneAnalysisState => {
  const {
    queryNamePrefix = 'Copy of ',
    defaultQueryName = 'Published Funnel',
  } = options;

  // Extract and normalize dates
  let extractedStartDate =
    analysis.date_range?.start_date || analysis.filters?.start_date || '';
  let extractedEndDate =
    analysis.date_range?.end_date || analysis.filters?.end_date || '';
  extractedStartDate = normalizeDateFormat(extractedStartDate);
  extractedEndDate = normalizeDateFormat(extractedEndDate);

  console.log('🗓️ Date extraction in buildCloneAnalysisState:', {
    raw_date_range: analysis.date_range,
    raw_filters: analysis.filters,
    extracted: { startDate: extractedStartDate, endDate: extractedEndDate },
  });

  // Transform funnel steps
  const funnelSteps = transformFunnelSteps(analysis.funnel_steps);

  // Detect app type
  const detectedAppType = extractAppType(funnelSteps);

  // Extract filters (with multiple fallback keys for compatibility)
  const countryCodeArray = toFilterArray(
    analysis.filters?.country_code ||
      analysis.filters?.country_codes ||
      analysis.filters?.country,
  );
  const cityNameArray = toFilterArray(
    analysis.filters?.city_names ||
      analysis.filters?.city_name ||
      analysis.filters?.city,
  );
  const osTypeArray = toFilterArray(
    analysis.filters?.ost_type ||
      analysis.filters?.os_types ||
      analysis.filters?.os,
  );

  // Extract table config from filters (BYOQ support)
  const tableConfig = analysis.filters?.table_config;
  let selectedTable: string | undefined;
  let customTableConfig: TableConfig | undefined;

  if (tableConfig) {
    // Check if it's a custom config (has multiple fields) or predefined table (only table_name)
    const configKeys = Object.keys(tableConfig);
    if (tableConfig.table_name && configKeys.length > 1) {
      // Custom table config
      selectedTable = 'custom';
      customTableConfig = tableConfig as TableConfig;
      console.log(
        '📊 buildCloneAnalysisState - Detected custom table config:',
        {
          tableName: customTableConfig.table_name,
          cityIdExpr: customTableConfig.city_id_expr,
          hasOst: !!customTableConfig.ost_expr,
        },
      );
    } else if (tableConfig.table_name) {
      // Predefined table (only table_name field)
      selectedTable = tableConfig.table_name;
      console.log(
        '📊 buildCloneAnalysisState - Detected predefined table:',
        selectedTable,
      );
    } else {
      console.warn(
        '⚠️ buildCloneAnalysisState - tableConfig exists but has no table_name',
      );
    }
  } else {
    console.log(
      '📊 buildCloneAnalysisState - No table config found, will use default',
    );
  }

  // Extract partition type from filters
  const partition = analysis.filters?.partition_type || 'country';

  // Extract metric type and custom metric configuration
  const metricType =
    (analysis.metric_type as 'users' | 'sessions' | 'custom') || 'users';
  const customMetricExpression = analysis.filters?.custom_metric_expression;
  const customMetricLabel = analysis.filters?.custom_metric_label;

  const queryParams = {
    startDate: extractedStartDate,
    endDate: extractedEndDate,
    countryCode: countryCodeArray,
    cityName: cityNameArray,
    osType: osTypeArray,
    analysisPrompt: analysis.filters?.analysis_prompt || '',
    appType: detectedAppType,
    funnelSteps,
    selectedTable,
    customTableConfig,
    partition,
    metric: metricType,
    customMetricExpression,
    customMetricLabel,
  };

  // Parse query_results
  const queryResults = parseQueryResults(analysis.query_results);

  // Build query name
  const baseQueryName = analysis.query_name || defaultQueryName;
  const queryName = queryNamePrefix
    ? `${queryNamePrefix}${baseQueryName}`
    : baseQueryName;

  return {
    queryParams,
    queryName,
    analysisId: analysis.id?.toString(),
    funnelSteps,
    visualizationType: analysis.visualization_type || 'sankey',
    metricType,
    currentPartition: analysis.current_partition || 'Overall',
    queryResults,
    aiInsights: analysis.ai_insights || '',
    availablePartitions: Array.isArray(queryResults)
      ? [
          'Overall',
          ...new Set(
            queryResults
              .map(
                (row: Record<string, unknown>) => row.partition_value as string,
              )
              .filter((val: string) => val && val !== 'Overall'),
          ),
        ].sort()
      : ['Overall'],
    trend_line_results: analysis.trend_line_results || undefined,
  };
};

/**
 * Build debug query request payload consistently across all pages
 * Used by build-page and shared-page for debug-queries endpoint
 */
export interface DebugQueryPayloadOptions {
  // Required fields
  startDate: string;
  endDate: string;
  funnelSteps: FunnelStep[];

  // Filter fields
  countryCode?: string | string[];
  cityNames?: string | string[];
  ostType?: string | string[];
  analysisPrompt?: string;

  // Query configuration fields
  partition?: string;
  metric?: 'users' | 'sessions' | 'custom';
  customMetricExpression?: string;
  customMetricLabel?: string;

  // Visualization type fields (for trend line debug)
  visualizationType?: 'sankey' | 'funnel' | 'side_by_side' | 'trend_line';
  granularity?: 'daily' | 'weekly' | 'monthly' | 'yearly';

  // Table configuration (BYOQ)
  selectedTable?: string;
  customTableConfig?: TableConfig;
  tableConfig?: TableConfig | { table_name: string };
}

/**
 * Build debug query request payload for /api/funnelytics/debug-queries endpoint
 * Ensures consistent payload structure across build-page and shared-page
 */
export const buildDebugQueryPayload = (
  options: DebugQueryPayloadOptions,
): any => {
  const {
    startDate,
    endDate,
    funnelSteps,
    countryCode = [],
    cityNames = [],
    ostType = [],
    analysisPrompt = '',
    partition = 'country',
    metric = 'users',
    customMetricExpression,
    customMetricLabel,
    visualizationType,
    granularity = 'daily',
    selectedTable,
    customTableConfig,
    tableConfig,
  } = options;

  // Normalize filter arrays
  const normalizedCountryCode = Array.isArray(countryCode)
    ? countryCode.filter((v: string) => v && v.trim())
    : countryCode
      ? [countryCode]
      : [];

  const normalizedCityNames = Array.isArray(cityNames)
    ? cityNames.filter((v: string) => v && v.trim())
    : cityNames
      ? [cityNames]
      : [];

  const normalizedOsType = Array.isArray(ostType)
    ? ostType.filter((v: string) => v && v.trim())
    : ostType
      ? [ostType]
      : [];

  // Build table_config for BYOQ support
  // Priority: tableConfig > (selectedTable + customTableConfig) > undefined
  let finalTableConfig: TableConfig | { table_name: string } | undefined;

  if (tableConfig) {
    // Direct table_config provided (from analysis filters)
    finalTableConfig = tableConfig;
  } else if (selectedTable === 'custom' && customTableConfig) {
    // Custom table config from form
    // Filter out empty optional fields
    const config: any = {
      table_name: customTableConfig.table_name,
      user_id_expr: customTableConfig.user_id_expr,
      session_id_expr: customTableConfig.session_id_expr,
      timestamp_expr: customTableConfig.timestamp_expr,
      date_partition_expr: customTableConfig.date_partition_expr,
      scope_expr: customTableConfig.scope_expr,
      state_expr: customTableConfig.state_expr,
      event_expr: customTableConfig.event_expr,
      city_id_expr: customTableConfig.city_id_expr,
    };
    // Only include optional fields if they have values
    if (customTableConfig.ost_expr && customTableConfig.ost_expr.trim()) {
      config.ost_expr = customTableConfig.ost_expr;
    }
    finalTableConfig = config;
  } else if (selectedTable && selectedTable !== 'custom') {
    // Predefined table name
    finalTableConfig = { table_name: selectedTable };
  }

  // Clean funnel steps - handle both old single-event and new multi-event structures
  const cleanedFunnelSteps = funnelSteps.map((step: any) => {
    // Check if using new multi-event structure
    const hasSourceEvents = step.sourceEvents && step.sourceEvents.length > 0;
    const hasTargetEvents = step.targetEvents && step.targetEvents.length > 0;

    // Extract source info from either structure
    const sourceEvent = hasSourceEvents ? step.sourceEvents[0] : null;
    const sourceScope = sourceEvent?.scope || step.sourceScope || '';
    const sourceStateName =
      sourceEvent?.stateName || step.sourceStateName || '';
    const sourceEventName =
      sourceEvent?.eventName || step.sourceEventName || '';
    const sourceEventWhere =
      sourceEvent?.eventWhere ||
      step.sourceEventWhere ||
      step.sourceEventParam ||
      '';

    // Extract target info from either structure
    const targetEvent = hasTargetEvents ? step.targetEvents[0] : null;
    const targetScope = targetEvent?.scope || step.targetScope || '';
    const targetStateName =
      targetEvent?.stateName || step.targetStateName || '';
    const targetEventName =
      targetEvent?.eventName || step.targetEventName || '';
    const targetEventWhere =
      targetEvent?.eventWhere ||
      step.targetEventWhere ||
      step.targetEventParam ||
      '';

    const cleanedStep: any = {
      id: step.id,
      sourceScope,
      sourceStateName,
      sourceEventName,
      sourceEventParam: sourceEventWhere,
      targetScope,
      targetStateName,
      targetEventName,
      targetEventParam: targetEventWhere,
    };

    // Also include multi-event arrays if present (for backend compatibility)
    if (hasSourceEvents) {
      cleanedStep.sourceEvents = step.sourceEvents;
    }
    if (hasTargetEvents) {
      cleanedStep.targetEvents = step.targetEvents;
    }

    return cleanedStep;
  });

  // Build request payload matching backend FunnelyticsRequest model
  const payload: any = {
    start_date: startDate,
    end_date: endDate,
    country_code: normalizedCountryCode.length > 0 ? normalizedCountryCode : [],
    city_names: normalizedCityNames.length > 0 ? normalizedCityNames : [],
    ost_type: normalizedOsType.length > 0 ? normalizedOsType : [],
    analysis_prompt: analysisPrompt,
    funnel_steps: cleanedFunnelSteps,
    partition,
    metric,
    custom_metric_expression:
      metric === 'custom' ? customMetricExpression : null,
    custom_metric_label: metric === 'custom' ? customMetricLabel : null,
  };

  // Add visualization type and granularity for trend line debug
  if (visualizationType) {
    payload.visualization_type = visualizationType;
  }
  if (visualizationType === 'trend_line' && granularity) {
    payload.granularity = granularity;
  }

  // Add table_config if available
  if (finalTableConfig) {
    payload.table_config = finalTableConfig;
  }

  return payload;
};

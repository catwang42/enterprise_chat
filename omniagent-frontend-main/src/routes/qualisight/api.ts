export type QualiSightAnalysisMethod = 'CLUSTERING' | 'THEMATIC';

export interface BackendAnalysis {
  analysis_id: string;
  name: string;
  description: string | null;
  status?: string;
  analysis_method?: QualiSightAnalysisMethod;
  error_message?: string | null;
  progress_percentage?: number | null;
  analysis_types: string[];
  input_records_count: number;
  filtered_records_count: number;
  results: Record<string, unknown>;
  tags?: string[] | null;
  is_favorite?: boolean;
  is_public?: boolean;
  owner_user_id?: string | null;
  is_owner?: boolean;
  created_at: string;
  updated_at: string;
}

export interface UiAnalysis {
  analysis_id: string;
  name: string;
  status: string;
  analysis_method: QualiSightAnalysisMethod;
  total_messages: number | null;
  total_clusters: number | null;
  total_topics: number | null;
  processing_time: number | null;
  created_at: string;
  description: string | null;
  tags: string[] | null;
  is_favorite: boolean;
  is_public: boolean;
  owner_user_id: string | null;
  is_owner: boolean;
}

interface ThemeFrequency {
  top_themes?: unknown[];
}

interface ClusteringResult {
  clusters?: unknown[];
}

interface AnalysisResults {
  theme_frequency?: ThemeFrequency;
  clustering?: ClusteringResult;
}

export function getQualiSightApiPath(baseUrl: string): string {
  return `${baseUrl}/api/qualisight`;
}

export function inferAnalysisMethod(
  analysis: BackendAnalysis,
  fallbackMethod: QualiSightAnalysisMethod = 'THEMATIC',
): QualiSightAnalysisMethod {
  if (analysis.analysis_method) return analysis.analysis_method;
  const { clustering } = analysis.results as AnalysisResults;
  return clustering ? 'CLUSTERING' : fallbackMethod;
}

export function toUiAnalysis(
  analysis: BackendAnalysis,
  fallbackMethod: QualiSightAnalysisMethod = 'THEMATIC',
): UiAnalysis {
  const method = inferAnalysisMethod(analysis, fallbackMethod);
  const { clustering, theme_frequency } = analysis.results as AnalysisResults;
  const themeCount = theme_frequency?.top_themes?.length ?? 0;

  return {
    analysis_id: analysis.analysis_id,
    name: analysis.name,
    status: analysis.status ?? 'COMPLETED',
    analysis_method: method,
    total_messages: analysis.filtered_records_count ?? null,
    total_clusters:
      method === 'CLUSTERING'
        ? (clustering?.clusters?.length ?? themeCount)
        : null,
    total_topics: method === 'THEMATIC' ? themeCount : null,
    processing_time: null,
    created_at: analysis.created_at,
    description: analysis.description,
    tags: analysis.tags ?? null,
    is_favorite: analysis.is_favorite ?? false,
    is_public: analysis.is_public ?? false,
    owner_user_id: analysis.owner_user_id ?? null,
    is_owner: analysis.is_owner ?? true,
  };
}

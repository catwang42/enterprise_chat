export type NodeType = 'distribution' | 'formula' | 'output' | 'data_source';

export interface DistributionConfig {
  name: string;
  [param: string]: number | string;
}

export interface ConnectorHistoryEntry {
  connectorId: string;
  connectorType: string;
  connectorLabel: string;
  columnName: string;
  simulationMode: 'bootstrap' | 'fit';
  fitDistribution?: DistributionConfig;
}

export interface NodeData {
  label: string;
  type: NodeType;
  description?: string;
  distribution?: DistributionConfig;
  formula?: string;
  connectorId?: string;
  connectorType?: string;
  connectorLabel?: string;
  columnName?: string;
  simulationMode?: 'bootstrap' | 'fit';
  fitDistribution?: DistributionConfig;
  fitFamilies?: Array<{
    name: string;
    params: Record<string, number>;
    aic: number;
    ks_pvalue: number;
  }>;
  connectorHistory?: ConnectorHistoryEntry[];
  prestoConnection?: Record<string, string | number>;
  result?: NodeResult;
  target?: number;
}

export interface CausalNode {
  id: string;
  type: 'custom';
  position: { x: number; y: number };
  data: NodeData;
}

export interface CausalEdge {
  id: string;
  source: string;
  target: string;
  config?: {
    coefficient?: number;
    condition?: string;
  };
}

export interface Graph {
  id: string;
  name: string;
  description: string;
  nodes: CausalNode[];
  edges: CausalEdge[];
  created_at: string;
  updated_at: string;
}

export interface NodeResult {
  node_id: string;
  label: string;
  mean: number;
  std: number;
  p10: number;
  p25: number;
  p50: number;
  p75: number;
  p90: number;
  min: number;
  max: number;
  histogram: { x: number; y: number }[];
  samples: number[];
}

export interface SimulationResults {
  n_iterations: number;
  elapsed_seconds: number;
  nodes: Record<string, NodeResult>;
  sensitivity: Record<string, Record<string, number>>;
}

export interface SimulationRun {
  run_id: string;
  graph_id: string;
  status: 'pending' | 'running' | 'completed' | 'failed';
  n_iterations: number;
  results?: SimulationResults;
  error?: string;
  started_at: string;
  completed_at?: string;
}

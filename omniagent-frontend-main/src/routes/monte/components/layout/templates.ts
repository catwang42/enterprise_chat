import type { CausalNode, CausalEdge } from '../../types/graph';

export interface Template {
  id: string;
  name: string;
  emoji: string;
  description: string;
  tags: string[];
  nodes: CausalNode[];
  edges: CausalEdge[];
}

export const TEMPLATES: Template[] = [
  // ── 1. Revenue Impact of a Feature ──────────────────────────────────────
  {
    id: 'revenue_impact',
    name: 'Feature Revenue Impact',
    emoji: '📈',
    description:
      'Model the probabilistic revenue impact of shipping a new feature. Captures uncertainty in traffic, baseline conversion rate, feature lift, and average order value.',
    tags: ['Product', 'Revenue', 'A/B Testing'],
    nodes: [
      {
        id: 'traffic',
        type: 'custom',
        position: { x: 0, y: 0 },
        data: {
          label: 'Daily Traffic',
          type: 'distribution',
          distribution: { name: 'norm', loc: 50000, scale: 5000 },
        },
      },
      {
        id: 'baseline_cvr',
        type: 'custom',
        position: { x: 0, y: 160 },
        data: {
          label: 'Baseline CVR',
          type: 'distribution',
          distribution: { name: 'beta', a: 2, b: 38, loc: 0, scale: 1 },
        },
      },
      {
        id: 'feature_lift',
        type: 'custom',
        position: { x: 0, y: 320 },
        data: {
          label: 'Feature Lift',
          type: 'distribution',
          distribution: { name: 'triang', c: 0.5, loc: 0.05, scale: 0.15 },
          description:
            'Relative CVR uplift from new feature (min 5%, likely 12%, max 20%)',
        },
      },
      {
        id: 'aov',
        type: 'custom',
        position: { x: 0, y: 480 },
        data: {
          label: 'Avg Order Value',
          type: 'distribution',
          distribution: { name: 'norm', loc: 45, scale: 8 },
        },
      },
      {
        id: 'cvr',
        type: 'custom',
        position: { x: 380, y: 220 },
        data: {
          label: 'Effective CVR',
          type: 'formula',
          formula: 'Baseline_CVR * (1 + Feature_Lift)',
          description: 'Baseline conversion rate boosted by the feature',
        },
      },
      {
        id: 'rev_formula',
        type: 'custom',
        position: { x: 680, y: 280 },
        data: {
          label: 'Daily Revenue',
          type: 'formula',
          formula: 'Daily_Traffic * Effective_CVR * Avg_Order_Value',
        },
      },
      {
        id: 'out',
        type: 'custom',
        position: { x: 960, y: 280 },
        data: { label: 'Revenue KPI', type: 'output' },
      },
    ],
    edges: [
      { id: 'e1', source: 'baseline_cvr', target: 'cvr' },
      { id: 'e2', source: 'feature_lift', target: 'cvr' },
      { id: 'e3', source: 'traffic', target: 'rev_formula' },
      { id: 'e4', source: 'cvr', target: 'rev_formula' },
      { id: 'e5', source: 'aov', target: 'rev_formula' },
      { id: 'e6', source: 'rev_formula', target: 'out' },
    ],
  },

  // ── 2. Project Cost Estimation ───────────────────────────────────────────
  {
    id: 'cost_estimation',
    name: 'Project Cost Estimation',
    emoji: '🏗️',
    description:
      'Estimate total project cost when individual component costs are uncertain. Use PERT or Triangular distributions with expert min/likely/max estimates.',
    tags: ['Planning', 'Cost', 'PERT'],
    nodes: [
      {
        id: 'design',
        type: 'custom',
        position: { x: 0, y: 0 },
        data: {
          label: 'Design Cost',
          type: 'distribution',
          distribution: {
            name: 'pert',
            min: 10000,
            mode: 15000,
            max: 25000,
            lam: 4,
          },
          description: 'UI/UX design — min $10k, likely $15k, max $25k',
        },
      },
      {
        id: 'dev',
        type: 'custom',
        position: { x: 0, y: 160 },
        data: {
          label: 'Dev Cost',
          type: 'distribution',
          distribution: {
            name: 'pert',
            min: 40000,
            mode: 65000,
            max: 130000,
            lam: 4,
          },
          description: 'Backend + frontend development',
        },
      },
      {
        id: 'qa',
        type: 'custom',
        position: { x: 0, y: 320 },
        data: {
          label: 'QA Cost',
          type: 'distribution',
          distribution: {
            name: 'pert',
            min: 8000,
            mode: 18000,
            max: 40000,
            lam: 4,
          },
        },
      },
      {
        id: 'infra',
        type: 'custom',
        position: { x: 0, y: 480 },
        data: {
          label: 'Infra Cost',
          type: 'distribution',
          distribution: { name: 'norm', loc: 8000, scale: 2000 },
          description: 'Cloud infrastructure (annually)',
        },
      },
      {
        id: 'contingency',
        type: 'custom',
        position: { x: 0, y: 640 },
        data: {
          label: 'Contingency',
          type: 'distribution',
          distribution: { name: 'uniform', loc: 0.1, scale: 0.2 },
          description:
            'Risk buffer as a fraction of base cost (uniform 0.1–0.3 = 10–30%)',
        },
      },
      {
        id: 'base_cost',
        type: 'custom',
        position: { x: 380, y: 240 },
        data: {
          label: 'Base Cost',
          type: 'formula',
          formula: 'Design_Cost + Dev_Cost + QA_Cost + Infra_Cost',
        },
      },
      {
        id: 'total',
        type: 'custom',
        position: { x: 680, y: 320 },
        data: {
          label: 'Total Cost',
          type: 'formula',
          formula: 'Base_Cost * (1 + Contingency)',
          description: 'Base cost plus contingency buffer',
        },
      },
      {
        id: 'out',
        type: 'custom',
        position: { x: 960, y: 320 },
        data: { label: 'Total Cost KPI', type: 'output' },
      },
    ],
    edges: [
      { id: 'e1', source: 'design', target: 'base_cost' },
      { id: 'e2', source: 'dev', target: 'base_cost' },
      { id: 'e3', source: 'qa', target: 'base_cost' },
      { id: 'e4', source: 'infra', target: 'base_cost' },
      { id: 'e5', source: 'base_cost', target: 'total' },
      { id: 'e6', source: 'contingency', target: 'total' },
      { id: 'e7', source: 'total', target: 'out' },
    ],
  },

  // ── 3. Marketing ROI ────────────────────────────────────────────────────
  {
    id: 'marketing_roi',
    name: 'Marketing Campaign ROI',
    emoji: '📣',
    description:
      'Estimate the return on a marketing campaign. Model uncertainty in spend, reach, click-through rate, conversion, and order value to get a probabilistic ROI.',
    tags: ['Marketing', 'ROI', 'Growth'],
    nodes: [
      {
        id: 'spend',
        type: 'custom',
        position: { x: 0, y: 0 },
        data: {
          label: 'Campaign Spend',
          type: 'distribution',
          distribution: { name: 'norm', loc: 50000, scale: 5000 },
          description: 'Total marketing budget for campaign',
        },
      },
      {
        id: 'reach',
        type: 'custom',
        position: { x: 0, y: 160 },
        data: {
          label: 'Impressions',
          type: 'distribution',
          distribution: { name: 'lognorm', s: 0.3, loc: 0, scale: 1000000 },
          description:
            'Total ad impressions (log-normal — multiplicative media effects)',
        },
      },
      {
        id: 'ctr',
        type: 'custom',
        position: { x: 0, y: 320 },
        data: {
          label: 'Click-Through Rate',
          type: 'distribution',
          distribution: { name: 'beta', a: 3, b: 197, loc: 0, scale: 1 },
          description: '~1.5% CTR with uncertainty',
        },
      },
      {
        id: 'cvr',
        type: 'custom',
        position: { x: 0, y: 480 },
        data: {
          label: 'Landing CVR',
          type: 'distribution',
          distribution: { name: 'beta', a: 4, b: 196, loc: 0, scale: 1 },
          description: '~2% conversion on landing page',
        },
      },
      {
        id: 'aov',
        type: 'custom',
        position: { x: 0, y: 640 },
        data: {
          label: 'Avg Order Value',
          type: 'distribution',
          distribution: { name: 'norm', loc: 80, scale: 15 },
        },
      },
      {
        id: 'clicks',
        type: 'custom',
        position: { x: 380, y: 240 },
        data: {
          label: 'Clicks',
          type: 'formula',
          formula: 'Impressions * Click_Through_Rate',
        },
      },
      {
        id: 'orders',
        type: 'custom',
        position: { x: 380, y: 480 },
        data: {
          label: 'Orders',
          type: 'formula',
          formula: 'Clicks * Landing_CVR',
        },
      },
      {
        id: 'revenue',
        type: 'custom',
        position: { x: 680, y: 360 },
        data: {
          label: 'Revenue',
          type: 'formula',
          formula: 'Orders * Avg_Order_Value',
        },
      },
      {
        id: 'roi_formula',
        type: 'custom',
        position: { x: 900, y: 360 },
        data: {
          label: 'ROI',
          type: 'formula',
          formula: '(Revenue - Campaign_Spend) / Campaign_Spend',
          description: 'Return on investment (0 = break even, 1 = 100% return)',
        },
      },
      {
        id: 'out',
        type: 'custom',
        position: { x: 1140, y: 360 },
        data: { label: 'ROI KPI', type: 'output' },
      },
    ],
    edges: [
      { id: 'e1', source: 'reach', target: 'clicks' },
      { id: 'e2', source: 'ctr', target: 'clicks' },
      { id: 'e3', source: 'clicks', target: 'orders' },
      { id: 'e4', source: 'cvr', target: 'orders' },
      { id: 'e5', source: 'orders', target: 'revenue' },
      { id: 'e6', source: 'aov', target: 'revenue' },
      { id: 'e7', source: 'revenue', target: 'roi_formula' },
      { id: 'e8', source: 'spend', target: 'roi_formula' },
      { id: 'e9', source: 'roi_formula', target: 'out' },
    ],
  },
];

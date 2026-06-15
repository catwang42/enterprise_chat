import {
  useState,
  useEffect,
  useRef,
  useCallback,
  useMemo,
  type ChangeEvent,
} from 'react';
import { createPortal } from 'react-dom';
import { useQuery } from '@tanstack/react-query';
import {
  Trash2,
  X,
  Info,
  Lightbulb,
  Link,
  ChevronDown,
  Check,
  Loader2,
  Database,
  Upload,
  FileSpreadsheet,
  AlertTriangle,
  BookOpen,
  Pencil,
} from 'lucide-react';
import { FaGoogleDrive } from 'react-icons/fa';
import { BarChart, Bar, XAxis, YAxis, ResponsiveContainer } from 'recharts';
import { useGraphStore } from '../../store/graphStore';
import { distributionsApi, connectorsApi } from '../../api/client';
import type {
  DistributionConfig,
  ConnectorHistoryEntry,
} from '../../types/graph';
import {
  getGoogleAccessToken,
  setGoogleAccessToken,
  subscribeGoogleAccessToken,
} from '../../lib/googleAccessToken';
import { requestGoogleSheetsAccessToken } from '../../lib/googleGis';
import GoogleDriveFilePicker from '@src/components/GoogleDriveFilePicker';

const DIST_FAMILIES = [
  'Continuous',
  'Bounded',
  'Discrete',
  'Extreme Value',
  'Reliability',
  'Finance',
];

// ── When-to-use tips (shown below the dropdown for the selected distribution) ─
const DIST_TIPS: Record<string, { when: string; examples: string }> = {
  norm: {
    when: 'Symmetric uncertainty around a known mean with no hard bounds.',
    examples: 'Daily traffic, test scores, measurement error',
  },
  t: {
    when: 'Like Normal but with heavier tails — good when your data is scarce.',
    examples: 'Forecasts based on <30 historical data points',
  },
  laplace: {
    when: 'Sharper peak + heavier tails than Normal; spiky distributions.',
    examples: 'Financial returns, residual errors in sparse models',
  },
  cauchy: {
    when: 'Extreme uncertainty; outliers are very common. Mean/variance undefined.',
    examples: 'Ratios of Normal variables, worst-case bounds',
  },
  lognorm: {
    when: 'Always positive, right-skewed. Results from multiplicative processes.',
    examples: 'Ad impressions, revenue, viral growth, stock prices',
  },
  expon: {
    when: 'Time between random independent events (memoryless).',
    examples: 'Customer inter-arrival time, server request gaps',
  },
  gamma: {
    when: 'Time to complete multiple independent stages.',
    examples: 'Project phase duration, insurance claim wait times',
  },
  weibull_min: {
    when: 'Component reliability — flexible shape for early/late failures.',
    examples: 'Time to first failure, product lifetime',
  },
  pareto: {
    when: 'Power-law "80/20" dynamics with a heavy upper tail.',
    examples: 'Revenue per customer, content virality',
  },
  chi2: {
    when: 'Sum of squared Normal variables; used in variance modelling.',
    examples: 'Statistical test statistics, noise power',
  },
  uniform: {
    when: 'Complete ignorance within a range — every value equally likely.',
    examples: 'Random delay within bounds, uniform random seed',
  },
  triang: {
    when: 'You have an expert min/likely/max estimate with no detailed data.',
    examples: 'Feature lift %, delivery time range, rough cost estimate',
  },
  beta: {
    when: 'Rates, probabilities and proportions strictly between 0 and 1.',
    examples: 'Conversion rate, CTR, market share, test pass rate',
  },
  arcsine: {
    when: 'Proportion concentrated near 0 or 1 (U-shaped).',
    examples: 'Proportion of time in a state, extreme win rates',
  },
  pert: {
    when: 'Project management: min/most-likely/max. Smoother than Triangular.',
    examples: 'Task cost, sprint velocity, test coverage growth',
  },
  poisson: {
    when: 'Count of independent events in a fixed interval.',
    examples: 'Daily bug reports, support tickets per hour, page views',
  },
  binom: {
    when: 'Number of successes out of a fixed number of trials.',
    examples: 'A/B test conversions, quality-control defects',
  },
  nbinom: {
    when: 'Overdispersed event counts (more variance than Poisson).',
    examples: 'Purchases per user, sessions per visit',
  },
  geom: {
    when: 'Number of trials until the first success.',
    examples: 'Calls until a sale, rolls until a hit',
  },
  gumbel_r: {
    when: 'Maximum of many independent samples.',
    examples: 'Peak daily demand, worst-case latency',
  },
  gumbel_l: {
    when: 'Minimum of many independent samples.',
    examples: 'Best daily performance, earliest failure',
  },
  logistic: {
    when: 'Similar to Normal but with heavier tails; CDF is the sigmoid.',
    examples: 'Financial returns, growth rates, log-odds',
  },
  halfnorm: {
    when: 'Positive-only Normal; models absolute deviations.',
    examples: 'Absolute cost overrun, non-negative error magnitude',
  },
  loguniform: {
    when: 'Uncertainty spans orders of magnitude on a log scale.',
    examples: 'Parameter search ranges, unknown scaling factors',
  },
};

// ── "Understanding this distribution" — collapsible deep-dive ────────────────
const DIST_UNDERSTANDING: Record<
  string,
  {
    shape: string;
    paramEffects: string[];
    example: string;
  }
> = {
  norm: {
    shape:
      'A symmetric bell curve centred on the mean. Most values cluster near the centre.',
    paramEffects: [
      'Mean shifts the entire curve left or right',
      'Std Dev widens or narrows the bell — doubling it makes the curve twice as wide',
    ],
    example:
      'If delivery takes ~30 min on average with ±5 min variation: Mean=30, Std Dev=5',
  },
  lognorm: {
    shape:
      'Always positive, right-skewed — a long tail of high values. Common in finance and growth.',
    paramEffects: [
      'Sigma controls skewness — larger sigma = heavier right tail',
      'Scale is roughly the median value in real-world units',
    ],
    example:
      'Revenue per customer averaging ~$50 but some spend $500+: Scale=50, Sigma=0.8',
  },
  beta: {
    shape:
      'Flexible shape bounded between Min and Min+Width. Perfect for rates and proportions.',
    paramEffects: [
      'α > β pushes the peak toward 1 (high rates)',
      'β > α pushes the peak toward 0 (low rates)',
      'Both large (e.g. 20,80) = very tight peak; both small (e.g. 0.5,0.5) = U-shaped',
    ],
    example:
      'Conversion rate around 15% with moderate confidence: α=3, β=17, Width=1',
  },
  pert: {
    shape:
      'A smooth curve between Min and Max, peaking at Most Likely. Gentler than Triangular.',
    paramEffects: [
      'Lambda controls peakedness — higher = more concentrated around Most Likely',
      'Lambda=4 is the classic PERT shape; Lambda=1 is nearly Triangular',
    ],
    example:
      'Task takes 3–7 days, most likely 4: Min=3, Mode=4, Max=7, Lambda=4',
  },
  uniform: {
    shape:
      'A flat rectangle — every value in the range is equally likely. No peak.',
    paramEffects: [
      'Min sets the left edge',
      'Width controls the range. Every value from Min to Min+Width has equal probability',
    ],
    example: 'Random delay between 0 and 10 seconds: Min=0, Width=10',
  },
  triang: {
    shape:
      'A triangle peaking at the mode. Simple but angular — PERT is the smoother alternative.',
    paramEffects: [
      'Mode fraction sets where the peak is as a proportion of the range (0.5 = centred)',
      'Width is Max − Min',
    ],
    example:
      'Feature lift between 0%–20%, most likely 8%: Min=0, Width=20, Mode fraction=0.4',
  },
  expon: {
    shape:
      'Starts high at the minimum and decays — most values are small, rare ones are large.',
    paramEffects: [
      'Mean (1/λ) is the average gap between events. Larger = longer waits, wider spread',
    ],
    example: 'Customer arrives every ~10 minutes on average: Mean=10',
  },
  gamma: {
    shape:
      'Right-skewed bump. Shape=1 is Exponential; larger shape → more symmetric bell.',
    paramEffects: [
      'Shape (k) controls the number of "stages" — more stages = more symmetric',
      'Scale (θ) is the average time per stage. Mean = Shape × Scale',
    ],
    example: 'Project with 3 phases, ~2 weeks each: Shape=3, Scale=2',
  },
  poisson: {
    shape:
      'Discrete counts centred around the rate. Taller at the rate, tapering in both directions.',
    paramEffects: [
      'Rate (λ) is both the mean and variance. Higher = wider, more symmetric bell',
    ],
    example: '5 support tickets per hour on average: Rate=5',
  },
  binom: {
    shape: 'Discrete counts from 0 to n. Peaks near n×p.',
    paramEffects: [
      'Trials (n) sets the maximum possible count',
      'Probability (p) shifts the peak — 0.5 is centred, lower values skew left',
    ],
    example: '100 visitors, each has 10% chance of converting: n=100, p=0.1',
  },
  weibull_min: {
    shape:
      'Flexible failure-time distribution. Shape < 1 = early failures; > 1 = wear-out.',
    paramEffects: [
      'Shape (k) < 1: decreasing failure rate (infant mortality)',
      'Shape (k) = 1: constant rate (same as Exponential)',
      'Shape (k) > 1: increasing failure rate (aging/wear-out)',
    ],
    example:
      'Light bulb with wear-out failures around 1000 hours: Shape=2, Scale=1000',
  },
  geom: {
    shape:
      'Discrete count — how many tries until the first success. Always starts at 1.',
    paramEffects: ['Higher probability = fewer trials needed. Mean = 1/p'],
    example: 'Sales call with 20% close rate — trials until first sale: p=0.2',
  },
  t: {
    shape:
      'Like Normal but with fatter tails — more likely to see extreme values.',
    paramEffects: [
      'Degrees of freedom controls tail heaviness — lower = fatter tails',
      'At df > 30 it looks nearly identical to Normal',
    ],
    example:
      'Estimate from 10 data points: df=9, Location=mean, Scale=std error',
  },
  pareto: {
    shape:
      'Heavy right tail — a few values dominate. The "80/20" distribution.',
    paramEffects: [
      'Shape (α) controls tail heaviness — lower α = more extreme outliers',
      'α ≤ 2 means infinite variance (extreme inequality)',
    ],
    example:
      'Revenue per customer (power law): Shape=1.5, Scale=100 (min $100)',
  },
};

// ── Conditional distribution pattern guidance ────────────────────────────────
const COND_DIST_UNDERSTANDING: Record<
  string,
  { shape: string; paramEffects: string[]; example: string }
> = {
  'Binary scenario': {
    shape:
      'The output is a mixture of two distributions — one per regime. If the two means are well-separated, the histogram shows two distinct humps (bimodal). The relative heights reflect how often the upstream condition is true vs. false.',
    paramEffects: [
      'Threshold (0.5): the split point — above routes to the first distribution, below to the second',
      'First norm(100, 10): mean 100, std 10 — the outcome when the condition is true',
      'Second norm(150, 25): mean 150, std 25 — the outcome when the condition is false',
    ],
    example:
      'Say is_delayed is 1 (delayed) 30% of the time. Those 30% of runs draw from norm(160, 25); the other 70% draw from norm(100, 10). Your histogram will have two bumps — one near 100, one near 160.',
  },
  'Scale with noise': {
    shape:
      "The output inherits the parent's scale but each iteration gets a multiplicative noise factor. Positive inputs receive tight noise; zero-or-negative inputs receive wide noise — variance is conditional on the regime, not fixed.",
    paramEffects: [
      'norm(1, 0.05): multiplies the parent by ≈1 ± 5% — tight spread when the condition is true',
      'norm(1, 0.20): multiplies the parent by ≈1 ± 20% — wide spread when the condition is false',
      'Threshold (0): the regime boundary — change it to any meaningful breakpoint for your model',
    ],
    example:
      'Say revenue = 1,000 for a good month. The result is roughly 1,000 ± 50 — tight. For a bad month where revenue = 0, the result is roughly 0 ± 200 — much wider. More uncertainty when things are going badly.',
  },
};

// ── Validation rules ─────────────────────────────────────────────────────────
interface ValidationMsg {
  level: 'error' | 'warning' | 'tip';
  text: string;
}

function validateDistParams(
  distName: string,
  params: Record<string, number>,
): ValidationMsg[] {
  const msgs: ValidationMsg[] = [];
  const g = (k: string) => params[k];

  switch (distName) {
    case 'pert': {
      const mn = g('min');
      const mx = g('max');
      const md = g('mode');
      const lam = g('lam');
      if (mn != null && mx != null && mn >= mx)
        msgs.push({ level: 'error', text: 'Min must be less than Max' });
      if (mn != null && mx != null && md != null && (md < mn || md > mx))
        msgs.push({
          level: 'error',
          text: 'Most Likely should be between Min and Max',
        });
      if (lam != null && lam < 2)
        msgs.push({
          level: 'tip',
          text: 'Lambda < 2 gives a very flat shape — consider Uniform if you have no opinion',
        });
      if (lam != null && lam > 20)
        msgs.push({
          level: 'tip',
          text: 'Lambda > 20 is extremely peaked — nearly deterministic',
        });
      break;
    }
    case 'triang': {
      const c = g('c');
      const sc = g('scale');
      if (c != null && (c < 0 || c > 1))
        msgs.push({
          level: 'error',
          text: 'Mode fraction must be between 0 and 1',
        });
      if (sc != null && sc <= 0)
        msgs.push({ level: 'error', text: 'Width must be positive' });
      break;
    }
    case 'norm': {
      const sigma = g('scale');
      if (sigma != null && sigma <= 0)
        msgs.push({
          level: 'error',
          text: 'Standard deviation must be positive',
        });
      if (sigma != null && sigma > 1000 * Math.abs(g('loc') || 1))
        msgs.push({
          level: 'warning',
          text: 'Very large Std Dev relative to Mean — values will be extremely spread out',
        });
      break;
    }
    case 'beta': {
      const a = g('a');
      const b = g('b');
      const sc = g('scale');
      if (a != null && a <= 0)
        msgs.push({ level: 'error', text: 'Alpha must be positive' });
      if (b != null && b <= 0)
        msgs.push({ level: 'error', text: 'Beta must be positive' });
      if (a != null && b != null && a < 1 && b < 1)
        msgs.push({
          level: 'tip',
          text: 'Both α,β < 1 creates a U-shape (values near the edges). Is that intended?',
        });
      if (sc != null && sc <= 0)
        msgs.push({ level: 'error', text: 'Width must be positive' });
      break;
    }
    case 'uniform': {
      const sc = g('scale');
      if (sc != null && sc <= 0)
        msgs.push({ level: 'error', text: 'Width must be positive' });
      break;
    }
    case 'poisson': {
      const mu = g('mu');
      if (mu != null && mu < 0)
        msgs.push({ level: 'error', text: 'Rate must be non-negative' });
      if (mu != null && mu > 1000)
        msgs.push({
          level: 'tip',
          text: 'Very high rate — consider Normal approximation (Mean=λ, Std Dev=√λ)',
        });
      break;
    }
    case 'binom': {
      const n = g('n');
      const p = g('p');
      if (n != null && n < 1)
        msgs.push({ level: 'error', text: 'Trials must be at least 1' });
      if (p != null && (p < 0 || p > 1))
        msgs.push({
          level: 'error',
          text: 'Probability must be between 0 and 1',
        });
      break;
    }
    case 'geom': {
      const p = g('p');
      if (p != null && (p <= 0 || p > 1))
        msgs.push({
          level: 'error',
          text: 'Probability must be between 0 and 1',
        });
      break;
    }
    case 'lognorm': {
      const s = g('s');
      const sc = g('scale');
      if (s != null && s <= 0)
        msgs.push({ level: 'error', text: 'Sigma must be positive' });
      if (sc != null && sc <= 0)
        msgs.push({ level: 'error', text: 'Scale must be positive' });
      if (s != null && s > 2)
        msgs.push({
          level: 'warning',
          text: 'Sigma > 2 means an extremely heavy right tail — a few samples may dominate',
        });
      break;
    }
    case 'expon': {
      const sc = g('scale');
      if (sc != null && sc <= 0)
        msgs.push({ level: 'error', text: 'Mean must be positive' });
      break;
    }
    case 'gamma': {
      const a = g('a');
      const sc = g('scale');
      if (a != null && a <= 0)
        msgs.push({ level: 'error', text: 'Shape must be positive' });
      if (sc != null && sc <= 0)
        msgs.push({ level: 'error', text: 'Scale must be positive' });
      break;
    }
    case 'weibull_min': {
      const c = g('c');
      const sc = g('scale');
      if (c != null && c <= 0)
        msgs.push({ level: 'error', text: 'Shape must be positive' });
      if (sc != null && sc <= 0)
        msgs.push({ level: 'error', text: 'Scale must be positive' });
      break;
    }
    default:
      break;
  }
  return msgs;
}

// ── Keyword → recommended distributions ──────────────────────────────────────
interface Recommendation {
  name: string;
  label: string;
  reason: string;
}

function getRecommendations(
  label: string,
  description: string,
): Recommendation[] {
  const text = `${label} ${description}`.toLowerCase();

  const rules: {
    keywords: string[];
    name: string;
    label: string;
    reason: string;
  }[] = [
    {
      keywords: [
        'rate',
        'cvr',
        'conversion',
        'probability',
        'proportion',
        'percent',
        '%',
        'ctr',
        'click-through',
        'pass rate',
        'share',
      ],
      name: 'beta',
      label: 'Beta',
      reason:
        'Rates and probabilities are bounded 0–1 — Beta models their shape naturally',
    },
    {
      keywords: [
        'cost',
        'budget',
        'estimate',
        'project',
        'effort',
        'hours',
        'sprint',
      ],
      name: 'pert',
      label: 'PERT',
      reason:
        'PERT is designed for expert min/likely/max estimates in project work',
    },
    {
      keywords: [
        'lift',
        'uplift',
        'relative',
        'improvement',
        'gain',
        'boost',
        'increase',
      ],
      name: 'triang',
      label: 'Triangular',
      reason:
        'Triangular captures min/likely/max expert ranges for relative effects',
    },
    {
      keywords: [
        'traffic',
        'visitors',
        'users',
        'sessions',
        'impressions',
        'reach',
        'views',
      ],
      name: 'lognorm',
      label: 'Log-Normal',
      reason:
        'Web traffic grows multiplicatively — Log-Normal handles right skew well',
    },
    {
      keywords: [
        'revenue',
        'spend',
        'aov',
        'order value',
        'sales',
        'gmv',
        'mrr',
      ],
      name: 'lognorm',
      label: 'Log-Normal',
      reason: 'Financial quantities are positive and typically right-skewed',
    },
    {
      keywords: [
        'count',
        'events',
        'arrivals',
        'tickets',
        'bug',
        'requests',
        'messages',
      ],
      name: 'poisson',
      label: 'Poisson',
      reason: 'Poisson models counts of independent events in a fixed interval',
    },
    {
      keywords: [
        'duration',
        'time',
        'days',
        'hours',
        'delay',
        'wait',
        'lead time',
      ],
      name: 'gamma',
      label: 'Gamma',
      reason:
        'Gamma fits durations that are sums of independent exponential stages',
    },
    {
      keywords: ['normal', 'mean', 'average', 'symmetric', 'measurement'],
      name: 'norm',
      label: 'Normal',
      reason:
        'Normal is ideal when uncertainty is symmetric around a central estimate',
    },
  ];

  const seen = new Set<string>();
  const results: Recommendation[] = [];
  rules.some((rule) => {
    if (rule.keywords.some((k) => text.includes(k)) && !seen.has(rule.name)) {
      seen.add(rule.name);
      results.push({ name: rule.name, label: rule.label, reason: rule.reason });
    }
    return results.length === 3;
  });
  return results;
}

const DEFAULT_PANEL_W = 420;
const MIN_PANEL_W = 300;
const MAX_PANEL_W = 960;

export function NodeConfigPanel() {
  const { nodes, selectedNodeId, updateNodeData, removeNode, setSelectedNode } =
    useGraphStore();
  const node = nodes.find((n) => n.id === selectedNodeId);

  const isDataSource = node?.data?.type === 'data_source';
  const hasConnector = !!(node?.data as Record<string, unknown> | undefined)
    ?.connectorId;
  const [dsEditing, setDsEditing] = useState(!hasConnector);

  const [panelWidth, setPanelWidth] = useState(DEFAULT_PANEL_W);
  const dragging = useRef(false);
  const startX = useRef(0);
  const startW = useRef(DEFAULT_PANEL_W);

  const onDragStart = useCallback(
    (e: React.MouseEvent) => {
      e.preventDefault();
      dragging.current = true;
      startX.current = e.clientX;
      startW.current = panelWidth;

      const onMove = (ev: MouseEvent) => {
        if (!dragging.current) return;
        const delta = startX.current - ev.clientX;
        const maxW = Math.min(MAX_PANEL_W, window.innerWidth - 60);
        setPanelWidth(
          Math.min(maxW, Math.max(MIN_PANEL_W, startW.current + delta)),
        );
      };
      const onUp = () => {
        dragging.current = false;
        document.removeEventListener('mousemove', onMove);
        document.removeEventListener('mouseup', onUp);
        document.body.style.cursor = '';
        document.body.style.userSelect = '';
      };
      document.addEventListener('mousemove', onMove);
      document.addEventListener('mouseup', onUp);
      document.body.style.cursor = 'col-resize';
      document.body.style.userSelect = 'none';
    },
    [panelWidth],
  );

  if (!node) return null;

  return (
    <div
      className="absolute top-0 right-0 bottom-0 z-20 bg-white dark:bg-gray-900 border-l border-gray-200 dark:border-gray-700 flex overflow-hidden shadow-2xl"
      style={{
        width: Math.min(panelWidth, MAX_PANEL_W),
        maxWidth: 'calc(100% - 3rem)',
      }}
    >
      {/* drag handle */}
      <div
        onMouseDown={onDragStart}
        className="absolute left-0 top-0 bottom-0 w-1.5 cursor-col-resize z-10 hover:bg-blue-500/30 active:bg-blue-500/50 transition-colors"
      />

      <div className="flex flex-col flex-1 overflow-hidden">
        <div className="flex items-center justify-between px-4 py-3 border-b border-gray-200 dark:border-gray-700">
          <span className="text-gray-900 dark:text-white font-medium text-sm">
            Node Config
          </span>
          <div className="flex items-center gap-1">
            {isDataSource && hasConnector && (
              <button
                onClick={() => setDsEditing((prev) => !prev)}
                className="flex items-center gap-1 text-gray-400 hover:text-blue-500 dark:hover:text-blue-400 px-2 py-1 rounded text-xs transition-colors"
                title={dsEditing ? 'Hide config' : 'Edit data source'}
              >
                <Pencil size={14} />
              </button>
            )}
            <button
              onClick={() => {
                removeNode(node.id);
                setSelectedNode(null);
              }}
              className="flex items-center gap-1 text-red-400 hover:text-white hover:bg-red-600 px-2 py-1 rounded text-xs transition-colors"
              title="Delete this node"
            >
              <Trash2 size={14} />
            </button>
            <button
              onClick={() => setSelectedNode(null)}
              className="text-gray-400 hover:text-white p-1.5 rounded hover:bg-gray-700 transition-colors"
              title="Close panel"
            >
              <X size={14} />
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {/* Label */}
          <div>
            <label className="text-xs text-gray-500 dark:text-gray-400 block mb-1">
              Label
            </label>
            <input
              value={node.data.label}
              onChange={(e) =>
                updateNodeData(node.id, { label: e.target.value })
              }
              className="w-full bg-gray-100 dark:bg-gray-800 border border-gray-300 dark:border-gray-600 rounded px-3 py-1.5 text-gray-900 dark:text-white text-sm focus:outline-none focus:border-blue-500"
            />
          </div>

          {/* Description */}
          <div>
            <label className="text-xs text-gray-500 dark:text-gray-400 block mb-1">
              Description
            </label>
            <input
              value={node.data.description || ''}
              onChange={(e) =>
                updateNodeData(node.id, { description: e.target.value })
              }
              className="w-full bg-gray-100 dark:bg-gray-800 border border-gray-300 dark:border-gray-600 rounded px-3 py-1.5 text-gray-900 dark:text-white text-sm focus:outline-none focus:border-blue-500"
              placeholder="Optional tooltip"
            />
          </div>

          {/* Distribution config */}
          {node.data.type === 'distribution' && (
            <DistributionConfig
              nodeId={node.id}
              current={node.data.distribution}
              label={node.data.label}
              description={node.data.description}
            />
          )}

          {/* Formula config */}
          {node.data.type === 'formula' && (
            <FormulaConfig nodeId={node.id} formula={node.data.formula || ''} />
          )}

          {/* Data source config */}
          {node.data.type === 'data_source' && (
            <DataSourceConfig
              nodeId={node.id}
              editing={dsEditing}
              setEditing={setDsEditing}
            />
          )}

          {/* Output KPI config */}
          {node.data.type === 'output' && (
            <OutputConfig nodeId={node.id} target={node.data.target} />
          )}
        </div>
      </div>
    </div>
  );
}

// ── Shape Preview (client-side density) ──────────────────────────────────────

const SQRT2PI = Math.sqrt(2 * Math.PI);

function normalPdf(x: number, mu: number, sigma: number): number {
  const z = (x - mu) / sigma;
  return Math.exp(-0.5 * z * z) / (sigma * SQRT2PI);
}

function lnGamma(z: number): number {
  /* Lanczos coefficients — full precision from numerical recipes */
  /* eslint-disable no-loss-of-precision */
  const c = [
    76.18009172947146, -86.50532032941677, 24.01409824083091,
    -1.231739572450155, 0.001208650973866179, -0.000005395239384953,
  ];
  const ser0 = 1.000000000190015;
  const sqrt2pi = 2.5066282746310005;
  /* eslint-enable no-loss-of-precision */
  const x = z;
  let y = z;
  let tmp = x + 5.5;
  tmp -= (x + 0.5) * Math.log(tmp);
  let ser = ser0;
  for (let j = 0; j < 6; j += 1) {
    y += 1;
    ser += c[j] / y;
  }
  return -tmp + Math.log((sqrt2pi * ser) / x);
}

function betaFn(a: number, b: number): number {
  return Math.exp(lnGamma(a) + lnGamma(b) - lnGamma(a + b));
}

function betaPdf(x: number, a: number, b: number): number {
  if (x <= 0 || x >= 1) return 0;
  return (x ** (a - 1) * (1 - x) ** (b - 1)) / betaFn(a, b);
}

function gammaPdf(x: number, shape: number, scale: number): number {
  if (x <= 0) return 0;
  return (
    (x ** (shape - 1) * Math.exp(-x / scale)) /
    (scale ** shape * Math.exp(lnGamma(shape)))
  );
}

function poissonPmf(k: number, mu: number): number {
  if (k < 0 || !Number.isInteger(k)) return 0;
  let logP = -mu + k * Math.log(mu);
  for (let i = 2; i <= k; i += 1) logP -= Math.log(i);
  return Math.exp(logP);
}

function binomPmf(k: number, n: number, p: number): number {
  if (k < 0 || k > n || !Number.isInteger(k)) return 0;
  let logP = 0;
  for (let i = 0; i < k; i += 1) logP += Math.log(n - i) - Math.log(i + 1);
  logP += k * Math.log(p) + (n - k) * Math.log(1 - p);
  return Math.exp(logP);
}

interface DensityPoint {
  x: number;
  y: number;
}

function computeDensity(
  distName: string,
  params: Record<string, number>,
): DensityPoint[] {
  const N = 80;
  const pts: DensityPoint[] = [];
  const g = (k: string, d: number) => params[k] ?? d;

  switch (distName) {
    case 'norm': {
      const mu = g('loc', 0);
      const sigma = Math.max(g('scale', 1), 0.001);
      const lo = mu - 4 * sigma;
      const hi = mu + 4 * sigma;
      for (let i = 0; i <= N; i += 1) {
        const x = lo + ((hi - lo) * i) / N;
        pts.push({ x, y: normalPdf(x, mu, sigma) });
      }
      return pts;
    }
    case 'lognorm': {
      const s = Math.max(g('s', 0.5), 0.01);
      const loc = g('loc', 0);
      const scale = Math.max(g('scale', 1), 0.001);
      const hi = loc + scale * Math.exp(2.5 * s);
      for (let i = 1; i <= N; i += 1) {
        const x = loc + ((hi - loc) * i) / N;
        const z = x - loc;
        if (z > 0) {
          const logZ = Math.log(z / scale);
          const y = Math.exp(-0.5 * (logZ / s) ** 2) / (z * s * SQRT2PI);
          pts.push({ x, y });
        }
      }
      return pts;
    }
    case 'expon': {
      const loc = g('loc', 0);
      const scale = Math.max(g('scale', 1), 0.001);
      const hi = loc + 5 * scale;
      for (let i = 0; i <= N; i += 1) {
        const x = loc + ((hi - loc) * i) / N;
        const y = x < loc ? 0 : Math.exp(-(x - loc) / scale) / scale;
        pts.push({ x, y });
      }
      return pts;
    }
    case 'gamma': {
      const a = Math.max(g('a', 2), 0.01);
      const loc = g('loc', 0);
      const sc = Math.max(g('scale', 1), 0.001);
      const hi = loc + (a + 4 * Math.sqrt(a)) * sc;
      for (let i = 1; i <= N; i += 1) {
        const x = loc + ((hi - loc) * i) / N;
        pts.push({ x, y: gammaPdf(x - loc, a, sc) });
      }
      return pts;
    }
    case 'beta': {
      const a = Math.max(g('a', 2), 0.01);
      const b = Math.max(g('b', 5), 0.01);
      const loc = g('loc', 0);
      const sc = Math.max(g('scale', 1), 0.001);
      for (let i = 1; i < N; i += 1) {
        const t = i / N;
        const x = loc + t * sc;
        pts.push({ x, y: betaPdf(t, a, b) / sc });
      }
      return pts;
    }
    case 'uniform': {
      const lo = g('loc', 0);
      const w = Math.max(g('scale', 10), 0.001);
      const h = 1 / w;
      const pad = w * 0.15;
      pts.push(
        { x: lo - pad, y: 0 },
        { x: lo, y: h },
        { x: lo + w, y: h },
        { x: lo + w + pad, y: 0 },
      );
      return pts;
    }
    case 'triang': {
      const c = Math.max(0, Math.min(1, g('c', 0.5)));
      const lo = g('loc', 0);
      const w = Math.max(g('scale', 10), 0.001);
      const mode = lo + c * w;
      const peak = 2 / w;
      for (let i = 0; i <= N; i += 1) {
        const x = lo + (w * i) / N;
        const y =
          x <= mode
            ? (peak * (x - lo)) / (mode - lo || 0.001)
            : (peak * (lo + w - x)) / (lo + w - mode || 0.001);
        pts.push({ x, y: Math.max(0, y) });
      }
      return pts;
    }
    case 'pert': {
      const mn = g('min', 0);
      const mx = Math.max(g('max', 10), mn + 0.001);
      const md = Math.max(mn, Math.min(mx, g('mode', (mn + mx) / 2)));
      const lam = Math.max(g('lam', 4), 0.01);
      const mu = (mn + lam * md + mx) / (lam + 2);
      const range = mx - mn;
      const denom = (md - mu) * range;
      let alpha: number;
      let beta_p: number;
      if (Math.abs(denom) < 1e-9) {
        alpha = 1 + lam / 2;
        beta_p = alpha;
      } else {
        alpha = ((mu - mn) * (2 * md - mn - mx)) / denom;
        beta_p = (alpha * (mx - mu)) / (mu - mn);
      }
      alpha = Math.max(alpha, 0.01);
      beta_p = Math.max(beta_p, 0.01);
      for (let i = 1; i < N; i += 1) {
        const t = i / N;
        const x = mn + t * range;
        pts.push({ x, y: betaPdf(t, alpha, beta_p) / range });
      }
      return pts;
    }
    case 'poisson': {
      const mu = Math.max(g('mu', 5), 0.01);
      const loc = g('loc', 0);
      const lo = Math.max(0, Math.floor(mu - 4 * Math.sqrt(mu)));
      const hi = Math.ceil(mu + 5 * Math.sqrt(mu));
      for (let k = lo; k <= hi; k += 1)
        pts.push({ x: k + loc, y: poissonPmf(k, mu) });
      return pts;
    }
    case 'binom': {
      const n = Math.max(1, Math.round(g('n', 10)));
      const p = Math.max(0.001, Math.min(0.999, g('p', 0.5)));
      for (let k = 0; k <= n; k += 1) pts.push({ x: k, y: binomPmf(k, n, p) });
      return pts;
    }
    case 'geom': {
      const p = Math.max(0.001, Math.min(1, g('p', 0.3)));
      const hi = Math.min(50, Math.ceil(5 / p));
      for (let k = 1; k <= hi; k += 1)
        pts.push({ x: k, y: p * (1 - p) ** (k - 1) });
      return pts;
    }
    case 't': {
      const df = Math.max(1, g('df', 10));
      const loc = g('loc', 0);
      const sc = Math.max(g('scale', 1), 0.001);
      const spread = sc * (df > 2 ? Math.sqrt(df / (df - 2)) : 4);
      const lo = loc - 4 * spread;
      const hi = loc + 4 * spread;
      const coeff =
        Math.exp(lnGamma((df + 1) / 2) - lnGamma(df / 2)) /
        (Math.sqrt(df * Math.PI) * sc);
      for (let i = 0; i <= N; i += 1) {
        const x = lo + ((hi - lo) * i) / N;
        const z = (x - loc) / sc;
        pts.push({ x, y: coeff * (1 + (z * z) / df) ** (-(df + 1) / 2) });
      }
      return pts;
    }
    case 'weibull_min': {
      const c = Math.max(g('c', 1.5), 0.01);
      const loc = g('loc', 0);
      const sc = Math.max(g('scale', 1), 0.001);
      const hi = loc + sc * (-Math.log(0.001)) ** (1 / c);
      for (let i = 1; i <= N; i += 1) {
        const x = loc + ((hi - loc) * i) / N;
        const z = (x - loc) / sc;
        const y = (c / sc) * z ** (c - 1) * Math.exp(-(z ** c));
        pts.push({ x, y });
      }
      return pts;
    }
    default:
      return [];
  }
}

function ShapePreview({
  distName,
  params,
}: {
  distName: string;
  params?: Record<string, number>;
}) {
  const data = computeDensity(distName, params ?? {});
  if (data.length < 2) return null;

  const W = 260;
  const H = 80;
  const padL = 4;
  const padR = 4;
  const padT = 4;
  const padB = 14;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const maxY = Math.max(...data.map((d) => d.y), 1e-12);
  const minX = data[0].x;
  const maxX = data[data.length - 1].x;
  const rangeX = maxX - minX || 1;

  const sx = (x: number) => padL + ((x - minX) / rangeX) * plotW;
  const sy = (y: number) => padT + plotH - (y / maxY) * plotH;

  const isDiscrete = [
    'poisson',
    'binom',
    'nbinom',
    'geom',
    'hypergeom',
  ].includes(distName);

  let pathContent: string;
  if (isDiscrete) {
    const barW = Math.max(2, Math.min(12, plotW / data.length - 1));
    pathContent = data
      .map(
        (d) =>
          `<rect x="${sx(d.x) - barW / 2}" y="${sy(d.y)}" width="${barW}" height="${sy(0) - sy(d.y)}" rx="1"/>`,
      )
      .join('');
  } else {
    const line = data
      .map(
        (d, i) =>
          `${i === 0 ? 'M' : 'L'}${sx(d.x).toFixed(1)},${sy(d.y).toFixed(1)}`,
      )
      .join(' ');
    const area = `${line} L${sx(data[data.length - 1].x).toFixed(1)},${sy(0).toFixed(1)} L${sx(data[0].x).toFixed(1)},${sy(0).toFixed(1)} Z`;
    pathContent = `<path d="${area}" fill="currentColor" opacity="0.15"/><path d="${line}" fill="none" stroke="currentColor" stroke-width="1.5"/>`;
  }

  const tickCount = 5;
  const ticks = Array.from({ length: tickCount }, (_, i) => {
    const x = minX + (rangeX * i) / (tickCount - 1);
    return x;
  });
  const tickSvg = ticks
    .map(
      (x) =>
        `<text x="${sx(x)}" y="${H - 1}" text-anchor="middle" font-size="8" fill="currentColor" opacity="0.45">${Math.abs(x) >= 100 ? x.toFixed(0) : x.toFixed(1)}</text>`,
    )
    .join('');

  return (
    <div className="bg-gray-50 dark:bg-gray-800/50 rounded-lg px-3 py-2">
      <div className="text-[10px] text-gray-400 dark:text-gray-500 mb-1 uppercase tracking-wider">
        Shape preview
      </div>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="w-full text-blue-500 dark:text-blue-400"
        style={{ height: 80, maxHeight: 80 }}
        dangerouslySetInnerHTML={{
          __html: `<line x1="${padL}" y1="${sy(0)}" x2="${W - padR}" y2="${sy(0)}" stroke="currentColor" opacity="0.1" stroke-width="0.5"/>${isDiscrete ? `<g fill="currentColor" opacity="0.6">${pathContent}</g>` : pathContent}${tickSvg}`,
        }}
      />
    </div>
  );
}

// ── Distribution Config ───────────────────────────────────────────────────────

function DistributionConfig({
  nodeId,
  current,
  label = '',
  description = '',
}: {
  nodeId: string;
  current?: Record<string, unknown>;
  label?: string;
  description?: string;
}) {
  const { updateNodeData } = useGraphStore();
  const { data: distributions = [] } = useQuery({
    queryKey: ['distributions'],
    queryFn: distributionsApi.list,
    staleTime: Infinity,
  });

  const currentName = (current?.name as string) || 'norm';
  const distDef = distributions.find(
    (d: Record<string, unknown>) => d.name === currentName,
  );

  const updateParam = (key: string, val: number) => {
    updateNodeData(nodeId, {
      distribution: { ...(current || {}), [key]: val } as DistributionConfig,
    });
  };

  const setDistribution = (name: string) => {
    const def = distributions.find(
      (d: Record<string, unknown>) => d.name === name,
    );
    if (!def) return;
    const defaults: DistributionConfig = { name };
    (def.params as { name: string; default: number }[]).forEach((p) => {
      defaults[p.name] = p.default;
    });
    updateNodeData(nodeId, { distribution: defaults });
  };

  // Group distributions by family
  const byFamily = DIST_FAMILIES.reduce<Record<string, typeof distributions>>(
    (acc, f) => {
      acc[f] = distributions.filter(
        (d: Record<string, unknown>) => d.family === f,
      );
      return acc;
    },
    {},
  );

  const recommendations = getRecommendations(label, description);
  const tip = DIST_TIPS[currentName];
  const distLabel = (distDef as { label?: string })?.label ?? currentName;

  return (
    <div className="space-y-3">
      {/* Recommendations */}
      {recommendations.length > 0 && (
        <div className="bg-blue-50 dark:bg-gray-800 border border-blue-200 dark:border-blue-900 rounded-lg p-3">
          <div className="flex items-center gap-1.5 text-blue-400 text-xs font-medium mb-2">
            <Lightbulb size={12} />
            Suggested for &ldquo;{label}&rdquo;
          </div>
          <div className="flex flex-wrap gap-1.5 mb-2">
            {recommendations.map((r) => (
              <button
                key={r.name}
                onClick={() => setDistribution(r.name)}
                className={`text-xs px-2.5 py-1 rounded-full border transition-colors ${
                  currentName === r.name
                    ? 'bg-blue-600 border-blue-500 text-white'
                    : 'bg-gray-700 border-gray-600 text-gray-200 hover:border-blue-500 hover:text-white'
                }`}
              >
                {r.label}
                {currentName === r.name && ' ✓'}
              </button>
            ))}
          </div>
          {/* Show reason for the hovered/selected recommendation */}
          {recommendations.find((r) => r.name === currentName) && (
            <p className="text-gray-400 text-xs leading-relaxed">
              {recommendations.find((r) => r.name === currentName)!.reason}
            </p>
          )}
        </div>
      )}

      {/* Dropdown */}
      <div>
        <label className="text-xs text-gray-500 dark:text-gray-400 block mb-1">
          Distribution
        </label>
        <select
          value={currentName}
          onChange={(e) => setDistribution(e.target.value)}
          className="w-full bg-gray-100 dark:bg-gray-800 border border-gray-300 dark:border-gray-600 rounded px-3 py-1.5 text-gray-900 dark:text-white text-sm focus:outline-none focus:border-blue-500"
        >
          {Object.entries(byFamily).map(([family, dists]) => (
            <optgroup key={family} label={family}>
              {(dists as { name: string; label: string }[]).map((d) => (
                <option key={d.name} value={d.name}>
                  {d.label}
                </option>
              ))}
            </optgroup>
          ))}
        </select>
      </div>

      {/* When to use tip */}
      {tip && (
        <div className="bg-gray-50 dark:bg-gray-800 rounded-lg p-3 space-y-1">
          <div className="flex items-center gap-1.5 text-gray-300 text-xs font-medium">
            <Info size={12} className="text-gray-500" />
            {distLabel}
          </div>
          <p className="text-gray-400 text-xs leading-relaxed">{tip.when}</p>
          <p className="text-gray-500 text-xs italic">e.g. {tip.examples}</p>
        </div>
      )}

      {/* Live shape preview */}
      <ShapePreview
        distName={currentName}
        params={current as Record<string, number> | undefined}
      />

      {/* Parameters */}
      {distDef &&
        (
          distDef.params as {
            name: string;
            label: string;
            description: string;
            min?: number;
            max?: number;
            default: number;
            hint?: string;
          }[]
        ).map((param) => (
          <div key={param.name}>
            <label className="text-xs text-gray-500 dark:text-gray-400 block mb-1">
              {param.label}
            </label>
            <CommaNumberInput
              value={
                (current as Record<string, number>)?.[param.name] ??
                param.default
              }
              min={param.min ?? undefined}
              max={param.max ?? undefined}
              onChange={(v) => updateParam(param.name, v)}
            />
            {param.hint && (
              <p className="text-[11px] text-gray-400 dark:text-gray-500 mt-1 leading-snug">
                {param.hint}
              </p>
            )}
          </div>
        ))}

      {/* Validation warnings */}
      <ValidationMessages
        distName={currentName}
        params={(current as Record<string, number>) ?? {}}
      />

      {/* Understanding this distribution */}
      <UnderstandingSection distName={currentName} />
    </div>
  );
}

// ── Comma-formatted number input ─────────────────────────────────────────────

function formatWithCommas(n: number): string {
  if (Number.isNaN(n)) return '';
  const [int, dec] = String(n).split('.');
  const formatted = int.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  return dec !== undefined ? `${formatted}.${dec}` : formatted;
}

function CommaNumberInput({
  value,
  min,
  max,
  onChange,
}: {
  value: number;
  min?: number;
  max?: number;
  onChange: (v: number) => void;
}) {
  const [display, setDisplay] = useState(() => formatWithCommas(value));
  const [focused, setFocused] = useState(false);
  const prevValue = useRef(value);

  useEffect(() => {
    if (!focused && value !== prevValue.current) {
      setDisplay(formatWithCommas(value));
      prevValue.current = value;
    }
  }, [value, focused]);

  const handleChange = (e: ChangeEvent<HTMLInputElement>) => {
    const raw = e.target.value;
    setDisplay(raw);
    const numeric = parseFloat(raw.replace(/,/g, ''));
    if (!Number.isNaN(numeric)) {
      prevValue.current = numeric;
      onChange(numeric);
    }
  };

  const handleBlur = () => {
    setFocused(false);
    const numeric = parseFloat(display.replace(/,/g, ''));
    if (!Number.isNaN(numeric)) {
      setDisplay(formatWithCommas(numeric));
    }
  };

  return (
    <input
      type="text"
      inputMode="decimal"
      value={display}
      onChange={handleChange}
      onFocus={() => setFocused(true)}
      onBlur={handleBlur}
      min={min}
      max={max}
      className="w-full bg-gray-100 dark:bg-gray-800 border border-gray-300 dark:border-gray-600 rounded px-3 py-1.5 text-gray-900 dark:text-white text-sm focus:outline-none focus:border-blue-500"
    />
  );
}

// ── Validation messages ──────────────────────────────────────────────────────

function ValidationMessages({
  distName,
  params,
}: {
  distName: string;
  params: Record<string, number>;
}) {
  const msgs = useMemo(
    () => validateDistParams(distName, params),
    [distName, params],
  );
  if (msgs.length === 0) return null;

  return (
    <div className="space-y-1.5">
      {msgs.map((m, i) => (
        <div
          key={i}
          className={`flex items-start gap-1.5 text-xs leading-snug rounded-md px-2.5 py-1.5 ${
            m.level === 'error'
              ? 'bg-red-50 dark:bg-red-950/30 text-red-600 dark:text-red-400'
              : m.level === 'warning'
                ? 'bg-amber-50 dark:bg-amber-950/30 text-amber-600 dark:text-amber-400'
                : 'bg-blue-50 dark:bg-blue-950/20 text-blue-600 dark:text-blue-400'
          }`}
        >
          {m.level === 'error' ? (
            <AlertTriangle size={12} className="shrink-0 mt-0.5" />
          ) : m.level === 'warning' ? (
            <AlertTriangle size={12} className="shrink-0 mt-0.5" />
          ) : (
            <Lightbulb size={12} className="shrink-0 mt-0.5" />
          )}
          <span>{m.text}</span>
        </div>
      ))}
    </div>
  );
}

// ── Understanding this distribution (collapsible) ────────────────────────────

function UnderstandingSection({ distName }: { distName: string }) {
  const [open, setOpen] = useState(false);
  const info = DIST_UNDERSTANDING[distName];
  if (!info) return null;

  return (
    <div className="border border-gray-200 dark:border-gray-700 rounded-lg overflow-hidden">
      <button
        onClick={() => setOpen((o) => !o)}
        className="w-full flex items-center gap-2 px-3 py-2 text-xs text-gray-500 dark:text-gray-400 hover:bg-gray-50 dark:hover:bg-gray-800 transition-colors text-left"
      >
        <BookOpen size={12} className="shrink-0" />
        <span className="flex-1 font-medium">
          Understanding this distribution
        </span>
        <ChevronDown
          size={12}
          className={`shrink-0 transition-transform ${open ? 'rotate-180' : ''}`}
        />
      </button>
      {open && (
        <div className="px-3 pb-3 space-y-2.5 border-t border-gray-200 dark:border-gray-700 pt-2.5">
          <div>
            <div className="text-[10px] text-gray-400 dark:text-gray-500 uppercase tracking-wider mb-0.5">
              Shape
            </div>
            <p className="text-xs text-gray-600 dark:text-gray-300 leading-relaxed">
              {info.shape}
            </p>
          </div>
          <div>
            <div className="text-[10px] text-gray-400 dark:text-gray-500 uppercase tracking-wider mb-0.5">
              What the parameters do
            </div>
            <ul className="space-y-0.5">
              {info.paramEffects.map((e, i) => (
                <li
                  key={i}
                  className="text-xs text-gray-600 dark:text-gray-300 leading-relaxed flex gap-1.5"
                >
                  <span className="text-gray-400 shrink-0">•</span>
                  <span>{e}</span>
                </li>
              ))}
            </ul>
          </div>
          <div className="bg-gray-50 dark:bg-gray-800/50 rounded px-2.5 py-2">
            <div className="text-[10px] text-gray-400 dark:text-gray-500 uppercase tracking-wider mb-0.5">
              Worked example
            </div>
            <p className="text-xs text-gray-600 dark:text-gray-300 leading-relaxed italic">
              {info.example}
            </p>
          </div>
        </div>
      )}
    </div>
  );
}

// ── Formula Config ────────────────────────────────────────────────────────────

function labelToVarName(label: string) {
  return label.replace(/\s+/g, '_').replace(/-/g, '_');
}

function FormulaConfig({
  nodeId,
  formula,
}: {
  nodeId: string;
  formula: string;
}) {
  const { updateNodeData, nodes, edges } = useGraphStore();
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  /** Preserved when the textarea blurs (e.g. user clicks a variable chip). */
  const lastSelectionRef = useRef({ start: 0, end: 0 });
  const [guideOpen, setGuideOpen] = useState(false);
  const [expandedTemplate, setExpandedTemplate] = useState<string | null>(null);

  useEffect(() => {
    lastSelectionRef.current = { start: formula.length, end: formula.length };
    // Reset cursor position when switching nodes; formula.length is intentionally read here
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nodeId]);

  const syncSelectionFromTextarea = () => {
    const el = textareaRef.current;
    if (el && document.activeElement === el) {
      lastSelectionRef.current = {
        start: el.selectionStart,
        end: el.selectionEnd,
      };
    }
  };

  const upstreamVars = edges
    .filter((e) => e.target === nodeId)
    .map((e) => {
      const n = nodes.find((x) => x.id === e.source);
      if (!n) return null;
      const varName = labelToVarName(n.data.label);
      return { sourceId: e.source, varName, displayLabel: n.data.label };
    })
    .filter((v): v is NonNullable<typeof v> => v !== null);

  const insertVariable = (varName: string) => {
    const el = textareaRef.current;
    let start: number;
    let end: number;
    if (el && document.activeElement === el) {
      start = el.selectionStart;
      end = el.selectionEnd;
    } else {
      ({ start, end } = lastSelectionRef.current);
    }
    const next = formula.slice(0, start) + varName + formula.slice(end);
    updateNodeData(nodeId, { formula: next });
    const caret = start + varName.length;
    lastSelectionRef.current = { start: caret, end: caret };
    requestAnimationFrame(() => {
      if (el) {
        el.focus();
        el.setSelectionRange(caret, caret);
      }
    });
  };

  return (
    <div className="space-y-3">
      <div>
        <label className="text-xs text-gray-500 dark:text-gray-400 block mb-1">
          Formula
        </label>
        <textarea
          ref={textareaRef}
          value={formula}
          onChange={(e) => {
            updateNodeData(nodeId, { formula: e.target.value });
            queueMicrotask(() => syncSelectionFromTextarea());
          }}
          onSelect={syncSelectionFromTextarea}
          onKeyUp={syncSelectionFromTextarea}
          onMouseUp={syncSelectionFromTextarea}
          onBlur={() => {
            const ta = textareaRef.current;
            if (ta) {
              lastSelectionRef.current = {
                start: ta.selectionStart,
                end: ta.selectionEnd,
              };
            }
          }}
          rows={4}
          className="w-full bg-gray-100 dark:bg-gray-800 border border-gray-300 dark:border-gray-600 rounded px-3 py-1.5 text-gray-900 dark:text-white text-sm font-mono focus:outline-none focus:border-blue-500 resize-none"
          placeholder="e.g. traffic * conversion_rate * aov"
          spellCheck={false}
        />
      </div>
      {upstreamVars.length > 0 && (
        <div>
          <div className="text-xs text-gray-400 mb-1">
            Available variables{' '}
            <span className="text-gray-600">(click to insert)</span>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {upstreamVars.map(({ sourceId, varName, displayLabel }) => (
              <button
                key={sourceId}
                type="button"
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => insertVariable(varName)}
                className="group text-left bg-gray-100 dark:bg-gray-800 border border-gray-300 dark:border-gray-600 hover:border-green-500 hover:bg-gray-50 dark:hover:bg-gray-700 text-green-700 dark:text-green-300 text-xs px-2 py-1 rounded font-mono transition-colors"
                title={`Insert ${varName}`}
              >
                <span className="text-green-600 dark:text-green-400">
                  {varName}
                </span>
                {displayLabel !== varName && (
                  <span className="block text-[10px] text-gray-500 font-sans normal-case truncate max-w-[9rem] group-hover:text-gray-400">
                    {displayLabel}
                  </span>
                )}
              </button>
            ))}
          </div>
        </div>
      )}
      {/* Function reference */}
      <div className="space-y-1.5">
        <div className="flex items-baseline gap-2">
          <span className="text-[10px] text-gray-400 w-12 shrink-0">Math</span>
          <div className="flex flex-wrap gap-1">
            {[
              'abs',
              'sqrt',
              'log',
              'log10',
              'exp',
              'min',
              'max',
              'clip',
              'round',
            ].map((fn) => (
              <span
                key={fn}
                className="text-[10px] bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-400 px-1.5 py-0.5 rounded font-mono"
              >
                {fn}
              </span>
            ))}
          </div>
        </div>
        <div className="flex items-baseline gap-2">
          <span className="text-[10px] text-gray-400 w-12 shrink-0">
            Control
          </span>
          <span className="text-[10px] bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-400 px-1.5 py-0.5 rounded font-mono">
            if_else(cond, a, b)
          </span>
        </div>
        <div className="flex items-baseline gap-2">
          <span className="text-[10px] text-gray-400 w-12 shrink-0">
            Sample
          </span>
          <div className="flex flex-wrap gap-1">
            {[
              'norm(mu, σ)',
              'uniform(lo, hi)',
              'triang(lo, mode, hi)',
              'lognorm(mu, σ)',
              'expon(scale)',
            ].map((fn) => (
              <span
                key={fn}
                className="text-[10px] bg-blue-50 dark:bg-blue-900 text-blue-700 dark:text-blue-200 px-1.5 py-0.5 rounded font-mono"
              >
                {fn}
              </span>
            ))}
          </div>
        </div>
      </div>

      {/* Conditional distributions guide */}
      <div className="border border-gray-200 dark:border-gray-700 rounded-lg overflow-hidden">
        <button
          type="button"
          onMouseDown={(e) => e.preventDefault()}
          onClick={() => setGuideOpen((o) => !o)}
          className="w-full flex items-center justify-between px-3 py-2 text-xs text-gray-600 dark:text-gray-400 hover:bg-gray-50 dark:hover:bg-gray-800 transition-colors"
        >
          <span className="flex items-center gap-1.5">
            <Lightbulb className="w-3.5 h-3.5 text-yellow-500" />
            Conditional distributions
          </span>
          <ChevronDown
            className={`w-3.5 h-3.5 transition-transform ${guideOpen ? 'rotate-180' : ''}`}
          />
        </button>
        {guideOpen && (
          <div className="px-3 pb-3 space-y-2 border-t border-gray-200 dark:border-gray-700 pt-2">
            <p className="text-[11px] text-gray-500 dark:text-gray-400">
              Use{' '}
              <code className="bg-gray-100 dark:bg-gray-800 px-1 rounded">
                if_else
              </code>{' '}
              with distribution functions to model scenarios where uncertainty
              shifts based on a parent node's value.
            </p>
            {(() => {
              const firstVar = upstreamVars[0]?.varName ?? 'input';
              const templates = [
                {
                  title: 'Binary scenario',
                  subtitle: 'Different distributions per regime',
                  formula: `if_else(${firstVar} > 0.5, norm(100, 10), norm(150, 25))`,
                },
                {
                  title: 'Scale with noise',
                  subtitle: 'Variance changes by condition',
                  formula: `if_else(${firstVar} > 0, ${firstVar} * norm(1, 0.05), ${firstVar} * norm(1, 0.20))`,
                },
              ];
              return templates.map((t) => {
                const understanding = COND_DIST_UNDERSTANDING[t.title];
                const isExpanded = expandedTemplate === t.title;
                return (
                  <div
                    key={t.title}
                    className="bg-blue-50 dark:bg-gray-800 border border-blue-200 dark:border-blue-900 rounded-lg overflow-hidden"
                  >
                    {/* Insert row */}
                    <button
                      type="button"
                      onMouseDown={(e) => e.preventDefault()}
                      onClick={() => insertVariable(t.formula)}
                      className="w-full text-left p-3 hover:bg-blue-100 dark:hover:bg-gray-700/60 transition-colors group"
                    >
                      <div className="flex items-center justify-between mb-1">
                        <span className="text-[11px] font-medium text-gray-700 dark:text-gray-300">
                          {t.title}
                        </span>
                        <span className="text-[10px] text-blue-500 dark:text-blue-400 opacity-0 group-hover:opacity-100 transition-opacity">
                          click to insert
                        </span>
                      </div>
                      <span className="text-[10px] text-gray-500 dark:text-gray-400 block mb-1.5">
                        {t.subtitle}
                      </span>
                      <code className="text-[10px] text-blue-700 dark:text-blue-300 font-mono break-all">
                        {t.formula}
                      </code>
                    </button>
                    {/* Understanding toggle */}
                    {understanding && (
                      <>
                        <button
                          type="button"
                          onMouseDown={(e) => e.preventDefault()}
                          onClick={() =>
                            setExpandedTemplate(isExpanded ? null : t.title)
                          }
                          className="w-full flex items-center gap-1.5 px-3 py-1.5 text-[10px] text-gray-500 dark:text-gray-400 hover:bg-blue-100 dark:hover:bg-gray-700/50 transition-colors border-t border-blue-200 dark:border-gray-700"
                        >
                          <BookOpen size={10} className="shrink-0" />
                          <span className="flex-1 text-left">
                            Understanding this pattern
                          </span>
                          <ChevronDown
                            size={10}
                            className={`shrink-0 transition-transform ${isExpanded ? 'rotate-180' : ''}`}
                          />
                        </button>
                        {isExpanded && (
                          <div className="px-3 pb-3 pt-2.5 space-y-2.5 border-t border-blue-200 dark:border-gray-700">
                            <div className="bg-gray-50 dark:bg-gray-800/50 rounded px-2.5 py-2">
                              <div className="text-[10px] text-gray-400 dark:text-gray-500 uppercase tracking-wider mb-0.5">
                                Example
                              </div>
                              <p className="text-xs text-gray-600 dark:text-gray-300 leading-relaxed">
                                {understanding.example}
                              </p>
                            </div>
                            <div>
                              <div className="text-[10px] text-gray-400 dark:text-gray-500 uppercase tracking-wider mb-0.5">
                                What the parameters do
                              </div>
                              <ul className="space-y-0.5">
                                {understanding.paramEffects.map((effect, i) => (
                                  <li
                                    key={i}
                                    className="text-xs text-gray-600 dark:text-gray-300 leading-relaxed flex gap-1.5"
                                  >
                                    <span className="text-gray-400 shrink-0">
                                      •
                                    </span>
                                    <span>{effect}</span>
                                  </li>
                                ))}
                              </ul>
                            </div>
                            <div>
                              <div className="text-[10px] text-gray-400 dark:text-gray-500 uppercase tracking-wider mb-0.5">
                                Shape
                              </div>
                              <p className="text-xs text-gray-600 dark:text-gray-300 leading-relaxed">
                                {understanding.shape}
                              </p>
                            </div>
                          </div>
                        )}
                      </>
                    )}
                  </div>
                );
              });
            })()}
          </div>
        )}
      </div>
    </div>
  );
}

// ── Data Source Config ────────────────────────────────────────────────────────

interface FitResult {
  name: string;
  params: Record<string, number>;
  aic: number;
  ks_pvalue: number;
}

interface PreviewData {
  column: number[];
  stats: {
    count?: number;
    mean?: number;
    std?: number;
    min?: number;
    max?: number;
  } | null;
  histogram: { x: number; y: number }[];
  columns?: string[];
}

function DataSourceConfig({
  nodeId,
  editing,
  setEditing,
}: {
  nodeId: string;
  editing: boolean;
  setEditing: (v: boolean | ((prev: boolean) => boolean)) => void;
}) {
  const { updateNodeData, graphId, nodes } = useGraphStore();
  const node = nodes.find((n) => n.id === nodeId);
  const nodeData = node?.data as Record<string, unknown> | undefined;
  const savedPresto =
    (nodeData?.prestoConnection as
      | Record<string, string | number>
      | undefined) || {};

  const [sourceTab, setSourceTab] = useState<'sheets' | 'local' | 'presto'>(
    'sheets',
  );
  const [url, setUrl] = useState(
    (nodeData?.connectorConfig as Record<string, string> | undefined)
      ?.csv_url || '',
  );
  const [pastedCsv, setPastedCsv] = useState('');
  const [columns, setColumns] = useState<string[] | null>(null);
  const [selectedColumn, setSelectedColumn] = useState(
    (nodeData?.columnName as string) || '',
  );
  const [simulationMode, setSimulationMode] = useState<'bootstrap' | 'fit'>(
    (nodeData?.simulationMode as 'bootstrap' | 'fit') || 'bootstrap',
  );
  const [previewData, setPreviewData] = useState<PreviewData | null>(null);
  const [fits, setFits] = useState<FitResult[] | null>(
    (nodeData?.fitFamilies as FitResult[] | undefined) ?? null,
  );
  const storedFitName = (
    nodeData?.fitDistribution as DistributionConfig | undefined
  )?.name;
  const initialFitIdx =
    fits && storedFitName
      ? Math.max(
          0,
          fits.findIndex((f) => f.name === storedFitName),
        )
      : 0;
  const [selectedFitIdx, setSelectedFitIdx] = useState<number>(initialFitIdx);
  const [showAllDists, setShowAllDists] = useState(false);
  const { data: allDistributions = [] } = useQuery({
    queryKey: ['distributions'],
    queryFn: distributionsApi.list,
    staleTime: Infinity,
  });
  const [status, setStatus] = useState<
    'idle' | 'loading' | 'applying' | 'applied' | 'error'
  >('idle');
  const [error, setError] = useState<string | null>(null);
  const [sheetMeta, setSheetMeta] = useState<{
    spreadsheet_id: string;
    gid: number;
  } | null>(null);
  const [googleSigningIn, setGoogleSigningIn] = useState(false);
  const [, googleTokBump] = useState(0);
  const csvFileInputRef = useRef<HTMLInputElement>(null);
  const googleClientId = (
    (typeof process !== 'undefined' && process.env
      ? (process.env.REACT_APP_GOOGLE_OAUTH_CLIENT_ID as string | undefined)
      : undefined) ?? ''
  ).trim();

  // Google Drive picker state
  const [showDrivePicker, setShowDrivePicker] = useState(false);
  const [selectedSheet, setSelectedSheet] = useState<{
    id: string;
    name: string;
  } | null>(null);
  const [sheetTabs, setSheetTabs] = useState<
    { gid: number; title: string; index: number }[] | null
  >(null);
  const [selectedTab, setSelectedTab] = useState<number>(0);
  const [loadingTabs, setLoadingTabs] = useState(false);

  useEffect(
    () => subscribeGoogleAccessToken(() => googleTokBump((n) => n + 1)),
    [],
  );

  const [hubbleQuery, setHubbleQuery] = useState(
    String(savedPresto.query || ''),
  );
  const [hubblePreview, setHubblePreview] = useState<
    Record<string, unknown>[] | null
  >(null);
  const [hubbleRowCount, setHubbleRowCount] = useState<number>(0);

  const [historyOpen, setHistoryOpen] = useState(false);
  const historyRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!historyOpen) return undefined;
    const handler = (e: MouseEvent) => {
      if (
        historyRef.current &&
        !historyRef.current.contains(e.target as Node)
      ) {
        setHistoryOpen(false);
      }
    };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, [historyOpen]);

  const switchSourceTab = (t: 'sheets' | 'local' | 'presto') => {
    setSourceTab(t);
    setColumns(null);
    setPreviewData(null);
    setFits(null);
    setError(null);
    if (t !== 'sheets') {
      setSheetMeta(null);
    }
  };

  // If node already has a connectorId, show it as connected
  const existingConnectorId = nodeData?.connectorId as string | undefined;
  const isConnected = !!existingConnectorId && status === 'idle';

  // Restore preview stats from stored connector when revisiting the node
  useEffect(() => {
    if (!existingConnectorId || previewData) {
      return undefined;
    }
    let cancelled = false;
    connectorsApi
      .get(existingConnectorId)
      .then((conn) => {
        if (cancelled || !conn?.sample_data) return;
        const sd = conn.sample_data as {
          column?: number[];
          stats?: PreviewData['stats'];
          columns?: string[];
        };
        const col = sd.column ?? [];
        let histogram: { x: number; y: number }[] = [];
        if (col.length > 0) {
          const mn = Math.min(...col);
          const mx = Math.max(...col);
          const bins = Math.min(30, Math.max(5, Math.floor(col.length / 5)));
          const width = (mx - mn) / bins || 1;
          const counts = new Array<number>(bins).fill(0);
          col.forEach((v) => {
            const idx = Math.min(Math.floor((v - mn) / width), bins - 1);
            counts[idx] += 1;
          });
          histogram = counts.map((c, i) => ({
            x: mn + (i + 0.5) * width,
            y: c,
          }));
        }
        setPreviewData({
          column: col,
          stats: sd.stats ?? null,
          histogram,
          columns: sd.columns,
        });
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [existingConnectorId]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleDeleteHistoryEntry = (connectorId: string) => {
    const updated = (
      (nodeData?.connectorHistory as ConnectorHistoryEntry[] | undefined) ?? []
    ).filter((h) => h.connectorId !== connectorId);
    updateNodeData(nodeId, { connectorHistory: updated });
  };

  const handleLoadUrl = async () => {
    if (!url.trim()) return;
    setStatus('loading');
    setError(null);
    setColumns(null);
    setPreviewData(null);
    setSheetMeta(null);
    try {
      const result = await connectorsApi.inspect(url.trim());
      setColumns(result.columns);
      if (result.auth_mode === 'user_google' && result.spreadsheet_id) {
        setSheetMeta({
          spreadsheet_id: String(result.spreadsheet_id),
          gid: Number(result.gid) || 0,
        });
      } else {
        setSheetMeta(null);
      }
      if (result.resolved_url && result.resolved_url !== url.trim()) {
        setUrl(result.resolved_url);
      }
      if (result.columns.length > 0 && !selectedColumn) {
        setSelectedColumn(result.columns[0]);
      }
      setStatus('idle');
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } }; message?: string })
          ?.response?.data?.detail ||
        (err as { message?: string })?.message ||
        'Failed to load columns';
      setError(typeof msg === 'string' ? msg : 'Failed to load columns');
      setStatus('error');
    }
  };

  const applyParsedCsvText = (text: string) => {
    const lines = text.trim().split('\n');
    if (!lines.length) return;
    const headers = lines[0]
      .split(',')
      .map((c) => c.trim().replace(/^"|"$/g, ''));
    setColumns(headers);
    if (headers.length > 0 && !selectedColumn) setSelectedColumn(headers[0]);
    setPreviewData(null);
  };

  const handleParseCsv = () => {
    applyParsedCsvText(pastedCsv);
  };

  const handleLocalCsvFile = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const text = String(reader.result || '');
      setPastedCsv(text);
      applyParsedCsvText(text);
    };
    reader.readAsText(file);
  };

  const handleGoogleSignIn = async () => {
    if (!googleClientId) return;
    setGoogleSigningIn(true);
    setError(null);
    try {
      const t = await requestGoogleSheetsAccessToken(googleClientId);
      setGoogleAccessToken(t);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Google sign-in failed';
      setError(msg);
    } finally {
      setGoogleSigningIn(false);
    }
  };

  const handleDriveFileSelect = async (file: {
    id: string;
    name: string;
    mimeType: string;
    size?: number;
    thumbnailLink?: string;
    webViewLink: string;
    modifiedTime: string;
  }) => {
    setSelectedSheet({ id: file.id, name: file.name });
    setError(null);
    setColumns(null);
    setPreviewData(null);
    setSheetTabs(null);

    const sheetUrl = `https://docs.google.com/spreadsheets/d/${file.id}/edit`;
    setUrl(sheetUrl);
    setSheetMeta({ spreadsheet_id: file.id, gid: 0 });

    setLoadingTabs(true);
    try {
      const result = await connectorsApi.listSheetTabs(file.id);
      setSheetTabs(result.tabs);
      if (result.tabs.length > 0) {
        setSelectedTab(result.tabs[0].gid);
      }
    } catch {
      setSheetTabs(null);
    } finally {
      setLoadingTabs(false);
    }
  };

  const handleLoadFromDrive = async () => {
    if (!selectedSheet) return;
    const gid = selectedTab;
    const sheetUrl = `https://docs.google.com/spreadsheets/d/${selectedSheet.id}/edit#gid=${gid}`;
    setUrl(sheetUrl);
    setSheetMeta({ spreadsheet_id: selectedSheet.id, gid });

    setStatus('loading');
    setError(null);
    setColumns(null);
    setPreviewData(null);
    try {
      const result = await connectorsApi.inspect(sheetUrl);
      setColumns(result.columns);
      if (result.columns.length > 0 && !selectedColumn) {
        setSelectedColumn(result.columns[0]);
      }
      setStatus('idle');
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } }; message?: string })
          ?.response?.data?.detail ||
        (err as { message?: string })?.message ||
        'Failed to load columns';
      setError(typeof msg === 'string' ? msg : 'Failed to load columns');
      setStatus('error');
    }
  };

  const handleInspectHubble = async () => {
    if (!hubbleQuery.trim()) return;
    setStatus('loading');
    setError(null);
    setColumns(null);
    setPreviewData(null);
    setHubblePreview(null);
    try {
      const result = await connectorsApi.inspectHubble(hubbleQuery.trim());
      setColumns(result.columns || []);
      setHubblePreview(result.preview || null);
      setHubbleRowCount(result.row_count || 0);
      if (result.columns?.length > 0 && !selectedColumn) {
        setSelectedColumn(result.columns[0]);
      }
      setStatus('idle');
      updateNodeData(nodeId, {
        prestoConnection: { query: hubbleQuery.trim() },
      });
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } }; message?: string })
          ?.response?.data?.detail ||
        (err as { message?: string })?.message ||
        'Query failed';
      setError(typeof msg === 'string' ? msg : 'Query failed');
      setStatus('error');
    }
  };

  const { saveGraph } = useGraphStore();

  const handleApply = async () => {
    if (!selectedColumn) return;

    let currentGraphId = graphId;
    if (!currentGraphId) {
      setStatus('applying');
      setError(null);
      try {
        await saveGraph();
        currentGraphId = useGraphStore.getState().graphId;
        if (!currentGraphId) {
          setError('Failed to save graph. Please try again.');
          setStatus('error');
          return;
        }
      } catch {
        setError('Failed to save graph. Please try again.');
        setStatus('error');
        return;
      }
    }

    setStatus('applying');
    setError(null);

    try {
      let id: string;

      let connType: string = (nodeData?.connectorType as string) || 'unknown';

      // If only simulationMode changed, reuse the existing connector
      const canReuseConnector =
        existingConnectorId &&
        selectedColumn === (nodeData?.columnName as string);

      if (canReuseConnector) {
        id = existingConnectorId;
      } else {
        let connConfig: Record<string, unknown>;

        if (sourceTab === 'sheets') {
          connType = 'gsheets';
          if (sheetMeta?.spreadsheet_id) {
            connConfig = {
              auth_mode: 'user_google',
              spreadsheet_id: sheetMeta.spreadsheet_id,
              gid: sheetMeta.gid,
              column: selectedColumn,
              csv_url: url.trim(),
            };
          } else if (existingConnectorId) {
            const existing = await connectorsApi.get(existingConnectorId);
            connConfig = { ...existing.config, column: selectedColumn };
          } else {
            connConfig = { csv_url: url.trim(), column: selectedColumn };
          }
        } else if (sourceTab === 'presto') {
          connType = 'hubble';
          connConfig = {
            query: hubbleQuery.trim(),
            column: selectedColumn,
          };
        } else {
          // Local file or pasted CSV — values only in browser
          const lines = pastedCsv.trim().split('\n');
          const headers = lines[0]
            .split(',')
            .map((c) => c.trim().replace(/^"|"$/g, ''));
          const colIndex = headers.indexOf(selectedColumn);
          const values = lines
            .slice(1)
            .map(
              (line) =>
                line.split(',')[colIndex]?.trim().replace(/^"|"$/g, '') ?? '',
            )
            .filter((v) => v !== '')
            .map(Number)
            .filter((n) => !Number.isNaN(n));
          connType = 'csv_paste';
          connConfig = { values, column: selectedColumn };
        }

        const created = await connectorsApi.create({
          graph_id: currentGraphId!,
          node_id: nodeId,
          connector_type: connType!,
          config: connConfig!,
        });
        id = created.id;
      }

      // Fetch preview (saves sample_data to DB)
      const preview = await connectorsApi.preview(id);
      setPreviewData(preview);

      // Optionally fit distributions
      let fitDistribution: Record<string, unknown> | undefined;
      let fitFamilies: FitResult[] | undefined;
      if (simulationMode === 'fit') {
        const fitResult = await connectorsApi.fit(id);
        setFits(fitResult.fits);
        setSelectedFitIdx(0);
        fitFamilies = fitResult.fits ?? undefined;
        if (fitResult.fits?.length > 0) {
          const best = fitResult.fits[0];
          fitDistribution = { name: best.name, ...best.params };
        }
      } else {
        setFits(null);
      }

      const querySnippet =
        hubbleQuery.trim().length > 40
          ? `${hubbleQuery.trim().slice(0, 40)}…`
          : hubbleQuery.trim();
      const label = canReuseConnector
        ? (nodeData?.connectorLabel as string) || 'Data Source'
        : sourceTab === 'sheets' && selectedSheet
          ? selectedSheet.name
          : sourceTab === 'sheets' && url.trim()
            ? url.trim()
            : sourceTab === 'local'
              ? 'Local CSV'
              : sourceTab === 'presto'
                ? querySnippet || 'Hubble Query'
                : 'Data Source';

      const newEntry: ConnectorHistoryEntry = {
        connectorId: id,
        connectorType: connType,
        connectorLabel: label,
        columnName: selectedColumn,
        simulationMode,
        fitDistribution: fitDistribution as DistributionConfig | undefined,
      };

      let prevHistory =
        (nodeData?.connectorHistory as ConnectorHistoryEntry[] | undefined) ??
        [];

      // Backfill the currently active connection if history is empty (legacy node)
      if (
        prevHistory.length === 0 &&
        existingConnectorId &&
        existingConnectorId !== id
      ) {
        prevHistory = [
          {
            connectorId: existingConnectorId,
            connectorType: (nodeData?.connectorType as string) || 'unknown',
            connectorLabel:
              (nodeData?.connectorLabel as string) ||
              (nodeData?.columnName as string) ||
              'Previous source',
            columnName: (nodeData?.columnName as string) || '',
            simulationMode:
              (nodeData?.simulationMode as 'bootstrap' | 'fit') || 'bootstrap',
            fitDistribution: nodeData?.fitDistribution as
              | DistributionConfig
              | undefined,
          },
        ];
      }

      const deduped = prevHistory.filter((h) => h.connectorId !== id);
      const updatedHistory = [newEntry, ...deduped].slice(0, 10);

      updateNodeData(nodeId, {
        connectorId: id,
        connectorType: connType,
        connectorLabel: label,
        columnName: selectedColumn,
        simulationMode,
        fitDistribution: fitDistribution as DistributionConfig | undefined,
        fitFamilies,
        connectorHistory: updatedHistory,
        ...(sourceTab === 'presto'
          ? { prestoConnection: { query: hubbleQuery.trim() } }
          : {}),
      });

      setEditing(false);
      setStatus('applied');
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } }; message?: string })
          ?.response?.data?.detail ||
        (err as { message?: string })?.message ||
        'Failed to connect data';
      setError(msg);
      setStatus('error');
    }
  };

  const isBusy = status === 'loading' || status === 'applying';

  return (
    <div className="space-y-4">
      {/* Active connection + history dropdown */}
      {isConnected &&
        (() => {
          const activeId = nodeData?.connectorId as string;
          const cType = (nodeData?.connectorType as string) || '';
          const cLabel = (nodeData?.connectorLabel as string) || '';
          const colName = (nodeData?.columnName as string) || '';

          // Build a display list: ensure the current connection is always in the list
          const rawHistory =
            (nodeData?.connectorHistory as
              | ConnectorHistoryEntry[]
              | undefined) ?? [];
          const currentInHistory = rawHistory.some(
            (h) => h.connectorId === activeId,
          );
          const displayList: ConnectorHistoryEntry[] = currentInHistory
            ? rawHistory
            : [
                {
                  connectorId: activeId,
                  connectorType: cType || 'unknown',
                  connectorLabel: cLabel || colName || 'Data Source',
                  columnName: colName,
                  simulationMode:
                    (nodeData?.simulationMode as 'bootstrap' | 'fit') ||
                    'bootstrap',
                  fitDistribution: nodeData?.fitDistribution as
                    | DistributionConfig
                    | undefined,
                },
                ...rawHistory,
              ];

          const fmtLabel = (h: ConnectorHistoryEntry) => {
            const prefix =
              h.connectorType === 'gsheets'
                ? 'Sheets'
                : h.connectorType === 'hubble'
                  ? 'Hubble'
                  : h.connectorType === 'presto'
                    ? 'Presto'
                    : h.connectorType === 'csv_paste'
                      ? 'CSV'
                      : 'Source';
            const name = h.connectorLabel || 'Untitled';
            return `${prefix} · ${name} · ${h.columnName}`;
          };

          return (
            <div className="space-y-2">
              {displayList.length > 1 ? (
                <div>
                  <label className="text-xs text-gray-500 dark:text-gray-400 block mb-1">
                    Active data source
                  </label>
                  <div className="relative" ref={historyRef}>
                    <button
                      type="button"
                      onClick={() => setHistoryOpen((o) => !o)}
                      className="w-full flex items-center justify-between gap-2 bg-green-50 dark:bg-green-900/30 border border-green-300 dark:border-green-700 rounded-lg px-3 py-2 text-green-800 dark:text-green-200 text-xs font-medium focus:outline-none hover:border-green-500 transition-colors"
                    >
                      <span className="truncate">
                        {fmtLabel(
                          displayList.find((h) => h.connectorId === activeId) ||
                            displayList[0],
                        )}
                      </span>
                      <ChevronDown
                        size={12}
                        className={`flex-shrink-0 transition-transform ${historyOpen ? 'rotate-180' : ''}`}
                      />
                    </button>

                    {historyOpen && (
                      <div className="absolute z-50 top-full mt-1 w-full bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-lg shadow-lg overflow-hidden">
                        {displayList.map((h) => (
                          <div
                            key={h.connectorId}
                            className={`flex items-center gap-2 px-2.5 py-2 text-xs ${
                              h.connectorId === activeId
                                ? 'bg-green-50 dark:bg-green-900/20'
                                : 'hover:bg-gray-50 dark:hover:bg-gray-800'
                            }`}
                          >
                            <span className="w-3 flex-shrink-0">
                              {h.connectorId === activeId && (
                                <Check
                                  size={11}
                                  className="text-green-600 dark:text-green-400"
                                />
                              )}
                            </span>
                            <button
                              type="button"
                              className="flex-1 text-left text-gray-800 dark:text-gray-200 truncate"
                              onClick={() => {
                                updateNodeData(nodeId, {
                                  connectorId: h.connectorId,
                                  connectorType: h.connectorType,
                                  connectorLabel: h.connectorLabel,
                                  columnName: h.columnName,
                                  simulationMode: h.simulationMode,
                                  fitDistribution: h.fitDistribution,
                                });
                                setHistoryOpen(false);
                              }}
                            >
                              {fmtLabel(h)}
                            </button>
                            {h.connectorId !== activeId && (
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  handleDeleteHistoryEntry(h.connectorId);
                                }}
                                title="Remove from history"
                                className="flex-shrink-0 text-gray-400 hover:text-red-500 dark:hover:text-red-400 transition-colors p-0.5 rounded"
                              >
                                <Trash2 size={11} />
                              </button>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ) : (
                <div className="bg-green-50 dark:bg-green-900/30 border border-green-200 dark:border-green-700 rounded-lg px-3 py-2">
                  <div className="flex items-center gap-2">
                    <Check
                      size={12}
                      className="text-green-600 dark:text-green-400 flex-shrink-0"
                    />
                    <span className="text-green-700 dark:text-green-300 text-xs font-medium truncate">
                      {fmtLabel(displayList[0])}
                    </span>
                  </div>
                </div>
              )}
              <button
                onClick={() => setEditing(!editing)}
                className="w-full text-center text-gray-500 hover:text-gray-700 dark:text-gray-400 dark:hover:text-gray-200 text-xs py-1 transition-colors"
              >
                {editing ? '▲ Hide config' : '＋ Add new source'}
              </button>
            </div>
          );
        })()}

      {/* Source tabs — shown when editing or no connection exists */}
      {
        editing && (
          <>
            <div>
              <div className="flex flex-wrap bg-gray-100 dark:bg-gray-800 rounded-lg p-0.5 mb-3 gap-0.5">
                <button
                  type="button"
                  onClick={() => switchSourceTab('sheets')}
                  className={`flex items-center gap-1 justify-center py-1.5 px-2 rounded-md text-xs transition-colors flex-1 min-w-[5.5rem] ${
                    sourceTab === 'sheets'
                      ? 'bg-gray-300 dark:bg-gray-600 text-gray-900 dark:text-white'
                      : 'text-gray-400 hover:text-white'
                  }`}
                >
                  <Link size={11} /> Sheets / URL
                </button>
                <button
                  type="button"
                  onClick={() => switchSourceTab('local')}
                  className={`flex items-center gap-1 justify-center py-1.5 px-2 rounded-md text-xs transition-colors flex-1 min-w-[5.5rem] ${
                    sourceTab === 'local'
                      ? 'bg-gray-300 dark:bg-gray-600 text-gray-900 dark:text-white'
                      : 'text-gray-400 hover:text-white'
                  }`}
                >
                  <Upload size={11} /> Local CSV
                </button>
                <button
                  type="button"
                  onClick={() => switchSourceTab('presto')}
                  className={`flex items-center gap-1 justify-center py-1.5 px-2 rounded-md text-xs transition-colors flex-1 min-w-[5.5rem] ${
                    sourceTab === 'presto'
                      ? 'bg-gray-300 dark:bg-gray-600 text-gray-900 dark:text-white'
                      : 'text-gray-400 hover:text-white'
                  }`}
                >
                  <Database size={11} /> Hubble
                </button>
              </div>

              {sourceTab === 'sheets' ? (
                <div className="space-y-3">
                  {/* Browse Google Drive button */}
                  <button
                    type="button"
                    onClick={() => setShowDrivePicker(true)}
                    disabled={isBusy}
                    className="w-full flex items-center justify-center gap-2 bg-green-600 hover:bg-green-500 disabled:opacity-40 text-white text-xs px-3 py-2 rounded-lg transition-colors font-medium"
                  >
                    <FaGoogleDrive className="w-3.5 h-3.5" />
                    Browse Google Drive
                  </button>

                  {/* Selected sheet info + tab picker */}
                  {selectedSheet && (
                    <div className="bg-green-50 dark:bg-green-900/20 border border-green-200 dark:border-green-700 rounded-lg p-2.5 space-y-2">
                      <div className="flex items-center gap-2">
                        <FileSpreadsheet
                          size={14}
                          className="text-green-600 dark:text-green-400 flex-shrink-0"
                        />
                        <div className="min-w-0 flex-1">
                          <div className="text-green-800 dark:text-green-300 text-xs font-medium truncate">
                            {selectedSheet.name}
                          </div>
                        </div>
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedSheet(null);
                            setSheetTabs(null);
                            setUrl('');
                            setSheetMeta(null);
                            setColumns(null);
                            setPreviewData(null);
                          }}
                          className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-300"
                        >
                          <X size={12} />
                        </button>
                      </div>
                      {loadingTabs ? (
                        <div className="flex items-center gap-1.5 text-gray-500 text-xs">
                          <Loader2 size={11} className="animate-spin" /> Loading
                          tabs…
                        </div>
                      ) : sheetTabs && sheetTabs.length > 1 ? (
                        <div>
                          <label className="text-xs text-gray-500 dark:text-gray-400 block mb-0.5">
                            Sheet tab
                          </label>
                          <select
                            value={selectedTab}
                            onChange={(e) =>
                              setSelectedTab(Number(e.target.value))
                            }
                            className="w-full bg-white dark:bg-gray-800 border border-gray-300 dark:border-gray-600 rounded px-2 py-1 text-gray-900 dark:text-white text-xs focus:outline-none focus:border-green-500"
                          >
                            {sheetTabs.map((tab) => (
                              <option key={tab.gid} value={tab.gid}>
                                {tab.title}
                              </option>
                            ))}
                          </select>
                        </div>
                      ) : null}
                      <button
                        type="button"
                        onClick={handleLoadFromDrive}
                        disabled={isBusy}
                        className="w-full flex items-center justify-center gap-1.5 bg-green-600 hover:bg-green-500 disabled:opacity-40 text-white text-xs px-3 py-1.5 rounded-lg transition-colors"
                      >
                        {status === 'loading' ? (
                          <Loader2 size={12} className="animate-spin" />
                        ) : (
                          <ChevronDown size={12} />
                        )}
                        Load Columns
                      </button>
                    </div>
                  )}

                  {/* Divider */}
                  <div className="flex items-center gap-2">
                    <div className="flex-1 border-t border-gray-200 dark:border-gray-700" />
                    <span className="text-gray-400 dark:text-gray-500 text-xs">
                      or paste URL
                    </span>
                    <div className="flex-1 border-t border-gray-200 dark:border-gray-700" />
                  </div>

                  {/* Manual URL entry (fallback) */}
                  {googleClientId ? (
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        onClick={handleGoogleSignIn}
                        disabled={googleSigningIn || isBusy}
                        className="flex items-center gap-1.5 bg-gray-200 dark:bg-gray-700 hover:bg-gray-300 dark:hover:bg-gray-600 disabled:opacity-40 text-gray-900 dark:text-white text-xs px-3 py-1.5 rounded-lg transition-colors"
                      >
                        {googleSigningIn ? (
                          <Loader2 size={12} className="animate-spin" />
                        ) : null}
                        Sign in with Google (private sheets)
                      </button>
                      {getGoogleAccessToken() ? (
                        <span className="text-green-600 dark:text-green-400 text-xs">
                          Token active
                        </span>
                      ) : null}
                      {getGoogleAccessToken() ? (
                        <button
                          type="button"
                          onClick={() => setGoogleAccessToken(null)}
                          className="text-gray-500 hover:text-gray-700 dark:hover:text-gray-300 text-xs underline"
                        >
                          Clear
                        </button>
                      ) : null}
                    </div>
                  ) : null}
                  <label className="text-xs text-gray-500 dark:text-gray-400 block">
                    Google Sheets or CSV URL
                  </label>
                  <input
                    value={url}
                    onChange={(e) => setUrl(e.target.value)}
                    placeholder="https://docs.google.com/spreadsheets/d/..."
                    className="w-full bg-gray-100 dark:bg-gray-800 border border-gray-300 dark:border-gray-600 rounded px-3 py-1.5 text-gray-900 dark:text-white text-xs focus:outline-none focus:border-blue-500"
                  />
                  <button
                    type="button"
                    onClick={handleLoadUrl}
                    disabled={!url.trim() || isBusy}
                    className="w-full flex items-center justify-center gap-1.5 bg-gray-200 dark:bg-gray-700 hover:bg-gray-300 dark:hover:bg-gray-600 disabled:opacity-40 text-gray-900 dark:text-white text-xs px-3 py-1.5 rounded-lg transition-colors"
                  >
                    {status === 'loading' ? (
                      <Loader2 size={12} className="animate-spin" />
                    ) : (
                      <ChevronDown size={12} />
                    )}
                    Load Columns
                  </button>

                  {/* Google Drive Picker Portal */}
                  {showDrivePicker &&
                    createPortal(
                      <GoogleDriveFilePicker
                        isOpen={showDrivePicker}
                        onClose={() => setShowDrivePicker(false)}
                        onFileSelect={handleDriveFileSelect}
                        mimeTypeFilter="application/vnd.google-apps.spreadsheet"
                      />,
                      document.body,
                    )}
                </div>
              ) : sourceTab === 'local' ? (
                <div className="space-y-2">
                  <input
                    ref={csvFileInputRef}
                    type="file"
                    accept=".csv,text/csv"
                    className="hidden"
                    onChange={handleLocalCsvFile}
                  />
                  <button
                    type="button"
                    onClick={() => csvFileInputRef.current?.click()}
                    disabled={isBusy}
                    className="w-full flex items-center justify-center gap-1.5 bg-blue-600 hover:bg-blue-500 disabled:opacity-40 text-white text-xs px-3 py-2 rounded-lg transition-colors font-medium"
                  >
                    <Upload size={12} /> Choose CSV file
                  </button>

                  {/* Show loaded CSV info */}
                  {pastedCsv && columns && sourceTab === 'local' && (
                    <div className="bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-700 rounded-lg px-2.5 py-2 flex items-center gap-2">
                      <Check
                        size={12}
                        className="text-blue-600 dark:text-blue-400 flex-shrink-0"
                      />
                      <span className="text-blue-700 dark:text-blue-300 text-xs">
                        {columns.length} columns loaded ·{' '}
                        {pastedCsv.trim().split('\n').length - 1} rows
                      </span>
                    </div>
                  )}

                  {/* Divider */}
                  <div className="flex items-center gap-2">
                    <div className="flex-1 border-t border-gray-200 dark:border-gray-700" />
                    <span className="text-gray-400 dark:text-gray-500 text-xs">
                      or paste CSV
                    </span>
                    <div className="flex-1 border-t border-gray-200 dark:border-gray-700" />
                  </div>

                  <textarea
                    value={pastedCsv}
                    onChange={(e) => {
                      setPastedCsv(e.target.value);
                      setColumns(null);
                    }}
                    rows={4}
                    placeholder={
                      'date,revenue,users\n2024-01,12500,340\n2024-02,13200,360'
                    }
                    className="w-full bg-gray-100 dark:bg-gray-800 border border-gray-300 dark:border-gray-600 rounded px-3 py-1.5 text-gray-900 dark:text-white text-xs font-mono focus:outline-none focus:border-blue-500 resize-none"
                    spellCheck={false}
                  />
                  <button
                    type="button"
                    onClick={handleParseCsv}
                    disabled={!pastedCsv.trim() || isBusy}
                    className="w-full flex items-center justify-center gap-1.5 bg-gray-200 dark:bg-gray-700 hover:bg-gray-300 dark:hover:bg-gray-600 disabled:opacity-40 text-gray-900 dark:text-white text-xs px-3 py-1.5 rounded-lg transition-colors"
                  >
                    <ChevronDown size={12} /> Parse Columns
                  </button>
                  <p className="text-gray-500 dark:text-gray-600 text-xs leading-relaxed">
                    First row must be column headers. Data stays in your browser
                    until you Apply.
                  </p>
                </div>
              ) : (
                <div className="space-y-2">
                  <p className="text-gray-600 dark:text-gray-400 text-xs leading-relaxed">
                    Run a{' '}
                    <strong className="text-gray-900 dark:text-gray-200">
                      Presto SQL
                    </strong>{' '}
                    query via{' '}
                    <strong className="text-blue-600 dark:text-blue-400">
                      Hubble
                    </strong>
                    . No credentials needed — uses your portal session.
                  </p>
                  <div>
                    <label className="text-xs text-gray-500 dark:text-gray-400 block mb-0.5">
                      SQL query
                    </label>
                    <textarea
                      value={hubbleQuery}
                      onChange={(e) => {
                        setHubbleQuery(e.target.value);
                        setColumns(null);
                        setHubblePreview(null);
                      }}
                      rows={5}
                      placeholder={
                        "SELECT revenue, orders\nFROM hive.analytics.daily_metrics\nWHERE dt >= date_add('day', -30, current_date)\nLIMIT 1000"
                      }
                      className="w-full bg-gray-100 dark:bg-gray-800 border border-gray-300 dark:border-gray-600 rounded px-2 py-1.5 text-gray-900 dark:text-white text-xs font-mono focus:outline-none focus:border-blue-500 resize-none"
                      spellCheck={false}
                    />
                  </div>
                  <button
                    type="button"
                    onClick={handleInspectHubble}
                    disabled={!hubbleQuery.trim() || isBusy}
                    className="w-full flex items-center justify-center gap-1.5 bg-blue-600 hover:bg-blue-500 disabled:opacity-40 text-white text-xs px-3 py-2 rounded-lg transition-colors font-medium"
                  >
                    {status === 'loading' ? (
                      <Loader2 size={12} className="animate-spin" />
                    ) : (
                      <Database size={12} />
                    )}
                    {status === 'loading' ? 'Running query…' : 'Run Query'}
                  </button>
                  {hubblePreview && hubblePreview.length > 0 && (
                    <div className="space-y-1">
                      <div className="flex items-center justify-between">
                        <span className="text-xs text-green-600 dark:text-green-400 font-medium">
                          {hubbleRowCount} rows · {columns?.length || 0} columns
                        </span>
                      </div>
                      <div className="border border-gray-200 dark:border-gray-700 rounded-lg overflow-hidden">
                        <div className="overflow-x-auto max-h-[120px] overflow-y-auto">
                          <table className="w-full text-xs">
                            <thead className="bg-gray-100 dark:bg-gray-800 sticky top-0">
                              <tr>
                                {Object.keys(hubblePreview[0]).map((col) => (
                                  <th
                                    key={col}
                                    className="px-2 py-1 text-left text-gray-600 dark:text-gray-400 font-medium whitespace-nowrap border-b border-gray-200 dark:border-gray-700"
                                  >
                                    {col}
                                  </th>
                                ))}
                              </tr>
                            </thead>
                            <tbody>
                              {hubblePreview.slice(0, 5).map((row, i) => (
                                <tr
                                  key={i}
                                  className={
                                    i % 2 === 0
                                      ? 'bg-white dark:bg-gray-900'
                                      : 'bg-gray-50 dark:bg-gray-800/50'
                                  }
                                >
                                  {Object.values(row).map((val, j) => (
                                    <td
                                      key={j}
                                      className="px-2 py-0.5 text-gray-700 dark:text-gray-300 whitespace-nowrap border-b border-gray-100 dark:border-gray-800"
                                    >
                                      {String(val ?? '')}
                                    </td>
                                  ))}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                        {hubblePreview.length > 5 && (
                          <div className="text-center text-xs text-gray-400 py-1 bg-gray-50 dark:bg-gray-800/50 border-t border-gray-200 dark:border-gray-700">
                            +{hubblePreview.length - 5} more rows
                          </div>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Column picker */}
            {columns && columns.length > 0 && (
              <div>
                <label className="text-xs text-gray-500 dark:text-gray-400 block mb-1">
                  Column to use
                </label>
                <select
                  value={selectedColumn}
                  onChange={(e) => setSelectedColumn(e.target.value)}
                  className="w-full bg-gray-100 dark:bg-gray-800 border border-gray-300 dark:border-gray-600 rounded px-3 py-1.5 text-gray-900 dark:text-white text-sm focus:outline-none focus:border-blue-500"
                >
                  {columns.map((col) => (
                    <option key={col} value={col}>
                      {col}
                    </option>
                  ))}
                </select>
              </div>
            )}

            {/* Simulation mode */}
            {(columns || existingConnectorId) && (
              <div>
                <div className="text-xs text-gray-500 dark:text-gray-400 mb-2">
                  In simulation, use this data as:
                </div>
                <div className="flex gap-2">
                  {(['bootstrap', 'fit'] as const).map((m) => (
                    <button
                      key={m}
                      onClick={() => setSimulationMode(m)}
                      className={`flex-1 text-xs py-1.5 rounded-lg border transition-colors ${
                        simulationMode === m
                          ? 'bg-blue-600 border-blue-500 text-white'
                          : 'bg-gray-100 dark:bg-gray-800 border-gray-300 dark:border-gray-600 text-gray-500 dark:text-gray-400 hover:text-gray-900 dark:hover:text-white'
                      }`}
                    >
                      {m === 'bootstrap' ? 'Resample' : 'Fit Distribution'}
                    </button>
                  ))}
                </div>
                <div className="text-gray-600 text-xs mt-1.5">
                  {simulationMode === 'bootstrap'
                    ? 'Randomly resamples from your actual data each iteration.'
                    : 'Fits the best statistical distribution and samples from it.'}
                </div>
              </div>
            )}

            {/* Error */}
            {error && (
              <div className="bg-red-900/30 border border-red-700 rounded-lg px-3 py-2 text-red-300 text-xs">
                {error}
              </div>
            )}

            {/* Apply button */}
            {(columns || existingConnectorId) && (
              <button
                onClick={handleApply}
                disabled={!selectedColumn || isBusy}
                className="w-full flex items-center justify-center gap-2 bg-blue-600 hover:bg-blue-500 disabled:opacity-40 text-white text-xs px-3 py-2 rounded-lg transition-colors font-medium"
              >
                {status === 'applying' ? (
                  <>
                    <Loader2 size={12} className="animate-spin" />{' '}
                    {!graphId ? 'Saving & connecting…' : 'Connecting…'}
                  </>
                ) : (
                  <>
                    <Check size={12} /> Apply & Preview
                  </>
                )}
              </button>
            )}
          </>
        ) /* end editing */
      }

      {/* Preview histogram + stats */}
      {previewData && (
        <div className="bg-gray-50 dark:bg-gray-800 rounded-lg p-3 space-y-2">
          <div className="text-gray-900 dark:text-white text-xs font-medium">
            {selectedColumn || (nodeData?.columnName as string) || 'Data'}
          </div>
          {previewData.histogram && previewData.histogram.length > 0 && (
            <ResponsiveContainer width="100%" height={80}>
              <BarChart
                data={previewData.histogram}
                margin={{ top: 0, right: 0, bottom: 0, left: 0 }}
              >
                <XAxis dataKey="x" hide />
                <YAxis hide />
                <Bar dataKey="y" fill="#8b5cf6" radius={[2, 2, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
          {previewData.stats &&
            (() => {
              const fmt = (v: number | undefined | null): string => {
                if (v == null) return '–';
                const abs = Math.abs(v);
                if (abs >= 1e9) return `${(v / 1e9).toFixed(1)}B`;
                if (abs >= 1e6) return `${(v / 1e6).toFixed(1)}M`;
                if (abs >= 1e4) return `${(v / 1e3).toFixed(1)}K`;
                if (Number.isInteger(v)) return v.toLocaleString();
                return v.toFixed(2);
              };
              const items: { label: string; value: string }[] = [
                {
                  label: 'Count',
                  value: String(previewData.stats.count ?? '–'),
                },
                { label: 'Mean', value: fmt(previewData.stats.mean) },
                { label: 'Std', value: fmt(previewData.stats.std) },
                { label: 'Min', value: fmt(previewData.stats.min) },
                { label: 'Max', value: fmt(previewData.stats.max) },
              ];
              return (
                <div
                  style={{ display: 'flex', width: '100%' }}
                  className="text-xs"
                >
                  {items.map((it) => (
                    <div
                      key={it.label}
                      style={{ flex: '1 1 0%', textAlign: 'center' }}
                    >
                      <div className="text-gray-400 dark:text-gray-500">
                        {it.label}
                      </div>
                      <div className="text-gray-900 dark:text-white font-medium">
                        {it.value}
                      </div>
                    </div>
                  ))}
                </div>
              );
            })()}
        </div>
      )}

      {/* Distribution fits (fit mode) */}
      {fits && fits.length > 0 && (
        <div className="bg-gray-50 dark:bg-gray-800 rounded-lg p-3 space-y-3">
          <div className="text-xs text-gray-500 dark:text-gray-400">
            Best fitting distributions
          </div>
          <div className="space-y-1">
            {fits.slice(0, 3).map((f, i) => {
              const isSelected = selectedFitIdx === i;
              return (
                <button
                  key={f.name}
                  type="button"
                  onClick={() => {
                    setSelectedFitIdx(i);
                    setShowAllDists(false);
                    updateNodeData(nodeId, {
                      fitDistribution: {
                        name: f.name,
                        ...f.params,
                      } as DistributionConfig,
                    });
                  }}
                  className={`w-full flex items-center justify-between px-2 py-1.5 rounded text-xs transition-colors text-left ${
                    isSelected
                      ? 'bg-purple-900/40 border border-purple-700'
                      : 'bg-gray-100 dark:bg-gray-750 border border-transparent hover:border-purple-600/50'
                  }`}
                >
                  <div>
                    <span
                      className={
                        isSelected
                          ? 'text-purple-300 font-medium'
                          : 'text-gray-300'
                      }
                    >
                      {f.name}
                    </span>
                    {i === 0 && (
                      <span className="text-purple-500/70 ml-1 text-xs">
                        best fit
                      </span>
                    )}
                    {isSelected && (
                      <span className="text-purple-400 ml-1 text-xs">✓</span>
                    )}
                  </div>
                  <div className="text-gray-500 text-right">
                    <div>AIC {f.aic != null ? f.aic.toFixed(0) : '–'}</div>
                    <div>
                      p={f.ks_pvalue != null ? f.ks_pvalue.toFixed(3) : '–'}
                    </div>
                  </div>
                </button>
              );
            })}
          </div>

          {/* Choose a different distribution from the full catalog */}
          <div>
            <button
              type="button"
              onClick={() => setShowAllDists((v) => !v)}
              className="flex items-center gap-1 text-xs text-gray-400 hover:text-purple-400 transition-colors"
            >
              <ChevronDown
                size={12}
                className={`transition-transform ${showAllDists ? 'rotate-180' : ''}`}
              />
              {showAllDists
                ? 'Hide alternatives'
                : 'Choose another distribution'}
            </button>
            {showAllDists && (
              <div className="mt-2">
                <select
                  value={
                    selectedFitIdx < fits.length
                      ? ''
                      : ((
                          nodeData?.fitDistribution as
                            | DistributionConfig
                            | undefined
                        )?.name ?? '')
                  }
                  onChange={(e) => {
                    const name = e.target.value;
                    if (!name) return;
                    const def = allDistributions.find(
                      (d: Record<string, unknown>) => d.name === name,
                    );
                    if (!def) return;
                    const params: Record<string, number> = {};
                    (def.params as { name: string; default: number }[]).forEach(
                      (p) => {
                        params[p.name] = p.default;
                      },
                    );
                    setSelectedFitIdx(fits.length);
                    updateNodeData(nodeId, {
                      fitDistribution: {
                        name,
                        ...params,
                      } as DistributionConfig,
                    });
                  }}
                  className="w-full bg-gray-100 dark:bg-gray-800 border border-gray-300 dark:border-gray-600 rounded px-2 py-1.5 text-gray-900 dark:text-white text-xs focus:outline-none focus:border-purple-500"
                >
                  <option value="">Select distribution…</option>
                  {DIST_FAMILIES.map((family) => {
                    const group = allDistributions.filter(
                      (d: Record<string, unknown>) => d.family === family,
                    );
                    if (group.length === 0) return null;
                    return (
                      <optgroup key={family} label={family}>
                        {group.map((d: Record<string, unknown>) => (
                          <option
                            key={d.name as string}
                            value={d.name as string}
                          >
                            {(d.label as string) || (d.name as string)}
                          </option>
                        ))}
                      </optgroup>
                    );
                  })}
                </select>
              </div>
            )}
          </div>

          {/* Editable parameters for the selected distribution */}
          {(() => {
            const fitDist = nodeData?.fitDistribution as
              | DistributionConfig
              | undefined;
            if (!fitDist?.name) return null;
            const distDef = allDistributions.find(
              (d: Record<string, unknown>) => d.name === fitDist.name,
            );
            if (!distDef) return null;
            const paramDefs = distDef.params as {
              name: string;
              label: string;
              description?: string;
              min?: number;
              max?: number;
              default: number;
              hint?: string;
            }[];
            if (!paramDefs || paramDefs.length === 0) return null;
            const distLabel =
              (distDef as { label?: string }).label ?? fitDist.name;
            return (
              <div className="border-t border-gray-200 dark:border-gray-700 pt-3 space-y-2">
                <div className="text-xs text-gray-500 dark:text-gray-400">
                  Parameters —{' '}
                  <span className="text-purple-400 font-medium">
                    {distLabel}
                  </span>
                </div>
                {paramDefs.map((p) => (
                  <div key={p.name}>
                    <label className="text-xs text-gray-500 dark:text-gray-400 block mb-0.5">
                      {p.label}
                    </label>
                    <CommaNumberInput
                      value={(fitDist[p.name] as number) ?? p.default}
                      min={p.min ?? undefined}
                      max={p.max ?? undefined}
                      onChange={(v) => {
                        updateNodeData(nodeId, {
                          fitDistribution: {
                            ...fitDist,
                            [p.name]: v,
                          } as DistributionConfig,
                        });
                      }}
                    />
                    {p.hint && (
                      <p className="text-[11px] text-gray-400 dark:text-gray-500 mt-0.5 leading-snug">
                        {p.hint}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            );
          })()}
        </div>
      )}
    </div>
  );
}

// ── Output KPI config ─────────────────────────────────────────────────────────

function OutputConfig({ nodeId, target }: { nodeId: string; target?: number }) {
  const { updateNodeData } = useGraphStore();
  return (
    <div>
      <label className="text-xs text-gray-500 dark:text-gray-400 block mb-1">
        Target value
      </label>
      <input
        type="number"
        value={target ?? ''}
        onChange={(e) => {
          const val =
            e.target.value === '' ? undefined : Number(e.target.value);
          updateNodeData(nodeId, { target: val });
        }}
        className="w-full bg-gray-100 dark:bg-gray-800 border border-gray-300 dark:border-gray-600 rounded px-3 py-1.5 text-gray-900 dark:text-white text-sm focus:outline-none focus:border-blue-500"
        placeholder="e.g. 100"
      />
      <p className="text-xs text-gray-400 dark:text-gray-500 mt-1">
        Sets a reference line on the results histogram.
      </p>
    </div>
  );
}

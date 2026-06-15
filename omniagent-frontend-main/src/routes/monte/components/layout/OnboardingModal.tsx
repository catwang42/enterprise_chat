import { useState } from 'react';
import { createPortal } from 'react-dom';
import {
  X,
  ArrowRight,
  Shuffle,
  FunctionSquare,
  Target,
  Database,
} from 'lucide-react';
import { useGraphStore } from '../../store/graphStore';
import { TEMPLATES } from './templates';
import { confirmDiscardUnsavedChanges } from '../../utils/dirtyGuard';
import { useMonteLogoSrc } from '../../utils/monteLogo';

interface Props {
  onClose: () => void;
}

const NODE_TYPES = [
  {
    icon: <Shuffle size={18} />,
    color: 'bg-blue-600',
    border: 'border-blue-500',
    name: 'Input Variable',
    tag: '~ Distribution',
    desc: 'An uncertain input. Pick a probability distribution and set parameters.',
    example: 'Daily Traffic ~ Normal(50,000 ± 5,000)',
  },
  {
    icon: <FunctionSquare size={18} />,
    color: 'bg-green-600',
    border: 'border-green-500',
    name: 'Formula Node',
    tag: 'ƒ Formula',
    desc: 'Calculates a value from upstream nodes. Use node labels as variables.',
    example: 'Revenue = Traffic × CVR × Avg_Order_Value',
  },
  {
    icon: <Target size={18} />,
    color: 'bg-orange-500',
    border: 'border-orange-400',
    name: 'Output KPI',
    tag: '★ Output',
    desc: 'The metric you care about. Connects to a formula node. Shows P10/P50/P90 after simulation.',
    example: 'Monthly Revenue KPI',
  },
  {
    icon: <Database size={18} />,
    color: 'bg-purple-600',
    border: 'border-purple-500',
    name: 'Data Source',
    tag: '⛁ Data',
    desc: 'Pulls real observed values from Google Sheets, Presto, or manual entry. Bootstraps samples from actual data.',
    example: 'Historical daily sessions from Presto',
  },
];

const STEPS = [
  {
    n: '1',
    title: 'Map your variables',
    desc: 'Add an Input Variable for each uncertain quantity. Think: what do I not know exactly?',
    tip: 'e.g. conversion rate, traffic, cost, lift estimate',
  },
  {
    n: '2',
    title: 'Define the math',
    desc: 'Add Formula nodes to express how inputs combine. Draw edges from inputs → formula → output.',
    tip: 'e.g. Revenue = Traffic × CVR × AOV',
  },
  {
    n: '3',
    title: 'Run & interpret',
    desc: 'Hit Run Simulation. The engine samples 10,000 scenarios and shows you the probability distribution of your output.',
    tip: 'e.g. "There\'s a 73% chance revenue exceeds $100k"',
  },
];

export function OnboardingModal({ onClose }: Props) {
  const [tab, setTab] = useState<'guide' | 'templates'>('guide');
  const { loadTemplate } = useGraphStore();
  const monteLogoSrc = useMonteLogoSrc();

  const applyTemplate = (templateId: string) => {
    if (!confirmDiscardUnsavedChanges()) return;
    loadTemplate(templateId);
    onClose();
  };

  return createPortal(
    <div
      className="fixed inset-0 flex items-center justify-center"
      style={{ zIndex: 9999, backgroundColor: 'rgba(0, 0, 0, 0.60)' }}
      onClick={onClose}
    >
      <div
        className="bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-xl flex flex-col shadow-2xl relative"
        style={{ width: 720, maxHeight: '85vh' }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200 dark:border-gray-700 flex-shrink-0">
          <div className="flex items-center gap-3">
            <img
              src={monteLogoSrc}
              alt="Monte"
              className="h-14 w-auto max-h-16 object-contain rounded-lg"
            />
            <p className="text-gray-500 dark:text-gray-400 text-sm">
              Monte Carlo simulation for business decisions
            </p>
          </div>
          <button
            onClick={onClose}
            className="text-gray-400 hover:text-gray-900 dark:hover:text-white p-2 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-800 transition-colors"
            title="Back to canvas"
          >
            <X size={20} />
          </button>
        </div>

        {/* Tabs */}
        <div className="flex border-b border-gray-200 dark:border-gray-700 px-6 flex-shrink-0">
          {(['guide', 'templates'] as const).map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`py-3 px-4 text-sm font-medium border-b-2 -mb-px transition-colors ${
                tab === t
                  ? 'border-blue-500 text-gray-900 dark:text-white'
                  : 'border-transparent text-gray-400 hover:text-gray-700 dark:hover:text-gray-200'
              }`}
            >
              {t === 'guide' ? 'How it works' : 'Example templates'}
            </button>
          ))}
        </div>

        <div className="flex-1 overflow-y-auto p-6">
          {tab === 'guide' && (
            <div className="space-y-7">
              <div>
                <h3 className="text-gray-500 dark:text-gray-300 text-xs uppercase tracking-wider mb-4">
                  The workflow
                </h3>
                <div className="flex gap-3">
                  {STEPS.map((s, i) => (
                    <div
                      key={i}
                      className="flex-1 bg-gray-50 dark:bg-gray-800 rounded-lg p-4"
                    >
                      <div className="w-7 h-7 rounded-full bg-blue-600 text-white text-sm font-bold flex items-center justify-center mb-3">
                        {s.n}
                      </div>
                      <div className="text-gray-900 dark:text-white font-medium text-sm mb-1">
                        {s.title}
                      </div>
                      <div className="text-gray-500 dark:text-gray-400 text-xs leading-relaxed mb-2">
                        {s.desc}
                      </div>
                      <div className="text-blue-600 dark:text-blue-300 text-xs italic">
                        {s.tip}
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <h3 className="text-gray-500 dark:text-gray-300 text-xs uppercase tracking-wider mb-4">
                  Node types
                </h3>
                <div className="space-y-3">
                  {NODE_TYPES.map((n) => (
                    <div
                      key={n.name}
                      className={`flex gap-4 bg-gray-50 dark:bg-gray-800 border ${n.border} rounded-lg p-4`}
                    >
                      <div
                        className={`${n.color} w-9 h-9 rounded-lg flex items-center justify-center text-white flex-shrink-0`}
                      >
                        {n.icon}
                      </div>
                      <div className="flex-1">
                        <div className="flex items-center gap-2 mb-1">
                          <span className="text-gray-900 dark:text-white font-medium text-sm">
                            {n.name}
                          </span>
                          <code className="text-xs bg-gray-200 dark:bg-gray-700 text-gray-600 dark:text-gray-300 px-1.5 py-0.5 rounded">
                            {n.tag}
                          </code>
                        </div>
                        <p className="text-gray-500 dark:text-gray-400 text-xs leading-relaxed">
                          {n.desc}
                        </p>
                        <p className="text-gray-400 dark:text-gray-500 text-xs mt-1 italic">
                          e.g. {n.example}
                        </p>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <h3 className="text-gray-500 dark:text-gray-300 text-xs uppercase tracking-wider mb-4">
                  Worked example — "Will this feature lift revenue?"
                </h3>
                <div className="bg-gray-50 dark:bg-gray-800 rounded-lg p-4 text-xs font-mono text-gray-700 dark:text-gray-300 leading-7">
                  <span className="text-blue-600 dark:text-blue-400">
                    Daily Traffic
                  </span>{' '}
                  ~ Normal(50,000; 5,000)
                  <br />
                  <span className="text-blue-600 dark:text-blue-400">
                    Baseline CVR
                  </span>{' '}
                  ~ Beta(α=2, β=38){' '}
                  <span className="text-gray-400 dark:text-gray-500">
                    ← ~5% conversion
                  </span>
                  <br />
                  <span className="text-blue-600 dark:text-blue-400">
                    Feature Lift
                  </span>{' '}
                  ~ Triangular(5%, 12%, 20%)
                  <br />
                  <span className="text-blue-600 dark:text-blue-400">
                    Avg Order Value
                  </span>{' '}
                  ~ Normal(45; 8)
                  <br />
                  <br />
                  <span className="text-green-600 dark:text-green-400">
                    Effective CVR
                  </span>{' '}
                  = Baseline_CVR × (1 + Feature_Lift)
                  <br />
                  <span className="text-green-600 dark:text-green-400">
                    Daily Revenue
                  </span>{' '}
                  = Daily_Traffic × Effective_CVR × Avg_Order_Value
                  <br />
                  <br />
                  <span className="text-orange-500 dark:text-orange-400">
                    Revenue KPI
                  </span>{' '}
                  → output of Daily Revenue
                  <br />
                  <br />
                  <span className="text-gray-400 dark:text-gray-500">
                    → Run 10,000 simulations → get P10/P50/P90 of revenue
                  </span>
                </div>
                <button
                  onClick={() => applyTemplate('revenue_impact')}
                  className="mt-3 flex items-center gap-2 text-blue-600 dark:text-blue-400 hover:text-blue-500 dark:hover:text-blue-300 text-sm"
                >
                  Load this example <ArrowRight size={14} />
                </button>
              </div>
            </div>
          )}

          {tab === 'templates' && (
            <div className="space-y-4">
              <p className="text-gray-500 dark:text-gray-400 text-sm">
                Click any template to load it on the canvas and start
                experimenting.
              </p>
              {TEMPLATES.map((t) => (
                <div
                  key={t.id}
                  className="bg-gray-50 dark:bg-gray-800 border border-gray-200 dark:border-gray-700 hover:border-gray-400 dark:hover:border-gray-500 rounded-lg p-5 cursor-pointer transition-colors"
                  onClick={() => applyTemplate(t.id)}
                >
                  <div className="flex items-start justify-between">
                    <div>
                      <div className="flex items-center gap-2 mb-1">
                        <span className="text-xl">{t.emoji}</span>
                        <span className="text-gray-900 dark:text-white font-medium">
                          {t.name}
                        </span>
                      </div>
                      <p className="text-gray-500 dark:text-gray-400 text-sm leading-relaxed">
                        {t.description}
                      </p>
                    </div>
                    <ArrowRight
                      size={16}
                      className="text-gray-400 dark:text-gray-500 flex-shrink-0 mt-1"
                    />
                  </div>
                  <div className="flex gap-2 mt-3">
                    {t.tags.map((tag) => (
                      <span
                        key={tag}
                        className="bg-gray-200 dark:bg-gray-700 text-gray-600 dark:text-gray-300 text-xs px-2 py-0.5 rounded"
                      >
                        {tag}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-4 border-t border-gray-200 dark:border-gray-700 flex justify-between items-center flex-shrink-0">
          <span className="text-gray-400 dark:text-gray-500 text-xs">
            Tip: Use the AI Chat tab to describe your problem in plain English
          </span>
          <button
            onClick={onClose}
            className="bg-blue-600 hover:bg-blue-500 text-white text-sm px-5 py-2 rounded-lg"
          >
            Start building
          </button>
        </div>
      </div>
    </div>,
    document.body,
  );
}

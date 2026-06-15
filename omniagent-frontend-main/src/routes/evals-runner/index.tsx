/**
 * Evals Runner Page - Custom UI for running brick evaluations.
 *
 * Provides a form-based interface for:
 * - Selecting a brick to evaluate
 * - Viewing and overriding the brick's config (model, temperature, system prompt, etc.)
 * - Selecting a test dataset
 * - Running evaluations with progress tracking
 * - Viewing results in a rich scorecard format
 */

import { useState, useEffect } from 'react';
import {
  PlayIcon,
  StopIcon,
  CheckCircleIcon,
  ExclamationCircleIcon,
  XCircleIcon,
  LightBulbIcon,
  DocumentMagnifyingGlassIcon,
  ChevronDownIcon,
  ChevronUpIcon,
  PencilIcon,
  ArrowPathIcon,
} from '@heroicons/react/24/outline';
import { useBrickExecution } from '@hooks/useBrickExecution';
import { useDynamicOptions } from '@hooks/useDynamicOptions';
import { useBrickConfig } from '@hooks/useBrickConfig';
import { ConfigOverrides } from '@src/types/brickUI';

export const EVALS_RUNNER_PATH = '/evals-runner';

// Type for the structured scorecard data
interface ScorecardData {
  summary: {
    run_id: string;
    dataset_id: string;
    total_cases: number;
    passed: number;
    failed: number;
    unevaluated: number;
    pass_rate: number;
  };
  trace_health?: {
    total: number;
    with_evaluations: number;
    with_prediction: number;
    with_reference: number;
  };
  key_findings: string[];
  common_issues: Array<{ reason: string; count: number }>;
  recommendations: string[];
  failed_cases: Array<{
    case_id: string;
    user_input: string;
    expected: string;
    got: string;
    justification: string;
  }>;
  passed_cases: Array<{
    case_id: string;
    user_input: string;
    expected: string;
    got: string;
  }>;
  insights: {
    what_went_well: string[];
    needs_improvement: string[];
  };
  failed_trace_ids?: string[];
  readiness_note?: string;
}

interface EvalsResult {
  run_id: string;
  total_cases: number;
  passed: number;
  failed: number;
  pass_rate: number;
  target_brick: string;
  scorecard?: ScorecardData;
}

// Config Panel

interface ConfigPanelProps {
  brickName: string;
  overrides: ConfigOverrides;
  onChange: (overrides: ConfigOverrides) => void;
}

function ConfigPanel({ brickName, overrides, onChange }: ConfigPanelProps) {
  const { config, isLoading, error, refetch } = useBrickConfig(brickName);
  const [showPrompt, setShowPrompt] = useState(false);
  const [isEditing, setIsEditing] = useState(false);

  // Reset overrides when brick changes
  useEffect(() => {
    onChange({});
    setIsEditing(false);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [brickName]);

  if (isLoading) {
    return (
      <div className="mt-4 p-3 bg-gray-50 dark:bg-gray-700 rounded-lg animate-pulse">
        <div className="h-4 bg-gray-200 dark:bg-gray-600 rounded w-1/2 mb-2" />
        <div className="h-3 bg-gray-200 dark:bg-gray-600 rounded w-3/4" />
      </div>
    );
  }

  if (error || !config) {
    return (
      <div className="mt-4 p-3 bg-red-50 dark:bg-red-900/20 rounded-lg text-sm text-red-600 dark:text-red-400">
        Could not load brick config.{' '}
        <button onClick={refetch} className="underline">Retry</button>
      </div>
    );
  }

  // Effective values: override takes precedence over brick defaults
  const effectiveProvider = overrides.llm_provider ?? config.model.llm_provider;
  const effectiveModel = overrides.model ?? config.model.model;
  const effectiveTemp = overrides.temperature ?? config.temperature.temperature;
  const effectiveThinking = overrides.enable_extended_thinking ?? config.extended_thinking.enabled;
  const effectiveBudget = overrides.thinking_budget_tokens ?? config.extended_thinking.budget_tokens;

  const hasOverrides = Object.keys(overrides).length > 0;

  return (
    <div className="mt-4 border border-gray-200 dark:border-gray-600 rounded-lg overflow-hidden">
      {/* Header: sticky so Done is always reachable when content is tall */}
      <div className="sticky top-0 z-10 flex items-center justify-between px-3 py-2 bg-gray-50 dark:bg-gray-700 border-b border-gray-200 dark:border-gray-600">
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold text-gray-600 dark:text-gray-300 uppercase tracking-wide">
            Brick Config
          </span>
          {hasOverrides && (
            <span className="text-xs px-1.5 py-0.5 bg-blue-100 dark:bg-blue-900/40 text-blue-700 dark:text-blue-300 rounded font-medium">
              Overridden
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          {hasOverrides && (
            <button
              type="button"
              onClick={() => onChange({})}
              title="Reset to brick defaults"
              className="text-xs text-gray-500 hover:text-gray-700 dark:hover:text-gray-300 flex items-center gap-1"
            >
              <ArrowPathIcon className="w-3 h-3" />
              Reset
            </button>
          )}
          <button
            type="button"
            onClick={() => { setIsEditing((e) => !e); setShowPrompt(false); }}
            className="text-xs text-blue-600 dark:text-blue-400 flex items-center gap-1 hover:underline"
          >
            <PencilIcon className="w-3 h-3" />
            {isEditing ? 'Done' : 'Edit'}
          </button>
        </div>
      </div>

      <div className="p-3 space-y-3 bg-white dark:bg-gray-800 text-sm max-h-80 overflow-y-auto">
        {/* Provider + Model */}
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="block text-xs text-gray-500 dark:text-gray-400 mb-1">Provider</label>
            {isEditing ? (
              <select
                value={effectiveProvider}
                onChange={(e) => {
                  const newProvider = e.target.value;
                  const firstModel = config.model.models_by_provider?.[newProvider]?.[0];
                  onChange({ ...overrides, llm_provider: newProvider, model: firstModel });
                }}
                className="w-full px-2 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-700 text-gray-900 dark:text-white"
              >
                {(config.model.available_providers.length > 0
                  ? config.model.available_providers
                  : [config.model.llm_provider]
                ).map((p) => (
                  <option key={p} value={p}>{p}</option>
                ))}
              </select>
            ) : (
              <div className="flex items-center gap-1">
                <span className="font-medium text-gray-900 dark:text-white">{effectiveProvider}</span>
                {config.model.is_locked && (
                  <span className="text-xs text-amber-600 dark:text-amber-400">(locked)</span>
                )}
              </div>
            )}
          </div>
          <div>
            <label className="block text-xs text-gray-500 dark:text-gray-400 mb-1">Model</label>
            {isEditing ? (() => {
              const providerModels = config.model.models_by_provider?.[effectiveProvider] ?? [];
              return providerModels.length > 0 ? (
                <select
                  value={effectiveModel}
                  onChange={(e) => onChange({ ...overrides, model: e.target.value })}
                  className="w-full px-2 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-700 text-gray-900 dark:text-white"
                >
                  {providerModels.map((m) => (
                    <option key={m} value={m}>{m}</option>
                  ))}
                </select>
              ) : (
                <input
                  type="text"
                  value={effectiveModel}
                  onChange={(e) => onChange({ ...overrides, model: e.target.value })}
                  placeholder={config.model.model}
                  className="w-full px-2 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-700 text-gray-900 dark:text-white"
                />
              );
            })() : (
              <span className="font-medium text-gray-900 dark:text-white font-mono text-xs">{effectiveModel}</span>
            )}
          </div>
        </div>

        {/* Temperature */}
        <div>
          <label className="block text-xs text-gray-500 dark:text-gray-400 mb-1">
            Temperature
            {isEditing && !config.temperature.is_locked && (
              <span className="ml-1 text-gray-400">
                ({config.temperature.min}-{config.temperature.max})
              </span>
            )}
          </label>
          {isEditing ? (
            <div className="flex items-center gap-2">
              <input
                type="range"
                min={config.temperature.min}
                max={config.temperature.max}
                step={0.05}
                value={effectiveTemp}
                onChange={(e) => onChange({ ...overrides, temperature: parseFloat(e.target.value) })}
                className="flex-1"
              />
              <span className="w-10 text-right font-mono text-xs font-medium text-gray-900 dark:text-white">
                {effectiveTemp.toFixed(2)}
              </span>
            </div>
          ) : (
            <div className="flex items-center gap-1">
              <span className="font-medium text-gray-900 dark:text-white">{effectiveTemp.toFixed(2)}</span>
              {config.temperature.is_locked && (
                <span className="text-xs text-amber-600 dark:text-amber-400">(locked)</span>
              )}
            </div>
          )}
        </div>

        {/* Extended Thinking */}
        <div>
          <label className="block text-xs text-gray-500 dark:text-gray-400 mb-1">Extended Thinking</label>
          {isEditing ? (
            <div className="space-y-2">
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={effectiveThinking}
                  onChange={(e) => onChange({ ...overrides, enable_extended_thinking: e.target.checked })}
                  className="rounded"
                />
                <span className="text-gray-900 dark:text-white">Enabled</span>
              </label>
              {effectiveThinking && (
                <div>
                  <label className="block text-xs text-gray-500 dark:text-gray-400 mb-1">
                    Budget tokens ({config.extended_thinking.min_budget_tokens.toLocaleString()}-{config.extended_thinking.max_budget_tokens.toLocaleString()})
                  </label>
                  <input
                    type="number"
                    min={config.extended_thinking.min_budget_tokens}
                    max={config.extended_thinking.max_budget_tokens}
                    step={1000}
                    value={effectiveBudget}
                    onChange={(e) => onChange({ ...overrides, thinking_budget_tokens: parseInt(e.target.value, 10) })}
                    className="w-full px-2 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-700 text-gray-900 dark:text-white"
                  />
                </div>
              )}
            </div>
          ) : (
            <div className="flex items-center gap-2">
              <span className={`font-medium ${effectiveThinking ? 'text-green-600 dark:text-green-400' : 'text-gray-500 dark:text-gray-400'}`}>
                {effectiveThinking ? `Enabled (${effectiveBudget.toLocaleString()} tokens)` : 'Disabled'}
              </span>
              {config.extended_thinking.is_locked && (
                <span className="text-xs text-amber-600 dark:text-amber-400">(locked)</span>
              )}
            </div>
          )}
        </div>

        {/* System Prompt (editable in edit mode, collapsible when read-only) */}
        <div>
          {isEditing ? (
            <>
              <label className="block text-xs text-gray-500 dark:text-gray-400 mb-1">System Prompt</label>
              <textarea
                value={overrides.system_prompt ?? config.system_prompt}
                onChange={(e) => onChange({ ...overrides, system_prompt: e.target.value })}
                rows={6}
                className="w-full px-2 py-1.5 text-xs border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-700 text-gray-900 dark:text-white font-mono resize-y"
              />
            </>
          ) : (
            <>
              <button
                type="button"
                onClick={() => setShowPrompt((s) => !s)}
                className="flex items-center gap-1 text-xs text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-200"
              >
                {showPrompt ? <ChevronUpIcon className="w-3 h-3" /> : <ChevronDownIcon className="w-3 h-3" />}
                System Prompt{overrides.system_prompt !== undefined ? ' (overridden)' : ''}
              </button>
              {showPrompt && (
                <pre className="mt-2 p-2 bg-gray-50 dark:bg-gray-700 rounded text-xs text-gray-700 dark:text-gray-300 max-h-32 overflow-y-auto whitespace-pre-wrap font-mono">
                  {(overrides.system_prompt ?? config.system_prompt) || '(no system prompt configured)'}
                </pre>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}

// Main Page

export default function EvalsRunnerPage() {
  // Form state
  const [targetBrick, setTargetBrick] = useState('');
  const [datasetName, setDatasetName] = useState('');
  const [runName, setRunName] = useState('');
  const [configOverrides, setConfigOverrides] = useState<ConfigOverrides>({});

  // Fetch dropdown options
  const { options: brickOptions, isLoading: bricksLoading } = useDynamicOptions(
    'evals_agent',
    'target_brick',
  );

  const { options: datasetOptions, isLoading: datasetsLoading } =
    useDynamicOptions('evals_agent', 'dataset_name');

  // Execution state
  const { execute, abort, isExecuting, progress, result, error } =
    useBrickExecution();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    if (!targetBrick || !datasetName) {
      return;
    }

    const parameters: Record<string, unknown> = {
      target_brick: targetBrick,
      dataset_name: datasetName,
      run_name: runName || undefined,
    };

    // Only include overrides if any are set
    if (Object.keys(configOverrides).length > 0) {
      parameters.config_overrides = configOverrides;
    }

    await execute({
      brick_name: 'evals_agent',
      parameters,
    });
  };

  const evalResult = result?.result as EvalsResult | undefined;
  const scorecard = evalResult?.scorecard;

  return (
    <div className="flex h-full bg-gray-50 dark:bg-gray-900">
      {/* Form Panel */}
      <div className="w-1/3 border-r border-gray-200 dark:border-gray-700 p-6 overflow-y-auto bg-white dark:bg-gray-800">
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white mb-2">
          Evals Runner
        </h1>
        <p className="text-gray-600 dark:text-gray-400 mb-6">
          Run brick evaluations against golden test datasets
        </p>

        <form onSubmit={handleSubmit} className="space-y-6">
          {/* Brick Selection */}
          <div>
            <label
              htmlFor="targetBrick"
              className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2"
            >
              Brick to Evaluate
            </label>
            <select
              id="targetBrick"
              value={targetBrick}
              onChange={(e) => setTargetBrick(e.target.value)}
              disabled={isExecuting || bricksLoading}
              className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-md
                         bg-white dark:bg-gray-700 text-gray-900 dark:text-white
                         focus:ring-2 focus:ring-blue-500 focus:border-blue-500
                         disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <option value="">
                {bricksLoading ? 'Loading bricks...' : 'Select a brick...'}
              </option>
              {brickOptions.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>

            {/* Config panel shown once a brick is selected */}
            {targetBrick && (
              <ConfigPanel
                brickName={targetBrick}
                overrides={configOverrides}
                onChange={setConfigOverrides}
              />
            )}
          </div>

          {/* Dataset Selection */}
          <div>
            <label
              htmlFor="datasetName"
              className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2"
            >
              Test Dataset
            </label>
            <select
              id="datasetName"
              value={datasetName}
              onChange={(e) => setDatasetName(e.target.value)}
              disabled={isExecuting || datasetsLoading}
              className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-md
                         bg-white dark:bg-gray-700 text-gray-900 dark:text-white
                         focus:ring-2 focus:ring-blue-500 focus:border-blue-500
                         disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <option value="">
                {datasetsLoading
                  ? 'Loading datasets...'
                  : 'Select a dataset...'}
              </option>
              {datasetOptions.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          {/* Run Name (optional) */}
          <div>
            <label
              htmlFor="runName"
              className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2"
            >
              Run Name{' '}
              <span className="text-gray-400 font-normal">(optional)</span>
            </label>
            <input
              type="text"
              id="runName"
              value={runName}
              onChange={(e) => setRunName(e.target.value)}
              disabled={isExecuting}
              placeholder="e.g., eval-jarvis-2026-03-24"
              className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-md
                         bg-white dark:bg-gray-700 text-gray-900 dark:text-white
                         placeholder-gray-400 dark:placeholder-gray-500
                         focus:ring-2 focus:ring-blue-500 focus:border-blue-500
                         disabled:opacity-50 disabled:cursor-not-allowed"
            />
          </div>

          {/* Submit / Cancel Buttons */}
          <div className="flex gap-3 pt-4">
            <button
              type="submit"
              disabled={isExecuting || !targetBrick || !datasetName}
              className="flex-1 flex items-center justify-center gap-2 px-4 py-2
                         bg-blue-600 hover:bg-blue-700 text-white font-medium rounded-md
                         focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2
                         disabled:opacity-50 disabled:cursor-not-allowed
                         transition-colors"
            >
              <PlayIcon className="w-5 h-5" />
              {isExecuting ? 'Running...' : 'Run Evaluation'}
            </button>

            {isExecuting && (
              <button
                type="button"
                onClick={abort}
                className="flex items-center justify-center gap-2 px-4 py-2
                           bg-red-600 hover:bg-red-700 text-white font-medium rounded-md
                           focus:outline-none focus:ring-2 focus:ring-red-500 focus:ring-offset-2
                           transition-colors"
              >
                <StopIcon className="w-5 h-5" />
                Cancel
              </button>
            )}
          </div>
        </form>
      </div>

      {/* Output Panel */}
      <div className="flex-1 p-6 overflow-y-auto">
        {/* Progress Section */}
        {isExecuting && progress && (
          <div className="mb-6 bg-white dark:bg-gray-800 rounded-lg shadow p-4">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-lg font-semibold text-gray-900 dark:text-white flex items-center gap-2">
                <span className="relative flex h-3 w-3">
                  <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-blue-400 opacity-75"></span>
                  <span className="relative inline-flex rounded-full h-3 w-3 bg-blue-500"></span>
                </span>
                Running Evaluation
              </h2>
              <span className="text-sm font-medium text-blue-600 dark:text-blue-400">
                {progress.percentage}%
              </span>
            </div>

            {/* Case Progress */}
            {progress.total_cases !== undefined && progress.total_cases > 0 && (
              <div className="mb-4 p-3 bg-blue-50 dark:bg-blue-900/20 rounded-lg">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-sm font-medium text-blue-800 dark:text-blue-200">
                    Test Cases
                  </span>
                  <span className="text-sm font-bold text-blue-800 dark:text-blue-200">
                    {progress.completed_cases ?? 0} / {progress.total_cases} completed
                  </span>
                </div>
                <div className="w-full bg-blue-200 dark:bg-blue-800 rounded-full h-3">
                  <div
                    className="bg-blue-600 h-3 rounded-full transition-all duration-300 relative overflow-hidden"
                    style={{
                      width: `${((progress.completed_cases ?? 0) / progress.total_cases) * 100}%`,
                    }}
                  >
                    <div className="absolute inset-0 bg-gradient-to-r from-transparent via-blue-400/30 to-transparent animate-pulse"></div>
                  </div>
                </div>
                {progress.step === 'Running evaluations' && (
                  <p className="mt-2 text-xs text-blue-600 dark:text-blue-400 flex items-center gap-1">
                    <svg
                      className="animate-spin h-3 w-3"
                      viewBox="0 0 24 24"
                      fill="none"
                    >
                      <circle
                        className="opacity-25"
                        cx="12"
                        cy="12"
                        r="10"
                        stroke="currentColor"
                        strokeWidth="4"
                      />
                      <path
                        className="opacity-75"
                        fill="currentColor"
                        d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
                      />
                    </svg>
                    {progress.running_cases !== undefined &&
                    progress.running_cases > (progress.completed_cases ?? 0)
                      ? `Running case ${progress.running_cases} of ${progress.total_cases}...`
                      : 'Processing test cases...'}
                  </p>
                )}
              </div>
            )}

            {/* Overall Progress */}
            <div className="mb-2">
              <div className="flex justify-between text-sm text-gray-600 dark:text-gray-400 mb-1">
                <span className="font-medium">{progress.step}</span>
              </div>
              <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-2">
                <div
                  className="bg-green-500 h-2 rounded-full transition-all duration-300"
                  style={{ width: `${progress.percentage}%` }}
                />
              </div>
            </div>
            {progress.details && (
              <p className="text-sm text-gray-500 dark:text-gray-400">
                {progress.details}
              </p>
            )}
          </div>
        )}

        {/* Error Section */}
        {error && (
          <div className="mb-6 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg p-4">
            <div className="flex items-center gap-2">
              <ExclamationCircleIcon className="w-5 h-5 text-red-500" />
              <h2 className="text-lg font-semibold text-red-800 dark:text-red-200">
                Error
              </h2>
            </div>
            <p className="mt-2 text-red-700 dark:text-red-300">{error}</p>
          </div>
        )}

        {/* Results Section */}
        {evalResult && scorecard && (
          <div className="space-y-6">
            {/* Header */}
            <div className="flex items-center gap-2">
              <CheckCircleIcon className="w-6 h-6 text-green-500" />
              <h2 className="text-xl font-bold text-gray-900 dark:text-white">
                Evaluation Results Summary
              </h2>
            </div>

            <p className="text-gray-600 dark:text-gray-400">
              Completed evaluation of the{' '}
              <code className="bg-gray-100 dark:bg-gray-700 px-2 py-0.5 rounded text-sm">
                {evalResult.target_brick}
              </code>{' '}
              brick. Here are the results:
            </p>

            {/* Overall Performance Table */}
            <div className="bg-white dark:bg-gray-800 rounded-lg shadow overflow-hidden">
              <div className="px-4 py-3 border-b border-gray-200 dark:border-gray-700">
                <h3 className="text-lg font-semibold text-gray-900 dark:text-white flex items-center gap-2">
                  Overall Performance
                </h3>
              </div>
              <table className="w-full">
                <thead className="bg-gray-50 dark:bg-gray-700">
                  <tr>
                    <th className="px-4 py-3 text-left text-sm font-medium text-gray-600 dark:text-gray-300">
                      Metric
                    </th>
                    <th className="px-4 py-3 text-left text-sm font-medium text-gray-600 dark:text-gray-300">
                      Value
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-200 dark:divide-gray-700">
                  <tr>
                    <td className="px-4 py-3 text-gray-900 dark:text-white">
                      Run ID
                    </td>
                    <td className="px-4 py-3 text-gray-700 dark:text-gray-300">
                      {scorecard.summary.run_id}
                    </td>
                  </tr>
                  <tr>
                    <td className="px-4 py-3 text-gray-900 dark:text-white">
                      Total Test Cases
                    </td>
                    <td className="px-4 py-3 text-gray-700 dark:text-gray-300">
                      {scorecard.summary.total_cases}
                    </td>
                  </tr>
                  <tr>
                    <td className="px-4 py-3 text-gray-900 dark:text-white">
                      Passed
                    </td>
                    <td className="px-4 py-3 text-green-600 dark:text-green-400 font-medium">
                      {scorecard.summary.passed}
                    </td>
                  </tr>
                  <tr>
                    <td className="px-4 py-3 text-gray-900 dark:text-white">
                      Failed
                    </td>
                    <td className="px-4 py-3 text-red-600 dark:text-red-400 font-medium">
                      {scorecard.summary.failed}
                    </td>
                  </tr>
                  <tr>
                    <td className="px-4 py-3 text-gray-900 dark:text-white font-medium">
                      Pass Rate
                    </td>
                    <td
                      className={`px-4 py-3 font-bold ${
                        scorecard.summary.pass_rate >= 0.8
                          ? 'text-green-600 dark:text-green-400'
                          : scorecard.summary.pass_rate >= 0.5
                            ? 'text-yellow-600 dark:text-yellow-400'
                            : 'text-red-600 dark:text-red-400'
                      }`}
                    >
                      {(scorecard.summary.pass_rate * 100).toFixed(2)}%
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            {/* Trace Health */}
            {scorecard.trace_health && (
              <div className="bg-white dark:bg-gray-800 rounded-lg shadow p-4">
                <h3 className="text-lg font-semibold text-gray-900 dark:text-white flex items-center gap-2 mb-3">
                  Trace Health
                </h3>
                <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                  <div className="text-center p-2 bg-gray-50 dark:bg-gray-700 rounded">
                    <p className="text-2xl font-bold text-gray-900 dark:text-white">
                      {scorecard.trace_health.total}
                    </p>
                    <p className="text-xs text-gray-500 dark:text-gray-400">
                      Traces Retrieved
                    </p>
                  </div>
                  <div className="text-center p-2 bg-gray-50 dark:bg-gray-700 rounded">
                    <p className="text-2xl font-bold text-gray-900 dark:text-white">
                      {scorecard.trace_health.with_evaluations}
                    </p>
                    <p className="text-xs text-gray-500 dark:text-gray-400">
                      With Evaluations
                    </p>
                  </div>
                  <div className="text-center p-2 bg-gray-50 dark:bg-gray-700 rounded">
                    <p className="text-2xl font-bold text-gray-900 dark:text-white">
                      {scorecard.trace_health.with_prediction}
                    </p>
                    <p className="text-xs text-gray-500 dark:text-gray-400">
                      With Prediction
                    </p>
                  </div>
                  <div className="text-center p-2 bg-gray-50 dark:bg-gray-700 rounded">
                    <p className="text-2xl font-bold text-gray-900 dark:text-white">
                      {scorecard.trace_health.with_reference}
                    </p>
                    <p className="text-xs text-gray-500 dark:text-gray-400">
                      With Reference
                    </p>
                  </div>
                </div>
              </div>
            )}

            {/* What Went Well */}
            {scorecard.insights?.what_went_well &&
              scorecard.insights.what_went_well.length > 0 && (
                <div className="bg-green-50 dark:bg-green-900/20 border border-green-200 dark:border-green-800 rounded-lg p-4">
                  <h3 className="text-lg font-semibold text-green-800 dark:text-green-200 flex items-center gap-2 mb-3">
                    <CheckCircleIcon className="w-5 h-5" />
                    What Went Well
                  </h3>
                  <ul className="list-disc list-inside space-y-1 text-green-700 dark:text-green-300">
                    {scorecard.insights.what_went_well.map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ul>
                </div>
              )}

            {/* Needs Improvement */}
            {scorecard.insights?.needs_improvement &&
              scorecard.insights.needs_improvement.length > 0 && (
                <div className="bg-orange-50 dark:bg-orange-900/20 border border-orange-200 dark:border-orange-800 rounded-lg p-4">
                  <h3 className="text-lg font-semibold text-orange-800 dark:text-orange-200 flex items-center gap-2 mb-3">
                    <ExclamationCircleIcon className="w-5 h-5" />
                    Needs Improvement
                  </h3>
                  <ul className="list-disc list-inside space-y-1 text-orange-700 dark:text-orange-300">
                    {scorecard.insights.needs_improvement.map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ul>
                </div>
              )}

            {/* Key Findings */}
            {scorecard.key_findings.length > 0 && (
              <div className="bg-white dark:bg-gray-800 rounded-lg shadow p-4">
                <h3 className="text-lg font-semibold text-gray-900 dark:text-white flex items-center gap-2 mb-3">
                  <DocumentMagnifyingGlassIcon className="w-5 h-5 text-blue-500" />
                  Key Findings
                </h3>
                {scorecard.summary.failed > 0 && (
                  <p className="text-gray-700 dark:text-gray-300 mb-2">
                    <XCircleIcon className="w-5 h-5 text-red-500 inline mr-1" />
                    <strong>
                      {scorecard.summary.failed === scorecard.summary.total_cases
                        ? `All ${scorecard.summary.total_cases} test cases failed`
                        : `${scorecard.summary.failed} test cases failed`}
                    </strong>{' '}
                    with the common issue being:
                  </p>
                )}
                <ul className="list-disc list-inside space-y-1 text-gray-600 dark:text-gray-400">
                  {scorecard.common_issues.map((issue, idx) => (
                    <li key={idx}>
                      <strong>{issue.reason}</strong>{' '}
                      {issue.count > 1 && `(${issue.count} cases)`}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {/* Sample Failed Cases */}
            {scorecard.failed_cases.length > 0 && (
              <div className="bg-white dark:bg-gray-800 rounded-lg shadow p-4">
                <h3 className="text-lg font-semibold text-gray-900 dark:text-white flex items-center gap-2 mb-3">
                  Sample Failed Cases
                </h3>
                <p className="text-gray-600 dark:text-gray-400 mb-4">
                  Here are some examples of what failed:
                </p>
                <div className="space-y-4">
                  {scorecard.failed_cases.map((fc, idx) => (
                    <div
                      key={idx}
                      className="border border-gray-200 dark:border-gray-700 rounded-lg p-3"
                    >
                      <p className="font-medium text-gray-900 dark:text-white mb-2">
                        {idx + 1}. {fc.user_input.slice(0, 100)}
                        {fc.user_input.length > 100 ? '...' : ''}
                      </p>
                      <div className="grid grid-cols-2 gap-4 text-sm">
                        <div>
                          <span className="text-gray-500 dark:text-gray-400">
                            Expected:
                          </span>
                          <p className="text-gray-700 dark:text-gray-300 mt-1">
                            {fc.expected.slice(0, 200)}
                            {fc.expected.length > 200 ? '...' : ''}
                          </p>
                        </div>
                        <div>
                          <span className="text-gray-500 dark:text-gray-400">
                            Got:
                          </span>
                          <p className="text-gray-700 dark:text-gray-300 mt-1">
                            {fc.got.slice(0, 200)}
                            {fc.got.length > 200 ? '...' : ''}
                          </p>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Sample Passed Cases */}
            {scorecard.passed_cases && scorecard.passed_cases.length > 0 && (
              <div className="bg-white dark:bg-gray-800 rounded-lg shadow p-4">
                <h3 className="text-lg font-semibold text-gray-900 dark:text-white flex items-center gap-2 mb-3">
                  <CheckCircleIcon className="w-5 h-5 text-green-500" />
                  Sample Passed Cases
                </h3>
                <p className="text-gray-600 dark:text-gray-400 mb-4">
                  Here are some examples of successful evaluations:
                </p>
                <div className="space-y-4">
                  {scorecard.passed_cases.map((pc, idx) => (
                    <div
                      key={idx}
                      className="border border-green-200 dark:border-green-700 rounded-lg p-3 bg-green-50/50 dark:bg-green-900/10"
                    >
                      <p className="font-medium text-gray-900 dark:text-white mb-2">
                        {idx + 1}. {pc.user_input.slice(0, 100)}
                        {pc.user_input.length > 100 ? '...' : ''}
                      </p>
                      <div className="grid grid-cols-2 gap-4 text-sm">
                        <div>
                          <span className="text-gray-500 dark:text-gray-400">
                            Expected:
                          </span>
                          <p className="text-gray-700 dark:text-gray-300 mt-1">
                            {pc.expected.slice(0, 200)}
                            {pc.expected.length > 200 ? '...' : ''}
                          </p>
                        </div>
                        <div>
                          <span className="text-gray-500 dark:text-gray-400">
                            Got:
                          </span>
                          <p className="text-gray-700 dark:text-gray-300 mt-1">
                            {pc.got.slice(0, 200)}
                            {pc.got.length > 200 ? '...' : ''}
                          </p>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Recommendations */}
            {scorecard.recommendations.length > 0 && (
              <div className="bg-yellow-50 dark:bg-yellow-900/20 border border-yellow-200 dark:border-yellow-800 rounded-lg p-4">
                <h3 className="text-lg font-semibold text-yellow-800 dark:text-yellow-200 flex items-center gap-2 mb-3">
                  <LightBulbIcon className="w-5 h-5" />
                  Recommendations
                </h3>
                <p className="text-yellow-700 dark:text-yellow-300 mb-2">
                  The{' '}
                  <strong>
                    {(scorecard.summary.pass_rate * 100).toFixed(0)}% pass rate
                  </strong>{' '}
                  suggests several potential issues:
                </p>
                <ol className="list-decimal list-inside space-y-1 text-yellow-700 dark:text-yellow-300">
                  {scorecard.recommendations.map((rec, idx) => (
                    <li key={idx}>{rec}</li>
                  ))}
                </ol>
              </div>
            )}

            {/* Failed Trace IDs */}
            {scorecard.failed_trace_ids && scorecard.failed_trace_ids.length > 0 && (
              <div className="bg-white dark:bg-gray-800 rounded-lg shadow p-4">
                <h3 className="text-lg font-semibold text-gray-900 dark:text-white flex items-center gap-2 mb-3">
                  Failed Trace IDs
                </h3>
                <p className="text-gray-600 dark:text-gray-400 mb-3">
                  Use these trace IDs to investigate specific failures:
                </p>
                <div className="flex flex-wrap gap-2">
                  {scorecard.failed_trace_ids.map((traceId, idx) => (
                    <code
                      key={idx}
                      className="px-2 py-1 bg-gray-100 dark:bg-gray-700 rounded text-xs text-gray-700 dark:text-gray-300"
                    >
                      {traceId}
                    </code>
                  ))}
                </div>
              </div>
            )}

            {/* Next Steps */}
            <div className="bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded-lg p-4">
              <h3 className="text-lg font-semibold text-blue-800 dark:text-blue-200 mb-2">
                Next Steps
              </h3>
              <ul className="list-disc list-inside space-y-1 text-blue-700 dark:text-blue-300">
                <li>Review the failed trace IDs to understand specific error patterns</li>
                <li>Check if the brick has proper access to required data sources</li>
                <li>Verify that reference outputs in the dataset are achievable</li>
                <li>Consider updating brick logic or reference outputs to align expectations</li>
              </ul>
            </div>
          </div>
        )}

        {/* Empty State */}
        {!isExecuting && !error && !evalResult && (
          <div className="flex flex-col items-center justify-center h-full text-center">
            <div className="w-16 h-16 mb-4 rounded-full bg-gray-100 dark:bg-gray-700 flex items-center justify-center">
              <PlayIcon className="w-8 h-8 text-gray-400" />
            </div>
            <h2 className="text-xl font-semibold text-gray-900 dark:text-white mb-2">
              Ready to Run Evaluations
            </h2>
            <p className="text-gray-500 dark:text-gray-400 max-w-md">
              Select a brick and test dataset from the form on the left, then
              click &quot;Run Evaluation&quot; to start.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}

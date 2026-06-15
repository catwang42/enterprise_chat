/**
 * Type definitions for Brick Custom UI framework.
 *
 * These types support form-based custom UIs that leverage brick functionality
 * with structured inputs and outputs instead of chat-based interaction.
 */

// ============================================================================
// Execution Types
// ============================================================================

/**
 * Request body for brick execution.
 */
export interface BrickExecutionRequest {
  /** Name of the brick to execute (e.g., 'evals_agent') */
  brick_name: string;
  /** Brick-specific parameters */
  parameters: Record<string, unknown>;
}

/**
 * Response from brick execution (non-streaming).
 */
export interface BrickExecutionResponse {
  /** Execution status */
  status: 'pending' | 'running' | 'completed' | 'failed';
  /** Unique run identifier */
  run_id?: string;
  /** Execution result data */
  result?: Record<string, unknown>;
  /** Error message if failed */
  error?: string;
}

/**
 * Progress update during streaming execution.
 */
export interface ExecutionProgress {
  /** Completion percentage (0-100) */
  percentage: number;
  /** Current step name */
  step: string;
  /** Additional details about current step */
  details?: string;
  /** Total number of test cases (for evals) */
  total_cases?: number;
  /** Number of completed test cases (for evals) */
  completed_cases?: number;
  /** Number of cases that have started running (for evals) */
  running_cases?: number;
}

/**
 * Event emitted during streaming execution.
 */
export interface StreamEvent {
  /** Event type */
  type: 'progress' | 'partial_result' | 'final_result' | 'error' | 'done';
  /** Event data (shape depends on type) */
  data: unknown;
}

// ============================================================================
// Options Types (for dropdowns)
// ============================================================================

/**
 * A single dropdown option.
 */
export interface OptionItem {
  /** Option value (sent to API) */
  value: string;
  /** Display label */
  label: string;
  /** Optional description for tooltip/help text */
  description?: string;
  /** Whether option is disabled */
  disabled?: boolean;
}

// ============================================================================
// Brick Config Types
// ============================================================================

export interface BrickModelConfig {
  llm_provider: string;
  model: string;
  is_locked: boolean;
  available_models: string[];
  available_providers: string[];
  models_by_provider: Record<string, string[]>;
}

export interface BrickTemperatureConfig {
  temperature: number;
  min: number;
  max: number;
  is_locked: boolean;
}

export interface BrickExtendedThinkingConfig {
  enabled: boolean;
  budget_tokens: number;
  min_budget_tokens: number;
  max_budget_tokens: number;
  is_locked: boolean;
}

export interface BrickConfig {
  brick_name: string;
  display_name: string;
  model: BrickModelConfig;
  temperature: BrickTemperatureConfig;
  extended_thinking: BrickExtendedThinkingConfig;
  system_prompt: string;
}

/** Overrides applied to a brick config for a single eval run. */
export interface ConfigOverrides {
  llm_provider?: string;
  model?: string;
  temperature?: number;
  enable_extended_thinking?: boolean;
  thinking_budget_tokens?: number;
  system_prompt?: string;
}

// ============================================================================
// Evals-Specific Types
// ============================================================================

/**
 * Parameters for evals execution.
 */
export interface EvalsExecutionParams {
  /** Name of the brick to evaluate */
  target_brick: string;
  /** Name of the test dataset */
  dataset_name: string;
  /** Optional name for this evaluation run */
  run_name?: string;
  /** Max concurrent evaluations (default: 5) */
  max_concurrency?: number;
}

/**
 * Result from evals execution.
 */
export interface EvalsExecutionResult {
  /** Unique run identifier */
  run_id: string;
  /** Total number of test cases */
  total_cases: number;
  /** Number of passed cases */
  passed: number;
  /** Number of failed cases */
  failed: number;
  /** Pass rate (0-1) */
  pass_rate: number;
  /** Markdown scorecard */
  scorecard_markdown: string;
  /** Dataset ID */
  dataset_id: string;
  /** Name of evaluated brick */
  target_brick: string;
}

// ============================================================================
// Hook State Types
// ============================================================================

/**
 * State returned by useBrickExecution hook.
 */
export interface UseBrickExecutionState {
  /** Execute the brick */
  execute: (request: BrickExecutionRequest) => Promise<void>;
  /** Abort the current execution */
  abort: () => void;
  /** Whether execution is in progress */
  isExecuting: boolean;
  /** Current progress (during streaming) */
  progress: ExecutionProgress | null;
  /** Final result (after completion) */
  result: BrickExecutionResponse | null;
  /** Error message (if failed) */
  error: string | null;
}

/**
 * Options for useBrickExecution hook.
 */
export interface UseBrickExecutionOptions {
  /** Callback for progress updates */
  onProgress?: (progress: ExecutionProgress) => void;
  /** Callback for partial results */
  onPartialResult?: (data: unknown) => void;
  /** Callback for errors */
  onError?: (error: string) => void;
  /** Callback for completion */
  onComplete?: (result: BrickExecutionResponse) => void;
}

/**
 * State returned by useDynamicOptions hook.
 */
export interface UseDynamicOptionsState {
  /** Available options */
  options: OptionItem[];
  /** Loading state */
  isLoading: boolean;
  /** Error message */
  error: string | null;
  /** Refetch options */
  refetch: () => void;
}

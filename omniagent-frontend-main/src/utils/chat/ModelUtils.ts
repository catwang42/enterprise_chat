// ============== PURE MODEL UTILITIES ==============
// No UI dependencies - can be used across the entire application

export interface ModelSelection {
  llm_provider: 'openai' | 'anthropic' | 'google' | 'azure_ai';
  openai_model?: string;
  anthropic_model?: string;
  google_model?: string;
  azure_ai_model?: string;
  enable_extended_thinking?: boolean;
  thinking_budget_tokens?: number;
  temperature?: number;
}

export interface ModelOption {
  id: string;
  name: string;
  provider: 'openai' | 'anthropic' | 'google' | 'azure_ai' | 'fireworks_ai';
  supportsExtendedThinking?: boolean;
}

// Configuration Functions
export const getMaxTemperatureForProvider = (provider: ModelOption['provider']): number => {
  if (provider === 'anthropic' || provider === 'google') return 1.0;
  return 2.0; // openai, azure_ai
};

// Check if a model supports temperature changes
export const modelSupportsTemperatureChanges = (model: ModelOption): boolean => {
  // Models that don't support custom temperature (only support default temperature=1)
  const temperatureRestrictedModels = ['o3', 'o3-mini', 'gpt-5'];

  return !temperatureRestrictedModels.some((pattern) => {
    // Avoid constant condition by performing runtime checks only
    const id = model.id.toLowerCase();
    const name = model.name.toLowerCase();
    return id.includes(pattern) || name.includes(pattern);
  });
};

// Helper function to convert ModelOption to ModelSelection
export const convertToModelSelection = (model: ModelOption, temperature: number, enableExtendedThinking: boolean, thinkingBudgetTokens: number): ModelSelection => {
  // Always initialize all model fields to prevent backend defaults
  const baseSelection: ModelSelection = {
    llm_provider: 'openai', // Will be overridden below
    openai_model: undefined,
    anthropic_model: undefined,
    google_model: undefined,
    azure_ai_model: undefined,
  };

  if (model.provider === 'openai' || model.provider === 'fireworks_ai') {
    baseSelection.llm_provider = 'openai';
    baseSelection.openai_model = model.id; // Send full unified API format like "azure/gpt-4o", "openai/gpt-4o-mini", or "fireworks_ai/minimax-m2p1"
  } else if (model.provider === 'anthropic') {
    // For Anthropic models, handle different formats:
    // - AWS Bedrock: "aws/anthropic.claude-3-5-sonnet-20240620-v1:0" -> strip "aws/" prefix
    // - Anthropic Direct: "anthropic/claude-3-5-sonnet-20240620" -> keep as-is
    let backendModel = model.id;
    if (backendModel.startsWith('aws/')) {
      backendModel = backendModel.substring(4); // Remove "aws/" prefix for AWS Bedrock models
    }
    // Keep anthropic/ prefix as-is for Anthropic direct models

    baseSelection.llm_provider = 'anthropic';
    baseSelection.anthropic_model = backendModel; // Send processed model ID
  } else if (model.provider === 'google') {
    baseSelection.llm_provider = 'google';
    baseSelection.google_model = model.id; // Send Google model ID like "google/gemini-1.5-flash"
  } else if (model.provider === 'azure_ai') {
    baseSelection.llm_provider = 'azure_ai';
    baseSelection.azure_ai_model = model.id; // Send Azure AI model ID like "azure_ai/deepseek-r1"
  } else {
    // Fallback for unknown providers
    throw new Error(`Unsupported model provider: ${model.provider}`);
  }

  // Add extended thinking parameters if supported and enabled
  // TEMPORARILY DISABLED: Extended thinking is under maintenance
  const EXTENDED_THINKING_ENABLED = false;
  if (EXTENDED_THINKING_ENABLED && model.supportsExtendedThinking && enableExtendedThinking) {
    baseSelection.enable_extended_thinking = true;
    baseSelection.thinking_budget_tokens = thinkingBudgetTokens;
  }

  // Add temperature parameter
  baseSelection.temperature = temperature;

  console.log('🔄 convertToModelSelection result:', {
    model: model.name,
    provider: model.provider,
    modelId: model.id,
    temperature,
    baseSelection
  });

  return baseSelection;
};

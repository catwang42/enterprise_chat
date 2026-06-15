import { useState, useRef, useEffect } from 'react';
import { IoChevronDown } from 'react-icons/io5';
import { getBaseUrl } from '@helpers/utilsHelper';

export interface ModelOption {
  id: string;
  name: string;
  description: string;
  provider: 'openai' | 'anthropic' | 'google' | 'azure_ai' | 'fireworks_ai';
  category: 'general' | 'reasoning' | 'cost-effective' | 'latest';
  supportsExtendedThinking?: boolean;
  contextWindow?: number; // Context window size in tokens
}

// refer to full list of models here: https://public-api.enterprisegpt.managed.catwalk-k8s.stg-example.com/models
export const AVAILABLE_MODELS: ModelOption[] = [
  // OpenAI Models
  {
    id: 'openai/gpt-5.4-pro',
    name: 'GPT-5.4 Pro',
    description:
      'Professional-grade frontier model optimized for maximum performance on complex agentic tasks with 1M token context',
    provider: 'openai',
    category: 'latest',
    contextWindow: 1050000,
  },
  {
    id: 'openai/gpt-5.4',
    name: 'GPT-5.4',
    description:
      'Latest flagship model combining reasoning, coding, and computer-use capabilities with 1M token context',
    provider: 'openai',
    category: 'latest',
    contextWindow: 1050000,
  },
  {
    id: 'openai/gpt-5.2',
    name: 'GPT-5.2',
    description:
      'Next-generation flagship model with enhanced reasoning and capabilities',
    provider: 'openai',
    category: 'latest',
    contextWindow: 128000,
  },
  {
    id: 'openai/gpt-5.1',
    name: 'GPT-5.1',
    description:
      'Flagship model excelling in complex reasoning, world knowledge, and multi-step agentic tasks',
    provider: 'openai',
    category: 'reasoning',
    contextWindow: 128000,
  },
  {
    id: 'openai/gpt-5',
    name: 'GPT-5',
    description:
      'Advanced reasoning model with configurable effort and broad capabilities',
    provider: 'openai',
    category: 'reasoning',
    contextWindow: 128000,
  },
  {
    id: 'openai/gpt-5-mini',
    name: 'GPT-5 mini',
    description:
      'Cost-optimized GPT-5 balancing speed, cost, and capability for reasoning tasks',
    provider: 'openai',
    category: 'cost-effective',
    contextWindow: 128000,
  },
  {
    id: 'openai/gpt-5-nano',
    name: 'GPT-5 nano',
    description:
      'Fastest and most cost-efficient GPT-5 for high-throughput and classification tasks',
    provider: 'openai',
    category: 'cost-effective',
    contextWindow: 128000,
  },
  {
    id: 'openai/gpt-4o',
    name: 'GPT-4o (OpenAI)',
    description:
      'Multimodal omni model with 128K context, processing text and images',
    provider: 'openai',
    category: 'general',
    contextWindow: 128000,
  },
  {
    id: 'azure/gpt-4-turbo',
    name: 'GPT-4 Turbo',
    description:
      'Enhanced GPT-4 optimized for faster performance and cost efficiency',
    provider: 'openai',
    category: 'general',
    contextWindow: 128000,
  },
  {
    id: 'openai/gpt-4o-mini',
    name: 'GPT-4o mini',
    description:
      'Most cost-efficient small model with 128K context, 82% MMLU benchmark',
    provider: 'openai',
    category: 'cost-effective',
    contextWindow: 128000,
  },

  // Claude Models (AWS Bedrock)
  {
    id: 'aws/global.anthropic.claude-sonnet-4-6',
    name: 'Claude 4.6 Sonnet',
    description:
      'High-performance model with 1M token context, advanced reasoning, agentic coding, and extended thinking',
    provider: 'anthropic',
    category: 'latest',
    supportsExtendedThinking: true,
    contextWindow: 1000000,
  },
  {
    id: 'aws/us.anthropic.claude-sonnet-4-5-20250929-v1:0',
    name: 'Claude 4.5 Sonnet',
    description:
      'Best for real-world agents, coding, and computer use with enhanced alignment',
    provider: 'anthropic',
    category: 'latest',
    supportsExtendedThinking: true,
    contextWindow: 200000,
  },
  {
    id: 'aws/us.anthropic.claude-sonnet-4-20250514-v1:0',
    name: 'Claude 4 Sonnet',
    description:
      'High-performance model balancing reasoning power and operational efficiency',
    provider: 'anthropic',
    category: 'reasoning',
    supportsExtendedThinking: true,
    contextWindow: 200000,
  },

  // Google Gemini Models
  {
    id: 'google/gemini-3.1-pro-preview',
    name: 'Gemini 3.1 Pro Preview',
    description:
      'Latest preview model with advanced reasoning and 1M token context window',
    provider: 'google',
    category: 'latest',
    contextWindow: 1000000,
  },
  {
    id: 'google/gemini-3.1-flash-lite-preview',
    name: 'Gemini 3.1 Flash Lite Preview',
    description:
      'Ultra-fast, most cost-efficient Gemini model for high-throughput tasks',
    provider: 'google',
    category: 'cost-effective',
    contextWindow: 1000000,
  },
  {
    id: 'google/gemini-3-flash-preview',
    name: 'Gemini 3 Flash Preview',
    description: 'Fast and cost-efficient preview model with 1M context window',
    provider: 'google',
    category: 'cost-effective',
    contextWindow: 1000000,
  },
  // // Fireworks AI Models
  // {
  //   id: 'fireworks_ai/kimi-k2p5',
  //   name: 'Kimi K2.5',
  //   description:
  //     'Advanced multilingual reasoning model with strong performance on complex tasks',
  //   provider: 'fireworks_ai',
  //   category: 'reasoning',
  //   contextWindow: 200000,
  // },
  // {
  //   id: 'fireworks_ai/kimi-k2-thinking',
  //   name: 'Kimi K2 Thinking',
  //   description:
  //     'K2 model optimized for extended reasoning and problem-solving',
  //   provider: 'fireworks_ai',
  //   category: 'reasoning',
  //   contextWindow: 200000,
  // },
  // {
  //   id: 'fireworks_ai/kimi-k2-instruct-0905',
  //   name: 'Kimi K2 Instruct',
  //   description:
  //     'Instruction-tuned K2 model for high-quality task completion and following directions',
  //   provider: 'fireworks_ai',
  //   category: 'general',
  //   contextWindow: 200000,
  // },
  // {
  //   id: 'fireworks_ai/minimax-m2p1',
  //   name: 'MiniMax 2.1',
  //   description:
  //     'MiniMax 2.1 model via Fireworks AI for strong reasoning and multilingual support',
  //   provider: 'fireworks_ai',
  //   category: 'general',
  //   contextWindow: 204800, // 204.8k tokens per https://fireworks.ai/models/fireworks/minimax-m2p1
  // },
  // Azure AI Hub models will be added here when available
];

// Default model
export const DEFAULT_MODEL =
  AVAILABLE_MODELS.find(
    (m) => m.id === 'aws/us.anthropic.claude-sonnet-4-5-20250929-v1:0',
  ) || AVAILABLE_MODELS[0];

interface ModelSelectorProps {
  selectedModel: ModelOption;
  onModelChange: (model: ModelOption) => void;
  className?: string;
  isLocked?: boolean;
  lockedBy?: string;
  canChangeModel?: boolean;
  agentName?: string; // Agent name for admin lock functionality
}

export default function ModelSelector({
  selectedModel,
  onModelChange,
  className = '',
  isLocked = false,
  lockedBy = '',
  canChangeModel = true,
  agentName,
}: ModelSelectorProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [isAdmin, setIsAdmin] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  // Check if user is admin for this agent
  const checkAdminStatus = async () => {
    if (!agentName || agentName === 'insights_generation') {
      setIsAdmin(false);
      return;
    }

    try {
      const response = await fetch(
        `${getBaseUrl()}/api/model-selection/permissions/${agentName}`,
        {
          credentials: 'include',
        },
      );

      if (response.ok) {
        const permissions = await response.json();
        // User is admin if they can change model when it's locked (indicating edit permissions)
        setIsAdmin(permissions.can_change_model || false);
      }
    } catch (error) {
      console.error('Error checking admin status:', error);
      setIsAdmin(false);
    }
  };

  // Check admin status when component mounts or agentName changes
  useEffect(() => {
    checkAdminStatus();
  }, [agentName]);

  // Close dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (
        dropdownRef.current &&
        !dropdownRef.current.contains(event.target as Node)
      ) {
        setIsOpen(false);
      }
    };

    if (isOpen) {
      document.addEventListener('mousedown', handleClickOutside);
    }

    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, [isOpen]);

  const getProviderIcon = (provider: string) => {
    switch (provider) {
      case 'openai':
        return (
          <div className="w-4 h-4 rounded-full bg-gradient-to-br from-emerald-400 to-teal-500 flex items-center justify-center shadow-sm">
            <span className="text-white text-[10px] font-bold">AI</span>
          </div>
        );
      case 'anthropic':
        return (
          <div className="w-4 h-4 rounded-full bg-gradient-to-br from-orange-400 to-red-500 flex items-center justify-center shadow-sm">
            <span className="text-white text-[10px] font-bold">C</span>
          </div>
        );
      case 'google':
        return (
          <div className="w-4 h-4 rounded-full bg-gradient-to-br from-blue-400 to-indigo-500 flex items-center justify-center shadow-sm">
            <span className="text-white text-[10px] font-bold">G</span>
          </div>
        );
      case 'azure_ai':
        return (
          <div className="w-4 h-4 rounded-full bg-gradient-to-br from-cyan-400 to-blue-500 flex items-center justify-center shadow-sm">
            <span className="text-white text-[10px] font-bold">Az</span>
          </div>
        );
      case 'fireworks_ai':
        return (
          <div className="w-4 h-4 rounded-full bg-gradient-to-br from-purple-400 to-pink-500 flex items-center justify-center shadow-sm">
            <span className="text-white text-[10px] font-bold">F</span>
          </div>
        );
      default:
        return (
          <div className="w-4 h-4 rounded-full bg-gradient-to-br from-gray-400 to-gray-600 flex items-center justify-center shadow-sm">
            <span className="text-white text-[10px] font-bold">?</span>
          </div>
        );
    }
  };

  const getCategoryColor = (category: string) => {
    switch (category) {
      case 'general':
        return 'bg-gradient-to-r from-blue-50 to-blue-100 text-blue-700 dark:from-blue-950 dark:to-blue-900 dark:text-blue-300 border border-blue-200 dark:border-blue-800';
      case 'reasoning':
        return 'bg-gradient-to-r from-purple-50 to-purple-100 text-purple-700 dark:from-purple-950 dark:to-purple-900 dark:text-purple-300 border border-purple-200 dark:border-purple-800';
      case 'cost-effective':
        return 'bg-gradient-to-r from-emerald-50 to-emerald-100 text-emerald-700 dark:from-emerald-950 dark:to-emerald-900 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800';
      case 'latest':
        return 'bg-gradient-to-r from-amber-50 to-amber-100 text-amber-700 dark:from-amber-950 dark:to-amber-900 dark:text-amber-300 border border-amber-200 dark:border-amber-800';
      default:
        return 'bg-gradient-to-r from-gray-50 to-gray-100 text-gray-700 dark:from-gray-950 dark:to-gray-900 dark:text-gray-300 border border-gray-200 dark:border-gray-800';
    }
  };

  return (
    <div className={`relative z-[100] ${className}`} ref={dropdownRef}>
      {/* Selected Model Button - Modern glassmorphism design */}
      <button
        onClick={() => canChangeModel && setIsOpen(!isOpen)}
        disabled={!canChangeModel}
        className={`flex items-center gap-2 px-2 py-1.5 text-sm backdrop-blur-sm border rounded-xl shadow-sm transition-all duration-200 ease-out group ${
          isLocked
            ? 'bg-orange-100/20 dark:bg-orange-900/30 border-orange-200 dark:border-orange-700 cursor-not-allowed'
            : 'bg-white/50 dark:bg-gray-800/50 border-gray-200 dark:border-gray-600 hover:shadow-md hover:bg-white/90 dark:hover:bg-gray-800/90 hover:border-gray-300/70 dark:hover:border-gray-600/70 cursor-pointer'
        }`}
      >
        <span className="flex-shrink-0">
          {getProviderIcon(selectedModel.provider)}
        </span>
        <span
          className={`font-medium tracking-wide ${
            isLocked
              ? 'text-orange-700 dark:text-orange-300'
              : 'text-gray-800 dark:text-gray-200'
          }`}
        >
          {selectedModel.name}
          {selectedModel.supportsExtendedThinking && (
            <span className="ml-1">🧠</span>
          )}
        </span>
        <div className="flex items-center gap-2">
          {/* Lock Status or Dropdown Arrow */}
          {isLocked && !canChangeModel ? (
            <div className="flex items-center gap-1">
              <span className="text-orange-600 dark:text-orange-400 text-xs">
                🔒
              </span>
              <span className="text-orange-600 dark:text-orange-400 text-xs font-medium">
                Locked
              </span>
            </div>
          ) : (
            <IoChevronDown
              className={`w-3.5 h-3.5 text-gray-500 dark:text-gray-400 transition-all duration-300 ease-out group-hover:text-gray-700 dark:group-hover:text-gray-300 ${isOpen ? 'rotate-180' : ''}`}
            />
          )}
        </div>
      </button>

      {/* Dropdown Menu - Modern glassmorphism design */}
      {isOpen && canChangeModel && (
        <div className="absolute bottom-full left-0 w-80 mb-2 bg-white/95 dark:bg-gray-800/95 backdrop-blur-md border border-gray-200/50 dark:border-gray-700/50 rounded-2xl shadow-xl z-[9999] max-h-96 overflow-y-auto">
          <div className="p-2">
            {AVAILABLE_MODELS.map((model) => (
              <button
                key={model.id}
                onClick={() => {
                  onModelChange(model);
                  setIsOpen(false);
                }}
                className={`w-full px-3 py-3 text-left rounded-xl transition-all duration-200 ease-out hover:bg-gray-50/80 dark:hover:bg-gray-700/50 hover:shadow-sm group ${
                  selectedModel.id === model.id
                    ? 'bg-gradient-to-r from-emerald-50/80 to-teal-50/80 dark:from-emerald-950/30 dark:to-teal-950/30 border border-emerald-200/50 dark:border-emerald-800/50'
                    : ''
                }`}
              >
                <div className="flex items-center gap-3">
                  <span className="flex-shrink-0">
                    {getProviderIcon(model.provider)}
                  </span>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-1">
                      <span className="font-semibold text-gray-900 dark:text-gray-100 text-sm tracking-wide group-hover:text-gray-800 dark:group-hover:text-gray-50 transition-colors">
                        {model.name}
                        {model.supportsExtendedThinking && (
                          <span className="ml-1">🧠</span>
                        )}
                      </span>
                      <span
                        className={`text-xs px-2 py-1 rounded-full font-medium transition-all duration-200 ${getCategoryColor(model.category)}`}
                      >
                        {model.category}
                      </span>
                    </div>
                    <div className="text-xs text-gray-500 dark:text-gray-400 group-hover:text-gray-600 dark:group-hover:text-gray-300 transition-colors">
                      {model.description}
                    </div>
                  </div>
                  {selectedModel.id === model.id && (
                    <div className="w-2 h-2 bg-gradient-to-r from-emerald-400 to-teal-500 rounded-full shadow-sm animate-pulse"></div>
                  )}
                </div>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

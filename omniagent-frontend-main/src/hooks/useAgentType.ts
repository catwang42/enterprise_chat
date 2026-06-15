import { useQuery } from '@tanstack/react-query';
import {
  agentTypeService,
  AgentTypeConfig,
  YamlConfig,
} from '@services/agentTypeService';

// Fetch agent by agent_name (for internal use)
// Temporarily disabled — agent type loading from backend is disabled (ADW-11490)
export function useAgentType(agentName: string | undefined) {
  return useQuery<AgentTypeConfig, Error>({
    queryKey: ['agentType', agentName],
    queryFn: () => agentTypeService.getAgentType(agentName!),
    enabled: false, // !!agentName,
    staleTime: 5 * 60 * 1000, // 5 minutes
    retry: 1,
  });
}

const YAML_CONFIG_STORAGE_PREFIX = 'yaml_config_cache_';

function getCachedYamlConfig(agentName: string): YamlConfig | undefined {
  try {
    const raw = localStorage.getItem(YAML_CONFIG_STORAGE_PREFIX + agentName);
    if (!raw) return undefined;
    return JSON.parse(raw) as YamlConfig;
  } catch {
    return undefined;
  }
}

function setCachedYamlConfig(agentName: string, data: YamlConfig): void {
  try {
    localStorage.setItem(
      YAML_CONFIG_STORAGE_PREFIX + agentName,
      JSON.stringify(data),
    );
  } catch {
    // Storage full or unavailable — non-critical
  }
}

// Fetch agent YAML config by agent_name (for access_control on restricted agents)
export function useYamlConfig(agentName: string | undefined) {
  return useQuery<YamlConfig, Error>({
    queryKey: ['yamlConfig', agentName],
    queryFn: async () => {
      const data = await agentTypeService.getYamlConfig(agentName!);
      setCachedYamlConfig(agentName!, data);
      return data;
    },
    enabled: !!agentName,
    initialData: agentName ? () => getCachedYamlConfig(agentName) : undefined,
    initialDataUpdatedAt: 0,
    staleTime: 5 * 60 * 1000, // 5 minutes
    retry: 1,
  });
}

// Fetch all agent types
export function useAllAgentTypes() {
  return useQuery<AgentTypeConfig[], Error>({
    queryKey: ['agentTypes'],
    queryFn: () => agentTypeService.getAllAgentTypes(),
    staleTime: 5 * 60 * 1000, // 5 minutes
    refetchOnWindowFocus: true, // Refresh when user returns to tab
    refetchOnMount: true, // Refresh when component mounts
  });
}

// Fetch agent by route_path (for dynamic routing)
// Uses list endpoint to find the matching agent_name, then fetches
// the full detail (which includes sample_prompts/quick_actions in welcome_config).
export function useAgentTypeByRoute(routePath: string | undefined) {
  const {
    data: allAgents,
    isLoading: isListLoading,
    error: listError,
  } = useAllAgentTypes();

  const matchedAgentName = allAgents?.find(
    (agent) =>
      agent.route_path === `/${routePath}` || agent.route_path === routePath,
  )?.agent_name;

  const {
    data: fullAgent,
    isLoading: isDetailLoading,
    error: detailError,
  } = useAgentType(matchedAgentName);

  const isLoading = isListLoading || isDetailLoading;

  return {
    data: fullAgent,
    isLoading,
    error:
      listError ||
      detailError ||
      (!isLoading && !matchedAgentName ? new Error('Agent not found') : null),
    isNotFound: !isListLoading && !matchedAgentName,
  };
}

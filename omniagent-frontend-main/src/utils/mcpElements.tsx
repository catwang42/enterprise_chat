import { RankableElement } from '@src/types/chat';

/**
 * MCP ELEMENTS - Backend-Driven Configuration
 *
 * This file contains only UI metadata for MCP servers.
 * All default configurations, rankings, and selections are now managed by the backend.
 *
 * 📁 Structure:
 * - baseMcpElements: UI metadata (name, icon, description) for each MCP server
 * - Helper functions to create RankableElement objects from backend configuration
 *
 * 🔧 Backend provides:
 * - Default enabled servers per agent
 * - Default ranking per agent
 * - User-specific settings and locks
 */

// Base MCP element definitions (UI metadata only)
interface BaseMcpElement {
  id: string;
  name: string;
  icon: JSX.Element;
  description: string;
  hasAuth?: boolean; // Whether this server requires authentication
}

/**
 * Base MCP element definitions - UI metadata only
 * These define how each MCP server appears in the UI
 * Configuration (enabled/disabled, ranking) comes from backend
 */
export const baseMcpElements: BaseMcpElement[] = [
  {
    id: 'grab-data',
    name: 'Enterprise Data Analytics',
    icon: <></>,
    description: 'Access to Enterprise data and analytics tools',
    hasAuth: false,
  },
  {
    id: 'midas',
    name: 'Midas Metrics',
    icon: <></>,
    description: 'Business metrics and KPI analysis',
    hasAuth: false,
  },
  {
    id: 'hubble',
    name: 'Hubble Data Exploration',
    icon: <></>,
    description: 'Advanced data exploration and insights',
    hasAuth: false,
  },
  {
    id: 'superset',
    name: 'Superset Data Exploration',
    icon: <></>,
    description: 'Advanced data discovery and catalog exploration',
    hasAuth: false,
  },
  {
    id: 'medallion',
    name: 'Medallion Data Exploration',
    icon: <></>,
    description: 'Advanced data discovery and catalog exploration',
    hasAuth: false,
  },
  {
    id: 'glean',
    name: 'Glean Knowledge Search',
    icon: <></>,
    description: 'Company knowledge base and document search powered by AI',
    hasAuth: true,
  },
  {
    id: 'pdw-redshift',
    name: 'PDW Redshift',
    icon: <></>,
    description:
      'Secure, self-service access to the People Data Warehouse (PDW)',
    hasAuth: false,
  },
  {
    id: 'atlassian',
    name: 'Atlassian Rovo',
    icon: <></>,
    description:
      'Interact with Jira, Compass, and Confluence data in real-time.',
    hasAuth: true,
  },
  {
    id: 'slack-mcp',
    name: 'Slack',
    icon: <></>,
    description:
      'Search and interact with Slack messages, channels, and threads.',
    hasAuth: true,
  },
  {
    id: 'gitlab-mcp',
    name: 'GitLab',
    icon: <></>,
    description:
      'Interact with GitLab repositories, merge requests, issues, and pipelines.',
    hasAuth: true,
  },
  {
    id: 'ring',
    name: 'Ring',
    icon: <></>,
    description:
      'Ads Campaign Intelligence',
    hasAuth: false,
  },
  {
    id: 'corp-gws-mcp',
    name: 'Google Workspace',
    icon: <></>,
    description:
      'Interact with Google Calendar, Gmail, Docs, Sheets, Slides, Drive, Contacts, and Tasks.',
    hasAuth: true,
  },
];

/**
 * Helper function to check if a server requires authentication
 * @param serverId - The MCP server ID
 * @returns true if the server requires authentication, false otherwise
 */
export function serverRequiresAuth(serverId: string): boolean {
  const element = baseMcpElements.find((el) => el.id === serverId);
  return element?.hasAuth ?? false;
}

// Configuration interface for MCP elements
export interface McpElementConfig {
  id: string;
  enabled: boolean;
  rank: number;
}

/**
 * Creates MCP elements by merging base UI metadata with configuration
 * @param config - Array of element configurations with enabled status and rank
 * @returns Array of RankableElement objects ready for use in RightSidebar
 */
export function createMcpElements(
  config: McpElementConfig[],
): RankableElement[] {
  const elements = config
    .map((configItem): RankableElement | null => {
      const baseElement = baseMcpElements.find(
        (element) => element.id === configItem.id,
      );

      if (!baseElement) {
        console.warn(
          `MCP element with id "${configItem.id}" not found in base elements. ` +
            `This may be a new server that needs to be added to baseMcpElements.`,
        );
        return null;
      }

      return {
        id: baseElement.id,
        name: baseElement.name,
        icon: baseElement.icon,
        description: baseElement.description,
        enabled: configItem.enabled,
        rank: configItem.rank,
      };
    })
    .filter((element): element is RankableElement => element !== null);

  return elements;
}

/**
 * Create MCP elements from backend default configuration
 * @param serverIds - Array of server IDs from backend (mcp_servers_default)
 * @param ranking - Optional ranking array from backend (mcp_ranking_default)
 * @returns Array of RankableElement objects with enabled=true
 */
export function createMcpElementsFromBackend(
  serverIds: string[],
  ranking?: Array<{ id: string; rank: number }>,
): RankableElement[] {
  if (!serverIds || serverIds.length === 0) {
    console.warn('No server IDs provided from backend');
    return [];
  }

  // Create ranking map for quick lookup
  const rankMap = new Map<string, number>();
  ranking?.forEach((item) => {
    if (item?.id && typeof item.rank === 'number') {
      rankMap.set(item.id, item.rank);
    }
  });

  // Build config from server IDs
  const config: McpElementConfig[] = serverIds.map((id, index) => ({
    id,
    enabled: true,
    rank: rankMap.get(id) ?? index + 1, // Use provided rank or fallback to order
  }));

  // Sort by rank
  config.sort((a, b) => a.rank - b.rank);

  return createMcpElements(config);
}

/**
 * Create MCP elements from backend effective configuration
 * Handles both default servers and user-selected servers with proper ranking.
 * Uses available_servers (from YAML) as the complete pool so newly added
 * MCPs appear in the sidebar even when a stale DB lock exists.
 * @param effectiveConfig - The effective MCP configuration from backend
 * @param includeDisabled - If true, includes all available servers (disabled ones too)
 * @returns Array of RankableElement objects
 */
export function createMcpElementsFromEffectiveConfig(
  effectiveConfig: {
    mcp_servers?: string[];
    mcp_ranking?: Array<{ id: string; rank: number }>;
    mcp_servers_default?: string[];
    mcp_ranking_default?: Array<{ id: string; rank: number }>;
    available_servers?: string[];
  },
  includeDisabled: boolean = true,
): RankableElement[] {
  if (!effectiveConfig) {
    console.error('No effective config provided');
    return [];
  }

  const availableServers = effectiveConfig.available_servers || [];
  const defaultServers = effectiveConfig.mcp_servers_default || [];
  const enabledServers = effectiveConfig.mcp_servers || defaultServers;
  const enabledSet = new Set(enabledServers);

  // Build ranking maps
  const defaultRankMap = new Map<string, number>();
  effectiveConfig.mcp_ranking_default?.forEach((item) => {
    if (item?.id && typeof item.rank === 'number') {
      defaultRankMap.set(item.id, item.rank);
    }
  });

  const userRankMap = new Map<string, number>();
  effectiveConfig.mcp_ranking?.forEach((item) => {
    if (item?.id && typeof item.rank === 'number') {
      userRankMap.set(item.id, item.rank);
    }
  });

  // Determine which servers to include
  // Use available_servers (YAML) as the full pool so new MCPs appear
  // even when a stale DB lock doesn't include them yet
  const serversToInclude = includeDisabled
    ? [...new Set([...enabledServers, ...defaultServers, ...availableServers])]
    : enabledServers;

  // Build config
  const config: McpElementConfig[] = serversToInclude.map((id, index) => {
    const isEnabled = enabledSet.has(id);
    const rank = userRankMap.get(id) ?? defaultRankMap.get(id) ?? index + 1;

    return {
      id,
      enabled: isEnabled,
      rank,
    };
  });

  // Sort by rank, then by enabled status (enabled first)
  config.sort((a, b) => {
    if (a.rank !== b.rank) return a.rank - b.rank;
    return a.enabled === b.enabled ? 0 : a.enabled ? -1 : 1;
  });

  return createMcpElements(config);
}

import { useState, useMemo, useCallback, useEffect } from 'react';
import {
  RankedMCPSelection,
  AgentType,
  MCPPermission,
  MCPSelectionPermission,
  EffectiveMCPConfiguration,
  RankableElement,
  ToolSelectionsMap,
} from '@src/types/chat';
import {
  createMcpElementsFromEffectiveConfig,
  baseMcpElements,
} from '@src/utils/mcpElements';
import {
  getMCPPermissions,
  getMCPSelectionPermissions,
  getEffectiveMCPConfiguration,
} from '@src/services/chatService';

interface UseMCPSelectionOptions {
  pageType: string;
  agentType: AgentType;
  agentName?: string;
  isDataAgentLocked?: boolean;
}

export function useMCPSelection({
  pageType,
  agentType,
  agentName: agentNameProp,
  isDataAgentLocked = false,
}: UseMCPSelectionOptions) {
  // State for initial elements - populated from backend
  const [initialElements, setInitialElements] = useState<RankableElement[]>([]);
  const [defaultElementIds, setDefaultElementIds] = useState<string[]>([]);

  // State for MCP selection - initialize empty, will be populated from backend
  const [mcpSelection, setMcpSelection] = useState<RankedMCPSelection[]>([]);

  // State for tool selections (server name -> selected tool names, null means all tools)
  const [toolSelections, setToolSelections] = useState<ToolSelectionsMap>({});

  // State for permissions and locks
  const [mcpPermissions, setMcpPermissions] = useState<MCPPermission | null>(
    null,
  );
  const [mcpSelectionPermissions, setMcpSelectionPermissions] =
    useState<MCPSelectionPermission | null>(null);
  const [effectiveConfiguration, setEffectiveConfiguration] =
    useState<EffectiveMCPConfiguration | null>(null);
  const [permissionsLoading, setPermissionsLoading] = useState(true);
  const [permissionsError, setPermissionsError] = useState<string | null>(null);

  // Convert AgentType to backend API format (snake_case)
  const agentName = useMemo(() => {
    if (agentNameProp) return agentNameProp;
    const typeMap: Record<string, string> = {
      'Insights Lab': 'insights_generation',
      'Insights powered by Data Agent': 'insights_data_agent',
      MarketMuse: 'marketmuse',
      'Geo POI': 'geo_poi',
      Enigma: 'country_insights',
      Finsight: 'finsight',
      StatSig: 'statsig',
      Cortana: 'cortana',
    };
    return typeMap[agentType] || agentType.toLowerCase().replace(/\s+/g, '_');
  }, [agentNameProp, agentType]);

  // Load permissions and effective configuration on mount and when agentType changes
  useEffect(() => {
    const loadPermissionsAndConfig = async () => {
      setPermissionsLoading(true);
      setPermissionsError(null);

      try {
        // Load all backend data in parallel
        const [permissions, selectionPermissions, effectiveConfig] =
          await Promise.all([
            getMCPPermissions(),
            getMCPSelectionPermissions(agentName),
            getEffectiveMCPConfiguration(agentName),
          ]);

        setMcpPermissions(permissions);
        setMcpSelectionPermissions(selectionPermissions);

        // Log initial load to debug lock state persistence
        console.log('[useMCPSelection] Initial load - effectiveConfig:', {
          agentName,
          isLocked: effectiveConfig?.effective_mcp_configuration?.is_locked,
          lockedBy: effectiveConfig?.effective_mcp_configuration?.locked_by,
          lockedAt: effectiveConfig?.effective_mcp_configuration?.locked_at,
          hasMcpServers:
            !!effectiveConfig?.effective_mcp_configuration?.mcp_servers,
          mcpServersLength:
            effectiveConfig?.effective_mcp_configuration?.mcp_servers?.length,
          userCanChange: effectiveConfig?.user_can_change,
        });

        // Handle backend inconsistencies on initial load:
        // The key indicator is locked_by - if it doesn't exist, it's not locked
        if (effectiveConfig?.effective_mcp_configuration) {
          const mcpConfig = effectiveConfig.effective_mcp_configuration;
          // If locked_by exists but is_locked=false, backend inconsistency - set to true
          if (mcpConfig.locked_by && !mcpConfig.is_locked) {
            console.warn(
              '[useMCPSelection] Initial load - Backend returned locked_by but is_locked=false. Fixing...',
            );
            mcpConfig.is_locked = true;
          }
          // Only apply locked_by check for Insights Lab which uses user-specific locks
          // Other agents (like Data Agent) may have system locks without locked_by
          if (
            agentName === 'insights_generation' &&
            !mcpConfig.locked_by &&
            mcpConfig.is_locked
          ) {
            console.warn(
              '[useMCPSelection] Initial load - Insights Lab: is_locked=true but no locked_by. Fixing...',
            );
            mcpConfig.is_locked = false;
          }
          // If no locked_by and is_locked=false, that's correct - do nothing
        }

        setEffectiveConfiguration(effectiveConfig);

        const ec = effectiveConfig?.effective_mcp_configuration;

        // Handle Data Agents: create locked empty configuration if backend doesn't provide one
        if (
          isDataAgentLocked &&
          (!ec ||
            !ec.mcp_servers_default ||
            ec.mcp_servers_default.length === 0)
        ) {
          console.log(
            `[useMCPSelection] Data Agent detected with no backend config. Creating locked empty configuration for ${agentName}`,
          );

          // Get all available MCP server IDs, excluding PDW Redshift
          const allServerIds = baseMcpElements
            .filter((base) => base.id !== 'pdw-redshift')
            .map((base) => base.id);

          // Create elements from all available MCP servers (except PDW Redshift), all disabled
          const allServerElements: RankableElement[] = baseMcpElements
            .filter((base) => base.id !== 'pdw-redshift')
            .map((base, index) => ({
              id: base.id,
              name: base.name,
              icon: base.icon,
              description: base.description,
              enabled: false, // All disabled for Data Agents
              rank: index + 1,
              hasAuth: base.hasAuth,
            }));

          setInitialElements(allServerElements);
          setDefaultElementIds(allServerIds); // All servers as defaults (but none enabled)
          setMcpSelection([]); // Empty selection
          setToolSelections({}); // Empty tool selections

          // Create a synthetic locked configuration
          const syntheticConfig: EffectiveMCPConfiguration = {
            agent_name: agentName,
            effective_mcp_configuration: {
              mcp_servers_default: allServerIds, // All servers listed as defaults (excluding PDW Redshift)
              mcp_ranking_default: allServerIds.map((id, index) => ({
                id,
                rank: index + 1,
              })),
              mcp_servers: [], // No enabled servers
              mcp_ranking: [],
              tool_selections: {},
              tool_selections_default: {},
              is_locked: true, // Lock the configuration
              user_selectable: false,
            },
            user_can_change: false, // User cannot change Data Agent configuration
            message: 'Data Agent MCP configuration is locked',
          };
          setEffectiveConfiguration(syntheticConfig);

          console.log(
            `[useMCPSelection] Created locked empty configuration for Data Agent ${agentName} with ${allServerIds.length} servers shown as disabled (PDW Redshift excluded)`,
          );
          setPermissionsLoading(false);
          return; // Skip the rest of the configuration loading
        }

        // Backend MUST provide default configuration for non-Data Agents
        if (
          !ec ||
          !ec.mcp_servers_default ||
          ec.mcp_servers_default.length === 0
        ) {
          throw new Error(
            `Backend did not provide default MCP configuration for agent: ${agentName}. ` +
              `Please ensure the backend has default MCP servers configured.`,
          );
        }

        // Build initial elements from backend defaults (includes all servers for UI)
        const elements = createMcpElementsFromEffectiveConfig(ec, true);
        setInitialElements(elements);

        // Set default element IDs (enabled by default)
        const defaultIds = ec.mcp_servers_default;
        setDefaultElementIds(defaultIds);

        // Determine current selection: use user settings if available, otherwise use defaults
        const hasUserSettings = ec.mcp_servers && ec.mcp_servers.length > 0;

        if (hasUserSettings) {
          // User has custom settings - use them
          const ranking: Array<{ id: string; rank: number }> =
            ec.mcp_ranking && ec.mcp_ranking.length > 0
              ? ec.mcp_ranking
              : ec.mcp_servers!.map((id, index) => ({ id, rank: index + 1 }));

          setMcpSelection(ranking);
          setToolSelections(ec.tool_selections || {});

          console.log(
            `[useMCPSelection] Loaded user settings for ${agentName}:`,
            {
              servers: ec.mcp_servers,
              ranking,
              toolSelections: ec.tool_selections,
            },
          );
        } else {
          // No user settings - use backend defaults
          const defaultRanking: Array<{ id: string; rank: number }> =
            ec.mcp_ranking_default && ec.mcp_ranking_default.length > 0
              ? ec.mcp_ranking_default
              : defaultIds.map((id, index) => ({ id, rank: index + 1 }));

          setMcpSelection(defaultRanking);
          setToolSelections(ec.tool_selections_default || {});

          console.log(
            `[useMCPSelection] Using backend defaults for ${agentName}:`,
            {
              servers: defaultIds,
              ranking: defaultRanking,
              toolSelections: ec.tool_selections_default,
            },
          );
        }
      } catch (error) {
        console.error(
          '[useMCPSelection] Error loading MCP configuration from backend:',
          error,
        );

        // Set error state - no fallback to frontend defaults
        setPermissionsError(
          error instanceof Error
            ? error.message
            : 'Failed to load MCP configuration from backend. Please refresh the page.',
        );

        // Set empty state - require backend configuration
        setInitialElements([]);
        setDefaultElementIds([]);
        setMcpSelection([]);
        setToolSelections({});
      } finally {
        setPermissionsLoading(false);
      }
    };

    loadPermissionsAndConfig();
  }, [agentName]);

  // Handler for element changes - respects locks and permissions
  const handleElementsChange = useCallback(
    (elements: any[]) => {
      // If configuration is locked, prevent changes unless user is admin
      if (
        effectiveConfiguration?.effective_mcp_configuration?.is_locked &&
        !effectiveConfiguration.user_can_change
      ) {
        console.warn('Cannot change MCP selection: Configuration is locked');
        return;
      }

      // Filter elements based on permissions
      const permittedElements = elements.filter((el) => {
        if (!mcpPermissions?.can_access_servers) return true; // If no permissions data, allow all
        return mcpPermissions.can_access_servers[el.id] !== false;
      });

      const enabledWithRanking = permittedElements
        .filter((el) => el.enabled)
        .map((el) => ({ id: el.id, rank: el.rank }));
      setMcpSelection(enabledWithRanking);
      console.log(`${pageType} MCP elements updated:`, elements);
      console.log(
        'Enabled MCP IDs with ranking (after permission filter):',
        enabledWithRanking,
      );
    },
    [pageType, effectiveConfiguration, mcpPermissions],
  );

  // Handler for tool selections changes - respects locks
  const handleToolSelectionsChange = useCallback(
    (selections: ToolSelectionsMap) => {
      // If configuration is locked, prevent changes unless user is admin
      if (
        effectiveConfiguration?.effective_mcp_configuration?.is_locked &&
        !effectiveConfiguration.user_can_change
      ) {
        console.warn('Cannot change tool selections: Configuration is locked');
        return;
      }

      setToolSelections(selections);
      console.log(`${pageType} Tool selections updated:`, selections);
    },
    [pageType, effectiveConfiguration],
  );

  // Computed values for easy consumption
  const enabledMcpIds = useMemo(
    () => mcpSelection.map((mcp) => mcp.id),
    [mcpSelection],
  );

  // Check if user can modify MCP selection
  const canModifySelection = useMemo(() => {
    if (permissionsLoading) return false;
    if (effectiveConfiguration?.effective_mcp_configuration?.is_locked) {
      return effectiveConfiguration.user_can_change;
    }
    return true; // If not locked, user can modify
  }, [effectiveConfiguration, permissionsLoading]);

  // Get servers that user has no permission to access
  const deniedServers = useMemo(() => {
    if (!mcpPermissions?.can_access_servers) return [];
    return Object.entries(mcpPermissions.can_access_servers)
      .filter(([_, canAccess]) => !canAccess)
      .map(([serverId]) => serverId);
  }, [mcpPermissions]);

  // Refresh permissions and configuration
  const refreshPermissions = useCallback(async () => {
    setPermissionsLoading(true);
    try {
      const [permissions, selectionPermissions, effectiveConfig] =
        await Promise.all([
          getMCPPermissions(),
          getMCPSelectionPermissions(agentName),
          getEffectiveMCPConfiguration(agentName),
        ]);

      console.log('[useMCPSelection] refreshPermissions - API responses:', {
        permissions: !!permissions,
        selectionPermissions: !!selectionPermissions,
        effectiveConfig: !!effectiveConfig,
        effectiveConfigIsLocked:
          effectiveConfig?.effective_mcp_configuration?.is_locked,
        effectiveConfigLockedBy:
          effectiveConfig?.effective_mcp_configuration?.locked_by,
        effectiveConfigLockedAt:
          effectiveConfig?.effective_mcp_configuration?.locked_at,
        hasUserMcpServers:
          !!effectiveConfig?.effective_mcp_configuration?.mcp_servers,
        mcpServersLength:
          effectiveConfig?.effective_mcp_configuration?.mcp_servers?.length,
        userCanChange: effectiveConfig?.user_can_change,
        effectiveConfigFull: effectiveConfig,
      });

      setMcpPermissions(permissions);
      setMcpSelectionPermissions(selectionPermissions);

      if (!effectiveConfig) {
        console.error(
          '[useMCPSelection] effectiveConfig is null! Cannot update state.',
        );
        setPermissionsError('Failed to fetch effective configuration');
        return;
      }

      // Handle backend inconsistencies:
      // The key indicator is locked_by - if it doesn't exist, it's not locked
      // Only apply workaround if locked_by exists but is_locked is false
      const mcpConfig = effectiveConfig.effective_mcp_configuration;
      if (mcpConfig) {
        // If locked_by exists but is_locked=false, backend inconsistency - set to true
        if (mcpConfig.locked_by && !mcpConfig.is_locked) {
          console.warn(
            '[useMCPSelection] Backend returned locked_by but is_locked=false. Fixing...',
          );
          mcpConfig.is_locked = true;
        }
        // Only apply locked_by check for Insights Lab which uses user-specific locks
        // Other agents (like Data Agent) may have system locks without locked_by
        if (
          agentName === 'insights_generation' &&
          !mcpConfig.locked_by &&
          mcpConfig.is_locked
        ) {
          console.warn(
            '[useMCPSelection] refreshPermissions - Insights Lab: is_locked=true but no locked_by. Fixing...',
          );
          mcpConfig.is_locked = false;
        }
        // If no locked_by and is_locked=false, that's correct - do nothing
      }

      console.log('[useMCPSelection] Setting effectiveConfiguration:', {
        isLocked: effectiveConfig.effective_mcp_configuration?.is_locked,
        lockedBy: effectiveConfig.effective_mcp_configuration?.locked_by,
        lockedAt: effectiveConfig.effective_mcp_configuration?.locked_at,
        agentName,
        fullConfig: effectiveConfig,
      });

      // Force state update with a new object reference to ensure React detects the change
      // Deep clone to ensure React sees it as a new object
      const newConfig: typeof effectiveConfig =
        effectiveConfig.effective_mcp_configuration
          ? {
              ...effectiveConfig,
              effective_mcp_configuration: {
                ...effectiveConfig.effective_mcp_configuration,
              },
            }
          : effectiveConfig;

      setEffectiveConfiguration(newConfig);

      console.log(
        '[useMCPSelection] State updated - effectiveConfiguration set to:',
        {
          isLocked: newConfig.effective_mcp_configuration?.is_locked,
          lockedBy: newConfig.effective_mcp_configuration?.locked_by,
          configRef: newConfig,
        },
      );

      const ec = effectiveConfig?.effective_mcp_configuration;
      if (!ec || !ec.mcp_servers_default) {
        throw new Error('Backend did not provide MCP configuration');
      }

      // Rebuild initial elements from backend
      const elements = createMcpElementsFromEffectiveConfig(ec, true);
      setInitialElements(elements);
      setDefaultElementIds(ec.mcp_servers_default);

      // Update current selection
      const hasUserSettings = ec.mcp_servers && ec.mcp_servers.length > 0;
      if (hasUserSettings) {
        const ranking =
          ec.mcp_ranking && ec.mcp_ranking.length > 0
            ? ec.mcp_ranking
            : ec.mcp_servers!.map((id, index) => ({ id, rank: index + 1 }));
        setMcpSelection(ranking);
        setToolSelections(ec.tool_selections || {});
      } else {
        const defaultRanking =
          ec.mcp_ranking_default && ec.mcp_ranking_default.length > 0
            ? ec.mcp_ranking_default
            : ec.mcp_servers_default.map((id, index) => ({
                id,
                rank: index + 1,
              }));
        setMcpSelection(defaultRanking);
        setToolSelections(ec.tool_selections_default || {});
      }

      setPermissionsError(null);
      console.log('[useMCPSelection] Permissions and configuration refreshed');
    } catch (error) {
      console.error(
        '[useMCPSelection] Error refreshing MCP permissions:',
        error,
      );
      setPermissionsError(
        error instanceof Error
          ? error.message
          : 'Failed to refresh permissions',
      );
    } finally {
      setPermissionsLoading(false);
    }
  }, [agentName]);

  return {
    // MCP selection state
    mcpSelection,
    toolSelections,
    initialElements, // Now populated from backend via state
    defaultElementIds, // Now populated from backend via state
    enabledMcpIds,

    // Permission and lock state
    mcpPermissions,
    mcpSelectionPermissions,
    effectiveConfiguration,
    permissionsLoading,
    permissionsError,
    canModifySelection,
    deniedServers,

    // Handlers
    handleElementsChange,
    handleToolSelectionsChange,
    refreshPermissions,

    // For RightSidebar props (enhanced with permissions)
    rightSidebarProps: {
      initialElements,
      onElementsChange: handleElementsChange,
      onToolSelectionsChange: handleToolSelectionsChange,
      defaultElementIds,
      mcpPermissions,
      effectiveConfiguration,
      canModifySelection,
      deniedServers,
      permissionsLoading,
      agentName,
      refreshPermissions,
    },

    // For ChatBox/sendMessage
    mcpSelectionForChat: enabledMcpIds,
    mcpRankingForChat: mcpSelection,
    toolSelectionsForChat: useMemo(() => {
      // Build tool selections for all enabled servers
      // Note: null value for a server means "all tools from that server"
      const filtered: ToolSelectionsMap = {};

      // Safety check: ensure toolSelections is an object, not an array
      const safeToolSelections =
        toolSelections &&
        typeof toolSelections === 'object' &&
        !Array.isArray(toolSelections)
          ? toolSelections
          : {};

      // Include all enabled servers in tool_selections
      // Backend treats missing servers as "deactivated", so we must include all enabled ones
      enabledMcpIds.forEach((serverId) => {
        if (serverId in safeToolSelections) {
          // Use existing selection (could be null, [], or tool list)
          filtered[serverId] = safeToolSelections[serverId];
        } else {
          // Server enabled but not in toolSelections - use null (all tools)
          filtered[serverId] = null;
        }
      });
      return filtered;
    }, [toolSelections, enabledMcpIds]),
  };
}

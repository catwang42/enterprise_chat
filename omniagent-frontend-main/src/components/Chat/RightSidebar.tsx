'use client';

import { useState, useEffect, useMemo } from 'react';
import {
  HiOutlineChevronDown,
  HiOutlineChevronUp,
  HiRefresh,
  HiOutlineCog,
  HiOutlineViewList,
  HiCheck,
  HiLockClosed,
  HiExclamationCircle,
} from 'react-icons/hi';
import { IoLockClosed, IoLockOpen } from 'react-icons/io5';
import { FaGripVertical } from 'react-icons/fa';
import {
  RankableElement,
  MCPPermission,
  EffectiveMCPConfiguration,
  ToolSelectionsMap,
} from '@src/types/chat';
import {
  createMcpElements,
  baseMcpElements,
  serverRequiresAuth,
} from '@src/utils/mcpElements';
import { getBaseUrl } from '@src/helpers/utilsHelper';
import {
  startGleanOAuthPopup,
  checkGleanConnection,
} from '@src/utils/gleanOAuth';
import { Badge, Tooltip } from '@duxton-web/ui';
import { useMCPAuthentication } from '@src/hooks/useMCPAuthentication';
import {
  saveUserMCPPreferences,
  unlockUserMCPPreferences,
} from '@src/services/mcpUserLockService';
import SkillsButton from '@src/components/SkillsButton';

/** Backend may send null per-server entries in tool_selections maps. */
function normalizeToolList(tools: string[] | null | undefined): string[] {
  return Array.isArray(tools) ? tools : [];
}

interface RightSidebarProps {
  onElementsChange?: (elements: RankableElement[]) => void;
  onToolSelectionsChange?: (toolSelections: ToolSelectionsMap) => void;
  initialElements?: RankableElement[];
  defaultElementIds?: string[]; // IDs of elements that are project defaults for this tile
  // New permission and lock props
  mcpPermissions?: MCPPermission | null;
  effectiveConfiguration?: EffectiveMCPConfiguration | null;
  canModifySelection?: boolean;
  deniedServers?: string[];
  permissionsLoading?: boolean;
  agentName?: string; // Agent name for admin lock functionality
  refreshPermissions?: () => Promise<void>; // Function to refresh MCP permissions and configuration
  isDataAgentLocked?: boolean; // Whether the data agent is locked (for display purposes)
}

interface MCPToolParameters {
  properties: Record<string, any>;
  required: string[];
}

interface MCPToolInfo {
  name: string;
  description: string;
  parameters: MCPToolParameters;
}

interface MCPServerStatus {
  server_name: string;
  available: boolean;
  error_message?: string;
  tools?: MCPToolInfo[] | null;
}

interface MCPAvailabilityResponse {
  servers: MCPServerStatus[];
}

// Enhanced interface to store both availability and error information
interface ServerStatusInfo {
  available: boolean;
  error_message?: string;
  tools?: MCPToolInfo[] | null;
}

export default function RightSidebar({
  onElementsChange,
  onToolSelectionsChange,
  initialElements = [], // Now populated from backend via useMCPSelection hook
  defaultElementIds = [], // Now populated from backend via useMCPSelection hook
  // New permission and lock props
  mcpPermissions = null,
  effectiveConfiguration = null,
  canModifySelection = true,
  deniedServers = [],
  permissionsLoading = false,
  agentName,
  refreshPermissions,
  isDataAgentLocked,
}: RightSidebarProps) {
  const [elements, setElements] = useState<RankableElement[]>(initialElements);
  const [collapsed, setCollapsed] = useState(true);
  const [draggedElement, setDraggedElement] = useState<string | null>(null);
  const [dragOverIndex, setDragOverIndex] = useState<number | null>(null);
  const [serverStatus, setServerStatus] = useState<
    Record<string, ServerStatusInfo>
  >({});
  const [checking, setChecking] = useState(false);
  const [lastChecked, setLastChecked] = useState<Date | null>(null);
  const [expandedTools, setExpandedTools] = useState<Record<string, boolean>>(
    {},
  );
  const [toolSelections, setToolSelections] = useState<ToolSelectionsMap>({});

  // New state for tool active status (no ordering needed)
  const [toolActiveStatus, setToolActiveStatus] = useState<
    Record<string, Record<string, boolean>>
  >({});

  // Admin lock state management (following ModelSelector pattern)
  const [isAdmin, setIsAdmin] = useState(false);
  const [isLockingMCP, setIsLockingMCP] = useState(false);

  // Glean OAuth connection state
  const [gleanConnected, setGleanConnected] = useState(false);
  const [gleanConnecting, setGleanConnecting] = useState(false);

  // MCP OAuth connection state (multi-server)
  const {
    connections,
    getStatus: getMCPStatus,
    connect: connectMCP,
    disconnect: disconnectMCP,
    checkStatus: checkMCPStatus,
    checkAllStatus: checkAllMCPStatus,
    isConnecting: isMCPConnecting,
  } = useMCPAuthentication();

  // Debug: Log when effectiveConfiguration prop changes
  useEffect(() => {
    console.log('[RightSidebar] effectiveConfiguration prop changed:', {
      isLocked: effectiveConfiguration?.effective_mcp_configuration?.is_locked,
      lockedBy: effectiveConfiguration?.effective_mcp_configuration?.locked_by,
      agentName,
    });
  }, [effectiveConfiguration, agentName]);

  // Apply locked configuration to elements when effectiveConfiguration changes
  useEffect(() => {
    if (effectiveConfiguration?.effective_mcp_configuration?.is_locked) {
      const ec = effectiveConfiguration.effective_mcp_configuration;

      // Build from defaults + non-default config with ordering rules:
      // 1) Enabled MCPs (intersection with defaults) ordered by non-default ranking (mcp_ranking)
      // 2) Remaining default MCPs ordered by default ranking (mcp_ranking_default)
      // 3) Ranks are continuous (enabled ranks first, then defaults continue)
      const defaultOrderFromRanking = (ec.mcp_ranking_default || [])
        .map((r: any) => r?.id)
        .filter(Boolean) as string[];
      const baseDefaultServers: string[] =
        defaultOrderFromRanking.length > 0
          ? defaultOrderFromRanking
          : ((ec.mcp_servers_default || []) as string[]);
      // Include available_servers (YAML pool) so newly added MCPs always appear
      const availableServers = ec.available_servers || [];
      const seenIds = new Set(baseDefaultServers);
      const extraAvailable = availableServers.filter((id) => !seenIds.has(id));
      const defaultServers = [...baseDefaultServers, ...extraAvailable];

      // Non-default (settings) enabled list
      const enabledFromSettings = new Set<string>(
        (ec.mcp_servers || []) as string[],
      );
      // Only consider servers that are in the full available pool
      const enabledInDefaults = new Set(
        [...enabledFromSettings].filter((id) => defaultServers.includes(id)),
      );

      // Order enabled list using non-default ranking when available
      const nonDefaultRankMap = new Map<string, number>();
      (ec.mcp_ranking || []).forEach((item: any) => {
        if (item?.id && typeof item.rank === 'number')
          nonDefaultRankMap.set(item.id, item.rank);
      });
      const defaultRankMap = new Map<string, number>();
      (ec.mcp_ranking_default || []).forEach((item: any) => {
        if (item?.id && typeof item.rank === 'number')
          defaultRankMap.set(item.id, item.rank);
      });

      // Enabled ordered: sort by provided non-default ranking, fall back to default order if missing
      const enabledOrdered = [...enabledInDefaults].sort((a, b) => {
        const ra = nonDefaultRankMap.has(a)
          ? nonDefaultRankMap.get(a)!
          : Number.MAX_SAFE_INTEGER;
        const rb = nonDefaultRankMap.has(b)
          ? nonDefaultRankMap.get(b)!
          : Number.MAX_SAFE_INTEGER;
        if (ra !== rb) return ra - rb;
        // fallback by default order index
        return defaultServers.indexOf(a) - defaultServers.indexOf(b);
      });

      // Remaining defaults (not enabled)
      const remainingDefaults = defaultServers.filter(
        (id) => !enabledInDefaults.has(id),
      );
      // Order remaining by default ranking (or the sequence in defaultServers)
      const remainingOrdered = [...remainingDefaults].sort((a, b) => {
        const ra = defaultRankMap.has(a)
          ? defaultRankMap.get(a)!
          : defaultServers.indexOf(a) + 1;
        const rb = defaultRankMap.has(b)
          ? defaultRankMap.get(b)!
          : defaultServers.indexOf(b) + 1;
        if (ra !== rb) return ra - rb;
        return defaultServers.indexOf(a) - defaultServers.indexOf(b);
      });

      // Merge lists and assign continuous ranks
      const finalOrder = [...enabledOrdered, ...remainingOrdered];
      const baseById = new Map(baseMcpElements.map((b) => [b.id, b]));
      const currentById = new Map(initialElements.map((e) => [e.id, e]));
      const updatedElements = finalOrder
        .map((id, index) => {
          const base = baseById.get(id);
          if (!base) return null as any;
          const existing = currentById.get(id);
          return {
            ...(existing || base),
            enabled: enabledInDefaults.has(id),
            rank: index + 1,
          };
        })
        .filter(Boolean);

      setElements(updatedElements);

      // Merge tool selections: start from defaults then override with configured selections
      // Note: null value for a server means "all tools available"
      const mergedToolSelections: ToolSelectionsMap = {};
      const defaults = ec.tool_selections_default || {};
      const overrides = ec.tool_selections || {};
      const defaultSet = new Set(defaultServers);
      // Only keep entries for servers present in default list
      Object.entries(defaults).forEach(([serverId, tools]) => {
        if (defaultSet.has(serverId)) mergedToolSelections[serverId] = tools; // tools can be null
      });
      Object.entries(overrides).forEach(([serverId, tools]) => {
        if (defaultSet.has(serverId)) mergedToolSelections[serverId] = tools; // tools can be null
      });
      setToolSelections(mergedToolSelections);

      // Active status: mark selected tools as active for all servers; others default inactive
      const newToolActiveStatus: Record<string, Record<string, boolean>> = {};
      Object.entries(mergedToolSelections).forEach(([serverId, tools]) => {
        newToolActiveStatus[serverId] = {};
        normalizeToolList(tools).forEach((toolName) => {
          newToolActiveStatus[serverId][toolName] = true;
        });
      });
      setToolActiveStatus(newToolActiveStatus);
    }
  }, [effectiveConfiguration, initialElements]);

  // When not locked, reflect updates from initialElements (derived compared list)
  useEffect(() => {
    const isLocked =
      effectiveConfiguration?.effective_mcp_configuration?.is_locked;
    if (!isLocked) {
      // Build with ordering rules for unlocked view as well:
      // Enabled MCPs first by non-default ranking, then remaining defaults by default ranking, continuous ranks
      const ec = effectiveConfiguration?.effective_mcp_configuration;
      const defaultOrderFromRanking = (ec?.mcp_ranking_default || [])
        .map((r: any) => r?.id)
        .filter(Boolean) as string[];
      const baseDefaultServers: string[] =
        defaultOrderFromRanking.length > 0
          ? defaultOrderFromRanking
          : ((ec?.mcp_servers_default || []) as string[]);
      // Include available_servers (YAML pool) so newly added MCPs always appear
      const availableServers = ec?.available_servers || [];
      const seenIds = new Set(baseDefaultServers);
      const extraAvailable = availableServers.filter((id) => !seenIds.has(id));
      const defaultServers = [...baseDefaultServers, ...extraAvailable];

      const enabledFromSettings = new Set<string>(
        (ec?.mcp_servers || []) as string[],
      );
      const enabledInDefaults = new Set(
        [...enabledFromSettings].filter((id) => defaultServers.includes(id)),
      );

      const nonDefaultRankMap = new Map<string, number>();
      (ec?.mcp_ranking || []).forEach((item: any) => {
        if (item?.id && typeof item.rank === 'number')
          nonDefaultRankMap.set(item.id, item.rank);
      });
      const defaultRankMap = new Map<string, number>();
      (ec?.mcp_ranking_default || []).forEach((item: any) => {
        if (item?.id && typeof item.rank === 'number')
          defaultRankMap.set(item.id, item.rank);
      });

      const enabledOrdered = [...enabledInDefaults].sort((a, b) => {
        const ra = nonDefaultRankMap.has(a)
          ? nonDefaultRankMap.get(a)!
          : Number.MAX_SAFE_INTEGER;
        const rb = nonDefaultRankMap.has(b)
          ? nonDefaultRankMap.get(b)!
          : Number.MAX_SAFE_INTEGER;
        if (ra !== rb) return ra - rb;
        return defaultServers.indexOf(a) - defaultServers.indexOf(b);
      });

      const remainingDefaults = defaultServers.filter(
        (id) => !enabledInDefaults.has(id),
      );
      const remainingOrdered = [...remainingDefaults].sort((a, b) => {
        const ra = defaultRankMap.has(a)
          ? defaultRankMap.get(a)!
          : defaultServers.indexOf(a) + 1;
        const rb = defaultRankMap.has(b)
          ? defaultRankMap.get(b)!
          : defaultServers.indexOf(b) + 1;
        if (ra !== rb) return ra - rb;
        return defaultServers.indexOf(a) - defaultServers.indexOf(b);
      });

      const finalOrder = [...enabledOrdered, ...remainingOrdered];

      const baseById = new Map(baseMcpElements.map((b) => [b.id, b]));
      const currentById = new Map(initialElements.map((e) => [e.id, e]));

      const updatedElements = finalOrder
        .map((id, index) => {
          const base = baseById.get(id);
          if (!base) return null as any;
          const existing = currentById.get(id);
          return {
            ...(existing || base),
            enabled: enabledInDefaults.has(id), // enable only configured among defaults
            rank: index + 1,
          };
        })
        .filter(Boolean);

      setElements(updatedElements);

      // Merge tool selections: defaults first, then configured
      const mergedToolSelections: ToolSelectionsMap = {};
      const defaults = ec?.tool_selections_default || {};
      const overrides = ec?.tool_selections || {};
      const defaultSet = new Set(defaultServers);
      Object.entries(defaults).forEach(([serverId, tools]) => {
        if (defaultSet.has(serverId) && tools !== null)
          mergedToolSelections[serverId] = tools;
      });
      Object.entries(overrides).forEach(([serverId, tools]) => {
        if (defaultSet.has(serverId) && tools !== null)
          mergedToolSelections[serverId] = tools;
      });
      setToolSelections(mergedToolSelections);

      // Active status: set selected tools active
      const newToolActiveStatus: Record<string, Record<string, boolean>> = {};
      Object.entries(mergedToolSelections).forEach(([serverId, tools]) => {
        newToolActiveStatus[serverId] = {};
        normalizeToolList(tools).forEach((toolName) => {
          newToolActiveStatus[serverId][toolName] = true;
        });
      });
      setToolActiveStatus(newToolActiveStatus);
    }
  }, [initialElements, effectiveConfiguration]);

  // Re-check availability when configuration or visible elements change
  useEffect(() => {
    // Trigger a fresh availability check whenever the effective configuration
    // or the elements list changes (e.g., when derived config adds servers like cortana)
    checkMCPAvailability();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [effectiveConfiguration, elements.map((e) => e.id).join('|')]);

  // Sort elements by enabled status first, then by rank
  // EXCEPT when configuration is locked - then preserve exact locked order
  const sortedElements = useMemo(() => {
    const isLocked =
      effectiveConfiguration?.effective_mcp_configuration?.is_locked;

    return [...elements].sort((a, b) => {
      if (isLocked) {
        // When locked, sort purely by rank to preserve locked order
        return a.rank - b.rank;
      }
      // When not locked, sort by enabled status first, then by rank
      if (a.enabled !== b.enabled) {
        return b.enabled ? 1 : -1;
      }
      return a.rank - b.rank;
    });
  }, [elements, effectiveConfiguration]);

  // Calculate unavailable selected MCPs for warning badge
  const unavailableSelectedMCPs = useMemo(() => {
    return elements.filter(
      (el) =>
        el.enabled && serverStatus[el.id] && !serverStatus[el.id].available,
    );
  }, [elements, serverStatus]);

  // Calculate total ghost tools (saved tools that no longer exist on the server)
  const { ghostToolsCount, ghostToolsByServer } = useMemo(() => {
    const byServer: { serverName: string; tools: string[] }[] = [];
    let count = 0;
    elements.forEach((el) => {
      const st = serverStatus[el.id];
      if (!st?.tools || !el.enabled) return;
      const available = new Set(st.tools.map((t) => t.name));
      const saved = toolSelections[el.id] || [];
      const ghosts = saved.filter((n) => !available.has(n));
      if (ghosts.length > 0) {
        byServer.push({ serverName: el.name, tools: ghosts });
        count += ghosts.length;
      }
    });
    return { ghostToolsCount: count, ghostToolsByServer: byServer };
  }, [elements, serverStatus, toolSelections]);

  useEffect(() => {
    onElementsChange?.(elements);
  }, [elements, onElementsChange]);

  useEffect(() => {
    onToolSelectionsChange?.(toolSelections);
  }, [toolSelections, onToolSelectionsChange]);

  // Check if user is admin for this agent (following ModelSelector pattern)
  const checkAdminStatus = async () => {
    if (!agentName || agentName === 'insights_generation') {
      setIsAdmin(false);
      return;
    }

    try {
      const response = await fetch(
        `${getBaseUrl()}/api/mcp/config/permissions/${agentName}`,
        {
          credentials: 'include',
        },
      );

      if (response.ok) {
        const permissions = await response.json();
        // User is admin if they can change MCP configuration
        setIsAdmin(permissions.can_change_mcp || false);
      }
    } catch (error) {
      console.error('Error checking MCP admin status:', error);
      setIsAdmin(false);
    }
  };

  // Lock MCP configuration for this agent
  const lockMCPConfiguration = async () => {
    console.log('🔒 lockMCPConfiguration called', {
      agentName,
      elementsLength: elements.length,
    });
    if (!agentName || !elements.length) {
      console.error(
        'Cannot lock MCP - missing agentName or no MCP servers selected',
        { agentName, elementsLength: elements.length },
      );
      return;
    }

    const enabledServers = elements
      .filter((el) => el.enabled)
      .map((el) => el.id);
    if (enabledServers.length === 0) {
      console.error('Cannot lock MCP - no servers enabled');
      return;
    }

    // Create ranking from enabled elements only, preserving UI order
    // Disabled MCPs should not be stored in the database or have a rank
    const enabledElements = elements.filter((el) => el.enabled);
    // Sort by original rank first to preserve UI order, then assign sequential ranks
    enabledElements.sort((a, b) => a.rank - b.rank);
    const mcpRanking = enabledElements.map((el, index) => ({
      id: el.id,
      rank: index + 1,
    }));

    // Filter tool selections to only include enabled servers and active tools
    // Note: null value for a server means "all tools from that server"
    const filteredToolSelections: ToolSelectionsMap = {};
    Object.entries(toolSelections).forEach(([serverId, tools]) => {
      if (enabledServers.includes(serverId)) {
        if (tools === null) {
          // Preserve null (means "all tools from this server")
          filteredToolSelections[serverId] = null;
        } else {
          // Only include tools that are active
          const activeStatus = toolActiveStatus[serverId] || {};
          const activeTools = normalizeToolList(tools).filter(
            (toolName) => activeStatus[toolName] !== false,
          );
          // Include empty array if all tools were deselected (explicit disable)
          filteredToolSelections[serverId] = activeTools;
        }
      }
    });

    // No tool rankings needed - removed ordering functionality

    console.log('🔒 Locking MCP configuration:', {
      agentName,
      servers: enabledServers,
      ranking: mcpRanking,
      toolSelections: filteredToolSelections,
    });

    setIsLockingMCP(true);
    try {
      const lockPayload = {
        mcp_servers: enabledServers,
        mcp_ranking: mcpRanking,
        // Always include tool_selections - backend handles null/empty correctly
        tool_selections: filteredToolSelections,
      };

      console.log('🔒 MCP Lock payload being sent:', lockPayload);

      // Use user-level service for Insights Lab, admin endpoints for other agents
      if (agentName === 'insights_generation') {
        console.log('🔒 Calling saveUserMCPPreferences for Insights Lab...', {
          agentName,
          lockPayload,
        });
        const result = await saveUserMCPPreferences(agentName, lockPayload);
        console.log('🔒 saveUserMCPPreferences response:', result);
        if (result.success) {
          console.log('✅ User MCP lock successful:', result);
          // Refresh the effective configuration to update lock status in UI
          if (refreshPermissions) {
            await refreshPermissions();
            console.log(
              '🔄 MCP permissions and configuration refreshed after lock',
            );
          }
        } else {
          console.error(
            '❌ Failed to lock user MCP configuration:',
            result.message,
          );
          alert(`Failed to lock MCP preferences: ${result.message}`);
        }
      } else {
        // Admin lock for other agents
        const response = await fetch(
          `${getBaseUrl()}/api/mcp/config/${agentName}`,
          {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'include',
            body: JSON.stringify(lockPayload),
          },
        );

        if (response.ok) {
          const result = await response.json();
          console.log('✅ Admin MCP lock successful:', result);

          // Refresh the effective configuration to update lock status in UI
          if (refreshPermissions) {
            await refreshPermissions();
            console.log(
              '🔄 MCP permissions and configuration refreshed after lock',
            );
          }
        } else {
          const errorData = await response
            .json()
            .catch(() => ({ detail: 'Unknown error' }));
          console.error(
            '❌ Failed to lock MCP configuration:',
            response.status,
            errorData,
          );
          alert(
            `Failed to lock MCP configuration: ${errorData.detail || 'Unknown error'}`,
          );
        }
      }
    } catch (error) {
      console.error('❌ Error locking MCP configuration:', error);
      alert(
        `Error locking MCP configuration: ${error instanceof Error ? error.message : 'Unknown error'}`,
      );
    } finally {
      setIsLockingMCP(false);
    }
  };

  // Unlock MCP configuration for this agent
  const unlockMCPConfiguration = async () => {
    console.log('🔓 unlockMCPConfiguration called', { agentName });
    if (!agentName) {
      console.warn('⚠️ Cannot unlock: agentName is missing');
      return;
    }

    setIsLockingMCP(true);
    try {
      // Use user-level service for Insights Lab, admin endpoints for other agents
      if (agentName === 'insights_generation') {
        console.log('🔓 Calling unlockUserMCPPreferences for Insights Lab...');
        const result = await unlockUserMCPPreferences(agentName);
        if (result.success) {
          console.log('✅ User MCP unlock successful:', result);
          // Refresh the effective configuration to update lock status in UI
          if (refreshPermissions) {
            await refreshPermissions();
            console.log(
              '🔄 MCP permissions and configuration refreshed after unlock',
            );
          }
        } else {
          console.error(
            '❌ Failed to unlock user MCP configuration:',
            result.message,
          );
          alert(`Failed to unlock MCP preferences: ${result.message}`);
        }
        setIsLockingMCP(false);
        return;
      }

      // Admin unlock for other agents
      const response = await fetch(
        `${getBaseUrl()}/api/mcp/config/${agentName}/unlock`,
        {
          method: 'POST',
          credentials: 'include',
        },
      );

      if (response.ok) {
        console.log('✅ MCP unlock successful');

        // Refresh the effective configuration to update lock status in UI
        if (refreshPermissions) {
          await refreshPermissions();
          console.log(
            '🔄 MCP permissions and configuration refreshed after unlock',
          );
        }
      } else {
        console.error('Failed to unlock MCP configuration');
        alert('Failed to unlock MCP configuration');
      }
    } catch (error) {
      console.error('Error unlocking MCP configuration:', error);
      alert(
        `Error unlocking MCP configuration: ${error instanceof Error ? error.message : 'Unknown error'}`,
      );
    } finally {
      setIsLockingMCP(false);
    }
  };

  // Check admin status when component mounts or agentName changes
  useEffect(() => {
    checkAdminStatus();
  }, [agentName]);

  // Check Glean connection status
  const checkGleanConnectionStatus = async () => {
    try {
      const status = await checkGleanConnection();
      setGleanConnected(status.connected);
    } catch (error) {
      console.error('Error checking Glean connection:', error);
      setGleanConnected(false);
    }
  };

  // Handle Glean connect button click
  const handleGleanConnect = async () => {
    setGleanConnecting(true);
    try {
      await startGleanOAuthPopup();

      // Wait for token to be stored in backend
      await new Promise((resolve) => setTimeout(resolve, 1000));

      // Verify connection status
      const status = await checkGleanConnection();
      setGleanConnected(status.connected);

      if (status.connected) {
        // Optimistically update UI
        setServerStatus((prev) => ({
          ...prev,
          glean: {
            available: true,
            error_message: undefined,
            tools: prev.glean?.tools || null,
          },
        }));

        // Refresh MCP availability to get actual tool information
        await checkMCPAvailability();
      }
    } catch (error) {
      console.error('Glean connection failed:', error);
      if (error instanceof Error && !error.message.includes('cancelled')) {
        alert(`Failed to connect to Glean: ${error.message}`);
      }
      setGleanConnected(false);
    } finally {
      setGleanConnecting(false);
    }
  };

  // Check MCP connections (auth-required only) and availability on component mount
  useEffect(() => {
    checkGleanConnectionStatus();
    const authRequiredServers = elements
      .map((el) => el.id)
      .filter((id) => serverRequiresAuth(id));
    if (authRequiredServers.length > 0) {
      checkAllMCPStatus(authRequiredServers);
    }
    checkMCPAvailability();
  }, []);

  // Periodic check for MCP availability to detect auth errors (every 2 minutes)
  useEffect(() => {
    const POLLING_INTERVAL = 2 * 60 * 1000; // 2 minutes

    const intervalId = setInterval(() => {
      console.log('🔄 Periodic MCP availability check...');
      checkMCPAvailability();
    }, POLLING_INTERVAL);

    // Cleanup on unmount
    return () => clearInterval(intervalId);
  }, []);

  // Check MCP availability when page becomes visible again
  // This helps detect auth errors after frontend changes or when users return to the tab
  useEffect(() => {
    const handleVisibilityChange = () => {
      if (document.visibilityState === 'visible') {
        console.log('🔄 Page became visible, checking MCP availability...');
        checkMCPAvailability();
        // Also re-check Glean connection status
        checkGleanConnectionStatus();
        // Also re-check MCP connections (auth-required only)
        const authRequiredServers = elements
          .map((el) => el.id)
          .filter((id) => serverRequiresAuth(id));
        if (authRequiredServers.length > 0) {
          checkAllMCPStatus(authRequiredServers);
        }
      }
    };

    document.addEventListener('visibilitychange', handleVisibilityChange);

    // Listen for Glean connection refresh events (triggered from other components like WelcomeScreen)
    const handleGleanRefresh = () => {
      console.log(
        '🔄 Glean refresh event received, checking connection status...',
      );
      checkGleanConnectionStatus();
      checkMCPAvailability();
    };
    window.addEventListener('glean-connection-refresh', handleGleanRefresh);

    // Cleanup on unmount
    return () => {
      document.removeEventListener('visibilitychange', handleVisibilityChange);
      window.removeEventListener(
        'glean-connection-refresh',
        handleGleanRefresh,
      );
    };
  }, [effectiveConfiguration, elements.map((e) => e.id).join('|')]);

  const checkMCPAvailability = async () => {
    setChecking(true);
    try {
      // Get default servers from backend configuration
      // Fallback chain: mcp_servers_default -> derive from mcp_ranking_default -> mcp_servers
      const ec = effectiveConfiguration?.effective_mcp_configuration;
      const serversFromDefault = ec?.mcp_servers_default || [];
      const serversFromRanking = (ec?.mcp_ranking_default || [])
        .map((r: any) => r?.id)
        .filter(Boolean) as string[];
      const serversFromConfig = ec?.mcp_servers || [];

      // Include available_servers (YAML pool) to cover newly added MCPs
      const serversFromAvailable = ec?.available_servers || [];
      const baseMcpServers =
        serversFromDefault.length > 0
          ? serversFromDefault
          : serversFromRanking.length > 0
            ? serversFromRanking
            : serversFromConfig;
      const mcpServers = [
        ...new Set([...baseMcpServers, ...serversFromAvailable]),
      ];

      // Skip if no servers configured anywhere
      if (mcpServers.length === 0) {
        console.warn(
          '⚠️ Cannot check MCP availability: No servers configured. ' +
            'Please ensure backend is properly configured for this agent.',
        );
        setChecking(false);
        return;
      }

      console.log('🔎 Checking MCP availability for servers:', mcpServers);

      const response = await fetch(`${getBaseUrl()}/api/mcp/availability`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        credentials: 'include', // Include cookies for authentication
        body: JSON.stringify({
          mcp_servers: mcpServers,
        }),
      });

      if (!response.ok) {
        throw new Error(`HTTP ${response.status}: ${response.statusText}`);
      }

      const data: MCPAvailabilityResponse = await response.json();

      // Update server status with availability, error information, and tools
      // IMPORTANT: Merge with existing status instead of replacing
      // This preserves optimistic updates (green status after auth)
      setServerStatus((prevStatus) => {
        const newServerStatus: Record<string, ServerStatusInfo> = {
          ...prevStatus,
        };

        (data.servers ?? []).forEach((server) => {
          const prevServerStatus = prevStatus[server.server_name];

          // If server was optimistically marked as available (green after auth)
          // and backend now says it's unavailable, keep the optimistic status
          // This handles cases where backend MCP server needs time to initialize
          if (
            prevServerStatus?.available === true &&
            prevServerStatus?.tools === null &&
            !server.available
          ) {
            // Keep the optimistic status, skip updating this server
            // Don't update newServerStatus for this server
          } else {
            // Update with backend response
            newServerStatus[server.server_name] = {
              available: server.available,
              error_message: server.error_message,
              tools: server.tools,
            };
          }

          // Reset connection state for any auth-required server that becomes unavailable
          // This ensures the Connect button appears when auth expires, regardless of error message
          if (!server.available && serverRequiresAuth(server.server_name)) {
            // For Glean, also update the dedicated gleanConnected state
            if (server.server_name === 'glean') {
              setGleanConnected(false);
            }
            // For all auth-required servers (including Atlassian), update connection state
            // This triggers needsAuth() to return true, showing the Connect button
            checkMCPStatus(server.server_name);
          }

          // For auth-required servers that are "available", also verify the auth token is still valid
          // The backend /api/mcp/availability only checks if server is reachable, not if OAuth token is valid
          // This ensures we detect expired tokens even when server endpoint is still reachable
          if (server.available && serverRequiresAuth(server.server_name)) {
            checkMCPStatus(server.server_name);
          }
        });

        return newServerStatus;
      });
      setLastChecked(new Date());

      // Initialize tool selections for newly available servers (select all tools by default)
      setToolSelections((prevSelections) => {
        const newSelections = { ...prevSelections };
        (data.servers ?? []).forEach((server) => {
          if (server.available && server.tools && server.tools.length > 0) {
            // If this server has null selection (meaning "all tools"), populate with actual tools
            // Or if no selection exists yet, also populate with all tools
            if (
              newSelections[server.server_name] === null ||
              newSelections[server.server_name] === undefined
            ) {
              newSelections[server.server_name] = server.tools.map(
                (tool) => tool.name,
              );
            }

            // Initialize tool rankings and active status
            initializeServerTools(server.server_name, server.tools);
          }
        });
        return newSelections;
      });
    } catch (error) {
      console.error('Failed to check MCP availability:', error);
      // Set all as unavailable on error
      const errorServerStatus: Record<string, ServerStatusInfo> = {};
      elements.forEach((el) => {
        errorServerStatus[el.id] = {
          available: false,
          error_message: `Request failed: ${error instanceof Error ? error.message : 'Unknown error'}`,
          tools: null,
        };
      });
      setServerStatus(errorServerStatus);
    } finally {
      setChecking(false);
    }
  };

  // Helper function to determine status indicator color and tooltip
  const getStatusIndicator = (elementId: string) => {
    const status = serverStatus[elementId];

    // Check if we have status from backend first
    if (status) {
      if (status.available) {
        // For auth-required servers, also check the actual connection state
        // The backend may report server as "available" (reachable) but OAuth token could be expired
        // Note: getMCPStatus returns { connected: false } if no entry exists,
        // which is correct - if we haven't checked yet, assume auth is needed
        if (serverRequiresAuth(elementId)) {
          const connection = getMCPStatus(elementId);
          if (!connection.connected) {
            // Auth token expired - show yellow (needs re-authentication)
            return {
              color: 'bg-yellow-400 shadow-lg shadow-yellow-400/50',
              tooltip: 'Session expired - Click to reconnect',
            };
          }
        }
        // Server is available and auth is valid (or no auth required)
        return {
          color: 'bg-green-400 shadow-lg shadow-green-400/50',
          tooltip: 'Server available',
        };
      }

      // Server is not available - determine color based on error type
      const errorMessage = status.error_message || 'Server unavailable';

      // If server requires auth and is unavailable, show yellow (auth required)
      // This handles cases where the error message doesn't explicitly mention auth
      if (serverRequiresAuth(elementId)) {
        return {
          color: 'bg-yellow-400 shadow-lg shadow-yellow-400/50',
          tooltip: `Authentication required: ${errorMessage} - Click to connect`,
        };
      }

      // Check for authentication errors (401, unauthorized, token expired, etc.)
      const isAuthError =
        errorMessage.toLowerCase().includes('401') ||
        errorMessage.toLowerCase().includes('unauthorized') ||
        errorMessage.toLowerCase().includes('authentication') ||
        errorMessage.toLowerCase().includes('token') ||
        errorMessage.toLowerCase().includes('expired');

      if (isAuthError) {
        // Authentication error - show yellow (click to reconnect)
        return {
          color: 'bg-yellow-400 shadow-lg shadow-yellow-400/50',
          tooltip: `Authentication required: ${errorMessage} - Click to reconnect`,
        };
      }

      // Other errors - show red
      return {
        color: 'bg-red-400 shadow-lg shadow-red-400/50',
        tooltip: `Server error: ${errorMessage}`,
      };
    }

    // No status yet - check authentication state
    // Special handling for Glean - check authentication status
    if (elementId === 'glean' && !gleanConnected) {
      return {
        color: 'bg-yellow-400 shadow-lg shadow-yellow-400/50',
        tooltip: 'Authentication required - Click to reconnect',
      };
    }

    // Show auth required when connection is missing or auth error
    if (needsAuth(elementId)) {
      return {
        color: 'bg-yellow-400 shadow-lg shadow-yellow-400/50',
        tooltip: 'Authentication required - Click to connect',
      };
    }

    // No status yet (checking)
    return {
      color: 'bg-yellow-400 shadow-lg shadow-yellow-400/50',
      tooltip: 'Checking availability...',
    };
  };

  const handleDragStart = (e: React.DragEvent, elementId: string) => {
    setDraggedElement(elementId);
    e.dataTransfer.effectAllowed = 'move';
    e.dataTransfer.setData('text/html', elementId);
  };

  const handleDragEnd = () => {
    setDraggedElement(null);
    setDragOverIndex(null);
  };

  const handleDragOver = (e: React.DragEvent, index: number) => {
    e.preventDefault();
    e.dataTransfer.dropEffect = 'move';
    setDragOverIndex(index);
  };

  const handleDragLeave = () => {
    setDragOverIndex(null);
  };

  const handleDrop = (e: React.DragEvent, dropIndex: number) => {
    e.preventDefault();

    if (!draggedElement) return;

    const draggedElementData = elements.find((el) => el.id === draggedElement);
    if (!draggedElementData) return;

    const newElements = [...elements];
    const sortedElementsCopy = [...sortedElements];

    // Remove dragged element from its current position
    const draggedIndex = sortedElementsCopy.findIndex(
      (el) => el.id === draggedElement,
    );
    sortedElementsCopy.splice(draggedIndex, 1);

    // Insert at new position
    sortedElementsCopy.splice(dropIndex, 0, draggedElementData);

    // Update ranks based on new order, considering enabled/disabled groups
    const enabledElements = sortedElementsCopy.filter((el) => el.enabled);
    const disabledElements = sortedElementsCopy.filter((el) => !el.enabled);

    // Assign ranks: enabled elements get ranks 1-N, disabled elements get ranks N+1-M
    enabledElements.forEach((element, index) => {
      const originalElement = newElements.find((el) => el.id === element.id);
      if (originalElement) {
        originalElement.rank = index + 1;
      }
    });

    disabledElements.forEach((element, index) => {
      const originalElement = newElements.find((el) => el.id === element.id);
      if (originalElement) {
        originalElement.rank = enabledElements.length + index + 1;
      }
    });

    setElements(newElements);
    setDraggedElement(null);
    setDragOverIndex(null);
  };

  const toggleElement = (elementId: string) => {
    // Check if modifications are allowed
    if (!canModifySelection) {
      console.warn(
        'Cannot modify MCP selection: Configuration is locked or insufficient permissions',
      );
      return;
    }

    // Check if user has permission for this specific server
    if (deniedServers.includes(elementId)) {
      console.warn(`Cannot toggle MCP server '${elementId}': Access denied`);
      return;
    }

    setElements((prevElements) => {
      const updatedElements = prevElements.map((element) =>
        element.id === elementId
          ? { ...element, enabled: !element.enabled }
          : element,
      );

      // Reorder elements after toggling
      const enabledElements = updatedElements.filter((el) => el.enabled);
      const disabledElements = updatedElements.filter((el) => !el.enabled);

      // Sort each group by their current rank
      enabledElements.sort((a, b) => a.rank - b.rank);
      disabledElements.sort((a, b) => a.rank - b.rank);

      // Reassign ranks
      enabledElements.forEach((el, index) => {
        const originalElement = elements.find((e) => e.id === el.id);
        if (originalElement) {
          originalElement.rank = index + 1;
        }
      });

      disabledElements.forEach((el, index) => {
        const originalElement = elements.find((e) => e.id === el.id);
        if (originalElement) {
          originalElement.rank = enabledElements.length + index + 1;
        }
      });

      return updatedElements;
    });
  };

  const toggleToolsExpansion = (elementId: string) => {
    setExpandedTools((prev) => ({
      ...prev,
      [elementId]: !prev[elementId],
    }));
  };

  // Initialize tool active status for a server
  const initializeServerTools = (serverId: string, tools: MCPToolInfo[]) => {
    // Initialize active status if not already set (default all active)
    setToolActiveStatus((prev) => {
      if (!prev[serverId]) {
        const activeStatus: Record<string, boolean> = {};
        (tools ?? []).forEach((tool) => {
          activeStatus[tool.name] = true; // Default all tools to active
        });
        return { ...prev, [serverId]: activeStatus };
      }
      return prev;
    });
  };

  const toggleToolSelection = (serverName: string, toolName: string) => {
    setToolSelections((prev) => {
      // If current selection is null, treat as empty array (will be populated from availability)
      const currentSelections = prev[serverName] ?? [];
      const newSelections = currentSelections.includes(toolName)
        ? currentSelections.filter((name) => name !== toolName)
        : [...currentSelections, toolName];

      return {
        ...prev,
        [serverName]: newSelections,
      };
    });
  };

  const toggleToolActiveStatus = (serverName: string, toolName: string) => {
    setToolActiveStatus((prev) => ({
      ...prev,
      [serverName]: {
        ...prev[serverName],
        [toolName]: !prev[serverName]?.[toolName],
      },
    }));
  };

  const selectAllTools = (serverName: string, allToolNames: string[]) => {
    setToolSelections((prev) => ({
      ...prev,
      [serverName]: [...allToolNames],
    }));
  };

  const deselectAllTools = (serverName: string) => {
    setToolSelections((prev) => ({
      ...prev,
      [serverName]: [],
    }));
  };

  // Helper to check if a server needs authentication
  const needsAuth = (serverId: string): boolean => {
    // Special handling for Glean - check gleanConnected state
    if (serverId === 'glean') {
      return (
        !gleanConnected || (serverStatus.glean && !serverStatus.glean.available)
      );
    }

    // For auth-required servers, check the actual connection state from useMCPAuthentication
    // This is more reliable than serverStatus.available because:
    // - serverStatus.available only checks if server endpoint is reachable
    // - connections[serverId].connected checks if OAuth token is still valid
    // Note: getMCPStatus returns { connected: false } if no entry exists,
    // which is correct - if we haven't checked yet, assume auth is needed
    if (serverRequiresAuth(serverId)) {
      const connection = getMCPStatus(serverId);
      if (!connection.connected) {
        return true; // Auth token expired or not authenticated - needs re-authentication
      }
      // User is authenticated - no auth action needed
      // Server might be unavailable for other reasons, but that's not an auth issue
      return false;
    }

    // First check if server status shows it's available
    // If available and (no auth required OR auth is connected), no auth needed
    const status = serverStatus[serverId];
    if (status && status.available) {
      return false;
    }

    const requiresAuth = serverRequiresAuth(serverId);
    if (!requiresAuth) return false;

    const hasAuthError = !!(
      status &&
      !status.available &&
      status.error_message &&
      (status.error_message.toLowerCase().includes('401') ||
        status.error_message.toLowerCase().includes('unauthorized') ||
        status.error_message.toLowerCase().includes('authentication') ||
        status.error_message.toLowerCase().includes('token') ||
        status.error_message.toLowerCase().includes('expired'))
    );
    if (hasAuthError) return true;

    // If server requires auth but hasn't been checked yet, show connect button
    if (!status || !status.available) {
      return true;
    }

    return false;
  };

  return (
    <div
      className={`${collapsed ? 'w-12' : 'w-80'} bg-white/95 dark:bg-gray-800/95 backdrop-blur-sm border-l border-gray-200 dark:border-gray-700 flex flex-col h-full shadow-xl transition-all duration-300 ease-in-out overflow-hidden`}
    >
      {/* Collapsed State Content */}
      <div
        className={`${collapsed ? 'opacity-100 pointer-events-auto' : 'opacity-0 pointer-events-none'} absolute top-0 left-0 w-full flex flex-col items-center pt-4 space-y-4 transition-all duration-300 ease-in-out z-10`}
      >
        {/* MCPs Collapsed Button */}
        <div
          id="tour-mcp-selector"
          className="relative flex items-center justify-center cursor-pointer hover:bg-gray-50/95 dark:hover:bg-gray-700/95 transition-all duration-200 ease-in-out rounded-lg w-10 h-20"
          onClick={() => setCollapsed(false)}
          title="Click to expand MCPs sidebar"
        >
          {/* Combined badge for unavailable MCPs and ghost tools */}
          {collapsed &&
            (unavailableSelectedMCPs.length > 0 || ghostToolsCount > 0) && (
              <div className="absolute top-0 left-1/2 transform -translate-x-1/2 -translate-y-1/2 z-20">
                <Tooltip
                  title={
                    <div>
                      {unavailableSelectedMCPs.length > 0 && (
                        <div>
                          • {unavailableSelectedMCPs.length} unavailable:{' '}
                          {unavailableSelectedMCPs
                            .map((m) => m.name)
                            .join(', ')}
                        </div>
                      )}
                      {ghostToolsByServer.length > 0 && (
                        <div>
                          <div>
                            • {ghostToolsCount} removed tool
                            {ghostToolsCount > 1 ? 's' : ''} no longer exist on
                            their MCP servers
                          </div>
                          {ghostToolsByServer.map(({ serverName, tools }) =>
                            tools.map((tool) => (
                              <div
                                key={`${serverName}-${tool}`}
                                className="ml-3 flex items-start gap-1"
                              >
                                <span className="opacity-50 flex-shrink-0">
                                  └
                                </span>
                                <span className="break-all">
                                  {serverName}: {tool}
                                </span>
                              </div>
                            )),
                          )}
                        </div>
                      )}
                    </div>
                  }
                >
                  <Badge
                    color={
                      unavailableSelectedMCPs.length > 0 ? 'warning' : 'error'
                    }
                    count={unavailableSelectedMCPs.length + ghostToolsCount}
                  />
                </Tooltip>
              </div>
            )}
          <span className="text-xs font-bold text-gray-800 dark:text-gray-200 tracking-tight whitespace-nowrap transform -rotate-90 origin-center">
            MCPs
          </span>
        </div>

        {/* Skills Collapsed Button */}
        {agentName && <SkillsButton agentName={agentName} collapsed={true} />}
      </div>

      {/* Expanded State Content */}
      <div
        className={`${collapsed ? 'opacity-0 pointer-events-none' : 'opacity-100 pointer-events-auto'} flex flex-col h-full transition-all duration-300 ease-in-out delay-100`}
      >
        {/* Header */}
        <div className="relative px-6 py-5 border-b border-gray-200 dark:border-gray-700 bg-gradient-to-r from-blue-50 to-indigo-50 dark:from-gray-800 dark:to-gray-750 transition-opacity duration-300 ease-in-out">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-xl font-bold text-gray-900 dark:text-white tracking-tight whitespace-nowrap">
                MCPs
              </h2>
              <p className="text-xs text-gray-600 dark:text-gray-400 whitespace-nowrap mt-1">
                Model Context Protocols
              </p>
            </div>
            <div className="flex items-center space-x-2">
              {(unavailableSelectedMCPs.length > 0 || ghostToolsCount > 0) && (
                <Tooltip
                  title={
                    <div>
                      {unavailableSelectedMCPs.length > 0 && (
                        <div>
                          • {unavailableSelectedMCPs.length} unavailable:{' '}
                          {unavailableSelectedMCPs
                            .map((m) => m.name)
                            .join(', ')}
                        </div>
                      )}
                      {ghostToolsByServer.length > 0 && (
                        <div>
                          <div>
                            • {ghostToolsCount} removed tool
                            {ghostToolsCount > 1 ? 's' : ''} no longer exist on
                            their MCP servers
                          </div>
                          {ghostToolsByServer.map(({ serverName, tools }) =>
                            tools.map((tool) => (
                              <div
                                key={`${serverName}-${tool}`}
                                className="ml-3 flex items-start gap-1"
                              >
                                <span className="opacity-50">└</span>
                                <span className="break-all">
                                  {serverName}: {tool}
                                </span>
                              </div>
                            )),
                          )}
                        </div>
                      )}
                    </div>
                  }
                >
                  <Badge
                    color={
                      unavailableSelectedMCPs.length > 0 ? 'warning' : 'error'
                    }
                    count={unavailableSelectedMCPs.length + ghostToolsCount}
                  />
                </Tooltip>
              )}
              <button
                onClick={checkMCPAvailability}
                disabled={checking}
                className={`p-2 rounded-lg transition-all duration-200 hover:shadow-sm active:scale-95 flex-shrink-0 ${
                  checking
                    ? 'bg-gray-100 dark:bg-gray-700 cursor-not-allowed'
                    : 'hover:bg-white/60 dark:hover:bg-gray-700/60'
                }`}
                title={
                  checking
                    ? 'Checking availability...'
                    : 'Refresh MCP availability'
                }
              >
                <HiRefresh
                  className={`w-5 h-5 text-gray-600 dark:text-gray-400 ${
                    checking ? 'animate-spin' : ''
                  }`}
                />
              </button>

              {/* Lock/Unlock Button - Admin for other agents, User-level for Insights Lab */}
              {agentName &&
                agentName !== 'insights_generation' &&
                isAdmin &&
                !isDataAgentLocked && (
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      console.log(
                        '🔒 Admin MCP Lock button clicked - Current state:',
                        {
                          isLocked:
                            effectiveConfiguration?.effective_mcp_configuration
                              ?.is_locked,
                          agentName,
                          enabledServers: elements
                            .filter((el) => el.enabled)
                            .map((el) => el.id),
                        },
                      );

                      if (
                        effectiveConfiguration?.effective_mcp_configuration
                          ?.is_locked
                      ) {
                        unlockMCPConfiguration();
                      } else {
                        lockMCPConfiguration();
                      }
                    }}
                    disabled={isLockingMCP}
                    className={`p-2 rounded-lg transition-all duration-200 hover:shadow-sm active:scale-95 flex-shrink-0 ${
                      effectiveConfiguration?.effective_mcp_configuration
                        ?.is_locked
                        ? 'text-orange-600 dark:text-orange-400 hover:bg-orange-100/60 dark:hover:bg-orange-900/30'
                        : 'text-gray-600 dark:text-gray-400 hover:bg-gray-100/60 dark:hover:bg-gray-700/60'
                    } ${isLockingMCP ? 'opacity-50 cursor-not-allowed' : ''}`}
                    title={
                      effectiveConfiguration?.effective_mcp_configuration
                        ?.is_locked
                        ? `Unlock MCP configuration (locked by ${effectiveConfiguration.effective_mcp_configuration.locked_by})`
                        : 'Lock current MCP configuration for all users'
                    }
                  >
                    {isLockingMCP ? (
                      <span className="animate-spin text-sm">⟳</span>
                    ) : effectiveConfiguration?.effective_mcp_configuration
                        ?.is_locked ? (
                      <IoLockClosed className="w-5 h-5" />
                    ) : (
                      <IoLockOpen className="w-5 h-5" />
                    )}
                  </button>
                )}

              {/* User-Level Lock Button for Insights Lab (matches Enigma admin lock pattern) */}
              {agentName === 'insights_generation' && !isDataAgentLocked && (
                <Tooltip
                  title={
                    effectiveConfiguration?.effective_mcp_configuration
                      ?.is_locked
                      ? `Unlock your MCP preferences (saved preferences will persist)`
                      : 'Lock your MCP preferences (will persist across sessions)'
                  }
                >
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();

                      const isCurrentlyLocked =
                        effectiveConfiguration?.effective_mcp_configuration
                          ?.is_locked;
                      console.log(
                        '🔒 User MCP Lock button clicked (Insights Lab) - Current state:',
                        {
                          isLocked: isCurrentlyLocked,
                          agentName,
                          enabledServers: elements
                            .filter((el) => el.enabled)
                            .map((el) => el.id),
                          effectiveConfiguration,
                        },
                      );

                      if (isCurrentlyLocked) {
                        console.log('🔓 Calling unlockMCPConfiguration()...');
                        unlockMCPConfiguration();
                      } else {
                        console.log('🔒 Calling lockMCPConfiguration()...');
                        lockMCPConfiguration();
                      }
                    }}
                    disabled={isLockingMCP}
                    className={`p-2 rounded-lg transition-all duration-200 hover:shadow-sm active:scale-95 flex-shrink-0 ${
                      effectiveConfiguration?.effective_mcp_configuration
                        ?.is_locked
                        ? 'text-orange-600 dark:text-orange-400 hover:bg-orange-100/60 dark:hover:bg-orange-900/30'
                        : 'text-gray-600 dark:text-gray-400 hover:bg-gray-100/60 dark:hover:bg-gray-700/60'
                    } ${isLockingMCP ? 'opacity-50 cursor-not-allowed' : ''}`}
                  >
                    {isLockingMCP ? (
                      <span className="animate-spin text-sm">⟳</span>
                    ) : effectiveConfiguration?.effective_mcp_configuration
                        ?.is_locked ? (
                      <IoLockClosed className="w-5 h-5" />
                    ) : (
                      <IoLockOpen className="w-5 h-5" />
                    )}
                  </button>
                </Tooltip>
              )}

              <button
                onClick={() => setCollapsed(true)}
                className="p-2 rounded-lg hover:bg-white/60 dark:hover:bg-gray-700/60 transition-all duration-200 hover:shadow-sm active:scale-95 flex-shrink-0"
                title="Collapse sidebar"
              >
                <HiOutlineChevronUp className="w-5 h-5 text-gray-600 dark:text-gray-400 rotate-90" />
              </button>
            </div>
          </div>
        </div>

        {/* Last Refreshed Timestamp */}
        {lastChecked && (
          <div className="px-6 py-2 border-b border-gray-200 dark:border-gray-700 bg-gray-50/30 dark:bg-gray-800/30">
            <p className="text-xs text-gray-500 dark:text-gray-400 text-center">
              Last refreshed: {lastChecked.toLocaleTimeString()}
            </p>
          </div>
        )}

        {/* Instructions */}
        <div className="px-4 py-2 bg-gray-50/50 dark:bg-gray-800/50 border-b border-gray-100 dark:border-gray-700 transition-opacity duration-300 ease-in-out">
          <div className="text-xs text-gray-600 dark:text-gray-300 flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="flex items-center space-x-1 whitespace-nowrap">
              <svg
                className="w-3 h-3 flex-shrink-0"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M7 16V4m0 0L3 8m4-4l4 4m6 0v12m0 0l4-4m-4 4l-4-4"
                />
              </svg>
              <span>Drag to reorder</span>
            </span>
            <span className="text-gray-400 dark:text-gray-500">•</span>
            <span className="flex items-center space-x-1 whitespace-nowrap">
              <svg
                className="w-3 h-3 flex-shrink-0"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M15 15l-2 5L9 9l11 4-5 2zm0 0l5 5M7.188 2.239l.777 2.897M5.136 7.965l-2.898-.777M13.95 4.05l-2.122 2.122m-5.657 5.656l-2.12 2.122"
                />
              </svg>
              <span>Click to enable/disable</span>
            </span>
            <span className="text-gray-400 dark:text-gray-500">•</span>
            <span className="flex items-center space-x-1 whitespace-nowrap">
              <HiOutlineChevronDown className="w-3 h-3 flex-shrink-0" />
              <span>Select tools</span>
            </span>
            <span className="text-gray-400 dark:text-gray-500">•</span>
            <span className="flex items-center space-x-1 whitespace-nowrap">
              <div className="w-2 h-2 bg-green-400 rounded-full flex-shrink-0"></div>
              <span>Available</span>
            </span>
            <span className="text-gray-400 dark:text-gray-500">/</span>
            <span className="flex items-center space-x-1 whitespace-nowrap">
              <div className="w-2 h-2 bg-red-400 rounded-full flex-shrink-0"></div>
              <span>Unavailable</span>
            </span>
          </div>
        </div>

        {/* Full-width Configuration Locked Banner */}
        {permissionsLoading ? (
          <div className="px-4 py-3 border-b border-gray-200 dark:border-gray-700 bg-gray-50/30 dark:bg-gray-800/30">
            <div className="flex items-center justify-center">
              <div className="animate-spin w-3 h-3 border border-gray-300 dark:border-gray-600 border-t-blue-500 rounded-full mr-2"></div>
              <span className="text-xs text-gray-500 dark:text-gray-400">
                Loading permissions...
              </span>
            </div>
          </div>
        ) : effectiveConfiguration?.effective_mcp_configuration?.is_locked ? (
          <div className="px-4 py-3 border-b border-gray-200 dark:border-gray-700 bg-orange-50/50 dark:bg-orange-900/20">
            <div className="flex items-center justify-center w-full px-3 py-2 text-xs font-medium rounded-md bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-300 border border-orange-200 dark:border-orange-700">
              <HiLockClosed className="w-3 h-3 mr-2" />
              Configuration Locked
            </div>
          </div>
        ) : deniedServers.length > 0 ? (
          <div className="px-4 py-3 border-b border-gray-200 dark:border-gray-700 bg-red-50/50 dark:bg-red-900/20">
            <div className="flex items-center justify-center w-full px-3 py-2 text-xs font-medium rounded-md bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-300 border border-red-200 dark:border-red-700">
              <HiExclamationCircle className="w-3 h-3 mr-2" />
              {deniedServers.length} server
              {deniedServers.length !== 1 ? 's' : ''} restricted
            </div>
          </div>
        ) : null}

        {/* Elements List */}
        <div className="flex-1 overflow-y-auto p-4 space-y-2 transition-opacity duration-300 ease-in-out">
          {sortedElements.map((element, index) => {
            const status = serverStatus[element.id];
            const hasTools =
              status?.available && status?.tools && status.tools.length > 0;
            const isToolsExpanded = expandedTools[element.id];

            // Permission and lock status
            const isLocked =
              effectiveConfiguration?.effective_mcp_configuration?.is_locked;
            const isDenied = deniedServers.includes(element.id);
            // Disable interaction if: can't modify selection, server denied, or configuration is locked
            // Note: Even admins cannot modify locked configurations - they must unlock first
            const isDisabled = !canModifySelection || isDenied || isLocked;

            return (
              <div key={element.id} className="space-y-1">
                <div
                  draggable={!isDisabled}
                  onDragStart={
                    !isDisabled
                      ? (e) => handleDragStart(e, element.id)
                      : undefined
                  }
                  onDragEnd={!isDisabled ? handleDragEnd : undefined}
                  onDragOver={
                    !isDisabled ? (e) => handleDragOver(e, index) : undefined
                  }
                  onDragLeave={!isDisabled ? handleDragLeave : undefined}
                  onDrop={!isDisabled ? (e) => handleDrop(e, index) : undefined}
                  onClick={(e) => {
                    e.stopPropagation();
                    // Allow toggling regardless of authentication status
                    // Only prevent toggle if config is locked or user lacks permission
                    if (!isDisabled) {
                      toggleElement(element.id);
                    }
                  }}
                  className={`
                    group relative flex items-center p-2 rounded-xl border-2 transition-all duration-300 transform
                    ${
                      draggedElement === element.id
                        ? 'opacity-60 scale-95 rotate-1 shadow-2xl z-10'
                        : 'opacity-100 scale-100'
                    }
                    ${!isDisabled && !isLocked && !draggedElement ? 'hover:scale-[1.02]' : ''}
                    ${
                      dragOverIndex === index
                        ? 'border-blue-400 bg-blue-100 dark:bg-blue-900/40 shadow-lg scale-105'
                        : element.enabled
                          ? isDenied || (!canModifySelection && !isLocked)
                            ? 'border-gray-300 dark:border-gray-500 bg-gradient-to-br from-gray-100 to-gray-200 dark:from-gray-700 dark:to-gray-600'
                            : isLocked
                              ? 'border-orange-400 dark:border-orange-500 bg-gradient-to-br from-orange-50 to-orange-100 dark:from-orange-900/30 dark:to-orange-800/20 shadow-md'
                              : 'border-blue-400 dark:border-blue-500 bg-gradient-to-br from-blue-50 to-blue-100 dark:from-blue-900/30 dark:to-blue-800/20 shadow-md hover:shadow-lg'
                          : 'border-gray-200 dark:border-gray-600 bg-gradient-to-br from-gray-50 to-gray-100 dark:from-gray-800 dark:to-gray-750'
                    }
                    ${
                      isDenied || (!canModifySelection && !isLocked)
                        ? 'cursor-not-allowed opacity-60'
                        : isLocked
                          ? 'cursor-default'
                          : element.enabled
                            ? 'cursor-pointer hover:border-blue-500 dark:hover:border-blue-400'
                            : 'cursor-pointer hover:border-gray-300 dark:hover:border-gray-500 opacity-75 hover:opacity-90'
                    }
                    ${!isDisabled && !draggedElement && !element.enabled ? 'hover:shadow-md' : ''}
                  `}
                  title={
                    isDenied
                      ? "Access denied: You don't have permission to use this MCP server"
                      : isLocked
                        ? `Configuration locked by ${effectiveConfiguration?.effective_mcp_configuration?.locked_by} - Use unlock button to modify`
                        : element.enabled
                          ? 'Click to disable'
                          : 'Click to enable'
                  }
                >
                  {/* Drag Handle */}
                  <div
                    className="flex items-center mr-2 p-1 rounded-md hover:bg-white/50 dark:hover:bg-gray-700/50 transition-colors flex-shrink-0"
                    onMouseDown={(e) => e.stopPropagation()}
                  >
                    <FaGripVertical className="w-3 h-3 text-gray-400 dark:text-gray-500 group-hover:text-gray-600 dark:group-hover:text-gray-300 transition-colors" />
                  </div>

                  {/* Element Info */}
                  <div className="flex-1 min-w-0 pr-20">
                    <div className="flex items-center justify-between mb-0.5">
                      <div className="flex items-center space-x-2 min-w-0">
                        <h3
                          className={`font-semibold text-sm truncate transition-colors cursor-help ${
                            element.enabled
                              ? 'text-gray-900 dark:text-white'
                              : 'text-gray-500 dark:text-gray-400'
                          }`}
                          title={element.name}
                        >
                          {element.name}
                        </h3>
                        {/* Permission Denied Indicator */}
                        {deniedServers.includes(element.id) && (
                          <span
                            className="inline-flex items-center px-1.5 py-0.5 text-xs font-medium rounded-md bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-300 border border-red-200 dark:border-red-700 flex-shrink-0"
                            title="Access denied: You don't have permission to use this MCP server"
                          >
                            <HiExclamationCircle className="w-3 h-3 mr-1" />
                            No Access
                          </span>
                        )}
                      </div>
                    </div>
                    {element.description && (
                      <p
                        className="text-xs text-gray-500 dark:text-gray-300 truncate cursor-help"
                        title={element.description}
                      >
                        {element.description}
                      </p>
                    )}
                    {/* Connect/Reconnect Button - Show when not authenticated or auth error */}
                    {needsAuth(element.id) &&
                      (() => {
                        const status = serverStatus[element.id];
                        const hasAuthError =
                          status &&
                          !status.available &&
                          status.error_message &&
                          (status.error_message.toLowerCase().includes('401') ||
                            status.error_message
                              .toLowerCase()
                              .includes('unauthorized') ||
                            status.error_message
                              .toLowerCase()
                              .includes('authentication') ||
                            status.error_message
                              .toLowerCase()
                              .includes('token') ||
                            status.error_message
                              .toLowerCase()
                              .includes('expired'));

                        // For Glean, use gleanConnecting state and handleGleanConnect
                        const isConnecting =
                          element.id === 'glean'
                            ? gleanConnecting
                            : isMCPConnecting(element.id);

                        return (
                          <div className="mt-2">
                            <button
                              onClick={(e) => {
                                e.stopPropagation();
                                if (element.id === 'glean') {
                                  handleGleanConnect();
                                } else {
                                  (async () => {
                                    try {
                                      const success = await connectMCP(
                                        element.id,
                                      );

                                      if (success) {
                                        // Optimistically update UI to show server as available
                                        // This provides immediate feedback while we fetch actual tool information
                                        setServerStatus((prev) => ({
                                          ...prev,
                                          [element.id]: {
                                            available: true,
                                            error_message: undefined,
                                            tools: null, // null = optimistic, not loaded yet
                                          },
                                        }));

                                        // Wait a moment for state to propagate
                                        await new Promise((resolve) =>
                                          setTimeout(resolve, 1000),
                                        );

                                        // Refresh MCP availability to get actual tool information
                                        await checkMCPAvailability();
                                      } else {
                                        // Check for error message from connection state
                                        const connectionStatus = getMCPStatus(
                                          element.id,
                                        );
                                        if (connectionStatus.error) {
                                          console.error(
                                            `Failed to connect to ${element.name}:`,
                                            connectionStatus.error,
                                          );
                                        }
                                      }
                                    } catch (error) {
                                      console.error(
                                        `Error connecting to ${element.name}:`,
                                        error,
                                      );
                                    }
                                  })();
                                }
                              }}
                              disabled={isConnecting}
                              className="w-full px-2 py-1 text-xs font-medium rounded-md bg-blue-500 hover:bg-blue-600 text-white transition-colors disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-1"
                            >
                              {isConnecting ? (
                                <>
                                  <svg
                                    className="animate-spin h-3 w-3"
                                    xmlns="http://www.w3.org/2000/svg"
                                    fill="none"
                                    viewBox="0 0 24 24"
                                  >
                                    <circle
                                      className="opacity-25"
                                      cx="12"
                                      cy="12"
                                      r="10"
                                      stroke="currentColor"
                                      strokeWidth="4"
                                    ></circle>
                                    <path
                                      className="opacity-75"
                                      fill="currentColor"
                                      d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
                                    ></path>
                                  </svg>
                                  <span>Connecting...</span>
                                </>
                              ) : hasAuthError ? (
                                <>
                                  <svg
                                    className="h-3 w-3"
                                    fill="none"
                                    viewBox="0 0 24 24"
                                    stroke="currentColor"
                                  >
                                    <path
                                      strokeLinecap="round"
                                      strokeLinejoin="round"
                                      strokeWidth={2}
                                      d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"
                                    />
                                  </svg>
                                  <span>Reconnect to {element.name}</span>
                                </>
                              ) : (
                                `Connect to ${element.name}`
                              )}
                            </button>
                          </div>
                        );
                      })()}
                    {/* Tools count indicator with lock status */}
                    {hasTools ? (
                      <div className="flex items-center gap-2 mt-1">
                        <p
                          className={`text-xs ${
                            isLocked
                              ? 'text-orange-600 dark:text-orange-400'
                              : 'text-blue-600 dark:text-blue-400'
                          }`}
                        >
                          {(toolSelections[element.id] || []).length}/
                          {status.tools!.length} tool
                          {status.tools!.length !== 1 ? 's' : ''} selected
                        </p>
                        {/* Lock Status Indicator next to tools */}
                        {effectiveConfiguration?.effective_mcp_configuration
                          ?.is_locked && (
                          <span
                            className="inline-flex items-center px-1.5 py-0.5 text-xs font-medium rounded-md bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-300 border border-orange-200 dark:border-orange-700 flex-shrink-0"
                            title={`Configuration locked by ${effectiveConfiguration.effective_mcp_configuration.locked_by}`}
                          >
                            <HiLockClosed className="w-3 h-3 mr-1" />
                            Locked
                          </span>
                        )}
                      </div>
                    ) : (
                      /* Lock Status Indicator for elements without tools */
                      effectiveConfiguration?.effective_mcp_configuration
                        ?.is_locked && (
                        <div className="flex items-center mt-1">
                          <span
                            className="inline-flex items-center px-1.5 py-0.5 text-xs font-medium rounded-md bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-300 border border-orange-200 dark:border-orange-700 flex-shrink-0"
                            title={`Configuration locked by ${effectiveConfiguration.effective_mcp_configuration.locked_by}`}
                          >
                            <HiLockClosed className="w-3 h-3 mr-1" />
                            Locked
                          </span>
                        </div>
                      )
                    )}
                    {/* Disconnect Button - shown when auth-required server is connected */}
                    {serverRequiresAuth(element.id) &&
                      element.id !== 'glean' &&
                      !needsAuth(element.id) &&
                      (() => {
                        const connectionState = getMCPStatus(element.id);
                        const isDisconnecting = connectionState.loading;
                        return (
                          <div className="mt-2">
                            <button
                              onClick={(e) => {
                                e.stopPropagation();
                                (async () => {
                                  try {
                                    const success = await disconnectMCP(
                                      element.id,
                                    );
                                    if (success) {
                                      setServerStatus((prev) => ({
                                        ...prev,
                                        [element.id]: {
                                          available: false,
                                          error_message: undefined,
                                          tools: null,
                                        },
                                      }));
                                    }
                                  } catch (error) {
                                    console.error(
                                      `Error disconnecting from ${element.name}:`,
                                      error,
                                    );
                                  }
                                })();
                              }}
                              disabled={isDisconnecting}
                              className="w-full px-2 py-1 text-xs font-medium rounded-md border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 hover:bg-red-50 hover:border-red-300 hover:text-red-600 dark:hover:bg-red-900/20 dark:hover:border-red-700 dark:hover:text-red-400 text-gray-600 dark:text-gray-300 transition-colors disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-1"
                            >
                              {isDisconnecting ? (
                                <>
                                  <svg
                                    className="animate-spin h-3 w-3"
                                    xmlns="http://www.w3.org/2000/svg"
                                    fill="none"
                                    viewBox="0 0 24 24"
                                  >
                                    <circle
                                      className="opacity-25"
                                      cx="12"
                                      cy="12"
                                      r="10"
                                      stroke="currentColor"
                                      strokeWidth="4"
                                    ></circle>
                                    <path
                                      className="opacity-75"
                                      fill="currentColor"
                                      d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
                                    ></path>
                                  </svg>
                                  <span>Disconnecting...</span>
                                </>
                              ) : (
                                <>
                                  <svg
                                    className="h-3 w-3"
                                    fill="none"
                                    viewBox="0 0 24 24"
                                    stroke="currentColor"
                                  >
                                    <path
                                      strokeLinecap="round"
                                      strokeLinejoin="round"
                                      strokeWidth={2}
                                      d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1"
                                    />
                                  </svg>
                                  <span>Disconnect {element.name}</span>
                                </>
                              )}
                            </button>
                          </div>
                        );
                      })()}
                  </div>

                  {/* Tools Button */}
                  {hasTools && (
                    <div className="absolute bottom-2 right-7">
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          toggleToolsExpansion(element.id);
                        }}
                        className={`group flex items-center space-x-1 px-2 py-1.5 rounded-md border transition-all duration-200 hover:scale-105 ${
                          isToolsExpanded
                            ? isLocked
                              ? 'bg-orange-100 dark:bg-orange-900/40 border-orange-300 dark:border-orange-600 shadow-sm'
                              : 'bg-blue-100 dark:bg-blue-900/40 border-blue-300 dark:border-blue-600 shadow-sm'
                            : isLocked
                              ? 'bg-white/80 dark:bg-gray-700/80 border-gray-200 dark:border-gray-600 hover:bg-orange-50 dark:hover:bg-orange-900/20 hover:border-orange-300 dark:hover:border-orange-600'
                              : 'bg-white/80 dark:bg-gray-700/80 border-gray-200 dark:border-gray-600 hover:bg-blue-50 dark:hover:bg-blue-900/20 hover:border-blue-300 dark:hover:border-blue-600'
                        }`}
                        title={
                          isToolsExpanded
                            ? 'Hide tool selection'
                            : 'Select tools'
                        }
                      >
                        <HiOutlineCog
                          className={`w-3 h-3 ${
                            isLocked
                              ? 'text-orange-600 dark:text-orange-400'
                              : 'text-blue-600 dark:text-blue-400'
                          }`}
                        />
                        <HiOutlineChevronDown
                          className={`w-3 h-3 ${
                            isLocked
                              ? 'text-orange-600 dark:text-orange-400'
                              : 'text-blue-600 dark:text-blue-400'
                          } transition-transform duration-200 ${
                            isToolsExpanded ? 'rotate-180' : ''
                          }`}
                        />
                      </button>
                    </div>
                  )}

                  {/* Ranking Badge */}
                  <div className="absolute top-2 right-7">
                    <span
                      className={`text-xs font-bold px-2 py-0.5 rounded-full transition-all whitespace-nowrap ${
                        element.enabled
                          ? isLocked
                            ? 'text-orange-700 dark:text-orange-300 bg-orange-200 dark:bg-orange-800/50 shadow-sm'
                            : 'text-blue-700 dark:text-blue-300 bg-blue-200 dark:bg-blue-800/50 shadow-sm'
                          : 'text-gray-600 dark:text-gray-400 bg-gray-200 dark:bg-gray-700'
                      }`}
                    >
                      #{element.rank}
                    </span>
                  </div>

                  {/* Status Indicator - Shows availability, not enabled state */}
                  <div className="absolute top-2 right-2">
                    <div
                      className={`w-2.5 h-2.5 rounded-full transition-all duration-300 ${
                        getStatusIndicator(element.id).color
                      }`}
                      title={getStatusIndicator(element.id).tooltip}
                    />
                  </div>
                </div>

                {/* Tools Submenu */}
                {hasTools && isToolsExpanded && (
                  <div className="ml-8 mr-2 p-3 bg-gray-50 dark:bg-gray-800/50 rounded-lg border border-gray-200 dark:border-gray-700 space-y-3 animate-in slide-in-from-top-2 duration-200">
                    <div className="flex items-center justify-between mb-2">
                      <div className="flex items-center space-x-2">
                        <div
                          className={`w-2 h-2 rounded-full ${
                            isLocked ? 'bg-orange-500' : 'bg-blue-500'
                          }`}
                        ></div>
                        <h4 className="text-sm font-semibold text-gray-800 dark:text-gray-200">
                          Available Tools ({status.tools!.length})
                        </h4>
                      </div>

                      {/* Select All / Deselect All Controls */}
                      <div className="flex items-center space-x-2">
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            if (!isDisabled) {
                              selectAllTools(
                                element.id,
                                status.tools!.map((tool) => tool.name),
                              );
                            }
                          }}
                          disabled={isDisabled}
                          className={`text-xs px-2 py-1 rounded transition-colors ${
                            isDenied || (!canModifySelection && !isLocked)
                              ? 'bg-gray-200 dark:bg-gray-600 text-gray-400 dark:text-gray-500 cursor-not-allowed opacity-50'
                              : isLocked
                                ? 'bg-blue-100 dark:bg-blue-900/30 text-blue-700 dark:text-blue-300 cursor-default'
                                : 'bg-blue-100 hover:bg-blue-200 dark:bg-blue-900/30 dark:hover:bg-blue-900/50 text-blue-700 dark:text-blue-300'
                          }`}
                          title={
                            isDisabled
                              ? isLocked
                                ? 'Tool selection disabled - configuration is locked. Use unlock button to modify'
                                : 'Tool selection disabled'
                              : 'Select all tools'
                          }
                        >
                          All
                        </button>
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            if (!isDisabled) {
                              deselectAllTools(element.id);
                            }
                          }}
                          disabled={isDisabled}
                          className={`text-xs px-2 py-1 rounded transition-colors ${
                            isDenied || (!canModifySelection && !isLocked)
                              ? 'bg-gray-200 dark:bg-gray-600 text-gray-400 dark:text-gray-500 cursor-not-allowed opacity-50'
                              : isLocked
                                ? 'bg-gray-100 dark:bg-gray-700 text-gray-700 dark:text-gray-300 cursor-default'
                                : 'bg-gray-100 hover:bg-gray-200 dark:bg-gray-700 dark:hover:bg-gray-600 text-gray-700 dark:text-gray-300'
                          }`}
                          title={
                            isDisabled
                              ? isLocked
                                ? 'Tool selection disabled - configuration is locked. Use unlock button to modify'
                                : 'Tool selection disabled'
                              : 'Deselect all tools'
                          }
                        >
                          None
                        </button>
                      </div>
                    </div>

                    <div className="space-y-2 max-h-96 overflow-y-auto">
                      {(() => {
                        // Get tools with active status (no ordering)
                        const serverActiveStatus =
                          toolActiveStatus[element.id] || {};

                        // Compute ghost tools: saved tools that no longer exist on the server
                        const availableToolNames = new Set(
                          status.tools!.map((t) => t.name),
                        );
                        const savedTools = toolSelections[element.id] || [];
                        const ghostToolNames = savedTools.filter(
                          (name) => !availableToolNames.has(name),
                        );

                        // Sort tools by active status only (active first, then inactive, preserve original order within groups)
                        const sortedTools = [...status.tools!].sort((a, b) => {
                          const aActive = serverActiveStatus[a.name] !== false; // Default true if not set
                          const bActive = serverActiveStatus[b.name] !== false;

                          // If one is active and other inactive, active comes first
                          if (aActive !== bActive) {
                            return bActive ? 1 : -1;
                          }

                          // Both same active status, preserve original order (no custom ranking)
                          return 0;
                        });

                        return (
                          <>
                            {ghostToolNames.map((ghostToolName) => (
                              <div
                                key={`ghost-${ghostToolName}`}
                                className="p-2 rounded-md border-2 border-red-300 dark:border-red-600 bg-red-50 dark:bg-red-900/20"
                              >
                                <div className="flex items-start space-x-3">
                                  <button
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      if (!isDisabled) {
                                        toggleToolSelection(
                                          element.id,
                                          ghostToolName,
                                        );
                                      }
                                    }}
                                    disabled={isDisabled}
                                    className={`flex-shrink-0 w-4 h-4 mt-0.5 rounded border-2 transition-all duration-200 bg-red-400 border-red-400 text-white ${
                                      isDisabled
                                        ? 'cursor-not-allowed opacity-50'
                                        : 'hover:bg-red-500 hover:border-red-500 cursor-pointer'
                                    }`}
                                    title={
                                      isDisabled
                                        ? 'Tool disabled'
                                        : 'Click to remove this deleted tool from selections'
                                    }
                                  >
                                    <HiCheck className="w-3 h-3" />
                                  </button>
                                  <div className="flex-1 min-w-0">
                                    <div className="flex items-center space-x-2">
                                      <h5 className="text-xs font-mono font-semibold truncate line-through text-red-400">
                                        {ghostToolName}
                                      </h5>
                                      <span className="text-xs px-1.5 py-0.5 bg-red-200 dark:bg-red-800 text-red-600 dark:text-red-300 rounded-full flex-shrink-0">
                                        Removed
                                      </span>
                                    </div>
                                    <p className="text-xs mt-1 text-red-400 dark:text-red-500">
                                      This tool no longer exists on the MCP
                                      server
                                    </p>
                                  </div>
                                </div>
                              </div>
                            ))}
                            {sortedTools.map((tool, toolIndex) => {
                              const selectedTools =
                                toolSelections[element.id] || [];
                              const isSelected = selectedTools.includes(
                                tool.name,
                              );
                              const isToolActive =
                                serverActiveStatus[tool.name] !== false; // Default true if not set

                              return (
                                <div
                                  key={toolIndex}
                                  className={`p-2 rounded-md border-2 transition-all duration-200 ${
                                    !isToolActive
                                      ? 'border-gray-300 dark:border-gray-500 bg-gray-100 dark:bg-gray-600/30 opacity-60'
                                      : isSelected && isToolActive
                                        ? isLocked
                                          ? 'border-orange-400 dark:border-orange-500 bg-gradient-to-br from-orange-50 to-orange-100 dark:from-orange-900/30 dark:to-orange-800/20 shadow-sm'
                                          : 'border-blue-400 dark:border-blue-500 bg-gradient-to-br from-blue-50 to-blue-100 dark:from-blue-900/30 dark:to-blue-800/20 shadow-sm'
                                        : 'border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-700/30 hover:bg-gray-50 dark:hover:bg-gray-700/50'
                                  }`}
                                >
                                  <div className="flex items-start space-x-3">
                                    {/* Combined Tool Selection & Active/Inactive Checkbox */}
                                    <button
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        if (!isDisabled) {
                                          // If tool is currently selected, deselect it and deactivate it
                                          if (isSelected) {
                                            toggleToolSelection(
                                              element.id,
                                              tool.name,
                                            );
                                            if (isToolActive) {
                                              toggleToolActiveStatus(
                                                element.id,
                                                tool.name,
                                              );
                                            }
                                          } else {
                                            // If tool is not selected, select it and activate it
                                            toggleToolSelection(
                                              element.id,
                                              tool.name,
                                            );
                                            if (!isToolActive) {
                                              toggleToolActiveStatus(
                                                element.id,
                                                tool.name,
                                              );
                                            }
                                          }
                                        }
                                      }}
                                      disabled={isDisabled}
                                      className={`flex-shrink-0 w-4 h-4 mt-0.5 rounded border-2 transition-all duration-200 ${
                                        isDenied ||
                                        (!canModifySelection && !isLocked)
                                          ? 'bg-gray-200 dark:bg-gray-600 border-gray-300 dark:border-gray-500 cursor-not-allowed opacity-50'
                                          : isSelected && isToolActive
                                            ? isLocked
                                              ? 'bg-orange-500 border-orange-500 text-white cursor-default'
                                              : 'bg-blue-500 border-blue-500 text-white hover:bg-blue-600 hover:border-blue-600'
                                            : isLocked
                                              ? 'bg-white dark:bg-gray-600 border-orange-300 dark:border-orange-500 cursor-default'
                                              : 'bg-white dark:bg-gray-600 border-gray-300 dark:border-gray-500 hover:border-blue-400 dark:hover:border-blue-400'
                                      }`}
                                      title={
                                        isDisabled
                                          ? isLocked
                                            ? 'Tool disabled - configuration is locked. Use unlock button to modify'
                                            : 'Tool disabled'
                                          : isSelected && isToolActive
                                            ? 'Click to deselect and deactivate this tool'
                                            : 'Click to select and activate this tool'
                                      }
                                    >
                                      {isSelected && isToolActive && (
                                        <HiCheck className="w-3 h-3" />
                                      )}
                                    </button>

                                    {/* Tool Information */}
                                    <div className="flex-1 min-w-0">
                                      <div className="flex items-center space-x-2">
                                        <h5
                                          className={`text-xs font-mono font-semibold truncate transition-colors ${
                                            isSelected && isToolActive
                                              ? 'text-gray-900 dark:text-white'
                                              : !isToolActive
                                                ? 'text-gray-400 dark:text-gray-500'
                                                : 'text-gray-500 dark:text-gray-400'
                                          }`}
                                        >
                                          {tool.name}
                                        </h5>
                                        {!isToolActive && (
                                          <span className="text-xs px-1.5 py-0.5 bg-gray-200 dark:bg-gray-600 text-gray-500 dark:text-gray-400 rounded-full">
                                            Inactive
                                          </span>
                                        )}
                                      </div>
                                      <p
                                        className={`text-xs mt-1 line-clamp-2 cursor-help transition-colors ${
                                          isSelected && isToolActive
                                            ? 'text-gray-600 dark:text-gray-300'
                                            : !isToolActive
                                              ? 'text-gray-400 dark:text-gray-500'
                                              : 'text-gray-400 dark:text-gray-500'
                                        }`}
                                        title={
                                          tool.description ||
                                          'No description available'
                                        }
                                      >
                                        {tool.description ||
                                          'No description available'}
                                      </p>
                                    </div>
                                  </div>
                                </div>
                              );
                            })}
                          </>
                        );
                      })()}
                    </div>

                    {/* Selection Summary */}
                    <div className="pt-2 border-t border-gray-200 dark:border-gray-600">
                      <p className="text-xs text-gray-500 dark:text-gray-400 text-center">
                        {(() => {
                          const availableToolNames = new Set(
                            status.tools!.map((t) => t.name),
                          );
                          const savedTools = toolSelections[element.id] || [];
                          const ghostCount = savedTools.filter(
                            (name) => !availableToolNames.has(name),
                          ).length;
                          const selectedCount = savedTools.length - ghostCount;
                          return (
                            <>
                              {selectedCount} of {status.tools!.length} tools
                              selected
                              {ghostCount > 0 && (
                                <span className="ml-1 text-red-500">
                                  ({ghostCount} removed)
                                </span>
                              )}
                            </>
                          );
                        })()}
                      </p>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>

        {/* Footer Stats */}
        <div className="border-t border-gray-200 dark:border-gray-700 p-6 bg-gradient-to-r from-gray-50 to-gray-100 dark:from-gray-800 dark:to-gray-750 transition-opacity duration-300 ease-in-out">
          <div className="space-y-3">
            <div className="flex justify-between items-center">
              <span className="text-sm font-medium text-gray-700 dark:text-gray-300 whitespace-nowrap">
                Enabled MCPs
              </span>
              <div className="flex items-center space-x-2">
                <div className="w-2 h-2 bg-blue-400 rounded-full flex-shrink-0"></div>
                <span className="text-lg font-bold text-blue-600 dark:text-blue-400">
                  {elements.filter((el) => el.enabled).length}
                </span>
              </div>
            </div>
            <div className="flex justify-between items-center">
              <span className="text-sm font-medium text-gray-700 dark:text-gray-300 whitespace-nowrap">
                Available
              </span>
              <div className="flex items-center space-x-2">
                <div className="w-2 h-2 bg-green-400 rounded-full flex-shrink-0"></div>
                <span className="text-lg font-bold text-green-600 dark:text-green-400">
                  {
                    Object.values(serverStatus).filter(
                      (status) => status.available === true,
                    ).length
                  }
                </span>
              </div>
            </div>
            <div className="flex justify-between items-center">
              <span className="text-sm font-medium text-gray-700 dark:text-gray-300 whitespace-nowrap">
                Total MCPs
              </span>
              <span className="text-lg font-bold text-gray-600 dark:text-gray-400">
                {elements.length}
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

import { useState, useEffect, useCallback } from 'react';
import {
  PlusIcon,
  PencilIcon,
  TrashIcon,
  XMarkIcon,
  ChevronUpIcon,
  ChevronDownIcon,
  ArrowPathIcon,
  ArrowDownTrayIcon,
} from '@heroicons/react/24/outline';
import { useQueryClient } from '@tanstack/react-query';
import { getBaseUrl } from '@helpers/utilsHelper';
import { useTilePermissions } from '@hooks/useTilePermissions';
import AgentTypeForm from './AgentTypeForm';

// Types based on backend API schema
export interface FeaturesModel {
  editable: boolean;
  user_specific: boolean;
  model_selection_open: boolean;
  hidden: boolean;
  restricted: boolean;
}

export interface SecurityModel {
  redact_conversation_message: boolean;
}

export interface AccessControlModel {
  hardcoded_admins: string[];
  user_only_roles: string[];
  tile_admin_roles: string[];
}

export interface SamplePrompt {
  id?: number;
  icon: string;
  icon_image?: string;
  text: string;
  description: string;
  display_order: number;
}

export interface QuickAction {
  id?: number;
  icon: string;
  icon_image: string;
  label: string;
  action: string;
  action_type: string;
  display_order: number;
}

export interface WelcomeConfig {
  long_description?: string;
  layout_variant?: string;
  sample_prompts_title?: string;
  sample_prompts: SamplePrompt[];
  quick_actions: QuickAction[];
  custom_section?: {
    description: string;
    button_label: string;
  };
}

export interface AgentType {
  id: number;
  agent_name: string;
  app_name: string;
  features: FeaturesModel;
  security: SecurityModel;
  access_control: AccessControlModel;
  home_description?: string;
  agent_description?: string;
  display_order: number;
  categories: string[];
  is_active: boolean;
  prompt_content?: string;
  icon_path?: string;
  route_path?: string;
  mcp_config?: {
    mcp_servers: string[];
    available_mcp_servers: string[];
  };
  welcome_config?: WelcomeConfig;
  created_by: string;
  created_at: string;
  updated_by: string;
  updated_at: string;
}

export interface AgentTypeFormData {
  agent_name: string;
  app_name: string;
  home_description: string;
  agent_description: string;
  long_description: string;
  prompt_content: string;
  display_order: number;
  icon_path: string;
  route_path: string;
  mcp_servers: string[];
  available_mcp_servers: string[];
  features: FeaturesModel;
  security: SecurityModel;
  access_control: AccessControlModel;
  categories: string[];
  sample_prompts: SamplePrompt[];
  quick_actions: QuickAction[];
  layout_variant: string;
  sample_prompts_title: string;
  custom_section_description: string;
  custom_section_button_label: string;
}

type SortField = 'app_name' | 'agent_name' | 'is_active';
type SortDirection = 'asc' | 'desc';

const defaultFeatures: FeaturesModel = {
  editable: true,
  user_specific: false,
  model_selection_open: false,
  hidden: false,
  restricted: false,
};

const defaultSecurity: SecurityModel = {
  redact_conversation_message: false,
};

const defaultAccessControl: AccessControlModel = {
  hardcoded_admins: [],
  user_only_roles: [],
  tile_admin_roles: [],
};

export const getDefaultFormData = (): AgentTypeFormData => ({
  agent_name: '',
  app_name: '',
  home_description: '',
  agent_description: '',
  long_description: '',
  prompt_content: '',
  display_order: 0,
  icon_path: '',
  route_path: '',
  mcp_servers: [],
  available_mcp_servers: [],
  features: { ...defaultFeatures },
  security: { ...defaultSecurity },
  access_control: { ...defaultAccessControl },
  categories: [],
  sample_prompts: [],
  quick_actions: [],
  layout_variant: 'grid',
  sample_prompts_title: '',
  custom_section_description: '',
  custom_section_button_label: '',
});

function extractErrorMessage(detail: unknown, fallback: string): string {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d: { msg?: string; loc?: string[] }) => `${(d.loc || []).join('.')}: ${d.msg}`)
      .join('; ');
  }
  return fallback;
}

interface AgentTypesPanelProps {
  isSuperadmin: boolean;
}

export default function AgentTypesPanel({ isSuperadmin }: AgentTypesPanelProps) {
  const queryClient = useQueryClient();
  const { permissions } = useTilePermissions();
  const [agentTypes, setAgentTypes] = useState<AgentType[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [editingAgentType, setEditingAgentType] = useState<AgentType | null>(null);
  const [includeInactive, setIncludeInactive] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [sortField, setSortField] = useState<SortField>('app_name');
  const [sortDirection, setSortDirection] = useState<SortDirection>('asc');
  const [availableMcpServers, setAvailableMcpServers] = useState<string[]>([]);
  const [formData, setFormData] = useState<AgentTypeFormData>(getDefaultFormData());
  const [loadingEdit, setLoadingEdit] = useState<string | null>(null);
  const [exportingAgent, setExportingAgent] = useState<string | null>(null);

  // Fetch available MCP servers
  const fetchMcpServers = useCallback(async () => {
    try {
      const response = await fetch(`${getBaseUrl()}/api/mcp/permissions`, {
        credentials: 'include',
      });
      if (response.ok) {
        const data = await response.json();
        setAvailableMcpServers(data.available_servers || []);
      }
    } catch (err) {
      console.error('Error fetching MCP servers:', err);
    }
  }, []);

  // Fetch agent types
  const fetchAgentTypes = useCallback(async () => {
    try {
      setLoading(true);
      const url = new URL(`${getBaseUrl()}/api/agent-types`);
      if (includeInactive) {
        url.searchParams.set('include_inactive', 'true');
      }

      const response = await fetch(url.toString(), {
        credentials: 'include',
      });

      if (response.ok) {
        const data = await response.json();
        setAgentTypes(data.agent_types || []);
        setError(null);
      } else if (response.status === 403) {
        setError('You do not have permission to manage agent types. Admin access required.');
      } else {
        const errData = await response.json().catch(() => ({}));
        setError(extractErrorMessage(errData.detail, 'Failed to load agent types'));
      }
    } catch (err) {
      setError('Failed to load agent types');
      console.error('Error fetching agent types:', err);
    } finally {
      setLoading(false);
    }
  }, [includeInactive]);

  useEffect(() => {
    fetchAgentTypes();
    fetchMcpServers();
  }, [fetchAgentTypes, fetchMcpServers]);

  const handleSubmit = async (data: AgentTypeFormData) => {
    try {
      const isEdit = !!editingAgentType;
      const url = isEdit
        ? `${getBaseUrl()}/api/agent-types/${editingAgentType.agent_name}`
        : `${getBaseUrl()}/api/agent-types`;
      const method = isEdit ? 'PUT' : 'POST';

      // Build request body
      const body: Record<string, unknown> = {
        app_name: data.app_name,
        home_description: data.home_description || null,
        agent_description: data.agent_description || null,
        prompt_content: data.prompt_content || null,
        display_order: data.display_order,
        icon_path: data.icon_path || null,
        route_path: data.route_path || null,
        mcp_servers: data.mcp_servers.length > 0 ? data.mcp_servers : null,
        available_mcp_servers: data.available_mcp_servers.length > 0 ? data.available_mcp_servers : null,
        features: data.features,
        security: data.security,
        access_control: data.access_control,
        categories: data.categories.length > 0 ? data.categories : null,
        sample_prompts: data.sample_prompts.map(({ id, ...rest }) => rest),
        quick_actions: data.quick_actions.map(({ id, ...rest }) => rest),
        welcome_config: {
          long_description: data.long_description || null,
          layout_variant: data.layout_variant || null,
          sample_prompts_title: data.sample_prompts_title || null,
          custom_section_description: data.custom_section_description || null,
          custom_section_button_label: data.custom_section_button_label || null,
        },
      };

      // Only include agent_name for create
      if (!isEdit) {
        body.agent_name = data.agent_name;
      }

      const response = await fetch(url, {
        method,
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify(body),
      });

      if (response.ok || response.status === 201) {
        await fetchAgentTypes();
        queryClient.invalidateQueries({ queryKey: ['agentTypes'] });
        queryClient.invalidateQueries({ queryKey: ['agentType', isEdit ? data.agent_name : undefined] });
        resetForm();
        setError(null);
      } else {
        const errData = await response.json().catch(() => ({}));
        setError(extractErrorMessage(errData.detail, `Failed to ${isEdit ? 'update' : 'create'} agent type`));
      }
    } catch (err) {
      setError(`Failed to ${editingAgentType ? 'update' : 'create'} agent type`);
      console.error('Error saving agent type:', err);
    }
  };

  const handleEdit = async (agentType: AgentType) => {
    // Fetch full agent config to get prompt_content (not included in list response)
    setLoadingEdit(agentType.agent_name);
    try {
      // Fetch agent type, sample prompts, and quick actions in parallel
      const [agentResponse, samplePromptsResponse, quickActionsResponse] = await Promise.all([
        fetch(`${getBaseUrl()}/api/agent-types/${agentType.agent_name}`, { credentials: 'include' }),
        fetch(`${getBaseUrl()}/api/agent-types/${agentType.agent_name}/sample-prompts`, { credentials: 'include' }),
        fetch(`${getBaseUrl()}/api/agent-types/${agentType.agent_name}/quick-actions`, { credentials: 'include' }),
      ]);

      if (agentResponse.ok) {
        const fullAgentType: AgentType = await agentResponse.json();
        setEditingAgentType(fullAgentType);

        // Get sample prompts and quick actions with their IDs from dedicated endpoints
        let samplePrompts: SamplePrompt[] = fullAgentType.welcome_config?.sample_prompts || [];
        let quickActions: QuickAction[] = fullAgentType.welcome_config?.quick_actions || [];

        if (samplePromptsResponse.ok) {
          const samplePromptsData = await samplePromptsResponse.json();
          samplePrompts = samplePromptsData.sample_prompts || [];
        }

        if (quickActionsResponse.ok) {
          const quickActionsData = await quickActionsResponse.json();
          quickActions = quickActionsData.quick_actions || [];
        }

        setFormData({
          agent_name: fullAgentType.agent_name,
          app_name: fullAgentType.app_name,
          home_description: fullAgentType.home_description || '',
          agent_description: fullAgentType.agent_description || '',
          long_description: fullAgentType.welcome_config?.long_description || '',
          prompt_content: fullAgentType.prompt_content || '',
          display_order: fullAgentType.display_order,
          icon_path: fullAgentType.icon_path || '',
          route_path: fullAgentType.route_path || '',
          mcp_servers: fullAgentType.mcp_config?.mcp_servers || [],
          available_mcp_servers: fullAgentType.mcp_config?.available_mcp_servers || [],
          features: fullAgentType.features || { ...defaultFeatures },
          security: fullAgentType.security || { ...defaultSecurity },
          access_control: fullAgentType.access_control || { ...defaultAccessControl },
          categories: fullAgentType.categories || [],
          sample_prompts: samplePrompts,
          quick_actions: quickActions,
          layout_variant: fullAgentType.welcome_config?.layout_variant || 'grid',
          sample_prompts_title: fullAgentType.welcome_config?.sample_prompts_title || '',
          custom_section_description: fullAgentType.welcome_config?.custom_section?.description || '',
          custom_section_button_label: fullAgentType.welcome_config?.custom_section?.button_label || '',
        });
        setShowForm(true);
      } else {
        setError('Failed to load agent type details');
      }
    } catch (err) {
      console.error('Error fetching agent type:', err);
      setError('Failed to load agent type details');
    } finally {
      setLoadingEdit(null);
    }
  };

  const handleDelete = async (agentName: string, hardDelete: boolean = false) => {
    const confirmMessage = hardDelete
      ? `Are you sure you want to PERMANENTLY DELETE "${agentName}"? This cannot be undone.`
      : `Are you sure you want to deactivate "${agentName}"? It can be reactivated later.`;

    // eslint-disable-next-line no-restricted-globals
    if (!confirm(confirmMessage)) {
      return;
    }

    try {
      const url = new URL(`${getBaseUrl()}/api/agent-types/${agentName}`);
      if (hardDelete) {
        url.searchParams.set('hard_delete', 'true');
      }

      const response = await fetch(url.toString(), {
        method: 'DELETE',
        credentials: 'include',
      });

      if (response.ok || response.status === 204) {
        await fetchAgentTypes();
        queryClient.invalidateQueries({ queryKey: ['agentTypes'] });
        queryClient.invalidateQueries({ queryKey: ['agentType', agentName] });
        setError(null);
      } else {
        const errData = await response.json().catch(() => ({}));
        setError(extractErrorMessage(errData.detail, 'Failed to delete agent type'));
      }
    } catch (err) {
      setError('Failed to delete agent type');
      console.error('Error deleting agent type:', err);
    }
  };

  const handleReactivate = async (agentName: string) => {
    // eslint-disable-next-line no-restricted-globals
    if (!confirm(`Are you sure you want to reactivate "${agentName}"?`)) {
      return;
    }

    try {
      const response = await fetch(
        `${getBaseUrl()}/api/agent-types/${agentName}/reactivate`,
        {
          method: 'POST',
          credentials: 'include',
        }
      );

      if (response.ok) {
        await fetchAgentTypes();
        queryClient.invalidateQueries({ queryKey: ['agentTypes'] });
        queryClient.invalidateQueries({ queryKey: ['agentType', agentName] });
        setError(null);
      } else {
        const errData = await response.json().catch(() => ({}));
        setError(extractErrorMessage(errData.detail, 'Failed to reactivate agent type'));
      }
    } catch (err) {
      setError('Failed to reactivate agent type');
      console.error('Error reactivating agent type:', err);
    }
  };

  const handleExportConversations = async (agentName: string) => {
    setExportingAgent(agentName);
    try {
      const response = await fetch(
        `${getBaseUrl()}/api/agent-types/${agentName}/export-conversations`,
        { method: 'GET', credentials: 'include' }
      );

      if (response.ok) {
        const blob = await response.blob();
        const url = window.URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = `${agentName}_conversations.zip`;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        window.URL.revokeObjectURL(url);
      } else {
        const errData = await response.json().catch(() => ({}));
        setError(extractErrorMessage(errData.detail, 'Failed to export conversations'));
      }
    } catch (err) {
      setError('Failed to export conversations');
    } finally {
      setExportingAgent(null);
    }
  };

  const resetForm = () => {
    setShowForm(false);
    setEditingAgentType(null);
    setFormData(getDefaultFormData());
  };

  const initializeNewForm = () => {
    setEditingAgentType(null);
    setFormData(getDefaultFormData());
    setShowForm(true);
  };

  const handleSort = (field: SortField) => {
    if (sortField === field) {
      setSortDirection(sortDirection === 'asc' ? 'desc' : 'asc');
    } else {
      setSortField(field);
      setSortDirection('asc');
    }
  };

  // Filter agents based on user permissions
  // Superadmins see all agents, regular admins only see agents they're admin for
  const adminAgentNames = permissions?.admin_agent_names || [];
  const userAccessibleAgentTypes = agentTypes.filter((at) => {
    if (isSuperadmin) return true;
    return adminAgentNames.includes(at.agent_name);
  });

  // Filter and sort agent types
  const filteredAndSortedAgentTypes = [...userAccessibleAgentTypes]
    .filter((at) => {
      if (!searchQuery) return true;
      const query = searchQuery.toLowerCase();
      return (
        at.app_name.toLowerCase().includes(query) ||
        at.agent_name.toLowerCase().includes(query) ||
        (at.home_description?.toLowerCase().includes(query) ?? false) ||
        (at.agent_description?.toLowerCase().includes(query) ?? false)
      );
    })
    .sort((a, b) => {
      let aValue: string | number | boolean = a[sortField];
      let bValue: string | number | boolean = b[sortField];

      if (typeof aValue === 'string') {
        aValue = aValue.toLowerCase();
        bValue = (bValue as string).toLowerCase();
      }

      if (aValue < bValue) return sortDirection === 'asc' ? -1 : 1;
      if (aValue > bValue) return sortDirection === 'asc' ? 1 : -1;
      return 0;
    });

  const SortIcon = ({ field }: { field: SortField }) => {
    if (sortField !== field) {
      return (
        <div className="inline-flex flex-col ml-1 opacity-30">
          <ChevronUpIcon className="h-3 w-3 -mb-1" />
          <ChevronDownIcon className="h-3 w-3" />
        </div>
      );
    }
    return sortDirection === 'asc' ? (
      <ChevronUpIcon className="h-4 w-4 inline ml-1" />
    ) : (
      <ChevronDownIcon className="h-4 w-4 inline ml-1" />
    );
  };

  const getStatusBadge = (agentType: AgentType) => {
    if (!agentType.is_active) {
      return (
        <span className="px-2 py-1 text-xs font-medium rounded-full bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-300">
          Inactive
        </span>
      );
    }
    return (
      <span className="px-2 py-1 text-xs font-medium rounded-full bg-green-100 text-green-800 dark:bg-green-900/30 dark:text-green-300">
        Active
      </span>
    );
  };

  if (loading) {
    return (
      <div className="p-6">
        <div className="max-w-7xl mx-auto">
          <div className="text-center py-12">
            <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-[#00B14F] mx-auto"></div>
            <p className="mt-4 text-gray-600 dark:text-gray-400">
              Loading agent types...
            </p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="p-6 min-h-full bg-gray-100 dark:bg-gray-900">
      <div className="max-w-7xl mx-auto">
        {/* Header */}
        <div className="mb-8">
          <h2 className="text-2xl font-bold text-gray-900 dark:text-white mb-2">
            Agent Type Management
          </h2>
          <p className="text-gray-600 dark:text-gray-400">
            Manage OmniAgent agent types (tiles) displayed on the dashboard. Configure
            names, prompts, MCP servers, and access controls.
          </p>
        </div>

        {/* Error Message */}
        {error && (
          <div className="mb-6 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg p-4">
            <p className="text-red-800 dark:text-red-200">{error}</p>
          </div>
        )}

        {/* Actions Bar */}
        {!showForm && (
          <div className="mb-6 flex flex-wrap gap-4 items-center justify-between">
            <div className="flex items-center gap-4">
              {/* Only superadmins can create new agent types */}
              {isSuperadmin && (
                <button
                  onClick={initializeNewForm}
                  className="flex items-center gap-2 bg-[#00B14F] hover:bg-[#009640] text-white px-4 py-2 rounded-lg transition-colors"
                >
                  <PlusIcon className="h-5 w-5" />
                  Create New Agent Type
                </button>
              )}
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={includeInactive}
                  onChange={(e) => setIncludeInactive(e.target.checked)}
                  className="w-4 h-4 text-[#00B14F] border-gray-300 rounded focus:ring-[#00B14F]"
                />
                <span className="text-sm text-gray-700 dark:text-gray-300">
                  Show inactive
                </span>
              </label>
            </div>
            <div className="flex items-center gap-2">
              <input
                type="text"
                placeholder="Search by name or description..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="px-4 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-[#00B14F] focus:border-transparent w-64"
              />
            </div>
          </div>
        )}

        {/* Form */}
        {showForm && (
          <AgentTypeForm
            formData={formData}
            setFormData={setFormData}
            onSubmit={handleSubmit}
            onCancel={resetForm}
            isEditing={!!editingAgentType}
            availableMcpServers={availableMcpServers}
          />
        )}

        {/* Agent Types List */}
        {!showForm && (
          <div className="bg-white dark:bg-gray-800 rounded-lg shadow-md overflow-hidden">
            <div className="px-6 py-4 border-b border-gray-200 dark:border-gray-700">
              <h3 className="text-lg font-semibold text-gray-900 dark:text-white">
                All Agent Types ({filteredAndSortedAgentTypes.length})
              </h3>
            </div>

            {filteredAndSortedAgentTypes.length === 0 ? (
              <div className="p-12 text-center">
                <p className="text-gray-500 dark:text-gray-400">
                  {searchQuery
                    ? 'No agent types match your search'
                    : 'No agent types found'}
                </p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead className="bg-gray-50 dark:bg-gray-700">
                    <tr>
                      <th
                        className="px-6 py-3 text-left text-xs font-medium text-gray-500 dark:text-gray-300 uppercase tracking-wider cursor-pointer hover:bg-gray-100 dark:hover:bg-gray-600 select-none"
                        onClick={() => handleSort('app_name')}
                      >
                        <div className="flex items-center">
                          App Name
                          <SortIcon field="app_name" />
                        </div>
                      </th>
                      <th
                        className="px-6 py-3 text-left text-xs font-medium text-gray-500 dark:text-gray-300 uppercase tracking-wider cursor-pointer hover:bg-gray-100 dark:hover:bg-gray-600 select-none"
                        onClick={() => handleSort('agent_name')}
                      >
                        <div className="flex items-center">
                          Agent Name
                          <SortIcon field="agent_name" />
                        </div>
                      </th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 dark:text-gray-300 uppercase tracking-wider">
                        Description
                      </th>
                      <th
                        className="px-6 py-3 text-left text-xs font-medium text-gray-500 dark:text-gray-300 uppercase tracking-wider cursor-pointer hover:bg-gray-100 dark:hover:bg-gray-600 select-none"
                        onClick={() => handleSort('is_active')}
                      >
                        <div className="flex items-center">
                          Status
                          <SortIcon field="is_active" />
                        </div>
                      </th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 dark:text-gray-300 uppercase tracking-wider">
                        Flags
                      </th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 dark:text-gray-300 uppercase tracking-wider">
                        Actions
                      </th>
                    </tr>
                  </thead>
                  <tbody className="bg-white dark:bg-gray-800 divide-y divide-gray-200 dark:divide-gray-700">
                    {filteredAndSortedAgentTypes.map((agentType) => (
                      <tr
                        key={agentType.id}
                        className={`hover:bg-gray-50 dark:hover:bg-gray-700/50 ${
                          !agentType.is_active ? 'opacity-60' : ''
                        }`}
                      >
                        <td className="px-6 py-4">
                          <div className="flex items-center gap-2 text-sm font-medium text-gray-900 dark:text-white">
                            {agentType.icon_path && (agentType.icon_path.startsWith('/') || agentType.icon_path.startsWith('http')) ? (
                              <img src={agentType.icon_path} alt="" className="w-6 h-6 object-contain rounded flex-shrink-0" />
                            ) : null}
                            {agentType.app_name}
                          </div>
                        </td>
                        <td className="px-6 py-4">
                          <code className="text-sm text-gray-600 dark:text-gray-400 bg-gray-100 dark:bg-gray-700 px-2 py-1 rounded">
                            {agentType.agent_name}
                          </code>
                        </td>
                        <td className="px-6 py-4">
                          <div className="text-sm text-gray-500 dark:text-gray-400 line-clamp-2 max-w-xs">
                            {agentType.home_description || agentType.agent_description || '-'}
                          </div>
                        </td>
                        <td className="px-6 py-4 whitespace-nowrap">
                          {getStatusBadge(agentType)}
                        </td>
                        <td className="px-6 py-4">
                          <div className="flex flex-wrap gap-1">
                            {agentType.features?.hidden && (
                              <span className="px-2 py-0.5 text-xs font-medium rounded bg-gray-200 text-gray-700 dark:bg-gray-600 dark:text-gray-300">
                                Hidden
                              </span>
                            )}
                            {agentType.features?.restricted && (
                              <span className="px-2 py-0.5 text-xs font-medium rounded bg-yellow-100 text-yellow-800 dark:bg-yellow-900/30 dark:text-yellow-300">
                                Restricted
                              </span>
                            )}
                            {agentType.features?.user_specific && (
                              <span className="px-2 py-0.5 text-xs font-medium rounded bg-blue-100 text-blue-800 dark:bg-blue-900/30 dark:text-blue-300">
                                User-specific
                              </span>
                            )}
                          </div>
                        </td>
                        <td className="px-6 py-4 whitespace-nowrap text-sm">
                          <div className="flex gap-2">
                            <button
                              onClick={() => handleEdit(agentType)}
                              disabled={loadingEdit === agentType.agent_name}
                              className="text-blue-600 hover:text-blue-800 dark:text-blue-400 dark:hover:text-blue-300 disabled:opacity-50"
                              title="Edit"
                            >
                              {loadingEdit === agentType.agent_name ? (
                                <div className="animate-spin rounded-full h-5 w-5 border-b-2 border-blue-600 dark:border-blue-400" />
                              ) : (
                                <PencilIcon className="h-5 w-5" />
                              )}
                            </button>
                            {agentType.is_active ? (
                              <>
                                <button
                                  onClick={() => handleExportConversations(agentType.agent_name)}
                                  disabled={exportingAgent === agentType.agent_name}
                                  className="text-gray-600 hover:text-gray-800 dark:text-gray-400 dark:hover:text-gray-300 disabled:opacity-50"
                                  title="Export conversations"
                                >
                                  {exportingAgent === agentType.agent_name ? (
                                    <div className="animate-spin rounded-full h-5 w-5 border-b-2 border-gray-600 dark:border-gray-400" />
                                  ) : (
                                    <ArrowDownTrayIcon className="h-5 w-5" />
                                  )}
                                </button>
                                <button
                                  onClick={() => handleDelete(agentType.agent_name, false)}
                                  className="text-orange-600 hover:text-orange-800 dark:text-orange-400 dark:hover:text-orange-300"
                                  title="Deactivate"
                                >
                                  <TrashIcon className="h-5 w-5" />
                                </button>
                              </>
                            ) : (
                              <>
                                <button
                                  onClick={() => handleReactivate(agentType.agent_name)}
                                  className="text-green-600 hover:text-green-800 dark:text-green-400 dark:hover:text-green-300"
                                  title="Reactivate"
                                >
                                  <ArrowPathIcon className="h-5 w-5" />
                                </button>
                                <button
                                  onClick={() => handleDelete(agentType.agent_name, true)}
                                  className="text-red-600 hover:text-red-800 dark:text-red-400 dark:hover:text-red-300"
                                  title="Permanently Delete"
                                >
                                  <XMarkIcon className="h-5 w-5" />
                                </button>
                              </>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

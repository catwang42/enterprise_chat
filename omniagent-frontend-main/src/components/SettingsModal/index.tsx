import React, { useState, useEffect } from 'react';
import { IoClose, IoDocument } from 'react-icons/io5';
import { FiBook, FiSave, FiFileText, FiEye, FiEdit } from 'react-icons/fi';
import { HiCog, HiLockClosed, HiTrash, HiPlus } from 'react-icons/hi';
import { getUsername } from '@src/utils/auth';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import rehypeRaw from 'rehype-raw';
import SystemContextModal from '@components/SystemContextModal';
import {
  AgentType,
  MCPConfiguration,
  MCPConfigurationResponse,
  SetMCPConfigurationRequest,
  ToolSelectionsMap,
} from '@src/types/chat';
import {
  getAllMCPConfigurations,
  setMCPConfiguration,
  deleteMCPConfiguration,
} from '@services/chatService';
import { getBaseUrl } from '@helpers/utilsHelper';
import { useTilePermissions } from '@hooks/useTilePermissions';
import { applications } from '@src/routes/home';

interface SettingsModalProps {
  isOpen: boolean;
  onClose: () => void;
  /** If provided, the modal will open directly to this section (e.g. 'system-prompts') */
  initialSection?: string;
  /** If provided, the system-prompts tile dropdown will auto-select this agent on open */
  initialAgent?: string;
}

interface SystemPromptInfo {
  agent_name: string;
  display_name: string;
  file_name: string;
  exists: boolean;
  size_bytes?: number;
  last_modified?: string;
}

const BASE_SECTIONS = [
  { id: 'rules', name: 'Rules', icon: <FiBook className="w-5 h-5" /> },
  {
    id: 'system-prompts',
    name: 'System Prompts',
    icon: <FiFileText className="w-5 h-5" />,
  },
];

export default function SettingsModal({
  isOpen,
  onClose,
  initialSection,
  initialAgent,
}: SettingsModalProps) {
  const [activeSection, setActiveSection] = useState('rules');

  // Fetch tile permissions for filtering system prompts
  const { canViewTile } = useTilePermissions();

  // State for user rules
  const [userRules, setUserRules] = useState({
    content: '',
    loading: false,
    saving: false,
    saveMessage: '',
    hasLoaded: false,
    isPreviewOpen: false,
    isEditMode: false,
  });

  // State for system prompts
  const [systemPrompts, setSystemPrompts] = useState<{
    availablePrompts: SystemPromptInfo[];
    selectedAgent: string;
    currentContent: string;
    originalContent: string;
    isPreviewOpen: boolean;
    isEditMode: boolean;
    loading: boolean;
    saving: boolean;
    saveMessage: string;
    hasLoaded: boolean;
    permissions: {
      can_edit: boolean;
      can_view: boolean;
      username: string;
    } | null;
  }>({
    availablePrompts: [],
    selectedAgent: '',
    currentContent: '',
    originalContent: '',
    isPreviewOpen: false,
    isEditMode: false,
    loading: false,
    saving: false,
    saveMessage: '',
    hasLoaded: false,
    permissions: null,
  });

  // State for system context modal
  const [systemContextModal, setSystemContextModal] = useState({
    isOpen: false,
    agentName: '',
    agentDisplayName: '',
  });

  // State for MCP admin
  const [mcpAdmin, setMcpAdmin] = useState<{
    configurations: MCPConfiguration[];
    loading: boolean;
    saving: boolean;
    saveMessage: string;
    hasLoaded: boolean;
    editingAgent: string | null;
    editForm: {
      mcp_servers: string[];
      mcp_ranking: Array<{ id: string; rank: number }>;
      tool_selections: ToolSelectionsMap;
      tool_ranking: Record<string, Array<{ id: string; rank: number }>>;
    };
    showCreateForm: boolean;
    createAgent: string;
  }>({
    configurations: [],
    loading: false,
    saving: false,
    saveMessage: '',
    hasLoaded: false,
    editingAgent: null,
    editForm: {
      mcp_servers: [],
      mcp_ranking: [],
      tool_selections: {},
      tool_ranking: {},
    },
    showCreateForm: false,
    createAgent: '',
  });

  const handleUserRulesChange = (value: string) => {
    setUserRules((prev) => ({ ...prev, content: value, saveMessage: '' }));
  };

  const toggleUserRulesPreview = () => {
    setUserRules((prev) => ({ ...prev, isPreviewOpen: !prev.isPreviewOpen }));
  };

  const toggleUserRulesEditMode = () => {
    setUserRules((prev) => ({ ...prev, isEditMode: !prev.isEditMode }));
  };

  // System prompts handlers
  const handleSystemPromptContentChange = (value: string) => {
    setSystemPrompts((prev) => ({
      ...prev,
      currentContent: value,
      saveMessage: '',
    }));
  };

  const handleAgentSelection = (agentName: string) => {
    setSystemPrompts((prev) => ({
      ...prev,
      selectedAgent: agentName,
      saveMessage: '',
      permissions: null,
      isEditMode: false,
    }));
    if (agentName) {
      loadSystemPromptContent(agentName);
      loadUserPermissions(agentName);
    }
  };

  const togglePreview = () => {
    setSystemPrompts((prev) => ({
      ...prev,
      isPreviewOpen: !prev.isPreviewOpen,
    }));
  };

  const toggleEditMode = () => {
    setSystemPrompts((prev) => {
      // Only allow edit mode if user has edit permissions
      if (!prev.permissions?.can_edit && !prev.isEditMode) {
        return prev; // Don't toggle if no edit permission
      }

      // If entering edit mode, save the current content as original
      if (!prev.isEditMode) {
        return {
          ...prev,
          isEditMode: true,
          originalContent: prev.currentContent,
        };
      }
      // If canceling edit mode, restore the original content
      return {
        ...prev,
        isEditMode: false,
        currentContent: prev.originalContent,
        saveMessage: '',
      };
    });
  };

  // System context handlers
  const openSystemContextModal = () => {
    if (systemPrompts.selectedAgent) {
      const selectedPrompt = systemPrompts.availablePrompts.find(
        (p) => p.agent_name === systemPrompts.selectedAgent,
      );
      setSystemContextModal({
        isOpen: true,
        agentName: systemPrompts.selectedAgent,
        agentDisplayName:
          selectedPrompt?.display_name || systemPrompts.selectedAgent,
      });
    }
  };

  const closeSystemContextModal = () => {
    setSystemContextModal((prev) => ({ ...prev, isOpen: false }));
  };

  // Function to load available system prompts
  const loadAvailableSystemPrompts = async () => {
    setSystemPrompts((prev) => ({ ...prev, loading: true, saveMessage: '' }));

    try {
      const response = await fetch(`${getBaseUrl()}/api/system-prompts/`, {
        credentials: 'include',
      });
      if (response.ok) {
        const prompts = await response.json();
        setSystemPrompts((prev) => ({
          ...prev,
          availablePrompts: prompts,
          loading: false,
          hasLoaded: true,
        }));
      } else {
        setSystemPrompts((prev) => ({
          ...prev,
          loading: false,
          saveMessage: 'Error loading available prompts',
          hasLoaded: true,
        }));
      }
    } catch (error) {
      console.error('Error loading available prompts:', error);
      setSystemPrompts((prev) => ({
        ...prev,
        loading: false,
        saveMessage: `Error: ${error instanceof Error ? error.message : 'Network error'}`,
        hasLoaded: true,
      }));
    }
  };

  // Function to load system prompt content
  const loadSystemPromptContent = async (agentName: string) => {
    setSystemPrompts((prev) => ({ ...prev, loading: true, saveMessage: '' }));

    try {
      const response = await fetch(
        `${getBaseUrl()}/api/system-prompts/${agentName}`,
        {
          credentials: 'include',
        },
      );
      if (response.ok) {
        const promptData = await response.json();
        setSystemPrompts((prev) => ({
          ...prev,
          currentContent: promptData.content,
          originalContent: promptData.content,
          loading: false,
        }));
      } else if (response.status === 404) {
        setSystemPrompts((prev) => ({
          ...prev,
          currentContent: '',
          originalContent: '',
          loading: false,
          saveMessage: 'Prompt file not found',
        }));
      } else if (response.status === 403) {
        const errorData = await response.json();
        setSystemPrompts((prev) => ({
          ...prev,
          currentContent: '',
          originalContent: '',
          loading: false,
          saveMessage: `❌ Access denied: ${errorData.detail || "You don't have permission to view this system prompt"}`,
        }));
      } else {
        setSystemPrompts((prev) => ({
          ...prev,
          loading: false,
          saveMessage: 'Error loading prompt content',
        }));
      }
    } catch (error) {
      console.error('Error loading prompt content:', error);
      setSystemPrompts((prev) => ({
        ...prev,
        loading: false,
        saveMessage: `Error: ${error instanceof Error ? error.message : 'Network error'}`,
      }));
    }
  };

  // Function to load user permissions for a specific agent
  const loadUserPermissions = async (agentName: string) => {
    try {
      const response = await fetch(
        `${getBaseUrl()}/api/system-prompts/permissions/${agentName}`,
        {
          credentials: 'include',
        },
      );
      if (response.ok) {
        const permissions = await response.json();
        setSystemPrompts((prev) => ({
          ...prev,
          permissions,
        }));
      } else {
        console.error('Error loading permissions:', response.status);
        setSystemPrompts((prev) => ({
          ...prev,
          permissions: {
            can_edit: false,
            can_view: false,
            username: 'unknown',
          },
        }));
      }
    } catch (error) {
      console.error('Error loading permissions:', error);
      setSystemPrompts((prev) => ({
        ...prev,
        permissions: { can_edit: false, can_view: false, username: 'unknown' },
      }));
    }
  };

  // Function to save system prompt
  const saveSystemPrompt = async () => {
    if (!systemPrompts.selectedAgent) {
      setSystemPrompts((prev) => ({
        ...prev,
        saveMessage: 'Please select an agent first',
      }));
      return;
    }

    setSystemPrompts((prev) => ({ ...prev, saving: true, saveMessage: '' }));

    try {
      const response = await fetch(
        `${getBaseUrl()}/api/system-prompts/${systemPrompts.selectedAgent}`,
        {
          method: 'PUT',
          credentials: 'include',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            content: systemPrompts.currentContent,
          }),
        },
      );

      if (response.ok) {
        setSystemPrompts((prev) => ({
          ...prev,
          saving: false,
          saveMessage: '✓ System prompt saved successfully',
          isEditMode: false,
          originalContent: prev.currentContent,
        }));
      } else if (response.status === 403) {
        const errorData = await response.json();
        setSystemPrompts((prev) => ({
          ...prev,
          saving: false,
          saveMessage: `❌ Permission denied: ${errorData.detail || 'You do not have permission to edit this prompt'}`,
        }));
      } else {
        setSystemPrompts((prev) => ({
          ...prev,
          saving: false,
          saveMessage: 'Error saving system prompt',
        }));
      }
    } catch (error) {
      console.error('Error saving system prompt:', error);
      setSystemPrompts((prev) => ({
        ...prev,
        saving: false,
        saveMessage: `Error: ${error instanceof Error ? error.message : 'Network error'}`,
      }));
    }
  };

  // Function to load user rules from backend
  const loadUserRules = async () => {
    const username = await getUsername();
    if (!username) {
      setUserRules((prev) => ({
        ...prev,
        saveMessage: 'Username not found in session',
        hasLoaded: true,
      }));
      return;
    }

    setUserRules((prev) => ({ ...prev, loading: true, saveMessage: '' }));

    try {
      const response = await fetch(
        `${getBaseUrl()}/api/user-rules/${encodeURIComponent(username)}`,
        {
          credentials: 'include',
        },
      );

      if (response.ok) {
        const result = await response.json();
        if (result) {
          setUserRules((prev) => ({
            ...prev,
            content: result.rules_content || '',
            loading: false,
            hasLoaded: true,
          }));
        } else {
          // No rules found for this user
          setUserRules((prev) => ({
            ...prev,
            content: '',
            loading: false,
            hasLoaded: true,
          }));
        }
      } else if (response.status === 404) {
        // No rules found
        setUserRules((prev) => ({
          ...prev,
          content: '',
          loading: false,
          hasLoaded: true,
        }));
      } else {
        setUserRules((prev) => ({
          ...prev,
          loading: false,
          saveMessage: 'Error loading user rules',
          hasLoaded: true,
        }));
      }
    } catch (error) {
      console.error('Error loading user rules:', error);
      setUserRules((prev) => ({
        ...prev,
        loading: false,
        saveMessage: `Error: ${error instanceof Error ? error.message : 'Network error'}`,
        hasLoaded: true,
      }));
    }
  };

  // Function to save user rules
  const saveUserRules = async () => {
    const username = await getUsername();
    if (!username) {
      setUserRules((prev) => ({
        ...prev,
        saveMessage: 'Error: Username not found in session',
      }));
      return;
    }

    setUserRules((prev) => ({ ...prev, saving: true, saveMessage: '' }));

    try {
      const response = await fetch(`${getBaseUrl()}/api/user-rules/`, {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
        },
        credentials: 'include',
        body: JSON.stringify({
          username,
          rules_content: userRules.content,
        }),
      });

      if (response.ok) {
        const result = await response.json();
        setUserRules((prev) => ({
          ...prev,
          saving: false,
          saveMessage: '✓ User rules saved successfully',
          isEditMode: false,
        }));
      } else {
        const error = await response.json();
        setUserRules((prev) => ({
          ...prev,
          saving: false,
          saveMessage: `Error: ${error.detail || 'Failed to save user rules'}`,
        }));
      }
    } catch (error) {
      console.error('Error saving user rules:', error);
      setUserRules((prev) => ({
        ...prev,
        saving: false,
        saveMessage: `Error: ${error instanceof Error ? error.message : 'Network error'}`,
      }));
    }
  };

  // ============== MCP ADMIN FUNCTIONS ==============

  const loadMCPConfigurations = async () => {
    setMcpAdmin((prev) => ({ ...prev, loading: true, saveMessage: '' }));

    try {
      const configurations = await getAllMCPConfigurations();
      if (configurations) {
        setMcpAdmin((prev) => ({
          ...prev,
          configurations,
          loading: false,
          hasLoaded: true,
        }));
      } else {
        setMcpAdmin((prev) => ({
          ...prev,
          loading: false,
          saveMessage: 'Error: Failed to load MCP configurations',
        }));
      }
    } catch (error) {
      console.error('Error loading MCP configurations:', error);
      setMcpAdmin((prev) => ({
        ...prev,
        loading: false,
        saveMessage: `Error: ${error instanceof Error ? error.message : 'Network error'}`,
      }));
    }
  };

  const handleCreateMCPConfiguration = async () => {
    if (!mcpAdmin.createAgent.trim()) {
      setMcpAdmin((prev) => ({
        ...prev,
        saveMessage: 'Error: Please select an agent',
      }));
      return;
    }

    if (mcpAdmin.editForm.mcp_servers.length === 0) {
      setMcpAdmin((prev) => ({
        ...prev,
        saveMessage: 'Error: Please select at least one MCP server',
      }));
      return;
    }

    setMcpAdmin((prev) => ({ ...prev, saving: true, saveMessage: '' }));

    try {
      const request: SetMCPConfigurationRequest = {
        mcp_servers: mcpAdmin.editForm.mcp_servers,
        mcp_ranking:
          mcpAdmin.editForm.mcp_ranking.length > 0
            ? mcpAdmin.editForm.mcp_ranking
            : undefined,
        tool_selections:
          Object.keys(mcpAdmin.editForm.tool_selections).length > 0
            ? mcpAdmin.editForm.tool_selections
            : undefined,
        tool_ranking:
          Object.keys(mcpAdmin.editForm.tool_ranking).length > 0
            ? mcpAdmin.editForm.tool_ranking
            : undefined,
        is_admin_config: true,
      };

      const response = await setMCPConfiguration(mcpAdmin.createAgent, request);

      if (response?.success) {
        setMcpAdmin((prev) => ({
          ...prev,
          saving: false,
          saveMessage: '✓ MCP configuration created successfully',
          showCreateForm: false,
          createAgent: '',
          editForm: {
            mcp_servers: [],
            mcp_ranking: [],
            tool_selections: {},
            tool_ranking: {},
          },
        }));
        // Reload configurations
        loadMCPConfigurations();
      } else {
        setMcpAdmin((prev) => ({
          ...prev,
          saving: false,
          saveMessage: `Error: ${response?.message || 'Failed to create MCP configuration'}`,
        }));
      }
    } catch (error) {
      console.error('Error creating MCP configuration:', error);
      setMcpAdmin((prev) => ({
        ...prev,
        saving: false,
        saveMessage: `Error: ${error instanceof Error ? error.message : 'Network error'}`,
      }));
    }
  };

  const handleUpdateMCPConfiguration = async (agentName: string) => {
    if (mcpAdmin.editForm.mcp_servers.length === 0) {
      setMcpAdmin((prev) => ({
        ...prev,
        saveMessage: 'Error: Please select at least one MCP server',
      }));
      return;
    }

    setMcpAdmin((prev) => ({ ...prev, saving: true, saveMessage: '' }));

    try {
      const request: SetMCPConfigurationRequest = {
        mcp_servers: mcpAdmin.editForm.mcp_servers,
        mcp_ranking:
          mcpAdmin.editForm.mcp_ranking.length > 0
            ? mcpAdmin.editForm.mcp_ranking
            : undefined,
        tool_selections:
          Object.keys(mcpAdmin.editForm.tool_selections).length > 0
            ? mcpAdmin.editForm.tool_selections
            : undefined,
        tool_ranking:
          Object.keys(mcpAdmin.editForm.tool_ranking).length > 0
            ? mcpAdmin.editForm.tool_ranking
            : undefined,
        is_admin_config: true,
      };

      const response = await setMCPConfiguration(agentName, request);

      if (response?.success) {
        setMcpAdmin((prev) => ({
          ...prev,
          saving: false,
          saveMessage: '✓ MCP configuration updated successfully',
          editingAgent: null,
          editForm: {
            mcp_servers: [],
            mcp_ranking: [],
            tool_selections: {},
            tool_ranking: {},
          },
        }));
        // Reload configurations
        loadMCPConfigurations();
      } else {
        setMcpAdmin((prev) => ({
          ...prev,
          saving: false,
          saveMessage: `Error: ${response?.message || 'Failed to update MCP configuration'}`,
        }));
      }
    } catch (error) {
      console.error('Error updating MCP configuration:', error);
      setMcpAdmin((prev) => ({
        ...prev,
        saving: false,
        saveMessage: `Error: ${error instanceof Error ? error.message : 'Network error'}`,
      }));
    }
  };

  const handleDeleteMCPConfiguration = async (agentName: string) => {
    if (
      !window.confirm(
        `Are you sure you want to delete the MCP configuration for ${agentName}? This will unlock the agent's MCP selection.`,
      )
    ) {
      return;
    }

    setMcpAdmin((prev) => ({ ...prev, saving: true, saveMessage: '' }));

    try {
      const response = await deleteMCPConfiguration(agentName);

      if (response?.success) {
        setMcpAdmin((prev) => ({
          ...prev,
          saving: false,
          saveMessage: '✓ MCP configuration deleted successfully',
        }));
        // Reload configurations
        loadMCPConfigurations();
      } else {
        setMcpAdmin((prev) => ({
          ...prev,
          saving: false,
          saveMessage: `Error: ${response?.message || 'Failed to delete MCP configuration'}`,
        }));
      }
    } catch (error) {
      console.error('Error deleting MCP configuration:', error);
      setMcpAdmin((prev) => ({
        ...prev,
        saving: false,
        saveMessage: `Error: ${error instanceof Error ? error.message : 'Network error'}`,
      }));
    }
  };

  const startEditingMCPConfiguration = (config: MCPConfiguration) => {
    setMcpAdmin((prev) => ({
      ...prev,
      editingAgent: config.agent_name,
      editForm: {
        mcp_servers: [...config.mcp_servers],
        mcp_ranking: config.mcp_ranking ? [...config.mcp_ranking] : [],
        tool_selections: config.tool_selections
          ? { ...config.tool_selections }
          : {},
        tool_ranking: config.tool_ranking ? { ...config.tool_ranking } : {},
      },
      saveMessage: '',
    }));
  };

  const cancelEditingMCPConfiguration = () => {
    setMcpAdmin((prev) => ({
      ...prev,
      editingAgent: null,
      editForm: {
        mcp_servers: [],
        mcp_ranking: [],
        tool_selections: {},
        tool_ranking: {},
      },
      saveMessage: '',
    }));
  };

  // Load data when sections are accessed
  const handleSectionChange = (sectionId: string) => {
    setActiveSection(sectionId);
    if (sectionId === 'rules' && !userRules.hasLoaded) {
      loadUserRules();
    } else if (sectionId === 'system-prompts' && !systemPrompts.hasLoaded) {
      loadAvailableSystemPrompts();
    }
  };

  // Navigate to initialSection when modal opens externally
  useEffect(() => {
    if (isOpen && initialSection) {
      handleSectionChange(initialSection);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, initialSection]);

  // Auto-select the active agent once the tile list has loaded
  useEffect(() => {
    if (
      systemPrompts.hasLoaded &&
      initialAgent &&
      !systemPrompts.selectedAgent
    ) {
      handleAgentSelection(initialAgent);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [systemPrompts.hasLoaded, initialAgent]);

  if (!isOpen) return null;

  // Use base sections only (credentials and message-banners moved to Admin Panel)
  const SECTIONS = BASE_SECTIONS;

  return (
    <div className="fixed inset-0 bg-black bg-opacity-50 z-[9998] flex items-center justify-center">
      <div className="bg-white rounded-lg w-[80vw] max-w-6xl h-[80vh] flex overflow-hidden">
        {/* Sidebar */}
        <div className="w-64 border-r border-gray-200 p-4">
          <div className="text-xl font-semibold mb-6">Settings</div>
          <nav>
            {SECTIONS.map((section) => (
              <button
                key={section.id}
                onClick={() => handleSectionChange(section.id)}
                className={`w-full flex items-center gap-3 px-3 py-2 rounded-lg text-left mb-1 ${
                  activeSection === section.id
                    ? 'bg-gray-100 text-gray-900'
                    : 'text-gray-600 hover:bg-gray-50'
                }`}
              >
                {section.icon}
                <span>{section.name}</span>
              </button>
            ))}
          </nav>
        </div>

        {/* Content */}
        <div className="flex-1 p-6 overflow-y-auto">
          <div className="flex justify-between items-center mb-6">
            <h2 className="text-2xl font-semibold text-gray-900">
              {SECTIONS.find((s) => s.id === activeSection)?.name}
            </h2>
            <button
              onClick={onClose}
              className="p-2 hover:bg-gray-100 rounded-full"
            >
              <IoClose size={24} className="text-gray-500" />
            </button>
          </div>

          {/* Rules Section Content */}
          {activeSection === 'rules' && (
            <div className="space-y-8">
              <div>
                <p className="text-gray-600 text-lg">
                  Rules provide more context to AI models to help them follow
                  your personal preferences and operate more efficiently in your
                  codebase.{' '}
                  <a href="#" className="text-blue-500 hover:underline">
                    Learn more about Rules
                  </a>
                </p>
              </div>

              {/* User Rules */}
              <div>
                <h2 className="text-2xl font-semibold mb-4 text-gray-900">
                  User Rules
                </h2>

                {userRules.loading && !userRules.hasLoaded && (
                  <div className="mb-4 text-blue-600 flex items-center gap-2">
                    <span className="animate-spin">⟳</span>
                    <span>Loading your rules...</span>
                  </div>
                )}

                {/* Action Buttons */}
                <div className="mb-6 flex gap-3">
                  <button
                    onClick={toggleUserRulesPreview}
                    className="px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 flex items-center gap-2"
                    disabled={userRules.loading}
                  >
                    <FiEye className="w-4 h-4" />
                    Preview
                  </button>
                  <button
                    onClick={toggleUserRulesEditMode}
                    className={`px-4 py-2 rounded-lg flex items-center gap-2 ${
                      userRules.isEditMode
                        ? 'bg-gray-100 text-gray-700 hover:bg-gray-200'
                        : 'bg-blue-100 text-blue-700 hover:bg-blue-200'
                    }`}
                    disabled={userRules.loading || userRules.saving}
                  >
                    <FiEdit className="w-4 h-4" />
                    {userRules.isEditMode ? 'Cancel Edit' : 'Edit'}
                  </button>
                </div>

                {/* Edit Mode */}
                {userRules.isEditMode && (
                  <div className="space-y-4">
                    <div>
                      <label className="block text-sm font-medium text-gray-700 mb-2">
                        User Rules Content
                      </label>
                      <textarea
                        value={userRules.content}
                        onChange={(e) => handleUserRulesChange(e.target.value)}
                        placeholder='e.g., "Always output answers in Portuguese, prefer terse answers, always use functional code"'
                        className="w-full h-64 bg-white border border-gray-300 rounded-lg p-6 text-gray-700 placeholder-gray-400 text-lg focus:outline-none focus:border-gray-400 focus:ring-1 focus:ring-gray-400 resize-y min-h-[16rem]"
                        disabled={userRules.loading}
                      />
                    </div>

                    <div className="flex justify-between items-center">
                      <div className="flex-1">
                        {userRules.saveMessage && (
                          <p
                            className={`text-sm ${userRules.saveMessage.startsWith('✓') ? 'text-green-600' : 'text-red-600'}`}
                          >
                            {userRules.saveMessage}
                          </p>
                        )}
                      </div>
                      <button
                        onClick={saveUserRules}
                        disabled={userRules.saving}
                        className="px-6 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:bg-gray-400 disabled:cursor-not-allowed flex items-center gap-2"
                      >
                        <FiSave className="w-4 h-4" />
                        {userRules.saving ? 'Saving...' : 'Save Rules'}
                      </button>
                    </div>
                  </div>
                )}

                {/* Current Rules Display (Non-edit mode) */}
                {!userRules.isEditMode && userRules.content && (
                  <div className="bg-gray-50 border border-gray-200 rounded-lg p-4">
                    <h3 className="font-medium text-gray-900 mb-2">
                      Current Rules Preview
                    </h3>
                    <div className="max-h-64 overflow-y-auto text-sm text-gray-700 prose prose-sm max-w-none prose-gray">
                      <ReactMarkdown
                        remarkPlugins={[remarkGfm]}
                        rehypePlugins={[rehypeRaw]}
                        components={{
                          p: ({ children }) => (
                            <p className="mb-3 leading-relaxed">{children}</p>
                          ),
                          ol: ({ children }) => (
                            <ol className="mb-3 ml-4 list-decimal space-y-1">
                              {children}
                            </ol>
                          ),
                          ul: ({ children }) => (
                            <ul className="mb-3 ml-4 list-disc space-y-1">
                              {children}
                            </ul>
                          ),
                          li: ({ children }) => (
                            <li className="leading-relaxed">{children}</li>
                          ),
                          h1: ({ children }) => (
                            <h1 className="text-lg font-bold mb-3 mt-4">
                              {children}
                            </h1>
                          ),
                          h2: ({ children }) => (
                            <h2 className="text-base font-bold mb-2 mt-3">
                              {children}
                            </h2>
                          ),
                          h3: ({ children }) => (
                            <h3 className="text-sm font-bold mb-2 mt-3">
                              {children}
                            </h3>
                          ),
                          code: ({ children }) => (
                            <code className="bg-gray-200 px-1 py-0.5 rounded text-xs">
                              {children}
                            </code>
                          ),
                          pre: ({ children }) => (
                            <pre className="bg-gray-200 p-2 rounded mb-3 overflow-x-auto text-xs">
                              {children}
                            </pre>
                          ),
                        }}
                      >
                        {userRules.content}
                      </ReactMarkdown>
                    </div>
                  </div>
                )}

                {/* Empty state when no rules */}
                {!userRules.isEditMode &&
                  !userRules.content &&
                  userRules.hasLoaded && (
                    <div className="bg-gray-50 border border-gray-200 rounded-lg p-8 text-center">
                      <p className="text-gray-500 mb-4">
                        No user rules configured yet
                      </p>
                      <p className="text-sm text-gray-400 mb-4">
                        Add custom User Rules to help the AI understand queries
                        and follow your preferences.
                      </p>
                      <button
                        onClick={toggleUserRulesEditMode}
                        className="px-4 py-2 bg-blue-100 text-blue-700 rounded-lg hover:bg-blue-200 flex items-center gap-2 mx-auto"
                      >
                        <FiEdit className="w-4 h-4" />
                        Add Rules
                      </button>
                    </div>
                  )}
              </div>
            </div>
          )}

          {/* System Prompts Section Content */}
          {activeSection === 'system-prompts' && (
            <div className="space-y-8">
              <div>
                <p className="text-gray-600 text-lg">
                  Manage system prompts for different dashboard tiles. These
                  prompts define how AI agents behave for specific tasks.
                </p>
              </div>

              {/* System Prompts Management */}
              <div>
                <h2 className="text-2xl font-semibold mb-4 text-gray-900">
                  System Prompts
                </h2>

                {systemPrompts.loading && !systemPrompts.hasLoaded && (
                  <div className="mb-4 text-blue-600 flex items-center gap-2">
                    <span className="animate-spin">⟳</span>
                    <span>Loading available prompts...</span>
                  </div>
                )}

                {/* Agent Selection */}
                <div className="mb-6">
                  <label className="block text-sm font-medium text-gray-700 mb-2">
                    Select Tile
                  </label>
                  <select
                    value={systemPrompts.selectedAgent}
                    onChange={(e) => handleAgentSelection(e.target.value)}
                    className="w-full p-3 bg-white border border-gray-300 rounded-lg focus:outline-none focus:border-gray-400 focus:ring-1 focus:ring-gray-400"
                    disabled={systemPrompts.loading}
                  >
                    <option value="">Select a tile</option>
                    {systemPrompts.availablePrompts
                      .filter((prompt: SystemPromptInfo) => {
                        // Filter by tile permissions - only show prompts for tiles user can view
                        return canViewTile(prompt.agent_name);
                      })
                      .map((prompt: SystemPromptInfo) => {
                        // Rename "Country Insights" to "Enigma"
                        let displayName = prompt.display_name;
                        if (displayName === 'Country Insights') {
                          displayName = 'Enigma';
                        }

                        return (
                          <option
                            key={prompt.agent_name}
                            value={prompt.agent_name}
                          >
                            {displayName} {!prompt.exists && '(No file)'}
                          </option>
                        );
                      })}
                  </select>
                </div>

                {/* Action Buttons */}
                {systemPrompts.selectedAgent && (
                  <div className="mb-6 flex gap-3">
                    {systemPrompts.permissions?.can_view !== false && (
                      <>
                        <button
                          onClick={togglePreview}
                          className="px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 flex items-center gap-2"
                          disabled={systemPrompts.loading}
                        >
                          <FiEye className="w-4 h-4" />
                          Preview
                        </button>
                        <button
                          onClick={openSystemContextModal}
                          className="px-4 py-2 bg-blue-100 text-blue-700 rounded-lg hover:bg-blue-200 flex items-center gap-2"
                          disabled={systemPrompts.loading}
                        >
                          <IoDocument className="w-4 h-4" />
                          System Context
                        </button>
                      </>
                    )}
                    {systemPrompts.permissions?.can_edit && (
                      <button
                        onClick={toggleEditMode}
                        className={`px-4 py-2 rounded-lg flex items-center gap-2 ${
                          systemPrompts.isEditMode
                            ? 'bg-gray-100 text-gray-700 hover:bg-gray-200'
                            : 'bg-blue-100 text-blue-700 hover:bg-blue-200'
                        }`}
                        disabled={systemPrompts.loading || systemPrompts.saving}
                      >
                        <FiEdit className="w-4 h-4" />
                        {systemPrompts.isEditMode ? 'Cancel Edit' : 'Edit'}
                      </button>
                    )}
                  </div>
                )}

                {/* Access Denied State */}
                {systemPrompts.selectedAgent &&
                  systemPrompts.permissions?.can_view === false &&
                  !systemPrompts.loading && (
                    <div className="bg-red-50 border border-red-200 rounded-lg p-6 text-center">
                      <HiLockClosed className="w-12 h-12 text-red-400 mx-auto mb-4" />
                      <h3 className="text-lg font-medium text-red-900 mb-2">
                        Access Denied
                      </h3>
                      <p className="text-red-700 mb-4">
                        You don't have permission to view this system prompt.
                      </p>
                      <p className="text-sm text-red-600">
                        This tile is currently restricted. Please contact the
                        system administrators or the tile owners if you need
                        access.
                      </p>
                    </div>
                  )}

                {/* Edit Mode */}
                {systemPrompts.isEditMode &&
                  systemPrompts.selectedAgent &&
                  systemPrompts.permissions?.can_edit && (
                    <div className="space-y-4">
                      <div>
                        <label className="block text-sm font-medium text-gray-700 mb-2">
                          System Prompt Content
                        </label>
                        <textarea
                          value={systemPrompts.currentContent}
                          onChange={(e) =>
                            handleSystemPromptContentChange(e.target.value)
                          }
                          placeholder="Enter system prompt content..."
                          className="w-full h-64 bg-white border border-gray-300 rounded-lg p-6 text-gray-700 placeholder-gray-400 text-lg focus:outline-none focus:border-gray-400 focus:ring-1 focus:ring-gray-400 resize-y min-h-[16rem]"
                          disabled={systemPrompts.loading}
                        />
                      </div>

                      <div className="flex justify-between items-center">
                        <div className="flex-1">
                          {systemPrompts.saveMessage && (
                            <p
                              className={`text-sm ${systemPrompts.saveMessage.startsWith('✓') ? 'text-green-600' : 'text-red-600'}`}
                            >
                              {systemPrompts.saveMessage}
                            </p>
                          )}
                        </div>
                        <button
                          onClick={saveSystemPrompt}
                          disabled={systemPrompts.saving}
                          className="px-6 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:bg-gray-400 disabled:cursor-not-allowed flex items-center gap-2"
                        >
                          <FiSave className="w-4 h-4" />
                          {systemPrompts.saving ? 'Saving...' : 'Save Prompt'}
                        </button>
                      </div>
                    </div>
                  )}

                {/* Current Content Display (Non-edit mode) */}
                {!systemPrompts.isEditMode &&
                  systemPrompts.selectedAgent &&
                  systemPrompts.currentContent &&
                  systemPrompts.permissions?.can_view !== false && (
                    <div className="bg-gray-50 border border-gray-200 rounded-lg p-4">
                      <h3 className="font-medium text-gray-900 mb-2">
                        Current Prompt Preview
                      </h3>
                      <div className="max-h-64 overflow-y-auto text-sm text-gray-700 prose prose-sm max-w-none prose-gray">
                        <ReactMarkdown
                          remarkPlugins={[remarkGfm]}
                          rehypePlugins={[rehypeRaw]}
                          components={{
                            p: ({ children }) => (
                              <p className="mb-3 leading-relaxed">{children}</p>
                            ),
                            ol: ({ children }) => (
                              <ol className="mb-3 ml-4 list-decimal space-y-1">
                                {children}
                              </ol>
                            ),
                            ul: ({ children }) => (
                              <ul className="mb-3 ml-4 list-disc space-y-1">
                                {children}
                              </ul>
                            ),
                            li: ({ children }) => (
                              <li className="leading-relaxed">{children}</li>
                            ),
                            h1: ({ children }) => (
                              <h1 className="text-lg font-bold mb-3 mt-4">
                                {children}
                              </h1>
                            ),
                            h2: ({ children }) => (
                              <h2 className="text-base font-bold mb-2 mt-3">
                                {children}
                              </h2>
                            ),
                            h3: ({ children }) => (
                              <h3 className="text-sm font-bold mb-2 mt-3">
                                {children}
                              </h3>
                            ),
                            code: ({ children }) => (
                              <code className="bg-gray-200 px-1 py-0.5 rounded text-xs">
                                {children}
                              </code>
                            ),
                            pre: ({ children }) => (
                              <pre className="bg-gray-200 p-2 rounded mb-3 overflow-x-auto text-xs">
                                {children}
                              </pre>
                            ),
                          }}
                        >
                          {systemPrompts.currentContent}
                        </ReactMarkdown>
                      </div>
                    </div>
                  )}
              </div>
            </div>
          )}

          {/* MCP Admin Section Content - REMOVED */}
          {false && activeSection === 'mcp-admin' && (
            <div className="space-y-8">
              <div>
                <p className="text-gray-600 text-lg">
                  Configure MCP (Model Context Protocol) server access for
                  different agents. Lock specific MCP servers to agents to
                  control which tools are available.
                </p>
              </div>

              {/* MCP Configuration Management */}
              <div>
                <h2 className="text-2xl font-semibold mb-4 text-gray-900">
                  MCP Configuration Locks
                </h2>

                {mcpAdmin.loading && !mcpAdmin.hasLoaded && (
                  <div className="mb-4 text-blue-600 flex items-center gap-2">
                    <span className="animate-spin">⟳</span>
                    <span>Loading MCP configurations...</span>
                  </div>
                )}

                {/* Create New Configuration Button */}
                <div className="mb-6">
                  <button
                    onClick={() =>
                      setMcpAdmin((prev) => ({
                        ...prev,
                        showCreateForm: !prev.showCreateForm,
                        saveMessage: '',
                      }))
                    }
                    className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 flex items-center gap-2"
                    disabled={mcpAdmin.loading || mcpAdmin.saving}
                  >
                    <HiPlus className="w-4 h-4" />
                    {mcpAdmin.showCreateForm ? 'Cancel' : 'Create New Lock'}
                  </button>
                </div>

                {/* Create Form */}
                {mcpAdmin.showCreateForm && (
                  <div className="bg-gray-50 border border-gray-200 rounded-lg p-6 mb-6">
                    <h3 className="text-lg font-medium text-gray-900 mb-4">
                      Create MCP Configuration Lock
                    </h3>

                    <div className="space-y-4">
                      <div>
                        <label className="block text-sm font-medium text-gray-700 mb-2">
                          Agent Type
                        </label>
                        <select
                          value={mcpAdmin.createAgent}
                          onChange={(e) =>
                            setMcpAdmin((prev) => ({
                              ...prev,
                              createAgent: e.target.value,
                              saveMessage: '',
                            }))
                          }
                          className="w-full p-3 bg-white border border-gray-300 rounded-lg focus:outline-none focus:border-gray-400 focus:ring-1 focus:ring-gray-400"
                          disabled={mcpAdmin.saving}
                        >
                          <option value="">Select an agent type</option>
                          {Object.values(AgentType).map((agentType) => (
                            <option key={agentType} value={agentType}>
                              {agentType}
                            </option>
                          ))}
                        </select>
                      </div>

                      <div>
                        <label className="block text-sm font-medium text-gray-700 mb-2">
                          MCP Servers (Basic)
                        </label>
                        <div className="space-y-2">
                          {[
                            'grab-data',
                            'hubble',
                            'midas',
                            'superset',
                            'medallion',
                          ].map((server) => (
                            <label key={server} className="flex items-center">
                              <input
                                type="checkbox"
                                checked={mcpAdmin.editForm.mcp_servers.includes(
                                  server,
                                )}
                                onChange={(e) => {
                                  const servers = e.target.checked
                                    ? [...mcpAdmin.editForm.mcp_servers, server]
                                    : mcpAdmin.editForm.mcp_servers.filter(
                                        (s) => s !== server,
                                      );
                                  setMcpAdmin((prev) => ({
                                    ...prev,
                                    editForm: {
                                      ...prev.editForm,
                                      mcp_servers: servers,
                                    },
                                    saveMessage: '',
                                  }));
                                }}
                                className="mr-2"
                                disabled={mcpAdmin.saving}
                              />
                              <span className="text-sm text-gray-700">
                                {server}
                              </span>
                            </label>
                          ))}
                        </div>
                        <p className="text-xs text-gray-500 mt-1">
                          Select which MCP servers will be locked for this agent
                          type.
                        </p>
                      </div>

                      <div className="flex justify-end gap-3">
                        <button
                          onClick={() =>
                            setMcpAdmin((prev) => ({
                              ...prev,
                              showCreateForm: false,
                              createAgent: '',
                              editForm: {
                                mcp_servers: [],
                                mcp_ranking: [],
                                tool_selections: {},
                                tool_ranking: {},
                              },
                              saveMessage: '',
                            }))
                          }
                          className="px-4 py-2 bg-gray-300 text-gray-700 rounded-lg hover:bg-gray-400"
                          disabled={mcpAdmin.saving}
                        >
                          Cancel
                        </button>
                        <button
                          onClick={handleCreateMCPConfiguration}
                          disabled={
                            mcpAdmin.saving ||
                            !mcpAdmin.createAgent ||
                            mcpAdmin.editForm.mcp_servers.length === 0
                          }
                          className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:bg-gray-400 disabled:cursor-not-allowed flex items-center gap-2"
                        >
                          <HiLockClosed className="w-4 h-4" />
                          {mcpAdmin.saving ? 'Creating...' : 'Create Lock'}
                        </button>
                      </div>
                    </div>
                  </div>
                )}

                {/* Save Message */}
                {mcpAdmin.saveMessage && (
                  <div
                    className={`mb-4 p-3 rounded-lg ${
                      mcpAdmin.saveMessage.startsWith('✓')
                        ? 'bg-green-100 text-green-700 border border-green-200'
                        : 'bg-red-100 text-red-700 border border-red-200'
                    }`}
                  >
                    {mcpAdmin.saveMessage}
                  </div>
                )}

                {/* Existing Configurations */}
                <div className="space-y-4">
                  <h3 className="text-lg font-medium text-gray-900">
                    Existing Configuration Locks
                  </h3>

                  {mcpAdmin.configurations.length === 0 &&
                    mcpAdmin.hasLoaded &&
                    !mcpAdmin.loading && (
                      <div className="bg-gray-50 border border-gray-200 rounded-lg p-8 text-center">
                        <HiLockClosed className="w-12 h-12 text-gray-400 mx-auto mb-4" />
                        <p className="text-gray-500 mb-2">
                          No MCP configuration locks found
                        </p>
                        <p className="text-sm text-gray-400">
                          Create a configuration lock to restrict which MCP
                          servers agents can use.
                        </p>
                      </div>
                    )}

                  {mcpAdmin.configurations.map((config) => (
                    <div
                      key={config.agent_name}
                      className="bg-white border border-gray-200 rounded-lg p-6"
                    >
                      <div className="flex justify-between items-start mb-4">
                        <div>
                          <h4 className="text-lg font-medium text-gray-900 flex items-center gap-2">
                            <HiLockClosed className="w-5 h-5 text-orange-500" />
                            {config.agent_name}
                          </h4>
                          <p className="text-sm text-gray-500 mt-1">
                            Locked by {config.locked_by} on{' '}
                            {new Date(config.locked_at).toLocaleDateString()}
                          </p>
                        </div>
                        <div className="flex gap-2">
                          {mcpAdmin.editingAgent !== config.agent_name && (
                            <>
                              <button
                                onClick={() =>
                                  startEditingMCPConfiguration(config)
                                }
                                className="px-3 py-1 bg-blue-100 text-blue-700 rounded hover:bg-blue-200 flex items-center gap-1"
                                disabled={mcpAdmin.saving}
                              >
                                <FiEdit className="w-3 h-3" />
                                Edit
                              </button>
                              <button
                                onClick={() =>
                                  handleDeleteMCPConfiguration(
                                    config.agent_name,
                                  )
                                }
                                className="px-3 py-1 bg-red-100 text-red-700 rounded hover:bg-red-200 flex items-center gap-1"
                                disabled={mcpAdmin.saving}
                              >
                                <HiTrash className="w-3 h-3" />
                                Unlock
                              </button>
                            </>
                          )}
                        </div>
                      </div>

                      {/* Edit Form */}
                      {mcpAdmin.editingAgent === config.agent_name ? (
                        <div className="bg-gray-50 border border-gray-200 rounded-lg p-4 space-y-4">
                          <div>
                            <label className="block text-sm font-medium text-gray-700 mb-2">
                              MCP Servers
                            </label>
                            <div className="space-y-2">
                              {[
                                'grab-data',
                                'hubble',
                                'midas',
                                'superset',
                                'medallion',
                              ].map((server) => (
                                <label
                                  key={server}
                                  className="flex items-center"
                                >
                                  <input
                                    type="checkbox"
                                    checked={mcpAdmin.editForm.mcp_servers.includes(
                                      server,
                                    )}
                                    onChange={(e) => {
                                      const servers = e.target.checked
                                        ? [
                                            ...mcpAdmin.editForm.mcp_servers,
                                            server,
                                          ]
                                        : mcpAdmin.editForm.mcp_servers.filter(
                                            (s) => s !== server,
                                          );
                                      setMcpAdmin((prev) => ({
                                        ...prev,
                                        editForm: {
                                          ...prev.editForm,
                                          mcp_servers: servers,
                                        },
                                        saveMessage: '',
                                      }));
                                    }}
                                    className="mr-2"
                                    disabled={mcpAdmin.saving}
                                  />
                                  <span className="text-sm text-gray-700">
                                    {server}
                                  </span>
                                </label>
                              ))}
                            </div>
                          </div>

                          <div className="flex justify-end gap-3">
                            <button
                              onClick={cancelEditingMCPConfiguration}
                              className="px-4 py-2 bg-gray-300 text-gray-700 rounded-lg hover:bg-gray-400"
                              disabled={mcpAdmin.saving}
                            >
                              Cancel
                            </button>
                            <button
                              onClick={() =>
                                handleUpdateMCPConfiguration(config.agent_name)
                              }
                              disabled={
                                mcpAdmin.saving ||
                                mcpAdmin.editForm.mcp_servers.length === 0
                              }
                              className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:bg-gray-400 disabled:cursor-not-allowed"
                            >
                              {mcpAdmin.saving ? 'Updating...' : 'Update Lock'}
                            </button>
                          </div>
                        </div>
                      ) : (
                        /* View Mode */
                        <div>
                          <div className="mb-3">
                            <span className="text-sm font-medium text-gray-700">
                              Locked MCP Servers:
                            </span>
                            <div className="flex flex-wrap gap-2 mt-1">
                              {config.mcp_servers.map((server) => (
                                <span
                                  key={server}
                                  className="inline-flex items-center px-2 py-1 text-xs font-medium rounded-md bg-blue-100 text-blue-700 border border-blue-200"
                                >
                                  {server}
                                </span>
                              ))}
                            </div>
                          </div>

                          {config.tool_selections &&
                            Object.keys(config.tool_selections).length > 0 && (
                              <div className="mb-3">
                                <span className="text-sm font-medium text-gray-700">
                                  Tool Selections:
                                </span>
                                <div className="text-sm text-gray-600 mt-1">
                                  {Object.entries(config.tool_selections).map(
                                    ([server, tools]) => (
                                      <div key={server} className="mb-1">
                                        <strong>{server}:</strong>{' '}
                                        {tools === null
                                          ? 'All tools'
                                          : Array.isArray(tools)
                                            ? tools.join(', ')
                                            : 'N/A'}
                                      </div>
                                    ),
                                  )}
                                </div>
                              </div>
                            )}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* System Prompts Preview Modal */}
          {systemPrompts.isPreviewOpen && (
            <div className="fixed inset-0 bg-black bg-opacity-50 z-[9999] flex items-center justify-center">
              <div className="bg-white rounded-lg max-w-4xl max-h-[80vh] w-[90vw] flex flex-col">
                <div className="flex justify-between items-center p-6 border-b border-gray-200">
                  <h3 className="text-lg font-semibold text-gray-900">
                    Preview:{' '}
                    {(() => {
                      const prompt = systemPrompts.availablePrompts.find(
                        (p: SystemPromptInfo) =>
                          p.agent_name === systemPrompts.selectedAgent,
                      );
                      let displayName = prompt?.display_name;
                      if (displayName === 'Country Insights') {
                        displayName = 'Enigma';
                      }
                      return displayName;
                    })()}
                  </h3>
                  <button
                    onClick={togglePreview}
                    className="p-2 hover:bg-gray-100 rounded-full"
                  >
                    <IoClose size={20} className="text-gray-500" />
                  </button>
                </div>
                <div className="flex-1 p-6 overflow-y-auto">
                  <div className="prose prose-base max-w-none text-gray-700 prose-gray">
                    <ReactMarkdown
                      remarkPlugins={[remarkGfm]}
                      rehypePlugins={[rehypeRaw]}
                      components={{
                        p: ({ children }) => (
                          <p className="mb-4 leading-relaxed">{children}</p>
                        ),
                        ol: ({ children }) => (
                          <ol className="mb-4 ml-6 list-decimal space-y-2">
                            {children}
                          </ol>
                        ),
                        ul: ({ children }) => (
                          <ul className="mb-4 ml-6 list-disc space-y-2">
                            {children}
                          </ul>
                        ),
                        li: ({ children }) => (
                          <li className="leading-relaxed">{children}</li>
                        ),
                        h1: ({ children }) => (
                          <h1 className="text-2xl font-bold mb-4 mt-6">
                            {children}
                          </h1>
                        ),
                        h2: ({ children }) => (
                          <h2 className="text-xl font-bold mb-3 mt-5">
                            {children}
                          </h2>
                        ),
                        h3: ({ children }) => (
                          <h3 className="text-lg font-bold mb-3 mt-4">
                            {children}
                          </h3>
                        ),
                        code: ({ children }) => (
                          <code className="bg-gray-200 px-2 py-1 rounded text-sm">
                            {children}
                          </code>
                        ),
                        pre: ({ children }) => (
                          <pre className="bg-gray-200 p-4 rounded mb-4 overflow-x-auto">
                            {children}
                          </pre>
                        ),
                        blockquote: ({ children }) => (
                          <blockquote className="border-l-4 border-gray-300 pl-4 italic mb-4">
                            {children}
                          </blockquote>
                        ),
                      }}
                    >
                      {systemPrompts.currentContent || 'No content available'}
                    </ReactMarkdown>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* User Rules Preview Modal */}
          {userRules.isPreviewOpen && (
            <div className="fixed inset-0 bg-black bg-opacity-50 z-[9999] flex items-center justify-center">
              <div className="bg-white rounded-lg max-w-4xl max-h-[80vh] w-[90vw] flex flex-col">
                <div className="flex justify-between items-center p-6 border-b border-gray-200">
                  <h3 className="text-lg font-semibold text-gray-900">
                    Preview: User Rules
                  </h3>
                  <button
                    onClick={toggleUserRulesPreview}
                    className="p-2 hover:bg-gray-100 rounded-full"
                  >
                    <IoClose size={20} className="text-gray-500" />
                  </button>
                </div>
                <div className="flex-1 p-6 overflow-y-auto">
                  <div className="prose prose-base max-w-none text-gray-700 prose-gray">
                    <ReactMarkdown
                      remarkPlugins={[remarkGfm]}
                      rehypePlugins={[rehypeRaw]}
                      components={{
                        p: ({ children }) => (
                          <p className="mb-4 leading-relaxed">{children}</p>
                        ),
                        ol: ({ children }) => (
                          <ol className="mb-4 ml-6 list-decimal space-y-2">
                            {children}
                          </ol>
                        ),
                        ul: ({ children }) => (
                          <ul className="mb-4 ml-6 list-disc space-y-2">
                            {children}
                          </ul>
                        ),
                        li: ({ children }) => (
                          <li className="leading-relaxed">{children}</li>
                        ),
                        h1: ({ children }) => (
                          <h1 className="text-2xl font-bold mb-4 mt-6">
                            {children}
                          </h1>
                        ),
                        h2: ({ children }) => (
                          <h2 className="text-xl font-bold mb-3 mt-5">
                            {children}
                          </h2>
                        ),
                        h3: ({ children }) => (
                          <h3 className="text-lg font-bold mb-3 mt-4">
                            {children}
                          </h3>
                        ),
                        code: ({ children }) => (
                          <code className="bg-gray-200 px-2 py-1 rounded text-sm">
                            {children}
                          </code>
                        ),
                        pre: ({ children }) => (
                          <pre className="bg-gray-200 p-4 rounded mb-4 overflow-x-auto">
                            {children}
                          </pre>
                        ),
                        blockquote: ({ children }) => (
                          <blockquote className="border-l-4 border-gray-300 pl-4 italic mb-4">
                            {children}
                          </blockquote>
                        ),
                      }}
                    >
                      {userRules.content || 'No user rules configured yet'}
                    </ReactMarkdown>
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* System Context Modal */}
      <SystemContextModal
        isOpen={systemContextModal.isOpen}
        onClose={closeSystemContextModal}
        agentName={systemContextModal.agentName}
        agentDisplayName={systemContextModal.agentDisplayName}
      />
    </div>
  );
}

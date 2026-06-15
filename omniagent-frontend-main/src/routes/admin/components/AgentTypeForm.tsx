import { useState, useRef, useEffect } from 'react';
import { XMarkIcon, ChevronDownIcon, ChevronRightIcon, DocumentIcon, TrashIcon, ArrowDownTrayIcon, CloudArrowUpIcon, PlusIcon, Bars3Icon } from '@heroicons/react/24/outline';
import {
  DndContext,
  closestCenter,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
  DragEndEvent,
} from '@dnd-kit/core';
import {
  arrayMove,
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from '@dnd-kit/sortable';
import { CSS } from '@dnd-kit/utilities';
import type { AgentTypeFormData, FeaturesModel, SecurityModel, AccessControlModel, SamplePrompt, QuickAction } from './AgentTypesPanel';
import { getBaseUrl } from '@helpers/utilsHelper';

interface ContextFile {
  filename: string;
  size_bytes: number;
  last_modified: string;
  content_type: string;
  s3_key: string;
  is_active: boolean;
}

interface AgentTypeFormProps {
  formData: AgentTypeFormData;
  setFormData: React.Dispatch<React.SetStateAction<AgentTypeFormData>>;
  onSubmit: (data: AgentTypeFormData) => Promise<void>;
  onCancel: () => void;
  isEditing: boolean;
  availableMcpServers: string[];
}

// Regex pattern for agent_name validation
const AGENT_NAME_PATTERN = /^[a-z][a-z0-9_]*$/;

const SUPPORTED_FILE_TYPES = ['.txt', '.csv', '.tsv', '.md', '.pdf', '.json', '.sql', '.ipynb', '.py', '.yaml', '.yml', '.toml', '.xml', '.docx', '.doc', '.jpg', '.jpeg', '.png', '.gif', '.webp'];
const MAX_FILE_SIZE = 10 * 1024 * 1024; // 10MB

const formatFileSize = (bytes: number): string => {
  if (bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / (k ** i)).toFixed(1))  } ${  sizes[i]}`;
};

// Sortable MCP item for the selected list
interface SortableMcpItemProps {
  id: string;
  onRemove: (id: string) => void;
}

function SortableMcpItem({ id, onRemove }: SortableMcpItemProps) {
  const {
    attributes,
    listeners,
    setNodeRef,
    transform,
    transition,
    isDragging,
  } = useSortable({ id });

  const style = {
    transform: CSS.Transform.toString(transform),
    transition,
    opacity: isDragging ? 0.5 : 1,
  };

  return (
    <div
      ref={setNodeRef}
      style={style}
      className={`flex items-center justify-between px-3 py-2 bg-[#00B14F]/10 border border-[#00B14F] rounded-lg mb-2 ${
        isDragging ? 'shadow-lg' : ''
      }`}
    >
      <div className="flex items-center gap-2">
        <button
          type="button"
          {...attributes}
          {...listeners}
          className="cursor-grab active:cursor-grabbing text-gray-400 hover:text-gray-600 dark:hover:text-gray-300"
        >
          <Bars3Icon className="h-4 w-4" />
        </button>
        <span className="text-sm text-[#00B14F]">{id}</span>
      </div>
      <button
        type="button"
        onClick={() => onRemove(id)}
        className="text-gray-400 hover:text-red-500 transition-colors"
      >
        <XMarkIcon className="h-4 w-4" />
      </button>
    </div>
  );
}

// Available MCP item for the unselected list
interface AvailableMcpItemProps {
  id: string;
  onAdd: (id: string) => void;
}

function AvailableMcpItem({ id, onAdd }: AvailableMcpItemProps) {
  return (
    <button
      type="button"
      onClick={() => onAdd(id)}
      className="w-full flex items-center px-3 py-2 bg-gray-50 dark:bg-gray-700 border border-gray-300 dark:border-gray-600 rounded-lg mb-2 text-left text-sm text-gray-700 dark:text-gray-300 hover:border-[#00B14F] hover:bg-[#00B14F]/5 transition-colors"
    >
      <PlusIcon className="h-4 w-4 mr-2 text-gray-400" />
      {id}
    </button>
  );
}

export default function AgentTypeForm({
  formData,
  setFormData,
  onSubmit,
  onCancel,
  isEditing,
  availableMcpServers,
}: AgentTypeFormProps) {
  const [submitting, setSubmitting] = useState(false);
  const [validationErrors, setValidationErrors] = useState<Record<string, string>>({});
  const [iconUploading, setIconUploading] = useState(false);
  const [iconError, setIconError] = useState('');
  const iconFileInputRef = useRef<HTMLInputElement>(null);
  const [samplePromptIconUploading, setSamplePromptIconUploading] = useState<Record<number, boolean>>({});
  const [quickActionIconUploading, setQuickActionIconUploading] = useState<Record<number, boolean>>({});
  const [expandedSections, setExpandedSections] = useState<Record<string, boolean>>({
    basic: true,
    prompt: false,
    context: false,
    samplePrompts: false,
    quickActions: false,
    welcomeConfig: false,
    mcp: false,
    features: false,
    security: false,
    access: false,
    export: false,
  });

  // Context files state
  const [contextFiles, setContextFiles] = useState<ContextFile[]>([]);
  const [contextFilesLoading, setContextFilesLoading] = useState(false);
  const [selectedContextFiles, setSelectedContextFiles] = useState<File[]>([]);
  const [uploadingContext, setUploadingContext] = useState(false);
  const [contextError, setContextError] = useState<string>('');
  const [contextSuccess, setContextSuccess] = useState<string>('');
  const contextFileInputRef = useRef<HTMLInputElement>(null);

  // Categories state
  const [availableCategories, setAvailableCategories] = useState<string[]>([]);
  const [showNewCategoryInput, setShowNewCategoryInput] = useState(false);
  const [newCategoryValue, setNewCategoryValue] = useState('');

  // Export conversations state
  const [exportingConversations, setExportingConversations] = useState(false);
  const [exportError, setExportError] = useState<string>('');

  // DnD sensors for MCP reordering
  const sensors = useSensors(
    useSensor(PointerSensor),
    useSensor(KeyboardSensor, {
      coordinateGetter: sortableKeyboardCoordinates,
    })
  );

  // Fetch available categories
  useEffect(() => {
    const fetchCategories = async () => {
      try {
        const response = await fetch(`${getBaseUrl()}/api/agent-types/categories`, { credentials: 'include' });
        if (response.ok) {
          const data = await response.json();
          setAvailableCategories(data.categories || []);
        }
      } catch {
        // silently fail - categories dropdown will just be empty
      }
    };
    fetchCategories();
  }, []);

  // Load context files when editing an existing agent
  useEffect(() => {
    if (isEditing && formData.agent_name) {
      loadContextFiles();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isEditing, formData.agent_name]);

  const loadContextFiles = async () => {
    if (!formData.agent_name) return;

    setContextFilesLoading(true);
    setContextError('');

    try {
      const response = await fetch(
        `${getBaseUrl()}/api/system-prompts/${formData.agent_name}/context/files`,
        { credentials: 'include' }
      );

      if (response.ok) {
        const data = await response.json();
        setContextFiles(data.files || []);
      } else if (response.status === 403) {
        setContextError("You don't have permission to view context files for this agent");
      } else {
        const errorData = await response.json().catch(() => ({}));
        setContextError(errorData.detail || 'Failed to load context files');
      }
    } catch (err) {
      setContextError('Failed to connect to server');
    } finally {
      setContextFilesLoading(false);
    }
  };

  const handleIconUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !formData.agent_name) return;
    setIconUploading(true);
    setIconError('');
    try {
      const form = new FormData();
      form.append('file', file);
      const res = await fetch(`${getBaseUrl()}/api/agent-types/${formData.agent_name}/icon`, {
        method: 'POST',
        credentials: 'include',
        body: form,
      });
      if (res.ok) {
        const data = await res.json();
        setFormData((prev) => ({ ...prev, icon_path: data.icon_path }));
      } else {
        const errData = await res.json().catch(() => ({}));
        setIconError(errData.detail || 'Failed to upload icon');
      }
    } catch {
      setIconError('Failed to upload icon');
    } finally {
      setIconUploading(false);
      e.target.value = '';
    }
  };

  const handleIconDelete = async () => {
    if (!formData.agent_name) return;
    setIconUploading(true);
    setIconError('');
    try {
      const res = await fetch(`${getBaseUrl()}/api/agent-types/${formData.agent_name}/icon`, {
        method: 'DELETE',
        credentials: 'include',
      });
      if (res.ok || res.status === 204) {
        setFormData((prev) => ({ ...prev, icon_path: '' }));
      } else {
        const errData = await res.json().catch(() => ({}));
        setIconError(errData.detail || 'Failed to delete icon');
      }
    } catch {
      setIconError('Failed to delete icon');
    } finally {
      setIconUploading(false);
    }
  };

  const isIconUrl = formData.icon_path && (formData.icon_path.startsWith('/') || formData.icon_path.startsWith('http'));

  const handleSamplePromptIconUpload = async (promptId: number, promptIndex: number, file: File) => {
    if (!formData.agent_name) return;
    setSamplePromptIconUploading((prev) => ({ ...prev, [promptId]: true }));
    try {
      const form = new FormData();
      form.append('file', file);
      const res = await fetch(
        `${getBaseUrl()}/api/agent-types/${formData.agent_name}/sample-prompts/${promptId}/icon`,
        { method: 'POST', credentials: 'include', body: form }
      );
      if (res.ok) {
        const data = await res.json();
        updateSamplePrompt(promptIndex, 'icon_image', data.icon_image);
      }
    } finally {
      setSamplePromptIconUploading((prev) => ({ ...prev, [promptId]: false }));
    }
  };

  const handleSamplePromptIconDelete = async (promptId: number, promptIndex: number) => {
    if (!formData.agent_name) return;
    setSamplePromptIconUploading((prev) => ({ ...prev, [promptId]: true }));
    try {
      const res = await fetch(
        `${getBaseUrl()}/api/agent-types/${formData.agent_name}/sample-prompts/${promptId}/icon`,
        { method: 'DELETE', credentials: 'include' }
      );
      if (res.ok || res.status === 204) {
        updateSamplePrompt(promptIndex, 'icon_image', '');
      }
    } finally {
      setSamplePromptIconUploading((prev) => ({ ...prev, [promptId]: false }));
    }
  };

  const handleQuickActionIconUpload = async (actionId: number, actionIndex: number, file: File) => {
    if (!formData.agent_name) return;
    setQuickActionIconUploading((prev) => ({ ...prev, [actionId]: true }));
    try {
      const form = new FormData();
      form.append('file', file);
      const res = await fetch(
        `${getBaseUrl()}/api/agent-types/${formData.agent_name}/quick-actions/${actionId}/icon`,
        { method: 'POST', credentials: 'include', body: form }
      );
      if (res.ok) {
        const data = await res.json();
        updateQuickAction(actionIndex, 'icon_image', data.icon_image);
      }
    } finally {
      setQuickActionIconUploading((prev) => ({ ...prev, [actionId]: false }));
    }
  };

  const handleQuickActionIconDelete = async (actionId: number, actionIndex: number) => {
    if (!formData.agent_name) return;
    setQuickActionIconUploading((prev) => ({ ...prev, [actionId]: true }));
    try {
      const res = await fetch(
        `${getBaseUrl()}/api/agent-types/${formData.agent_name}/quick-actions/${actionId}/icon`,
        { method: 'DELETE', credentials: 'include' }
      );
      if (res.ok || res.status === 204) {
        updateQuickAction(actionIndex, 'icon_image', '');
      }
    } finally {
      setQuickActionIconUploading((prev) => ({ ...prev, [actionId]: false }));
    }
  };

  const handleContextFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (!e.target.files) return;

    const files = Array.from(e.target.files);
    const validFiles: File[] = [];
    const errors: string[] = [];

    files.forEach((file) => {
      const ext = `.${file.name.split('.').pop()?.toLowerCase()}`;
      if (file.size > MAX_FILE_SIZE) {
        errors.push(`"${file.name}" is too large (max 10MB)`);
      } else if (!SUPPORTED_FILE_TYPES.includes(ext)) {
        errors.push(`"${file.name}" has unsupported file type`);
      } else {
        validFiles.push(file);
      }
    });

    if (errors.length > 0) {
      setContextError(errors.join(', '));
    } else {
      setContextError('');
    }

    setSelectedContextFiles((prev) => [...prev, ...validFiles]);
    e.target.value = ''; // Reset input
  };

  const removeSelectedContextFile = (index: number) => {
    setSelectedContextFiles((prev) => prev.filter((_, i) => i !== index));
  };

  const uploadContextFiles = async () => {
    if (selectedContextFiles.length === 0 || !formData.agent_name) return;

    setUploadingContext(true);
    setContextError('');
    setContextSuccess('');

    try {
      const uploadPromises = selectedContextFiles.map(async (file) => {
        const formDataObj = new FormData();
        formDataObj.append('file', file);
        formDataObj.append('overwrite', 'true');

        const response = await fetch(
          `${getBaseUrl()}/api/system-prompts/${formData.agent_name}/context/upload`,
          {
            method: 'POST',
            credentials: 'include',
            body: formDataObj,
          }
        );

        if (!response.ok) {
          const result = await response.json().catch(() => ({}));
          throw new Error(result.detail || `Failed to upload ${file.name}`);
        }

        return response.json();
      });

      await Promise.all(uploadPromises);
      setContextSuccess(`Successfully uploaded ${selectedContextFiles.length} file(s)`);
      setSelectedContextFiles([]);
      await loadContextFiles();
    } catch (err) {
      setContextError(err instanceof Error ? err.message : 'Upload failed');
    } finally {
      setUploadingContext(false);
    }
  };

  const deleteContextFile = async (filename: string) => {
    if (!window.confirm(`Are you sure you want to delete "${filename}"?`)) return;

    try {
      const response = await fetch(
        `${getBaseUrl()}/api/system-prompts/${formData.agent_name}/context/files/${encodeURIComponent(filename)}`,
        {
          method: 'DELETE',
          credentials: 'include',
        }
      );

      if (response.ok) {
        setContextSuccess(`Successfully deleted ${filename}`);
        await loadContextFiles();
      } else {
        const errorData = await response.json().catch(() => ({}));
        setContextError(errorData.detail || 'Failed to delete file');
      }
    } catch (err) {
      setContextError('Failed to connect to server');
    }
  };

  const downloadContextFile = async (filename: string) => {
    try {
      const response = await fetch(
        `${getBaseUrl()}/api/system-prompts/${formData.agent_name}/context/files/${encodeURIComponent(filename)}`,
        {
          method: 'GET',
          credentials: 'include',
        }
      );

      if (response.ok) {
        const blob = await response.blob();
        const url = window.URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = filename;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        window.URL.revokeObjectURL(url);
      } else {
        const errorData = await response.json().catch(() => ({}));
        setContextError(errorData.detail || 'Failed to download file');
      }
    } catch (err) {
      setContextError('Failed to connect to server');
    }
  };

  const exportConversations = async () => {
    if (!formData.agent_name) return;

    setExportingConversations(true);
    setExportError('');

    try {
      const response = await fetch(
        `${getBaseUrl()}/api/agent-types/${formData.agent_name}/export-conversations`,
        {
          method: 'GET',
          credentials: 'include',
        }
      );

      if (response.ok) {
        const blob = await response.blob();
        const url = window.URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = `${formData.agent_name}_conversations.zip`;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        window.URL.revokeObjectURL(url);
      } else {
        const errorData = await response.json().catch(() => ({}));
        setExportError(errorData.detail || 'Failed to export conversations');
      }
    } catch (err) {
      setExportError('Failed to connect to server');
    } finally {
      setExportingConversations(false);
    }
  };

  const toggleSection = (section: string) => {
    setExpandedSections((prev) => ({ ...prev, [section]: !prev[section] }));
  };

  const validateForm = (): boolean => {
    const errors: Record<string, string> = {};

    if (!formData.agent_name.trim()) {
      errors.agent_name = 'Agent name is required';
    } else if (!AGENT_NAME_PATTERN.test(formData.agent_name)) {
      errors.agent_name =
        'Agent name must start with a lowercase letter and contain only lowercase letters, numbers, and underscores';
    } else if (formData.agent_name.length > 100) {
      errors.agent_name = 'Agent name must be 100 characters or less';
    }

    if (!formData.app_name.trim()) {
      errors.app_name = 'App name is required';
    } else if (formData.app_name.length > 255) {
      errors.app_name = 'App name must be 255 characters or less';
    }

    if (!formData.route_path.trim()) {
      errors.route_path = 'Route path is required for the agent to be navigable';
    }

    if (!formData.icon_path.trim()) {
      errors.icon_path = 'Icon is required for the agent to display correctly';
    }

    setValidationErrors(errors);
    return Object.keys(errors).length === 0;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    if (!validateForm()) {
      return;
    }

    setSubmitting(true);
    try {
      await onSubmit(formData);
    } finally {
      setSubmitting(false);
    }
  };

  const updateFeatures = (key: keyof FeaturesModel, value: boolean) => {
    setFormData((prev: AgentTypeFormData) => ({
      ...prev,
      features: { ...prev.features, [key]: value },
    }));
  };

  const updateSecurity = (key: keyof SecurityModel, value: boolean) => {
    setFormData((prev: AgentTypeFormData) => ({
      ...prev,
      security: { ...prev.security, [key]: value },
    }));
  };

  const updateAccessControl = (key: keyof AccessControlModel, value: string[]) => {
    setFormData((prev: AgentTypeFormData) => ({
      ...prev,
      access_control: { ...prev.access_control, [key]: value },
    }));
  };

  // Handle drag end for MCP reordering
  const handleMcpDragEnd = (event: DragEndEvent) => {
    const { active, over } = event;

    if (over && active.id !== over.id) {
      setFormData((prev: AgentTypeFormData) => {
        const oldIndex = prev.mcp_servers.indexOf(active.id as string);
        const newIndex = prev.mcp_servers.indexOf(over.id as string);
        const newOrder = arrayMove(prev.mcp_servers, oldIndex, newIndex);
        return {
          ...prev,
          mcp_servers: newOrder,
          available_mcp_servers: newOrder,
        };
      });
    }
  };

  // Add MCP to selection (appends to end)
  const handleMcpAdd = (serverId: string) => {
    setFormData((prev: AgentTypeFormData) => {
      if (prev.mcp_servers.includes(serverId)) return prev;
      const newList = [...prev.mcp_servers, serverId];
      return {
        ...prev,
        mcp_servers: newList,
        available_mcp_servers: newList,
      };
    });
  };

  // Remove MCP from selection
  const handleMcpRemove = (serverId: string) => {
    setFormData((prev: AgentTypeFormData) => {
      const newList = prev.mcp_servers.filter((id: string) => id !== serverId);
      return {
        ...prev,
        mcp_servers: newList,
        available_mcp_servers: newList,
      };
    });
  };

  const handleTagInput = (
    e: React.KeyboardEvent<HTMLInputElement>,
    field: keyof AccessControlModel
  ) => {
    if (e.key === 'Enter' || e.key === ',') {
      e.preventDefault();
      const input = e.currentTarget;
      const value = input.value.trim();
      if (value && !formData.access_control[field].includes(value)) {
        updateAccessControl(field, [...formData.access_control[field], value]);
        input.value = '';
      }
    }
  };

  const removeTag = (field: keyof AccessControlModel, value: string) => {
    updateAccessControl(
      field,
      formData.access_control[field].filter((v: string) => v !== value)
    );
  };

  const addSamplePrompt = () => {
    setFormData((prev: AgentTypeFormData) => ({
      ...prev,
      sample_prompts: [
        ...prev.sample_prompts,
        { icon: '📊', icon_image: '', text: '', description: '', display_order: prev.sample_prompts.length },
      ],
    }));
  };

  const updateSamplePrompt = (index: number, field: keyof SamplePrompt, value: string | number) => {
    setFormData((prev: AgentTypeFormData) => ({
      ...prev,
      sample_prompts: prev.sample_prompts.map((p, i) => (i === index ? { ...p, [field]: value } : p)),
    }));
  };

  const removeSamplePrompt = (index: number) => {
    setFormData((prev: AgentTypeFormData) => ({
      ...prev,
      sample_prompts: prev.sample_prompts.filter((_, i) => i !== index),
    }));
  };

  const addQuickAction = () => {
    setFormData((prev: AgentTypeFormData) => ({
      ...prev,
      quick_actions: [
        ...prev.quick_actions,
        { icon: '🔍', icon_image: '', label: '', action: '', action_type: 'prefill', display_order: prev.quick_actions.length },
      ],
    }));
  };

  const updateQuickAction = (index: number, field: keyof QuickAction, value: string | number) => {
    setFormData((prev: AgentTypeFormData) => ({
      ...prev,
      quick_actions: prev.quick_actions.map((a, i) => (i === index ? { ...a, [field]: value } : a)),
    }));
  };

  const removeQuickAction = (index: number) => {
    setFormData((prev: AgentTypeFormData) => ({
      ...prev,
      quick_actions: prev.quick_actions.filter((_, i) => i !== index),
    }));
  };

  const renderSectionHeader = (title: string, section: string, description?: string) => (
    <button
      type="button"
      onClick={() => toggleSection(section)}
      className="w-full flex items-center justify-between py-3 text-left"
    >
      <div>
        <h3 className="text-lg font-semibold text-gray-900 dark:text-white">{title}</h3>
        {description && (
          <p className="text-sm text-gray-500 dark:text-gray-400">{description}</p>
        )}
      </div>
      {expandedSections[section] ? (
        <ChevronDownIcon className="h-5 w-5 text-gray-500" />
      ) : (
        <ChevronRightIcon className="h-5 w-5 text-gray-500" />
      )}
    </button>
  );

  return (
    <div className="mb-6 bg-white dark:bg-gray-800 rounded-lg shadow-md p-6">
      <div className="flex justify-between items-center mb-4">
        <h2 className="text-xl font-semibold text-gray-900 dark:text-white">
          {isEditing ? 'Edit Agent Type' : 'Create New Agent Type'}
        </h2>
        <button
          onClick={onCancel}
          className="text-gray-500 hover:text-gray-700 dark:text-gray-400 dark:hover:text-gray-200"
        >
          <XMarkIcon className="h-6 w-6" />
        </button>
      </div>

      <form onSubmit={handleSubmit} className="space-y-6">
        {/* Basic Information Section */}
        <div className="border-b border-gray-200 dark:border-gray-700">
          {renderSectionHeader('Basic Information', 'basic')}
          {expandedSections.basic && (
            <div className="pb-4 space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {/* Agent Name */}
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                    Agent Name *
                  </label>
                  <input
                    type="text"
                    required
                    disabled={isEditing}
                    maxLength={100}
                    value={formData.agent_name}
                    onChange={(e) =>
                      setFormData({ ...formData, agent_name: e.target.value.toLowerCase() })
                    }
                    className={`w-full px-3 py-2 border rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-[#00B14F] focus:border-transparent ${
                      validationErrors.agent_name
                        ? 'border-red-500'
                        : 'border-gray-300 dark:border-gray-600'
                    } ${isEditing ? 'opacity-60 cursor-not-allowed' : ''}`}
                    placeholder="my_agent_name"
                  />
                  {validationErrors.agent_name && (
                    <p className="mt-1 text-xs text-red-500">{validationErrors.agent_name}</p>
                  )}
                  <p className="mt-1 text-xs text-red-500 dark:text-red-400 font-medium">
                    Lowercase letters, numbers, and underscores only. Cannot be changed after creation.
                  </p>
                </div>

                {/* App Name */}
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                    App Name (Display Name) *
                  </label>
                  <input
                    type="text"
                    required
                    maxLength={255}
                    value={formData.app_name}
                    onChange={(e) => setFormData({ ...formData, app_name: e.target.value })}
                    className={`w-full px-3 py-2 border rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-[#00B14F] focus:border-transparent ${
                      validationErrors.app_name
                        ? 'border-red-500'
                        : 'border-gray-300 dark:border-gray-600'
                    }`}
                    placeholder="My Agent"
                  />
                  {validationErrors.app_name && (
                    <p className="mt-1 text-xs text-red-500">{validationErrors.app_name}</p>
                  )}
                </div>

              </div>

              {/* Home Description */}
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  Home Description
                </label>
                <textarea
                  rows={2}
                  value={formData.home_description}
                  onChange={(e) => setFormData({ ...formData, home_description: e.target.value })}
                  className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                  placeholder="Short description shown on the homepage tile"
                />
                <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
                  Displayed on the homepage dashboard tile. Markdown is supported.
                </p>
              </div>

              {/* Agent Description */}
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  Agent Description
                </label>
                <textarea
                  rows={2}
                  value={formData.agent_description}
                  onChange={(e) => setFormData({ ...formData, agent_description: e.target.value })}
                  className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                  placeholder="Description of this agent's purpose"
                />
                <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
                  Displayed in the sidebar and app context. Markdown is supported.
                </p>
              </div>

              {/* Long Description (Welcome Screen) */}
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  Welcome Screen Description
                </label>
                <textarea
                  rows={3}
                  value={formData.long_description}
                  onChange={(e) => setFormData({ ...formData, long_description: e.target.value })}
                  className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                  placeholder="Detailed description shown on the welcome screen"
                />
                <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
                  Long description shown on the agent's welcome screen. Markdown is supported.
                </p>
              </div>

              {/* Agent Icon */}
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  Agent Icon <span className="text-red-500">*</span>
                </label>

                {/* Icon Preview */}
                {isIconUrl && (
                  <div className="mb-3 flex items-center gap-3 p-3 bg-gray-50 dark:bg-gray-700/50 rounded-lg border border-gray-200 dark:border-gray-600">
                    <img
                      src={formData.icon_path}
                      alt="Agent icon"
                      className="w-12 h-12 object-contain rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-800"
                    />
                    <div className="flex-1 min-w-0">
                      <p className="text-sm text-gray-700 dark:text-gray-300 truncate">{formData.icon_path}</p>
                    </div>
                    {isEditing && (
                      <button
                        type="button"
                        onClick={handleIconDelete}
                        disabled={iconUploading}
                        className="text-red-600 hover:text-red-800 dark:text-red-400 dark:hover:text-red-300 disabled:opacity-50"
                        title="Remove icon"
                      >
                        <TrashIcon className="h-5 w-5" />
                      </button>
                    )}
                  </div>
                )}

                {/* Upload Button */}
                {isEditing ? (
                  <div className="flex items-center gap-3">
                    <input
                      ref={iconFileInputRef}
                      type="file"
                      accept="image/png,image/jpeg,image/svg+xml,image/webp"
                      onChange={handleIconUpload}
                      className="hidden"
                    />
                    <button
                      type="button"
                      onClick={() => iconFileInputRef.current?.click()}
                      disabled={iconUploading}
                      className="flex items-center gap-2 px-3 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-600 disabled:opacity-50"
                    >
                      {iconUploading ? (
                        <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-gray-600 dark:border-gray-300" />
                      ) : (
                        <CloudArrowUpIcon className="h-4 w-4" />
                      )}
                      {iconUploading ? 'Uploading...' : 'Upload Icon'}
                    </button>
                    <span className="text-xs text-gray-500 dark:text-gray-400">PNG, JPG, SVG, or WebP</span>
                  </div>
                ) : (
                  <p className="text-xs text-amber-600 dark:text-amber-400">
                    Save the agent type first, then edit to upload an icon.
                  </p>
                )}

                {/* Icon error */}
                {iconError && (
                  <p className="mt-1 text-xs text-red-600 dark:text-red-400">{iconError}</p>
                )}

                {/* Manual icon path fallback */}
                <div className="mt-2">
                  <input
                    type="text"
                    value={formData.icon_path}
                    onChange={(e) => setFormData({ ...formData, icon_path: e.target.value })}
                    className={`w-full px-3 py-2 text-sm border rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-[#00B14F] focus:border-transparent ${
                      validationErrors.icon_path
                        ? 'border-red-500 dark:border-red-500'
                        : 'border-gray-300 dark:border-gray-600'
                    }`}
                    placeholder="Or enter icon path/emoji manually"
                    required
                  />
                  {validationErrors.icon_path && (
                    <p className="mt-1 text-xs text-red-500">{validationErrors.icon_path}</p>
                  )}
                </div>
              </div>

              {/* Route Path */}
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  Route Path <span className="text-red-500">*</span>
                </label>
                <input
                  type="text"
                  value={formData.route_path}
                  onChange={(e) => setFormData({ ...formData, route_path: e.target.value })}
                  className={`w-full px-3 py-2 border rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-[#00B14F] focus:border-transparent ${
                    validationErrors.route_path
                      ? 'border-red-500 dark:border-red-500'
                      : 'border-gray-300 dark:border-gray-600'
                  }`}
                  placeholder="/agent-name"
                  required
                />
                {validationErrors.route_path ? (
                  <p className="mt-1 text-xs text-red-500">{validationErrors.route_path}</p>
                ) : (
                  <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
                    URL route path for this agent
                  </p>
                )}
              </div>

              {/* Categories */}
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  Categories
                </label>
                <div className="flex flex-wrap gap-2 mb-2">
                  {formData.categories.map((category: string) => (
                    <span
                      key={category}
                      className="inline-flex items-center gap-1 px-2 py-1 bg-purple-100 dark:bg-purple-900/30 rounded text-sm text-purple-800 dark:text-purple-300"
                    >
                      {category}
                      <button
                        type="button"
                        onClick={() =>
                          setFormData((prev: AgentTypeFormData) => ({
                            ...prev,
                            categories: prev.categories.filter((c: string) => c !== category),
                          }))
                        }
                        className="text-purple-500 hover:text-purple-700 dark:hover:text-purple-200"
                      >
                        <XMarkIcon className="h-4 w-4" />
                      </button>
                    </span>
                  ))}
                </div>
                <div className="flex gap-2">
                  <select
                    value=""
                    onChange={(e) => {
                      const { value } = e.target;
                      if (value === '__new__') {
                        setShowNewCategoryInput(true);
                      } else if (value && !formData.categories.includes(value)) {
                        setFormData((prev: AgentTypeFormData) => ({
                          ...prev,
                          categories: [...prev.categories, value],
                        }));
                      }
                    }}
                    className="flex-1 px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                  >
                    <option value="">Select a category...</option>
                    {availableCategories
                      .filter((cat) => !formData.categories.includes(cat))
                      .map((cat) => (
                        <option key={cat} value={cat}>{cat}</option>
                      ))}
                    <option value="__new__">+ Add new category...</option>
                  </select>
                </div>
                {showNewCategoryInput && (
                  <div className="flex gap-2 mt-2">
                    <input
                      type="text"
                      value={newCategoryValue}
                      onChange={(e) => setNewCategoryValue(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter') {
                          e.preventDefault();
                          const value = newCategoryValue.trim();
                          if (value && !formData.categories.includes(value)) {
                            setFormData((prev: AgentTypeFormData) => ({
                              ...prev,
                              categories: [...prev.categories, value],
                            }));
                            setAvailableCategories((prev) => prev.includes(value) ? prev : [...prev, value]);
                            setNewCategoryValue('');
                            setShowNewCategoryInput(false);
                          }
                        } else if (e.key === 'Escape') {
                          setShowNewCategoryInput(false);
                          setNewCategoryValue('');
                        }
                      }}
                      placeholder="Type new category and press Enter"
                      className="flex-1 px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                      autoFocus
                    />
                    <button
                      type="button"
                      onClick={() => {
                        const value = newCategoryValue.trim();
                        if (value && !formData.categories.includes(value)) {
                          setFormData((prev: AgentTypeFormData) => ({
                            ...prev,
                            categories: [...prev.categories, value],
                          }));
                          setAvailableCategories((prev) => prev.includes(value) ? prev : [...prev, value]);
                        }
                        setNewCategoryValue('');
                        setShowNewCategoryInput(false);
                      }}
                      className="px-3 py-2 bg-[#00B14F] hover:bg-[#009640] text-white rounded-lg text-sm transition-colors"
                    >
                      Add
                    </button>
                    <button
                      type="button"
                      onClick={() => { setShowNewCategoryInput(false); setNewCategoryValue(''); }}
                      className="px-3 py-2 bg-gray-200 hover:bg-gray-300 dark:bg-gray-600 dark:hover:bg-gray-500 text-gray-700 dark:text-gray-300 rounded-lg text-sm transition-colors"
                    >
                      Cancel
                    </button>
                  </div>
                )}
                <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
                  Tags to categorize this agent on the dashboard
                </p>
              </div>
            </div>
          )}
        </div>

        {/* System Prompt Section - Hidden for now, will be added in separate OmniAgent Admin portal */}
        {false && (<div className="border-b border-gray-200 dark:border-gray-700">
          {renderSectionHeader('System Prompt', 'prompt', 'Configure the system prompt for this agent')}
          {expandedSections.prompt && (
            <div className="pb-4">
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                Prompt Content
              </label>
              <textarea
                rows={8}
                value={formData.prompt_content}
                onChange={(e) => setFormData({ ...formData, prompt_content: e.target.value })}
                className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-[#00B14F] focus:border-transparent font-mono text-sm"
                placeholder="Enter the system prompt content..."
              />
            </div>
          )}
        </div>)}

        {/* Context Documents Section - Hidden for now, will be added in separate OmniAgent Admin portal */}
        {false && (<div className="border-b border-gray-200 dark:border-gray-700">
          {renderSectionHeader('Context Documents', 'context', 'Upload additional context files for this agent')}
          {expandedSections.context && (
            <div className="pb-4 space-y-4">
              {!isEditing ? (
                <p className="text-sm text-gray-500 dark:text-gray-400 italic">
                  Save the agent type first to upload context documents.
                </p>
              ) : (
                <>
                  {/* Error/Success Messages */}
                  {contextError && (
                    <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg p-3">
                      <p className="text-sm text-red-800 dark:text-red-200">{contextError}</p>
                    </div>
                  )}
                  {contextSuccess && (
                    <div className="bg-green-50 dark:bg-green-900/20 border border-green-200 dark:border-green-800 rounded-lg p-3">
                      <p className="text-sm text-green-800 dark:text-green-200">{contextSuccess}</p>
                    </div>
                  )}

                  {/* File Upload Area */}
                  <div>
                    <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                      Upload Files
                    </label>
                    <div
                      onClick={() => contextFileInputRef.current?.click()}
                      className="border-2 border-dashed border-gray-300 dark:border-gray-600 rounded-lg p-6 text-center cursor-pointer hover:border-[#00B14F] transition-colors"
                    >
                      <CloudArrowUpIcon className="h-10 w-10 mx-auto text-gray-400 dark:text-gray-500 mb-2" />
                      <p className="text-sm text-gray-600 dark:text-gray-400">
                        Click to select files or drag and drop
                      </p>
                      <p className="text-xs text-gray-500 dark:text-gray-500 mt-1">
                        Supported: {SUPPORTED_FILE_TYPES.slice(0, 8).join(', ')}... (max 10MB)
                      </p>
                    </div>
                    <input
                      ref={contextFileInputRef}
                      type="file"
                      multiple
                      onChange={handleContextFileSelect}
                      className="hidden"
                      accept={SUPPORTED_FILE_TYPES.join(',')}
                    />
                  </div>

                  {/* Selected Files to Upload */}
                  {selectedContextFiles.length > 0 && (
                    <div>
                      <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                        Files to Upload ({selectedContextFiles.length})
                      </label>
                      <div className="space-y-2">
                        {selectedContextFiles.map((file, index) => (
                          <div
                            key={`${file.name}-${index}`}
                            className="flex items-center justify-between bg-gray-50 dark:bg-gray-700 rounded-lg px-3 py-2"
                          >
                            <div className="flex items-center gap-2">
                              <DocumentIcon className="h-5 w-5 text-gray-400" />
                              <span className="text-sm text-gray-700 dark:text-gray-300">{file.name}</span>
                              <span className="text-xs text-gray-500">({formatFileSize(file.size)})</span>
                            </div>
                            <button
                              type="button"
                              onClick={() => removeSelectedContextFile(index)}
                              className="text-red-500 hover:text-red-700"
                            >
                              <XMarkIcon className="h-5 w-5" />
                            </button>
                          </div>
                        ))}
                      </div>
                      <button
                        type="button"
                        onClick={uploadContextFiles}
                        disabled={uploadingContext}
                        className="mt-3 flex items-center gap-2 bg-[#00B14F] hover:bg-[#009640] disabled:opacity-50 text-white px-4 py-2 rounded-lg transition-colors"
                      >
                        {uploadingContext ? (
                          <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white" />
                        ) : (
                          <CloudArrowUpIcon className="h-5 w-5" />
                        )}
                        Upload {selectedContextFiles.length} File(s)
                      </button>
                    </div>
                  )}

                  {/* Existing Files */}
                  <div>
                    <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                      Existing Context Files ({contextFiles.length})
                    </label>
                    {contextFilesLoading ? (
                      <div className="flex items-center gap-2 text-gray-500 dark:text-gray-400">
                        <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-gray-500" />
                        <span className="text-sm">Loading files...</span>
                      </div>
                    ) : contextFiles.length === 0 ? (
                      <p className="text-sm text-gray-500 dark:text-gray-400 italic">
                        No context files uploaded yet.
                      </p>
                    ) : (
                      <div className="space-y-2">
                        {contextFiles.map((file) => (
                          <div
                            key={file.filename}
                            className="flex items-center justify-between bg-gray-50 dark:bg-gray-700 rounded-lg px-3 py-2"
                          >
                            <div className="flex items-center gap-2">
                              <DocumentIcon className="h-5 w-5 text-gray-400" />
                              <span className="text-sm text-gray-700 dark:text-gray-300">{file.filename}</span>
                              <span className="text-xs text-gray-500">({formatFileSize(file.size_bytes)})</span>
                            </div>
                            <div className="flex items-center gap-2">
                              <button
                                type="button"
                                onClick={() => downloadContextFile(file.filename)}
                                className="text-blue-500 hover:text-blue-700"
                                title="Download"
                              >
                                <ArrowDownTrayIcon className="h-5 w-5" />
                              </button>
                              <button
                                type="button"
                                onClick={() => deleteContextFile(file.filename)}
                                className="text-red-500 hover:text-red-700"
                                title="Delete"
                              >
                                <TrashIcon className="h-5 w-5" />
                              </button>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </>
              )}
            </div>
          )}
        </div>)}

        {/* Welcome Config Section */}
        <div className="border-b border-gray-200 dark:border-gray-700">
          {renderSectionHeader('Welcome Screen Config', 'welcomeConfig', 'Configure welcome screen layout and custom section')}
          {expandedSections.welcomeConfig && (
            <div className="pb-4 space-y-4">
              {/* Layout Variant */}
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  Layout Variant
                </label>
                <select
                  value={formData.layout_variant}
                  onChange={(e) => setFormData({ ...formData, layout_variant: e.target.value })}
                  className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                >
                  <option value="grid">Grid</option>
                  <option value="centered">Centered</option>
                </select>
              </div>

              {/* Sample Prompts Title */}
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  Sample Prompts Title
                </label>
                <input
                  type="text"
                  value={formData.sample_prompts_title}
                  onChange={(e) => setFormData({ ...formData, sample_prompts_title: e.target.value })}
                  className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                  placeholder="Try these prompts:"
                />
              </div>

              {/* Custom Section */}
              <div className="bg-gray-50 dark:bg-gray-700 rounded-lg p-4 space-y-3">
                <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
                  Custom Section
                </span>
                <div>
                  <label className="block text-xs text-gray-500 dark:text-gray-400 mb-1">Description</label>
                  <input
                    type="text"
                    value={formData.custom_section_description}
                    onChange={(e) => setFormData({ ...formData, custom_section_description: e.target.value })}
                    className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                    placeholder="Custom section description"
                  />
                </div>
                <div>
                  <label className="block text-xs text-gray-500 dark:text-gray-400 mb-1">Button Label</label>
                  <input
                    type="text"
                    value={formData.custom_section_button_label}
                    onChange={(e) => setFormData({ ...formData, custom_section_button_label: e.target.value })}
                    className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                    placeholder="Button label"
                  />
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Sample Prompts Section - only shown when editing */}
        {isEditing && (<div className="border-b border-gray-200 dark:border-gray-700">
          {renderSectionHeader('Sample Prompts', 'samplePrompts', 'Configure sample prompts shown on the welcome screen')}
          {expandedSections.samplePrompts && (
            <div className="pb-4 space-y-3">
              {formData.sample_prompts.map((prompt, index) => (
                <div
                  key={index}
                  className="bg-gray-50 dark:bg-gray-700 rounded-lg p-4 space-y-3"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
                      Prompt {index + 1}
                    </span>
                    <button
                      type="button"
                      onClick={() => removeSamplePrompt(index)}
                      className="text-red-500 hover:text-red-700"
                      title="Remove"
                    >
                      <TrashIcon className="h-4 w-4" />
                    </button>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-12 gap-3">
                    <div className="md:col-span-4">
                      <label className="block text-xs text-gray-500 dark:text-gray-400 mb-1">Icon</label>
                      <div className="flex items-center gap-2">
                        {prompt.icon_image && (
                          <div className="relative">
                            <img src={prompt.icon_image} alt="icon" className="w-8 h-8 object-contain rounded border border-gray-200 dark:border-gray-600" />
                            {prompt.id && (
                              <button
                                type="button"
                                onClick={() => handleSamplePromptIconDelete(prompt.id!, index)}
                                disabled={samplePromptIconUploading[prompt.id]}
                                className="absolute -top-1 -right-1 w-4 h-4 bg-red-500 hover:bg-red-600 text-white rounded-full flex items-center justify-center text-xs"
                                title="Remove image"
                              >
                                <XMarkIcon className="h-3 w-3" />
                              </button>
                            )}
                          </div>
                        )}
                        <input
                          type="text"
                          value={prompt.icon || ''}
                          onChange={(e) => updateSamplePrompt(index, 'icon', e.target.value)}
                          className="w-16 px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm text-center focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                          placeholder="Emoji"
                          maxLength={4}
                        />
                        {prompt.id ? (
                          <label className={`cursor-pointer flex items-center gap-1 px-3 py-2 text-xs border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-600 ${samplePromptIconUploading[prompt.id] ? 'opacity-50 pointer-events-none' : ''}`}>
                            {samplePromptIconUploading[prompt.id] ? (
                              <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-gray-600 dark:border-gray-300" />
                            ) : (
                              <CloudArrowUpIcon className="h-4 w-4" />
                            )}
                            <span>{samplePromptIconUploading[prompt.id] ? 'Uploading...' : 'Upload'}</span>
                            <input
                              type="file"
                              accept="image/png,image/jpeg,image/svg+xml,image/webp"
                              className="hidden"
                              disabled={samplePromptIconUploading[prompt.id]}
                              onChange={(e) => {
                                const file = e.target.files?.[0];
                                if (file && prompt.id) {
                                  handleSamplePromptIconUpload(prompt.id, index, file);
                                }
                                e.target.value = '';
                              }}
                            />
                          </label>
                        ) : (
                          <span className="text-xs text-gray-400 dark:text-gray-500 italic">Save to upload</span>
                        )}
                      </div>
                    </div>
                    <div className="md:col-span-2">
                      <label className="block text-xs text-gray-500 dark:text-gray-400 mb-1">Order</label>
                      <input
                        type="number"
                        value={prompt.display_order}
                        onChange={(e) => updateSamplePrompt(index, 'display_order', parseInt(e.target.value, 10) || 0)}
                        className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                      />
                    </div>
                  </div>
                  <div>
                    <label className="block text-xs text-gray-500 dark:text-gray-400 mb-1">Text *</label>
                    <input
                      type="text"
                      value={prompt.text}
                      onChange={(e) => updateSamplePrompt(index, 'text', e.target.value)}
                      className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                      placeholder="Prompt text"
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-gray-500 dark:text-gray-400 mb-1">Description</label>
                    <input
                      type="text"
                      value={prompt.description}
                      onChange={(e) => updateSamplePrompt(index, 'description', e.target.value)}
                      className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                      placeholder="Short description"
                    />
                  </div>
                </div>
              ))}
              <button
                type="button"
                onClick={addSamplePrompt}
                className="flex items-center gap-2 text-sm text-[#00B14F] hover:text-[#009640] transition-colors"
              >
                <PlusIcon className="h-4 w-4" />
                Add Sample Prompt
              </button>
            </div>
          )}
        </div>)}

        {/* Quick Actions Section - only shown when editing */}
        {isEditing && (<div className="border-b border-gray-200 dark:border-gray-700">
          {renderSectionHeader('Quick Actions', 'quickActions', 'Configure quick action buttons on the welcome screen')}
          {expandedSections.quickActions && (
            <div className="pb-4 space-y-3">
              {formData.quick_actions.map((action, index) => (
                <div
                  key={index}
                  className="bg-gray-50 dark:bg-gray-700 rounded-lg p-4 space-y-3"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
                      Action {index + 1}
                    </span>
                    <button
                      type="button"
                      onClick={() => removeQuickAction(index)}
                      className="text-red-500 hover:text-red-700"
                      title="Remove"
                    >
                      <TrashIcon className="h-4 w-4" />
                    </button>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-12 gap-3">
                    <div className="md:col-span-5">
                      <label className="block text-xs text-gray-500 dark:text-gray-400 mb-1">Label *</label>
                      <input
                        type="text"
                        value={action.label}
                        onChange={(e) => updateQuickAction(index, 'label', e.target.value)}
                        className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                        placeholder="Button label"
                      />
                    </div>
                    <div className="md:col-span-5">
                      <label className="block text-xs text-gray-500 dark:text-gray-400 mb-1">Type</label>
                      <select
                        value={action.action_type}
                        onChange={(e) => updateQuickAction(index, 'action_type', e.target.value)}
                        className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                      >
                        <option value="prefill">Prefill</option>
                        <option value="file_upload">File Upload</option>
                        <option value="external_link">External Link</option>
                        <option value="glean_connect">Glean Connect</option>
                      </select>
                    </div>
                    <div className="md:col-span-2">
                      <label className="block text-xs text-gray-500 dark:text-gray-400 mb-1">Order</label>
                      <input
                        type="number"
                        value={action.display_order}
                        onChange={(e) => updateQuickAction(index, 'display_order', parseInt(e.target.value, 10) || 0)}
                        className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                      />
                    </div>
                  </div>
                  <div>
                    <label className="block text-xs text-gray-500 dark:text-gray-400 mb-1">Action *</label>
                    <input
                      type="text"
                      value={action.action}
                      onChange={(e) => updateQuickAction(index, 'action', e.target.value)}
                      className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                      placeholder="Prompt text or URL"
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-gray-500 dark:text-gray-400 mb-1">Icon</label>
                    <div className="flex items-center gap-2">
                      {action.icon_image && (
                        <div className="relative">
                          <img src={action.icon_image} alt="icon" className="w-8 h-8 object-contain rounded border border-gray-200 dark:border-gray-600" />
                          {action.id && (
                            <button
                              type="button"
                              onClick={() => handleQuickActionIconDelete(action.id!, index)}
                              disabled={quickActionIconUploading[action.id]}
                              className="absolute -top-1 -right-1 w-4 h-4 bg-red-500 hover:bg-red-600 text-white rounded-full flex items-center justify-center text-xs"
                              title="Remove image"
                            >
                              <XMarkIcon className="h-3 w-3" />
                            </button>
                          )}
                        </div>
                      )}
                      <input
                        type="text"
                        value={action.icon || ''}
                        onChange={(e) => updateQuickAction(index, 'icon', e.target.value)}
                        className="w-16 px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm text-center focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                        placeholder="Emoji"
                        maxLength={4}
                      />
                      {action.id ? (
                        <label className={`cursor-pointer flex items-center gap-1 px-3 py-2 text-xs border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-600 ${quickActionIconUploading[action.id] ? 'opacity-50 pointer-events-none' : ''}`}>
                          {quickActionIconUploading[action.id] ? (
                            <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-gray-600 dark:border-gray-300" />
                          ) : (
                            <CloudArrowUpIcon className="h-4 w-4" />
                          )}
                          <span>{quickActionIconUploading[action.id] ? 'Uploading...' : 'Upload'}</span>
                          <input
                            type="file"
                            accept="image/png,image/jpeg,image/svg+xml,image/webp"
                            className="hidden"
                            disabled={quickActionIconUploading[action.id]}
                            onChange={(e) => {
                              const file = e.target.files?.[0];
                              if (file && action.id) {
                                handleQuickActionIconUpload(action.id, index, file);
                              }
                              e.target.value = '';
                            }}
                          />
                        </label>
                      ) : (
                        <span className="text-xs text-gray-400 dark:text-gray-500 italic">Save to upload</span>
                      )}
                    </div>
                  </div>
                </div>
              ))}
              <button
                type="button"
                onClick={addQuickAction}
                className="flex items-center gap-2 text-sm text-[#00B14F] hover:text-[#009640] transition-colors"
              >
                <PlusIcon className="h-4 w-4" />
                Add Quick Action
              </button>
            </div>
          )}
        </div>)}

        {/* MCP Configuration Section */}
        <div className="border-b border-gray-200 dark:border-gray-700">
          {renderSectionHeader('MCP Configuration', 'mcp', 'Configure MCP servers for this agent')}
          {expandedSections.mcp && (
            <div className="pb-4 space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                  MCP Servers
                </label>

                {availableMcpServers.length === 0 ? (
                  <p className="text-sm text-gray-500 dark:text-gray-400">
                    No MCP servers available. Check your permissions.
                  </p>
                ) : (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    {/* Selected MCPs (Left) - Sortable */}
                    <div>
                      <p className="text-xs text-gray-500 dark:text-gray-400 mb-2">
                        Selected ({formData.mcp_servers.length})
                      </p>
                      <div className="min-h-[200px] p-3 bg-gray-50 dark:bg-gray-700/50 rounded-lg border border-gray-200 dark:border-gray-600">
                        {formData.mcp_servers.length === 0 ? (
                          <p className="text-sm text-gray-400 dark:text-gray-500 text-center py-8">
                            Click an MCP server to add it here
                          </p>
                        ) : (
                          <DndContext
                            sensors={sensors}
                            collisionDetection={closestCenter}
                            onDragEnd={handleMcpDragEnd}
                          >
                            <SortableContext
                              items={formData.mcp_servers}
                              strategy={verticalListSortingStrategy}
                            >
                              {formData.mcp_servers.map((serverId) => (
                                <SortableMcpItem
                                  key={serverId}
                                  id={serverId}
                                  onRemove={handleMcpRemove}
                                />
                              ))}
                            </SortableContext>
                          </DndContext>
                        )}
                      </div>
                      <p className="text-xs text-gray-400 dark:text-gray-500 mt-1">
                        Drag to reorder
                      </p>
                    </div>

                    {/* Available MCPs (Right) - Alphabetical */}
                    <div>
                      <p className="text-xs text-gray-500 dark:text-gray-400 mb-2">
                        Available ({availableMcpServers.filter(s => !formData.mcp_servers.includes(s)).length})
                      </p>
                      <div className="min-h-[200px] max-h-[300px] overflow-y-auto p-3 bg-gray-50 dark:bg-gray-700/50 rounded-lg border border-gray-200 dark:border-gray-600">
                        {availableMcpServers
                          .filter((serverId) => !formData.mcp_servers.includes(serverId))
                          .sort((a, b) => a.localeCompare(b))
                          .map((serverId) => (
                            <AvailableMcpItem
                              key={serverId}
                              id={serverId}
                              onAdd={handleMcpAdd}
                            />
                          ))}
                        {availableMcpServers.filter(s => !formData.mcp_servers.includes(s)).length === 0 && (
                          <p className="text-sm text-gray-400 dark:text-gray-500 text-center py-8">
                            All MCPs selected
                          </p>
                        )}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>

        {/* Feature Flags Section */}
        <div className="border-b border-gray-200 dark:border-gray-700">
          {renderSectionHeader('Feature Flags', 'features', 'Control agent behavior and visibility')}
          {expandedSections.features && (
            <div className="pb-4 space-y-3">
              <label className="flex items-center gap-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={formData.features.editable}
                  onChange={(e) => updateFeatures('editable', e.target.checked)}
                  className="w-4 h-4 text-[#00B14F] border-gray-300 rounded focus:ring-[#00B14F]"
                />
                <div>
                  <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
                    Editable
                  </span>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Allow users to customize this agent's configuration
                  </p>
                </div>
              </label>

              <label className="flex items-center gap-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={formData.features.user_specific}
                  onChange={(e) => updateFeatures('user_specific', e.target.checked)}
                  className="w-4 h-4 text-[#00B14F] border-gray-300 rounded focus:ring-[#00B14F]"
                />
                <div>
                  <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
                    User Specific
                  </span>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Each user has their own configuration for this agent
                  </p>
                </div>
              </label>

              <label className="flex items-center gap-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={formData.features.model_selection_open}
                  onChange={(e) => updateFeatures('model_selection_open', e.target.checked)}
                  className="w-4 h-4 text-[#00B14F] border-gray-300 rounded focus:ring-[#00B14F]"
                />
                <div>
                  <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
                    Model Selection Open
                  </span>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Allow users to select different AI models
                  </p>
                </div>
              </label>

              <label className="flex items-center gap-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={formData.features.hidden}
                  onChange={(e) => updateFeatures('hidden', e.target.checked)}
                  className="w-4 h-4 text-[#00B14F] border-gray-300 rounded focus:ring-[#00B14F]"
                />
                <div>
                  <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
                    Hidden
                  </span>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Hide this agent from the dashboard (only visible to those with permissions)
                  </p>
                </div>
              </label>

              <label className="flex items-center gap-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={formData.features.restricted}
                  onChange={(e) => updateFeatures('restricted', e.target.checked)}
                  className="w-4 h-4 text-[#00B14F] border-gray-300 rounded focus:ring-[#00B14F]"
                />
                <div>
                  <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
                    Restricted
                  </span>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Require explicit permissions to access this agent
                  </p>
                </div>
              </label>
            </div>
          )}
        </div>

        {/* Security Settings Section */}
        <div className="border-b border-gray-200 dark:border-gray-700">
          {renderSectionHeader('Security Settings', 'security', 'Configure security options')}
          {expandedSections.security && (
            <div className="pb-4">
              <label className="flex items-center gap-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={formData.security.redact_conversation_message}
                  onChange={(e) => updateSecurity('redact_conversation_message', e.target.checked)}
                  className="w-4 h-4 text-[#00B14F] border-gray-300 rounded focus:ring-[#00B14F]"
                />
                <div>
                  <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
                    Redact Conversation Messages
                  </span>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Redact sensitive information from conversation logs
                  </p>
                </div>
              </label>
            </div>
          )}
        </div>

        {/* Access Control Section */}
        <div className="border-b border-gray-200 dark:border-gray-700">
          {renderSectionHeader('Access Control', 'access', 'Configure who can access this agent')}
          {expandedSections.access && (
            <div className="pb-4 space-y-4">
              {/* Hardcoded Admins */}
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  Hardcoded Admins (usernames)
                </label>
                <div className="flex flex-wrap gap-2 mb-2">
                  {formData.access_control.hardcoded_admins.map((admin: string) => (
                    <span
                      key={admin}
                      className="inline-flex items-center gap-1 px-2 py-1 bg-gray-100 dark:bg-gray-700 rounded text-sm"
                    >
                      {admin}
                      <button
                        type="button"
                        onClick={() => removeTag('hardcoded_admins', admin)}
                        className="text-gray-500 hover:text-gray-700 dark:hover:text-gray-300"
                      >
                        <XMarkIcon className="h-4 w-4" />
                      </button>
                    </span>
                  ))}
                </div>
                <input
                  type="text"
                  placeholder="Type username and press Enter"
                  onKeyDown={(e) => handleTagInput(e, 'hardcoded_admins')}
                  className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                />
              </div>

              {/* User Only Roles */}
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  User Only Roles (LDAP groups with view access)
                </label>
                <div className="flex flex-wrap gap-2 mb-2">
                  {formData.access_control.user_only_roles.map((role: string) => (
                    <span
                      key={role}
                      className="inline-flex items-center gap-1 px-2 py-1 bg-blue-100 dark:bg-blue-900/30 rounded text-sm text-blue-800 dark:text-blue-300"
                    >
                      {role}
                      <button
                        type="button"
                        onClick={() => removeTag('user_only_roles', role)}
                        className="text-blue-500 hover:text-blue-700 dark:hover:text-blue-200"
                      >
                        <XMarkIcon className="h-4 w-4" />
                      </button>
                    </span>
                  ))}
                </div>
                <input
                  type="text"
                  placeholder="Type LDAP group and press Enter"
                  onKeyDown={(e) => handleTagInput(e, 'user_only_roles')}
                  className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                />
              </div>

              {/* Tile Admin Roles */}
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  Tile Admin Roles (LDAP groups with admin access)
                </label>
                <div className="flex flex-wrap gap-2 mb-2">
                  {formData.access_control.tile_admin_roles.map((role: string) => (
                    <span
                      key={role}
                      className="inline-flex items-center gap-1 px-2 py-1 bg-yellow-100 dark:bg-yellow-900/30 rounded text-sm text-yellow-800 dark:text-yellow-300"
                    >
                      {role}
                      <button
                        type="button"
                        onClick={() => removeTag('tile_admin_roles', role)}
                        className="text-yellow-500 hover:text-yellow-700 dark:hover:text-yellow-200"
                      >
                        <XMarkIcon className="h-4 w-4" />
                      </button>
                    </span>
                  ))}
                </div>
                <input
                  type="text"
                  placeholder="Type LDAP group and press Enter"
                  onKeyDown={(e) => handleTagInput(e, 'tile_admin_roles')}
                  className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white focus:ring-2 focus:ring-[#00B14F] focus:border-transparent"
                />
              </div>
            </div>
          )}
        </div>

        {/* Export Data Section */}
        {isEditing && (
          <div className="border-b border-gray-200 dark:border-gray-700">
            {renderSectionHeader('Export Data', 'export', 'Export conversation history for this agent')}
            {expandedSections.export && (
              <div className="pb-4 space-y-3">
                <p className="text-sm text-gray-500 dark:text-gray-400">
                  Download all sessions and messages as a ZIP of CSVs. Includes sub-agent sessions.
                </p>
                {exportError && (
                  <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg p-3">
                    <p className="text-sm text-red-800 dark:text-red-200">{exportError}</p>
                  </div>
                )}
                <button
                  type="button"
                  onClick={exportConversations}
                  disabled={exportingConversations}
                  className="flex items-center gap-2 bg-gray-100 hover:bg-gray-200 dark:bg-gray-700 dark:hover:bg-gray-600 disabled:opacity-50 text-gray-700 dark:text-gray-300 px-4 py-2 rounded-lg transition-colors"
                >
                  {exportingConversations ? (
                    <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-gray-600 dark:border-gray-300" />
                  ) : (
                    <ArrowDownTrayIcon className="h-5 w-5" />
                  )}
                  Export Conversation History
                </button>
              </div>
            )}
          </div>
        )}

        {/* Submit Buttons */}
        <div className="flex gap-3 pt-4">
          <button
            type="submit"
            disabled={submitting}
            className="bg-[#00B14F] hover:bg-[#009640] disabled:opacity-50 disabled:cursor-not-allowed text-white px-6 py-2 rounded-lg transition-colors flex items-center gap-2"
          >
            {submitting && (
              <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white"></div>
            )}
            {isEditing ? 'Update Agent Type' : 'Create Agent Type'}
          </button>
          <button
            type="button"
            onClick={onCancel}
            disabled={submitting}
            className="bg-gray-200 hover:bg-gray-300 dark:bg-gray-700 dark:hover:bg-gray-600 text-gray-700 dark:text-gray-300 px-6 py-2 rounded-lg transition-colors"
          >
            Cancel
          </button>
        </div>
      </form>
    </div>
  );
}

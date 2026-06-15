import { useState, useRef, useEffect, type ReactNode } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import {
  Play,
  Save,
  Plus,
  Trash2,
  FolderOpen,
  Network,
  MessageSquare,
  BarChart3,
  Loader2,
  HelpCircle,
  Undo2,
  Redo2,
} from 'lucide-react';
import { formatApiError } from '../../api/errors';
import { useGraphStore } from '../../store/graphStore';
import { useSimulationStore } from '../../store/simulationStore';
import { useUIStore, type AppMode } from '../../store/uiStore';
import { confirmDiscardUnsavedChanges } from '../../utils/dirtyGuard';
import { useMonteLogoSrc } from '../../utils/monteLogo';

const MODES: { id: AppMode; label: string; icon: ReactNode }[] = [
  { id: 'dag', label: 'DAG Builder', icon: <Network size={14} /> },
  { id: 'chat', label: 'AI Chat', icon: <MessageSquare size={14} /> },
  { id: 'results', label: 'Results', icon: <BarChart3 size={14} /> },
];

export function TopBar() {
  const queryClient = useQueryClient();
  const {
    graphName,
    setGraphName,
    graphDescription,
    setGraphDescription,
    saveGraph,
    isDirty,
    graphId,
    newGraph,
    undo,
    canUndo,
    redo,
    canRedo,
  } = useGraphStore();
  const { runSimulation, isRunning, stopPolling, clearResults } =
    useSimulationStore();
  const {
    mode,
    setMode,
    showOnboardingModal,
    setShowOnboardingModal,
    showProjectsPanel,
    setShowProjectsPanel,
  } = useUIStore();
  const [saving, setSaving] = useState(false);
  const [editingName, setEditingName] = useState(false);
  const [editingDesc, setEditingDesc] = useState(false);
  const nameInputRef = useRef<HTMLInputElement>(null);
  const descInputRef = useRef<HTMLInputElement>(null);
  const monteLogoSrc = useMonteLogoSrc();

  useEffect(() => {
    if (editingName) nameInputRef.current?.focus();
  }, [editingName]);

  useEffect(() => {
    if (editingDesc) descInputRef.current?.focus();
  }, [editingDesc]);

  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey) {
        if (e.shiftKey && e.key === 'z') {
          e.preventDefault();
          redo();
        } else if (!e.shiftKey && e.key === 'z') {
          e.preventDefault();
          undo();
        }
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [undo, redo]);

  const handleSave = async () => {
    setSaving(true);
    try {
      await saveGraph();
      await queryClient.invalidateQueries({ queryKey: ['graphs'] });
    } finally {
      setSaving(false);
    }
  };

  const handleClearCanvas = () => {
    // eslint-disable-next-line no-alert
    if (
      !window.confirm(
        'Remove all nodes and edges from the canvas? Unsaved changes will be lost.',
      )
    ) {
      return;
    }
    stopPolling();
    clearResults();
    newGraph();
  };

  const handleRun = async () => {
    try {
      const { nodes: currentNodes, edges: currentEdges } =
        useGraphStore.getState();
      const issues: string[] = [];
      if (currentNodes.length === 0)
        issues.push('The canvas is empty. Add nodes before running.');
      if (!currentNodes.some((n) => n.data.type === 'output'))
        issues.push('No Output KPI node found. Add one to see results.');
      const edgeTargets = new Set(currentEdges.map((e) => e.target));
      currentNodes
        .filter((n) => n.data.type === 'formula' && !edgeTargets.has(n.id))
        .forEach((n) =>
          issues.push(
            `Formula node "${n.data.label}" has no inputs connected.`,
          ),
        );
      currentNodes
        .filter((n) => n.data.type === 'data_source' && !n.data.connectorId)
        .forEach((n) =>
          issues.push(`Data source "${n.data.label}" has no data connected.`),
        );
      if (issues.length > 0) {
        // eslint-disable-next-line no-alert
        window.alert(
          `Fix the following before running:\n\n${issues
            .map((i) => `• ${i}`)
            .join('\n')}`,
        );
        return;
      }

      if (!graphId) {
        await saveGraph();
      }
      const { graphId: id } = useGraphStore.getState();
      if (!id) {
        window.alert(
          'Could not save the graph. Check the Network tab for errors to the API.',
        ); // eslint-disable-line no-alert
        return;
      }
      await saveGraph();
      await runSimulation(id);
      setMode('results');
    } catch (e) {
      console.error('Run simulation failed', e); // eslint-disable-line no-console
      const detail = formatApiError(e);
      // eslint-disable-next-line no-alert
      window.alert(
        `Could not save or run the simulation.\n\n${detail}\n\n` +
          'If you see Network Error: start the API (uvicorn on port 8000) and keep `npm run dev` running so /api is proxied.',
      );
    }
  };

  return (
    <div
      data-no-print
      className="min-h-12 py-1 flex items-center px-2 sm:px-4 gap-1.5 sm:gap-3 flex-shrink-0 bg-gray-50 dark:bg-gray-900 border-b border-gray-200 dark:border-gray-700 flex-wrap"
    >
      <img
        src={monteLogoSrc}
        alt="Monte"
        className="h-8 w-auto max-h-8 object-contain rounded-md shrink-0"
      />

      <div className="flex flex-col justify-center gap-0.5 min-w-0 max-w-[8rem] sm:max-w-sm shrink">
        <div className="flex items-center gap-1 min-h-[1.25rem]">
          {editingName ? (
            <input
              ref={nameInputRef}
              value={graphName}
              onChange={(e) => setGraphName(e.target.value)}
              onBlur={() => setEditingName(false)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === 'Escape')
                  setEditingName(false);
              }}
              className="bg-transparent text-gray-800 dark:text-gray-200 text-sm font-medium border-b border-blue-500 focus:outline-none px-1 py-0 w-full min-w-0 leading-tight"
              placeholder="Project name"
            />
          ) : (
            <button
              type="button"
              onClick={() => setEditingName(true)}
              className="text-left text-gray-800 dark:text-gray-200 text-sm font-medium px-1 py-0 leading-tight hover:text-blue-600 dark:hover:text-blue-400 transition-colors truncate max-w-full"
              title="Click to rename"
            >
              {graphName || 'Untitled Model'}
            </button>
          )}
          {isDirty && (
            <span className="text-gray-400 dark:text-gray-500 text-xs shrink-0">
              ●
            </span>
          )}
        </div>
        {editingDesc ? (
          <input
            ref={descInputRef}
            value={graphDescription}
            onChange={(e) => setGraphDescription(e.target.value)}
            onBlur={() => setEditingDesc(false)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === 'Escape')
                setEditingDesc(false);
            }}
            className="bg-transparent text-gray-500 dark:text-gray-400 text-[11px] border-b border-blue-500 focus:outline-none px-1 py-0 w-full leading-tight"
            placeholder="Add description"
          />
        ) : (
          <button
            type="button"
            onClick={() => setEditingDesc(true)}
            className="text-left text-gray-400 dark:text-gray-500 text-[11px] px-1 py-0 leading-tight hover:text-blue-500 dark:hover:text-blue-400 transition-colors truncate max-w-full"
            title="Click to edit description"
          >
            {graphDescription || 'Add description'}
          </button>
        )}
      </div>

      <div className="flex bg-gray-200 dark:bg-gray-800 rounded-lg p-0.5 shrink-0">
        {MODES.map(({ id, label, icon }) => (
          <button
            key={id}
            onClick={() => setMode(id)}
            className={`flex items-center gap-1 px-2 sm:px-3 py-1 rounded-md text-xs transition-colors ${
              mode === id
                ? 'bg-blue-600 text-white'
                : 'text-gray-500 dark:text-gray-400 hover:text-gray-900 dark:hover:text-white'
            }`}
          >
            {icon}
            <span className="hidden sm:inline">{label}</span>
          </button>
        ))}
      </div>

      <div className="flex-1" />

      <button
        onClick={() => setShowProjectsPanel(!showProjectsPanel)}
        className={`flex items-center gap-1.5 text-xs px-2 py-1.5 rounded shrink-0 ${
          showProjectsPanel
            ? 'bg-blue-600 text-white'
            : 'text-gray-500 dark:text-gray-400 hover:text-gray-900 dark:hover:text-white hover:bg-gray-200 dark:hover:bg-gray-800'
        }`}
        title="Open or manage saved projects"
      >
        <FolderOpen size={14} />{' '}
        <span className="hidden sm:inline">Projects</span>
      </button>
      <button
        onClick={() => setShowOnboardingModal(!showOnboardingModal)}
        className={`p-1.5 rounded shrink-0 ${
          showOnboardingModal
            ? 'bg-blue-600 text-white'
            : 'text-gray-500 dark:text-gray-400 hover:text-gray-900 dark:hover:text-white hover:bg-gray-200 dark:hover:bg-gray-800'
        }`}
        title="Help & templates"
      >
        <HelpCircle size={16} />
      </button>
      <button
        onClick={() => {
          if (!confirmDiscardUnsavedChanges()) return;
          stopPolling();
          clearResults();
          newGraph();
        }}
        className="flex items-center gap-1.5 text-gray-500 dark:text-gray-400 hover:text-gray-900 dark:hover:text-white text-xs px-2 py-1.5 rounded hover:bg-gray-200 dark:hover:bg-gray-800 shrink-0"
        title="New blank project (asks if you have unsaved changes)"
      >
        <Plus size={14} /> <span className="hidden md:inline">New</span>
      </button>
      <button
        onClick={undo}
        disabled={!canUndo}
        className="flex items-center gap-1.5 text-gray-500 dark:text-gray-400 hover:text-gray-900 dark:hover:text-white disabled:opacity-30 text-xs px-2 py-1.5 rounded hover:bg-gray-200 dark:hover:bg-gray-800 shrink-0"
        title="Undo last change (Ctrl+Z / ⌘Z)"
      >
        <Undo2 size={14} /> <span className="hidden md:inline">Undo</span>
      </button>
      <button
        onClick={redo}
        disabled={!canRedo}
        className="flex items-center gap-1.5 text-gray-500 dark:text-gray-400 hover:text-gray-900 dark:hover:text-white disabled:opacity-30 text-xs px-2 py-1.5 rounded hover:bg-gray-200 dark:hover:bg-gray-800 shrink-0"
        title="Redo (⌘⇧Z)"
      >
        <Redo2 size={14} /> <span className="hidden md:inline">Redo</span>
      </button>
      <button
        onClick={handleClearCanvas}
        className="hidden md:flex items-center gap-1.5 text-gray-500 dark:text-gray-400 hover:text-gray-900 dark:hover:text-white text-xs px-2 py-1.5 rounded hover:bg-gray-200 dark:hover:bg-gray-800 border border-transparent hover:border-red-300 dark:hover:border-red-900/50 hover:text-red-600 dark:hover:text-red-300 shrink-0"
        title="Remove all nodes and edges"
      >
        <Trash2 size={14} /> Clear canvas
      </button>
      <button
        onClick={handleSave}
        disabled={saving || !isDirty}
        className="flex items-center gap-1.5 text-gray-500 dark:text-gray-400 hover:text-gray-900 dark:hover:text-white disabled:opacity-40 text-xs px-2 py-1.5 rounded hover:bg-gray-200 dark:hover:bg-gray-800 shrink-0"
      >
        {saving ? (
          <Loader2 size={14} className="animate-spin" />
        ) : (
          <Save size={14} />
        )}
        <span className="hidden sm:inline">Save</span>
      </button>
      <button
        onClick={handleRun}
        disabled={isRunning}
        className="flex items-center gap-1.5 bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white text-xs px-3 py-1.5 rounded-lg shrink-0 whitespace-nowrap"
      >
        {isRunning ? (
          <Loader2 size={14} className="animate-spin" />
        ) : (
          <Play size={14} />
        )}
        Run Simulation
      </button>
    </div>
  );
}

import type { MouseEvent } from 'react';
import { createPortal } from 'react-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { FolderOpen, X, Loader2, Copy, Trash2, Plus } from 'lucide-react';
import { formatApiError } from '../../api/errors';
import { graphsApi } from '../../api/client';
import type { Graph } from '../../types/graph';
import { useGraphStore } from '../../store/graphStore';
import { useSimulationStore } from '../../store/simulationStore';
import { useUIStore } from '../../store/uiStore';
import { confirmDiscardUnsavedChanges } from '../../utils/dirtyGuard';

function formatUpdated(iso: string) {
  try {
    const d = new Date(iso);
    return d.toLocaleString(undefined, {
      dateStyle: 'medium',
      timeStyle: 'short',
    });
  } catch {
    return iso;
  }
}

export function ProjectsPanel() {
  const queryClient = useQueryClient();
  const { setShowProjectsPanel } = useUIStore();
  const { loadGraph, graphId, newGraph } = useGraphStore();
  const { stopPolling, clearResults } = useSimulationStore();

  const {
    data: graphs = [],
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ['graphs'],
    queryFn: () => graphsApi.list() as Promise<Graph[]>,
  });

  const close = () => setShowProjectsPanel(false);

  const afterMutation = async () => {
    await queryClient.invalidateQueries({ queryKey: ['graphs'] });
  };

  const handleOpen = (g: Graph) => {
    if (!confirmDiscardUnsavedChanges()) return;
    stopPolling();
    clearResults();
    loadGraph(g);
    close();
  };

  const handleNewProject = () => {
    if (!confirmDiscardUnsavedChanges()) return;
    stopPolling();
    clearResults();
    newGraph();
    close();
  };

  const handleDuplicate = async (e: MouseEvent, id: string) => {
    e.stopPropagation();
    try {
      await graphsApi.duplicate(id);
      await afterMutation();
    } catch (err) {
      window.alert(`Duplicate failed: ${formatApiError(err)}`); // eslint-disable-line no-alert
    }
  };

  const handleDelete = async (e: MouseEvent, id: string, name: string) => {
    e.stopPropagation();
    // eslint-disable-next-line no-alert
    if (!window.confirm(`Delete project "${name}"? This cannot be undone.`))
      return;
    try {
      await graphsApi.delete(id);
      if (graphId === id) {
        stopPolling();
        clearResults();
        newGraph();
      }
      await afterMutation();
    } catch (err) {
      window.alert(`Delete failed: ${formatApiError(err)}`); // eslint-disable-line no-alert
    }
  };

  return createPortal(
    <div
      className="fixed inset-0 flex items-center justify-center p-4"
      style={{ zIndex: 9999, backgroundColor: 'rgba(0, 0, 0, 0.50)' }}
      role="dialog"
      aria-modal="true"
      aria-labelledby="projects-panel-title"
      onClick={close}
    >
      <div
        className="bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-700 rounded-xl shadow-xl flex flex-col overflow-hidden"
        style={{ width: '100%', maxWidth: 672, maxHeight: '85vh' }}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between px-5 py-4 border-b border-gray-200 dark:border-gray-700">
          <div className="flex items-center gap-2">
            <FolderOpen
              className="text-blue-500 dark:text-blue-400"
              size={22}
            />
            <h2
              id="projects-panel-title"
              className="text-lg font-semibold text-gray-900 dark:text-white"
            >
              Projects
            </h2>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleNewProject}
              className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white"
            >
              <Plus size={14} /> New project
            </button>
            <button
              type="button"
              onClick={close}
              className="text-gray-400 hover:text-gray-900 dark:hover:text-white p-2 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-800"
              aria-label="Close"
            >
              <X size={18} />
            </button>
          </div>
        </div>

        <p className="px-5 py-2 text-xs text-gray-400 dark:text-gray-500 border-b border-gray-100 dark:border-gray-800">
          Save from the toolbar to persist your DAG. Open a project to keep
          editing or running simulations.
        </p>

        <div className="flex-1 overflow-y-auto min-h-[200px]">
          {isLoading && (
            <div className="flex items-center justify-center gap-2 py-16 text-gray-400 text-sm">
              <Loader2 size={18} className="animate-spin" /> Loading projects…
            </div>
          )}
          {isError && (
            <div className="p-6 text-center text-sm text-red-500 dark:text-red-300">
              {formatApiError(error)}
              <button
                type="button"
                onClick={() => refetch()}
                className="block mx-auto mt-3 text-blue-500 dark:text-blue-400 hover:underline text-xs"
              >
                Retry
              </button>
            </div>
          )}
          {!isLoading && !isError && graphs.length === 0 && (
            <div className="p-10 text-center text-gray-400 dark:text-gray-500 text-sm">
              No saved projects yet. Build a DAG and click{' '}
              <strong className="text-gray-600 dark:text-gray-400">Save</strong>
              , or start with{' '}
              <strong className="text-gray-600 dark:text-gray-400">
                New project
              </strong>
              .
            </div>
          )}
          {!isLoading && !isError && graphs.length > 0 && (
            <ul className="divide-y divide-gray-100 dark:divide-gray-800">
              {graphs.map((g) => (
                <li key={g.id}>
                  <button
                    type="button"
                    onClick={() => handleOpen(g)}
                    className="w-full text-left px-5 py-3 hover:bg-gray-50 dark:hover:bg-gray-800/80 flex gap-4 items-start group"
                  >
                    <div className="flex-1 min-w-0">
                      <div className="text-gray-900 dark:text-white font-medium truncate">
                        {g.name}
                      </div>
                      {g.description ? (
                        <div className="text-gray-400 dark:text-gray-500 text-xs mt-0.5 line-clamp-2">
                          {g.description}
                        </div>
                      ) : null}
                      <div className="text-gray-400 dark:text-gray-600 text-xs mt-1">
                        {g.nodes?.length ?? 0} nodes · Updated{' '}
                        {formatUpdated(g.updated_at)}
                      </div>
                    </div>
                    <div className="flex items-center gap-1 shrink-0 opacity-0 group-hover:opacity-100 transition-opacity">
                      <button
                        type="button"
                        title="Duplicate"
                        onClick={(e) => handleDuplicate(e, g.id)}
                        className="p-2 rounded-lg text-gray-400 hover:text-gray-900 dark:hover:text-white hover:bg-gray-200 dark:hover:bg-gray-700"
                      >
                        <Copy size={14} />
                      </button>
                      <button
                        type="button"
                        title="Delete"
                        onClick={(e) => handleDelete(e, g.id, g.name)}
                        className="p-2 rounded-lg text-gray-400 hover:text-red-500 dark:hover:text-red-300 hover:bg-gray-200 dark:hover:bg-gray-700"
                      >
                        <Trash2 size={14} />
                      </button>
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>,
    document.body,
  );
}

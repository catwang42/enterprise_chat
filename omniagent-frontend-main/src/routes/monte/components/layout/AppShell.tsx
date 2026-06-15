import { useEffect, useRef } from 'react';
import { useUIStore } from '../../store/uiStore';
import { TopBar } from './TopBar';
import { NodePalette, DAGCanvas } from '../dag/DAGCanvas';
import { NodeConfigPanel } from '../dag/NodeConfigPanel';
import { ResultsPanel } from '../simulation/ResultsPanel';
import { AIChatPanel } from '../ai/AIChatPanel';
import { OnboardingModal } from './OnboardingModal';
import { ProjectsPanel } from './ProjectsPanel';
import { useGraphStore } from '../../store/graphStore';
import { graphsApi } from '../../api/client';
import type { Graph } from '../../types/graph';
import { readProjectIdFromUrl, syncProjectToUrl } from '../../utils/projectUrl';

const ONBOARDED_KEY = 'causal_onboarded';

export function AppShell() {
  const {
    mode,
    showOnboardingModal,
    setShowOnboardingModal,
    showProjectsPanel,
  } = useUIStore();
  const { selectedNodeId, loadGraph } = useGraphStore();
  const urlProjectBootstrapped = useRef(false);

  useEffect(() => {
    if (urlProjectBootstrapped.current) return;
    const id = readProjectIdFromUrl();
    if (!id) return;
    urlProjectBootstrapped.current = true;
    graphsApi
      .get(id)
      .then((g) => loadGraph(g as Graph))
      .catch(() => {
        syncProjectToUrl(null);
        urlProjectBootstrapped.current = false;
      });
  }, [loadGraph]);

  useEffect(() => {
    if (!localStorage.getItem(ONBOARDED_KEY)) {
      setShowOnboardingModal(true);
    }
  }, [setShowOnboardingModal]);

  const handleCloseModal = () => {
    localStorage.setItem(ONBOARDED_KEY, '1');
    setShowOnboardingModal(false);
  };

  return (
    <div
      className="flex flex-col overflow-hidden bg-white dark:bg-gray-900 text-gray-900 dark:text-white print:overflow-visible print:h-auto"
      style={{
        height: 'calc(100vh - 4rem - var(--message-banner-height, 0px))',
      }}
    >
      <TopBar />

      {/* ── DAG mode: palette + canvas fill the row; config overlays from the right ── */}
      {mode === 'dag' && (
        <div className="flex-1 flex min-h-0 overflow-hidden relative">
          <div className="w-44 min-w-[10rem] shrink-0 overflow-y-auto overflow-x-hidden bg-gray-50 dark:bg-gray-900 border-r border-gray-200 dark:border-gray-700">
            <NodePalette />
          </div>
          <DAGCanvas />
          {selectedNodeId && <NodeConfigPanel />}
        </div>
      )}

      {/* ── Chat mode ── */}
      {mode === 'chat' && (
        <div className="flex-1 flex min-h-0 overflow-hidden">
          <div className="flex-1 min-w-0 overflow-hidden">
            <AIChatPanel />
          </div>
          <div className="w-56 flex-shrink-0 border-l border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-950">
            <div className="px-3 py-2 border-b border-gray-200 dark:border-gray-700">
              <div className="text-[10px] font-semibold text-gray-400 dark:text-gray-500 uppercase tracking-wider">
                Live Preview
              </div>
            </div>
            <div style={{ height: 'calc(100% - 33px)' }}>
              <DAGCanvas />
            </div>
          </div>
        </div>
      )}

      {/* ── Results mode ── */}
      {mode === 'results' && (
        <>
          <div className="flex-1 flex min-h-0 overflow-hidden">
            <ResultsPanel />
            <div
              data-results-graph-sidebar
              className="w-64 flex-shrink-0 border-l border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-950"
            >
              <div className="p-3 border-b border-gray-200 dark:border-gray-700">
                <div className="text-xs text-gray-500 dark:text-gray-400 uppercase tracking-wider">
                  Graph
                </div>
              </div>
              <div style={{ height: 'calc(100% - 40px)' }}>
                <DAGCanvas />
              </div>
            </div>
          </div>
        </>
      )}

      {showProjectsPanel && <ProjectsPanel />}
      {showOnboardingModal && <OnboardingModal onClose={handleCloseModal} />}
    </div>
  );
}

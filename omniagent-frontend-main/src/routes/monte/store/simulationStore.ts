import { create } from 'zustand';
import type { SimulationRun, SimulationResults } from '../types/graph';
import { simulationsApi } from '../api/client';
import { formatApiError } from '../api/errors';

interface SimulationStore {
  currentRun: SimulationRun | null;
  results: SimulationResults | null;
  isRunning: boolean;
  selectedOutputNodeId: string | null;
  nIterations: number;
  pollingInterval: ReturnType<typeof setInterval> | null;

  runSimulation: (graphId: string) => Promise<void>;
  pollStatus: (runId: string) => void;
  stopPolling: () => void;
  setSelectedOutput: (nodeId: string | null) => void;
  setIterations: (n: number) => void;
  clearResults: () => void;
}

export const useSimulationStore = create<SimulationStore>((set, get) => ({
  currentRun: null,
  results: null,
  isRunning: false,
  selectedOutputNodeId: null,
  nIterations: 10_000,
  pollingInterval: null,

  runSimulation: async (graphId) => {
    set({ isRunning: true, results: null });
    try {
      const run = await simulationsApi.enqueue(graphId, get().nIterations);
      set({ currentRun: run });
      // Since backend runs synchronously, we check status immediately
      get().pollStatus(run.run_id);
    } catch (err) {
      // eslint-disable-next-line no-console
      console.error('Simulation enqueue failed', err);
      set({ isRunning: false, currentRun: null });
      throw new Error(formatApiError(err));
    }
  },

  pollStatus: (runId) => {
    get().stopPolling();
    const interval = setInterval(async () => {
      try {
        const run = await simulationsApi.get(runId);
        set({ currentRun: run });
        if (run.status === 'completed') {
          set({
            results: run.results ?? null,
            isRunning: false,
            currentRun: run,
          });
          get().stopPolling();
        } else if (run.status === 'failed') {
          set({ isRunning: false, currentRun: run, results: null });
          get().stopPolling();
        }
      } catch (err) {
        // eslint-disable-next-line no-console
        console.error('Simulation poll failed', err);
        set({ isRunning: false, currentRun: null });
        get().stopPolling();
      }
    }, 1000);
    set({ pollingInterval: interval });
  },

  stopPolling: () => {
    const { pollingInterval } = get();
    if (pollingInterval) {
      clearInterval(pollingInterval);
      set({ pollingInterval: null });
    }
  },

  setSelectedOutput: (nodeId) => set({ selectedOutputNodeId: nodeId }),
  setIterations: (n) => set({ nIterations: n }),
  clearResults: () => set({ results: null, currentRun: null }),
}));

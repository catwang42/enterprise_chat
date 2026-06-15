import { create } from 'zustand';

export type AppMode = 'dag' | 'chat' | 'results';

interface UIStore {
  mode: AppMode;
  setMode: (mode: AppMode) => void;
  rightPanelOpen: boolean;
  setRightPanelOpen: (open: boolean) => void;
  sidebarOpen: boolean;
  setSidebarOpen: (open: boolean) => void;
  showOnboardingModal: boolean;
  setShowOnboardingModal: (show: boolean) => void;
  showProjectsPanel: boolean;
  setShowProjectsPanel: (show: boolean) => void;
}

export const useUIStore = create<UIStore>((set) => ({
  mode: 'dag',
  setMode: (mode) => set({ mode }),
  rightPanelOpen: true,
  setRightPanelOpen: (open) => set({ rightPanelOpen: open }),
  sidebarOpen: true,
  setSidebarOpen: (open) => set({ sidebarOpen: open }),
  showOnboardingModal: false,
  setShowOnboardingModal: (show) => set({ showOnboardingModal: show }),
  showProjectsPanel: false,
  setShowProjectsPanel: (show) => set({ showProjectsPanel: show }),
}));

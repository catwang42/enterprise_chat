import React, { createContext, useContext, useState, useCallback } from 'react';
import type { TourProps } from '@duxton-web/ui';

interface TourContextType {
  isTourOpen: boolean;
  openTour: () => void;
  closeTour: () => void;
  currentStep: number;
  setCurrentStep: (step: number) => void;
}

const TourContext = createContext<TourContextType | null>(null);

export function TourProvider({ children }: { children: React.ReactNode }) {
  const [isTourOpen, setIsTourOpen] = useState(false);
  const [currentStep, setCurrentStep] = useState(0);

  const openTour = useCallback(() => {
    setCurrentStep(0);
    setIsTourOpen(true);
  }, []);

  const closeTour = useCallback(() => {
    setIsTourOpen(false);
    setCurrentStep(0);
  }, []);

  return (
    <TourContext.Provider
      value={{
        isTourOpen,
        openTour,
        closeTour,
        currentStep,
        setCurrentStep,
      }}
    >
      {children}
    </TourContext.Provider>
  );
}

export function useTour() {
  const context = useContext(TourContext);
  if (!context) {
    throw new Error('useTour must be used within a TourProvider');
  }
  return context;
}

// Helper to get tour target element - returns null if not found
const getTourTarget = (id: string): HTMLElement | null =>
  document.getElementById(id);

// Tour steps configuration for Insights Lab
export const insightsLabTourSteps: TourProps['steps'] = [
  {
    title: 'Welcome to Insights Lab',
    description: (
      <div style={{ textAlign: 'center' }}>
        <img
          src="/images/insights_icon.png"
          alt="Insights Lab"
          style={{ width: '64px', height: '64px', margin: '0 auto 16px' }}
        />
        <p style={{ marginBottom: '12px', fontSize: '15px' }}>
          Your AI-powered workspace for data analysis, visualization, and
          insights.
        </p>
        <p style={{ color: '#6b7280', fontSize: '14px' }}>
          Let's take a quick tour to help you get started with the key features.
        </p>
      </div>
    ),
    // No target - this will be centered on screen
    target: null,
  },
  {
    title: 'Model Selector',
    description: (
      <>
        <img
          src="/images/tour-model-selector.png"
          alt="Model Selector"
          style={{
            display: 'block',
            margin: '8px auto 0',
            width: '100%',
            maxWidth: '280px',
            borderRadius: '8px',
            border: '1px solid #e5e7eb',
          }}
        />
        <p style={{ marginTop: '12px' }}>
          Choose your AI model here. Different models have different
          capabilities and response styles.
        </p>
      </>
    ),
    target: (() => getTourTarget('tour-model-selector')) as () => HTMLElement,
    placement: 'bottom',
  },
  {
    title: 'Temperature Control',
    description: (
      <>
        <img
          src="/images/tour-temperature-selector.gif"
          alt="Temperature Selector"
          style={{
            display: 'block',
            margin: '8px auto 0',
            width: '100%',
            maxWidth: '280px',
            borderRadius: '8px',
            border: '1px solid #e5e7eb',
          }}
        />
        <p style={{ marginTop: '12px' }}>
          Adjust the creativity of responses. Lower values give more focused
          answers, higher values are more creative.
        </p>
      </>
    ),
    target: (() =>
      getTourTarget('tour-temperature-selector')) as () => HTMLElement,
    placement: 'bottom',
  },
  {
    title: 'MCP Tools',
    description: (
      <>
        <img
          src="/images/tour-mcp-tools.gif"
          alt="MCP Tools Panel"
          style={{
            display: 'block',
            margin: '8px auto 0',
            width: '100%',
            maxWidth: '200px',
            maxHeight: '350px',
            objectFit: 'contain',
            borderRadius: '8px',
            border: '1px solid #e5e7eb',
          }}
        />
        <p style={{ marginTop: '12px', fontSize: '14px' }}>
          Select and reorder MCP tools based on your preference. Drag to
          reorder, click to enable/disable.
        </p>
      </>
    ),
    target: (() => getTourTarget('tour-mcp-selector')) as () => HTMLElement,
    placement: 'left',
  },
  {
    title: 'New Chat',
    description: (
      <>
        <img
          src="/images/new-chat-tour.gif"
          alt="New Chat"
          style={{
            display: 'block',
            margin: '8px auto 0',
            width: '100%',
            maxWidth: '280px',
            borderRadius: '8px',
            border: '1px solid #e5e7eb',
          }}
        />
        <p style={{ marginTop: '12px' }}>
          Start a fresh conversation anytime. Your previous chats are saved in
          the sidebar.
        </p>
      </>
    ),
    target: (() => getTourTarget('tour-new-chat')) as () => HTMLElement,
    placement: 'right',
  },
  {
    title: 'Sample Prompts',
    description:
      'Get started quickly with these sample prompts! Click any prompt to begin your first conversation and explore what Insights Lab can do.',
    target: (() => getTourTarget('tour-sample-prompts')) as () => HTMLElement,
    placement: 'top',
  },
];

// Tour steps configuration for Funnelytics (multi-page: Explore → Build → Heat Map)
export const funnelyticsTourSteps = {
  explore: [
    {
      title: 'Welcome to Funnelytics!',
      description: (
        <div style={{ textAlign: 'center' }}>
          <img
            src="/funnelytics-logo.png"
            alt="Funnelytics"
            style={{ width: '64px', height: '64px', margin: '0 auto 16px' }}
          />
          <p style={{ marginBottom: '12px', fontSize: '15px' }}>
            Your platform for building, exploring, and analyzing user funnels.
          </p>
          <p style={{ color: '#6b7280', fontSize: '14px' }}>
            Let&apos;s take a quick tour of the key features across Explore,
            Build, and Heat Map.
          </p>
        </div>
      ),
      target: null,
    },
    {
      title: 'Explore Published Funnels',
      description:
        'This is the Explore page where you can discover funnels published by the community. Browse, search, and find funnels relevant to your analysis.',
      target: (() => getTourTarget('tour-explore-table')) as () => HTMLElement,
      placement: 'bottom' as const,
    },
    {
      title: 'Funnel Actions',
      description:
        'For each funnel you can View it, Clone it to create your own copy, Edit it (if you own it), or Delete it.',
      target: (() => getTourTarget('tour-explore-actions')) as () => HTMLElement,
      placement: 'left' as const,
    },
  ] as TourProps['steps'],

  build: [
    {
      title: 'Build Your Funnel',
      description: (
        <div>
          <p style={{ marginBottom: '12px' }}>
            This is the Build page where you create funnel analyses in 3 steps:
          </p>
          <ol style={{ textAlign: 'left', paddingLeft: '20px', marginBottom: '12px', lineHeight: '1.8' }}>
            <li><strong>Configure</strong> — pick your app type, source table, date range, and filters</li>
            <li><strong>Add Funnel Steps</strong> — define the events that make up your funnel journey</li>
            <li><strong>Fetch Data</strong> — run the query and view results with charts and visualizations</li>
          </ol>
          <p style={{ color: '#6b7280', fontSize: '13px' }}>
            Your past analyses are saved in the sidebar on the left so you can reload or publish them.
          </p>
        </div>
      ),
      target: null,
    },
  ] as TourProps['steps'],

  heatmap: [
    {
      title: 'Heat Map Analysis',
      description:
        'Welcome to the Heat Map! Visualize which events are most popular on any screen in the app.',
      target: null,
    },
    {
      title: 'Select a State',
      description:
        'Search and select an app state (screen) to analyze. You can also choose the app type (PAX, DAX, MEX) and set date filters.',
      target: (() => getTourTarget('tour-heatmap-state')) as () => HTMLElement,
      placement: 'bottom' as const,
    },
    {
      title: 'Heat Map Results',
      description:
        'After generating the heat map, you\'ll see event traffic data here — sorted by popularity with color-coded heat indicators showing which events get the most traffic.',
      target: (() => getTourTarget('tour-heatmap-results')) as () => HTMLElement,
      placement: 'left' as const,
    },
  ] as TourProps['steps'],
};

export type FunnelyticsTourPhase = 'explore' | 'build' | 'heatmap';

// Tour steps configuration for Dashboard (Home page)
export const dashboardTourSteps: TourProps['steps'] = [
  {
    title: 'Welcome to OmniAgent! 🎉',
    description: (
      <div style={{ textAlign: 'center' }}>
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: '12px',
            marginBottom: '16px',
            backgroundColor: 'white',
            padding: '12px 20px',
            borderRadius: '12px',
          }}
        >
          <img
            src="/images/omniagent-logo-3d.png"
            alt="OmniAgent"
            style={{ width: '64px', height: '64px' }}
          />
          <img
            src="/images/omniagent-logo-light.png"
            alt="OmniAgent"
            style={{ height: '40px', width: 'auto' }}
          />
        </div>
        <p style={{ marginBottom: '12px', fontSize: '15px' }}>
          Your unified platform for data analytics, insights, and AI-powered
          tools.
        </p>
        <p style={{ color: '#6b7280', fontSize: '14px' }}>
          Let's take a quick tour to get you started!
        </p>
      </div>
    ),
    target: null,
  },
  {
    title: 'Search Applications',
    description:
      'Quickly find any OmniAgent application by typing in the search bar. Filter by name to discover the tools you need.',
    target: (() => getTourTarget('tour-search-bar')) as () => HTMLElement,
    placement: 'bottom',
  },
  {
    title: 'Your Applications',
    description:
      'Browse all available applications here. Each card shows a brief description of what the tool does. Click any card to get started!',
    target: (() => getTourTarget('tour-app-grid')) as () => HTMLElement,
    placement: 'bottom',
  },
  {
    title: 'Insights Lab - Recommended',
    description: (
      <div>
        <p style={{ marginBottom: '12px' }}>
          <strong>Start here!</strong> Insights Lab is your AI-powered workspace
          for:
        </p>
        <ul
          style={{
            textAlign: 'left',
            paddingLeft: '20px',
            marginBottom: '12px',
          }}
        >
          <li>📊 Ad-hoc data analysis</li>
          <li>📈 Creating visualizations</li>
          <li>🔍 Discovering business metrics</li>
          <li>⚙️ Customizing your AI workspace</li>
        </ul>
        <p style={{ color: '#6b7280', fontSize: '13px' }}>
          Click the card to get started!
        </p>
      </div>
    ),
    target: (() => getTourTarget('tour-insights-card')) as () => HTMLElement,
    placement: 'right',
  },
];

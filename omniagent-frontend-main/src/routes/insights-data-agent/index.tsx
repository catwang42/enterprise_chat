import type { App } from '@src/components/Chat/Sidebar';

export const INSIGHTS_DATA_AGENT_CHAT_PATH = '/insights-data-agent';

// Default app for Insights powered by Data Agent
export const defaultApp: App = {
  name: 'Insights powered by Data Agent',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-gradient-to-br from-purple-100 to-blue-100 dark:from-purple-900/30 dark:to-blue-900/30 rounded-full border border-purple-200 dark:border-purple-700 mr-1 align-middle"
      style={{ color: '#7C3AED', width: 22, height: 22 }}
    >
      <img
        src="/images/data_agent_icon.png"
        alt="Data Agent"
        className="w-full h-full object-contain p-0.5"
      />
    </span>
  ),
  active: true,
  description:
    'Advanced insights generation powered by Data Agent for enhanced data analysis.',
  suggested: [
    'Show me advanced passenger trends for last quarter',
    'Create a comprehensive revenue dashboard for Singapore',
    'Deep analyze conversion rates by city with Data Agent',
    'Generate an advanced weekly business report',
  ],
};

// Welcome screen configuration
export const welcomeConfig = {
  agentName: 'Insights powered by Data Agent',
  agentDescription:
    'Advanced data querying, enhanced visualizations, comprehensive metrics analysis, intelligent forecasts, and deep file exploration powered by Data Agent.',
  iconComponent: (
    <img
      src="/images/data_agent_icon.png"
      alt="Data Agent"
      className="w-8 h-8 lg:w-10 lg:h-10"
    />
  ),
  layoutVariant: 'grid' as const,
  samplePrompts: [
    {
      icon: '📊',
      text: '"Show me advanced passenger trends for ..."',
      description:
        'Get enhanced insights on ride demand patterns with Data Agent',
    },
    {
      icon: '📈',
      text: '"Create a comprehensive revenue dashboard for ..."',
      description:
        'Build advanced interactive visualizations for key business metrics',
    },
    {
      icon: '🔍',
      text: '"Deep analyze conversion rates by ..."',
      description:
        'Advanced deep dive into performance across different markets',
    },
    {
      icon: '📋',
      text: '"Generate an advanced weekly business report for ..."',
      description: 'Automated reporting with enhanced metrics and insights',
    },
  ],
  quickActions: [
    {
      icon: '📊',
      label: 'Query Data',
      action: 'Help me query advanced data from ',
    },
    {
      icon: '📈',
      label: 'Create Chart',
      action: 'Create an advanced visualization showing ',
    },
    {
      icon: '🎯',
      label: 'Business Metrics',
      action: 'Show me comprehensive certified business metrics for ',
    },
    {
      icon: '📁',
      label: 'Upload File',
      action: 'I want to analyze an uploaded file with Data Agent',
      isFileUpload: true,
    },
  ],
};

// The ChatBox component renders the welcome screen and chat interface
// This component returns null as the ChatLayout handles the actual rendering
export default function InsightsDataAgentChatPage() {
  return null;
}

import type { App } from '@src/components/Chat/Sidebar';

export const INSIGHTS_CHAT_PATH = '/insights';

// Default app for Insights Lab
export const defaultApp: App = {
  name: 'Insights Lab',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-white dark:bg-gray-800 rounded-full shadow-md dark:shadow-gray-900/30 mr-1 align-middle"
      style={{ width: 22, height: 22 }}
    >
      <img
        src="/images/insights_icon.png"
        alt="Insights"
        className="w-full h-full object-contain p-0.5"
      />
    </span>
  ),
  active: true,
  description: 'Generate business insights and answers to your questions.',
  suggested: [
    'Show me passenger trends for last quarter',
    'Create a revenue dashboard for Singapore',
    'Analyze conversion rates by city',
    'Generate a weekly business report',
  ],
};

// Welcome screen configuration
export const welcomeConfig = {
  agentName: 'Insights Lab',
  agentDescription:
    "Query Enterprise's data, build interactive visualizations, discover certified business metrics, conduct root cause analysis, create forecasts, and analyse uploaded files",
  iconComponent: (
    <img
      src="/images/insights_icon.png"
      alt="Insights"
      className="w-8 h-8 lg:w-10 lg:h-10"
    />
  ),
  layoutVariant: 'grid' as const,
  samplePrompts: [
    {
      icon: '📊',
      text: 'Show me passenger trends for ...',
      description: 'Get insights on ride demand patterns over time',
    },
    {
      icon: '📈',
      text: 'Create a revenue dashboard for ...',
      description: 'Build interactive visualizations for key business metrics',
    },
  ],
  quickActions: [],
  customSection: {
    description:
      'Customize your workspace and configure your own models, MCPs, System Context and Prompts.',
    buttonLabel: 'Find out how',
  },
};

export default function InsightsChatPage() {
  return null;
}

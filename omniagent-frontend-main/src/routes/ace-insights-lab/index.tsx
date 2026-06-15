import type { App } from '@src/components/Chat/Sidebar';

export const ACE_INSIGHTS_LAB_CHAT_PATH = '/ace-insights-lab';

export const defaultApp: App = {
  name: 'ACE Insights Lab',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-white dark:bg-gray-800 rounded-full shadow-md dark:shadow-gray-900/30 mr-1 align-middle"
      style={{ width: 22, height: 22 }}
    >
      <img
        src="/images/ace_insights_lab_icon.png"
        alt="ACE Insights Lab"
        className="w-full h-full object-contain p-0.5"
      />
    </span>
  ),
  active: true,
  description:
    'Instantly access certified insights, perform ad hoc analysis or create visualizations from ACE data',
  suggested: [
    'How many merchants are on food deliveries?',
    'Create a dashboard for deals GMV',
  ],
};

export const welcomeConfig = {
  agentName: 'ACE Insights Lab',
  agentDescription:
    'Instantly access certified insights, perform ad hoc analysis or create visualizations from ACE data. Ask questions about merchants, deals, GMV, and more.',
  iconComponent: (
    <img
      src="/images/ace_insights_lab_icon.png"
      alt="ACE Insights Lab"
      className="w-8 h-8 lg:w-10 lg:h-10"
    />
  ),
  layoutVariant: 'grid' as const,
  samplePromptsTitle: 'Try these ACE data queries:',
  samplePrompts: [
    {
      icon: '🏪',
      text: 'How many merchants are on food deliveries?',
      description:
        'Query merchant counts and breakdowns across food delivery verticals',
    },
    {
      icon: '📊',
      text: 'Create a dashboard for deals GMV',
      description:
        'Generate visual dashboards for deals Gross Merchandise Value analysis',
    },
  ],
  quickActions: [
    {
      icon: '📈',
      label: 'Merchant Insights',
      action: 'Show me key merchant metrics for ',
    },
    {
      icon: '📊',
      label: 'GMV Dashboard',
      action: 'Create a dashboard showing GMV trends for ',
    },
  ],
};

export default function ACEInsightsLabChatPage() {
  return null;
}

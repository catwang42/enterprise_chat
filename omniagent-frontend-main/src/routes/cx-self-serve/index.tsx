import type { App } from '@src/components/Chat/Sidebar';

export const CX_SELF_SERVE_CHAT_PATH = '/cx-self-serve';

export const defaultApp: App = {
  name: 'CX Self Serve',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-blue-100 rounded-full border border-blue-200 mr-1 align-middle"
      style={{ color: '#1D4ED8', width: 22, height: 22 }}
    >
      <img
        src="/images/cx_self_serve_icon.png"
        alt="CX Self Serve"
        className="w-full h-full object-contain p-0.5"
      />
    </span>
  ),
  active: true,
  description:
    'Ad-hoc analytics tool that enables product managers and stakeholders to directly query and explore consumer experience data.',
  suggested: [
    'Tell me what was the APE for last month?',
    'Display the transaction trend for Mini App.',
    'How many newly acquired GU users last week?',
  ],
};

export const welcomeConfig = {
  agentName: 'CX Self Serve',
  agentDescription:
    'An ad-hoc analytics tool that enables product managers and stakeholders to directly query and explore consumer experience data. Transform complex datasets into clear, actionable insights — accelerating decision-making and reducing dependency on product analysts.',
  iconComponent: (
    <img
      src="/images/cx_self_serve_icon.png"
      alt="CX Self Serve"
      className="w-8 h-8 lg:w-10 lg:h-10"
    />
  ),
  layoutVariant: 'grid' as const,
  samplePromptsTitle: 'Try these CX analytics queries:',
  samplePrompts: [
    {
      icon: '📊',
      text: 'Tell me what was the APE for last month?',
      description:
        'Get the Average Products Engaged count for the previous calendar month.',
    },
    {
      icon: '📈',
      text: 'Display the transaction trend for Mini App.',
      description:
        'Visualize transaction volume and growth trends for the Mini App vertical.',
    },
    {
      icon: '👤',
      text: 'How many newly acquired GU users last week?',
      description: 'Track new Enterprise User acquisitions from the past 7 days.',
    },
  ],
  quickActions: [
    {
      icon: '💡',
      label: 'APE Overview',
      action: 'Give me the APE breakdown by vertical for last month.',
    },
    {
      icon: '🔍',
      label: 'Transaction Trends',
      action:
        'Show me the weekly transaction trend across all verticals for the past 4 weeks.',
    },
  ],
};

export default function CXSelfServeChatPage() {
  return null;
}

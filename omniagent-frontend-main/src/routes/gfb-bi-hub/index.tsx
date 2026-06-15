import type { App } from '@src/components/Chat/Sidebar';

export const GFB_BI_HUB_CHAT_PATH = '/gfb-bi-hub';

export const defaultApp: App = {
  name: 'GFB BI Hub',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-green-100 rounded-full border border-green-200 mr-1 align-middle"
      style={{ color: '#15803D', width: 22, height: 22 }}
    >
      <img
        src="/images/gfb_bi_hub_icon.png"
        alt="GFB BI Hub"
        className="w-full h-full object-contain p-0.5"
      />
    </span>
  ),
  active: true,
  description:
    'Your AI-powered analytics assistant for GFB performance insights. Analyze GMV trends, client segments, transaction metrics, and growth patterns.',
  suggested: [
    'Find the QTD GMV per country achieved for Midmarket and Longtail clients of GFB.',
    'Find the # Transacting Clients, # Transactions, Avg GMV/Txn, # Transacting Users for GFB last month in Singapore?',
    'How many new Midmarket and Longtail clients were onboarded to GFB in the last 1 year?',
    'What is the ratio of GMV contribution per vertical per country for Midmarket and Longtail clients in GFB?',
  ],
};

export const welcomeConfig = {
  agentName: 'GFB BI Hub',
  agentDescription:
    'Your AI-powered analytics assistant for GFB performance insights. Analyze GMV trends, client segments, transaction metrics, and growth patterns across Midmarket and Longtail businesses in real-time.',
  iconComponent: (
    <img
      src="/images/gfb_bi_hub_icon.png"
      alt="GFB BI Hub"
      className="w-8 h-8 lg:w-10 lg:h-10"
    />
  ),
  layoutVariant: 'grid' as const,
  samplePromptsTitle: 'Try these GFB analytics queries:',
  samplePrompts: [
    {
      icon: '📊',
      text: 'Find the QTD GMV per country achieved for Midmarket and Longtail clients of GFB.',
      description:
        'Get a real-time QTD GMV snapshot broken down by country and client segment.',
    },
    {
      icon: '🏢',
      text: 'Find the # Transacting Clients, # Transactions, Avg GMV/Txn, # Transacting Users for GFB last month in Singapore? Report all the metrics separately for each client segment.',
      description:
        'Full transactional health check for Singapore — covering all key volume and client metrics by segment.',
    },
    {
      icon: '🚀',
      text: 'How many new Midmarket and Longtail clients were onboarded to GFB in the last 1 year? Exclude clients who have created GFB account but never transacted.',
      description:
        'Measure net active client growth by filtering out dormant accounts.',
    },
    {
      icon: '🌍',
      text: 'What is the ratio of GMV contribution per vertical per country for Midmarket and Longtail clients in GFB?',
      description:
        'Understand revenue mix across verticals and geographies for each client segment.',
    },
  ],
  quickActions: [
    {
      icon: '📈',
      label: 'GMV Trends',
      action:
        'Show me the monthly GMV trend for GFB over the last 6 months broken down by country.',
    },
    {
      icon: '🏷️',
      label: 'Segment Breakdown',
      action:
        'Compare Midmarket vs Longtail performance metrics for GFB this quarter.',
    },
  ],
};

export default function GFBBIHubChatPage() {
  return null;
}

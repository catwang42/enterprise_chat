import type { App } from '@src/components/Chat/Sidebar';

export const FULFILMENT_ANALYTICS_CHAT_PATH = '/fulfilment-analytics';

export const defaultApp: App = {
  name: 'Fulfilment Analytics',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-cyan-100 rounded-full border border-cyan-200 mr-1 align-middle"
      style={{ color: '#0891B2', width: 22, height: 22, fontSize: 14 }}
    >
      <img
        src="/images/fulfilment_analytics_icon.png"
        alt="Fulfilment Analytics"
        className="w-full h-full object-contain p-0.5"
      />
    </span>
  ),
  active: true,
  description:
    'Fulfilment Analytics — AI-powered insights for fulfilment operations and logistics.',
  suggested: ['Show me fulfilment performance metrics'],
};

export const welcomeConfig = {
  agentName: 'Fulfilment Analytics',
  agentDescription:
    'End-to-end fulfilment insights on supply, batching, and delivery across Mobility, Food, and Mart.',
  iconComponent: (
    <img
      src="/images/fulfilment_analytics_icon.png"
      alt="Fulfilment Analytics"
      className="w-8 h-8 lg:w-10 lg:h-10"
    />
  ),
  samplePrompts: [
    {
      icon: '📊',
      text: 'Show me yesterday\'s fulfilment rate and cancellation rate for EnterpriseMart by country and city, and highlight the bottom 5 cities',
      description: '',
    },
    {
      icon: '📊',
      text: 'Generate a weekly fulfilment performance digest for Food & Mart: key metrics, anomalies, and suggested follow-up deep dives.',
      description: '',
    },
    {
      icon: '📊',
      text: 'Give me a T-1 summary of FF fulfilment OKRs for e-commerce: what moved the most, and what are the top 3 drivers?',
      description: '',
    },
    {
      icon: '📊',
      text: 'For Jakarta ride-hailing, investigate the drop in pFR over the last 7 days and summarise the main drivers.',
      description: '',
    },
  ],
  quickActions: []
};

export default function FulfilmentAnalyticsChatPage() {
  return null;
}

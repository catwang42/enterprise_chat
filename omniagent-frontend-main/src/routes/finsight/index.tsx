import type { App } from '@src/components/Chat/Sidebar';

export const FINSIGHT_CHAT_PATH = '/finsight';

// Default app for Finsight
export const defaultApp: App = {
  name: 'Finsight',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-white dark:bg-gray-800 rounded-full shadow-md dark:shadow-gray-900/30 mr-1 align-middle"
      style={{ width: 22, height: 22 }}
    >
      <img
        src="/images/finsight_icon.png"
        alt="Finsight"
        className="w-full h-full object-contain p-0.5"
      />
    </span>
  ),
  active: true,
  description: 'Your finance data specialist providing instant clarity on reporting, analysis, and operational performance',
  suggested: [
    'Show me the Oracle revenue General Ledger with the highest monthly flux and analyse the cause',
    'What is the current Accounts Receivable aging status for our top customers?',
    'Search the Cortex knowledge base for the Group ID and its description to assist with posting analysis',
    'Retrieve the latest Foreign Exchange conversion rates for USD to SGD',
  ],
};

// Welcome screen configuration for Finsight
export const welcomeConfig = {
  agentName: 'Finsight',
  agentDescription: 'Finsight serves as your intelligent interface for financial data. From tracking General Ledger entries and Accounts Receivable to retrieving FX rates and Cortex-based knowledge, I provide the targeted insights needed for rapid data analysis and strategic decision-making.',
  iconComponent: (
    <img
      src="/images/finsight_icon.png"
      alt="Finsight"
      className="w-8 h-8 lg:w-10 lg:h-10"
    />
  ),
  layoutVariant: 'grid' as const,
  samplePrompts: [
    {
      icon: '📊',
      text: 'Show me the Oracle revenue General Ledger with the highest monthly flux and analyse the cause',
      description: 'Identify significant account fluctuations and receive an automated preliminary variance analysis.',
    },
    {
      icon: '💰',
      text: 'What is the current Accounts Receivable aging status for our top customers?',
      description: 'Analyse outstanding balances to identify potential collection risks across specific aging buckets.',
    },
    {
      icon: '📚',
      text: 'Search the Cortex knowledge base for the Group ID and its description to assist with posting analysis',
      description: 'Access specific mapping details and attribute definitions to better understand Cortex posting logic.',
    },
    {
      icon: '💱',
      text: 'Retrieve the latest Foreign Exchange conversion rates for USD to SGD',
      description: 'Get real-time currency trends or ask any other specialised questions about your financial data.',
    },
  ],
  quickActions: [],
};

// Chat route component – ChatLayout handles rendering based on route config
export default function FinsightChatPage() {
  return null;
}

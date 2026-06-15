import { ChartBarIcon } from '@heroicons/react/24/outline';
import { App } from '@src/components/Chat/Sidebar';

export const COUNTRY_INSIGHTS_CHAT_PATH = '/country-insights';

// Default app for Enigma (formerly Country Insights)
export const defaultApp: App = {
  name: 'Enigma',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-white dark:bg-gray-800 rounded-full shadow-md dark:shadow-gray-900/30 mr-1 align-middle"
      style={{ width: 22, height: 22 }}
    >
      <img
        src="/images/enigma_icon.png"
        alt="Enigma"
        className="w-full h-full object-contain p-0.5"
      />
    </span>
  ),
  active: true,
  description: 'Strategic insights and analysis at country level.',
  suggested: [
    'Compare ride-hailing performance across Indonesia cities.',
    'Market penetration analysis for different countries.',
    'Seasonal trends in food delivery by country.',
    'Cross-country benchmark analysis for key metrics.',
  ],
};

// Welcome screen configuration for Enigma
export const welcomeConfig = {
  agentName: 'Enigma',
  agentDescription:
    'Market specialist providing insights on ride-hailing, food delivery, and fintech trends.',
  iconComponent: (
    <img
      src="/images/enigma_icon.png"
      alt="Enigma"
      className="w-8 h-8 lg:w-10 lg:h-10"
    />
  ),
  layoutVariant: 'grid' as const,
  samplePrompts: [
    {
      icon: '🚗',
      text: 'Get me the 2W completed rides in Jakarta for last 1 week',
      description: 'Recent ride-hailing performance data for Jakarta market',
    },
    {
      icon: '🍽️',
      text: 'Show me top 10 chain based on food completed orders in August 2025 for Johor Bahru',
      description: 'Top performing food chains by orders',
    },
    {
      icon: '🛒',
      text: 'Give me month on month growth of EnterpriseMart completed orders by item category in Dec \'25 for Malaysia',
      description: 'Month-over-month growth by category',
    },
    {
      icon: '🏨',
      text: 'What are top 10 hotel dropoff POI of PremiumRide Executive rides in Q4 2025 for Bali',
      description: 'Popular hotel destinations for Executive rides',
    },
  ],
  quickActions: [
    {
      icon: '🇮🇩',
      label: 'Jakarta Analysis',
      action: 'Analyze Jakarta market data for ',
    },
    {
      icon: '🏙️',
      label: 'City Comparison',
      action: 'Compare performance between Indonesian cities for ',
    },
    {
      icon: '📈',
      label: 'Indonesia Trends',
      action: 'Show me Indonesia trends for ',
    },
    {
      icon: '📊',
      label: 'Market Insights',
      action: 'Get Indonesia market insights for ',
    },
  ],
};

export default function CountryInsightsChatPage() {
  return null;
}

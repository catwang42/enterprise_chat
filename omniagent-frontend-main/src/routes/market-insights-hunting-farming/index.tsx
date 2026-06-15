import type { App } from '@src/components/Chat/Sidebar';

export const MARKET_INSIGHTS_HUNTING_FARMING_CHAT_PATH =
  '/market-insights-hunting-farming';

export const defaultApp: App = {
  name: 'Market Insights - Hunting & Farming',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-green-100 rounded-full border border-green-200 mr-1 align-middle"
      style={{ color: '#059669', width: 22, height: 22, fontSize: 14 }}
    >
      <img
        src="/images/market_insights_hunting.webp"
        alt="Market Insights - Hunting & Farming"
        className="w-full h-full object-contain p-0.5"
      />
    </span>
  ),
  active: true,
  description:
    'Market Insights for Hunting & Farming — AI-powered merchant acquisition and growth analytics.',
  suggested: ['Show me key market insights for hunting and farming strategies'],
};

export const welcomeConfig = {
  agentName: 'Market Insights - Hunting & Farming',
  agentDescription:
    'Analytics for merchant acquisition (Hunting) and existing merchant growth (Farming). Surfaces competitor lead scores for new merchant targets and importance bands for existing Enterprise merchants, across cities, segments, and geographies.',
  iconComponent: (
    <img
      src="/images/market_insights_hunting.webp"
      alt="Market Insights - Hunting & Farming"
      className="w-8 h-8 lg:w-10 lg:h-10"
    />
  ),
  samplePrompts: [
    {
      icon: '📊',
      text: 'Show me the top 20 hunting hot leads in Jakarta from Shopee Food, ranked by lead score',
      description: '',
    },
    {
      icon: '📊',
      text: 'Which cities in Indonesia have the most acquisition opportunities?',
      description: '',
    },
    {
      icon: '📊',
      text: 'Which geohash6/areas in Bangkok have a high density of hot competitor leads with low/zero Enterprise merchant presence?',
      description: '',
    },
    {
      icon: '📊',
      text: 'Give me the top 50 highest-priority existing merchants to farm in Malaysia, broken down by segment (Enterprise, Mid-Market, Long-Tail)',
      description: '',
    },
    {
      icon: '📊',
      text: 'For Farming, can you show me the top merchants in this geohash: qqggp4',
      description: '',
    },
  ],
  quickActions: [],
};

export default function MarketInsightsHuntingFarmingChatPage() {
  return null;
}

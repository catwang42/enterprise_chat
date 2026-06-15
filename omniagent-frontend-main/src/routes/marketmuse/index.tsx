import type { App } from '@src/components/Chat/Sidebar';

export const MARKETMUSE_CHAT_PATH = '/marketmuse';

// Default app for MarketMuse
export const defaultApp: App = {
  name: 'MarketMuse',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-white dark:bg-gray-800 rounded-full shadow-md dark:shadow-gray-900/30 mr-1 align-middle"
      style={{ width: 22, height: 22 }}
    >
      <img
        src="/images/marketmuse_icon.png"
        alt="MarketMuse"
        className="w-full h-full object-contain p-0.5"
      />
    </span>
  ),
  active: true,
  description:
    'Generate cross-functional marketing strategies powered by Enterprise\'s data ecosystem across Lending, Insurance, Payments, Mobility, and Food.',
  suggested: [
    'Product: PAX Cash Loans (term loan for pre-whitelisted, KYC-verified users)\n\nProblem: Target existing customers who frequently use mobility, food, or insurance services\n\nCVP: Accessible term loans with flexible monthly repayments, fully managed in-app',
    'Product: Promote Dine-Out to premium delivery users who browse restaurants\n\nProblem: Convert high-value delivery customers to dine-in through behavioral signals\n\nCVP: Exclusive restaurant deals with vouchers and instant pay-via-app discounts',
  ],
};

// Welcome screen configuration
export const welcomeConfig = {
  agentName: 'MarketMuse',
  agentDescription:
    'MarketMuse is an AI-powered marketing intelligence agent that helps you discover and design data-driven, cross-functional marketing campaigns. By analyzing Enterprise\'s multi-domain data ecosystem, it identifies non-obvious customer signals across Transport Functions (TFs) and generates actionable marketing ideas with specific data requirements. The bot guides you through a 6-stage workflow: from initial ideation using product context, to data discovery via Hubble catalog search, to enhanced strategies with certified table references, and finally generates structured data requirement statements ready for impact sizing.',
  iconComponent: (
    <img
      src="/images/marketmuse_icon.png"
      alt="MarketMuse"
      className="w-8 h-8 lg:w-10 lg:h-10"
    />
  ),
  layoutVariant: 'grid' as const,
  samplePrompts: [
    {
      icon: '💰',
      text: 'Product: PAX Cash Loans (term loan for pre-whitelisted, KYC-verified users)\n\nProblem: Target existing customers who frequently use mobility, food, or insurance services\n\nCVP: Accessible term loans with flexible monthly repayments, fully managed in-app',
      description: '',
    },
    {
      icon: '🍽️',
      text: 'Product: Promote Dine-Out to premium delivery users who browse restaurants\n\nProblem: Convert high-value delivery customers to dine-in through behavioral signals\n\nCVP: Exclusive restaurant deals with vouchers and instant pay-via-app discounts',
      description: '',
    },
  ],
  quickActions: [],
};

export default function MarketMuseChatPage() {
  return null;
}

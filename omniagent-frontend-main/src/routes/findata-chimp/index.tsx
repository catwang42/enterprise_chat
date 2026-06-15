import type { App } from '@src/components/Chat/Sidebar';

export const FINDATA_CHIMP_CHAT_PATH = '/findata-chimp';

// Default app for FinData Chimp
export const defaultApp: App = {
  name: 'FinData Chimp',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-white dark:bg-gray-800 rounded-full shadow-md dark:shadow-gray-900/30 mr-1 align-middle"
      style={{ width: 22, height: 22 }}
    >
      <img
        src="/images/findata_chimp_icon.png"
        alt="FinData Chimp"
        className="w-full h-full object-contain p-0.5"
      />
    </span>
  ),
  active: true,
  description: 'Financial data analysis and insights powered by FinData Chimp.',
  suggested: [
    'For booking A-888ABCDEFG in July 2025, recon GMV and basket size between EDW and FDW, and check if there are earning adjustments.',
    'Can you give information about this food order 0123-ABCD in january 2026 in both edw and fdw. how many booking code do you see. what are the gmv',
    'Can you analyze daily tsp revenue, number of booking and gmv for these speicifc parameters in FDW only: (sub_vertical_id = 14830, city_id = 114) for the period December 20, 2025 to January 6, 2026.',
    'Can you give me bakset size and financial metrics for food order 0123-ABCD in January 2026. should be 8th, 9th or 10th. compare EDW and FDW',
  ],
};

// Welcome screen configuration for FinData Chimp
export const welcomeConfig = {
  agentName: 'FinData Chimp',
  agentDescription:
    'Financial data analysis and insights powered by FinData Chimp.',
  iconComponent: (
    <img
      src="/images/findata_chimp_icon.png"
      alt="FinData Chimp"
      className="w-8 h-8 lg:w-10 lg:h-10"
    />
  ),
  samplePrompts: [
    {
      icon: '🔄',
      text: 'For booking A-888ABCDEFG in July 2025, recon GMV and basket size between EDW and FDW, and check if there are earning adjustments.',
      description: 'Reconcile booking data across EDW and FDW',
    },
    {
      icon: '📦',
      text: 'Can you give information about this food order 0123-ABCD in january 2026 in both edw and fdw. how many booking code do you see. what are the gmv',
      description: 'Cross-check order details in both systems',
    },
    {
      icon: '📊',
      text: 'Can you analyze daily tsp revenue, number of booking and gmv for these speicifc parameters in FDW only: (sub_vertical_id = 14830, city_id = 114) for the period December 20, 2025 to January 6, 2026.',
      description: 'Analyze revenue metrics for specific parameters',
    },
    {
      icon: '💰',
      text: 'Can you give me bakset size and financial metrics for food order 0123-ABCD in January 2026. should be 8th, 9th or 10th. compare EDW and FDW',
      description: 'Compare order metrics between EDW and FDW',
    },
  ],
  quickActions: [
    {
      icon: '🔄',
      label: 'Reconcile Booking',
      action: 'For booking ',
    },
    {
      icon: '📦',
      label: 'Check Order Info',
      action: 'Give information about food order ',
    },
    {
      icon: '📊',
      label: 'Analyze Metrics',
      action: 'Analyze daily tsp revenue for ',
    },
    {
      icon: '💰',
      label: 'Compare EDW/FDW',
      action: 'Compare EDW and FDW for order ',
    },
  ],
};

// Chat route component – ChatLayout handles rendering based on route config
export default function FinDataChimpChatPage() {
  return null;
}

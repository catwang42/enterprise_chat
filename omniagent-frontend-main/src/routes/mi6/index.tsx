import type { App } from '@src/components/Chat/Sidebar';

export const MI6_CHAT_PATH = '/mi6';

// Default app for MI6
export const defaultApp: App = {
  name: 'MI6',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-white dark:bg-gray-800 rounded-full shadow-md dark:shadow-gray-900/30 mr-1 align-middle"
      style={{ width: 22, height: 22 }}
    >
      <img
        src="/images/mi6_icon.png"
        alt="MI6"
        className="w-full h-full object-contain p-0.5"
      />
    </span>
  ),
  active: true,
  description:
    'Private Information Exchange Center of the Market Insights Team. No Double-Agenting.',
  suggested: [
    'What is Mex Parity?',
    'How is CPI defined?',
    'What dimensions can CPR(T) be broken down into and how may I query this?',
    'What is the CP of HD Food in VN?',
  ],
};

// Welcome screen configuration for MI6
export const welcomeConfig = {
  agentName: 'MI6',
  agentDescription:
    'Private Information Exchange Center of the Market Insights Team. No Double-Agenting.',
  iconComponent: (
    <img
      src="/images/mi6_icon.png"
      alt="MI6"
      className="w-8 h-8 lg:w-10 lg:h-10"
    />
  ),
  samplePrompts: [
    {
      icon: '🎯',
      text: 'What is Mex Parity?',
      description: 'Understand what metrics are',
    },
    {
      icon: '🧮',
      text: 'How is CPI defined?',
      description: 'Understand calculation logics + caveats',
    },
    {
      icon: '🔍',
      text: 'What dimensions can CPR(T) be broken down into and how may I query this?',
      description: 'Understand granularities - data at your fingertips',
    },
    {
      icon: '📊',
      text: 'What is the CP of HD Food in VN?',
      description: 'Be intimate with ground truth',
    },
  ],
  quickActions: [
    {
      icon: '🎯',
      label: 'Define Metric',
      action: 'What is ',
    },
    {
      icon: '🧮',
      label: 'Explain Calculation',
      action: 'How is ',
    },
    {
      icon: '🔍',
      label: 'Query Dimensions',
      action: 'What dimensions can ',
    },
    {
      icon: '📊',
      label: 'Get Metric Value',
      action: 'What is the value of ',
    },
  ],
};

// Chat route component – ChatLayout handles rendering based on route config
export default function MI6ChatPage() {
  return null;
}

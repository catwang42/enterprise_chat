import type { App } from '@src/components/Chat/Sidebar';

export const JARVIS_THAILAND_CHAT_PATH = '/jarvis-thailand';

// Default app for Jarvis Thailand
export const defaultApp: App = {
  name: 'Jarvis Thailand Demo',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-blue-100 rounded-full border border-blue-200 mr-1 align-middle"
      style={{ color: '#2563EB', width: 22, height: 22 }}
    >
      <img
        src="/images/jarvis_icon.png"
        alt="Jarvis"
        className="w-full h-full object-contain p-0.5"
      />,
    </span>
  ),
  active: true,
  description: 'Jarvis is an LLM powered analytics agent designed for Sales Managers in Thailand. It aims to provide automated insights and recommendations based on Enterprise\'s merchant data. DEMO ONLY - Limited data available for past 6 months from Jul 2025 to Jan 2026 for Jian Cha Tea, Molly Tea and Naisnow(Naixue).',
  suggested: [
    'How is the performance of my merchants in the last 30 days?',
    'Are there any notable trends in my merchant\'s top line metrics last week?',
  ],
};

// Welcome screen configuration for Jarvis Thailand
export const welcomeConfig = {
  agentName: 'Jarvis Thailand Demo',
  agentDescription: 'Jarvis is an LLM powered analytics agent designed for Sales Managers in Thailand. It aims to provide automated insights and recommendations based on Enterprise\'s merchant data. DEMO ONLY - Limited data available for past 6 months from Jul 2025 to Jan 2026 for Jian Cha Tea, Molly Tea and Naisnow(Naixue).',
  iconComponent: (
    <img
      src="/images/jarvis_icon.png"
      alt="Jarvis"
      className="w-8 h-8 lg:w-10 lg:h-10"
    />
  ),
  samplePrompts: [
    {
      icon: '💡',
      text: 'How is the performance of my merchants in the last 30 days compared to their competitors?',
      description: 'Get insights on the performance of my merchants in the last 30 days compared to their competitors',
    },
    {
      icon: '📈',
      text: 'Are there any notable trends in my merchant\'s top line metrics last week?',
      description: 'Identify any trends in your merchant\'s top line metrics last week',
    },
  ],
  quickActions: [
    // {
    //   icon: '➡️',
    //   label: 'Quick action 1',
    //   action: 'Help me with ',
    // },
  ],
};

// Chat route component – ChatLayout handles rendering based on route config
export default function JarvisThailandChatPage() {
  return null;
}

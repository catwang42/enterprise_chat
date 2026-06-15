import type { App } from '@src/components/Chat/Sidebar';

export const JARVIS_CHAT_PATH = '/jarvis';

// Default app for Jarvis
export const defaultApp: App = {
  name: 'Jarvis Pro',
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
  description: 'Jarvis is an LLM powered analytics agent designed for Sales Managers. It aims to provide automated insights and recommendations based on Enterprise\'s merchant data (Data available from 1st Jan 2024).',
  suggested: [
    'Analyze my portfolio and suggest which accounts i should focus on this week and why?',
    'Show me the 2-year performance trend for McDonald\'s Thailand, including YoY growth against competitors. I\'m meeting them today, what should i pitch?',
  ],
};

// Welcome screen configuration for Jarvis
export const welcomeConfig = {
  agentName: 'Jarvis Pro',
  agentDescription: 'Jarvis is an LLM powered analytics agent designed for Sales Managers. It aims to provide automated insights and recommendations based on Enterprise\'s merchant data (Data available from 1st Jan 2024).',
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
      text: 'Analyze my portfolio and suggest which accounts i should focus on this week and why?',
      description: 'Jarvis can perform complex portfolio analysis and help you in your work.',
    },
    {
      icon: '📈',
      text: 'Show me the 2-year performance trend for McDonald\'s Thailand, including YoY growth against competitors. I\'m meeting them today, what should i pitch?',
      description: 'Perform analysis on historical trends and help you prepare for a meeting',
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
export default function JarvisChatPage() {
  return null;
}

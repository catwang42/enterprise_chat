import type { App } from '@src/components/Chat/Sidebar';

export const FULFILMENT_AGENT_CHAT_PATH = '/fulfilment-agent';

export const defaultApp: App = {
  name: 'Fulfilment Agent',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-teal-100 rounded-full border border-teal-200 mr-1 align-middle"
      style={{ color: '#0D9488', width: 22, height: 22, fontSize: 14 }}
    >
      🚚
    </span>
  ),
  active: true,
  description:
    'Fulfilment Agent — AI-powered assistant for fulfilment operations.',
  suggested: ['Help me get started with the Fulfilment Agent'],
};

export const welcomeConfig = {
  agentName: 'Fulfilment Agent',
  agentDescription:
    'Fulfilment Agent — AI-powered assistant for fulfilment operations and logistics management.',
  iconComponent: <span className="text-2xl lg:text-3xl">🚚</span>,
  samplePrompts: [
    {
      icon: '📋',
      text: 'Help me get started with the Fulfilment Agent',
      description: 'Learn what the Fulfilment Agent can do and how to use it',
    },
  ],
  quickActions: [],
};

export default function FulfilmentAgentChatPage() {
  return null;
}

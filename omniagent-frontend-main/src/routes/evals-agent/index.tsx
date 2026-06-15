import type { App } from '@src/components/Chat/Sidebar';

export const EVALS_AGENT_CHAT_PATH = '/evals-agent';

export const defaultApp: App = {
  name: 'Evals Agent',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-indigo-100 rounded-full border border-indigo-200 mr-1 align-middle"
      style={{ color: '#4F46E5', width: 22, height: 22, fontSize: 14 }}
    >
      <img
        src="/images/evals_agent_icon.png"
        alt="Evals Agent"
        className="w-full h-full object-contain p-0.5"
      />
    </span>
  ),
  active: true,
  description: 'Evals Agent — AI-powered evaluation and testing assistant.',
  suggested: ['Help me get started with the Evals Agent'],
};

export const welcomeConfig = {
  agentName: 'Evals Agent',
  agentDescription:
    'Evals Agent — AI-powered evaluation and testing assistant for running and analysing agent evaluations.',
  iconComponent: (
    <img
      src="/images/evals_agent_icon.png"
      alt="Evals Agent"
      className="w-8 h-8 lg:w-10 lg:h-10"
    />
  ),
  samplePrompts: [
    {
      icon: '📋',
      text: 'Help me get started with the Evals Agent',
      description: 'Learn what the Evals Agent can do and how to use it',
    },
  ],
  quickActions: []
};

export default function EvalsAgentChatPage() {
  return null;
}

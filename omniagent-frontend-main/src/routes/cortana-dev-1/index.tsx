import type { App } from '@src/components/Chat/Sidebar';

export const CORTANA_DEV_1_CHAT_PATH = '/cortana-dev-1';

export const defaultApp: App = {
  name: 'Cortana Dev 1',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-blue-100 rounded-full border border-blue-200 mr-1 align-middle"
      style={{ color: '#2563EB', width: 22, height: 22 }}
    >
      <img
        src="/images/cortana_icon.png"
        alt="Cortana Dev 1"
        className="w-full h-full object-contain p-0.5"
      />
    </span>
  ),
  active: true,
  description:
    'Cortana Dev 1 — development environment for recruitment insights copilot.',
  suggested: [
    'Show me a summary of my open positions and highlight any that are aging?',
    "What's the average time to fill G4/G5 tech roles in VN?",
  ],
};

export const welcomeConfig = {
  agentName: 'Cortana Dev 1',
  agentDescription:
    'Cortana Dev 1 — development environment for the recruitment insights copilot that turns plain-English data queries into instant insights.',
  iconComponent: (
    <img
      src="/images/cortana_icon.png"
      alt="Cortana Dev 1"
      className="w-8 h-8 lg:w-10 lg:h-10"
    />
  ),
  samplePrompts: [
    {
      icon: '💡',
      text: 'Show me a summary of my open positions and highlight any that are aging?',
      description:
        'Get insights on the status of your open positions and highlight any that are aging',
    },
    {
      icon: '📈',
      text: "What's the average time to fill G4/G5 tech roles in VN?",
      description:
        'Get insights on the average time to fill G4/G5 tech roles in VN',
    },
  ],
  quickActions: [
    {
      icon: '➡️',
      label: 'Check Data Access',
      action:
        'What data schemas and tables am I able to access, and give me a summary of the data that these tables contain.',
    },
  ],
};

export default function CortanaDev1ChatPage() {
  return null;
}

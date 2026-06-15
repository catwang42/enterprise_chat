import type { App } from '@src/components/Chat/Sidebar';

export const CONTRACTLAB_CHAT_PATH = '/contractlab';

export const defaultApp: App = {
  name: 'ContractLab',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-amber-100 rounded-full border border-amber-200 mr-1 align-middle"
      style={{ color: '#B45309', width: 22, height: 22 }}
    >
      <img
        src="/images/contractlab_icon.png"
        alt="ContractLab"
        className="w-full h-full object-contain p-0.5"
      />
    </span>
  ),
  active: true,
  description:
    'AI-powered intelligence engine that transforms dense procurement documents into actionable data.',
  suggested: [
    'Search all contracts for any renewal notice deadlines in the next 180 days and list their notice periods.',
    'Calculate the total annual contract value across all vendors and show me the top 5 most expensive.',
    'Search for "Early Termination" penalties and show the cost to exit each contract.',
  ],
};

export const welcomeConfig = {
  agentName: 'ContractLab',
  agentDescription:
    'AI-powered intelligence engine that transforms dense procurement documents into actionable data. Surface renewal deadlines, calculate contract values, and extract termination clauses — all through natural language.',
  iconComponent: (
    <img
      src="/images/contractlab_icon.png"
      alt="ContractLab"
      className="w-8 h-8 lg:w-10 lg:h-10"
    />
  ),
  layoutVariant: 'grid' as const,
  samplePromptsTitle: 'Try these contract intelligence queries:',
  samplePrompts: [
    {
      icon: '📅',
      text: 'Search all contracts for any renewal notice deadlines in the next 180 days and list their notice periods.',
      description:
        'Find which contracts are about to auto-renew so you can negotiate before the window closes.',
    },
    {
      icon: '💰',
      text: 'Calculate the total annual contract value across all vendors and show me the top 5 most expensive.',
      description:
        'Instant snapshot of where the most money is going and which contracts have the biggest impact on the bottom line.',
    },
    {
      icon: '🚪',
      text: 'Search for "Early Termination" penalties and show the cost to exit each contract.',
      description:
        "Know the break-up fee before sending a cancellation notice — critical for agile planning when a project gets cancelled or a tool isn't working.",
    },
  ],
  quickActions: [
    {
      icon: '➡️',
      label: 'Summarize All Contracts',
      action:
        'Give me a high-level summary of all active contracts: vendor name, contract value, start date, end date, and auto-renewal status.',
    },
    {
      icon: '⚠️',
      label: 'Urgent Renewals',
      action:
        'Show me all contracts with renewal notice deadlines in the next 90 days, sorted by notice deadline date.',
    },
  ],
};

export default function ContractLabChatPage() {
  return null;
}

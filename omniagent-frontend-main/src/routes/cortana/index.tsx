import type { App } from '@src/components/Chat/Sidebar';

export const CORTANA_CHAT_PATH = '/cortana';

// Default app for Cortana
export const defaultApp: App = {
  name: 'Cortana',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-blue-100 rounded-full border border-blue-200 mr-1 align-middle"
      style={{ color: '#2563EB', width: 22, height: 22 }}
    >
      <img
        src="/images/cortana_icon.png"
        alt="Cortana"
        className="w-full h-full object-contain p-0.5"
      />
    </span>
  ),
  active: true,
  description: (
    <>
      Recruitment intelligence at the speed of conversation. User guide at{' '}
      <a
        href="https://go/cortana"
        target="_blank"
        rel="noopener noreferrer"
        className="text-blue-600 dark:text-blue-400 hover:underline"
      >
        go/cortana
      </a>
    </>
  ),
  suggested: [
    "Show me a summary of my open positions and highlight any that are aging?",
    "What's the average time to fill G4/G5 tech roles in VN?",
  ],
};

// Welcome screen configuration for Cortana
export const welcomeConfig = {
  agentName: 'Cortana',
  agentDescription:
    'CORTANA AI is your recruitment insights copilot that turns plain-English data queries into instant insights. By querying our People Data Warehouse with built-in business logic, it provides accurate answers to quantitative questions like hiring velocity, funnel conversion, and position aging.',
  iconComponent: (
    <img
      src="/images/cortana_icon.png"
      alt="Cortana"
      className="w-8 h-8 lg:w-10 lg:h-10"
    />
  ),
  samplePrompts: [
    {
      icon: '💡',
      text: '(TA) How many open roles am I currently hiring for? Highlight any roles that are aging?',
      description: '',
    },
    {
      icon: '📈',
      text: '(TA) What is the median time to offer accept for Data Science (job family) roles in China opened in 2025?',
      description: '',
    },
    {
      icon: '📊',
      text: '(Hiring Managers) How are my open roles progressing, and what\'s their current status?',
      description: '',
    },
    {
      icon: '📊',
      text: '(Hiring Managers) For my open roles, how many candidates are at each stage and interview round, and how\'s the conversion rate?',
      description: '',
    },
    {
      icon: '📊',
      text: '(PopsBP & CP) How many G4/G5 open roles do we have in Malaysia right now, for sup org 4 \'Product\'?',
      description: '',
    },
    {
      icon: '📊',
      text: '(PopsBP & CP) Why are candidates failing the interview stages for sup org 4 \'AV Engineering\' in 2026? Where is the blocker?',
      description: '',
    },
  ],
  quickActions: [
    {
      icon: '➡️',
      label: 'Check Data Access',
      action: 'What data schemas and tables am I able to access, and give me a summary of the data that these tables contain.',
    },
  ],
};

// Chat route component – ChatLayout handles rendering based on route config
export default function CortanaChatPage() {
  return null;
}

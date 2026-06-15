import type { App } from '@src/components/Chat/Sidebar';

export const CORTANA_TEST_CHAT_PATH = '/cortana-test';

// Default app for Cortana Test
export const defaultApp: App = {
  name: 'Cortana Test',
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
  description: 'CORTANA AI is your recruitment insights copilot that turns plain-English data queries into instant insights. By querying our People Data Warehouse with built-in business logic, it provides accurate answers to quantitative questions like hiring velocity, funnel conversion, and position aging.',
  suggested: [
    "Show me a summary of my open positions and highlight any that are aging?",
    "What’s the average time to fill G4/G5 tech roles in VN?",
  ],
};

// Welcome screen configuration for Cortana Test
export const welcomeConfig = {
  agentName: 'Cortana Test',
  agentDescription: 'CORTANA AI is your recruitment insights copilot that turns plain-English data queries into instant insights. By querying our People Data Warehouse with built-in business logic, it provides accurate answers to quantitative questions like hiring velocity, funnel conversion, and position aging.',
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
      text: "Show me a summary of my open positions and highlight any that are aging?",
      description: 'Get insights on the status of your open positions and highlight any that are aging',
    },
    {
      icon: '📈',
      text:"What’s the average time to fill G4/G5 tech roles in VN?",
      description: 'Get insights on the average time to fill G4/G5 tech roles in VN',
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

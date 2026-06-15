import type { App } from '@src/components/Chat/Sidebar';

export const EXPEDITE_CHAT_PATH = '/expedite';

export const defaultApp: App = {
  name: 'Expedite',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-purple-100 rounded-full border border-purple-200 mr-1 align-middle"
      style={{ color: '#7C3AED', width: 22, height: 22 }}
    >
      <img
        src="/images/expedite_icon.png"
        alt="Expedite"
        className="w-full h-full object-contain p-0.5"
      />
    </span>
  ),
  active: true,
  description:
    'One stop experiment analysis tool for timeslice, with AI-powered deep dive capabilities.',
  suggested: [
    'Get experiment metadata using {experiment_name} from grab_x.experiments',
  ],
};

export const welcomeConfig = {
  agentName: 'Expedite',
  agentDescription:
    'One stop experiment analysis tool for timeslice, with AI-powered deep dive capabilities. Query experiment metadata, interpret statistical results, and surface actionable insights — all through natural language.',
  iconComponent: (
    <img
      src="/images/expedite_icon.png"
      alt="Expedite"
      className="w-8 h-8 lg:w-10 lg:h-10"
    />
  ),
  layoutVariant: 'grid' as const,
  samplePromptsTitle: 'Try these experiment analysis queries:',
  samplePrompts: [
    {
      icon: '🔬',
      text: 'Get experiment metadata using {experiment_name} from grab_x.experiments',
      description:
        'Retrieve full experiment configuration, variants, and targeting criteria by name.',
    },
  ],
  quickActions: [
    {
      icon: '📋',
      label: 'Experiment Overview',
      action:
        'List all active experiments currently running in grab_x.experiments.',
    },
    {
      icon: '📊',
      label: 'Significant Results',
      action:
        'Show me experiments with statistically significant results (p < 0.05) from the past 30 days.',
    },
  ],
};

export default function ExpediteChatPage() {
  return null;
}

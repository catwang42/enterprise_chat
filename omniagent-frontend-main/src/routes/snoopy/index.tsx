import type { App } from '@src/components/Chat/Sidebar';

export const SNOOPY_CHAT_PATH = '/snoopy';

export const defaultApp: App = {
  name: 'Snoop-y',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-amber-100 rounded-full border border-amber-200 mr-1 align-middle"
      style={{ color: '#D97706', width: 22, height: 22, fontSize: 14 }}
    >
      <img
        src="/images/snoopy_icon.jpeg"
        alt="Snoop-y"
        className="w-full h-full object-contain p-0.5"
      />
    </span>
  ),
  active: true,
  description: 'Snoop-y — your AI-powered analytics assistant.',
  suggested: ['Help me get started with Snoop-y'],
};

export const welcomeConfig = {
  agentName: 'Snoop-y',
  agentDescription: 'A Project Intelligence & Strategy Agent',
  iconComponent: (
    <img
      src="/images/snoopy_icon.jpeg"
      alt="Snoop-y"
      className="w-8 h-8 lg:w-10 lg:h-10"
    />
  ),
  layoutVariant: 'grid' as const,
  samplePrompts: [
    {
      icon: '📊',
      text: 'Run an audit [Project Name] - search Glean, PRDs and Jira tickets for any related information. Flag requirements, missing builds and timeline risks.',
      description: '',
    },
    {
      icon: '📊',
      text: 'Sniff out [Topic/Feature] across Enterprise and find any projects or initiatives run by any teams and list the key PICs',
      description: '',
    },
    {
      icon: '📊',
      text: 'Search across Slack, Zendesk, Jira and glean for signals on [User Pain Point]. ask me questions to build a formal Problem Statement with impact',
      description: '',
    },
    {
      icon: '📊',
      text: 'Check [Project Key] for \'blocked by\' links. Identify external team delays and \'Ripple Effect\' risks."',
      description: '',
    },
  ],
  quickActions: [],
};

export default function SnoopyChatPage() {
  return null;
}

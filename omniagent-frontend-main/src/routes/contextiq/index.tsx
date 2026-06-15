import type { App } from '@src/components/Chat/Sidebar';

export const CONTEXTIQ_CHAT_PATH = '/contextiq';

// Default app for ContextIQ
export const defaultApp: App = {
  name: 'ContextIQ',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-white dark:bg-gray-800 rounded-full shadow-md dark:shadow-gray-900/30 mr-1 align-middle"
      style={{ width: 22, height: 22 }}
    >
      <img
        src="/images/contextiq_icon.png"
        alt="ContextIQ"
        className="w-full h-full object-contain p-0.5"
      />
    </span>
  ),
  active: true,
  description:
    'Generate, refresh, and manage comprehensive context documentation from various sources',
  suggested: [
    'Create a new context document from uploaded SQL files',
    'Refresh existing context documentation with new information',
    'Check for information gaps in my current documentation',
    'Generate best practices for documenting MIDAS metrics',
    'Help me structure context documentation for a new feature',
  ],
};

// Welcome screen configuration
export const welcomeConfig = {
  agentName: 'ContextIQ',
  agentDescription:
    'Your intelligent assistant for creating, managing, and maintaining context documentation. Generate comprehensive docs from various sources, refresh existing documentation, and ensure information completeness.',
  iconComponent: (
    <img
      src="/images/contextiq_icon.png"
      alt="ContextIQ"
      className="w-8 h-8 lg:w-10 lg:h-10"
    />
  ),
  layoutVariant: 'grid' as const,
  samplePrompts: [
    {
      icon: '📝',
      text: 'Create a new context document from uploaded files',
      description:
        'Generate comprehensive documentation from SQL files, Git repos, or markdown sources',
    },
    {
      icon: '🔄',
      text: 'Refresh my existing context documentation',
      description:
        'Update and enhance current docs with new information while maintaining structure',
    },
    {
      icon: '🔍',
      text: 'Check for information gaps in documentation',
      description:
        'Analyze completeness and identify missing or outdated information',
    },
  ],
  quickActions: [
    {
      icon: '📝',
      label: 'New Context Doc',
      action: 'Create context documentation for ',
    },
    {
      icon: '🔄',
      label: 'Refresh Doc',
      action: 'Refresh the context documentation for ',
    },
    {
      icon: '',
      iconImage: '/images/glean_icon.png',
      label: 'Connect to Glean',
      action: '',
      isGleanConnect: true,
    },
    {
      icon: '📘',
      label: 'User Guide',
      action:
        'https://docs.google.com/document/d/1wNUqp1r0h7GdMhAzrUHyFKXuPfSuZ8-AdLQBT_hCnBI/edit?tab=t.0#heading=h.r1b2234semkn',
      isExternalLink: true,
    },
  ],
};

// The ChatBox component renders the welcome screen and chat interface
// This component returns null as the ChatLayout handles the actual rendering
export default function ContextIQChatPage() {
  return null;
}

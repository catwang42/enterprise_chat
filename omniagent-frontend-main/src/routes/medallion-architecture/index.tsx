import Sidebar, { App } from '@src/components/Chat/Sidebar';

export const MEDALLION_ARCHITECTURE_CHAT_PATH = '/medallion-architecture';

// Custom Medal Icon Component - matching the dashboard medal icon
const MedalIcon = ({ className }: { className?: string }) => (
  <svg
    className={className}
    fill="none"
    stroke="currentColor"
    viewBox="0 0 24 24"
    strokeWidth="1.5"
  >
    {/* Top hexagon */}
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M6 2h12l-2 4H8l-2-4Z"
    />

    {/* Left ribbon strap - wider ribbon converging inward */}
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M6 2L7.5 6L9.5 12L11 13L9 13L7 12L5.5 6L6 2Z"
    />

    {/* Right ribbon strap - wider ribbon converging inward */}
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M18 2L16.5 6L14.5 12L13 13L15 13L17 12L18.5 6L18 2Z"
    />

    {/* Medal circle - larger */}
    <circle cx="12" cy="18" r="5" />

    {/* Inner circle */}
    <circle cx="12" cy="18" r="3" />
  </svg>
);

export const defaultApp: App = {
  name: 'Medallion Architecture',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-white dark:bg-gray-800 rounded-full shadow-md dark:shadow-gray-900/30 mr-1 align-middle"
      style={{ width: 22, height: 22 }}
    >
      <img
        src="/images/medallion_icon.png"
        alt="Medallion"
        className="w-full h-full object-contain p-0.5"
      />
    </span>
  ),
  active: true,
  description:
    'Design and optimize Bronze, Silver, Gold data layer architectures',
  suggested: [
    'Analyze our current data architecture and suggest medallion layer organization',
    'How should we structure our Bronze layer for real-time data ingestion?',
    'What data quality checks should we implement between Silver and Gold layers?',
    'Help me design a migration plan from our current warehouse to medallion architecture',
    'Evaluate the performance of our existing Gold layer aggregations',
  ],
};

// Welcome screen configuration for Medallion Architecture
export const welcomeConfig = {
  agentName: 'Medallion Architecture',
  agentDescription:
    'Design and optimize medallion architecture patterns, analyze Bronze/Silver/Gold layers, and plan data lake migrations.',
  iconComponent: (
    <img
      src="/images/medallion_icon.png"
      alt="Medallion"
      className="w-8 h-8 lg:w-10 lg:h-10"
    />
  ),
  layoutVariant: 'grid' as const,
  samplePrompts: [
    {
      icon: '🏗️',
      text: 'Analyze our current data architecture and suggest improvements',
      description:
        'Evaluate existing tables and recommend medallion layer organization',
    },
    {
      icon: '🥉',
      text: 'How should we structure our Bronze layer for real-time ingestion?',
      description: 'Design raw data ingestion patterns with schema evolution',
    },
    {
      icon: '🔍',
      text: 'What data quality checks should we implement between layers?',
      description: 'Implement validation and monitoring across Silver to Gold',
    },
    {
      icon: '📋',
      text: 'Create a migration plan from our current warehouse to medallion',
      description: 'Step-by-step roadmap for architectural transformation',
    },
  ],
  quickActions: [
    {
      icon: '🏗️',
      label: 'Architecture Review',
      action: 'Analyze the architecture of ',
    },
    {
      icon: '🥇',
      label: 'Layer Design',
      action: 'Help me design the Gold layer for ',
    },
    {
      icon: '✅',
      label: 'Data Quality',
      action: 'Implement data quality checks for ',
    },
    {
      icon: '🚀',
      label: 'Migration Plan',
      action: 'Create a migration plan for ',
    },
  ],
};

export default function MedallionArchitecturePage() {
  return null;
}

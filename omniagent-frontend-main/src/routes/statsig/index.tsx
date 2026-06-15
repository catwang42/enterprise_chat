import Sidebar, { App } from '@src/components/Chat/Sidebar';

export const STATSIG_CHAT_PATH = '/statsig';

// Custom StatSig Icon Component - Matching analytics-portal design exactly
const StatSigIcon = ({ className }: { className?: string }) => (
  <svg
    className={className}
    fill="none"
    viewBox="0 0 24 24"
    strokeLinecap="round"
    strokeLinejoin="round"
  >
    {/* Light green background - rounded square */}
    <rect x="2" y="2" width="20" height="20" rx="4" fill="#D1FAE5" />

    {/* Three thicker bars positioned close together - drawn first (background) */}
    {/* Bar 1 - shortest */}
    <rect x="3" y="10" width="3.5" height="7" fill="#6AB187" rx="0.5" />

    {/* Bar 2 - medium */}
    <rect x="7" y="6" width="3.5" height="11" fill="#7DC494" rx="0.5" />

    {/* Bar 3 - tallest */}
    <rect x="11" y="2" width="3.5" height="15" fill="#93D8A4" rx="0.5" />

    {/* Zigzag arrow path: up-down-up pattern - drawn on top */}
    <path
      d="M2 18 L7 14 L11 18 L18 10"
      stroke="#047857"
      strokeWidth="2.5"
      fill="none"
    />

    {/* Proper isosceles triangular arrow head - symmetrical, pointing northeast at 45 degrees */}
    <path d="M22 6 L16 8 L20 12 Z" fill="#047857" />
  </svg>
);

// Default app for StatSig
export const defaultApp: App = {
  name: 'StatSig',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-white dark:bg-gray-800 rounded-full shadow-md dark:shadow-gray-900/30 mr-1 align-middle"
      style={{ width: 22, height: 22 }}
    >
      <img
        src="/images/statsig_icon.png"
        alt="StatSig"
        className="w-full h-full object-contain p-0.5"
      />
    </span>
  ),
  active: true,
  description:
    'One stop portal to analyse experiment results, deep dive into metrics movement, and empower rollout decisions (AB supported only)',
  suggested: [
    'Tell me about `<exp_name>`',
    'What is the summary for `<exp_name>`',
    'Impact to `<metric_name>` for `<exp_name>`',
    'Daily trend of `<metric_name>` for `<exp_name>`',
  ],
};

// Welcome screen configuration for StatSig
export const welcomeConfig = {
  agentName: 'StatSig',
  agentDescription:
    'One stop portal to analyse experiment results, deep dive into metrics movement, and empower rollout decisions (AB supported only)',
  iconComponent: (
    <img
      src="/images/statsig_icon.png"
      alt="StatSig"
      className="w-8 h-8 lg:w-10 lg:h-10"
    />
  ),
  layoutVariant: 'grid' as const,
  samplePrompts: [
    {
      icon: '💬',
      text: 'Tell me about `<exp_name>`',
      description: 'Get basic information about an experiment',
    },
    {
      icon: '📋',
      text: 'What is the summary for `<exp_name>`',
      description:
        'Get comprehensive experiment analysis with metrics and recommendations',
    },
    {
      icon: '📊',
      text: 'Impact to `<metric_name>` for `<exp_name>`',
      description: 'Analyze the impact of an experiment on a specific metric',
    },
    {
      icon: '📈',
      text: 'Daily trend of `<metric_name>` for `<exp_name>`',
      description:
        'View daily trends and time-series analysis for a specific metric',
    },
  ],
  quickActions: [],
};

export default function StatSigChatPage() {
  return null;
}

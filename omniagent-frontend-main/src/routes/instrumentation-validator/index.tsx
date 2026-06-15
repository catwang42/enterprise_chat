import { App } from '@src/components/Chat/Sidebar';

export const INSTRUMENTATION_VALIDATOR_CHAT_PATH = '/instrumentation-validator';

// Custom Validation Icon Component - Magnifying glass with checkmarks for validation/inspection
const ValidationIcon = ({ className }: { className?: string }) => (
  <svg
    className={className}
    fill="none"
    stroke="currentColor"
    viewBox="0 0 24 24"
    strokeWidth="1.5"
  >
    {/* Magnifying glass circle */}
    <circle cx="10.5" cy="10.5" r="7.5" strokeWidth="1.5" />

    {/* Magnifying glass handle */}
    <path strokeLinecap="round" strokeLinejoin="round" d="M16.5 16.5L21 21" />

    {/* Checkmark inside magnifying glass */}
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M7.5 10.5L9.75 12.75L13.5 8.25"
      strokeWidth="1.8"
    />

    {/* Small validation checkmark - top right */}
    <circle
      cx="19"
      cy="5"
      r="2.5"
      fill="currentColor"
      stroke="none"
      opacity="0.8"
    />
    <path
      d="M17.5 5L18.5 6L20.5 4"
      stroke="white"
      strokeWidth="1.2"
      strokeLinecap="round"
      strokeLinejoin="round"
      fill="none"
    />
  </svg>
);

// Default app for Instrumentation Validator
export const defaultApp: App = {
  name: 'Instrumentation Validator',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-white dark:bg-gray-800 rounded-full shadow-md dark:shadow-gray-900/30 mr-1 align-middle"
      style={{ width: 22, height: 22 }}
    >
      <img
        src="/images/validator_icon.png"
        alt="Validator"
        className="w-full h-full object-contain p-0.5"
      />
    </span>
  ),
  active: true,
  description:
    'Perform clickstream instrumentation validation with effortless precision.',
  suggested: [
    'Validate current instrumentation configuration.',
    'Check for missing or misconfigured tracking events.',
    'Compare instrumentation across different environments.',
    'Generate instrumentation validation reports.',
  ],
};

// Welcome screen configuration for Instrumentation Validator
export const welcomeConfig = {
  agentName: 'Instrumentation Validator',
  agentDescription:
    'Intelligent instrumentation validation that automatically compares clickstream data against instrumentation specifications, detecting missing data, implementation gaps, and cross-platform inconsistencies in your clickstream setup.',
  iconComponent: (
    <img
      src="/images/validator_icon.png"
      alt="Validator"
      className="w-8 h-8 lg:w-10 lg:h-10"
    />
  ),
  layoutVariant: 'centered' as const,
  samplePrompts: [
    {
      icon: '🔍✓',
      text: "Generate an instrumentation validation report for <android/ios> using clickstream data from <'clickstream_data_file_name.csv/sql'> and instrumentation specs defined in <instrumentation_specs_file_name.csv>.",
      description: 'Generate comprehensive instrumentation validation report',
    },
  ],
  quickActions: [
    {
      icon: '📁',
      label:
        'Upload Clickstream Data and Instrumentation Specification files [REQUIRED]',
      action:
        'I want to upload clickstream data and instrumentation specification files for validation',
      isFileUpload: true,
    },
    {
      icon: '📋',
      label: 'View Repository for Instructions and Sample Demo Files',
      action:
        'https://gitlab.example.net/analytics/analytics-ace/-/tree/master/gai-instrumentation-validator',
      isExternalLink: true,
    },
  ],
};

export default function InstrumentationValidatorChatPage() {
  return null;
}

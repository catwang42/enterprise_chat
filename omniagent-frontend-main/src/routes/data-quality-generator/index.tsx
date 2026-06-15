import { App } from '@src/components/Chat/Sidebar';

export const DATA_QUALITY_GENERATOR_CHAT_PATH = '/data-quality-generator';

// Default app for Data Quality Generator
export const defaultApp: App = {
  name: 'Data Quality Generator',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-white dark:bg-gray-800 rounded-full shadow-md dark:shadow-gray-900/30 mr-1 align-middle"
      style={{ width: 22, height: 22 }}
    >
      <img
        src="/images/data_quality_icon.png"
        alt="Data Quality"
        className="w-full h-full object-contain p-0.5"
      />
    </span>
  ),
  active: true,
  description:
    'Generate data quality rules, improve existing rules, and streamline DQ rule setup.',
  suggested: [
    'Create data quality rules for a specific table.',
    'Suggest improvements for existing data quality rules.',
    'Generate Genchi JSON configuration from rule specifications.',
    'Analyze data quality patterns and recommend validation rules.',
  ],
};

// Welcome screen configuration for Data Quality Generator
export const welcomeConfig = {
  agentName: 'Data Quality Generator',
  agentDescription:
    'Intelligent assistant for creating, improving, and managing data quality rules. Generate rule specifications, optimize existing rules, and create Genchi JSON configurations for your data quality framework.',
  iconComponent: (
    <img
      src="/images/data_quality_icon.png"
      alt="Data Quality"
      className="w-8 h-8 lg:w-10 lg:h-10"
    />
  ),
  layoutVariant: 'grid' as const,
  samplePrompts: [
    {
      icon: '📋',
      text: 'Create data quality rules for the table xxx',
      description:
        'Generate comprehensive data quality rules for a specific table',
    },
    {
      icon: '✨',
      text: 'Suggest improvements for data quality rules in the uploaded rules md document',
      description:
        'Analyze and enhance existing data quality rule specifications',
    },
    {
      icon: '⚙️',
      text: 'Generate Genchi Json based on the uploaded rules md document',
      description:
        'Convert rule specifications into Genchi JSON configuration format',
    },
  ],
  quickActions: [
    {
      icon: '📊',
      label: 'Generate Rules',
      action: 'Create data quality rules for ',
    },
    {
      icon: '🔍',
      label: 'Improve Rules',
      action: 'Suggest improvements for data quality rules in ',
    },
    {
      icon: '⚙️',
      label: 'Generate Genchi JSON',
      action: 'Generate Genchi JSON configuration for ',
    },
    {
      icon: '📈',
      label: 'Analyze Quality',
      action: 'Analyze data quality patterns for ',
    },
  ],
};

export default function DataQualityGeneratorChatPage() {
  return null;
}

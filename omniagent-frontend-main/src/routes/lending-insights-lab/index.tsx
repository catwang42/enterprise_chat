import type { App } from '@src/components/Chat/Sidebar';

export const LENDING_INSIGHTS_LAB_CHAT_PATH = '/lending-insights-lab';

export const defaultApp: App = {
  name: 'Lending Insights Lab',
  icon: (
    <img
      src="/images/lending_insights_lab_icon.png"
      alt="Lending Insights Lab"
      className="w-6 h-6 rounded-sm object-cover"
    />
  ),
  active: true,
  description:
    'A dedicated Lending analytics space for reports, RCA, ad-hoc data pulls, and SQL debugging on certified Lending data.',
  suggested: [
    'Show me PAX PayLater Off-Platform TPV weekly trend in MY for the last 4 weeks',
    'What are the top drivers of PAX PayLater On-Platform TPV change in SG this week vs last week? Run an RCA.',
    'Run the Monthly TFR Review for March 2026',
    'Help me debug this SQL query...',
  ],
};

export const welcomeConfig = {
  agentName: 'Lending Insights Lab',
  agentDescription:
    'Query Lending metrics, generate reports, run RCA, and do ad-hoc data pulls using certified Lending data sources.',
  iconComponent: (
    <img
      src="/images/lending_insights_lab_icon.png"
      alt="Lending Insights Lab"
      className="w-10 h-10 rounded-md object-cover"
    />
  ),
  samplePrompts: [
    {
      icon: '📊',
      text: 'Show me PAX PayLater Off-Platform TPV weekly trend in MY for the last 4 weeks',
      description:
        'Track weekly Off-Platform TPV trends for PayLater in Malaysia',
    },
    {
      icon: '🔍',
      text: 'What are the top drivers of PAX PayLater On-Platform TPV change in SG this week vs last week? Run an RCA.',
      description:
        'Identify key drivers behind On-Platform TPV movement with root cause analysis',
    },
    {
      icon: '📋',
      text: 'Run the Monthly TFR Review for March 2026',
      description: 'Generate monthly TFR review report for a given period',
    },
    {
      icon: '🛠️',
      text: 'Help me debug this SQL query...',
      description: 'Debug SQL issues and suggest corrected query patterns',
    },
  ],
  quickActions: [],
};

export default function LendingInsightsLabChatPage() {
  return null;
}

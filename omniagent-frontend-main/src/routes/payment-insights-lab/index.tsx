import type { App } from '@src/components/Chat/Sidebar';

export const PAYMENT_INSIGHTS_LAB_CHAT_PATH = '/payment-insights-lab';

export const defaultApp: App = {
  name: 'Payment Insights Lab',
  icon: (
    <img
      src="/images/payment_insights_lab_icon.png"
      alt="Payment Insights Lab"
      className="w-6 h-6 rounded-sm object-cover"
    />
  ),
  active: true,
  description:
    'Self-serve payment analytics. Get the numbers, find the root cause, and move faster on your own.',
  suggested: [
    'What is the payment experience success rate (PESR) trend in Singapore for the past 3 months?',
    'Which payment issues are driving the IPT for passengers this month?',
    'Give me a summary of Phoenix in-store payment performance in the Philippines for Q1 2026.',
    'What is the GFin MTU for last month by country and how does it compare to the FY target?',
  ],
};

export const welcomeConfig = {
  agentName: 'Payment Insights Lab',
  agentDescription:
    'Self-service data analytics and insights generation for Payment metrics — enabling stakeholders to create reports, perform RCA, and pull ad-hoc data across all payment domains without depending on the Payment Analytics team.',
  iconComponent: (
    <img
      src="/images/payment_insights_lab_icon.png"
      alt="Payment Insights Lab"
      className="w-10 h-10 rounded-md object-cover"
    />
  ),
  samplePrompts: [
    {
      icon: '📈',
      text: 'What is the payment experience success rate (PESR) trend in Singapore for the past 3 months?',
      description: 'Track PESR trends over time by country',
    },
    {
      icon: '🔍',
      text: 'Which payment issues are driving the IPT for passengers this month?',
      description: 'Identify top drivers behind passenger IPT this month',
    },
    {
      icon: '🏪',
      text: 'Give me a summary of Phoenix in-store payment performance in the Philippines for Q1 2026.',
      description: 'Summarise in-store payment performance for a given period',
    },
    {
      icon: '🌏',
      text: 'What is the GFin MTU for last month by country and how does it compare to the FY target?',
      description: 'Compare GFin MTU by country against FY targets',
    },
  ],
  quickActions: [],
};

export default function PaymentInsightsLabChatPage() {
  return null;
}

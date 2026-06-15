import type { App } from '@src/components/Chat/Sidebar';

export const CAMPAIGN_PULSE_CHAT_PATH = '/campaign-pulse';

export const defaultApp: App = {
  name: 'CampaignPulse',
  icon: (
    <img
      src="/images/campaign_pulse_icon.png"
      alt="CampaignPulse"
      className="w-6 h-6 rounded-sm object-cover"
    />
  ),
  active: true,
  description:
    'CampaignPulse is your self-service campaign attribution analyst for treatment vs control lift and significance testing.',
  suggested: [
    'How is the commuter prediction campaign performing?',
    'Analyse Food Abandon Cart Campaign for SG from 2026-02-17 to 2026-02-23.',
    'How many users were sent a push notification for the commuter prediction campaign in TH?',
  ],
};

export const welcomeConfig = {
  agentName: 'CampaignPulse',
  agentDescription:
    'Ask any campaign question in plain English and get treatment vs control lift, significance checks, and an executive-ready report.',
  iconComponent: (
    <img
      src="/images/campaign_pulse_icon.png"
      alt="CampaignPulse"
      className="w-10 h-10 rounded-md object-cover"
    />
  ),
  samplePrompts: [
    {
      icon: '📈',
      text: 'How is the commuter prediction campaign performing?',
      description:
        'Measure campaign impact with lift and statistical significance',
    },
    {
      icon: '🍔',
      text: 'Analyse Food Abandon Cart Campaign for SG from 2026-02-17 to 2026-02-23.',
      description: 'Generate a market and date-scoped attribution report',
    },
    {
      icon: '📲',
      text: 'How many users were sent a push notification for the commuter prediction campaign in TH?',
      description: 'Check campaign audience delivery by market',
    },
  ],
  quickActions: [],
};

export default function CampaignPulseChatPage() {
  return null;
}

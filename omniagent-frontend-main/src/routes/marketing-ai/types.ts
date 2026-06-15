export type Step = 'home' | 'form' | 'comms-report-form' | 'inputs' | 'results';

export type ActionType = 'comms-report' | 'content-buddy' | 'content-library';

export interface FormData {
  country: string;
  vertical: string;
  productOffering: string;
  campaignObjective: string;
  promoMechanics: string;
  additionalContext: string;
  mode: 'performance_based' | 'manual';
}

export interface Recommendation {
  id: string;
  value_proposition: string;
  primary_tone: string;
  secondary_tone?: string;
  urgency?: string;
  emoji?: string;
  performance_score?: number;
  open_rate?: number;
  sent_count?: number;
  opened_count?: number;
  user_segment_type?: string;
  promo_type?: string;
  num_variants?: number;
}

export interface ContentVariant {
  push_title: string;
  push_message: string;
  explanation: string;
  recommendation?: {
    value_proposition?: string;
    primary_tone?: string;
    secondary_tone?: string;
    urgency?: string;
    promo_type?: string;
    user_segment_type?: string;
    open_rate?: number;
    sent_count?: number;
  };
}

export interface RecFilters {
  valueProp: string;
  tone: string;
  promoType: string;
  persona: string;
}

export interface RecSort {
  column: string;
  direction: 'asc' | 'desc';
}

import React from 'react';
import { AgentTypeConfig } from '@services/agentTypeService';
import { AgentType } from '@src/types/chat';

export interface TransformedChatConfig {
  appName: string;
  agentName: string;
  defaultAgentType: AgentType;
  recentSessionsKey: string;
  adkSessionIdsKey: string;
  pageType: string;
  defaultApp: {
    name: string;
    icon: React.ReactNode;
    active: boolean;
    description: string;
    suggested: string[];
  };
  welcomeConfig: {
    agentName: string;
    agentDescription: string;
    iconComponent: React.ReactNode;
    layoutVariant: 'grid' | 'centered';
    samplePrompts: Array<{ icon: string; text: string; description: string }>;
    quickActions: Array<{
      icon: string;
      iconImage?: string;
      label: string;
      action: string;
      isFileUpload?: boolean;
      isExternalLink?: boolean;
      isGleanConnect?: boolean;
    }>;
    samplePromptsTitle?: string;
    customSection?: {
      description: string;
      buttonLabel: string;
    };
  };
  useDataAgentLockedDisplay?: boolean;
  hideTemperature?: boolean;
}

// Map agent_name to AgentType enum value
// Falls back to a generic display name if not found
function getAgentTypeFromName(agentName: string, appName: string): AgentType {
  const agentTypeMap: Record<string, AgentType> = {
    insights_generation: AgentType.INSIGHTS_GENERATION,
    insights_data_agent: AgentType.INSIGHTS_DATA_AGENT,
    marketmuse: AgentType.MARKETMUSE,
    geo_poi: AgentType.GEO_POI,
    finsight: AgentType.FINSIGHT,
    country_insights: AgentType.COUNTRY_INSIGHTS,
    funnelytics: AgentType.FUNNELYTICS,
    medallion_architecture: AgentType.MEDALLION_ARCHITECTURE,
    instrumentation_validator: AgentType.INSTRUMENTATION_VALIDATOR,
    statsig: AgentType.STATSIG,
    data_quality_generator: AgentType.DATA_QUALITY_GENERATOR,
    contextiq: AgentType.CONTEXTIQ,
    cortana: AgentType.CORTANA,
    cortana_test: AgentType.CORTANA_TEST,
    mi6: AgentType.MI6,
    findata_chimp: AgentType.FINDATA_CHIMP,
    jarvis: AgentType.JARVIS,
    jarvis_thailand: AgentType.JARVIS_THAILAND,
    contractlab: AgentType.CONTRACTLAB,
    gfb_bi_hub: AgentType.GFB_BI_HUB,
    cx_self_serve: AgentType.CX_SELF_SERVE,
    expedite: AgentType.EXPEDITE,
    ace_insights_lab: AgentType.ACE_INSIGHTS_LAB,
    payment_insights_lab: AgentType.PAYMENT_INSIGHTS_LAB,
  };

  return agentTypeMap[agentName] || (appName as AgentType);
}

export function transformAgentConfig(
  config: AgentTypeConfig,
): TransformedChatConfig {
  const iconElement = React.createElement(
    'span',
    {
      className:
        'inline-flex items-center justify-center bg-white dark:bg-gray-800 rounded-full shadow-md dark:shadow-gray-900/30 mr-1 align-middle',
      style: { width: 22, height: 22 },
    },
    React.createElement('img', {
      src: config.icon_path,
      alt: config.app_name,
      className: 'w-full h-full object-contain p-0.5',
    }),
  );

  const welcomeIconElement = React.createElement('img', {
    src: config.icon_path,
    alt: config.app_name,
    className: 'w-8 h-8 lg:w-10 lg:h-10',
  });

  // Derive storage keys from agent_name
  // Pattern: {agent_name}_recent_sessions and {agent_name}_adk_session_ids
  const recentSessionsKey = `${config.agent_name}_recent_sessions`;
  const adkSessionIdsKey = `${config.agent_name}_adk_session_ids`;

  const welcomeConfig = config.welcome_config || {};

  // Transform quick actions from backend format to frontend format
  const transformedQuickActions = (welcomeConfig.quick_actions || []).map(
    (action) => ({
      icon: action.icon || '',
      iconImage: action.icon_image,
      label: action.label || '',
      action: action.action || '',
      isFileUpload: action.action_type === 'file_upload',
      isExternalLink: action.action_type === 'external_link',
      isGleanConnect: action.action_type === 'glean_connect',
    }),
  );

  const samplePrompts = welcomeConfig.sample_prompts || [];

  return {
    appName: config.app_name || '',
    agentName: config.agent_name || '',
    defaultAgentType: getAgentTypeFromName(
      config.agent_name || '',
      config.app_name || '',
    ),
    recentSessionsKey,
    adkSessionIdsKey,
    pageType: config.agent_name || '',
    defaultApp: {
      name: config.app_name || '',
      icon: iconElement,
      active: true,
      description: config.agent_description || '',
      suggested: samplePrompts.map((p) => p.text),
    },
    welcomeConfig: {
      agentName: config.app_name || '',
      agentDescription:
        welcomeConfig.long_description || welcomeConfig.agent_description || '',
      iconComponent: welcomeIconElement,
      layoutVariant: welcomeConfig.layout_variant || 'centered',
      samplePrompts,
      quickActions: transformedQuickActions,
      samplePromptsTitle: welcomeConfig.sample_prompts_title,
      customSection: welcomeConfig.custom_section
        ? {
            description: welcomeConfig.custom_section.description || '',
            buttonLabel: welcomeConfig.custom_section.button_label || '',
          }
        : undefined,
    },
    // Agent-specific feature flags
    useDataAgentLockedDisplay: config.agent_name === 'insights_data_agent',
    hideTemperature: config.agent_name === 'insights_data_agent',
  };
}

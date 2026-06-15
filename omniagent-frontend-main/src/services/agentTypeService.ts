import { getBaseUrl } from '@helpers/utilsHelper';

export interface SamplePrompt {
  icon: string;
  text: string;
  description: string;
}

export interface QuickAction {
  icon: string;
  icon_image?: string;
  label: string;
  action: string;
  action_type: 'prefill' | 'file_upload' | 'external_link' | 'glean_connect';
}

export interface WelcomeConfig {
  agent_description: string;
  long_description?: string;
  layout_variant: 'grid' | 'centered';
  sample_prompts: SamplePrompt[];
  sample_prompts_title?: string;
  quick_actions: QuickAction[];
  custom_section?: {
    description: string;
    button_label: string;
  };
}

export interface AgentTypeConfig {
  id: number;
  agent_name: string;
  app_name: string;
  home_description?: string;
  agent_description?: string;
  icon_path: string;
  route_path: string;
  categories: string[];
  display_order: number;
  features: {
    editable: boolean;
    user_specific: boolean;
    model_selection_open: boolean;
    hidden: boolean;
    restricted: boolean;
  };
  security: {
    redact_conversation_message: boolean;
  };
  access_control: {
    hardcoded_admins: string[];
    user_only_roles: string[];
    tile_admin_roles: string[];
  };
  welcome_config: WelcomeConfig;
  is_active: boolean;
}

export interface YamlConfig {
  agent_name: string;
  app_name: string;
  config_type: string;
  agent_type_enum?: string | null;
  prompt_file?: string | null;
  mcp_servers: string[];
  available_mcp_servers: string[];
  features: {
    editable: boolean;
    user_specific: boolean;
    model_selection_open: boolean;
    hidden: boolean;
    restricted: boolean;
  };
  security: {
    redact_conversation_message: boolean;
  };
  access_control: {
    hardcoded_admins: string[];
    user_only_roles: string[];
    tile_admin_roles: string[];
  };
}

export const agentTypeService = {
  async getAgentType(agentName: string): Promise<AgentTypeConfig> {
    // const response = await fetch(`${getBaseUrl()}/api/agent-types/${agentName}`, {
    //   credentials: 'include',
    // });
    // if (!response.ok) {
    //   throw new Error(`Agent type not found: ${agentName}`);
    // }
    // return response.json();
    return Promise.reject(new Error(`Agent type loading disabled: ${agentName}`));
  },

  async getYamlConfig(agentName: string): Promise<YamlConfig> {
    const response = await fetch(`${getBaseUrl()}/api/yaml-configs/${agentName}`, {
      credentials: 'include',
    });
    if (!response.ok) {
      throw new Error(`YAML config not found: ${agentName}`);
    }
    return response.json();
  },

  async getAllAgentTypes(): Promise<AgentTypeConfig[]> {
    // const response = await fetch(`${getBaseUrl()}/api/agent-types`, {
    //   credentials: 'include',
    // });
    // if (!response.ok) {
    //   throw new Error('Failed to fetch agent types');
    // }
    // const data = await response.json();
    return [] // data.agent_types;
  },
};

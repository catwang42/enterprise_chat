import React, { createContext, useContext } from 'react';
import type { App } from '@src/components/Chat/Sidebar';
import { AgentType } from '@src/types/chat';

export type ChatWelcomeConfig = {
  agentName: string;
  agentDescription: string;
  agentIcon: string;
  samplePrompts: Array<{ icon: string; text: string; description: string }>;
  quickActions: Array<{
    icon: string;
    label: string;
    action: string;
    isFileUpload?: boolean;
  }>;
  samplePromptsTitle?: string;
  isTextOnly?: boolean;
  customSection?: {
    description: string;
    buttonLabel: string;
    onButtonClick?: () => void;
  };
};

export type ChatConfig = {
  appName: string;
  defaultAgentType: AgentType;
  recentSessionsKey: string;
  adkSessionIdsKey: string;
  pageType: string;
  defaultApp: App;
  welcomeConfig: ChatWelcomeConfig;
};

const ChatConfigContext = createContext<ChatConfig | null>(null);

export function ChatConfigProvider({
  value,
  children,
}: {
  value: ChatConfig;
  children: React.ReactNode;
}) {
  return (
    <ChatConfigContext.Provider value={value}>
      {children}
    </ChatConfigContext.Provider>
  );
}

export function useChatConfig(): ChatConfig {
  const ctx = useContext(ChatConfigContext);
  if (!ctx) {
    throw new Error('useChatConfig must be used within a ChatConfigProvider');
  }
  return ctx;
}

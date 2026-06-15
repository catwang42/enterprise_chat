import { getBaseUrl } from './utilsHelper';

export interface CloneConversationResponse {
  new_session_id: string;
  original_session_id: string;
  message_count: number;
  app_name: string;
  conversation_title: string | null;
}

export const cloneSharedConversation = async (
  shareToken: string,
  conversationTitle?: string | null,
): Promise<CloneConversationResponse> => {
  const response = await fetch(
    `${getBaseUrl()}/api/conversations/shared/${shareToken}/clone`,
    {
      method: 'POST',
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        conversation_title: conversationTitle || null,
      }),
    },
  );

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail || 'Failed to clone conversation');
  }

  return response.json();
};

export const getCloneErrorMessage = (error: string): string => {
  if (error.includes('expired')) {
    return 'This shared conversation has expired and cannot be cloned.';
  }
  if (error.includes('not found')) {
    return 'This conversation no longer exists.';
  }
  if (error.includes('not publicly accessible')) {
    return 'You do not have permission to clone this conversation.';
  }
  if (error.includes('No conversation state found')) {
    return 'This conversation is too old or corrupted to clone. The agent context is no longer available.';
  }
  return 'Failed to clone conversation. Please try again.';
};

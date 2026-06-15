-- Migration: Add conversation_title column to adk_sessions
-- This allows users to set custom titles for conversations while preserving the app_name (agent type)
-- conversation_title: User-editable custom title for the conversation. If NULL, display app_name as fallback.

ALTER TABLE adk_sessions 
ADD COLUMN conversation_title VARCHAR(500);

-- Add index for searching by title
CREATE INDEX IF NOT EXISTS index_adk_sessions_conversation_title 
    ON adk_sessions(conversation_title);

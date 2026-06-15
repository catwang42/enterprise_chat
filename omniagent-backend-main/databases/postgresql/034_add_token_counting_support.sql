-- Migration: Add token counting support
-- Purpose: Store token counts for messages and track cumulative usage per session
-- Date: 2026-01-12

-- Add token_count column to conversation_messages table
-- Token count for this message content, calculated at message creation time
ALTER TABLE conversation_messages
ADD COLUMN IF NOT EXISTS token_count INTEGER;

-- Add cumulative_token_count column to adk_sessions table
-- Tracks the running total of all tokens used in this conversation session
ALTER TABLE adk_sessions
ADD COLUMN IF NOT EXISTS cumulative_token_count INTEGER DEFAULT 0;

-- Add summarization_count column to adk_sessions table
-- Tracks how many times this conversation has been auto-summarized due to context limits
-- Used for implementing automatic summarization when context approaches threshold (e.g. 80%)
ALTER TABLE adk_sessions
ADD COLUMN IF NOT EXISTS summarization_count INTEGER DEFAULT 0 NOT NULL;

-- Notes:
-- - Existing conversation_messages rows will have NULL token_count (handled gracefully in code)
-- - Existing adk_sessions will have cumulative_token_count = 0
-- - Existing adk_sessions will have summarization_count = 0
-- - New sessions start at 0 and increment with each message/summarization
-- - Future messages will have token_count populated automatically
-- - summarization_count increments when context limit threshold (e.g. 80%) is reached

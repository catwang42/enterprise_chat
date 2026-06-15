-- Migration: Add model_id to conversation_messages
-- Purpose: Track which model endpoint was used for each assistant message
-- Date: 2026-03-22

ALTER TABLE conversation_messages
ADD COLUMN IF NOT EXISTS model_id VARCHAR(255);

COMMENT ON COLUMN conversation_messages.model_id IS 'Model endpoint identifier used to generate this message (e.g. claude-3-5-sonnet-20241022, gpt-4o)';

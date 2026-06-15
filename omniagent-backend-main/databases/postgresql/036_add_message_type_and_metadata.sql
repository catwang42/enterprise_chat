-- Migration: Add message_type and metadata_json to conversation_messages
-- Purpose: Support structured storage of summarization events and other special message types
-- Date: 2026-01-15

-- Add message_type column to distinguish different message types
-- Values: 'user', 'assistant', 'summarization_start', 'summarization_result', 'tool_call', 'tool_response', etc.
-- Column is nullable to allow existing rows, application will treat NULL as role value
ALTER TABLE conversation_messages
ADD COLUMN IF NOT EXISTS message_type VARCHAR(50) DEFAULT 'assistant';

-- Add metadata_json column to store structured metadata for special message types
ALTER TABLE conversation_messages
ADD COLUMN IF NOT EXISTS metadata_json JSONB;

-- Create index for efficient querying by message type
-- Include NULL values in index for existing messages
CREATE INDEX IF NOT EXISTS index_conversation_messages_message_type
ON conversation_messages(session_id, COALESCE(message_type, role), timestamp);

-- Notes:
-- - message_type allows distinguishing between regular messages and special events
-- - For existing rows with NULL message_type, application treats it as equal to role
-- - DEFAULT 'assistant' ensures new rows without explicit message_type get a default
-- - metadata_json stores structured data like:
--   * For summarization_start: messages_count, tokens_before, timestamp
--   * For summarization_result: tokens_after, timestamp
--   * For tool_call: tool_name, args
--   * For tool_response: tool_name, result_summary
-- - Backfill strategy: Application code handles NULL by falling back to role value

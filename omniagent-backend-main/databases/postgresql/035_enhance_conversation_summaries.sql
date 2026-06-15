-- Migration: Enhance conversation_summaries table with token counting and compression tracking
-- Purpose: Track detailed metrics for each summarization event
-- Date: 2026-01-15

-- Add summarization_index to track which summarization this is (1st, 2nd, 3rd, etc.)
ALTER TABLE conversation_summaries
ADD COLUMN IF NOT EXISTS summarization_index INTEGER DEFAULT 1;

-- Add message range tracking (which messages were summarized)
ALTER TABLE conversation_summaries
ADD COLUMN IF NOT EXISTS messages_start_index INTEGER;

ALTER TABLE conversation_summaries
ADD COLUMN IF NOT EXISTS messages_end_index INTEGER;

-- Add token count tracking (compression metrics)
ALTER TABLE conversation_summaries
ADD COLUMN IF NOT EXISTS tokens_before INTEGER;

ALTER TABLE conversation_summaries
ADD COLUMN IF NOT EXISTS tokens_after INTEGER;

ALTER TABLE conversation_summaries
ADD COLUMN IF NOT EXISTS compression_ratio FLOAT;

-- Add checkpoint association for debugging
ALTER TABLE conversation_summaries
ADD COLUMN IF NOT EXISTS checkpoint_id VARCHAR(255);

-- Create index for efficient querying by checkpoint
CREATE INDEX IF NOT EXISTS index_conversation_summaries_checkpoint
ON conversation_summaries(checkpoint_id);

-- Notes:
-- - summarization_index tracks sequential summarization count per session
-- - messages_start_index and messages_end_index define the range of messages summarized
-- - tokens_before/tokens_after track compression effectiveness
-- - compression_ratio calculated as (tokens_after / tokens_before)
-- - checkpoint_id links to LangGraph checkpoint for debugging

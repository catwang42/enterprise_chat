-- Migration: Create conversation_summaries table for hybrid persistence
-- This table stores conversation summaries and insights without full agent state
-- to enable PostgreSQL persistence while keeping MemorySaver for tool compatibility

CREATE TABLE IF NOT EXISTS conversation_summaries (
    id SERIAL PRIMARY KEY,
    session_id VARCHAR NOT NULL,
    user_id VARCHAR NOT NULL,
    summary TEXT,
    key_insights JSON,
    tools_used JSON,
    message_count INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create indexes for efficient querying
CREATE INDEX IF NOT EXISTS idx_conversation_summaries_session_id ON conversation_summaries(session_id);
CREATE INDEX IF NOT EXISTS idx_conversation_summaries_user_id ON conversation_summaries(user_id);
CREATE INDEX IF NOT EXISTS idx_conversation_summaries_updated_at ON conversation_summaries(updated_at);

-- Add comments for documentation
COMMENT ON TABLE conversation_summaries IS 'Stores conversation summaries and insights for hybrid persistence approach';
COMMENT ON COLUMN conversation_summaries.session_id IS 'Session identifier linking to adk_sessions table';
COMMENT ON COLUMN conversation_summaries.user_id IS 'User identifier for the conversation';
COMMENT ON COLUMN conversation_summaries.summary IS 'Brief summary of the conversation content';
COMMENT ON COLUMN conversation_summaries.key_insights IS 'JSON array of key insights extracted from the conversation';
COMMENT ON COLUMN conversation_summaries.tools_used IS 'JSON array of tools that were used in the conversation';
COMMENT ON COLUMN conversation_summaries.message_count IS 'Total number of messages in the conversation'; 
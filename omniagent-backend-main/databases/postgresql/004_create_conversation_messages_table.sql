-- Create conversation_messages table for storing individual chat messages
-- This supports the hybrid approach where agent uses MemorySaver but messages are persisted

CREATE TABLE IF NOT EXISTS conversation_messages (
    id SERIAL PRIMARY KEY,
    session_id VARCHAR NOT NULL,
    user_id VARCHAR NOT NULL,
    role VARCHAR NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    timestamp DOUBLE PRECISION NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create indexes for efficient querying
CREATE INDEX IF NOT EXISTS idx_conversation_messages_session_id ON conversation_messages(session_id);
CREATE INDEX IF NOT EXISTS idx_conversation_messages_user_id ON conversation_messages(user_id);
CREATE INDEX IF NOT EXISTS idx_conversation_messages_session_timestamp ON conversation_messages(session_id, timestamp);

-- Add comments for documentation
COMMENT ON TABLE conversation_messages IS 'Stores individual conversation messages for session persistence';
COMMENT ON COLUMN conversation_messages.role IS 'Message role: user or assistant';
COMMENT ON COLUMN conversation_messages.timestamp IS 'Unix timestamp for message ordering'; 
-- Add current_thread_id column for tracking conversation thread after summarization

ALTER TABLE adk_sessions
ADD COLUMN IF NOT EXISTS current_thread_id VARCHAR(255);

-- Create index for faster lookups
CREATE INDEX IF NOT EXISTS index_adk_sessions_current_thread_id
ON adk_sessions(current_thread_id);

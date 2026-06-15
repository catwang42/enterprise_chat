-- +migrate Up
ALTER TABLE adk_sessions ADD COLUMN IF NOT EXISTS chat_status TEXT;
ALTER TABLE adk_sessions ADD COLUMN IF NOT EXISTS chat_started_at TIMESTAMP;
ALTER TABLE adk_sessions ADD COLUMN IF NOT EXISTS chat_ended_at TIMESTAMP;
ALTER TABLE adk_sessions ADD COLUMN IF NOT EXISTS chat_heartbeat_at TIMESTAMP;
ALTER TABLE adk_sessions ADD COLUMN IF NOT EXISTS chat_cancel_requested BOOLEAN NOT NULL DEFAULT FALSE;
CREATE INDEX IF NOT EXISTS index_adk_sessions_chat_status ON adk_sessions(chat_status);
CREATE INDEX IF NOT EXISTS index_adk_sessions_chat_heartbeat_at ON adk_sessions(chat_heartbeat_at);

-- +migrate Down
DROP INDEX IF EXISTS index_adk_sessions_chat_heartbeat_at;
DROP INDEX IF EXISTS index_adk_sessions_chat_status;
ALTER TABLE adk_sessions DROP COLUMN IF EXISTS chat_cancel_requested;
ALTER TABLE adk_sessions DROP COLUMN IF EXISTS chat_heartbeat_at;
ALTER TABLE adk_sessions DROP COLUMN IF EXISTS chat_ended_at;
ALTER TABLE adk_sessions DROP COLUMN IF EXISTS chat_started_at;
ALTER TABLE adk_sessions DROP COLUMN IF EXISTS chat_status;

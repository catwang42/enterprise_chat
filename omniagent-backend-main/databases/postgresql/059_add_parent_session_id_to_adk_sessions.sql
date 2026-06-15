-- ADW-10906: Add parent_session_id to adk_sessions for sub-agent traceability
ALTER TABLE adk_sessions
    ADD COLUMN IF NOT EXISTS parent_session_id VARCHAR NULL;

CREATE INDEX IF NOT EXISTS idx_adk_sessions_parent_session_id
    ON adk_sessions (parent_session_id);

COMMENT ON COLUMN adk_sessions.parent_session_id IS
    'Session ID of the parent agent that spawned this sub-agent session via call_tile_chat. NULL for top-level sessions.';

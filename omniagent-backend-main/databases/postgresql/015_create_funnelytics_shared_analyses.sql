-- Create shared analyses table for Funnelytics
-- This table stores public shareable links for funnel analyses

CREATE TABLE IF NOT EXISTS funnelytics_shared_analyses (
    id BIGSERIAL PRIMARY KEY,
    share_token VARCHAR(255) UNIQUE NOT NULL,
    analysis_id BIGINT NOT NULL REFERENCES funnelytics_sessions(id) ON DELETE CASCADE,
    shared_by_user_id VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP NULL,
    allow_public_access BOOLEAN DEFAULT TRUE,
    access_count INTEGER DEFAULT 0,
    last_accessed_at TIMESTAMP NULL
);

-- Create indexes for performance
CREATE INDEX IF NOT EXISTS idx_funnelytics_shared_analyses_share_token
    ON funnelytics_shared_analyses(share_token);

CREATE INDEX IF NOT EXISTS idx_funnelytics_shared_analyses_shared_by_user_id
    ON funnelytics_shared_analyses(shared_by_user_id);

CREATE INDEX IF NOT EXISTS idx_funnelytics_shared_analyses_analysis_id
    ON funnelytics_shared_analyses(analysis_id);

CREATE INDEX IF NOT EXISTS idx_funnelytics_shared_analyses_expires_at
    ON funnelytics_shared_analyses(expires_at) WHERE expires_at IS NOT NULL;

-- Comments for documentation
COMMENT ON TABLE funnelytics_shared_analyses IS 'Stores public shareable links for Funnelytics analyses';
COMMENT ON COLUMN funnelytics_shared_analyses.share_token IS 'UUID token used in public sharing URLs';
COMMENT ON COLUMN funnelytics_shared_analyses.analysis_id IS 'References the funnelytics_sessions table';
COMMENT ON COLUMN funnelytics_shared_analyses.shared_by_user_id IS 'User who created the share link';
COMMENT ON COLUMN funnelytics_shared_analyses.expires_at IS 'When the share link expires (NULL means no expiration)';
COMMENT ON COLUMN funnelytics_shared_analyses.allow_public_access IS 'Whether the link allows public access without authentication';
COMMENT ON COLUMN funnelytics_shared_analyses.access_count IS 'Number of times the shared analysis has been accessed';
COMMENT ON COLUMN funnelytics_shared_analyses.last_accessed_at IS 'Last time the shared analysis was accessed';

-- Create user file shares table for CSV/MD file sharing functionality
-- This table manages shareable links for user-generated files (CSV, Markdown)

CREATE TABLE user_file_shares (
    id BIGSERIAL,
    share_token UUID NOT NULL DEFAULT gen_random_uuid(),
    s3_key TEXT NOT NULL,
    filename TEXT NOT NULL,
    content_type TEXT NOT NULL,
    file_size INTEGER,
    shared_by_user_id TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT now(),
    updated_at TIMESTAMP NOT NULL DEFAULT now(),
    expires_at TIMESTAMP NOT NULL DEFAULT now(),
    allow_public_access BOOLEAN DEFAULT TRUE,
    access_count INTEGER DEFAULT 0,
    last_accessed_at TIMESTAMP NOT NULL DEFAULT now(),
    file_category TEXT,
    source_context JSONB,
    
    PRIMARY KEY (id),
    CONSTRAINT uk_user_file_shares_share_token UNIQUE (share_token),
    
    -- Constraints
    CONSTRAINT valid_content_type CHECK (content_type IN ('text/csv', 'text/markdown', 'text/plain')),
    CONSTRAINT valid_file_category CHECK (file_category IN ('export', 'report', 'analysis', 'data')),
    CONSTRAINT positive_file_size CHECK (file_size > 0),
    CONSTRAINT positive_access_count CHECK (access_count >= 0)
);

-- Create indexes for performance
CREATE INDEX IF NOT EXISTS index_user_file_shares_created_at 
    ON user_file_shares(created_at);

CREATE INDEX IF NOT EXISTS index_user_file_shares_updated_at 
    ON user_file_shares(updated_at);

CREATE INDEX IF NOT EXISTS index_user_file_shares_token 
    ON user_file_shares(share_token);

CREATE INDEX IF NOT EXISTS index_user_file_shares_user 
    ON user_file_shares(shared_by_user_id);

CREATE INDEX IF NOT EXISTS index_user_file_shares_expires 
    ON user_file_shares(expires_at) WHERE expires_at IS NOT NULL;

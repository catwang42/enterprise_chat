-- Migration: Create conversation_shares table for conversation sharing functionality
-- This table manages shareable links for conversations, following the same pattern as user_file_shares
-- 
-- Column descriptions:
-- - share_token: Unique UUID token for public access to shared conversation
-- - session_id: Reference to the shared conversation session (application enforces FK to adk_sessions)
-- - conversation_title: Optional custom title for the shared conversation
-- - expires_at: When the share link expires (set by application, typically 7 days from creation)
-- - access_count: Number of times the shared conversation has been viewed

CREATE TABLE conversation_shares (
    id BIGSERIAL,
    share_token UUID NOT NULL DEFAULT gen_random_uuid(),
    session_id VARCHAR NOT NULL,
    shared_by_user_id VARCHAR NOT NULL,
    conversation_title VARCHAR(500),
    created_at TIMESTAMP NOT NULL DEFAULT now(),
    updated_at TIMESTAMP NOT NULL DEFAULT now(),
    expires_at TIMESTAMP NOT NULL DEFAULT now(),
    allow_public_access BOOLEAN DEFAULT TRUE,
    access_count INTEGER DEFAULT 0,
    last_accessed_at TIMESTAMP NOT NULL DEFAULT now(),
    share_description TEXT,
    
    PRIMARY KEY (id),
    CONSTRAINT uk_conversation_shares_share_token UNIQUE (share_token),
    
    -- Constraints
    CONSTRAINT positive_access_count CHECK (access_count >= 0),
    CONSTRAINT valid_expires_at CHECK (expires_at > created_at)
);

-- Create indexes for performance
CREATE INDEX IF NOT EXISTS index_conversation_shares_created_at 
    ON conversation_shares(created_at);

CREATE INDEX IF NOT EXISTS index_conversation_shares_updated_at 
    ON conversation_shares(updated_at);

CREATE INDEX IF NOT EXISTS index_conversation_shares_token 
    ON conversation_shares(share_token);

CREATE INDEX IF NOT EXISTS index_conversation_shares_user 
    ON conversation_shares(shared_by_user_id);

CREATE INDEX IF NOT EXISTS index_conversation_shares_session 
    ON conversation_shares(session_id);

CREATE INDEX IF NOT EXISTS index_conversation_shares_expires 
    ON conversation_shares(expires_at) WHERE expires_at IS NOT NULL;

-- Index for active shares (not expired and public)
CREATE INDEX IF NOT EXISTS index_conversation_shares_active 
    ON conversation_shares(share_token, expires_at, allow_public_access) 
    WHERE allow_public_access = TRUE AND expires_at > now();

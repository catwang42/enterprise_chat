-- +migrate Up
CREATE TABLE google_tokens (
    id BIGSERIAL,
    user_id VARCHAR(255) NOT NULL,
    access_token TEXT NOT NULL,
    refresh_token TEXT,
    expires_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now(),
    scopes TEXT[] DEFAULT '{}',
    token_type VARCHAR(50) NOT NULL DEFAULT 'Bearer',
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now(),
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now(),
    PRIMARY KEY (id)
);

-- Create unique index to ensure one token record per user
ALTER TABLE google_tokens ADD CONSTRAINT index_google_tokens_user_id UNIQUE (user_id);

-- Index for token expiry checks
CREATE INDEX IF NOT EXISTS index_google_tokens_expires_at ON google_tokens(expires_at);

-- Index for audit tracking
CREATE INDEX IF NOT EXISTS index_google_tokens_created_at ON google_tokens(created_at);
CREATE INDEX IF NOT EXISTS index_google_tokens_updated_at ON google_tokens(updated_at);

-- Add trigger to automatically update the updated_at timestamp
CREATE OR REPLACE FUNCTION update_google_tokens_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE TRIGGER update_google_tokens_updated_at
    BEFORE UPDATE ON google_tokens
    FOR EACH ROW
    EXECUTE FUNCTION update_google_tokens_updated_at();

-- +migrate Down
DROP TRIGGER IF EXISTS update_google_tokens_updated_at ON google_tokens;
DROP FUNCTION IF EXISTS update_google_tokens_updated_at();
ALTER TABLE google_tokens DROP CONSTRAINT IF EXISTS index_google_tokens_user_id;
DROP INDEX IF EXISTS index_google_tokens_expires_at;
DROP INDEX IF EXISTS index_google_tokens_created_at;
DROP INDEX IF EXISTS index_google_tokens_updated_at;
DROP TABLE IF EXISTS google_tokens; 
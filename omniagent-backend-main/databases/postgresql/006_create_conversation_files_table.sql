-- +migrate Up
CREATE TABLE conversation_files (
    id BIGSERIAL,
    session_id VARCHAR(255) NOT NULL,
    filename VARCHAR(255) NOT NULL,
    mime_type VARCHAR(100) NOT NULL,
    file_size INTEGER NOT NULL,
    file_data BYTEA,
    gcs_path VARCHAR(500),
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now(),
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now(),
    PRIMARY KEY (id)
);

-- Indexes for efficient session-based queries (using expected naming convention)
CREATE INDEX IF NOT EXISTS index_conversation_files_session ON conversation_files(session_id);
CREATE INDEX IF NOT EXISTS index_conversation_files_created_at ON conversation_files(created_at);
CREATE INDEX IF NOT EXISTS index_conversation_files_updated_at ON conversation_files(updated_at);

-- +migrate Down
DROP INDEX IF EXISTS index_conversation_files_session;
DROP INDEX IF EXISTS index_conversation_files_created_at;
DROP INDEX IF EXISTS index_conversation_files_updated_at;
DROP TABLE IF EXISTS conversation_files; 
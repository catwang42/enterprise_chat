-- +migrate Up
CREATE TABLE IF NOT EXISTS adk_sessions (
    id BIGSERIAL,
    session_id VARCHAR,
    app_name VARCHAR NOT NULL,
    app VARCHAR,
    user_id VARCHAR NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now(),
    last_update_time TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now(),
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now(),
    PRIMARY KEY (id)
);

-- Indexes for better query performance
CREATE INDEX IF NOT EXISTS index_adk_sessions_app_user ON adk_sessions(app_name, user_id);
CREATE INDEX IF NOT EXISTS index_adk_sessions_created_at ON adk_sessions(created_at);
CREATE INDEX IF NOT EXISTS index_adk_sessions_updated_at ON adk_sessions(updated_at);
CREATE INDEX IF NOT EXISTS index_adk_sessions_app ON adk_sessions(app);
-- CREATE INDEX IF NOT EXISTS index_adk_sessions_app_user ON adk_sessions(app, user_id);

-- +migrate Down
DROP INDEX IF EXISTS index_adk_sessions_app_user;
DROP INDEX IF EXISTS index_adk_sessions_created_at;
DROP INDEX IF EXISTS index_adk_sessions_updated_at;
DROP TABLE IF EXISTS adk_sessions;

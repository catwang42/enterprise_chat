-- +migrate Up
CREATE TABLE IF NOT EXISTS user_rules (
    id BIGSERIAL,
    username VARCHAR NOT NULL,
    rules_content TEXT,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now(),
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now(),
    PRIMARY KEY (id)
);

-- Create unique index to ensure one rule per user
CREATE UNIQUE INDEX IF NOT EXISTS index_user_rules_username ON user_rules(username);

-- Index for better query performance on timestamps
CREATE INDEX IF NOT EXISTS index_user_rules_created_at ON user_rules(created_at);
CREATE INDEX IF NOT EXISTS index_user_rules_updated_at ON user_rules(updated_at);


-- +migrate Down
DROP INDEX IF EXISTS index_user_rules_username;
DROP INDEX IF EXISTS index_user_rules_created_at;
DROP INDEX IF EXISTS index_user_rules_updated_at;
DROP TABLE IF EXISTS user_rules;

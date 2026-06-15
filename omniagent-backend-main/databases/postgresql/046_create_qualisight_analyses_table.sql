-- Migration: Create QualiSight analyses table
-- Purpose: Persist qualitative analysis outputs per authenticated user

-- +migrate Up
CREATE TABLE IF NOT EXISTS qualisight_analyses (
    id BIGSERIAL PRIMARY KEY,
    analysis_id VARCHAR(255) UNIQUE NOT NULL,
    user_id VARCHAR(255) NOT NULL,
    name VARCHAR(255) NOT NULL,
    description TEXT DEFAULT NULL,
    filters JSONB NOT NULL,
    analysis_types JSONB NOT NULL,
    input_records_count INTEGER NOT NULL DEFAULT 0,
    filtered_records_count INTEGER NOT NULL DEFAULT 0,
    results JSONB NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS index_qualisight_analyses_analysis_id ON qualisight_analyses(analysis_id);
CREATE INDEX IF NOT EXISTS index_qualisight_analyses_user_id ON qualisight_analyses(user_id);
CREATE INDEX IF NOT EXISTS index_qualisight_analyses_updated_at ON qualisight_analyses(updated_at DESC);

-- +migrate Down
DROP TABLE IF EXISTS qualisight_analyses;

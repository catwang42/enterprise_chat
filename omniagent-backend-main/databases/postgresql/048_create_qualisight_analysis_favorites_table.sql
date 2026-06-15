-- Migration: Create per-user favorites for QualiSight analyses
-- Purpose: Allow users to favorite their own analyses and others' public analyses.

-- +migrate Up
CREATE TABLE IF NOT EXISTS qualisight_analysis_favorites (
    id BIGSERIAL PRIMARY KEY,
    analysis_id VARCHAR(255) NOT NULL REFERENCES qualisight_analyses(analysis_id) ON DELETE CASCADE,
    user_id VARCHAR(255) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    UNIQUE (analysis_id, user_id)
);

CREATE INDEX IF NOT EXISTS index_qualisight_analysis_favorites_analysis_id
    ON qualisight_analysis_favorites(analysis_id);
CREATE INDEX IF NOT EXISTS index_qualisight_analysis_favorites_user_id
    ON qualisight_analysis_favorites(user_id);

-- +migrate Down
DROP TABLE IF EXISTS qualisight_analysis_favorites;

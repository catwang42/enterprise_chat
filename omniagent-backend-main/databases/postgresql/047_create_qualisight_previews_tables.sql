-- Migration: Create QualiSight preview tables
-- Purpose: Persist preview datasets and translated messages before running analysis

-- +migrate Up
CREATE TABLE IF NOT EXISTS qualisight_previews (
    id BIGSERIAL PRIMARY KEY,
    preview_id VARCHAR(255) UNIQUE NOT NULL,
    user_id VARCHAR(255) NOT NULL,
    filters JSONB NOT NULL,
    feedback_sources JSONB NOT NULL,
    total_messages_found INTEGER NOT NULL DEFAULT 0,
    sampled_messages_count INTEGER NOT NULL DEFAULT 0,
    is_sampled BOOLEAN NOT NULL DEFAULT false,
    is_translated BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS qualisight_preview_messages (
    id BIGSERIAL PRIMARY KEY,
    preview_id VARCHAR(255) NOT NULL,
    message_index INTEGER NOT NULL,
    original_message TEXT NOT NULL,
    translated_message TEXT DEFAULT NULL,
    booking_code VARCHAR(255) DEFAULT NULL,
    feedback_source VARCHAR(100) NOT NULL,
    created_at_original VARCHAR(255) DEFAULT NULL,
    merchant_id VARCHAR(255) DEFAULT NULL,
    sessionid VARCHAR(255) DEFAULT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS index_qualisight_previews_preview_id ON qualisight_previews(preview_id);
CREATE INDEX IF NOT EXISTS index_qualisight_previews_user_id ON qualisight_previews(user_id);
CREATE INDEX IF NOT EXISTS index_qualisight_preview_messages_preview_id ON qualisight_preview_messages(preview_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_qualisight_preview_messages_preview_idx
    ON qualisight_preview_messages(preview_id, message_index);

-- +migrate Down
DROP TABLE IF EXISTS qualisight_preview_messages;
DROP TABLE IF EXISTS qualisight_previews;

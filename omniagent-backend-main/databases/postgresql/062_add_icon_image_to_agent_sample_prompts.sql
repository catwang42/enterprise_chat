-- Migration 062: Add icon_image column to agent_sample_prompts
-- ADW-11263: Support icon image uploads for sample prompts

-- +migrate Up
ALTER TABLE agent_sample_prompts
    ADD COLUMN IF NOT EXISTS icon_image VARCHAR(500);

COMMENT ON COLUMN agent_sample_prompts.icon_image IS 'URL path to an uploaded icon image for the sample prompt';

-- +migrate Down
ALTER TABLE agent_sample_prompts
    DROP COLUMN IF EXISTS icon_image;

-- Migration 052: Fix created_at columns in Phase 4 tables
-- The tables were created before migrations 048-050 ran, so they lack
-- the DEFAULT CURRENT_TIMESTAMP and NOT NULL constraints

-- +migrate Up

-- Fix agent_welcome_configs
UPDATE agent_welcome_configs SET created_at = CURRENT_TIMESTAMP WHERE created_at IS NULL;
UPDATE agent_welcome_configs SET updated_at = CURRENT_TIMESTAMP WHERE updated_at IS NULL;
ALTER TABLE agent_welcome_configs ALTER COLUMN created_at SET DEFAULT CURRENT_TIMESTAMP;
ALTER TABLE agent_welcome_configs ALTER COLUMN created_at SET NOT NULL;
ALTER TABLE agent_welcome_configs ALTER COLUMN updated_at SET DEFAULT CURRENT_TIMESTAMP;
ALTER TABLE agent_welcome_configs ALTER COLUMN updated_at SET NOT NULL;

-- Fix agent_sample_prompts
UPDATE agent_sample_prompts SET created_at = CURRENT_TIMESTAMP WHERE created_at IS NULL;
ALTER TABLE agent_sample_prompts ALTER COLUMN created_at SET DEFAULT CURRENT_TIMESTAMP;
ALTER TABLE agent_sample_prompts ALTER COLUMN created_at SET NOT NULL;

-- Fix agent_quick_actions
UPDATE agent_quick_actions SET created_at = CURRENT_TIMESTAMP WHERE created_at IS NULL;
ALTER TABLE agent_quick_actions ALTER COLUMN created_at SET DEFAULT CURRENT_TIMESTAMP;
ALTER TABLE agent_quick_actions ALTER COLUMN created_at SET NOT NULL;

-- +migrate Down

-- Revert agent_welcome_configs
ALTER TABLE agent_welcome_configs ALTER COLUMN created_at DROP NOT NULL;
ALTER TABLE agent_welcome_configs ALTER COLUMN created_at DROP DEFAULT;
ALTER TABLE agent_welcome_configs ALTER COLUMN updated_at DROP NOT NULL;
ALTER TABLE agent_welcome_configs ALTER COLUMN updated_at DROP DEFAULT;

-- Revert agent_sample_prompts
ALTER TABLE agent_sample_prompts ALTER COLUMN created_at DROP NOT NULL;
ALTER TABLE agent_sample_prompts ALTER COLUMN created_at DROP DEFAULT;

-- Revert agent_quick_actions
ALTER TABLE agent_quick_actions ALTER COLUMN created_at DROP NOT NULL;
ALTER TABLE agent_quick_actions ALTER COLUMN created_at DROP DEFAULT;

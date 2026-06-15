-- Migration: Create user_skill_selections table
-- Purpose: Store skill selections with support for both user-specific (Insights Lab) 
--          and global admin-controlled (RCA, Geo POI) configurations
--
-- Two Modes:
-- 1. User-specific (is_global=false): Each user has their own preferences
-- 2. Global (is_global=true): Admin config applies to all users
--
-- Fallback Logic: User-specific → Global → Empty
--

-- +migrate Up
-- Create the user_skill_selections table
CREATE TABLE IF NOT EXISTS user_skill_selections (
    id SERIAL PRIMARY KEY,
    username VARCHAR(255),  -- NULL for global configs, required for user-specific
    agent_name VARCHAR(255) NOT NULL,
    skill_ids JSONB NOT NULL DEFAULT '[]'::jsonb,  -- Array of skill IDs: ["113", "114"]
    is_global BOOLEAN NOT NULL DEFAULT false,  -- TRUE = admin config for all users
    created_by VARCHAR(255),  -- Admin who created global config (audit trail)
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    
    -- Constraint: Ensure username is set for user-specific configs
    CONSTRAINT check_username_for_user_configs CHECK (
        (is_global = true) OR (is_global = false AND username IS NOT NULL)
    )
);

-- Create indexes for efficient querying
CREATE INDEX IF NOT EXISTS idx_user_skill_selections_username 
ON user_skill_selections(username) WHERE username IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_user_skill_selections_agent_name 
ON user_skill_selections(agent_name);

CREATE INDEX IF NOT EXISTS idx_user_skill_selections_global 
ON user_skill_selections(agent_name, is_global) WHERE is_global = true;

-- Unique constraints for both modes
-- User-specific: One config per (user, agent) combo
CREATE UNIQUE INDEX IF NOT EXISTS idx_user_agent_skills_user_specific
ON user_skill_selections(username, agent_name) 
WHERE is_global = false AND username IS NOT NULL;

-- Global: One config per agent
CREATE UNIQUE INDEX IF NOT EXISTS idx_agent_skills_global
ON user_skill_selections(agent_name) 
WHERE is_global = true;

-- Add table and column comments for documentation
COMMENT ON TABLE user_skill_selections IS 'Stores skill selections with support for both user-specific (Insights Lab) and global admin-controlled (RCA, Geo POI) configurations.';
COMMENT ON COLUMN user_skill_selections.username IS 'Username from JWT token. NULL for global configs, required for user-specific configs.';
COMMENT ON COLUMN user_skill_selections.agent_name IS 'Agent identifier (e.g., "insights_generation", "rca", "geo_poi")';
COMMENT ON COLUMN user_skill_selections.skill_ids IS 'Array of selected skill IDs stored as JSONB (e.g., ["113", "114"])';
COMMENT ON COLUMN user_skill_selections.is_global IS 'TRUE = global/admin config applies to all users, FALSE = user-specific config';
COMMENT ON COLUMN user_skill_selections.created_by IS 'Username of admin who created global config (for audit trail)';
COMMENT ON COLUMN user_skill_selections.created_at IS 'Timestamp when the record was first created';
COMMENT ON COLUMN user_skill_selections.updated_at IS 'Timestamp when the record was last updated';

-- +migrate Down
-- Rollback: Drop all indexes and table
DROP INDEX IF EXISTS idx_agent_skills_global;
DROP INDEX IF EXISTS idx_user_agent_skills_user_specific;
DROP INDEX IF EXISTS idx_user_skill_selections_global;
DROP INDEX IF EXISTS idx_user_skill_selections_agent_name;
DROP INDEX IF EXISTS idx_user_skill_selections_username;
DROP TABLE IF EXISTS user_skill_selections;

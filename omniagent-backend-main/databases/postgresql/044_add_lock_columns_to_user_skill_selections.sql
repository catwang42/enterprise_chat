-- Migration: Add lock columns to user_skill_selections table
-- Purpose: Enable locking functionality for skills configurations to prevent accidental modifications
--
-- Supports two lock modes:
-- 1. User-level locks (Insights Lab): Users can lock their own skill configurations
-- 2. Admin-level locks (Country Insights, Geo POI): Admins can lock global configurations
--
-- Pattern: Follows same lock implementation as AgentMCPConfiguration
--

-- +migrate Up
-- Add lock-related columns to user_skill_selections table
ALTER TABLE user_skill_selections
ADD COLUMN IF NOT EXISTS is_locked BOOLEAN NOT NULL DEFAULT false,
ADD COLUMN IF NOT EXISTS locked_by VARCHAR(255),
ADD COLUMN IF NOT EXISTS locked_at TIMESTAMP;

-- Add indexes for efficient lock queries
CREATE INDEX IF NOT EXISTS idx_user_skill_selections_is_locked
ON user_skill_selections(is_locked);

CREATE INDEX IF NOT EXISTS idx_user_skill_selections_locked_by
ON user_skill_selections(locked_by) WHERE locked_by IS NOT NULL;

-- Add comments for documentation
COMMENT ON COLUMN user_skill_selections.is_locked IS 'Whether this skill configuration is locked. True = locked (user or admin), False = unlocked (editable). Defaults to false for backward compatibility.';
COMMENT ON COLUMN user_skill_selections.locked_by IS 'Username who locked this configuration (for user-specific or admin locks). NULL if unlocked.';
COMMENT ON COLUMN user_skill_selections.locked_at IS 'Timestamp when this configuration was locked. NULL if never locked or currently unlocked.';

-- +migrate Down
-- Rollback: Remove lock-related columns and indexes
DROP INDEX IF EXISTS idx_user_skill_selections_locked_by;
DROP INDEX IF EXISTS idx_user_skill_selections_is_locked;

ALTER TABLE user_skill_selections
DROP COLUMN IF EXISTS locked_at,
DROP COLUMN IF EXISTS locked_by,
DROP COLUMN IF EXISTS is_locked;

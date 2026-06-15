-- Migration: Add favorites JSON column to user_rules table for dashboard application favorites
-- This enables cross-device synchronization of user favorite applications using existing user_rules infrastructure

-- Add favorites column as JSONB array, defaulting to empty array
ALTER TABLE user_rules ADD COLUMN favorites JSONB DEFAULT '[]'::jsonb;

-- Add index for better query performance on favorites
CREATE INDEX index_user_rules_favorites ON user_rules USING gin(favorites);

-- Note: No down migration needed as this is a simple additive column change

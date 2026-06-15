-- Migration 055: Rename description to home_description and add agent_description
-- Splits the single description column into two: home_description (for home page tiles)
-- and agent_description (for agent detail/sidebar view)

-- Rename existing description column to home_description
ALTER TABLE agent_type_definitions
RENAME COLUMN description TO home_description;

-- Add new agent_description column
ALTER TABLE agent_type_definitions
ADD COLUMN IF NOT EXISTS agent_description TEXT;

-- Backfill agent_description with home_description for existing rows
UPDATE agent_type_definitions
SET agent_description = home_description
WHERE agent_description IS NULL;

-- Add comments for documentation
COMMENT ON COLUMN agent_type_definitions.home_description IS 'Description shown on home page tiles';
COMMENT ON COLUMN agent_type_definitions.agent_description IS 'Description shown in agent detail/sidebar view';

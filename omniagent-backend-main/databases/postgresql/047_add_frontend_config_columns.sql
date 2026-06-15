-- Migration 047: Add frontend configuration columns to agent_type_definitions
-- Phase 4 of Agent Type to Database Migration
-- Adds columns for home page tiles, routes, and sidebar configuration

-- Add icon_path column for agent icons
ALTER TABLE agent_type_definitions
ADD COLUMN IF NOT EXISTS icon_path VARCHAR(500);

-- Add route_path column for URL routing
ALTER TABLE agent_type_definitions
ADD COLUMN IF NOT EXISTS route_path VARCHAR(255);

-- Add categories column for category tags (e.g., ["all", "finlab"])
ALTER TABLE agent_type_definitions
ADD COLUMN IF NOT EXISTS categories JSONB DEFAULT '[]'::jsonb;

-- Add suggested_prompts column for sidebar prompts
ALTER TABLE agent_type_definitions
ADD COLUMN IF NOT EXISTS suggested_prompts JSONB DEFAULT '[]'::jsonb;

-- Add comment for documentation
COMMENT ON COLUMN agent_type_definitions.icon_path IS 'Path to the agent icon image (e.g., /images/insights_icon.png)';
COMMENT ON COLUMN agent_type_definitions.route_path IS 'URL route path for the agent (e.g., /insights)';
COMMENT ON COLUMN agent_type_definitions.categories IS 'Category tags for filtering (e.g., ["all", "finlab"])';
COMMENT ON COLUMN agent_type_definitions.suggested_prompts IS 'Array of suggested prompts for the sidebar';

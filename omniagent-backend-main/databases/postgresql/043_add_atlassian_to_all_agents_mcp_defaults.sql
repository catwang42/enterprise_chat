-- Migration: Add Atlassian Rovo MCP to available MCP servers (disabled by default) for all agents
-- This migration adds "atlassian" to mcp_servers_default for all existing agent configurations
-- Atlassian will be visible in the UI but NOT enabled by default (not added to mcp_servers)
--
-- Background:
-- - mcp_servers_default: Controls what MCPs are available/visible in the UI
-- - mcp_servers: Controls what MCPs are actually enabled by default
-- - By adding only to mcp_servers_default, users can see and connect to Atlassian, but it won't be auto-enabled
--
-- This aligns with the YAML configuration changes where atlassian was added to
-- available_mcp_servers (but not mcp_servers) in all agent config files.

-- Update mcp_servers_default to include atlassian (if not already present)
-- Uses jsonb @> operator to check if atlassian is already in the array
-- Uses || operator to append atlassian to the end of the array
UPDATE agent_mcp_configurations 
SET 
  mcp_servers_default = mcp_servers_default || '["atlassian"]'::jsonb,
  updated_at = now()
WHERE NOT (mcp_servers_default @> '["atlassian"]'::jsonb);

-- Add atlassian to the end of mcp_ranking_default (if mcp_ranking_default exists and atlassian not present)
-- Default rank will be the count of existing servers + 1
-- Format: [{"id": "server1", "rank": 1}, {"id": "server2", "rank": 2}, ...]
-- Note: Only updates rows where mcp_ranking_default is an actual JSONB array (not a scalar or object)
UPDATE agent_mcp_configurations
SET 
  mcp_ranking_default = mcp_ranking_default || jsonb_build_array(
    jsonb_build_object(
      'id', 'atlassian',
      'rank', jsonb_array_length(mcp_ranking_default) + 1
    )
  ),
  updated_at = now()
WHERE mcp_ranking_default IS NOT NULL
  AND jsonb_typeof(mcp_ranking_default) = 'array'  -- Ensure it's actually an array
  AND NOT EXISTS (
    SELECT 1 
    FROM jsonb_array_elements(mcp_ranking_default) AS elem
    WHERE elem->>'id' = 'atlassian'
  );

-- Note: tool_selections_default is intentionally NOT updated
-- Reason: tool_selections_default maps server names to specific tool lists
-- For Atlassian, tools should be discovered dynamically from the MCP server
-- Only pre-configured MCPs with known tool lists need entries in tool_selections_default
-- The Atlassian MCP server will return its available tools via the MCP protocol

-- Log the changes
DO $$
DECLARE
  updated_count INTEGER;
BEGIN
  SELECT COUNT(*) INTO updated_count
  FROM agent_mcp_configurations
  WHERE mcp_servers_default @> '["atlassian"]'::jsonb;
  
  RAISE NOTICE '✅ Migration complete: % agent configurations now have atlassian in mcp_servers_default', updated_count;
END $$;

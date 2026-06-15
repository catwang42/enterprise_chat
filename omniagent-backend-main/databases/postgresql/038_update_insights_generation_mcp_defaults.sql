-- Migration: Update insights_generation MCP defaults to exclude glean, superset, medallion
-- These MCPs will still be available for users to manually enable, but won't be enabled by default
--
-- This migration only needs to run IF there's an existing database entry for insights_generation
-- If the entry doesn't exist, the YAML configuration (insights_generation.yaml) will be used as default

-- Update mcp_servers_default to exclude glean, superset, and medallion
UPDATE agent_mcp_configurations
   SET mcp_servers_default = '["grab-data","hubble","midas","superset","medallion","glean"]'::jsonb,
       mcp_servers = '["grab-data","hubble","midas"]'::jsonb,
       updated_at = CURRENT_TIMESTAMP
 WHERE agent_name = 'insights_generation';

-- If this query affects 0 rows, it means no database entry exists,
-- and the system will use the YAML configuration instead (which is already updated).

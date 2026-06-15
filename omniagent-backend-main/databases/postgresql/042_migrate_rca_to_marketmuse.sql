-- Migration: Rename RCA to MarketMuse across all tables
-- Description: Updates all tables to reflect the rebranding of RCA to MarketMuse
-- Date: 2026-01-29
--
-- Changes:
-- 1. adk_sessions.app_name: "Root Cause Analysis" -> "MarketMuse" (display name)
-- 2. adk_sessions.app: "Root Cause Analysis" -> "MarketMuse" (both columns store display name)
-- 3. agent_*_configurations.agent_name: "rca" -> "marketmuse" (internal identifier)

BEGIN;

-- Update adk_sessions table (both app_name and app columns store display name)
UPDATE adk_sessions 
SET app_name = 'MarketMuse',
    app = 'MarketMuse'
WHERE app_name = 'Root Cause Analysis';

-- Update agent_model_configurations table (stores internal identifier in agent_name column)
UPDATE agent_model_configurations 
SET agent_name = 'marketmuse' 
WHERE agent_name = 'rca';

-- Update agent_temperature_configurations table
UPDATE agent_temperature_configurations 
SET agent_name = 'marketmuse' 
WHERE agent_name = 'rca';

-- Update agent_extended_thinking_configurations table
UPDATE agent_extended_thinking_configurations 
SET agent_name = 'marketmuse' 
WHERE agent_name = 'rca';

-- Update agent_mcp_configurations table
UPDATE agent_mcp_configurations 
SET agent_name = 'marketmuse' 
WHERE agent_name = 'rca';

-- Log the migration
DO $$
DECLARE
    sessions_count INTEGER;
    sessions_app_count INTEGER;
    model_configs_count INTEGER;
    temp_configs_count INTEGER;
    thinking_configs_count INTEGER;
    mcp_configs_count INTEGER;
BEGIN
    SELECT COUNT(*) INTO sessions_count FROM adk_sessions WHERE app_name = 'MarketMuse';
    SELECT COUNT(*) INTO sessions_app_count FROM adk_sessions WHERE app = 'MarketMuse';
    SELECT COUNT(*) INTO model_configs_count FROM agent_model_configurations WHERE agent_name = 'marketmuse';
    SELECT COUNT(*) INTO temp_configs_count FROM agent_temperature_configurations WHERE agent_name = 'marketmuse';
    SELECT COUNT(*) INTO thinking_configs_count FROM agent_extended_thinking_configurations WHERE agent_name = 'marketmuse';
    SELECT COUNT(*) INTO mcp_configs_count FROM agent_mcp_configurations WHERE agent_name = 'marketmuse';
    
    RAISE NOTICE 'Migration completed successfully:';
    RAISE NOTICE '  - adk_sessions.app_name: % records updated', sessions_count;
    RAISE NOTICE '  - adk_sessions.app: % records updated', sessions_app_count;
    RAISE NOTICE '  - agent_model_configurations: % records updated', model_configs_count;
    RAISE NOTICE '  - agent_temperature_configurations: % records updated', temp_configs_count;
    RAISE NOTICE '  - agent_extended_thinking_configurations: % records updated', thinking_configs_count;
    RAISE NOTICE '  - agent_mcp_configurations: % records updated', mcp_configs_count;
END $$;

COMMIT;

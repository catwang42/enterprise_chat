-- Migration: Remove hardcoded agent constraints for better maintainability
-- This removes the constraint that requires manual updates when adding/removing agents

-- Remove the hardcoded agent name constraint
ALTER TABLE agent_model_configurations 
DROP CONSTRAINT IF EXISTS check_agent_name_valid;

-- Keep model provider constraint as it's more stable
-- The check_model_provider_valid constraint is kept as providers change less frequently

-- Add a comment explaining the design decision
COMMENT ON TABLE agent_model_configurations IS 
'Admin-selected model configurations for each agent/tile. Agent names are validated at application level through AgentType enum for better maintainability.';

-- Optionally add a more flexible constraint that ensures agent_name is not empty
ALTER TABLE agent_model_configurations 
ADD CONSTRAINT check_agent_name_not_empty 
CHECK (agent_name IS NOT NULL AND trim(agent_name) != '');

-- Add index for performance on agent_name lookups (if not already exists)
CREATE INDEX IF NOT EXISTS idx_agent_model_config_agent_name_lookup 
ON agent_model_configurations(agent_name); 
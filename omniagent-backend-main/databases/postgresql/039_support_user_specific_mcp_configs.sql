-- Migration: Support user-specific MCP configurations for Insights Lab
-- Uses same pattern as system_prompt_overrides: appends username to agent_name
-- Example: insights_generation_john.doe (instead of separate username column)
-- 
-- Changes:
-- 1. Increase agent_name length to accommodate username suffix
-- 2. Remove unique constraint (will be handled by appending username)
-- 3. Add new unique constraint that allows multiple entries per base agent_name

-- Increase agent_name column length to accommodate username suffix
-- Format: "insights_generation_{username}" where username can be up to 255 chars
-- Calculation: 19 (insights_generation) + 1 (_) + 255 (username) = 275 chars
-- Using VARCHAR(300) to be safe and allow for future longer agent names
ALTER TABLE agent_mcp_configurations 
ALTER COLUMN agent_name TYPE VARCHAR(300);

-- Drop old unique constraint (we'll allow multiple entries per base agent_name)
-- First drop the UNIQUE INDEX ix_agent_mcp_configurations_agent_name
-- IMPORTANT: DROP INDEX CONCURRENTLY must run OUTSIDE a transaction block
-- If migration tool runs in transaction, execute this DROP INDEX separately first
DROP INDEX CONCURRENTLY IF EXISTS ix_agent_mcp_configurations_agent_name;

-- Also drop the constraint if it exists
ALTER TABLE agent_mcp_configurations 
DROP CONSTRAINT IF EXISTS uk_agent_mcp_configurations_agent_name;

-- Add new unique constraint on agent_name (which will include username for user-specific configs)
-- This allows:
--   - insights_generation (admin/global config, if any)
--   - insights_generation_john.doe (user-specific config)
--   - insights_generation_jane.smith (another user-specific config)
ALTER TABLE agent_mcp_configurations 
ADD CONSTRAINT uk_agent_mcp_configurations_agent_name 
UNIQUE (agent_name);

-- Add index for querying user configs (filtering by agent_name prefix)
-- Using new index_ prefix standard for new indexes
-- Note: Cannot use CONCURRENTLY in transaction, but this is a new index on small table
CREATE INDEX IF NOT EXISTS index_agent_mcp_configurations_agent_prefix 
ON agent_mcp_configurations(agent_name) 
WHERE agent_name LIKE 'insights_generation_%';

-- Update comments
COMMENT ON COLUMN agent_mcp_configurations.agent_name IS 'Agent identifier. For user-specific agents like Insights Lab, format is "agent_name_{username}" (e.g., "insights_generation_john.doe"). For admin/global configs, just the agent name. Column length increased to VARCHAR(300) to accommodate username suffix (max 275 chars needed).';

-- +migrate Down
-- Remove prefix index
DROP INDEX IF EXISTS index_agent_mcp_configurations_agent_prefix;

-- Restore original unique index
-- IMPORTANT: CREATE UNIQUE INDEX CONCURRENTLY must run OUTSIDE a transaction block
-- If migration tool runs in transaction, execute this CREATE INDEX separately
CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS ix_agent_mcp_configurations_agent_name 
ON agent_mcp_configurations(agent_name);

-- Restore original column length (if needed)
ALTER TABLE agent_mcp_configurations 
ALTER COLUMN agent_name TYPE VARCHAR(255);

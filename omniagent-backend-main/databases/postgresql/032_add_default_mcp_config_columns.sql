-- +migrate Up
-- Add default MCP server, ranking and tool selection columns to agent_mcp_configurations table
ALTER TABLE agent_mcp_configurations 
ADD COLUMN mcp_servers_default JSONB NOT NULL DEFAULT '[]',
ADD COLUMN mcp_ranking_default JSONB DEFAULT NULL,
ADD COLUMN tool_selections_default JSONB DEFAULT NULL;

-- +migrate Down
ALTER TABLE agent_mcp_configurations 
DROP COLUMN IF EXISTS mcp_servers_default,
DROP COLUMN IF EXISTS mcp_ranking_default,
DROP COLUMN IF EXISTS tool_selections_default;

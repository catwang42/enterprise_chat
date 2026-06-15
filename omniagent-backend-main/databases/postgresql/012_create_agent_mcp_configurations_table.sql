-- Migration: Create agent_mcp_configurations table
-- MCP configurations for agents. Can be locked (admin-enforced) or unlocked (user-saved preferences).
-- Allows admins to lock MCP server selections for specific agents or store user preferences

CREATE TABLE agent_mcp_configurations (
    id BIGSERIAL,
    agent_name VARCHAR(255) NOT NULL, -- Agent identifier (e.g., insights_generation, rca, geo_poi)
    mcp_servers JSON NOT NULL, -- JSON array of MCP server names (required)
    mcp_ranking JSON, -- JSON array of MCP server ranking: [{"id": "server", "rank": 1}]
    tool_selections JSON, -- JSON object mapping servers to tools: {"server": ["tool1", "tool2"]}
    tool_ranking JSON, -- JSON object mapping servers to tool rankings: {"server": [{"id": "tool", "rank": 1}]}
    is_locked BOOLEAN NOT NULL DEFAULT true, -- Whether this configuration is locked (admin-enforced). If false, it's a user-saved preference.
    locked_by VARCHAR(255) NOT NULL, -- Username of admin who created this configuration
    locked_at TIMESTAMP NOT NULL DEFAULT now(), -- Timestamp when this configuration was created/updated
    created_at TIMESTAMP NOT NULL DEFAULT now(),
    updated_at TIMESTAMP NOT NULL DEFAULT now(),

    -- Constraints
    CONSTRAINT pk_agent_mcp_configurations PRIMARY KEY (id),
    CONSTRAINT uk_agent_mcp_configurations_agent_name UNIQUE (agent_name),
    CONSTRAINT check_agent_name_not_empty CHECK (agent_name != '')
);

-- Indexes for performance
CREATE INDEX index_agent_mcp_configurations_locked_by
    ON agent_mcp_configurations(locked_by);

CREATE INDEX index_agent_mcp_configurations_locked_at
    ON agent_mcp_configurations(locked_at DESC);

CREATE INDEX index_agent_mcp_configurations_is_locked
    ON agent_mcp_configurations(is_locked);

-- Required indexes for created_at and updated_at columns
CREATE INDEX index_agent_mcp_configurations_created_at
    ON agent_mcp_configurations(created_at);

CREATE INDEX index_agent_mcp_configurations_updated_at
    ON agent_mcp_configurations(updated_at);

-- Table and column comments
COMMENT ON TABLE agent_mcp_configurations IS 'MCP configurations for agents. Can be locked (admin-enforced) or unlocked (user-saved preferences).';
COMMENT ON COLUMN agent_mcp_configurations.is_locked IS 'Whether this configuration is locked (admin-enforced). If false, it''s a user-saved preference.';
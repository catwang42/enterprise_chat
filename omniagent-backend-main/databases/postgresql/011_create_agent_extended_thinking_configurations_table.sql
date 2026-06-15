-- Migration: Create agent_extended_thinking_configurations table
-- This table stores admin-selected extended thinking configurations for each agent/tile
-- Allows admins to lock extended thinking settings for specific agents

CREATE TABLE IF NOT EXISTS agent_extended_thinking_configurations (
    id SERIAL PRIMARY KEY,
    agent_name VARCHAR(255) NOT NULL UNIQUE,
    enable_extended_thinking BOOLEAN NOT NULL DEFAULT FALSE,
    thinking_budget_tokens INTEGER NOT NULL DEFAULT 10000,
    locked_by VARCHAR(255) NOT NULL,
    locked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT check_extended_thinking_agent_name_valid CHECK (agent_name IN (
        'insights_generation',
        'rca', 
        'geo_poi',
        'finsight',
        'country_insights',
        'statsig'
    )),
    CONSTRAINT check_thinking_budget_tokens_valid CHECK (thinking_budget_tokens > 0 AND thinking_budget_tokens <= 50000)
);

-- Index for fast lookups by agent name
CREATE UNIQUE INDEX IF NOT EXISTS idx_agent_extended_thinking_config_agent_name 
ON agent_extended_thinking_configurations(agent_name);

-- Index for audit queries by admin user
CREATE INDEX IF NOT EXISTS idx_agent_extended_thinking_config_locked_by 
ON agent_extended_thinking_configurations(locked_by);

-- Index for time-based queries
CREATE INDEX IF NOT EXISTS idx_agent_extended_thinking_config_locked_at 
ON agent_extended_thinking_configurations(locked_at);

-- Comments for documentation
COMMENT ON TABLE agent_extended_thinking_configurations IS 'Admin-selected extended thinking configurations for each agent/tile';
COMMENT ON COLUMN agent_extended_thinking_configurations.agent_name IS 'Name of the agent (tile) this configuration applies to';
COMMENT ON COLUMN agent_extended_thinking_configurations.enable_extended_thinking IS 'Whether extended thinking is enabled for this agent';
COMMENT ON COLUMN agent_extended_thinking_configurations.thinking_budget_tokens IS 'Token budget for extended thinking (1-50000)';
COMMENT ON COLUMN agent_extended_thinking_configurations.locked_by IS 'Username of admin who configured this setting';
COMMENT ON COLUMN agent_extended_thinking_configurations.locked_at IS 'Timestamp when extended thinking was locked';
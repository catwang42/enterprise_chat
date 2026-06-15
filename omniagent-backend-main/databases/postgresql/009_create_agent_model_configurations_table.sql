-- Migration: Create agent_model_configurations table
-- This table stores admin-selected model configurations for each agent/tile
-- Allows admins to lock model selections for specific agents

CREATE TABLE IF NOT EXISTS agent_model_configurations (
    id SERIAL PRIMARY KEY,
    agent_name VARCHAR(255) NOT NULL UNIQUE,
    model_provider VARCHAR(50) NOT NULL,
    model_name VARCHAR(255) NOT NULL,
    model_id VARCHAR(255) NOT NULL,
    locked_by VARCHAR(255) NOT NULL,
    locked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT check_agent_name_valid CHECK (agent_name IN (
        'insights_generation',
        'rca', 
        'geo_poi',
        'finsight',
        'country_insights',
        'statsig'
    )),
    CONSTRAINT check_model_provider_valid CHECK (model_provider IN (
        'openai',
        'anthropic',
        'google',
        'azure_ai'
    ))
);

-- Index for fast lookups by agent name
CREATE UNIQUE INDEX IF NOT EXISTS idx_agent_model_config_agent_name 
ON agent_model_configurations(agent_name);

-- Index for audit queries by admin user
CREATE INDEX IF NOT EXISTS idx_agent_model_config_locked_by 
ON agent_model_configurations(locked_by);

-- Index for time-based queries
CREATE INDEX IF NOT EXISTS idx_agent_model_config_locked_at 
ON agent_model_configurations(locked_at);

-- Comments for documentation
COMMENT ON TABLE agent_model_configurations IS 'Admin-selected model configurations for each agent/tile';
COMMENT ON COLUMN agent_model_configurations.agent_name IS 'Name of the agent (tile) this configuration applies to';
COMMENT ON COLUMN agent_model_configurations.model_provider IS 'Model provider (openai, anthropic, google, azure_ai)';
COMMENT ON COLUMN agent_model_configurations.model_name IS 'Display name of the model';
COMMENT ON COLUMN agent_model_configurations.model_id IS 'Internal model identifier used in ModelSelector';
COMMENT ON COLUMN agent_model_configurations.locked_by IS 'Username of admin who configured this model';
COMMENT ON COLUMN agent_model_configurations.locked_at IS 'Timestamp when model was locked'; 
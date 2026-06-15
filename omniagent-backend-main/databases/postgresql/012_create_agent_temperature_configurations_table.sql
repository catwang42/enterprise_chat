-- Migration: Create agent_temperature_configurations table
-- This table stores admin-selected temperature configurations for each agent/tile
-- Allows admins to lock temperature settings for specific agents

CREATE TABLE IF NOT EXISTS agent_temperature_configurations (
    id SERIAL PRIMARY KEY,
    agent_name VARCHAR(255) NOT NULL UNIQUE,
    temperature DECIMAL(3,2) NOT NULL DEFAULT 0.0,
    locked_by VARCHAR(255) NOT NULL,
    locked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT check_temperature_agent_name_valid CHECK (agent_name IN (
        'insights_generation',
        'rca', 
        'geo_poi',
        'finsight',
        'country_insights',
        'statsig'
    )),
    CONSTRAINT check_temperature_range_valid CHECK (temperature >= 0.0 AND temperature <= 2.0)
);

-- Index for fast lookups by agent name
CREATE UNIQUE INDEX IF NOT EXISTS idx_agent_temperature_config_agent_name 
ON agent_temperature_configurations(agent_name);

-- Index for audit queries by admin user
CREATE INDEX IF NOT EXISTS idx_agent_temperature_config_locked_by 
ON agent_temperature_configurations(locked_by);

-- Index for time-based queries
CREATE INDEX IF NOT EXISTS idx_agent_temperature_config_locked_at 
ON agent_temperature_configurations(locked_at);

-- Comments for documentation
COMMENT ON TABLE agent_temperature_configurations IS 'Admin-selected temperature configurations for each agent/tile';
COMMENT ON COLUMN agent_temperature_configurations.agent_name IS 'Name of the agent (tile) this configuration applies to';
COMMENT ON COLUMN agent_temperature_configurations.temperature IS 'Temperature value for the model (0.0-2.0, where 0.0 is deterministic and 2.0 is very creative)';
COMMENT ON COLUMN agent_temperature_configurations.locked_by IS 'Username of admin who configured this temperature';
COMMENT ON COLUMN agent_temperature_configurations.locked_at IS 'Timestamp when temperature was locked';


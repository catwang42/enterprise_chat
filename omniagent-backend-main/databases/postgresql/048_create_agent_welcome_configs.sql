-- Migration 048: Create agent_welcome_configs table
-- Phase 4 of Agent Type to Database Migration
-- Stores welcome screen configuration for each agent

CREATE TABLE IF NOT EXISTS agent_welcome_configs (
    id SERIAL PRIMARY KEY,
    agent_name VARCHAR(100) UNIQUE NOT NULL,
    long_description TEXT,
    layout_variant VARCHAR(20) DEFAULT 'grid',
    sample_prompts_title VARCHAR(255),
    custom_section_description TEXT,
    custom_section_button_label VARCHAR(255),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Create index for efficient lookups
CREATE INDEX IF NOT EXISTS idx_agent_welcome_configs_agent_name ON agent_welcome_configs(agent_name);

-- Add comment for documentation
COMMENT ON TABLE agent_welcome_configs IS 'Welcome screen configuration for agents - Phase 4 of AgentType to database migration';
COMMENT ON COLUMN agent_welcome_configs.layout_variant IS 'Layout style: grid (default) or centered';
COMMENT ON COLUMN agent_welcome_configs.sample_prompts_title IS 'Custom title for sample prompts section (defaults to standard if NULL)';
COMMENT ON COLUMN agent_welcome_configs.custom_section_description IS 'Description for custom section (only insights_generation uses this)';
COMMENT ON COLUMN agent_welcome_configs.custom_section_button_label IS 'Button label for custom section (only insights_generation uses this)';

-- Migration 049: Create agent_sample_prompts table
-- Phase 4 of Agent Type to Database Migration
-- Stores welcome screen sample prompts for each agent

CREATE TABLE IF NOT EXISTS agent_sample_prompts (
    id SERIAL PRIMARY KEY,
    agent_name VARCHAR(100) NOT NULL,
    display_order INTEGER NOT NULL DEFAULT 0,
    icon VARCHAR(50) NOT NULL,
    text TEXT NOT NULL,
    description TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Create indexes for efficient lookups
CREATE INDEX IF NOT EXISTS idx_agent_sample_prompts_agent_name ON agent_sample_prompts(agent_name);
CREATE INDEX IF NOT EXISTS idx_agent_sample_prompts_display_order ON agent_sample_prompts(agent_name, display_order);

-- Add comment for documentation
COMMENT ON TABLE agent_sample_prompts IS 'Welcome screen sample prompts for agents - Phase 4 of AgentType to database migration';
COMMENT ON COLUMN agent_sample_prompts.display_order IS 'Order in which to display the prompt (1-based)';
COMMENT ON COLUMN agent_sample_prompts.icon IS 'Emoji icon for the prompt (e.g., 📊)';
COMMENT ON COLUMN agent_sample_prompts.text IS 'The prompt text shown to users';
COMMENT ON COLUMN agent_sample_prompts.description IS 'Description explaining what the prompt does';

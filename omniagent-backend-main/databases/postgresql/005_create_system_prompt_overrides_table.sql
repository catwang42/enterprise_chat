-- Migration: Create system prompt overrides table
-- Purpose: Store user customizations of system prompts in database for production deployment
-- This ensures overrides persist across container restarts and are shared across instances

CREATE TABLE IF NOT EXISTS system_prompt_overrides (
    id SERIAL PRIMARY KEY,
    agent_name VARCHAR(100) NOT NULL,
    content TEXT NOT NULL,
    created_by VARCHAR(255) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_by VARCHAR(255) NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    
    -- Ensure only one override per agent
    CONSTRAINT unique_agent_override UNIQUE (agent_name)
);

-- Index for fast lookups
CREATE INDEX IF NOT EXISTS idx_system_prompt_overrides_agent_name ON system_prompt_overrides(agent_name);

-- Index for audit tracking
CREATE INDEX IF NOT EXISTS idx_system_prompt_overrides_created_by ON system_prompt_overrides(created_by);
CREATE INDEX IF NOT EXISTS idx_system_prompt_overrides_updated_at ON system_prompt_overrides(updated_at);

-- Add trigger to automatically update the updated_at timestamp
CREATE OR REPLACE FUNCTION update_system_prompt_overrides_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE TRIGGER update_system_prompt_overrides_updated_at
    BEFORE UPDATE ON system_prompt_overrides
    FOR EACH ROW
    EXECUTE FUNCTION update_system_prompt_overrides_updated_at();
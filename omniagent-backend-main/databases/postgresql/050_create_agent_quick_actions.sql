-- Migration 050: Create agent_quick_actions table
-- Phase 4 of Agent Type to Database Migration
-- Stores quick action buttons for each agent's welcome screen

CREATE TABLE IF NOT EXISTS agent_quick_actions (
    id SERIAL PRIMARY KEY,
    agent_name VARCHAR(100) NOT NULL,
    display_order INTEGER NOT NULL DEFAULT 0,
    icon VARCHAR(50),
    icon_image VARCHAR(500),
    label VARCHAR(255) NOT NULL,
    action TEXT NOT NULL,
    action_type VARCHAR(20) NOT NULL DEFAULT 'prefill',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Create indexes for efficient lookups
CREATE INDEX IF NOT EXISTS idx_agent_quick_actions_agent_name ON agent_quick_actions(agent_name);
CREATE INDEX IF NOT EXISTS idx_agent_quick_actions_display_order ON agent_quick_actions(agent_name, display_order);

-- Add comment for documentation
COMMENT ON TABLE agent_quick_actions IS 'Quick action buttons for agent welcome screens - Phase 4 of AgentType to database migration';
COMMENT ON COLUMN agent_quick_actions.display_order IS 'Order in which to display the action (1-based)';
COMMENT ON COLUMN agent_quick_actions.icon IS 'Emoji icon for the action (e.g., 📊)';
COMMENT ON COLUMN agent_quick_actions.icon_image IS 'Path to icon image (used instead of emoji icon, e.g., /images/glean_icon.png)';
COMMENT ON COLUMN agent_quick_actions.label IS 'Button label text';
COMMENT ON COLUMN agent_quick_actions.action IS 'Action text (prefill text or URL depending on action_type)';
COMMENT ON COLUMN agent_quick_actions.action_type IS 'Type of action: prefill (default), file_upload, external_link, or glean_connect';

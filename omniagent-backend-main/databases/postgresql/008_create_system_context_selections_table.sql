-- Create table for tracking system context file selections
CREATE TABLE system_context_file_selections (
    id BIGSERIAL,
    agent_name VARCHAR(255) NOT NULL,
    filename VARCHAR(255) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT true,
    updated_by VARCHAR(255),
    created_at TIMESTAMP NOT NULL DEFAULT now(),
    updated_at TIMESTAMP NOT NULL DEFAULT now(),
    
    -- Primary key constraint
    PRIMARY KEY (id),
    
    -- Ensure one record per agent-file combination
    CONSTRAINT uk_system_context_file_selections_agent_filename UNIQUE(agent_name, filename)
);

-- Add indexes for fast lookups
CREATE INDEX index_system_context_file_selections_agent_active 
ON system_context_file_selections(agent_name, is_active);

CREATE INDEX index_system_context_file_selections_created_at 
ON system_context_file_selections(created_at);

CREATE INDEX index_system_context_file_selections_updated_at 
ON system_context_file_selections(updated_at); 
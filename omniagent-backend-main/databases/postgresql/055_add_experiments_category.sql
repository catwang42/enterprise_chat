-- Migration 055: Add 'experiments' category to Statsig and Expedite
-- Groups these two experiment-related omniagent under a new "Experiments" tab

UPDATE agent_type_definitions SET
    categories = '["all", "experiments"]'::jsonb,
    updated_at = CURRENT_TIMESTAMP
WHERE agent_name = 'statsig';

UPDATE agent_type_definitions SET
    categories = '["all", "experiments"]'::jsonb,
    updated_at = CURRENT_TIMESTAMP
WHERE agent_name = 'expedite';

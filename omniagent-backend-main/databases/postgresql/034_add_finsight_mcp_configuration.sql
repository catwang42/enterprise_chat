-- Rename legacy experiment_deepdive config
UPDATE agent_mcp_configurations
   SET agent_name = 'finsight',
       mcp_servers = '["grab-data","hubble","midas","superset","medallion","glean"]'::jsonb,
       mcp_servers_default = '["grab-data","hubble","midas","superset","medallion","glean"]'::jsonb,
       updated_at = CURRENT_TIMESTAMP
   WHERE agent_name = 'experiment_deepdive';
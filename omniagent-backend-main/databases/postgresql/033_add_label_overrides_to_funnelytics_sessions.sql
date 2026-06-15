-- Migration: Add label_overrides column to funnelytics_sessions table
-- This column stores custom node/step labels for D3 visualizations (e.g., {"node_0": "Custom Name"})

ALTER TABLE funnelytics_sessions
ADD COLUMN IF NOT EXISTS label_overrides JSONB DEFAULT NULL;

-- Add comment for documentation
COMMENT ON COLUMN funnelytics_sessions.label_overrides IS 'Custom node/step labels for D3 visualizations, format: {"node_id": "Custom Label", ...}';


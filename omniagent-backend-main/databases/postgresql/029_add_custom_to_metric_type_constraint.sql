-- Migration: Update metric_type constraint to allow 'custom' value
-- This enables custom metric expressions in Funnelytics

-- Drop the old CHECK constraint
ALTER TABLE funnelytics_sessions 
DROP CONSTRAINT IF EXISTS funnelytics_sessions_metric_type_check;

-- Add new CHECK constraint with 'custom' included
ALTER TABLE funnelytics_sessions
ADD CONSTRAINT funnelytics_sessions_metric_type_check 
CHECK (metric_type IN ('users', 'sessions', 'custom'));


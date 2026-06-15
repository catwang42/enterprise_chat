-- Migration: Add trend_line_results column to funnelytics_sessions table
-- This stores cached trend line query results so users can resume and view them without re-running
-- Also enables trend line visualization on shared analysis pages

ALTER TABLE funnelytics_sessions
ADD COLUMN IF NOT EXISTS trend_line_results JSONB NULL;

-- Comment for documentation
COMMENT ON COLUMN funnelytics_sessions.trend_line_results IS 'Cached trend line query results for conversion rate over time visualization';


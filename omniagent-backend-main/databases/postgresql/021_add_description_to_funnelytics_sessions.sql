-- Add description column to funnelytics_sessions table
-- This allows users to add descriptive text to their published funnels

ALTER TABLE funnelytics_sessions
ADD COLUMN IF NOT EXISTS description TEXT;

-- Add index for better search performance
CREATE INDEX IF NOT EXISTS idx_funnelytics_sessions_description ON funnelytics_sessions USING gin(to_tsvector('english', COALESCE(description, '')));


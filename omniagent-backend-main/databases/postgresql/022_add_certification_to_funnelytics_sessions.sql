-- Add certification fields to funnelytics_sessions table
-- Allows funnels to be certified with PM, Design, and PA PICs

ALTER TABLE funnelytics_sessions
ADD COLUMN IF NOT EXISTS is_certified BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE funnelytics_sessions
ADD COLUMN IF NOT EXISTS certified_at TIMESTAMP NULL;

ALTER TABLE funnelytics_sessions
ADD COLUMN IF NOT EXISTS certified_by VARCHAR NULL;

ALTER TABLE funnelytics_sessions
ADD COLUMN IF NOT EXISTS pm_pic VARCHAR NULL;

ALTER TABLE funnelytics_sessions
ADD COLUMN IF NOT EXISTS design_pic VARCHAR NULL;

ALTER TABLE funnelytics_sessions
ADD COLUMN IF NOT EXISTS pa_pic VARCHAR NULL;

-- Add index for better query performance when filtering certified funnels
CREATE INDEX IF NOT EXISTS index_funnelytics_sessions_is_certified ON funnelytics_sessions(is_certified);
CREATE INDEX IF NOT EXISTS index_funnelytics_sessions_certified_at ON funnelytics_sessions(certified_at);


-- Migration 069: Add multiple Midas URLs support
-- Supports fetching data from BOTH primary and secondary Midas sources
-- Uses existing TopxSuccessMetricsHistory for audit trail (SCD pattern)

BEGIN;

-- Add columns to top40_metrics for multiple URLs and independent data fetch
ALTER TABLE top40_metrics
ADD COLUMN IF NOT EXISTS midas_secondary_url VARCHAR(2048) NULL,
ADD COLUMN IF NOT EXISTS midas_secondary_metric_id VARCHAR(255) NULL,
ADD COLUMN IF NOT EXISTS midas_dimensions_per_url JSONB NULL,
ADD COLUMN IF NOT EXISTS allow_multiple_midas_urls BOOLEAN NOT NULL DEFAULT FALSE;

-- Indexes for faster lookups
CREATE INDEX IF NOT EXISTS index_allow_multiple_midas ON top40_metrics(allow_multiple_midas_urls);
CREATE INDEX IF NOT EXISTS index_midas_secondary_metric_id ON top40_metrics(midas_secondary_metric_id);

COMMIT;

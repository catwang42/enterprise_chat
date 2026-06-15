-- Migration 070: Add dimension_actuals_per_url for per-URL dimension values
-- Supports storing dimension actuals from both primary and secondary Midas sources
-- Used by multiple Midas URLs feature to return values per URL in API response

BEGIN;

-- Add column to top40_success_metrics to store per-URL dimension actuals
ALTER TABLE top40_success_metrics
ADD COLUMN IF NOT EXISTS dimension_actuals_per_url JSONB NULL;
-- Example structure: {"primary": [...], "secondary": [...]}
-- Each is a list of {label, rawValue, formatted} objects from Midas API

-- Create index for queries filtering by presence of per-URL dimensions
CREATE INDEX IF NOT EXISTS index_dimension_actuals_per_url ON top40_success_metrics(dimension_actuals_per_url) WHERE dimension_actuals_per_url IS NOT NULL;

COMMIT;

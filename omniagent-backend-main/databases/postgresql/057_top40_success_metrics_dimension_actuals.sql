-- Migration 057: Add dimension_actuals to top40_success_metrics
--
-- Stores per-dimension numeric + formatted values for Path A (multi-dimension)
-- Midas metrics.  NULL for all single-URL (Path B) metrics — no impact on
-- existing data or behaviour.
--
-- Shape stored per row:
--   [{"label": "PAX Food", "rawValue": 13.72, "formatted": "13.72"}, ...]
--
-- Enables the frontend to compute Month-over-Month delta per dimension line
-- by matching labels across consecutive periods.

ALTER TABLE top40_success_metrics
    ADD COLUMN IF NOT EXISTS dimension_actuals JSONB;

COMMENT ON COLUMN top40_success_metrics.dimension_actuals IS
    'Path A (multi-dimension) metrics only. '
    'Array of {label, rawValue, formatted} — one entry per dimension item, '
    'ordered by displayOrder. NULL for single-URL Path B metrics.';

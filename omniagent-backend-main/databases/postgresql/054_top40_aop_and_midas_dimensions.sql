-- Migration 048: TopX Feature additions
--   1. midas_dimensions JSONB on top40_metrics for multi-dimensional Midas metrics
--   2. is_aop_initiative BOOLEAN + aop_verticals TEXT[] on top40_initiatives

-- Feature 1: per-dimension Midas URL list
ALTER TABLE top40_metrics
    ADD COLUMN IF NOT EXISTS midas_dimensions JSONB DEFAULT NULL;

COMMENT ON COLUMN top40_metrics.midas_dimensions IS
    'When non-null, overrides midas_metric_url during refresh. '
    'Array of {label, midasUrl, displayOrder}.';

-- Feature 2: explicit AOP flags
ALTER TABLE top40_initiatives
    ADD COLUMN IF NOT EXISTS is_aop_initiative BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS aop_verticals     TEXT[]  NOT NULL DEFAULT '{}';

COMMENT ON COLUMN top40_initiatives.is_aop_initiative IS
    'True when this initiative contributes to the 2026 Annual Operating Plan.';

COMMENT ON COLUMN top40_initiatives.aop_verticals IS
    'Which AOP verticals this initiative impacts, e.g. {food, mobility, fintech}.';

-- Migration: Update visualization_type check constraint to include 'trend_line'
-- The original constraint (013) only allowed: sankey, funnel, side_by_side
-- Trend line visualization was added later but the constraint was never updated,
-- causing CheckViolation when publishing a funnel viewed as a trend line chart.

ALTER TABLE funnelytics_sessions
DROP CONSTRAINT IF EXISTS funnelytics_sessions_visualization_type_check;

ALTER TABLE funnelytics_sessions
ADD CONSTRAINT funnelytics_sessions_visualization_type_check
CHECK (visualization_type IN ('sankey', 'funnel', 'side_by_side', 'trend_line'));

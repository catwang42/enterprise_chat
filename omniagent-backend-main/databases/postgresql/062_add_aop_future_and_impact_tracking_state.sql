-- Migration 062: Multi-year AOP support and impact tracking state
-- Date: 2026-03-26
-- Purpose: Support multi-year AOP tracking (2027 onwards) and initiative lifecycle state management

-- Add future years AOP flag (2027 onwards)
ALTER TABLE top40_initiatives
    ADD COLUMN IF NOT EXISTS is_aop_future BOOLEAN NOT NULL DEFAULT FALSE;

-- Add impact tracking state with CHECK constraint
ALTER TABLE top40_initiatives
    ADD COLUMN IF NOT EXISTS impact_tracking_state VARCHAR(20) NOT NULL DEFAULT 'Active'
    CHECK (impact_tracking_state IN ('Active', 'Discontinued', 'Hold'));

-- Add documentation
COMMENT ON COLUMN top40_initiatives.is_aop_future IS
    'True when this initiative contributes to future years AOP (2027 onwards). Independent of current year flag.';

COMMENT ON COLUMN top40_initiatives.impact_tracking_state IS
    'Lifecycle state: Active (default), Discontinued (cancelled), or Hold (paused).';

-- Performance indexes
CREATE INDEX IF NOT EXISTS index_top40_initiatives_tracking_state
    ON top40_initiatives(impact_tracking_state);

CREATE INDEX IF NOT EXISTS index_top40_initiatives_aop_flags
    ON top40_initiatives(is_aop_initiative, is_aop_future)
    WHERE is_aop_initiative = TRUE OR is_aop_future = TRUE;

-- Migration 073: Replace boolean AOP flags with tri-state enum columns
-- Date: 2026-04-09
-- Purpose: Replace is_aop_initiative and is_aop_future booleans with
--          aop_impact / aop_future_impact VARCHAR columns supporting
--          'AOP Critical', 'AOP Relevant', 'No AOP Impact', or NULL.
--
-- Migration rules (confirmed with stakeholders):
--   is_aop_initiative = TRUE  → aop_impact = 'AOP Critical'
--   is_aop_initiative = FALSE → aop_impact = 'No AOP Impact'
--   is_aop_future = TRUE      → aop_future_impact = 'AOP Critical'
--   is_aop_future = FALSE     → aop_future_impact = 'No AOP Impact'
--
-- The old boolean columns are retained for now and will be dropped in a
-- follow-up migration after all consumers are confirmed migrated.

-- Step 1: Add new columns (nullable so migration can populate them)
ALTER TABLE top40_initiatives
    ADD COLUMN IF NOT EXISTS aop_impact VARCHAR(20)
        CHECK (aop_impact IN ('AOP Critical', 'AOP Relevant', 'No AOP Impact')),
    ADD COLUMN IF NOT EXISTS aop_future_impact VARCHAR(20)
        CHECK (aop_future_impact IN ('AOP Critical', 'AOP Relevant', 'No AOP Impact'));

-- Step 2: Add index for common AOP filter queries
CREATE INDEX IF NOT EXISTS index_top40_initiatives_aop_impact
    ON top40_initiatives(aop_impact)
    WHERE aop_impact IS NOT NULL;

CREATE INDEX IF NOT EXISTS index_top40_initiatives_aop_future_impact
    ON top40_initiatives(aop_future_impact)
    WHERE aop_future_impact IS NOT NULL;

-- Step 4: Documentation
COMMENT ON COLUMN top40_initiatives.aop_impact IS
    'AOP classification for current year (2026): AOP Critical, AOP Relevant, or No AOP Impact. '
    'Replaces is_aop_initiative boolean (migration 073).';

COMMENT ON COLUMN top40_initiatives.aop_future_impact IS
    'AOP classification for future years (2027+): AOP Critical, AOP Relevant, or No AOP Impact. '
    'Replaces is_aop_future boolean (migration 073).';

-- Note: is_aop_initiative and is_aop_future boolean columns are intentionally
-- retained in this migration for backward compatibility. Drop them in a
-- follow-up migration after production is confirmed stable.

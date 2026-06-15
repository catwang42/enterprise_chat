-- Migration: Create Top40 Reporting Cycles table
-- Description: Enables multi-cycle (H1/H2) reporting for the Top40 Impact Scorecard
-- Created: 2026-03-05

-- +migrate Up

CREATE TABLE top40_reporting_cycles (
  id                    SERIAL       PRIMARY KEY,
  name                  VARCHAR(50)  NOT NULL,
  half                  VARCHAR(2)   NOT NULL   CHECK (half IN ('H1', 'H2')),
  year                  SMALLINT     NOT NULL,
  start_month           CHAR(7)      NOT NULL,  -- 'YYYY-MM'
  end_month             CHAR(7)      NOT NULL,  -- 'YYYY-MM'
  baseline_month        CHAR(7)      NOT NULL,  -- 'YYYY-MM'
  baseline_label        VARCHAR(50)  NOT NULL,  -- e.g. 'BASELINE DEC 2025'
  target_label          VARCHAR(50)  NOT NULL,  -- e.g. 'H1 2026 TARGETS'
  current_period        CHAR(7)      NOT NULL,  -- 'YYYY-MM', advances each month
  is_active             BOOLEAN      NOT NULL DEFAULT false,
  created_by            VARCHAR(100),
  created_at            TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
  updated_at            TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- Only one cycle can be active at a time
CREATE UNIQUE INDEX index_top40_reporting_cycles_active
  ON top40_reporting_cycles (is_active)
  WHERE is_active = true;

COMMENT ON TABLE top40_reporting_cycles IS 'H1/H2 reporting cycles for the Top40 Impact Scorecard';
COMMENT ON COLUMN top40_reporting_cycles.current_period IS 'The in-progress month for this cycle; advanced by cron on the 28th';


-- +migrate Down

DROP TABLE IF EXISTS top40_reporting_cycles;

-- Migration: Add Top40 success metrics (period-based values), extend existing tables, and create snapshot table
-- Description: Supports multi-period actuals tracking and biweekly/monthly snapshots
-- Depends on: 046_top40_reporting_cycles.sql
-- Note: Foreign key constraints are omitted per RDS DDL policy; referential integrity
--       is enforced at the application layer.
-- Created: 2026-03-05

-- +migrate Up

-- ── Extend top40_metrics with metric-definition-level columns ────────────────

ALTER TABLE top40_metrics
  ADD COLUMN IF NOT EXISTS reporting_cycle_id  INT,
  ADD COLUMN IF NOT EXISTS aggregation_type    VARCHAR(20) DEFAULT 'latest'
    CHECK (aggregation_type IN ('latest', 'cumulative_sum', 'average')),
  ADD COLUMN IF NOT EXISTS has_midas_metric    BOOLEAN NOT NULL DEFAULT true,
  ADD COLUMN IF NOT EXISTS unit_type           VARCHAR(20)
    CHECK (unit_type IN ('number', 'percentage', 'currency', 'duration', 'text'));

COMMENT ON COLUMN top40_metrics.aggregation_type IS 'How monthly values roll up: latest, cumulative_sum, or average';
COMMENT ON COLUMN top40_metrics.has_midas_metric IS 'Whether this metric has a live Midas data source';
COMMENT ON COLUMN top40_metrics.unit_type IS 'Display unit for the metric value';

-- ── Extend top40_initiatives with reporting cycle reference ──────────────────

ALTER TABLE top40_initiatives
  ADD COLUMN IF NOT EXISTS reporting_cycle_id  INT;

-- Note: impact_health_flag and impact_summary are already nullable in the current schema
-- (no NOT NULL constraint was applied in migration 044). The spec calls for DROP NOT NULL
-- to support monthly reset; this is already satisfied.

-- ── Create top40_success_metrics: period-based actual/expected values ────────

CREATE TABLE top40_success_metrics (
  id                  BIGSERIAL    NOT NULL,
  initiative_id       BIGINT       NOT NULL,
  metric_id           BIGINT       NOT NULL,
  reporting_cycle_id  INT          NOT NULL,
  period              CHAR(7)      NOT NULL,   -- 'YYYY-MM'
  actual_value        NUMERIC(20, 6),
  expected_value      NUMERIC(20, 6),
  actual_formatted    TEXT,                    -- human-readable, e.g. "1.85%"
  expected_formatted  TEXT,
  source              VARCHAR(10)  DEFAULT 'manual'
    CHECK (source IN ('midas', 'manual')),
  created_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
  updated_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
  PRIMARY KEY (id),
  CONSTRAINT uq_metric_period UNIQUE (initiative_id, metric_id, period)
);

CREATE INDEX idx_top40_success_metrics_initiative ON top40_success_metrics(initiative_id);
CREATE INDEX idx_top40_success_metrics_metric     ON top40_success_metrics(metric_id);
CREATE INDEX idx_top40_success_metrics_cycle      ON top40_success_metrics(reporting_cycle_id);
CREATE INDEX idx_top40_success_metrics_period     ON top40_success_metrics(reporting_cycle_id, period);

COMMENT ON TABLE top40_success_metrics IS 'Period-based (YYYY-MM) actual and expected values for each Top40 success metric';

-- ── Create top40_metrics_snapshot: point-in-time snapshots ──────────────────

CREATE TABLE top40_metrics_snapshot (
  id                  SERIAL       NOT NULL,
  reporting_cycle_id  INT          NOT NULL,
  snapshot_type       VARCHAR(20)  NOT NULL
    CHECK (snapshot_type IN ('biweekly_2nd', 'biweekly_16th', 'monthly_28th', 'manual')),
  snapshot_date       DATE         NOT NULL DEFAULT CURRENT_DATE,
  taken_by            VARCHAR(100),           -- NULL for cron, username for manual
  data                JSONB        NOT NULL,  -- full state: initiatives + metrics
  created_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
  PRIMARY KEY (id)
);

CREATE INDEX idx_top40_metrics_snapshot_cycle ON top40_metrics_snapshot(reporting_cycle_id);
CREATE INDEX idx_top40_metrics_snapshot_date  ON top40_metrics_snapshot(snapshot_date);
CREATE INDEX idx_top40_metrics_snapshot_type  ON top40_metrics_snapshot(reporting_cycle_id, snapshot_type);

COMMENT ON TABLE top40_metrics_snapshot IS 'Biweekly and monthly point-in-time snapshots of Top40 initiative and metric data; used for MoM reporting';


-- +migrate Down

DROP TABLE IF EXISTS top40_metrics_snapshot;
DROP TABLE IF EXISTS top40_success_metrics;

ALTER TABLE top40_initiatives
  DROP COLUMN IF EXISTS reporting_cycle_id;

ALTER TABLE top40_metrics
  DROP COLUMN IF EXISTS unit_type,
  DROP COLUMN IF EXISTS has_midas_metric,
  DROP COLUMN IF EXISTS aggregation_type,
  DROP COLUMN IF EXISTS reporting_cycle_id;

-- Migration 064: Create audit trail history tables for TopX scorecard
-- Date: 2026-03-27
-- Purpose: SCD Type 2 audit trail to track changes to 5 critical fields
-- Fields tracked:
--   1. Impact Health Flag (top40_initiatives.impact_health_flag)
--   2. Success Metric Name (top40_success_metrics.name)
--   3. Baseline (top40_success_metrics.baseline)
--   4. Target (top40_success_metrics.target)
--   5. Midas URL (top40_success_metrics.midas_metric_url)
--   6. Manual Actuals (top40_success_metrics.actual_value, actual_formatted - period-based)

-- History Table 1: Initiative-level field changes
CREATE TABLE IF NOT EXISTS topx_initiatives_history (
    history_id SERIAL PRIMARY KEY,
    initiative_id INT NOT NULL REFERENCES top40_initiatives(id) ON DELETE CASCADE,
    field_name VARCHAR(100) NOT NULL,
    old_value TEXT,
    new_value TEXT,
    changed_by VARCHAR(255) NOT NULL,  -- Username from JWT
    changed_at TIMESTAMP NOT NULL DEFAULT NOW(),
    source VARCHAR(50) DEFAULT 'manual',  -- 'manual', 'midas', 'import', 'automated'

    CONSTRAINT chk_topx_initiatives_history_source
        CHECK (source IN ('manual', 'midas', 'import', 'automated'))
);

-- History Table 2: Metric-level attribute changes
CREATE TABLE IF NOT EXISTS topx_success_metrics_history (
    history_id SERIAL PRIMARY KEY,
    metric_id INT NOT NULL REFERENCES top40_success_metrics(id) ON DELETE CASCADE,
    initiative_id INT NOT NULL,  -- Denormalized for cross-table queries
    field_name VARCHAR(100) NOT NULL,
    old_value TEXT,
    new_value TEXT,
    changed_by VARCHAR(255) NOT NULL,
    changed_at TIMESTAMP NOT NULL DEFAULT NOW(),
    source VARCHAR(50) DEFAULT 'manual',

    CONSTRAINT chk_topx_metrics_history_source
        CHECK (source IN ('manual', 'midas', 'import', 'automated'))
);

-- History Table 3: Period-specific actuals changes
-- Note: Actuals are stored in top40_success_metrics as period-based rows
CREATE TABLE IF NOT EXISTS topx_success_metrics_actuals_history (
    history_id SERIAL PRIMARY KEY,
    metric_id INT NOT NULL REFERENCES top40_success_metrics(id) ON DELETE CASCADE,
    initiative_id INT NOT NULL,  -- Denormalized
    period VARCHAR(7) NOT NULL,  -- 'YYYY-MM' format
    field_name VARCHAR(100) NOT NULL,  -- 'actual_value' or 'actual_formatted'
    old_value TEXT,
    new_value TEXT,
    changed_by VARCHAR(255) NOT NULL,
    changed_at TIMESTAMP NOT NULL DEFAULT NOW(),
    source VARCHAR(50) DEFAULT 'manual',

    CONSTRAINT chk_topx_actuals_history_source
        CHECK (source IN ('manual', 'midas', 'import', 'automated'))
);

-- Performance Indexes for fast history retrieval
-- Initiative history indexes
CREATE INDEX IF NOT EXISTS index_topx_initiatives_history_lookup
    ON topx_initiatives_history(initiative_id, changed_at DESC);

CREATE INDEX IF NOT EXISTS index_topx_initiatives_history_field
    ON topx_initiatives_history(initiative_id, field_name, changed_at DESC);

CREATE INDEX IF NOT EXISTS index_topx_initiatives_history_user
    ON topx_initiatives_history(changed_by, changed_at DESC);

-- Metric history indexes
CREATE INDEX IF NOT EXISTS index_topx_metrics_history_lookup
    ON topx_success_metrics_history(metric_id, changed_at DESC);

CREATE INDEX IF NOT EXISTS index_topx_metrics_history_field
    ON topx_success_metrics_history(metric_id, field_name, changed_at DESC);

CREATE INDEX IF NOT EXISTS index_topx_metrics_history_initiative
    ON topx_success_metrics_history(initiative_id, changed_at DESC);

-- Actuals history indexes
CREATE INDEX IF NOT EXISTS index_topx_actuals_history_lookup
    ON topx_success_metrics_actuals_history(metric_id, period, changed_at DESC);

CREATE INDEX IF NOT EXISTS index_topx_actuals_history_period
    ON topx_success_metrics_actuals_history(period, changed_at DESC);

CREATE INDEX IF NOT EXISTS index_topx_actuals_history_initiative
    ON topx_success_metrics_actuals_history(initiative_id, changed_at DESC);

-- Documentation
COMMENT ON TABLE topx_initiatives_history IS
    'Audit trail for initiative-level field changes (e.g., impact_health_flag)';

COMMENT ON TABLE topx_success_metrics_history IS
    'Audit trail for metric attribute changes (name, baseline, target, midas_metric_url)';

COMMENT ON TABLE topx_success_metrics_actuals_history IS
    'Audit trail for period-specific manual actuals updates (actual_value, actual_formatted)';

COMMENT ON COLUMN topx_initiatives_history.changed_by IS
    'Username (not email) captured from get_current_user_info()';

COMMENT ON COLUMN topx_initiatives_history.source IS
    'Update source: manual (user edit), midas (automated refresh), import (bulk upload), automated (system)';

COMMENT ON COLUMN topx_initiatives_history.old_value IS
    'Previous value as string; NULL stored as actual NULL (not string "NULL")';

COMMENT ON COLUMN topx_initiatives_history.new_value IS
    'New value as string; NULL stored as actual NULL (not string "NULL")';

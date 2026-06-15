-- Veritas: user-level validation run metrics

-- +migrate Up
CREATE TABLE IF NOT EXISTS veritas_validation_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(255) NOT NULL,
    report_name VARCHAR(500) NOT NULL DEFAULT '',

    -- Source file metadata
    source_a_file_name VARCHAR(500) NOT NULL DEFAULT '',
    source_b_file_name VARCHAR(500) NOT NULL DEFAULT '',
    source_a_row_count INTEGER NOT NULL DEFAULT 0,
    source_b_row_count INTEGER NOT NULL DEFAULT 0,
    source_a_file_size BIGINT NOT NULL DEFAULT 0,  -- bytes
    source_b_file_size BIGINT NOT NULL DEFAULT 0,  -- bytes

    -- Reconciliation config
    column_mapping_count INTEGER NOT NULL DEFAULT 0,
    tolerance DOUBLE PRECISION,
    standardize_keys BOOLEAN NOT NULL DEFAULT FALSE,
    standardize_dates BOOLEAN NOT NULL DEFAULT FALSE,

    -- Result summary
    total_rows_a INTEGER NOT NULL DEFAULT 0,
    total_rows_b INTEGER NOT NULL DEFAULT 0,
    matched_rows INTEGER NOT NULL DEFAULT 0,
    variance_count INTEGER NOT NULL DEFAULT 0,
    total_variance_amount DOUBLE PRECISION NOT NULL DEFAULT 0,
    missing_in_a INTEGER NOT NULL DEFAULT 0,
    missing_in_b INTEGER NOT NULL DEFAULT 0,
    amount_mismatches INTEGER NOT NULL DEFAULT 0,
    within_tolerance_count INTEGER NOT NULL DEFAULT 0,

    run_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_veritas_runs_user_id ON veritas_validation_runs (user_id);
CREATE INDEX IF NOT EXISTS idx_veritas_runs_run_at ON veritas_validation_runs (run_at DESC);

COMMENT ON TABLE veritas_validation_runs IS 'Per-user validation run metrics for the Veritas reconciliation tool';

-- +migrate Down
-- DROP TABLE IF EXISTS veritas_validation_runs;

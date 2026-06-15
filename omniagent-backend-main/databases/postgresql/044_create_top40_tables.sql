-- Migration: Create Top40 Impact Scorecard Tables
-- Description: Tables for managing Top40 initiatives with Midas metrics integration
-- Created: 2026-02-17

-- Main initiatives table
CREATE TABLE top40_initiatives (
    id BIGSERIAL,
    initiative VARCHAR(500) NOT NULL,
    tf_lead VARCHAR(100),
    spillover VARCHAR(50),
    initiative_phase VARCHAR(100),
    pm VARCHAR(500),
    pa VARCHAR(500),
    impact_health_flag VARCHAR(50) CHECK (
        impact_health_flag IN ('Achieved', 'On Track', 'At Risk', 'Impact WIP', 'Not Launched')
    ),
    impact_summary TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_by VARCHAR(255),
    created_by VARCHAR(255),
    PRIMARY KEY (id)
);

CREATE INDEX index_top40_initiatives_created_at ON top40_initiatives(created_at);
CREATE INDEX index_top40_initiatives_updated_at ON top40_initiatives(updated_at);
CREATE INDEX index_top40_initiatives_tf_lead ON top40_initiatives(tf_lead);
CREATE INDEX index_top40_initiatives_health_flag ON top40_initiatives(impact_health_flag);

-- Metrics table (one-to-many relationship with initiatives)
CREATE TABLE top40_metrics (
    id BIGSERIAL,
    initiative_id BIGINT NOT NULL,
    metric_name VARCHAR(500) NOT NULL,
    baseline VARCHAR(100),
    target VARCHAR(100),
    expected_jan26 VARCHAR(100),
    actuals_jan26 VARCHAR(100),
    midas_metric_url VARCHAR(500),
    midas_metric_id VARCHAR(255),
    display_order INTEGER DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW(),
    PRIMARY KEY (id),
    FOREIGN KEY (initiative_id) REFERENCES top40_initiatives(id) ON DELETE CASCADE
);

CREATE INDEX index_top40_metrics_initiative_id ON top40_metrics(initiative_id);
CREATE INDEX index_top40_metrics_midas_url ON top40_metrics(midas_metric_url);
CREATE INDEX index_top40_metrics_midas_id ON top40_metrics(midas_metric_id);
CREATE INDEX index_top40_metrics_created_at ON top40_metrics(created_at);

-- Comments for documentation
COMMENT ON TABLE top40_initiatives IS 'Top40 Impact Scorecard initiatives with tracking metadata';
COMMENT ON TABLE top40_metrics IS 'Success metrics associated with Top40 initiatives, supporting Midas integration';
COMMENT ON COLUMN top40_metrics.midas_metric_id IS 'Extracted metric ID from Midas URL for faster API lookups';

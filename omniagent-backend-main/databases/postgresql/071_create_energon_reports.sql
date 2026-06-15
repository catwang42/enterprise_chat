-- Migration: Create Energon reports table
-- Purpose: Persistent storage for generated Energon reports with shareable links
-- Doorman ticket: https://console.example.com/doorman/rds/ddl/39521
-- Date: 2026-04-01

-- +migrate Up
CREATE TABLE energon_reports (
    id                                      BIGSERIAL,
    energon_report_id                       VARCHAR(25) NOT NULL,
    user_id                                 VARCHAR NOT NULL,

    country                                 VARCHAR(255) NOT NULL,
    vertical                                VARCHAR(255) NOT NULL,
    product_offering                        VARCHAR(255) NOT NULL,
    analysis_start_date                     VARCHAR(20) NOT NULL,
    analysis_end_date                       VARCHAR(20) NOT NULL,

    report_html                             TEXT NOT NULL,
    report_data                             JSONB NOT NULL,
    llm_usage                               JSONB,

    report_generation_start_timestamp_utc   TIMESTAMP NOT NULL DEFAULT now(),
    report_generation_end_timestamp_utc     TIMESTAMP NOT NULL DEFAULT now(),
    report_generation_status                VARCHAR(10)
                                                CHECK (report_generation_status IN ('success', 'failure', 'cancelled')),

    access_count                            INTEGER NOT NULL DEFAULT 0,
    last_accessed_at                        TIMESTAMP NOT NULL DEFAULT now(),
    created_at                              TIMESTAMP NOT NULL DEFAULT now(),
    updated_at                              TIMESTAMP NOT NULL DEFAULT now(),

    CONSTRAINT pk_energon_reports PRIMARY KEY (id),
    CONSTRAINT uk_energon_reports_energon_report_id UNIQUE (energon_report_id)
);

CREATE INDEX index_energon_reports_energon_report_id ON energon_reports(energon_report_id);
CREATE INDEX index_energon_reports_user_id ON energon_reports(user_id);
CREATE INDEX index_energon_reports_country_vertical ON energon_reports(country, vertical, product_offering);
CREATE INDEX index_energon_reports_created_at ON energon_reports(created_at);
CREATE INDEX index_energon_reports_updated_at ON energon_reports(updated_at);

COMMENT ON TABLE energon_reports IS 'Stores generated Energon reports with shareable links';
COMMENT ON COLUMN energon_reports.energon_report_id IS 'Human-readable ID encoding generation timestamp, e.g. 20260401-153022-a3f9b2c1f';
COMMENT ON COLUMN energon_reports.report_generation_status IS 'success, failure, or cancelled; NULL means generation is still in progress';
COMMENT ON COLUMN energon_reports.report_generation_end_timestamp_utc IS 'Defaults to now() on insert; updated to actual completion time on success or failure';
COMMENT ON COLUMN energon_reports.llm_usage IS 'Token usage breakdown per LLM call, e.g. {"total_input_tokens": 17200, "total_output_tokens": 3800, "breakdown": [...]}';

-- +migrate Down
DROP TABLE IF EXISTS energon_reports;

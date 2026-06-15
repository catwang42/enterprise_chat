-- Migration 081: Create topx_newsletters table + add newsletter/reknew columns to topx_notification_config

-- New table: topx_newsletters
CREATE TABLE IF NOT EXISTS topx_newsletters (
    id                  SERIAL PRIMARY KEY,
    reporting_cycle_id  INTEGER NOT NULL REFERENCES top40_reporting_cycles(id),
    period              VARCHAR(7) NOT NULL,           -- "2026-03"
    status              VARCHAR(20) NOT NULL DEFAULT 'draft',  -- draft | approved | published
    html_content        TEXT,
    sections_json       JSONB,
    announcement_text   TEXT,
    generated_by        VARCHAR(255),
    approved_by         VARCHAR(255),
    published_by        VARCHAR(255),
    slack_channel       VARCHAR(255),
    slack_ts            VARCHAR(50),
    slack_file_id       VARCHAR(50),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS index_topx_newsletters_cycle_id ON topx_newsletters(reporting_cycle_id);
CREATE INDEX IF NOT EXISTS index_topx_newsletters_period   ON topx_newsletters(period);

-- Add newsletter-related columns to topx_notification_config
ALTER TABLE topx_notification_config
    ADD COLUMN IF NOT EXISTS reknew_slack_enabled     BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS newsletter_slack_channel VARCHAR(255);

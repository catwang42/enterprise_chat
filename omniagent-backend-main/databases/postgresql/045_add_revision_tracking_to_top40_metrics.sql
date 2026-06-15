-- Migration: Add revision tracking columns to top40_metrics table
-- Purpose: Track original values and revision timestamps for baseline/target edits
-- Also adds is_live flag to track metrics with live Midas data

-- +migrate Up
ALTER TABLE top40_metrics
ADD COLUMN IF NOT EXISTS original_baseline VARCHAR(255),
ADD COLUMN IF NOT EXISTS original_target VARCHAR(255),
ADD COLUMN IF NOT EXISTS baseline_revised_at TIMESTAMP,
ADD COLUMN IF NOT EXISTS target_revised_at TIMESTAMP,
ADD COLUMN IF NOT EXISTS baseline_revised_by VARCHAR(255),
ADD COLUMN IF NOT EXISTS target_revised_by VARCHAR(255),
ADD COLUMN IF NOT EXISTS is_live BOOLEAN NOT NULL DEFAULT false;

-- +migrate Down
ALTER TABLE top40_metrics
DROP COLUMN IF EXISTS is_live,
DROP COLUMN IF EXISTS target_revised_by,
DROP COLUMN IF EXISTS baseline_revised_by,
DROP COLUMN IF EXISTS target_revised_at,
DROP COLUMN IF EXISTS baseline_revised_at,
DROP COLUMN IF EXISTS original_target,
DROP COLUMN IF EXISTS original_baseline;

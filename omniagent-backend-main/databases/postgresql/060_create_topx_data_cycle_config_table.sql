-- Migration 060: Create topx_data_cycle_config table for Top40 monthly data cycle
-- Date: 2026-03-18
-- Purpose: Store simplified configurable monthly data cycle (refresh day + deadline)

CREATE TABLE IF NOT EXISTS topx_data_cycle_config (
  id SERIAL PRIMARY KEY,
  monthly_refresh_day INTEGER NOT NULL CHECK (monthly_refresh_day >= 1 AND monthly_refresh_day <= 28),
  deadline_day INTEGER NOT NULL CHECK (deadline_day >= 1 AND deadline_day <= 28),
  created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
  updated_by VARCHAR(255),
  CONSTRAINT single_config CHECK (id = 1),
  CONSTRAINT valid_date_range CHECK (deadline_day > monthly_refresh_day)
);

-- Insert default configuration
-- monthly_refresh_day: 6 (data clears and entry window opens on 6th)
-- deadline_day: 14 (reporting deadline on 14th)
-- Entry window is automatically calculated as monthly_refresh_day to deadline_day - 1 (6th-13th)
INSERT INTO topx_data_cycle_config (
  id,
  monthly_refresh_day,
  deadline_day
) VALUES (1, 6, 14)
ON CONFLICT (id) DO NOTHING;

-- Create index for faster lookups (though it's a single-row table)
CREATE INDEX IF NOT EXISTS index_topx_data_cycle_config_id ON topx_data_cycle_config(id);

COMMENT ON TABLE topx_data_cycle_config IS 'Single-row configuration table for Top40 monthly data cycle';
COMMENT ON COLUMN topx_data_cycle_config.monthly_refresh_day IS 'Day of month when data clears and entry window opens (1-28)';
COMMENT ON COLUMN topx_data_cycle_config.deadline_day IS 'Reporting deadline day of month (1-28)';
COMMENT ON COLUMN topx_data_cycle_config.updated_by IS 'Email/username of admin who last modified configuration';

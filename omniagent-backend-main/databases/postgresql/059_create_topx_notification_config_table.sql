-- Migration 059: Create topx_notification_config table for Top40 deadline configuration
-- Date: 2026-03-18
-- Purpose: Store monthly reporting deadline configuration and reminder settings for Top40 Impact Scorecard

CREATE TABLE IF NOT EXISTS topx_notification_config (
  id SERIAL PRIMARY KEY,
  monthly_refresh_day INTEGER NOT NULL CHECK (monthly_refresh_day >= 1 AND monthly_refresh_day <= 28),
  deadline_day INTEGER NOT NULL CHECK (deadline_day >= 1 AND deadline_day <= 28),
  reminder_days_7 BOOLEAN NOT NULL DEFAULT true,
  reminder_days_3 BOOLEAN NOT NULL DEFAULT true,
  reminder_days_1 BOOLEAN NOT NULL DEFAULT true,
  reminder_day_of BOOLEAN NOT NULL DEFAULT true,
  created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
  updated_by VARCHAR(255),
  CONSTRAINT single_config CHECK (id = 1),
  CONSTRAINT valid_date_range CHECK (deadline_day > monthly_refresh_day)
);

-- Insert default configuration (refresh on 6th, deadline on 14th)
INSERT INTO topx_notification_config (
  id,
  monthly_refresh_day,
  deadline_day,
  reminder_days_7,
  reminder_days_3,
  reminder_days_1,
  reminder_day_of
) VALUES (1, 6, 14, true, true, true, true)
ON CONFLICT (id) DO NOTHING;

-- Create index for faster lookups (though it's a single-row table)
CREATE INDEX IF NOT EXISTS index_topx_notification_config_id ON topx_notification_config(id);

COMMENT ON TABLE topx_notification_config IS 'Single-row configuration table for Top40 reporting deadlines and notifications';
COMMENT ON COLUMN topx_notification_config.monthly_refresh_day IS 'Day of month when data clears and entry window opens (1-28)';
COMMENT ON COLUMN topx_notification_config.deadline_day IS 'Day of month for reporting deadline (1-28)';
COMMENT ON COLUMN topx_notification_config.reminder_days_7 IS 'Enable 7-day advance reminder';
COMMENT ON COLUMN topx_notification_config.reminder_days_3 IS 'Enable 3-day advance reminder';
COMMENT ON COLUMN topx_notification_config.reminder_days_1 IS 'Enable 1-day advance reminder';
COMMENT ON COLUMN topx_notification_config.reminder_day_of IS 'Enable day-of-deadline reminder';
COMMENT ON COLUMN topx_notification_config.updated_by IS 'Email/username of admin who last modified configuration';

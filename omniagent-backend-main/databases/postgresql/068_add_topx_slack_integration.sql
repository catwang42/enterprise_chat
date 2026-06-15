-- Migration 068: Add TopX Slack Integration
-- Description: Add Slack notification support for TopX including:
--   1. PA email storage for initiative reminders
--   2. Slack configuration in notification_config table (channels, templates, enable flag)

-- =============================================================================
-- 1. Add PA Email to Initiatives
-- =============================================================================

ALTER TABLE top40_initiatives
ADD COLUMN IF NOT EXISTS pa_email VARCHAR(255);

COMMENT ON COLUMN top40_initiatives.pa_email IS 'PA email address for Slack user lookup and notifications';


-- =============================================================================
-- 2. Extend Notification Config with Slack Settings
-- =============================================================================

ALTER TABLE topx_notification_config
ADD COLUMN IF NOT EXISTS slack_enabled BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE topx_notification_config
ADD COLUMN IF NOT EXISTS slack_admin_channel_id VARCHAR(255);

ALTER TABLE topx_notification_config
ADD COLUMN IF NOT EXISTS slack_reminder_channel_id VARCHAR(255);

ALTER TABLE topx_notification_config
ADD COLUMN IF NOT EXISTS slack_template_reminder TEXT DEFAULT
'⏰ *TopX Deadline Reminder for {cycle_name}*

Deadline is in *{days_remaining} days* ({deadline_date}).

*Incomplete Initiatives:*
{initiative_list}

Please update your initiatives before the deadline.';

ALTER TABLE topx_notification_config
ADD COLUMN IF NOT EXISTS slack_template_snapshot TEXT DEFAULT
':chart_with_upwards_trend: *Top40 Snapshot Published*

*Cycle:* {{cycleName}}
*Period:* {{period}}
*Published At:* {{publishedTime}}

*Summary:*
• Total Initiatives: {{totalInitiatives}}
• Completed: {{completedCount}} ({{completionRate}}%)
• Incomplete: {{incompleteCount}}

{{viewSnapshotLink}}';

COMMENT ON COLUMN topx_notification_config.slack_enabled IS 'Master toggle for Slack notifications';
COMMENT ON COLUMN topx_notification_config.slack_admin_channel_id IS 'Slack channel ID for admin notifications/snapshots (e.g., C09GG68SAM9)';
COMMENT ON COLUMN topx_notification_config.slack_reminder_channel_id IS 'Slack channel ID for all reminders - manual and scheduled (e.g., C01234ABCDE)';
COMMENT ON COLUMN topx_notification_config.slack_template_reminder IS 'Message template for reminders with placeholders: {cycle_name}, {days_remaining}, {deadline_date}, {initiative_list}';
COMMENT ON COLUMN topx_notification_config.slack_template_snapshot IS 'Message template for snapshot notifications with placeholders: {{cycleName}}, {{period}}, {{publishedTime}}, {{totalInitiatives}}, {{completedCount}}, {{completionRate}}, {{incompleteCount}}, {{viewSnapshotLink}}';


-- =============================================================================
-- Verification Queries
-- =============================================================================

-- Verify pa_email column was added
SELECT
    column_name,
    data_type,
    is_nullable
FROM information_schema.columns
WHERE table_name = 'top40_initiatives'
AND column_name = 'pa_email';

-- Verify Slack columns were added to notification config
SELECT
    column_name,
    data_type,
    column_default,
    is_nullable
FROM information_schema.columns
WHERE table_name = 'topx_notification_config'
AND column_name LIKE 'slack%'
ORDER BY column_name;

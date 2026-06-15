-- Migration 067: Create metric notes table for TopX scorecard
-- Date: 2026-03-27
-- Purpose: Add Google Sheets-style cell notes for Success Metric Name, Baseline, and Target fields
-- Permissions: Admin-only can add/edit/delete, all TopX users can view

CREATE TABLE IF NOT EXISTS topx_metric_notes (
    note_id SERIAL PRIMARY KEY,

    -- Foreign keys
    metric_id INT NOT NULL REFERENCES top40_metrics(id) ON DELETE CASCADE,
    initiative_id INT NOT NULL,  -- Denormalized for easier querying

    -- Which field this note belongs to (database column names)
    field_name VARCHAR(50) NOT NULL CHECK (field_name IN ('metric_name', 'baseline', 'target')),

    -- Note content
    note_text TEXT NOT NULL CHECK (LENGTH(TRIM(note_text)) > 0),

    -- Audit fields (using username, not email, for consistency with audit trail)
    created_by VARCHAR(255) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_by VARCHAR(255),
    updated_at TIMESTAMP,

    -- Only one note per metric per field
    UNIQUE (metric_id, field_name)
);

-- Performance indexes
CREATE INDEX IF NOT EXISTS index_topx_metric_notes_metric_field
    ON topx_metric_notes(metric_id, field_name);

CREATE INDEX IF NOT EXISTS index_topx_metric_notes_initiative
    ON topx_metric_notes(initiative_id);

CREATE INDEX IF NOT EXISTS index_topx_metric_notes_created_by
    ON topx_metric_notes(created_by);

-- Documentation
COMMENT ON TABLE topx_metric_notes IS
    'Cell notes for TopX metric fields (name, baseline, target). Google Sheets-style contextual comments.';

COMMENT ON COLUMN topx_metric_notes.metric_id IS
    'References top40_metrics.id (metric definition table, not period-based top40_success_metrics)';

COMMENT ON COLUMN topx_metric_notes.field_name IS
    'Database column name (snake_case): metric_name, baseline, or target. API translates to/from frontend camelCase.';

COMMENT ON COLUMN topx_metric_notes.note_text IS
    'Note content. Max 2000 characters (enforced in API layer). Cannot be empty after trim.';

COMMENT ON COLUMN topx_metric_notes.created_by IS
    'Username (not email) from get_current_user_info() for consistency with audit trail';

COMMENT ON COLUMN topx_metric_notes.initiative_id IS
    'Denormalized from top40_metrics.initiative_id for faster permission checks without JOIN';

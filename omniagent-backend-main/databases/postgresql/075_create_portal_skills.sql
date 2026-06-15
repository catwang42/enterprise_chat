-- Migration: 075_create_portal_skills
-- Production baseline schema for portal_skills.
-- This is a consolidated migration that includes all finalized schema updates.

CREATE TABLE IF NOT EXISTS portal_skills (
    id                    SERIAL PRIMARY KEY,
    name                  VARCHAR(255)  NOT NULL,
    description           TEXT          NOT NULL,

    -- GitLab source of truth
    gitlab_project_id     VARCHAR(255)  NOT NULL,
    gitlab_file_path      VARCHAR(1024) NOT NULL,
    gitlab_project_path   VARCHAR(1024),
    gitlab_default_branch VARCHAR(255),
    file_content          TEXT          NOT NULL,

    -- Ownership and metadata
    created_by            VARCHAR(255)  NOT NULL,
    author                VARCHAR(255)  NOT NULL DEFAULT 'unknown',
    tags                  TEXT[],
    status                VARCHAR(50)   NOT NULL DEFAULT 'active',
    tile_name             VARCHAR(255),

    created_at            TIMESTAMP     NOT NULL DEFAULT NOW(),
    updated_at            TIMESTAMP     NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_portal_skills_gitlab UNIQUE (gitlab_file_path, gitlab_project_id)
);

CREATE INDEX IF NOT EXISTS idx_portal_skills_status
    ON portal_skills(status);

CREATE INDEX IF NOT EXISTS idx_portal_skills_created_by
    ON portal_skills(created_by);

CREATE INDEX IF NOT EXISTS idx_portal_skills_tile_name
    ON portal_skills(tile_name);

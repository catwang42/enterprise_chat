CREATE TABLE IF NOT EXISTS topx_knowledge_docs (
    id                SERIAL PRIMARY KEY,
    drive_url         VARCHAR(1024) NOT NULL,
    drive_file_id     VARCHAR(255)  NOT NULL,   -- extracted from drive_url at insert time
    drive_file_name   VARCHAR(512),             -- resolved from Drive API at insert time
    mime_type         VARCHAR(255),             -- resolved from Drive API at insert time
    web_view_link     VARCHAR(1024),            -- resolved from Drive API at insert time
    is_active         BOOLEAN       NOT NULL DEFAULT true,
    max_chars         INTEGER       NOT NULL DEFAULT 30000,
    anchor_user_id    VARCHAR(255),             -- email of admin whose OAuth token fetches this doc
    -- cache columns (written by fetcher; extracted_text is never cleared on fetch failure)
    extracted_text    TEXT,
    token_estimate    INTEGER,                  -- approximate token count (char_count / 4)
    last_fetched_at   TIMESTAMPTZ,
    last_fetch_status VARCHAR(50),              -- 'ok' | 'error'
    fetch_error       TEXT,
    created_by        VARCHAR(255),
    updated_at        TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS index_topx_knowledge_docs_is_active
    ON topx_knowledge_docs (is_active);

CREATE INDEX IF NOT EXISTS index_topx_knowledge_docs_last_fetched_at
    ON topx_knowledge_docs (last_fetched_at);

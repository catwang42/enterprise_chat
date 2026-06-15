CREATE TABLE IF NOT EXISTS topx_page_visits (
    id              SERIAL PRIMARY KEY,
    user_id         VARCHAR(255) NOT NULL,
    visit_date      DATE NOT NULL,
    visit_count     INTEGER NOT NULL DEFAULT 1,
    last_visited_at TIMESTAMPTZ NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT unique_topx_page_visits_user_date UNIQUE (user_id, visit_date)
);

CREATE INDEX IF NOT EXISTS index_topx_page_visits_user_id    ON topx_page_visits (user_id);
CREATE INDEX IF NOT EXISTS index_topx_page_visits_visit_date ON topx_page_visits (visit_date);

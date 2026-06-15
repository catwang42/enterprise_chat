-- Monte: DAG graph definitions for the Monte simulation editor

-- +migrate Up
CREATE TABLE IF NOT EXISTS monte_graphs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(255) NOT NULL,
    name VARCHAR(255) NOT NULL DEFAULT 'Untitled Model',
    description VARCHAR(1000) NOT NULL DEFAULT '',
    nodes JSONB NOT NULL DEFAULT '[]',
    edges JSONB NOT NULL DEFAULT '[]',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_monte_graphs_user_id ON monte_graphs (user_id);
CREATE INDEX IF NOT EXISTS idx_monte_graphs_updated_at ON monte_graphs (updated_at DESC);

COMMENT ON TABLE monte_graphs IS 'DAG graph definitions for the Monte causal simulator (nodes + edges JSON)';

-- +migrate Down
DROP TABLE IF EXISTS monte_graphs;

-- Monte: simulation run history (one run per graph execution)

-- +migrate Up
CREATE TABLE IF NOT EXISTS monte_simulation_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    graph_id UUID NOT NULL REFERENCES monte_graphs(id) ON DELETE CASCADE,
    user_id VARCHAR(255) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    n_iterations INTEGER NOT NULL DEFAULT 10000,
    seed INTEGER,
    graph_snapshot JSONB NOT NULL DEFAULT '{}',
    results JSONB,
    error VARCHAR(2000),
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ,
    CONSTRAINT monte_simulation_runs_status_check CHECK (
        status IN ('pending', 'running', 'completed', 'failed')
    )
);

CREATE INDEX IF NOT EXISTS idx_monte_simulation_runs_graph_id ON monte_simulation_runs (graph_id);
CREATE INDEX IF NOT EXISTS idx_monte_simulation_runs_user_id ON monte_simulation_runs (user_id);

COMMENT ON TABLE monte_simulation_runs IS 'Individual simulation run records for Monte graphs';

-- +migrate Down
DROP TABLE IF EXISTS monte_simulation_runs;

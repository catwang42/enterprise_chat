-- Monte: data source connectors linked to graph nodes

-- +migrate Up
CREATE TABLE IF NOT EXISTS monte_data_connectors (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    graph_id UUID NOT NULL REFERENCES monte_graphs(id) ON DELETE CASCADE,
    node_id VARCHAR(100) NOT NULL,
    connector_type VARCHAR(20) NOT NULL,
    config JSONB NOT NULL DEFAULT '{}',
    sample_data JSONB,
    last_fetched TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_monte_data_connectors_graph_id ON monte_data_connectors (graph_id);

COMMENT ON TABLE monte_data_connectors IS 'Data connectors (Sheets, Presto, CSV) linked to Monte graph nodes';

-- +migrate Down
DROP TABLE IF EXISTS monte_data_connectors;

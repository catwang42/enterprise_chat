-- Migration: Create monte_ai_conversations table
-- Stores per-user, per-graph AI chat history with the model used

CREATE TABLE IF NOT EXISTS monte_ai_conversations (
    id          UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     VARCHAR(255) NOT NULL,
    graph_id    UUID        REFERENCES monte_graphs(id) ON DELETE CASCADE,
    model       VARCHAR(255) NOT NULL DEFAULT 'aws/global.anthropic.claude-sonnet-4-6',
    messages    JSONB        NOT NULL DEFAULT '[]'::jsonb,
    created_at  TIMESTAMP    NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMP    NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_monte_ai_conv_user_id   ON monte_ai_conversations(user_id);
CREATE INDEX IF NOT EXISTS idx_monte_ai_conv_graph_id  ON monte_ai_conversations(graph_id);

-- One conversation per user per graph (graph_id may be NULL for graph-less chats)
CREATE UNIQUE INDEX IF NOT EXISTS idx_monte_ai_conv_user_graph
    ON monte_ai_conversations(user_id, graph_id)
    WHERE graph_id IS NOT NULL;

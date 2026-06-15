-- Migration: Make Monte AI conversations user-level (not per-graph).
-- Conversations are now independent of graphs; graph context is passed
-- dynamically per-request, not used as a conversation scope.

-- Drop the unique constraint that limited one conversation per user+graph
DROP INDEX IF EXISTS idx_monte_ai_conv_user_graph;

-- Add an index on updated_at so "latest conversation" queries are fast
CREATE INDEX IF NOT EXISTS idx_monte_ai_conv_updated_at
    ON monte_ai_conversations(user_id, updated_at DESC);

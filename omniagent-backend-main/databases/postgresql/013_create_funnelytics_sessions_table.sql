-- Migration: Create funnelytics_sessions table for stateless Funnelytics analysis storage
-- This replaces the Redis session-based approach with proper database persistence
-- Includes query_name column for user-defined query naming functionality

CREATE TABLE funnelytics_sessions (
    id BIGSERIAL,
    user_id VARCHAR NOT NULL,
    query_name VARCHAR(255) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT now(),
    updated_at TIMESTAMP NOT NULL DEFAULT now(),
    
    -- Query Definition (enables re-runs and historical tracking)
    funnel_steps JSONB NOT NULL,
    filters JSONB NOT NULL,
    date_range JSONB NOT NULL,
    
    -- Raw Query Results (the expensive computation we want to cache)
    query_results JSONB NOT NULL,
    
    -- Current Visualization State (user's current view preferences)
    visualization_type VARCHAR DEFAULT 'sankey' CHECK (visualization_type IN ('sankey', 'funnel', 'side_by_side')),
    metric_type VARCHAR DEFAULT 'users' CHECK (metric_type IN ('users', 'sessions')),
    current_partition VARCHAR DEFAULT 'Overall',
    
    -- AI-generated insights (expensive LLM computation worth caching)
    ai_insights TEXT NULL,
    
    -- Metadata
    query_executed_at TIMESTAMP NOT NULL DEFAULT now(),
    last_accessed_at TIMESTAMP NOT NULL DEFAULT now(),
    
    -- Primary key constraint (separate from column definition)
    PRIMARY KEY (id)
);

-- Indexes for performance (names required by DDL validator)
CREATE INDEX index_funnelytics_sessions_created_at ON funnelytics_sessions(created_at);
CREATE INDEX index_funnelytics_sessions_updated_at ON funnelytics_sessions(updated_at);
CREATE INDEX index_funnelytics_sessions_user_id ON funnelytics_sessions(user_id);
CREATE INDEX index_funnelytics_sessions_user_created ON funnelytics_sessions(user_id, created_at DESC);

-- Note: updated_at is handled in application code (FunnelyticsSessionRepository)
-- No database trigger needed as DDL validator doesn't support CREATE FUNCTION/TRIGGER

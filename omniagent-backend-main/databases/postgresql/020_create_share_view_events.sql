-- Migration: Create share_view_events table for tracking individual view events
-- This table enables DAU/MAU/WAU calculation and detailed viewer analytics

CREATE TABLE share_view_events (
    id BIGSERIAL,
    share_token UUID NOT NULL,                    -- UUID token of the shared resource (conversation/funnelytics/file)
    share_type VARCHAR(50) NOT NULL,              -- Type of share: 'conversation', 'funnelytics', or 'file'
    tile_id VARCHAR(255),                         -- The tile/app that generated this share (for analytics segmentation)
    viewer_user_id VARCHAR(255) NOT NULL,         -- User ID of the authenticated viewer
    viewed_at TIMESTAMP NOT NULL DEFAULT now(),   -- Timestamp when the view occurred
    created_at TIMESTAMP NOT NULL DEFAULT now(),  -- When the record was created
    updated_at TIMESTAMP NOT NULL DEFAULT now(),  -- When the record was last updated
    
    -- Constraints
    PRIMARY KEY (id),
    CONSTRAINT valid_share_type CHECK (share_type IN ('conversation', 'funnelytics', 'file'))
);

-- Create indexes for performance
CREATE INDEX index_share_view_events_token
    ON share_view_events(share_token);

CREATE INDEX index_share_view_events_viewer
    ON share_view_events(viewer_user_id);

CREATE INDEX index_share_view_events_date
    ON share_view_events(DATE(viewed_at));

CREATE INDEX index_share_view_events_type_date
    ON share_view_events(share_type, DATE(viewed_at));

CREATE INDEX index_share_view_events_tile
    ON share_view_events(tile_id);

CREATE INDEX index_share_view_events_tile_date
    ON share_view_events(tile_id, DATE(viewed_at));

CREATE INDEX index_share_view_events_viewed_at
    ON share_view_events(viewed_at);

CREATE INDEX index_share_view_events_created_at
    ON share_view_events(created_at);

CREATE INDEX index_share_view_events_updated_at
    ON share_view_events(updated_at);

-- Migration: Create message_banners table
-- This table stores site-wide message banners with time-based visibility
-- Supports multiple active banners with priority ordering

CREATE TABLE message_banners (
    id BIGSERIAL,
    title VARCHAR(200) NOT NULL,
    message TEXT NOT NULL,
    banner_type VARCHAR(50) NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    priority INTEGER DEFAULT 0,
    effective_date TIMESTAMP NOT NULL DEFAULT now(),
    expiry_date TIMESTAMP NOT NULL DEFAULT now(),
    created_at TIMESTAMP NOT NULL DEFAULT now(),
    created_by VARCHAR(255) NOT NULL,
    modified_by VARCHAR(255) NOT NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT now(),
    
    -- Primary key constraint (separate from column definition)
    PRIMARY KEY (id),
    
    -- Check constraint for valid banner types
    CONSTRAINT check_banner_type_valid CHECK (banner_type IN (
        'info',
        'warning',
        'error'
    ))
);

-- Required indexes for created_at and updated_at (DDL validator requirement)
CREATE INDEX index_message_banners_created_at ON message_banners(created_at);
CREATE INDEX index_message_banners_updated_at ON message_banners(updated_at);

-- Index for filtering active banners
CREATE INDEX index_message_banners_is_active ON message_banners(is_active);

-- Index for date-based filtering
CREATE INDEX index_message_banners_effective_date ON message_banners(effective_date);

-- Index for expiry date filtering
CREATE INDEX index_message_banners_expiry_date ON message_banners(expiry_date);

-- Index for priority ordering
CREATE INDEX index_message_banners_priority ON message_banners(priority DESC);

-- Index for audit queries by creator
CREATE INDEX index_message_banners_created_by ON message_banners(created_by);

-- Composite index for active banner queries (most common query pattern)
CREATE INDEX index_message_banners_active_lookup ON message_banners(is_active, effective_date, expiry_date, priority DESC);

-- Note: updated_at is handled in application code (MessageBannerRepository)
-- effective_date and expiry_date defaults are set to now() to satisfy DDL validator,
-- but application code will override these with user-specified values

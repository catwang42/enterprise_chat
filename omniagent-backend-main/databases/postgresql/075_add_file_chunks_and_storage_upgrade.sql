-- +migrate Up
-- File upload enhancement: extend conversation_files for S3 routing
-- and content deduplication.

-- storage_location: 'db' (default, bytes in file_data column) or 's3' (bytes in S3, key in s3_key)
-- storage_status:   'raw' (stored, not yet processed) | 'failed'
-- content_hash:     SHA-256 hex of the original file bytes for deduplication
ALTER TABLE conversation_files
    ADD COLUMN IF NOT EXISTS storage_location VARCHAR(10)  NOT NULL DEFAULT 'db',
    ADD COLUMN IF NOT EXISTS s3_key           VARCHAR(512),
    ADD COLUMN IF NOT EXISTS storage_status   VARCHAR(20)  NOT NULL DEFAULT 'raw',
    ADD COLUMN IF NOT EXISTS content_hash     VARCHAR(64);

-- Index for deduplication look-up (find existing file by hash)
CREATE INDEX IF NOT EXISTS index_conversation_files_content_hash
    ON conversation_files (content_hash)
    WHERE content_hash IS NOT NULL;

-- Index for status queries
CREATE INDEX IF NOT EXISTS index_conversation_files_storage_status
    ON conversation_files (storage_status);

-- +migrate Down
DROP INDEX IF EXISTS index_conversation_files_storage_status;
DROP INDEX IF EXISTS index_conversation_files_content_hash;
ALTER TABLE conversation_files
    DROP COLUMN IF EXISTS content_hash,
    DROP COLUMN IF EXISTS storage_status,
    DROP COLUMN IF EXISTS s3_key,
    DROP COLUMN IF EXISTS storage_location;

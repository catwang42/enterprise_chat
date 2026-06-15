-- +migrate Up
-- Add file_category and file_encoding columns to support intelligent text file detection
-- This enables support for all text-based files (.sql, .py, .yaml, etc.)

ALTER TABLE conversation_files 
ADD COLUMN file_category VARCHAR(50) DEFAULT 'plain_text',
ADD COLUMN file_encoding VARCHAR(20) DEFAULT 'utf-8';

-- Add index for efficient category-based filtering
CREATE INDEX IF NOT EXISTS index_conversation_files_category ON conversation_files(file_category);

-- Add comment explaining the categories
COMMENT ON COLUMN conversation_files.file_category IS 
'File type category for processing: structured_text, document, spreadsheet, presentation, image, plain_text, unknown_text, binary';

COMMENT ON COLUMN conversation_files.file_encoding IS 
'Text encoding detected for text-based files (utf-8, latin-1, etc.)';

-- +migrate Down
DROP INDEX IF EXISTS index_conversation_files_category;
ALTER TABLE conversation_files 
DROP COLUMN IF EXISTS file_encoding,
DROP COLUMN IF EXISTS file_category;


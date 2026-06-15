ALTER TABLE topx_knowledge_docs
    ADD COLUMN IF NOT EXISTS doc_category VARCHAR(50) NOT NULL DEFAULT 'reference';

CREATE INDEX IF NOT EXISTS index_topx_knowledge_docs_doc_category
    ON topx_knowledge_docs (doc_category);

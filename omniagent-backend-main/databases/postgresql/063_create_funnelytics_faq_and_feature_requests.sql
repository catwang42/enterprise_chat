-- Migration: Create Funnelytics FAQ and Feature Request tables
-- Purpose: Support open Q&A forum with pinned questions and feature request voting
-- Date: 2026-03-25

-- +migrate Up

-- FAQ Questions
CREATE TABLE IF NOT EXISTS funnelytics_faq_questions (
    id BIGSERIAL PRIMARY KEY,
    title VARCHAR(500) NOT NULL,
    body TEXT NOT NULL,
    asked_by VARCHAR(255) NOT NULL,
    is_pinned BOOLEAN DEFAULT FALSE,
    is_resolved BOOLEAN DEFAULT FALSE,
    answer_count INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_faq_questions_pinned ON funnelytics_faq_questions(is_pinned DESC, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_faq_questions_asked_by ON funnelytics_faq_questions(asked_by);
CREATE INDEX IF NOT EXISTS idx_faq_questions_search ON funnelytics_faq_questions USING gin(to_tsvector('english', title || ' ' || body));

COMMENT ON TABLE funnelytics_faq_questions IS 'Open FAQ questions posted by Funnelytics users';

-- FAQ Answers
CREATE TABLE IF NOT EXISTS funnelytics_faq_answers (
    id BIGSERIAL PRIMARY KEY,
    question_id BIGINT NOT NULL REFERENCES funnelytics_faq_questions(id) ON DELETE CASCADE,
    body TEXT NOT NULL,
    answered_by VARCHAR(255) NOT NULL,
    is_accepted BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_faq_answers_question_id ON funnelytics_faq_answers(question_id);
CREATE INDEX IF NOT EXISTS idx_faq_answers_answered_by ON funnelytics_faq_answers(answered_by);

COMMENT ON TABLE funnelytics_faq_answers IS 'Answers to Funnelytics FAQ questions';

-- Feature Requests
CREATE TABLE IF NOT EXISTS funnelytics_feature_requests (
    id BIGSERIAL PRIMARY KEY,
    title VARCHAR(500) NOT NULL,
    description TEXT,
    requested_by VARCHAR(255) NOT NULL,
    status VARCHAR(50) DEFAULT 'open' CHECK (status IN ('open', 'planned', 'in_progress', 'completed', 'declined')),
    vote_count INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_feature_requests_votes ON funnelytics_feature_requests(vote_count DESC, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_feature_requests_status ON funnelytics_feature_requests(status);
CREATE INDEX IF NOT EXISTS idx_feature_requests_requested_by ON funnelytics_feature_requests(requested_by);

COMMENT ON TABLE funnelytics_feature_requests IS 'Feature requests submitted by Funnelytics users with voting';

-- Feature Votes (one vote per user per request)
CREATE TABLE IF NOT EXISTS funnelytics_feature_votes (
    id BIGSERIAL PRIMARY KEY,
    feature_request_id BIGINT NOT NULL REFERENCES funnelytics_feature_requests(id) ON DELETE CASCADE,
    user_id VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(feature_request_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_feature_votes_user ON funnelytics_feature_votes(user_id);
CREATE INDEX IF NOT EXISTS idx_feature_votes_request ON funnelytics_feature_votes(feature_request_id);

COMMENT ON TABLE funnelytics_feature_votes IS 'Tracks which users have voted for which feature requests';

-- +migrate Down
DROP TABLE IF EXISTS funnelytics_feature_votes;
DROP TABLE IF EXISTS funnelytics_feature_requests;
DROP TABLE IF EXISTS funnelytics_faq_answers;
DROP TABLE IF EXISTS funnelytics_faq_questions;

-- Migration 078: Add slug column to agent_type_definitions
-- Slugs align with app/apps/chat/configs/*.yaml `slug` (URL / frontend routing key).

-- ==================== DDL ====================

ALTER TABLE agent_type_definitions
ADD COLUMN IF NOT EXISTS slug VARCHAR(255) NULL;

COMMENT ON COLUMN agent_type_definitions.slug IS
    'URL-safe agent identifier from YAML (e.g. country-insights); may differ from agent_name.';

-- ==================== DML ====================
-- Values from YAML slug fields (see referenced configs)

UPDATE agent_type_definitions AS t
SET
    slug = v.slug,
    updated_by = 'migration_078',
    updated_at = CURRENT_TIMESTAMP
FROM (
    VALUES
        ('contextiq', 'contextiq'),
        ('cortana', 'cortana'),
        ('country_insights', 'country-insights'),
        ('gfb_bi_hub', 'gfb-bi-hub'),
        ('insights_generation', 'insights'),
        ('instrumentation_validator', 'instrumentation-validator'),
        ('lending_insights_lab', 'lending-insights-lab'),
        ('marketmuse', 'marketmuse'),
        ('medallion_architecture', 'medallion-architecture'),
        ('snoopy', 'snoopy'),
        ('statsig', 'statsig')
) AS v(agent_name, slug)
WHERE t.agent_name = v.agent_name;

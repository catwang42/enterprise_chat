-- Migration: Add latest API-reported actual token counts + estimated system/tools
--            breakdown to adk_sessions
-- Purpose: Persist per-session token metadata so the context panel can render the
--          full breakdown on page reload — not just during live streaming.
--          * latest_actual_*: most recent API call's input_tokens / output_tokens
--          * latest_system_tokens / latest_tools_tokens: TokenCounter estimates of
--            the agent's system prompt and tool schema sizes (change only when agent
--            config changes, so persisting the latest value is sufficient).
-- Date: 2026-04-20

-- +migrate Up
ALTER TABLE adk_sessions
ADD COLUMN IF NOT EXISTS latest_actual_input_tokens  INTEGER,
ADD COLUMN IF NOT EXISTS latest_actual_output_tokens INTEGER,
ADD COLUMN IF NOT EXISTS latest_system_tokens        INTEGER,
ADD COLUMN IF NOT EXISTS latest_tools_tokens         INTEGER;

-- +migrate Down
ALTER TABLE adk_sessions
DROP COLUMN IF EXISTS latest_actual_input_tokens,
DROP COLUMN IF EXISTS latest_actual_output_tokens,
DROP COLUMN IF EXISTS latest_system_tokens,
DROP COLUMN IF EXISTS latest_tools_tokens;
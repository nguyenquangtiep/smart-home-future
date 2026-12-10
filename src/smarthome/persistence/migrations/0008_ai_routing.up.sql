-- 0008: routing and guardrail evidence in the AI interaction registry (V5.0.3). Additive only.
-- Requests handled by the deterministic router are recorded without a provider; this migration
-- lets the registry say so (route), keep the fixed guardrail codes applied to a request, and
-- record three outcomes that are not plans: advisory recommendations, informational answers
-- (device status) and cancellations. Rows written before it keep route NULL ("unknown"); nothing
-- is back-filled. No request text, reply or device identity is added.

ALTER TABLE ai_interactions DROP CONSTRAINT ai_interactions_status_check;
ALTER TABLE ai_interactions ADD CONSTRAINT ai_interactions_status_check CHECK (status IN (
    'ready', 'needs_confirmation', 'rejected', 'clarify', 'unsupported', 'llm_unavailable',
    'invalid_output', 'advisory', 'answered', 'cancelled'));

ALTER TABLE ai_interactions ADD COLUMN route text
    CHECK (route IS NULL OR route IN ('deterministic', 'llm'));

ALTER TABLE ai_interactions ADD COLUMN guardrail_codes jsonb NOT NULL DEFAULT '[]'::jsonb
    CHECK (jsonb_typeof(guardrail_codes) = 'array' AND jsonb_array_length(guardrail_codes) <= 16);

-- A deterministic record never names a provider, a model or provider token counts.
ALTER TABLE ai_interactions ADD CONSTRAINT ai_interactions_deterministic_no_provider CHECK (
    route IS DISTINCT FROM 'deterministic'
    OR (provider IS NULL AND model IS NULL AND input_tokens IS NULL AND output_tokens IS NULL));

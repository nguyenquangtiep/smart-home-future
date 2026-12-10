-- Restores schema 7. Fails (and changes nothing) while rows with the V5.0.3 statuses 'advisory',
-- 'answered' or 'cancelled' exist: such rows are evidence and are never deleted by a rollback.
-- Run it only together with an application version that expects schema 7.
ALTER TABLE ai_interactions DROP CONSTRAINT ai_interactions_deterministic_no_provider;
ALTER TABLE ai_interactions DROP COLUMN guardrail_codes;
ALTER TABLE ai_interactions DROP COLUMN route;
ALTER TABLE ai_interactions DROP CONSTRAINT ai_interactions_status_check;
ALTER TABLE ai_interactions ADD CONSTRAINT ai_interactions_status_check CHECK (status IN (
    'ready', 'needs_confirmation', 'rejected', 'clarify', 'unsupported', 'llm_unavailable',
    'invalid_output'));

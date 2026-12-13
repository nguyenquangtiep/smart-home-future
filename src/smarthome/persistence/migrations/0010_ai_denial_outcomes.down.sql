-- Restores schema 9. Fails (and changes nothing) while rows with the Phase 6B denial statuses exist.

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM ai_interactions WHERE status IN ('authorization_denied', 'policy_denied')) THEN
        RAISE EXCEPTION 'ai_interactions rows use authorization_denied or policy_denied; not rolled back';
    END IF;
END $$;

ALTER TABLE ai_interactions DROP CONSTRAINT ai_interactions_status_check;
ALTER TABLE ai_interactions ADD CONSTRAINT ai_interactions_status_check CHECK (status IN (
    'ready', 'needs_confirmation', 'rejected', 'clarify', 'unsupported', 'llm_unavailable',
    'invalid_output', 'advisory', 'answered', 'cancelled'));

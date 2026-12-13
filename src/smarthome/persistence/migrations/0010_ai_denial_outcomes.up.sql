-- 0010: dedicated denial outcomes in the AI interaction registry (Phase 6B, C-6B-11). Additive:
-- 'authorization_denied' (the role or home does not allow a step) and 'policy_denied' (a control
-- policy rule, such as read-only, denies a step) are recorded apart from the generic 'rejected'
-- (invalid for this home or device). Rows written before keep their status; nothing is back-filled.

ALTER TABLE ai_interactions DROP CONSTRAINT ai_interactions_status_check;
ALTER TABLE ai_interactions ADD CONSTRAINT ai_interactions_status_check CHECK (status IN (
    'ready', 'needs_confirmation', 'rejected', 'authorization_denied', 'policy_denied', 'clarify',
    'unsupported', 'llm_unavailable', 'invalid_output', 'advisory', 'answered', 'cancelled'));

-- 0014 down: remove the provenance columns. Refuses while any record holds a value, so no recorded
-- provenance is silently discarded.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM ai_interactions
               WHERE prompt_fingerprint IS NOT NULL OR dataset_version IS NOT NULL) THEN
        RAISE EXCEPTION 'AI interactions with provenance exist: keep them or archive them before rolling back 0014';
    END IF;
END
$$;

ALTER TABLE ai_interactions DROP CONSTRAINT IF EXISTS ai_interactions_dataset_version_check;
ALTER TABLE ai_interactions DROP CONSTRAINT IF EXISTS ai_interactions_prompt_fingerprint_check;
ALTER TABLE ai_interactions DROP COLUMN dataset_version;
ALTER TABLE ai_interactions DROP COLUMN prompt_fingerprint;

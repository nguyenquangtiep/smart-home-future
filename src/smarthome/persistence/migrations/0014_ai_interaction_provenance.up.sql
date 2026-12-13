-- 0014: prompt fingerprint and dataset version on AI interaction records (ADR 0018, D1-D3).
-- Additive: two nullable columns. Existing records keep NULL and are never back-filled, so no
-- provenance is invented for history. A fingerprint is a truncated hash of the prompt templates and
-- tool schemas; it never holds request text. dataset_version stays NULL for live requests because no
-- dataset applies to them. The constraint names are not verified on a PostgreSQL server in this
-- repository (release requirement).

ALTER TABLE ai_interactions ADD COLUMN prompt_fingerprint text;
ALTER TABLE ai_interactions ADD COLUMN dataset_version text;
ALTER TABLE ai_interactions ADD CONSTRAINT ai_interactions_prompt_fingerprint_check
    CHECK (prompt_fingerprint IS NULL OR prompt_fingerprint ~ '^[0-9a-f]{16}$');
ALTER TABLE ai_interactions ADD CONSTRAINT ai_interactions_dataset_version_check
    CHECK (dataset_version IS NULL OR dataset_version ~ '^[A-Za-z0-9._-]{1,32}$');

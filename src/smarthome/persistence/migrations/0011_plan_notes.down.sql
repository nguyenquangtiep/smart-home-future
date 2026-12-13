-- 0011 down: remove plan notes. Plans created after 0011 lose their notes; their digests were
-- computed with the notes, so run this only on a database with no pending plans that need them.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM plans WHERE plan_notes <> '[]'::jsonb) THEN
        RAISE EXCEPTION 'plans with notes exist: remove or settle them before rolling back 0011';
    END IF;
END
$$;

ALTER TABLE plans DROP COLUMN plan_notes;

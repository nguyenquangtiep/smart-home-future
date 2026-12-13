-- 0013 down: remove personal preferences. Refuses while any preference still holds a value, so a
-- rollback never discards personal data silently: delete or let them expire first.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM preferences WHERE status <> 'deleted') THEN
        RAISE EXCEPTION 'personal preferences still hold values: delete or expire them before rolling back 0013';
    END IF;
END
$$;

ALTER TABLE plans DROP COLUMN applied_preferences;
DROP TABLE preference_settings;
DROP TABLE preferences;

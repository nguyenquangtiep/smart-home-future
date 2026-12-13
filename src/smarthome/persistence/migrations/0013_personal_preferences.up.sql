-- 0013: explicit personal preferences and their provenance in plans (ADR 0017, Phase 6D).
--
-- A preference belongs to one person in one home (home_id, subject_user_id, key). Only the closed
-- vocabulary in the code may be stored (the CHECK below repeats it). A deleted row keeps its id,
-- key and time of deletion, never its value. Additive: existing plans get an empty list.
--
-- Constraint names are PostgreSQL defaults or explicit names below. They have NOT been verified on
-- a PostgreSQL server in this repository (release requirement).

CREATE TABLE preferences (
    id                  text        PRIMARY KEY CHECK (id <> ''),
    home_id             text        NOT NULL REFERENCES homes (id),
    subject_user_id     text        NOT NULL REFERENCES users (id),
    key                 text        NOT NULL CHECK (key IN ('climate.comfort_temperature_c')),
    value               double precision,
    version             integer     NOT NULL CHECK (version >= 1),
    status              text        NOT NULL CHECK (status IN ('active', 'disabled', 'deleted')),
    created_at          timestamptz NOT NULL,
    updated_at          timestamptz NOT NULL,
    last_renewed_at     timestamptz NOT NULL,
    expires_at          timestamptz NOT NULL,
    deleted_at          timestamptz,
    CONSTRAINT preferences_one_per_key UNIQUE (home_id, subject_user_id, key),
    CONSTRAINT preferences_value_matches_status CHECK (
        (status = 'deleted' AND value IS NULL AND deleted_at IS NOT NULL)
        OR (status <> 'deleted' AND value IS NOT NULL AND deleted_at IS NULL))
);

CREATE INDEX preferences_expiry ON preferences (expires_at) WHERE status <> 'deleted';

-- Per-person switch: when paused, nothing new is saved and every stored preference is disabled.
-- Resuming does not re-enable them (ADR 0017, D9 and section 8 of the proposal).
CREATE TABLE preference_settings (
    home_id         text        NOT NULL REFERENCES homes (id),
    user_id         text        NOT NULL REFERENCES users (id),
    saving_paused   boolean     NOT NULL DEFAULT false,
    updated_at      timestamptz NOT NULL,
    PRIMARY KEY (home_id, user_id)
);

ALTER TABLE plans ADD COLUMN applied_preferences jsonb NOT NULL DEFAULT '[]'::jsonb;

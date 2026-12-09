-- 0004: scenes and scene runs (P0-14). A scene is an ordered list of device commands. A run is
-- one execution; its steps are a snapshot (device name, value, command ID) so the evidence stays
-- readable after the scene is edited or deleted. Scene IDs are not foreign keys on purpose.

CREATE TABLE scenes (
    home_id    text        NOT NULL REFERENCES homes (id) ON DELETE RESTRICT,
    id         text        NOT NULL CHECK (id <> ''),
    name       text        NOT NULL CHECK (name <> ''),
    steps      jsonb       NOT NULL CHECK (jsonb_typeof(steps) = 'array' AND jsonb_array_length(steps) BETWEEN 1 AND 20),
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (home_id, id)
);

CREATE TABLE scene_runs (
    id              text        PRIMARY KEY CHECK (id <> ''),
    home_id         text        NOT NULL REFERENCES homes (id) ON DELETE RESTRICT,
    scene_id        text        NOT NULL CHECK (scene_id <> ''),
    scene_name      text        NOT NULL,
    status          text        NOT NULL CHECK (status IN ('running', 'succeeded', 'stopped', 'interrupted')),
    actor_id        text        NOT NULL,
    origin          text        NOT NULL,
    idempotency_key text,
    steps           jsonb       NOT NULL CHECK (jsonb_typeof(steps) = 'array'),
    started_at      timestamptz NOT NULL,
    finished_at     timestamptz,
    CHECK (status = 'running' OR finished_at IS NOT NULL)
);

-- At most one running execution per scene: the database enforces it even under concurrent requests.
CREATE UNIQUE INDEX scene_runs_one_running ON scene_runs (home_id, scene_id) WHERE status = 'running';
-- A repeated request with the same Idempotency-Key returns the original run.
CREATE UNIQUE INDEX scene_runs_idempotency ON scene_runs (home_id, idempotency_key) WHERE idempotency_key IS NOT NULL;
CREATE INDEX scene_runs_home_started ON scene_runs (home_id, started_at DESC, id DESC);

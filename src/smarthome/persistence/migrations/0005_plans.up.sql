-- 0005: LLM plans awaiting approval, and their execution (P0-15B). A plan stores only the
-- structured steps the policy checked, never the request text, the model reply or its summary.
-- The digest binds an approval to the exact stored steps; results are one entry per step.

CREATE TABLE plans (
    home_id        text        NOT NULL REFERENCES homes (id) ON DELETE RESTRICT,
    id             text        NOT NULL CHECK (id <> ''),
    status         text        NOT NULL CHECK (status IN (
                                   'pending_approval', 'approved', 'executing', 'succeeded',
                                   'stopped', 'blocked', 'rejected', 'expired', 'interrupted')),
    created_by     text        NOT NULL,
    created_at     timestamptz NOT NULL,
    expires_at     timestamptz NOT NULL,
    steps          jsonb       NOT NULL CHECK (jsonb_typeof(steps) = 'array' AND jsonb_array_length(steps) BETWEEN 1 AND 8),
    digest         text        NOT NULL CHECK (digest ~ '^[0-9a-f]{64}$'),
    results        jsonb       NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(results) = 'array'),
    approved_by    text,
    approved_at    timestamptz,
    rejected_at    timestamptz,
    executed_at    timestamptz,
    finished_at    timestamptz,
    blocked_reason text,
    PRIMARY KEY (home_id, id)
);

CREATE INDEX plans_home_created ON plans (home_id, created_at DESC, id DESC);

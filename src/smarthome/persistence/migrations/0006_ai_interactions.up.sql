-- 0006: AI interaction registry (G1). One row per planning request, including failed ones.
-- It stores counts, fixed codes and timing only: never the request text, the model reply, the API
-- key, device IDs or device names. plan_id links to the stored plan when one was created.
-- Unknown values are NULL (or the explicit policy_version 'unknown'), never estimated.

CREATE TABLE ai_interactions (
    home_id         text        NOT NULL REFERENCES homes (id) ON DELETE RESTRICT,
    id              text        NOT NULL CHECK (id <> ''),
    actor_user_id   text        NOT NULL CHECK (actor_user_id <> ''),
    created_at      timestamptz NOT NULL,
    provider        text        CHECK (provider IN ('anthropic', 'gemini')),
    model           text        CHECK (model IS NULL OR model ~ '^[A-Za-z0-9._-]{1,64}$'),
    status          text        NOT NULL CHECK (status IN (
                                    'ready', 'needs_confirmation', 'rejected', 'clarify',
                                    'unsupported', 'llm_unavailable', 'invalid_output')),
    error_code      text        CHECK (error_code IS NULL OR error_code ~ '^[a-z_]{1,40}$'),
    latency_ms      integer     NOT NULL CHECK (latency_ms >= 0),
    input_tokens    integer     CHECK (input_tokens IS NULL OR input_tokens >= 0),
    output_tokens   integer     CHECK (output_tokens IS NULL OR output_tokens >= 0),
    validation      jsonb       NOT NULL CHECK (jsonb_typeof(validation) = 'object'),
    policy_version  text        NOT NULL CHECK (policy_version <> ''),
    plan_id         text,
    PRIMARY KEY (home_id, id),
    FOREIGN KEY (home_id, plan_id) REFERENCES plans (home_id, id) ON DELETE RESTRICT
);

CREATE INDEX ai_interactions_home_created ON ai_interactions (home_id, created_at DESC, id DESC);

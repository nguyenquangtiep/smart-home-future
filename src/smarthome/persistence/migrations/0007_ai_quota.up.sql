-- 0007: AI provider quota ledger (V5.0.2) and the demo-session binding of plans.
--
-- ai_quota_attempts: one row per reserved provider call. A row is written before the call, under
-- a transaction-scoped advisory lock, only if every limit still allows it. Keys are HMAC digests
-- (server key) of the account, the demo session or the trusted peer address: no raw IP address,
-- session identifier, request text or reply is stored. Rows are bounded by the daily budgets.
CREATE TABLE ai_quota_attempts (
    id               text        PRIMARY KEY CHECK (id <> ''),
    created_at       timestamptz NOT NULL,
    quota_day        date        NOT NULL,
    pool             text        NOT NULL CHECK (pool IN ('private', 'demo')),
    subject_key      text        NOT NULL CHECK (subject_key ~ '^[0-9a-f]{32}$'),
    network_key      text        CHECK (network_key IS NULL OR network_key ~ '^[0-9a-f]{32}$'),
    state            text        NOT NULL CHECK (state IN ('in_flight', 'completed', 'released')),
    estimated_tokens integer     NOT NULL CHECK (estimated_tokens >= 0),
    input_tokens     integer     CHECK (input_tokens IS NULL OR input_tokens >= 0),
    output_tokens    integer     CHECK (output_tokens IS NULL OR output_tokens >= 0),
    finished_at      timestamptz
);

CREATE INDEX ai_quota_attempts_day ON ai_quota_attempts (quota_day);
CREATE INDEX ai_quota_attempts_created ON ai_quota_attempts (created_at);

-- Refused reservations are counted, not stored one by one, so a flood of refused requests
-- cannot grow the table: at most one row per day, pool and limit.
CREATE TABLE ai_quota_denials (
    quota_day date    NOT NULL,
    pool      text    NOT NULL CHECK (pool IN ('private', 'demo')),
    scope     text    NOT NULL CHECK (scope ~ '^[a-z_]{1,40}$'),
    count     integer NOT NULL CHECK (count >= 0),
    PRIMARY KEY (quota_day, pool, scope)
);

-- A plan created by a public demo session can be read, approved, rejected and run only by that
-- same session: demo accounts are shared by every visitor. SHA-256 of the session id; NULL for
-- private accounts and for every plan stored before this migration.
ALTER TABLE plans ADD COLUMN session_binding text
    CHECK (session_binding IS NULL OR session_binding ~ '^[0-9a-f]{64}$');

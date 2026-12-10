-- 0009: demo visitor binding for commands and scenes (V5.0.4). Additive only.
--
-- A public demo session may now confirm its own sensitive simulator commands and manage its own
-- scenes. Demo accounts are shared by every visitor, so each record created by a demo session
-- stores the visitor it belongs to: a SHA-256 digest of the visitor's group token, never the token
-- or a session identifier. NULL for household records and for every row written before this
-- migration. Only the same visitor can confirm such a command or change such a scene.
ALTER TABLE commands ADD COLUMN session_binding text
    CHECK (session_binding IS NULL OR session_binding ~ '^[0-9a-f]{64}$');

ALTER TABLE scenes ADD COLUMN session_binding text
    CHECK (session_binding IS NULL OR session_binding ~ '^[0-9a-f]{64}$');

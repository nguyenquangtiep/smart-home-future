-- Destroys the AI quota ledger and the demo-session binding of plans. 0001 to 0006 are untouched.
-- Run it only together with an application version that expects schema 6.
ALTER TABLE plans DROP COLUMN session_binding;
DROP TABLE ai_quota_denials;
DROP TABLE ai_quota_attempts;

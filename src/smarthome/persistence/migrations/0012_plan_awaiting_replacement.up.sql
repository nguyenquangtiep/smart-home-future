-- 0012: plan status awaiting_replacement (ADR 0016, 19). Additive: widens the status CHECK only.
--
-- A pending plan whose correction is incomplete moves to awaiting_replacement. It stays unchanged,
-- can never be approved or run, and still expires on its own time. Existing rows are unaffected.
-- The constraint name is PostgreSQL's default for the inline CHECK in 0005_plans; this has not been
-- verified on a PostgreSQL server in this repository (release requirement).

ALTER TABLE plans DROP CONSTRAINT plans_status_check;
ALTER TABLE plans ADD CONSTRAINT plans_status_check CHECK (status IN (
    'pending_approval', 'approved', 'executing', 'succeeded',
    'stopped', 'blocked', 'rejected', 'expired', 'interrupted', 'awaiting_replacement'));

-- 0011: plan notes (ADR 0015, section 13.1). Additive only.
--
-- A pending plan now carries the lines the person reads before approving: excluded devices, state
-- conditions, the current state of each step and warnings. The lines are stored with the plan and
-- covered by its digest, so an approval binds them. Existing plans get an empty list.

ALTER TABLE plans ADD COLUMN plan_notes jsonb NOT NULL DEFAULT '[]'::jsonb;

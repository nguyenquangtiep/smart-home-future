-- 0012 down: remove awaiting_replacement. Refuses to run while any plan holds that status, so no
-- held plan is silently turned into an executable or unknown state.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM plans WHERE status = 'awaiting_replacement') THEN
        RAISE EXCEPTION 'plans awaiting replacement exist: cancel or let them expire before rolling back 0012';
    END IF;
END
$$;

ALTER TABLE plans DROP CONSTRAINT plans_status_check;
ALTER TABLE plans ADD CONSTRAINT plans_status_check CHECK (status IN (
    'pending_approval', 'approved', 'executing', 'succeeded',
    'stopped', 'blocked', 'rejected', 'expired', 'interrupted'));

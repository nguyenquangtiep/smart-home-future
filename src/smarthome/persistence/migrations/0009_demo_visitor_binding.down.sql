-- Restores schema 8. Drops the visitor binding: records created by demo visitors then belong to
-- nobody in particular, so every visitor could see them. Run only with an application version
-- that expects schema 8, and only after a backup (see docs/10_devops/DATABASE_BACKUP_RECOVERY.md).
ALTER TABLE scenes DROP COLUMN session_binding;
ALTER TABLE commands DROP COLUMN session_binding;

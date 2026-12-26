"""Scoped Phase 4 approvals operate only while the global safe revision is unchanged."""

from datetime import UTC, datetime


def now():
    return datetime.now(UTC)


def safe_controls(repo, db):
    flags = repo.settings(db, lock=True)
    if flags["automation_enabled"] or not flags["dry_run"] or repo.active_test(db):
        return None
    if db.execute("SELECT 1 FROM conversation_approvals WHERE stopped_at IS NULL").fetchone():
        return None
    return flags


def blocked(flags):
    return flags["blocked_until"] is not None and flags["blocked_until"] > now()

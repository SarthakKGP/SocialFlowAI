"""Keyword evaluation and approved single-event dispatch."""

import re
import unicodedata
from datetime import UTC, datetime, timedelta

import psycopg

from backend.diagnostics import emit
from backend.meta import MetaClient, MetaError
from backend.repository import Repository


def matches_keywords(text: str, keywords: list[str]) -> bool:
    normalized = unicodedata.normalize("NFKC", text).casefold()
    for keyword in keywords:
        words = unicodedata.normalize("NFKC", keyword).casefold().split()
        if words:
            phrase = r"\s+".join(re.escape(word) for word in words)
            if re.search(rf"(?<!\w){phrase}(?!\w)", normalized):
                return True
    return False


def process_one(repo: Repository, account: str) -> bool:
    metadata = {}
    try:
        with repo.connect() as db:
            repo.expire_test(db)
            repo.expire_dm(db)
            event = repo.next_event(db, account)
            if event is None:
                return False
            kind = "message" if event["kind"] == "message" else "comment"
            metadata = {"event_id": event["id"], "event_type": kind}
            if kind == "message":
                repo.record_message(db, event)
                outcome, rule_id = "inbound_recorded", None
            else:
                outcome, rule_id = _evaluate(repo, db, event)
            repo.complete_event(db, event["id"], outcome, rule_id)
    except psycopg.Error:
        emit("webhook_worker", **metadata, outcome="failed", reason="database_error")
        raise
    safe_outcome = outcome if outcome in {
        "inbound_recorded", "self_comment", "nested_comment", "unsupported_media", "missing_media",
        "global_disabled", "rule_disabled", "no_match", "dry_run", "awaiting_approval",
        "live_test_not_armed", "outside_live_test", "received_before_cutoff", "invalid_receipt_time",
    } else "unknown"
    emit("webhook_worker", **metadata, outcome=safe_outcome)
    return True


def _evaluate(repo, db, event: dict) -> tuple[str, int | None]:
    reason = event["excluded_reason"]
    if reason:
        return reason, None
    settings = repo.settings(db)
    if not settings["automation_enabled"]:
        return "global_disabled", None
    approval = None
    if not settings["dry_run"]:
        approval = repo.active_test(db)
        if not approval or approval["expired"]:
            return "live_test_not_armed", None
        if _scope_failure(event, approval) or approval["event_id"] not in (None, event["id"]):
            return "outside_live_test", None
        failure = _receipt_failure(event["received_at"], approval, datetime.now(UTC))
        if failure:
            return failure, None
    matching = [
        rule for rule in repo.rules(db, event["account_id"], event["media_id"])
        if (approval is None or (
            rule["id"] == approval["rule_id"] and rule["updated_at"] == approval["rule_updated_at"]
        )) and matches_keywords(event["body"], rule["keywords"])
    ]
    rule = next((rule for rule in matching if rule["enabled"]), None)
    if rule is None:
        return ("rule_disabled" if matching else "no_match"), None
    outcome = "dry_run" if settings["dry_run"] else "awaiting_approval"
    return outcome, rule["id"]


def _scope_failure(event: dict, approval: dict) -> str | None:
    if event["account_id"] != approval["account_id"]:
        return "unauthorized_account"
    if event["actor_id"] != approval["customer_id"]:
        return "unauthorized_customer"
    if event["media_id"] != approval["media_id"]:
        return "unauthorized_media"
    if event["body"] != approval["marker"]:
        return "incorrect_test_marker"
    return None


def _aware_timestamp(value: object) -> bool:
    return isinstance(value, datetime) and value.tzinfo is not None and value.utcoffset() is not None


def _receipt_failure(received_at: object, approval: dict, now: datetime) -> str | None:
    if not _aware_timestamp(received_at) or received_at > now:
        return "invalid_receipt_time"
    if received_at < approval["cutoff_at"]:
        return "received_before_cutoff"
    return None


def _creation_failure(created_at: object, approval: dict, now: datetime) -> str | None:
    if not _aware_timestamp(created_at) or created_at > now:
        return "invalid_comment_timestamp"
    if created_at < approval["cutoff_at"]:
        return "comment_before_cutoff"
    if now - created_at > timedelta(minutes=approval["max_age_minutes"]):
        return "comment_too_old"
    return None


def _candidate(repo, db, account, customer, event_id, action, *, test_id=None):
    repo.settings(db, lock=True)
    approval = repo.active_test(db)
    if approval and approval["expired"]:
        repo.close_test(db, approval["id"], "expired")
        return "approval_expired", None, None
    settings = repo.settings(db)
    if not settings["automation_enabled"]:
        return "global_disabled", None, None
    if settings["dry_run"]:
        return "dry_run", None, None
    if not approval or (test_id is not None and approval["id"] != test_id):
        return "live_test_not_armed", None, None
    if approval["account_id"] != account:
        return "unauthorized_account", None, None
    if not customer or customer == account or customer != approval["customer_id"]:
        return "unauthorized_customer", None, None
    if approval["event_id"] not in (None, event_id):
        return "different_test_event", None, None
    event = repo.live_event(db, account, event_id, lock=True)
    if event is None:
        return "not_a_matched_comment", None, None
    failure = _scope_failure(event, approval)
    if failure:
        return failure, None, None
    if repo.has_attempt(db, event_id, action):
        return "already_attempted", None, None
    if repo.has_in_flight_attempt(db, event_id):
        return "action_in_flight", None, None
    now = datetime.now(UTC)
    if now >= approval["expires_at"]:
        repo.close_test(db, approval["id"], "expired")
        return "approval_expired", None, None
    failure = _receipt_failure(event["received_at"], approval, now)
    if failure is None and (
        event["rule_id"] != approval["rule_id"] or event["rule_updated_at"] != approval["rule_updated_at"]
        or not event["enabled"] or not event[f"{action}_reply"]
        or not matches_keywords(event["body"], event["keywords"])
        or event["rule_media_id"] not in (None, event["media_id"])
    ):
        failure = "rule_no_longer_eligible"
    if failure is None and settings["blocked_until"] and settings["blocked_until"] > now:
        failure = "provider_cooldown"
    if failure is None and repo.recent_attempts(db) >= settings["writes_per_minute"]:
        failure = "local_rate_limit"
    if failure:
        repo.close_test(db, approval["id"], failure)
        return failure, None, None
    return "eligible", event, approval


def dispatch_approved(
    repo: Repository, client: MetaClient, account: str, customer: str, event_id: int, action: str,
) -> str:
    if action not in {"public", "private"} or account != client.settings.account_id:
        return "invalid_dispatch"
    # Session lock covers the read and write without holding a transaction open.
    # Revocation and the kill switch can still take the separate settings lock.
    with repo.connect() as guard:
        guard.autocommit = True
        if not guard.execute("SELECT pg_try_advisory_lock(367142803) AS acquired").fetchone()["acquired"]:
            return "action_in_flight"
        return _dispatch(repo, client, account, customer, event_id, action)


def _dispatch(repo, client, account, customer, event_id, action) -> str:
    with repo.connect() as db:
        result, event, approval = _candidate(repo, db, account, customer, event_id, action)
        if event is None:
            return result
        repo.bind_test(db, approval["id"], event_id)

    preflight_error = None
    created_at = None
    try:
        created_at = client.comment_created_at(event["external_id"])
    except MetaError as error:
        preflight_error = error

    # A committed reservation blocks replay even if the process exits before
    # saving the response. No transaction is held across a Graph call.
    with repo.connect() as db:
        result, event, approval = _candidate(repo, db, account, customer, event_id, action, test_id=approval["id"])
        if event is None:
            return result
        if preflight_error:
            outcome = preflight_error.outcome
            if preflight_error.kind == "invalid_comment_timestamp":
                outcome = "invalid_comment_timestamp"
            elif outcome == "unknown":
                outcome = "comment_check_failed"
            repo.apply_meta_outcome(db, outcome)
            repo.close_test(db, approval["id"], outcome)
            return outcome
        failure = _creation_failure(created_at, approval, datetime.now(UTC))
        if failure:
            repo.close_test(db, approval["id"], failure)
            return failure
        repo.reserve(db, event_id, action)

    now = datetime.now(UTC)
    failure = _receipt_failure(event["received_at"], approval, now) or _creation_failure(created_at, approval, now)
    if now >= approval["expires_at"]:
        failure = "expired"
    if not failure and action == "private" and not _recent_comment(created_at):
        failure = "private_window_closed"
    if failure:
        repo.finish(approval["id"], event_id, action, failure)
        return failure
    try:
        send = client.public_reply if action == "public" else client.private_reply
        provider_id = send(event["external_id"], event[f"{action}_reply"])
    except MetaError as error:
        repo.finish(approval["id"], event_id, action, error.outcome,
                    status=error.status, code=error.code, subcode=error.subcode)
        return error.outcome
    repo.finish(approval["id"], event_id, action, "sent", provider_id=provider_id)
    return "sent"


def _recent_comment(created_at: datetime) -> bool:
    age = datetime.now(UTC) - created_at
    return timedelta(0) <= age < timedelta(days=7)

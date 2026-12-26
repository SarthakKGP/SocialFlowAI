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
    matching = [
        rule for rule in repo.rules(db, event["account_id"], event["media_id"])
        if matches_keywords(event["body"], rule["keywords"])
    ]
    rule = next((rule for rule in matching if rule["enabled"]), None)
    if rule is None:
        return ("rule_disabled" if matching else "no_match"), None
    outcome = "dry_run" if settings["dry_run"] else "awaiting_approval"
    return outcome, rule["id"]


def _candidate(repo, db, account, customer, event_id, action, *, lock=False):
    settings = repo.settings(db, lock=lock)
    if not settings["automation_enabled"]:
        return "global_disabled", None
    if settings["dry_run"]:
        return "dry_run", None
    if repo.has_attempt(db, event_id, action):
        return "already_attempted", None
    if settings["blocked_until"] and settings["blocked_until"] > datetime.now(UTC):
        return "provider_cooldown", None
    event = repo.live_event(db, account, event_id, lock=lock)
    if event is None:
        return "not_a_matched_comment", None
    if not customer or event["actor_id"] != customer or customer == account:
        return "unauthorized_customer", None
    if not event["enabled"] or not matches_keywords(event["body"], event["keywords"]) or (
        event["rule_media_id"] and event["rule_media_id"] != event["media_id"]
    ):
        return "rule_no_longer_eligible", None
    if not event[f"{action}_reply"]:
        return "no_template", None
    if repo.recent_attempts(db) >= settings["writes_per_minute"]:
        return "local_rate_limit", None
    return "eligible", event


def dispatch_approved(
    repo: Repository, client: MetaClient, account: str, customer: str, event_id: int, action: str,
) -> str:
    if action not in {"public", "private"} or account != client.settings.account_id:
        return "invalid_dispatch"
    with repo.connect() as db:
        result, event = _candidate(repo, db, account, customer, event_id, action)
    if event is None:
        return result

    error = None
    created_at = None
    if action == "private":
        try:
            created_at = client.comment_created_at(event["external_id"])
        except MetaError as failure:
            error = failure

    # A committed reservation blocks replay even if the process exits before
    # saving the response. No transaction is held across a Graph call.
    with repo.connect() as db:
        result, event = _candidate(repo, db, account, customer, event_id, action, lock=True)
        if event is None:
            return result
        repo.reserve(db, event_id, action)

    if error:
        return _record_error(repo, event_id, action, error, preflight=True)
    if created_at is not None and not _recent_comment(created_at):
        repo.finish(event_id, action, "private_window_closed")
        return "private_window_closed"
    try:
        send = client.public_reply if action == "public" else client.private_reply
        provider_id = send(event["external_id"], event[f"{action}_reply"])
    except MetaError as failure:
        return _record_error(repo, event_id, action, failure)
    repo.finish(event_id, action, "sent", provider_id=provider_id)
    return "sent"


def _recent_comment(created_at: datetime) -> bool:
    age = datetime.now(UTC) - created_at
    return timedelta(0) <= age < timedelta(days=7)


def _record_error(repo, event_id, action, error: MetaError, *, preflight=False) -> str:
    outcome = error.outcome
    if preflight and outcome == "unknown":
        outcome = "comment_check_failed"
    repo.finish(
        event_id, action, outcome, status=error.status, code=error.code, subcode=error.subcode,
    )
    return outcome

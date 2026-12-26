"""Normalize only the Instagram webhook fields needed in Phase 1."""

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime


@dataclass(frozen=True)
class Event:
    account_id: str
    kind: str
    external_id: str
    actor_id: str
    occurred_at: datetime | None
    text: str = field(repr=False)
    media_id: str | None = None
    excluded_reason: str | None = None
    received_at: datetime | None = None


@dataclass
class EventDiagnostics:
    event_types: Counter[str] = field(default_factory=Counter)
    accounts: Counter[str] = field(default_factory=Counter)
    ignored: Counter[str] = field(default_factory=Counter)


def _obj(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _items(value: object) -> list:
    return value if isinstance(value, list) else []


def _text(value: object, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    # PostgreSQL text cannot contain NUL or surrogate code points.
    return re.sub(r"[\x00\ud800-\udfff]", " ", value[:limit])


def numeric_id(value: object) -> str:
    return value if isinstance(value, str) and re.fullmatch(r"[0-9]{1,40}", value) else ""


def _timestamp(value: object, *, milliseconds: bool) -> datetime | None:
    if type(value) is not int or value <= 0:
        return None
    try:
        return datetime.fromtimestamp(value / 1000 if milliseconds else value, UTC)
    except (OSError, OverflowError, ValueError):
        return None


def _comment(change: dict, account: str, username: str, delivery: datetime | None) -> Event | str:
    value = _obj(change.get("value"))
    actor = _obj(value.get("from"))
    documented_id = numeric_id(value.get("comment_id"))
    reference_id = numeric_id(value.get("id"))
    if documented_id and reference_id and documented_id != reference_id:
        return "conflicting_comment_ids"
    comment_id = documented_id or reference_id
    actor_id = numeric_id(actor.get("id"))
    media = _obj(value.get("media"))
    if not comment_id or not actor_id:
        return "missing_comment_or_author_id"
    reason = None
    if actor_id in {account, numeric_id(actor.get("self_ig_scoped_id"))} or (
        username and _text(actor.get("username"), 30).casefold() == username
    ):
        reason = "self_comment"
    elif value.get("parent_id"):
        reason = "nested_comment"
    elif media.get("ad_id") or media.get("media_product_type") not in (None, "FEED", "REELS"):
        reason = "unsupported_media"
    elif not numeric_id(media.get("id")):
        reason = "missing_media"
    return Event(
        account, "comment", comment_id, actor_id, delivery, _text(value.get("text"), 4096),
        numeric_id(media.get("id")) or None, reason,
    )


def _message(item: dict, account: str) -> Event | str:
    message = _obj(item.get("message"))
    sender = numeric_id(_obj(item.get("sender")).get("id"))
    recipient = numeric_id(_obj(item.get("recipient")).get("id"))
    mid = message.get("mid")
    stamp = _timestamp(item.get("timestamp"), milliseconds=True)
    if not isinstance(mid, str) or not mid or _text(mid, 512) != mid or stamp is None or stamp > datetime.now(UTC):
        return "invalid_message_id_or_timestamp"
    if not sender:
        return "missing_message_sender"
    if sender == account or any(message.get(flag) for flag in ("is_echo", "is_self", "is_self_reply")):
        return "self_message"
    if recipient != account:
        return "message_recipient_mismatch"
    if message.get("is_deleted"):
        return "deleted_message"
    return Event(account, "message", mid, sender, stamp, _text(message.get("text"), 4096))


def _notifications(entry: dict, diagnostics: EventDiagnostics):
    for name in ("changes", "messaging"):
        if name in entry and not isinstance(entry[name], list):
            diagnostics.ignored[f"malformed_{name}"] += 1
    for raw_change in _items(entry.get("changes")):
        change = _obj(raw_change)
        kind = change.get("field")
        if kind == "comments":
            yield "comment", change
        elif kind == "messages":
            yield "message", _obj(change.get("value"))
        else:
            yield "unsupported", {}
    for raw_message in _items(entry.get("messaging")):
        yield "message", _obj(raw_message)


def parse_events(
    payload: dict, account: str, username: str = "", diagnostics: EventDiagnostics | None = None,
) -> list[Event]:
    diagnostics = diagnostics if diagnostics is not None else EventDiagnostics()
    if payload.get("object") != "instagram":
        diagnostics.ignored["unsupported_object"] += 1
        return []
    events = []
    entries = _items(payload.get("entry"))
    if not entries:
        diagnostics.ignored["empty_envelope"] += 1
    for entry in entries:
        if not isinstance(entry, dict):
            diagnostics.ignored["malformed_entry"] += 1
            continue
        entry_id = entry.get("id")
        matches = entry_id == account
        diagnostics.accounts["match" if matches else "mismatch"] += 1
        if not matches:
            reason = "account_id_mismatch" if entry_id else "missing_account_id"
            diagnostics.ignored[reason] += 1
        notifications = list(_notifications(entry, diagnostics))
        if matches and not notifications:
            diagnostics.ignored["empty_entry"] += 1
        for kind, item in notifications:
            diagnostics.event_types[kind] += 1
            if not matches:
                continue
            if kind == "comment":
                parsed = _comment(item, account, username, _timestamp(entry.get("time"), milliseconds=False))
            elif kind == "message":
                parsed = _message(item, account)
            else:
                parsed = "unsupported_field"
            if isinstance(parsed, Event):
                events.append(parsed)
            else:
                diagnostics.ignored[parsed] += 1
    return events

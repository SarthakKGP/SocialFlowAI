"""Normalize only the Instagram webhook fields needed in Phase 1."""

import re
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


def _comment(change: dict, account: str, username: str, delivery: datetime | None) -> Event | None:
    value = _obj(change.get("value"))
    actor = _obj(value.get("from"))
    documented_id = numeric_id(value.get("comment_id"))
    reference_id = numeric_id(value.get("id"))
    if documented_id and reference_id and documented_id != reference_id:
        return None
    comment_id = documented_id or reference_id
    actor_id = numeric_id(actor.get("id"))
    media = _obj(value.get("media"))
    if not comment_id or not actor_id:
        return None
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


def _message(item: dict, account: str) -> Event | None:
    message = _obj(item.get("message"))
    sender = numeric_id(_obj(item.get("sender")).get("id"))
    recipient = numeric_id(_obj(item.get("recipient")).get("id"))
    mid = message.get("mid")
    stamp = _timestamp(item.get("timestamp"), milliseconds=True)
    if not isinstance(mid, str) or not mid or _text(mid, 512) != mid or stamp is None:
        return None
    if not sender or sender == account or recipient != account or any(
        message.get(flag) for flag in ("is_echo", "is_self", "is_self_reply", "is_deleted")
    ):
        return None
    return Event(account, "message", mid, sender, stamp, _text(message.get("text"), 4096))


def parse_events(payload: dict, account: str, username: str = "") -> list[Event]:
    if payload.get("object") != "instagram":
        return []
    events = []
    for raw_entry in _items(payload.get("entry")):
        entry = _obj(raw_entry)
        if entry.get("id") != account:
            continue
        delivery = _timestamp(entry.get("time"), milliseconds=False)
        for raw_change in _items(entry.get("changes")):
            change = _obj(raw_change)
            if change.get("field") == "comments":
                event = _comment(change, account, username, delivery)
            elif change.get("field") == "messages":
                event = _message(_obj(change.get("value")), account)
            else:
                continue
            if event:
                events.append(event)
        for raw_message in _items(entry.get("messaging")):
            event = _message(_obj(raw_message), account)
            if event:
                events.append(event)
    return events

import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from backend.automation import _recent_comment, matches_keywords
from backend.config import MetaSettings
from backend.meta import MetaClient, MetaError


@pytest.mark.parametrize(("text", "matches"), [
    ("Tell me about #Python!", True),
    ("ＰＹＴＨＯＮ?", True),
    ("pythonic", False),
    ("python_3", False),
    ("python3", False),
    ("I want DATA\n science.", True),
    ("JavaScript", False),
])
def test_keywords(text, matches):
    assert matches_keywords(text, ["PYTHON", "data science"]) is matches


def test_private_window_uses_creation_time():
    now = datetime.now(UTC)
    assert _recent_comment(now - timedelta(days=6))
    assert not _recent_comment(now - timedelta(days=7))
    assert not _recent_comment(now + timedelta(seconds=30))


def test_unified_login_write_construction():
    expected = iter([
        ("/v27.0/999/replies", {"message": "Public"}, {"id": "456"}),
        ("/v27.0/123/messages", {"recipient": {"comment_id": "999"}, "message": {"text": "Private"}},
         {"recipient_id": "555", "message_id": "789"}),
        ("/v27.0/123/subscribed_apps", None, {"success": True}),
    ])

    def reply(request):
        path, body, result = next(expected)
        assert request.method == "POST"
        assert request.url.host == "graph.facebook.com" and request.url.path == path
        assert request.headers["authorization"] == "Bearer fixture-access-token"
        assert not request.url.query
        if body is None:
            assert request.content == b"subscribed_fields=comments%2Cmessages"
        else:
            assert json.loads(request.content) == body
        return httpx.Response(200, json=result)

    with httpx.Client(transport=httpx.MockTransport(reply)) as http:
        client = MetaClient(MetaSettings("123", "fixture-access-token"), http)
        assert client.public_reply("999", "Public") == "456"
        assert client.private_reply("999", "Private") == "789"
        assert client.subscribe_webhooks() is None
    assert list(expected) == []


@pytest.mark.parametrize(("status", "code", "subcode", "outcome"), [
    (403, 10, None, "missing_permission"),
    (400, 190, 463, "invalid_token"),
    (429, 4, None, "rate_limited"),
    (400, 100, 33, "comment_unavailable"),
    (500, 2, None, "unknown"),
    (200, None, None, "unknown"),
])
def test_write_outcome_contains_safe_codes_only(status, code, subcode, outcome):
    def reply(_request):
        payload = {"error": {"code": code, "error_subcode": subcode, "message": "sensitive fixture"}}
        return httpx.Response(status, json=payload if code else {})
    with httpx.Client(transport=httpx.MockTransport(reply)) as http, pytest.raises(MetaError) as caught:
        MetaClient(MetaSettings("123", "fixture"), http).public_reply("999", "Public")
    assert caught.value.outcome == outcome
    assert "sensitive fixture" not in str(caught.value.details())


def test_invalid_comment_id_makes_no_request():
    with httpx.Client(transport=httpx.MockTransport(lambda _: pytest.fail("unexpected request"))) as http:
        with pytest.raises(MetaError, match="invalid_comment_id"):
            MetaClient(MetaSettings("123", "fixture"), http).public_reply("../wrong", "Public")

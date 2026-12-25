import asyncio
import hmac
import json

import httpx
import psycopg
import pytest

from backend.config import WebhookSettings
from backend.events import parse_events
from backend.webhooks import PATH, app

SECRET = "fixture-app-secret"
VERIFY = "fixture-verify-token"


@pytest.fixture(autouse=True)
def webhook_settings(monkeypatch):
    monkeypatch.setattr(
        WebhookSettings, "load", lambda: WebhookSettings("100", VERIFY, SECRET, "business")
    )


def request(method, path=PATH, **kwargs):
    async def call():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await client.request(method, path, **kwargs)
    return asyncio.run(call())


def sign(body: bytes) -> str:
    return "sha256=" + hmac.digest(SECRET.encode(), body, "sha256").hex()


def envelope(value=None):
    return {"object": "instagram", "entry": [{
        "id": "100", "time": 1780000000, "changes": [
            {"field": "comments", "value": value if value is not None else {
                "comment_id": "101", "from": {"id": "200", "username": "customer"},
                "text": "Python!", "media": {"id": "300", "media_product_type": "REELS"},
            }}
        ]
    }]}


@pytest.mark.parametrize(("mode", "token", "want"), [
    ("subscribe", VERIFY, 200),
    ("subscribe", "wrong", 403),
    ("wrong", VERIFY, 400),
])
def test_challenge(mode, token, want):
    response = request("GET", params={
        "hub.mode": mode, "hub.verify_token": token, "hub.challenge": "123456"
    })
    assert response.status_code == want
    if want == 200:
        assert response.text == "123456"


def test_bad_signature_never_enqueues(monkeypatch):
    def fail(_events):
        pytest.fail("Unauthenticated event reached storage")
    monkeypatch.setattr("backend.webhooks._persist", fail)
    original = json.dumps(envelope()).encode()
    response = request("POST", content=original + b" ", headers={"X-Hub-Signature-256": sign(original)})
    assert response.status_code == 403
    assert request("POST", content=original).status_code == 403


def test_valid_signature_passes_only_normalized_event(monkeypatch):
    seen = []
    def persist(events):
        seen.extend(events)
        return len(events)
    monkeypatch.setattr("backend.webhooks._persist", persist)
    body = b" \n" + json.dumps(envelope()).encode() + b"\n"
    response = request("POST", content=body, headers={"X-Hub-Signature-256": sign(body)})
    assert response.status_code == 200 and response.json() == {"accepted": 1}
    assert seen[0].external_id == "101" and seen[0].text == "Python!"


@pytest.mark.parametrize(("body", "status"), [
    (b"{bad", 400),
    (b'{"object":"instagram","entry":{}}', 400),
    (b'{"object":"page","entry":[]}', 200),
    (b'{"object":"instagram","entry":[{"id":"999"}, {}]}', 200),
    (b"x" * (1024 * 1024 + 1), 413),
])
def test_invalid_and_unsupported_payloads(body, status):
    response = request("POST", content=body, headers={"X-Hub-Signature-256": sign(body)})
    assert response.status_code == status
    if status == 200:
        assert response.json() == {"accepted": 0}


def test_db_failure_returns_retryable_503_without_details(monkeypatch):
    def persist(_events):
        raise psycopg.OperationalError("fixture-sensitive-value")
    monkeypatch.setattr("backend.webhooks._persist", persist)
    body = json.dumps(envelope()).encode()
    response = request("POST", content=body, headers={"X-Hub-Signature-256": sign(body)})
    assert response.status_code == 503
    assert "fixture-sensitive-value" not in response.text


def test_tunnel_origin_serves_only_the_callback():
    for path in ("/api/health", "/docs", "/openapi.json", "/api/webhooks/instagram/"):
        assert request("GET", path).status_code == 404


def test_self_and_echo_classification():
    payload = envelope({"comment_id": "101", "from": {"id": "998", "username": "Business"},
                        "text": "PYTHON", "media": {"id": "300"}})
    payload["entry"][0]["messaging"] = [
        {"sender": {"id": "998"}, "recipient": {"id": "100"}, "timestamp": 1780000000000,
         "message": {"mid": "echo", "is_echo": True}},
        {"sender": {"id": "200"}, "recipient": {"id": "100"}, "timestamp": 1780000000000,
         "message": {"mid": "inbound", "text": "Hello"}},
    ]
    events = parse_events(payload, "100", "business")
    assert [event.external_id for event in events] == ["101", "inbound"]
    assert events[0].excluded_reason == "self_comment"


def test_graph_reference_comment_id_and_message_change():
    payload = envelope({
        "id": "101", "from": {"id": "999", "self_ig_scoped_id": "999"},
        "media": {"id": "300"}, "text": "PYTHON",
    })
    payload["entry"][0]["changes"].append({"field": "messages", "value": {
        "sender": {"id": "200"}, "recipient": {"id": "100"}, "timestamp": 1780000000000,
        "message": {"mid": "m1", "text": "Hi"},
    }})
    events = parse_events(payload, "100")
    assert [event.external_id for event in events] == ["101", "m1"]
    assert events[0].excluded_reason == "self_comment"

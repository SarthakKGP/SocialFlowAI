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
    assert seen[0].received_at is not None and seen[0].received_at.utcoffset() is not None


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


def post_signed(payload):
    body = json.dumps(payload).encode()
    return request("POST", content=body, headers={"X-Hub-Signature-256": sign(body)})


def read_diagnostics(capsys):
    return [json.loads(line) for line in capsys.readouterr().out.splitlines()]


def test_signed_synthetic_account_is_logged_and_never_enqueued(monkeypatch, capsys):
    def fail(_events):
        pytest.fail("Unapproved account reached storage")

    monkeypatch.setattr("backend.webhooks._persist", fail)
    payload = envelope()
    payload["entry"][0]["id"] = "999876543210"
    value = payload["entry"][0]["changes"][0]["value"]
    value["text"] = "private fixture content"
    value["from"]["username"] = "private-fixture-user"
    signature = sign(json.dumps(payload).encode())
    assert post_signed(payload).json() == {"accepted": 0}
    records = read_diagnostics(capsys)
    assert [record["event"] for record in records] == [
        "webhook_received", "webhook_signature", "webhook_classified", "webhook_persistence",
    ]
    assert len({record["request_id"] for record in records}) == 1
    assert records[1]["outcome"] == "valid"
    assert records[2]["event_types"] == {"comment": 1}
    assert records[2]["accounts"] == {"mismatch": 1}
    assert records[2]["ignored"] == {"account_id_mismatch": 1}
    assert records[3]["outcome"] == "not_attempted"
    for secret in (SECRET, VERIFY, signature, "999876543210", "private fixture content", "private-fixture-user"):
        assert secret not in json.dumps(records)


def test_signature_failure_logs_no_event_metadata(capsys):
    body = json.dumps(envelope()).encode()
    for headers, reason in (
        ({}, "missing_signature_header"),
        ({"X-Hub-Signature-256": sign(body + b" ")}, "digest_mismatch"),
        ({"X-Hub-Signature-256": "private-invalid-header"}, "invalid_signature_header"),
    ):
        response = request("POST", content=body, headers=headers)
        assert response.status_code == 403
        records = read_diagnostics(capsys)
        assert [record["event"] for record in records] == ["webhook_received", "webhook_signature"]
        assert records[1]["outcome"] == "invalid"
        assert records[1]["reason"] == reason
        assert "private-invalid-header" not in json.dumps(records)


def test_mixed_batch_logs_only_allowlisted_types_and_ignored_reasons(monkeypatch, capsys):
    monkeypatch.setattr("backend.webhooks._persist", lambda events: len(events) - 1)
    payload = envelope()
    changes = payload["entry"][0]["changes"]
    changes.extend([
        changes[0],
        {"field": "arbitrary-secret-field"},
        {"field": "comments", "value": {}},
        {"field": "messages", "value": {}},
    ])
    assert post_signed(payload).json() == {"accepted": 1}
    records = read_diagnostics(capsys)
    assert records[2]["accounts"] == {"match": 1}
    assert records[2]["event_types"] == {"comment": 3, "unsupported": 1, "message": 1}
    assert records[2]["ignored"] == {
        "unsupported_field": 1, "missing_comment_or_author_id": 1, "invalid_message_id_or_timestamp": 1,
    }
    assert records[3]["outcome"] == "committed"
    assert records[3]["accepted"] == records[3]["duplicates"] == 1
    assert "arbitrary-secret-field" not in json.dumps(records)


def test_storage_failure_diagnostic_omits_exception_details(monkeypatch, capsys):
    def persist(_events):
        raise psycopg.OperationalError("sensitive-database-details")

    monkeypatch.setattr("backend.webhooks._persist", persist)
    assert post_signed(envelope()).status_code == 503
    records = read_diagnostics(capsys)
    assert records[-1]["outcome"] == "failed"
    assert records[-1]["reason"] == "storage_unavailable"
    assert "sensitive-database-details" not in json.dumps(records)

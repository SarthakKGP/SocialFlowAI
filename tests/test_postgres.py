"""Integration tests use disposable schemas on TEST_DATABASE_URL."""

import asyncio
import hmac
import json
import os
from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
from threading import Event as Signal
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo

from backend.automation import dispatch_approved, process_one
from backend.config import MetaSettings, WebhookSettings
from backend.events import Event
from backend.meta import MetaClient
from backend.repository import SAMPLE_RULE, Repository
from backend.webhooks import PATH, app

BUSINESS = "100"
CUSTOMER = "200"
MEDIA = "300"
MARKER = "PYTHON!"


@pytest.fixture
def repo():
    dsn = os.environ.get("TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL integration tests")
    schema_name = "socialflow_test_" + uuid4().hex
    schema = sql.Identifier(schema_name)
    with psycopg.connect(dsn, connect_timeout=3, autocommit=True) as db:
        db.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        try:
            isolated = Repository(make_conninfo(dsn, options=f"-c search_path={schema_name}"))
            isolated.initialize(BUSINESS)
            yield isolated
        finally:
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))


def comment(external_id="101", text="PYTHON!", exclusion=None):
    return Event(BUSINESS, "comment", external_id, CUSTOMER, datetime.now(UTC), text, "300", exclusion)


def run_comment(repo, event=None):
    assert repo.record_events([event or comment()]) == 1
    assert process_one(repo, BUSINESS)
    return repo.activity(BUSINESS)["events"][0]


def enable(repo, *, dry_run=True, rate=2):
    assert repo.set_rule_enabled(BUSINESS, SAMPLE_RULE, True)
    repo.set_controls(True, dry_run, rate)


def arm(repo, *, rate=2, max_age=15, ttl=15):
    assert repo.set_rule_enabled(BUSINESS, SAMPLE_RULE, True)
    repo.set_controls(None, None, rate)
    assert repo.arm_test(BUSINESS, CUSTOMER, MEDIA, MARKER, max_age, ttl) == "armed"


def fresh_meta(request):
    return httpx.Response(200, json={
        "id": request.url.path.rsplit("/", 1)[-1], "timestamp": datetime.now(UTC).isoformat(),
    })


def test_signed_webhook_commits_before_ack_and_replay_deduplicates(repo, monkeypatch, capsys):
    import backend.webhooks as webhook_module

    monkeypatch.setattr(webhook_module, "_persist", repo.record_events)
    monkeypatch.setattr(
        WebhookSettings, "load", lambda: WebhookSettings(BUSINESS, "test-verify", "fixture-secret")
    )
    body = json.dumps({"object": "instagram", "entry": [{
        "id": BUSINESS, "changes": [{"field": "comments", "value": {
            "comment_id": "101", "from": {"id": CUSTOMER}, "text": "python",
            "media": {"id": "300"},
        }}]
    }]}).encode()
    signature = "sha256=" + hmac.digest(b"fixture-secret", body, "sha256").hex()

    async def deliver_twice():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            for count in (1, 0):
                response = await client.post(PATH, headers={"X-Hub-Signature-256": signature}, content=body)
                assert response.status_code == 200 and response.json() == {"accepted": count}
                assert len(repo.activity(BUSINESS)["events"]) == 1

    asyncio.run(deliver_twice())
    assert process_one(repo, BUSINESS)
    assert not process_one(repo, BUSINESS)
    repo.initialize(BUSINESS)
    assert repo.activity(BUSINESS)["events"][0]["outcome"] == "global_disabled"
    records = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    persistence = [record for record in records if record["event"] == "webhook_persistence"]
    assert [(record["outcome"], record["accepted"], record["duplicates"]) for record in persistence] == [
        ("committed", 1, 0), ("duplicates_only", 0, 1),
    ]
    outcomes = [record for record in records if record["event"] == "webhook_worker"]
    assert len(outcomes) == 1
    assert outcomes[0]["event_type"] == "comment"
    assert outcomes[0]["outcome"] == "global_disabled"
    assert outcomes[0]["event_id"] == repo.activity(BUSINESS)["events"][0]["id"]


def test_worker_does_not_log_success_when_transaction_rolls_back(repo, monkeypatch, capsys):
    assert repo.record_events([comment(text="synthetic-private-worker-text")]) == 1

    def fail(*_args):
        raise psycopg.OperationalError("synthetic-private-worker-error")

    monkeypatch.setattr(repo, "complete_event", fail)
    with pytest.raises(psycopg.OperationalError):
        process_one(repo, BUSINESS)
    output = capsys.readouterr().out
    record = json.loads(output)
    assert record["event"] == "webhook_worker"
    assert record["outcome"] == "failed"
    assert record["reason"] == "database_error"
    assert "synthetic-private-worker-" not in output
    assert repo.activity(BUSINESS)["events"][0]["processed"] is False


@pytest.mark.parametrize(("state", "event", "outcome"), [
    ("off", comment(), "global_disabled"),
    ("rule_off", comment(), "rule_disabled"),
    ("on", comment(text="pythonic"), "no_match"),
    ("on", comment(exclusion="self_comment"), "self_comment"),
    ("on", comment(exclusion="nested_comment"), "nested_comment"),
    ("on", comment(), "dry_run"),
])
def test_rules_and_default_controls(repo, state, event, outcome):
    if state == "on":
        enable(repo)
    elif state == "rule_off":
        repo.set_controls(True, True, None)
    assert run_comment(repo, event)["outcome"] == outcome
    assert repo.activity(BUSINESS)["attempts"] == []


def test_message_replay_and_out_of_order_conversation_state(repo):
    later = datetime.now(UTC).replace(microsecond=0)
    earlier = later - timedelta(hours=1)
    for external, stamp in (("new", later), ("old", earlier), ("new", later)):
        repo.record_events([Event(BUSINESS, "message", external, CUSTOMER, stamp, "test message")])
        process_one(repo, BUSINESS)
    with repo.connect() as db:
        assert db.execute("SELECT last_inbound_at FROM conversations").fetchone()["last_inbound_at"] == later
        assert db.execute("SELECT count(*) AS total FROM messages").fetchone()["total"] == 2
    assert repo.activity(BUSINESS)["attempts"] == []


def test_ambiguous_write_is_reserved_before_call_and_never_replayed(repo):
    arm(repo)
    event_id = run_comment(repo)["id"]
    requests = []

    def ambiguous(request):
        requests.append(request.method)
        if request.method == "GET":
            return fresh_meta(request)
        assert repo.activity(BUSINESS)["attempts"][0]["outcome"] == "in_flight"
        raise httpx.ReadTimeout("unsafe provider details")

    with httpx.Client(transport=httpx.MockTransport(ambiguous)) as http:
        client = MetaClient(MetaSettings(BUSINESS, "fixture"), http)
        assert dispatch_approved(repo, client, BUSINESS, CUSTOMER, event_id, "public") == "unknown"
        assert repo.record_events([comment()]) == 0
        assert not process_one(repo, BUSINESS)
        assert dispatch_approved(repo, client, BUSINESS, CUSTOMER, event_id, "public") == "global_disabled"
    assert requests == ["GET", "POST"]
    assert repo.activity(BUSINESS)["attempts"][0]["outcome"] == "unknown"
    assert repo.activity(BUSINESS)["live_test"]["state"] == "unknown"
    assert repo.activity(BUSINESS)["controls"]["dry_run"] is True


def test_parallel_approval_reserves_only_one_send(repo):
    arm(repo)
    event_id = run_comment(repo)["id"]
    writes = []
    started, release = Signal(), Signal()

    def send(request):
        if request.method == "GET":
            return fresh_meta(request)
        writes.append(request.method)
        started.set()
        assert release.wait(10)
        return httpx.Response(200, json={"id": "91"})

    with httpx.Client(transport=httpx.MockTransport(send)) as http:
        client = MetaClient(MetaSettings(BUSINESS, "fixture"), http)
        def attempt():
            return dispatch_approved(repo, client, BUSINESS, CUSTOMER, event_id, "public")
        with ThreadPoolExecutor(max_workers=2) as workers:
            first = workers.submit(attempt)
            try:
                assert started.wait(10)
                assert workers.submit(attempt).result(timeout=10) == "action_in_flight"
            finally:
                release.set()
            assert first.result(timeout=10) == "sent"
    assert writes == ["POST"]


def test_preflight_rejects_old_meta_creation_time(repo):
    arm(repo)
    event_id = run_comment(repo)["id"]
    requests = []

    def reply(request):
        requests.append(request.method)
        assert request.method == "GET"
        assert request.url.params["fields"] == "id,timestamp"
        return httpx.Response(200, json={
            "id": "101", "timestamp": (datetime.now(UTC) - timedelta(days=8)).isoformat()
        })

    with httpx.Client(transport=httpx.MockTransport(reply)) as http:
        client = MetaClient(MetaSettings(BUSINESS, "fixture"), http)
        assert dispatch_approved(repo, client, BUSINESS, CUSTOMER, event_id, "private") == "comment_before_cutoff"
    assert requests == ["GET"]
    assert repo.activity(BUSINESS)["attempts"] == []
    assert repo.activity(BUSINESS)["live_test"]["state"] == "comment_before_cutoff"


def test_approved_public_and_private_actions_each_send_once(repo):
    arm(repo)
    event_id = run_comment(repo)["id"]
    requests = []

    def reply(request):
        requests.append((request.method, request.url.path))
        if request.method == "GET":
            return fresh_meta(request)
        return httpx.Response(200, json={"id": "94", "message_id": "95"})

    with httpx.Client(transport=httpx.MockTransport(reply)) as http:
        client = MetaClient(MetaSettings(BUSINESS, "fixture"), http)
        assert dispatch_approved(repo, client, BUSINESS, CUSTOMER, event_id, "public") == "sent"
        assert dispatch_approved(repo, client, BUSINESS, CUSTOMER, event_id, "public") == "already_attempted"
        assert dispatch_approved(repo, client, BUSINESS, CUSTOMER, event_id, "private") == "sent"
        assert dispatch_approved(repo, client, BUSINESS, CUSTOMER, event_id, "private") == "global_disabled"
    assert requests == [
        ("GET", "/v27.0/101"), ("POST", "/v27.0/101/replies"),
        ("GET", "/v27.0/101"), ("POST", "/v27.0/100/messages"),
    ]
    state = repo.activity(BUSINESS)
    assert state["live_test"]["state"] == "completed"
    assert state["controls"]["dry_run"] and not state["controls"]["automation_enabled"]
    assert len(state["attempts"]) == 2


def test_rule_edits_are_audited_and_reset_enablement(repo):
    enable(repo)
    repo.save_rule(BUSINESS, SAMPLE_RULE, ["Python course"], "999", "Public", None)
    with repo.connect() as db:
        rule = repo.rules(db, BUSINESS, "999")[0]
        assert rule["enabled"] is False
        assert rule["keywords"] == ["Python course"]
        audit = db.execute("""
            SELECT actor, operation, rule_enabled FROM automation_control_audit ORDER BY id
        """).fetchall()
    assert [row["operation"] for row in audit] == [
        "rule_state_changed", "settings_changed", "rule_saved_disabled",
    ]
    assert all(row["actor"] for row in audit)
    assert audit[-1]["rule_enabled"] is False


@pytest.mark.parametrize(("control", "customer", "want"), [
    ("dry", CUSTOMER, "dry_run"),
    ("off", CUSTOMER, "global_disabled"),
    ("on", "999", "unauthorized_customer"),
    ("disabled_rule", CUSTOMER, "rule_no_longer_eligible"),
])
def test_live_rechecks_controls(repo, control, customer, want):
    if control == "dry":
        enable(repo)
    else:
        arm(repo)
    event_id = run_comment(repo)["id"]
    if control == "off":
        repo.set_controls(False, None, None)
    if control == "disabled_rule":
        repo.set_rule_enabled(BUSINESS, SAMPLE_RULE, False)
    with httpx.Client(transport=httpx.MockTransport(lambda _: pytest.fail("unexpected API call"))) as http:
        client = MetaClient(MetaSettings(BUSINESS, "fixture"), http)
        assert dispatch_approved(repo, client, BUSINESS, customer, event_id, "public") == want
    assert repo.activity(BUSINESS)["attempts"] == []


@pytest.mark.parametrize(("status", "code", "want"), [
    (429, 4, "rate_limited"),
    (400, 190, "invalid_token"),
    (403, 10, "missing_permission"),
])
def test_graph_rejections_and_controls_are_persisted(repo, status, code, want):
    arm(repo)
    first = run_comment(repo)["id"]
    second = run_comment(repo, comment("102"))["id"]

    def reply(request):
        if request.method == "GET":
            return fresh_meta(request)
        if request.url.path.endswith("/101/replies"):
            return httpx.Response(status, json={"error": {"code": code, "message": "sensitive fixture"}})
        return httpx.Response(200, json={"id": "93"})

    with httpx.Client(transport=httpx.MockTransport(reply)) as http:
        client = MetaClient(MetaSettings(BUSINESS, "fixture"), http)
        assert dispatch_approved(repo, client, BUSINESS, CUSTOMER, first, "public") == want
        assert dispatch_approved(repo, client, BUSINESS, CUSTOMER, second, "public") == "global_disabled"
    state = repo.activity(BUSINESS)
    assert "sensitive fixture" not in str(state)
    assert state["live_test"]["state"] == want
    assert state["controls"]["provider_cooldown"] is (status == 429)


@pytest.mark.parametrize(("timestamp", "outcome"), [
    (None, "invalid_comment_timestamp"),
    ("malformed", "invalid_comment_timestamp"),
    ("2026-01-01T10:00:00", "invalid_comment_timestamp"),
    ("future", "invalid_comment_timestamp"),
    ("stale", "comment_too_old"),
])
def test_missing_invalid_future_or_stale_meta_timestamps(repo, timestamp, outcome):
    arm(repo, max_age=1)
    event_id = run_comment(repo)["id"]
    if timestamp == "future":
        timestamp = (datetime.now(UTC) + timedelta(minutes=1)).isoformat()
    elif timestamp == "stale":
        with repo.connect() as db:
            db.execute("UPDATE controlled_live_tests SET cutoff_at = now() - interval '5 minutes'")
        timestamp = (datetime.now(UTC) - timedelta(minutes=2)).isoformat()
    def reply(request):
        assert request.method == "GET"
        return httpx.Response(200, json={"id": "101", "timestamp": timestamp})

    with httpx.Client(transport=httpx.MockTransport(reply)) as http:
        client = MetaClient(MetaSettings(BUSINESS, "fixture"), http)
        assert dispatch_approved(repo, client, BUSINESS, CUSTOMER, event_id, "public") == outcome
    state = repo.activity(BUSINESS)
    assert state["live_test"]["state"] == outcome
    assert state["controls"]["dry_run"]
    assert not state["attempts"]


def test_worker_cannot_select_a_comment_received_before_cutoff(repo):
    arm(repo)
    delayed_insert = replace(comment(), received_at=datetime.now(UTC) - timedelta(minutes=2))
    assert run_comment(repo, delayed_insert)["outcome"] == "received_before_cutoff"


def test_worker_rejects_future_receipt_time(repo):
    arm(repo)
    future = replace(comment(), received_at=datetime.now(UTC) + timedelta(minutes=2))
    assert run_comment(repo, future)["outcome"] == "invalid_receipt_time"


def test_legacy_control_flags_cannot_bypass_the_approval_gate(repo):
    enable(repo, dry_run=False)
    event_id = run_comment(repo)["id"]
    assert repo.activity(BUSINESS)["events"][0]["outcome"] == "live_test_not_armed"
    with httpx.Client(transport=httpx.MockTransport(lambda _: pytest.fail("unexpected API call"))) as http:
        client = MetaClient(MetaSettings(BUSINESS, "fixture"), http)
        assert dispatch_approved(repo, client, BUSINESS, CUSTOMER, event_id, "public") == "live_test_not_armed"


@pytest.mark.parametrize(("field", "value"), [("media_id", "999"), ("body", "PYTHON wrong"), ("actor_id", "999")])
def test_worker_excludes_unapproved_media_marker_and_customer(repo, field, value):
    arm(repo)
    event_fields = {"body": "text"}
    event = replace(comment(), **{event_fields.get(field, field): value})
    assert run_comment(repo, event)["outcome"] == "outside_live_test"
    assert repo.activity(BUSINESS)["attempts"] == []


def test_dispatch_for_another_account_never_calls_meta(repo):
    arm(repo)
    event_id = run_comment(repo)["id"]
    with httpx.Client(transport=httpx.MockTransport(lambda _: pytest.fail("unexpected API call"))) as http:
        client = MetaClient(MetaSettings("500", "fixture"), http)
        assert dispatch_approved(repo, client, "500", CUSTOMER, event_id, "public") == "unauthorized_account"


@pytest.mark.parametrize("expire_via_worker", [False, True])
def test_expired_approval_disarms_even_with_empty_queue(repo, expire_via_worker):
    arm(repo)
    event_id = run_comment(repo)["id"]
    with repo.connect() as db:
        db.execute("""
            UPDATE controlled_live_tests SET cutoff_at = now() - interval '2 minutes',
                expires_at = now() - interval '1 minute'
        """)
    if expire_via_worker:
        assert not process_one(repo, BUSINESS)
    with httpx.Client(transport=httpx.MockTransport(lambda _: pytest.fail("unexpected API call"))) as http:
        client = MetaClient(MetaSettings(BUSINESS, "fixture"), http)
        outcome = "global_disabled" if expire_via_worker else "approval_expired"
        assert dispatch_approved(repo, client, BUSINESS, CUSTOMER, event_id, "public") == outcome
    state = repo.activity(BUSINESS)
    assert state["live_test"]["state"] == "expired"
    assert state["controls"]["dry_run"] and not state["controls"]["automation_enabled"]
    assert not state["attempts"]


def test_revocation_during_preflight_blocks_outbound_post(repo):
    arm(repo)
    event_id = run_comment(repo)["id"]

    def reply(request):
        assert request.method == "GET"
        assert repo.revoke_test(BUSINESS)
        return fresh_meta(request)

    with httpx.Client(transport=httpx.MockTransport(reply)) as http:
        client = MetaClient(MetaSettings(BUSINESS, "fixture"), http)
        assert dispatch_approved(repo, client, BUSINESS, CUSTOMER, event_id, "public") == "global_disabled"
    state = repo.activity(BUSINESS)
    assert state["live_test"]["state"] == "revoked"
    assert state["controls"]["dry_run"] and not state["attempts"]


def test_partial_success_then_private_timeout_disarms_and_never_retries(repo):
    arm(repo)
    event_id = run_comment(repo)["id"]
    second_event_id = run_comment(repo, comment("102"))["id"]
    writes = []

    def reply(request):
        if request.method == "GET":
            return fresh_meta(request)
        writes.append(request.url.path)
        if request.url.path.endswith("/messages"):
            raise httpx.ReadTimeout("possibly accepted")
        return httpx.Response(200, json={"id": "91"})

    with httpx.Client(transport=httpx.MockTransport(reply)) as http:
        client = MetaClient(MetaSettings(BUSINESS, "fixture"), http)
        assert dispatch_approved(repo, client, BUSINESS, CUSTOMER, event_id, "public") == "sent"
        assert dispatch_approved(repo, client, BUSINESS, CUSTOMER, second_event_id, "private") == "different_test_event"
        assert dispatch_approved(repo, client, BUSINESS, CUSTOMER, event_id, "private") == "unknown"
        assert dispatch_approved(repo, client, BUSINESS, CUSTOMER, event_id, "private") == "global_disabled"
    assert writes == ["/v27.0/101/replies", "/v27.0/100/messages"]
    state = repo.activity(BUSINESS)
    assert state["live_test"]["state"] == "unknown"
    assert {row["action"]: row["outcome"] for row in state["attempts"]} == {"public": "sent", "private": "unknown"}


def test_rate_limit_blocks_second_action_without_a_second_post(repo):
    arm(repo, rate=1)
    event_id = run_comment(repo)["id"]
    writes = []

    def reply(request):
        if request.method == "GET":
            return fresh_meta(request)
        writes.append(request.method)
        return httpx.Response(200, json={"id": "91"})

    with httpx.Client(transport=httpx.MockTransport(reply)) as http:
        client = MetaClient(MetaSettings(BUSINESS, "fixture"), http)
        assert dispatch_approved(repo, client, BUSINESS, CUSTOMER, event_id, "public") == "sent"
        assert dispatch_approved(repo, client, BUSINESS, CUSTOMER, event_id, "private") == "local_rate_limit"
    assert writes == ["POST"]
    assert repo.activity(BUSINESS)["live_test"]["state"] == "local_rate_limit"


def test_second_action_checks_creation_age_again_after_partial_success(repo):
    arm(repo, max_age=1)
    event_id = run_comment(repo)["id"]
    with repo.connect() as db:
        db.execute("UPDATE controlled_live_tests SET cutoff_at = now() - interval '5 minutes'")
    requests = []

    def reply(request):
        requests.append(request.method)
        if requests == ["GET", "POST", "GET"]:
            return httpx.Response(200, json={
                "id": "101", "timestamp": (datetime.now(UTC) - timedelta(minutes=2)).isoformat(),
            })
        if request.method == "GET":
            return fresh_meta(request)
        return httpx.Response(200, json={"id": "91"})

    with httpx.Client(transport=httpx.MockTransport(reply)) as http:
        client = MetaClient(MetaSettings(BUSINESS, "fixture"), http)
        assert dispatch_approved(repo, client, BUSINESS, CUSTOMER, event_id, "public") == "sent"
        assert dispatch_approved(repo, client, BUSINESS, CUSTOMER, event_id, "private") == "comment_too_old"
    assert requests == ["GET", "POST", "GET"]
    state = repo.activity(BUSINESS)
    assert [attempt["outcome"] for attempt in state["attempts"]] == ["sent"]
    assert state["live_test"]["state"] == "comment_too_old"


def test_in_flight_reservation_survives_revocation_and_blocks_rearming(repo):
    arm(repo)
    event_id = run_comment(repo)["id"]
    with repo.connect() as db:
        repo.settings(db, lock=True)
        approval = repo.active_test(db)
        repo.bind_test(db, approval["id"], event_id)
        repo.reserve(db, event_id, "public")
    assert repo.revoke_test(BUSINESS)
    assert repo.arm_test(BUSINESS, CUSTOMER, MEDIA, MARKER, 15, 15) == "action_in_flight"
    state = repo.activity(BUSINESS)
    assert state["attempts"][0]["outcome"] == "in_flight"
    assert state["controls"]["dry_run"] and not state["controls"]["automation_enabled"]

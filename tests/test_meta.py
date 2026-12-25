import json

import httpx
import pytest

from backend.config import MetaSettings
from backend.meta import MetaClient, MetaError
from scripts.check_meta import diagnose

TOKEN = "fake-instagram-credential"
DEBUGGER = "fake-debugger-credential"


def test_diagnostic_reads_target_media_and_inspects_scopes():
    settings = MetaSettings("123", TOKEN, "v25.0", 3, "test.account", DEBUGGER)
    expected = iter(["/v25.0/me/assigned_instagram_accounts", "/v25.0/123/media", "/v25.0/debug_token"])

    def reply(request):
        assert request.url.host == "graph.facebook.com"
        assert request.method == "GET"
        path = request.url.path
        assert path == next(expected)
        if path.endswith("/debug_token"):
            assert request.headers["Authorization"] == f"Bearer {DEBUGGER}"
            assert request.url.params["input_token"] == TOKEN
            return httpx.Response(200, json={"data": {
                "is_valid": True, "scopes": ["instagram_basic", TOKEN]
            }})
        assert request.headers["Authorization"] == f"Bearer {TOKEN}"
        assert TOKEN not in str(request.url)
        if path.endswith("/media"):
            assert request.url.params["limit"] == "1"
            return httpx.Response(200, json={"data": [
                {"id": "456", "media_type": "VIDEO", "timestamp": "2026-01-01T00:00:00+0000"}
            ]})
        return httpx.Response(200, json={"data": [{"id": "123", "username": "Test.Account"}]})

    with httpx.Client(transport=httpx.MockTransport(reply)) as http:
        report, code = diagnose(settings, MetaClient(settings, http))
    assert list(expected) == []
    assert code == 0
    assert report["token_accepted"] and report["account_id_match"] and report["username_match"]
    assert report["media"] == "metadata_received"
    assert report["permissions"]["instagram_basic"] == "granted"
    assert report["permissions"]["instagram_manage_comments"] == "not_listed"
    assert TOKEN not in json.dumps(report)
    assert DEBUGGER not in json.dumps(report)


@pytest.mark.parametrize(("accounts", "username", "known_match"), [
    ({"data": [{"id": "999", "username": "test"}]}, "test", False),
    ({"data": [], "paging": {"next": "https://example.invalid/?input_token=fake"}}, "test", None),
    ({"data": [{"id": "123", "username": "different"}]}, "test", True),
])
def test_identity_failure_stops_before_media(accounts, username, known_match):
    settings = MetaSettings("123", TOKEN, expected_username=username)

    def reply(request):
        assert request.url.path.endswith("/assigned_instagram_accounts")
        return httpx.Response(200, json=accounts)

    with httpx.Client(transport=httpx.MockTransport(reply)) as http:
        report, code = diagnose(settings, MetaClient(settings, http))
    assert code == 1
    assert report["account_id_match"] is known_match
    assert report["media"] == "not_checked"


def test_empty_media_does_not_prove_scope_grants():
    settings = MetaSettings("123", TOKEN, expected_username="test")

    def reply(request):
        if request.url.path.endswith("/media"):
            return httpx.Response(200, json={"data": []})
        assert request.url.path.endswith("/assigned_instagram_accounts")
        return httpx.Response(200, json={"data": [{"id": "123", "username": "test"}]})

    with httpx.Client(transport=httpx.MockTransport(reply)) as http:
        report, code = diagnose(settings, MetaClient(settings, http))
    assert code == 0
    assert report["media"] == "accessible_empty"
    assert set(report["permissions"].values()) == {"unverified"}


def test_invalid_token_error_is_sanitized():
    settings = MetaSettings("123", TOKEN)

    def reply(request):
        return httpx.Response(400, json={"error": {
            "code": 190, "error_subcode": 463, "message": f"Provider echoed {TOKEN}",
        }})

    with httpx.Client(transport=httpx.MockTransport(reply)) as http:
        report, code = diagnose(settings, MetaClient(settings, http))
    assert code == 1
    assert report["token_accepted"] is False
    assert report["error"]["http_status"] == 400
    assert report["error"]["meta_code"] == 190
    assert report["error"]["meta_subcode"] == 463
    assert TOKEN not in json.dumps(report)


@pytest.mark.parametrize(("response", "kind"), [
    (httpx.Response(429, text="private response body"), "graph_error"),
    (httpx.Response(200, text="private response body"), "unexpected_response"),
    (httpx.Response(302, headers={"Location": "https://example.invalid/"}), "graph_error"),
])
def test_non_success_and_malformed_responses(response, kind):
    with httpx.Client(
        follow_redirects=True, transport=httpx.MockTransport(lambda _: response)
    ) as http:
        with pytest.raises(MetaError) as caught:
            MetaClient(MetaSettings("123", TOKEN), http).assigned_accounts()
    assert caught.value.kind == kind
    assert caught.value.status == response.status_code
    assert "private response body" not in str(caught.value.details())


def test_timeout_is_sanitized_and_not_retried():
    def reply(request):
        raise httpx.ReadTimeout(f"Sensitive request context {TOKEN}", request=request)

    with httpx.Client(transport=httpx.MockTransport(reply)) as http:
        with pytest.raises(MetaError) as caught:
            MetaClient(MetaSettings("123", TOKEN), http).assigned_accounts()
    assert caught.value.kind == "timeout"
    assert TOKEN not in str(caught.value.details())

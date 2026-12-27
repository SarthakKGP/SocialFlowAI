from types import SimpleNamespace

import httpx

from scripts import phase4


def test_demo_worker_startup_constructs_clients_and_runs_one_cycle(monkeypatch):
    monkeypatch.setattr("sys.argv", ["phase4", "demo-worker", "--allow-meta", "--allow-gemini", "--once"])
    monkeypatch.setattr(phase4, "env_reader", lambda: {"INSTAGRAM_ACCOUNT_ID": "100"}.get)
    monkeypatch.setattr(phase4, "database_url", lambda: "fixture")
    repo = object()
    monkeypatch.setattr(phase4, "Repository", lambda _: repo)
    settings = SimpleNamespace(account_id="100", graph_version="v27.0")
    ai = SimpleNamespace(provider="gemini")
    provider = object()
    monkeypatch.setattr(phase4.MetaSettings, "load", lambda: settings)
    monkeypatch.setattr(phase4.AISettings, "load", lambda: ai)
    monkeypatch.setattr(phase4, "GeminiProvider", lambda _: provider)
    client = httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(599)))
    monkeypatch.setattr(phase4.httpx, "Client", lambda **_: client)
    calls = []
    monkeypatch.setattr(phase4.autonomous, "cycle", lambda *args: calls.append(args))
    assert phase4.main() == 0
    assert len(calls) == 1
    actual_repo, meta, actual_ai, actual_provider = calls[0]
    assert (actual_repo, actual_ai, actual_provider) == (repo, ai, provider)
    assert meta.settings is settings and meta.http is client

import pytest

from backend.config import ConfigError, MetaSettings
from scripts.check_meta import main

CONFIG_NAMES = (
    "INSTAGRAM_ACCOUNT_ID",
    "INSTAGRAM_ACCESS_TOKEN",
    "INSTAGRAM_EXPECTED_USERNAME",
    "META_DEBUGGER_ACCESS_TOKEN",
    "META_GRAPH_API_VERSION",
    "META_REQUEST_TIMEOUT_SECONDS",
)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for name in CONFIG_NAMES:
        monkeypatch.delenv(name, raising=False)


def test_load_env_and_override(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    path.write_text(
        "INSTAGRAM_ACCOUNT_ID=123\nINSTAGRAM_ACCESS_TOKEN=fake-example\n"
        "INSTAGRAM_EXPECTED_USERNAME=@example.test\nMETA_GRAPH_API_VERSION=v25.0\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("META_GRAPH_API_VERSION", "v26.0")
    result = MetaSettings.load(path)
    assert result.account_id == "123"
    assert result.graph_version == "v26.0"
    assert result.expected_username == "example.test"
    assert "fake-example" not in repr(result)


@pytest.mark.parametrize(("name", "value"), [
    ("INSTAGRAM_ACCOUNT_ID", "../me"),
    ("INSTAGRAM_ACCESS_TOKEN", ""),
    ("INSTAGRAM_ACCESS_TOKEN", "invalid\nBearer header"),
    ("INSTAGRAM_EXPECTED_USERNAME", "invalid username"),
    ("META_DEBUGGER_ACCESS_TOKEN", "invalid token"),
    ("META_GRAPH_API_VERSION", "invalid-version"),
    ("META_REQUEST_TIMEOUT_SECONDS", "nan"),
    ("META_REQUEST_TIMEOUT_SECONDS", "61"),
])
def test_invalid_values_are_not_echoed(tmp_path, monkeypatch, name, value):
    monkeypatch.setenv("INSTAGRAM_ACCOUNT_ID", "123")
    monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", "fake-example")
    monkeypatch.setenv(name, value)
    with pytest.raises(ConfigError) as caught:
        MetaSettings.load(tmp_path / ".env")
    assert name in str(caught.value)
    assert not value or value not in str(caught.value)


def test_missing_credentials_exit_before_network(tmp_path, monkeypatch, capsys):
    path = tmp_path / ".env"
    monkeypatch.setenv("INSTAGRAM_ACCOUNT_ID", "123")
    load = MetaSettings.load
    monkeypatch.setattr(MetaSettings, "load", lambda: load(path))
    assert main() == 2
    assert "INSTAGRAM_ACCESS_TOKEN" in capsys.readouterr().out

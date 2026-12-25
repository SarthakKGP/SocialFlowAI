"""Local environment settings with value-free validation errors."""

import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
DEFAULT_GRAPH_VERSION = "v27.0"


class ConfigError(ValueError):
    """A safe configuration error for operators."""


def env_reader(env_file: Path = ENV_FILE):
    try:
        values = dotenv_values(env_file, interpolate=False, encoding="utf-8-sig")
    except (OSError, UnicodeError):
        raise ConfigError("The project .env could not be read as UTF-8.") from None

    def read(name: str, default: str = "") -> str:
        return (os.environ.get(name, values.get(name, default)) or "").strip()

    return read


@dataclass(frozen=True)
class MetaSettings:
    account_id: str
    access_token: str = field(repr=False)
    graph_version: str = DEFAULT_GRAPH_VERSION
    timeout_seconds: float = 10
    expected_username: str = field(default="", repr=False)
    debugger_token: str = field(default="", repr=False)

    @classmethod
    def load(cls, env_file: Path = ENV_FILE) -> "MetaSettings":
        read = env_reader(env_file)

        account_id = read("INSTAGRAM_ACCOUNT_ID")
        token = read("INSTAGRAM_ACCESS_TOKEN")
        version = read("META_GRAPH_API_VERSION", DEFAULT_GRAPH_VERSION)
        username = read("INSTAGRAM_EXPECTED_USERNAME").removeprefix("@")
        debugger_token = read("META_DEBUGGER_ACCESS_TOKEN")
        timeout = read("META_REQUEST_TIMEOUT_SECONDS", "10")
        if not re.fullmatch(r"[0-9]+", account_id):
            raise ConfigError("Set INSTAGRAM_ACCOUNT_ID to the numeric Instagram account ID.")
        if not token or not re.fullmatch(r"[!-~]+", token):
            raise ConfigError("Set INSTAGRAM_ACCESS_TOKEN to the Unified Login token.")
        if not re.fullmatch(r"v[1-9][0-9]*\.[0-9]+", version):
            raise ConfigError("Set META_GRAPH_API_VERSION in vMAJOR.MINOR format.")
        if username and not re.fullmatch(r"[A-Za-z0-9_.]{1,30}", username):
            raise ConfigError("Set INSTAGRAM_EXPECTED_USERNAME to the test account handle.")
        if debugger_token and not re.fullmatch(r"[!-~]+", debugger_token):
            raise ConfigError("Set META_DEBUGGER_ACCESS_TOKEN to a valid same-app debugger token.")
        try:
            seconds = float(timeout)
        except ValueError:
            seconds = math.nan
        if not math.isfinite(seconds) or not 0 < seconds <= 60:
            raise ConfigError("Set META_REQUEST_TIMEOUT_SECONDS above 0 and at most 60.")
        return cls(account_id, token, version, seconds, username, debugger_token)


@dataclass(frozen=True)
class WebhookSettings:
    account_id: str
    verify_token: str = field(repr=False)
    app_secret: str = field(repr=False)
    business_username: str = field(default="", repr=False)

    @classmethod
    def load(cls) -> "WebhookSettings":
        read = env_reader()
        account_id = read("INSTAGRAM_ACCOUNT_ID")
        verify_token = read("META_WEBHOOK_VERIFY_TOKEN")
        app_secret = read("META_APP_SECRET")
        if not re.fullmatch(r"[0-9]{1,40}", account_id):
            raise ConfigError("Set INSTAGRAM_ACCOUNT_ID to the authorized test business account ID.")
        if not re.fullmatch(r"[!-~]{32,256}", verify_token):
            raise ConfigError("Set META_WEBHOOK_VERIFY_TOKEN using the local init command.")
        if not app_secret:
            raise ConfigError("Set META_APP_SECRET locally from Meta App Settings.")
        business_username = read("INSTAGRAM_EXPECTED_USERNAME").removeprefix("@").casefold()
        return cls(account_id, verify_token, app_secret, business_username)


def database_url() -> str:
    value = env_reader()("DATABASE_URL")
    if not value:
        raise ConfigError("Set DATABASE_URL to a PostgreSQL connection string.")
    return value

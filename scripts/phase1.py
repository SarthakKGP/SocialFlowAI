"""Local database, worker, and approval commands. This script serves no HTTP."""

import argparse
import hmac
import json
import logging
import secrets
import time

import httpx
import psycopg
from dotenv import dotenv_values

from backend.automation import dispatch_approved, process_one
from backend.config import ENV_FILE, ConfigError, MetaSettings, WebhookSettings, database_url, env_reader
from backend.events import numeric_id
from backend.meta import MetaClient, MetaError
from backend.repository import Repository
from backend.webhooks import PATH


def create_verify_token() -> str:
    values = dotenv_values(ENV_FILE, interpolate=False, encoding="utf-8-sig")
    if values.get("META_WEBHOOK_VERIFY_TOKEN"):
        return "verification_token_already_configured"
    with ENV_FILE.open("a", encoding="utf-8") as file:
        file.write(f"\nMETA_WEBHOOK_VERIFY_TOKEN={secrets.token_urlsafe(32)}\n")
    return "verification_token_saved_locally"


def _on_off(value: str | None) -> bool | None:
    return None if value is None else value == "on"


def _report(event: str, **fields) -> None:
    print(json.dumps({"event": event, **fields}), flush=True)


def _run(args) -> int:
    if args.command == "init-token":
        _report(create_verify_token())
        return 0

    read = env_reader()
    account = numeric_id(read("INSTAGRAM_ACCOUNT_ID"))
    if not account:
        raise ConfigError("Set INSTAGRAM_ACCOUNT_ID to the authorized test business ID.")
    if args.command in {"subscribe", "send"}:
        return _meta_command(args, account, read)

    repo = Repository(database_url())
    if args.command == "init":
        repo.initialize(account)
        _report("database_initialized")
    elif args.command == "status":
        _report("phase1_status", **repo.activity(account))
    elif args.command == "arm-live-test":
        if not args.approved:
            raise ConfigError("Arming a controlled live test requires explicit approval.")
        customer = numeric_id(read("INSTAGRAM_TEST_CUSTOMER_ID"))
        media = numeric_id(args.media_id)
        marker = args.marker
        if not customer or customer == account:
            raise ConfigError("Set INSTAGRAM_TEST_CUSTOMER_ID to the designated test customer's scoped sender ID.")
        if not media or not 1 <= len(marker) <= 128 or not marker.isprintable() or marker != marker.strip():
            raise ConfigError("Provide a numeric media ID and the exact single-line test comment of up to 128 characters.")
        outcome = repo.arm_test(account, customer, media, marker, args.max_age_minutes, args.ttl_minutes)
        _report("controlled_live_test", outcome=outcome)
        return 0 if outcome == "armed" else 1
    elif args.command == "revoke-live-test":
        revoked = repo.revoke_test(account)
        _report("controlled_live_test", outcome="revoked" if revoked else "not_armed")
    elif args.command == "replay-check":
        return _replay(repo, account, args.event)
    elif args.command == "controls":
        if args.automation is None and args.dry_run is None and args.rate is None:
            raise ConfigError("Set at least one of --automation, --dry-run, or --rate.")
        if args.dry_run == "off":
            raise ConfigError("Only an explicitly approved arm-live-test can turn dry-run off.")
        repo.set_controls(_on_off(args.automation), _on_off(args.dry_run), args.rate)
        _report("controls_saved")
    elif args.command == "enable-rule":
        if not repo.set_rule_enabled(account, args.name, args.state == "on"):
            _report("rule_missing")
            return 1
        _report("rule_state_saved")
    elif args.command == "rule":
        name = args.name.strip()
        keywords = [keyword.strip() for keyword in args.keyword if keyword.strip()]
        public = (args.public or "").strip() or None
        private = (args.private or "").strip() or None
        if not name or not keywords or not (public or private) or (
            args.media_id and not numeric_id(args.media_id)
        ):
            raise ConfigError("Provide a rule name, a keyword, a template, and only a numeric media ID.")
        repo.save_rule(account, name, keywords, args.media_id, public, private)
        _report("disabled_rule_saved")
    elif args.command == "worker":
        if args.once:
            _report("worker_cycle", processed=process_one(repo, account))
        else:
            _report("worker_started")
            while True:
                try:
                    processed = process_one(repo, account)
                except psycopg.OperationalError:
                    _report("worker_database_unavailable")
                    time.sleep(3)
                    continue
                if not processed:
                    time.sleep(1)
    return 0


def _replay(repo: Repository, account: str, event_id: int) -> int:
    event = repo.stored_comment(account, event_id)
    if event is None:
        raise ConfigError("Select an existing comment event for the configured business account.")
    settings = WebhookSettings.load()
    payload = {"object": "instagram", "entry": [{"id": account, "changes": [{
        "field": "comments", "value": {
            "comment_id": event["external_id"], "from": {"id": event["actor_id"]},
            "media": {"id": event["media_id"]}, "text": event["body"],
        },
    }]}]}
    body = json.dumps(payload).encode()
    signature = "sha256=" + hmac.digest(settings.app_secret.encode(), body, "sha256").hex()
    with httpx.Client(trust_env=False, timeout=5) as http:
        response = http.post(f"http://127.0.0.1:8001{PATH}", content=body,
                             headers={"X-Hub-Signature-256": signature, "Content-Type": "application/json"})
    duplicate_ignored = response.status_code == 200 and response.json() == {"accepted": 0}
    _report("replay_check", event_id=event_id, http_status=response.status_code, duplicate_ignored=duplicate_ignored)
    return 0 if duplicate_ignored else 1


def _meta_command(args, account, read) -> int:
    if not args.approved:
        raise ConfigError("An explicitly approved Meta write requires --approved.")
    settings = MetaSettings.load()
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.CRITICAL + 1)
    with httpx.Client(trust_env=False, transport=httpx.HTTPTransport(retries=0)) as http:
        client = MetaClient(settings, http)
        if args.command == "subscribe":
            client.subscribe_webhooks()
            _report("account_subscription_accepted")
            return 0
        customer = numeric_id(read("INSTAGRAM_TEST_CUSTOMER_ID"))
        if not customer or customer == account:
            raise ConfigError("Set INSTAGRAM_TEST_CUSTOMER_ID to the designated test customer's scoped sender ID.")
        result = dispatch_approved(
            Repository(database_url()), client, account, customer, args.event, args.action,
        )
        _report("approved_dispatch", event_id=args.event, action=args.action, outcome=result)
        return 0 if result == "sent" else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("init-token", "init", "status"):
        commands.add_parser(command)
    commands.add_parser("replay-check").add_argument("--event", required=True, type=int)
    worker = commands.add_parser("worker")
    worker.add_argument("--once", action="store_true")
    controls = commands.add_parser("controls")
    controls.add_argument("--automation", choices=("on", "off"))
    controls.add_argument("--dry-run", choices=("on", "off"))
    controls.add_argument("--rate", type=int, choices=range(1, 11))
    enable = commands.add_parser("enable-rule")
    enable.add_argument("name")
    enable.add_argument("state", choices=("on", "off"))
    rule = commands.add_parser("rule")
    rule.add_argument("--name", required=True)
    rule.add_argument("--keyword", action="append", required=True)
    rule.add_argument("--media-id")
    rule.add_argument("--public")
    rule.add_argument("--private")
    commands.add_parser("subscribe").add_argument("--approved", action="store_true")
    arm = commands.add_parser("arm-live-test")
    arm.add_argument("--media-id", required=True)
    arm.add_argument("--marker", required=True)
    arm.add_argument("--ttl-minutes", type=int, choices=range(1, 61), default=15, metavar="1-60")
    arm.add_argument("--max-age-minutes", type=int, choices=range(1, 61), default=15, metavar="1-60")
    arm.add_argument("--approved", action="store_true")
    commands.add_parser("revoke-live-test")
    send = commands.add_parser("send")
    send.add_argument("--event", required=True, type=int)
    send.add_argument("--action", required=True, choices=("public", "private"))
    send.add_argument("--approved", action="store_true")
    try:
        return _run(parser.parse_args())
    except ConfigError as error:
        _report("configuration_error", action=str(error))
    except psycopg.Error:
        _report("database_error", action="Check database connectivity and migration state locally.")
    except OSError:
        _report("local_file_error", action="Check local environment file access.")
    except (httpx.RequestError, json.JSONDecodeError):
        _report("local_webhook_unavailable", action="Check the webhook-only server on port 8001.")
    except MetaError as error:
        _report("subscription_failed", outcome=error.outcome, **error.details())
    except KeyboardInterrupt:
        return 130
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

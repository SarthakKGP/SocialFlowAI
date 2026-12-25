"""Verify Unified Login access with a small, bounded sequence of GET requests."""

import json
import logging

import httpx

from backend.config import ConfigError, MetaSettings
from backend.meta import INSTAGRAM_SCOPES, MetaClient, MetaError


def diagnose(settings: MetaSettings, client: MetaClient) -> tuple[dict, int]:
    report = {
        "graph_version": settings.graph_version,
        "token_accepted": None,
        "account_id_match": None,
        "username_match": None,
        "media": "not_checked",
        "permissions": {scope: "unverified" for scope in INSTAGRAM_SCOPES},
        "permission_inspection": "not_checked",
    }
    stage = "assigned_accounts"
    try:
        accounts, more_accounts = client.assigned_accounts()
        report["token_accepted"] = True
        account = next((row for row in accounts if row.get("id") == settings.account_id), None)
        if account is None:
            report["account_id_match"] = None if more_accounts else False
            report["action"] = "Check the configured Instagram ID and asset sharing. Only the first page is inspected."
            return report, 1
        report["account_id_match"] = True
        username = account.get("username")
        if not isinstance(username, str) or not username:
            raise MetaError("unexpected_response")
        if settings.expected_username:
            report["username_match"] = username.casefold() == settings.expected_username.casefold()
        if report["username_match"] is False:
            report["action"] = "Check the independently configured Instagram test account username."
            return report, 1

        stage = "media"
        media = client.media_sample()
        report["media"] = "metadata_received" if media else "accessible_empty"
    except MetaError as error:
        if stage == "assigned_accounts" and error.code in {102, 190}:
            report["token_accepted"] = False
        report["error"] = {"stage": stage, **error.details()}
        return report, 1

    if not settings.debugger_token:
        report["permission_inspection"] = "same_app_debugger_token_missing"
    else:
        try:
            scopes = client.inspect_scopes()
        except MetaError as error:
            report["permission_inspection"] = "failed"
            report["error"] = {"stage": "debug_token", **error.details()}
            return report, 1
        if scopes is None:
            report["permission_inspection"] = "scope_list_unavailable"
        else:
            report["permission_inspection"] = "scope_list_received"
            report["permissions"] = {
                scope: "granted" if scope in scopes else "not_listed" for scope in INSTAGRAM_SCOPES
            }

    if report["username_match"] is None:
        report["action"] = "Set INSTAGRAM_EXPECTED_USERNAME from the authorized account independently."
        return report, 1
    return report, 0


def main() -> int:
    try:
        settings = MetaSettings.load()
    except ConfigError as error:
        print(json.dumps({"event": "meta_diagnostic", "configuration_error": str(error)}))
        return 2
    # HTTP library logs can contain complete URLs or request details.
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.CRITICAL + 1)
    with httpx.Client(trust_env=False, transport=httpx.HTTPTransport(retries=0)) as http:
        report, exit_code = diagnose(settings, MetaClient(settings, http))
    print(json.dumps({"event": "meta_diagnostic", **report}))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())

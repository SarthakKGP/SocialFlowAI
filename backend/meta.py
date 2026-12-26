"""Client for Meta's Instagram API with Unified Login."""

from collections.abc import Mapping
from datetime import datetime
from typing import Any

import httpx

from backend.config import MetaSettings
from backend.events import numeric_id

GRAPH_HOST = "https://graph.facebook.com"
INSTAGRAM_SCOPES = (
    "instagram_basic",
    "instagram_manage_messages",
    "instagram_manage_comments",
    "instagram_content_publish",
)


def _integer(value: object) -> int | None:
    return value if type(value) is int else None


class MetaError(RuntimeError):
    """Only normalized fields from the provider are retained."""

    def __init__(
        self,
        kind: str,
        status: int | None = None,
        error: Mapping[str, Any] | None = None,
    ):
        super().__init__(kind)
        self.kind = kind
        self.status = status
        self.code = _integer(error.get("code")) if error else None
        self.subcode = _integer(error.get("error_subcode", error.get("subcode"))) if error else None

    def details(self) -> dict[str, str | int | None]:
        if self.code in {102, 190} or self.kind == "invalid_token":
            action = "Check the token in Meta's debugger and regenerate it in Unified Login if invalid."
        elif self.status == 429 or self.code in {4, 17, 32, 613}:
            action = "Check Meta usage limits and wait before manually rerunning."
        elif self.status in {401, 403} or self.code in {10, 200}:
            action = "Check token grants, assigned Instagram assets, app access level, and tester roles."
        elif self.kind in {"timeout", "transport"}:
            action = "Check DNS, HTTPS connectivity, and TLS trust for graph.facebook.com."
        elif self.status is not None and self.status >= 500:
            action = "Check Meta platform status before manually rerunning."
        else:
            action = "Check the Unified Login configuration, Graph API version, and endpoint availability."
        return {
            "kind": self.kind,
            "http_status": self.status,
            "meta_code": self.code,
            "meta_subcode": self.subcode,
            "action": action,
        }

    @property
    def outcome(self) -> str:
        if self.kind in {"timeout", "transport", "unexpected_response"} or (
            self.status is not None and (self.status >= 500 or 300 <= self.status < 400)
        ):
            return "unknown"
        if self.status == 429 or self.code in {4, 17, 32, 613, 80000, 80002}:
            return "rate_limited"
        if self.status == 401 or self.code in {102, 190}:
            return "invalid_token"
        if self.status == 403 or self.code in {10, 200}:
            return "missing_permission"
        if self.status == 404 or self.code == 803 or self.subcode == 33:
            return "comment_unavailable"
        return "rejected"


class MetaClient:
    def __init__(self, settings: MetaSettings, http: httpx.Client):
        self.settings = settings
        self.http = http

    def assigned_accounts(self) -> tuple[list[dict], bool]:
        payload = self._get(
            "me/assigned_instagram_accounts",
            {"fields": "id,username", "limit": "25"},
            self.settings.access_token,
        )
        paging = payload.get("paging")
        return self._rows(payload), isinstance(paging, dict) and bool(paging.get("next"))

    def media_sample(self) -> list[dict]:
        payload = self._get(
            f"{self.settings.account_id}/media",
            {"fields": "id,media_type,timestamp", "limit": "1"},
            self.settings.access_token,
        )
        rows = self._rows(payload)
        if any(not all(isinstance(row.get(key), str) and row[key] for key in (
            "id", "media_type", "timestamp"
        )) for row in rows):
            raise MetaError("unexpected_response")
        return rows

    def inspect_scopes(self) -> list[str] | None:
        # The documented debugger requires input_token in the query. The
        # credential that authorizes inspection still goes in the header.
        payload = self._get(
            "debug_token",
            {"input_token": self.settings.access_token},
            self.settings.debugger_token,
        )
        data = payload.get("data")
        if not isinstance(data, dict):
            raise MetaError("unexpected_response")
        if data.get("is_valid") is False:
            error = data.get("error")
            raise MetaError("invalid_token", error=error if isinstance(error, dict) else None)
        if data.get("is_valid") is not True:
            raise MetaError("unexpected_response")
        scopes = data.get("scopes")
        if not isinstance(scopes, list):
            return None
        if not all(isinstance(scope, str) for scope in scopes):
            raise MetaError("unexpected_response")
        return [scope for scope in INSTAGRAM_SCOPES if scope in scopes]

    @staticmethod
    def _rows(payload: dict) -> list[dict]:
        rows = payload.get("data")
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise MetaError("unexpected_response")
        return rows

    def _get(self, path: str, params: dict[str, str], token: str) -> dict:
        return self._request("GET", path, token, params=params)

    def _request(self, method: str, path: str, token: str, **kwargs) -> dict:
        return self._response(self._exchange(method,path,token,**kwargs))

    def _exchange(self, method: str, path: str, token: str, **kwargs) -> httpx.Response:
        try:
            response = self.http.request(
                method,
                f"{GRAPH_HOST}/{self.settings.graph_version}/{path}",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                timeout=self.settings.timeout_seconds,
                follow_redirects=False,
                **kwargs,
            )
        except httpx.TimeoutException:
            raise MetaError("timeout") from None
        except httpx.RequestError:
            raise MetaError("transport") from None

        return response

    @staticmethod
    def _response(response: httpx.Response) -> dict:
        try:
            payload = response.json()
        except ValueError:
            payload = None
        error = payload.get("error") if isinstance(payload, dict) else None
        if not response.is_success or error is not None:
            raise MetaError("graph_error", response.status_code, error if isinstance(error, dict) else None)
        if not isinstance(payload, dict):
            raise MetaError("unexpected_response", response.status_code)
        return payload

    def conversation_reply(self, customer: str, text: str) -> tuple[str, int]:
        if not numeric_id(customer):
            raise MetaError("invalid_recipient")
        response = self._exchange(
            "POST", f"{self.settings.account_id}/messages", self.settings.access_token,
            json={"recipient":{"id":customer},"message":{"text":text}},
        )
        payload = self._response(response)
        return _response_id(payload,"message_id"),response.status_code

    def create_media_container(self, kind: str, url: str, mime: str, caption: str) -> str:
        fields = {"image_url" if mime == "image/jpeg" else "video_url": url}
        if kind in {"reel", "story"}:
            fields["media_type"] = {"reel": "REELS", "story": "STORIES"}[kind]
        if kind != "story" and caption:
            fields["caption"] = caption
        payload = self._request("POST", f"{self.settings.account_id}/media", self.settings.access_token, json=fields)
        container_id = numeric_id(_response_id(payload, "id"))
        if not container_id:
            raise MetaError("unexpected_response")
        return container_id

    def media_container_status(self, container_id: str) -> str:
        value = self._get(_comment_id(container_id), {"fields": "status_code"}, self.settings.access_token).get("status_code")
        if value not in {"EXPIRED", "ERROR", "FINISHED", "IN_PROGRESS", "PUBLISHED"}:
            raise MetaError("unexpected_response")
        return value

    def publish_media_container(self, container_id: str) -> tuple[str, int]:
        response = self._exchange("POST", f"{self.settings.account_id}/media_publish", self.settings.access_token,
                                  json={"creation_id": _comment_id(container_id)})
        published_id = numeric_id(_response_id(self._response(response), "id"))
        if not published_id:
            raise MetaError("unexpected_response",response.status_code)
        return published_id,response.status_code

    def comment_created_at(self, comment_id: str) -> datetime:
        payload = self._get(_comment_id(comment_id), {"fields": "id,timestamp"}, self.settings.access_token)
        stamp = payload.get("timestamp")
        if payload.get("id") == comment_id and isinstance(stamp, str):
            try:
                created_at = datetime.fromisoformat(stamp)
                if created_at.tzinfo is not None:
                    return created_at
            except ValueError:
                pass
        raise MetaError("invalid_comment_timestamp")

    def public_reply(self, comment_id: str, text: str) -> str:
        payload = self._request(
            "POST", f"{_comment_id(comment_id)}/replies",
            self.settings.access_token, json={"message": text},
        )
        return _response_id(payload, "id")

    def private_reply(self, comment_id: str, text: str) -> str:
        payload = self._request(
            "POST", f"{self.settings.account_id}/messages", self.settings.access_token,
            json={"recipient": {"comment_id": _comment_id(comment_id)}, "message": {"text": text}},
        )
        return _response_id(payload, "message_id")

    def subscribe_webhooks(self) -> None:
        payload = self._request(
            "POST", f"{self.settings.account_id}/subscribed_apps", self.settings.access_token,
            data={"subscribed_fields": "comments,messages"},
        )
        if payload.get("success") is not True:
            raise MetaError("unexpected_response")


def _comment_id(value: str) -> str:
    if not numeric_id(value):
        raise MetaError("invalid_comment_id")
    return value


def _response_id(payload: dict, key: str) -> str:
    value = payload.get(key)
    if isinstance(value, str) and 0 < len(value) <= 512 and value.isascii() and value.isprintable():
        return value
    raise MetaError("unexpected_response")

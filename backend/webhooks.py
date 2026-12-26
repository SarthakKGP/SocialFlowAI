"""Signed webhook ingress. The tunnel origin mounts only this router."""

import hmac
import json
import re
from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

import psycopg
from fastapi import APIRouter, FastAPI, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect
from starlette.responses import PlainTextResponse

from backend.config import ConfigError, WebhookSettings, database_url
from backend.diagnostics import emit
from backend.events import EventDiagnostics, parse_events
from backend.repository import Repository

PATH = "/api/webhooks/instagram"
MAX_BODY = 1024 * 1024
router = APIRouter()


def _settings() -> WebhookSettings:
    try:
        return WebhookSettings.load()
    except ConfigError:
        raise HTTPException(503, "Webhook configuration unavailable") from None


@router.get(PATH, response_class=PlainTextResponse)
def verify(request: Request) -> str:
    settings = _settings()
    query = request.query_params
    token = query.get("hub.verify_token", "").encode()
    challenge = query.get("hub.challenge")
    if query.get("hub.mode") != "subscribe" or not challenge or len(challenge) > 512:
        raise HTTPException(400, "Invalid verification request")
    if not hmac.compare_digest(token, settings.verify_token.encode()):
        raise HTTPException(403, "Verification failed")
    return challenge


def _persist(events) -> int:
    return Repository(database_url()).record_events(events)


@router.post(PATH)
async def receive(request: Request) -> dict:
    received_at = datetime.now(UTC)
    request_id = uuid4().hex
    emit("webhook_received", request_id=request_id)
    try:
        settings = _settings()
    except HTTPException:
        emit("webhook_signature", request_id=request_id, outcome="not_checked", reason="configuration_unavailable")
        raise
    signatures = request.headers.getlist("x-hub-signature-256")
    if len(signatures) != 1 or not re.fullmatch(r"sha256=[a-fA-F0-9]{64}", signatures[0]):
        reason = "invalid_signature_header" if signatures else "missing_signature_header"
        emit("webhook_signature", request_id=request_id, outcome="invalid", reason=reason)
        raise HTTPException(403, "Invalid signature")
    body = bytearray()
    try:
        async for chunk in request.stream():
            if len(chunk) + len(body) > MAX_BODY:
                emit("webhook_signature", request_id=request_id, outcome="not_checked", reason="payload_too_large")
                raise HTTPException(413, "Payload too large")
            body.extend(chunk)
    except ClientDisconnect:
        emit("webhook_signature", request_id=request_id, outcome="not_checked", reason="client_disconnected")
        raise HTTPException(400, "Incomplete payload") from None
    signature = hmac.digest(settings.app_secret.encode(), body, "sha256")
    if not hmac.compare_digest(signature, bytes.fromhex(signatures[0][7:])):
        emit("webhook_signature", request_id=request_id, outcome="invalid", reason="digest_mismatch")
        raise HTTPException(403, "Invalid signature")
    emit("webhook_signature", request_id=request_id, outcome="valid")
    try:
        payload = json.loads(body)
    except (ValueError, RecursionError):
        emit("webhook_rejected", request_id=request_id, reason="invalid_json")
        raise HTTPException(400, "Invalid JSON") from None
    if not isinstance(payload, dict) or (
        payload.get("object") == "instagram" and not isinstance(payload.get("entry"), list)
    ):
        emit("webhook_rejected", request_id=request_id, reason="invalid_envelope")
        raise HTTPException(400, "Invalid event envelope")
    diagnostics = EventDiagnostics()
    events = parse_events(payload, settings.account_id, settings.business_username, diagnostics)
    emit(
        "webhook_classified", request_id=request_id, event_types=diagnostics.event_types,
        accounts=diagnostics.accounts, ignored=diagnostics.ignored, candidates=len(events),
    )
    if not events:
        emit("webhook_persistence", request_id=request_id, outcome="not_attempted", accepted=0, duplicates=0)
        return {"accepted": 0}
    try:
        accepted = await run_in_threadpool(
            _persist, [replace(event, received_at=received_at) for event in events],
        )
    except (ConfigError, psycopg.Error):
        emit("webhook_persistence", request_id=request_id, outcome="failed", reason="storage_unavailable")
        raise HTTPException(503, "Event storage unavailable") from None
    emit(
        "webhook_persistence", request_id=request_id, outcome="committed" if accepted else "duplicates_only",
        accepted=accepted, duplicates=len(events) - accepted,
    )
    return {"accepted": accepted}


app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, redirect_slashes=False)
app.include_router(router)

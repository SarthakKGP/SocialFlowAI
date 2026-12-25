"""Signed webhook ingress. The tunnel origin mounts only this router."""

import hmac
import json
import re

import psycopg
from fastapi import APIRouter, FastAPI, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect
from starlette.responses import PlainTextResponse

from backend.config import ConfigError, WebhookSettings, database_url
from backend.events import parse_events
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
    settings = _settings()
    signatures = request.headers.getlist("x-hub-signature-256")
    if len(signatures) != 1 or not re.fullmatch(r"sha256=[a-fA-F0-9]{64}", signatures[0]):
        raise HTTPException(403, "Invalid signature")
    body = bytearray()
    try:
        async for chunk in request.stream():
            if len(chunk) + len(body) > MAX_BODY:
                raise HTTPException(413, "Payload too large")
            body.extend(chunk)
    except ClientDisconnect:
        raise HTTPException(400, "Incomplete payload") from None
    signature = hmac.digest(settings.app_secret.encode(), body, "sha256")
    if not hmac.compare_digest(signature, bytes.fromhex(signatures[0][7:])):
        raise HTTPException(403, "Invalid signature")
    try:
        payload = json.loads(body)
    except (ValueError, RecursionError):
        raise HTTPException(400, "Invalid JSON") from None
    if not isinstance(payload, dict) or (
        payload.get("object") == "instagram" and not isinstance(payload.get("entry"), list)
    ):
        raise HTTPException(400, "Invalid event envelope")
    events = parse_events(payload, settings.account_id, settings.business_username)
    try:
        accepted = await run_in_threadpool(_persist, events) if events else 0
    except (ConfigError, psycopg.Error):
        raise HTTPException(503, "Event storage unavailable") from None
    return {"accepted": accepted}


app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, redirect_slashes=False)
app.include_router(router)

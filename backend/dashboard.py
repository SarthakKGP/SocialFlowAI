"""Loopback dashboard and browser session. Never mounted by either ingress app."""

import hmac
import secrets
import time
from pathlib import Path
from threading import Lock

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.config import ENV_FILE, ConfigError, database_url, env_reader
from backend.conversation_ai import AISettings
from backend.events import numeric_id
from backend.operator_api import _query, operator, router
from backend.phase4_api import review_digest, router as phase4_router
from backend.growth import router as growth_router
from backend.lead_intelligence import router as intelligence_router
from backend.knowledge_api import router as knowledge_router
from backend.knowledge import MAX_BYTES as KNOWLEDGE_UPLOAD_LIMIT
from backend.repository import Repository

ORIGIN = "http://127.0.0.1:8010"
COOKIE = "socialflow_dashboard_session"
SESSION_SECONDS = 8 * 60 * 60
DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"
PASSWORD_FILE = ENV_FILE.with_name(".env.dashboard")
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(router)
app.include_router(phase4_router)
app.include_router(growth_router)
app.include_router(intelligence_router)
app.include_router(knowledge_router)
_sessions: dict[str, float] = {}
_lock = Lock()
_failures = 0
_retry_at = 0.0


@app.middleware("http")
async def local_boundary(request: Request, call_next):
    if not request.client or request.client.host != "127.0.0.1" or request.headers.getlist("host") != [ORIGIN.removeprefix("http://")]:
        return JSONResponse({"detail": "Loopback dashboard only"}, status_code=403)
    origin = request.headers.get("origin")
    if (origin and origin != ORIGIN) or request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}:
        return JSONResponse({"detail": "Dashboard origin required"}, status_code=403)
    if request.method not in {"GET", "HEAD"} and (origin != ORIGIN or request.headers.get("x-socialflow-dashboard") != "1"):
        return JSONResponse({"detail": "Dashboard origin required"}, status_code=403)
    # Limit JSON bodies before validation without including details from them in errors.
    limit=43_000_000 if request.url.path=="/api/publisher/jobs" and request.method=="POST" else 16384
    if request.url.path.startswith("/api/knowledge/profiles/") and "/documents" in request.url.path:
        limit=((KNOWLEDGE_UPLOAD_LIMIT+2)//3)*4+4096
    if request.method in {"POST", "PATCH"} and (not request.headers.get("content-length", "").isdigit()
            or int(request.headers["content-length"]) > limit):
        return JSONResponse({"detail": "Request body exceeds dashboard limits"}, status_code=413)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "connect-src 'self'; media-src 'self' blob:; img-src 'self' data: blob:; frame-ancestors 'none'; "
        "object-src 'none'; base-uri 'none'; form-action 'self'"
    )
    return response


@app.exception_handler(RequestValidationError)
async def invalid_input(_request, _error):
    return JSONResponse({"detail": "Check the submitted fields and try again"}, status_code=422)


@app.exception_handler(psycopg.Error)
async def database_unavailable(_request, _error):
    return JSONResponse({"detail": "Database unavailable"}, status_code=503)


def _require_session(request: Request):
    with _lock:
        valid = _sessions.get(request.cookies.get(COOKIE, ""), 0) > time.monotonic()
    if not valid:
        raise HTTPException(401, "Sign in to the dashboard")


def dashboard_operator(request: Request):
    _require_session(request)
    try:
        account = numeric_id(env_reader()("INSTAGRAM_ACCOUNT_ID"))
        if not account:
            raise ConfigError("Missing account")
        return Repository(database_url()), account
    except ConfigError:
        raise HTTPException(503, "Dashboard configuration unavailable") from None


app.dependency_overrides[operator] = dashboard_operator


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(min_length=1, max_length=256)


@app.post("/api/session", status_code=204)
def login(value: Login, request: Request, response: Response):
    global _failures, _retry_at
    password = env_reader(PASSWORD_FILE)("DASHBOARD_PASSWORD")
    if len(password) < 32:
        raise HTTPException(503, "Configure DASHBOARD_PASSWORD before signing in")
    now = time.monotonic()
    with _lock:
        if now < _retry_at:
            raise HTTPException(429, "Wait briefly before trying again")
        if not hmac.compare_digest(value.password.encode(), password.encode()):
            _failures += 1
            if _failures >= 5:
                _retry_at, _failures = now + 30, 0
            raise HTTPException(401, "Incorrect dashboard password")
        _failures = 0
        for token, expiry in list(_sessions.items()):
            if expiry <= now:
                del _sessions[token]
        _sessions.pop(request.cookies.get(COOKIE, ""), None)
        if len(_sessions) >= 32:
            del _sessions[next(iter(_sessions))]
        token = secrets.token_urlsafe(32)
        _sessions[token] = now + SESSION_SECONDS
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True, samesite="strict", path="/api")


@app.get("/api/session")
def session(request: Request):
    _require_session(request)
    return {"authenticated": True}


@app.post("/api/session/logout", status_code=204)
def logout(request: Request, response: Response):
    with _lock:
        _sessions.pop(request.cookies.get(COOKIE, ""), None)
    response.delete_cookie(COOKIE, httponly=True, samesite="strict", path="/api")


@app.get("/api/dashboard/overview")
def overview(auth=Depends(dashboard_operator)):
    return _query(auth, """
        WITH scope AS (SELECT %s::text AS account_id),
        cs AS (SELECT c.* FROM conversations c JOIN scope s USING (account_id)),
        ms AS (SELECT m.* FROM messages m JOIN cs ON cs.id=m.conversation_id),
        ts AS (SELECT t.* FROM conversation_turns t JOIN ms USING (event_id)),
        ls AS (SELECT l.* FROM conversation_leads l JOIN cs ON cs.id=l.conversation_id
               WHERE cs.consent_event_id IS NOT NULL),
        activity AS (SELECT e.id AS event_id, e.kind, e.received_at AS stamp FROM webhook_events e
                     JOIN scope USING (account_id) ORDER BY e.received_at DESC,e.id DESC LIMIT 6),
        recent AS (SELECT conversation_id,name,interest,status,updated_at FROM ls
                   ORDER BY updated_at DESC,conversation_id DESC LIMIT 5),
        activity_counts AS (SELECT (occurred_at AT TIME ZONE 'UTC')::date AS day,count(*) AS count FROM ms
                   WHERE occurred_at >= (date_trunc('day',now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC') - interval '6 days'
                   GROUP BY 1),
        series AS (SELECT (now() AT TIME ZONE 'UTC')::date-i AS day,coalesce(a.count,0) AS count
                   FROM generate_series(0,6) days(i) LEFT JOIN activity_counts a ON a.day=(now() AT TIME ZONE 'UTC')::date-i)
        SELECT (SELECT count(*) FROM cs) AS conversations,(SELECT count(*) FROM ls) AS leads,
               (SELECT count(*) FROM ms) AS inbound,(SELECT count(*) FROM ts WHERE status='sent') +
               (SELECT count(*) FROM manual_dm_attempts a JOIN ms ON ms.event_id=a.inbound_event_id WHERE a.status='sent') AS sent_dms,
               (SELECT count(*) FROM outbound_message_attempts a JOIN webhook_events e ON e.id=a.event_id
                JOIN scope USING (account_id) WHERE a.outcome='sent') AS sent_comment_replies,
               (SELECT count(*) FROM outbound_message_attempts a JOIN webhook_events e ON e.id=a.event_id
                JOIN scope USING (account_id) WHERE a.outcome='sent' AND a.action='public') AS sent_public_replies,
               (SELECT count(*) FROM outbound_message_attempts a JOIN webhook_events e ON e.id=a.event_id
                JOIN scope USING (account_id) WHERE a.outcome='sent' AND a.action='private') AS sent_private_replies,
               (SELECT count(*) FROM ts WHERE provider_requested) AS inference_requests,
               (SELECT count(*) FROM ts JOIN ms USING (event_id)
                WHERE status IN ('draft','dry_run') AND reply IS NOT NULL AND NOT EXISTS (
                    SELECT 1 FROM ms newer WHERE newer.conversation_id=ms.conversation_id
                    AND (newer.occurred_at,newer.event_id)>(ms.occurred_at,ms.event_id)
                )) AS drafts,
               automation_enabled,dry_run,
               EXISTS(SELECT 1 FROM instagram_accounts JOIN scope ON id=scope.account_id) AS account_registered,
               (SELECT max(e.received_at) FROM webhook_events e JOIN scope USING (account_id)) AS last_webhook,
               (SELECT coalesce(json_agg(activity ORDER BY stamp DESC,event_id DESC),'[]') FROM activity) AS activity,
               (SELECT coalesce(json_agg(recent ORDER BY updated_at DESC,conversation_id DESC),'[]') FROM recent) AS recent_leads,
               (SELECT coalesce(json_agg(series ORDER BY day),'[]') FROM series) AS inbound_series
        FROM application_settings WHERE singleton
    """, one=True)


@app.get("/api/dashboard/system")
def system(auth=Depends(dashboard_operator)):
    configured = env_reader()
    try:
        ai = AISettings.load()
    except ConfigError:
        raise HTTPException(503, "AI configuration unavailable") from None
    snapshot = _query(auth, """
        WITH account AS (SELECT %s::text AS id) SELECT automation_enabled,dry_run,blocked_until,
        EXISTS(SELECT 1 FROM instagram_accounts JOIN account USING (id)) AS account_registered,
        (SELECT max(received_at) FROM webhook_events WHERE account_id=(SELECT id FROM account)) AS last_webhook,
        (SELECT count(*) FROM inference_budget_entries WHERE scheduled_at>=now()-interval '1 minute') AS requests_minute,
        (SELECT count(*) FROM inference_budget_entries WHERE scheduled_at>=now()-interval '24 hours') AS requests_day,
        EXISTS(SELECT 1 FROM inference_budget_entries WHERE reason='provider_quota'
               AND scheduled_at>=now()-interval '24 hours') AS quota_paused,
        EXISTS(SELECT 1 FROM controlled_live_tests WHERE stopped_at IS NULL AND expires_at>now()) OR
        EXISTS(SELECT 1 FROM conversation_approvals WHERE stopped_at IS NULL AND expires_at>now()) OR
        EXISTS(SELECT 1 FROM autonomous_windows WHERE stopped_at IS NULL AND expires_at>now()
               AND controls_revision=application_settings.updated_at) AS live_armed
        FROM application_settings WHERE singleton
    """, one=True)
    username = configured("INSTAGRAM_EXPECTED_USERNAME").removeprefix("@")
    return {**snapshot, "database": "reachable", "backend": "reachable", "username": username or None,
            "provider": ai.provider, "minute_budget": ai.minute_budget, "day_budget": ai.daily_budget}


@app.get("/api/dashboard/automation")
def automation(auth=Depends(dashboard_operator)):
    return {"rules": _query(auth, """
        SELECT id,name,keywords,media_id,public_reply,private_reply,enabled,updated_at
        FROM automation_rules WHERE account_id=%s ORDER BY name
    """), "audit": _query(auth, """
        SELECT a.id,a.operation,a.rule_id,r.name AS rule_name,a.rule_enabled,a.automation_enabled,a.dry_run,a.changed_at
        FROM automation_control_audit a LEFT JOIN automation_rules r ON r.id=a.rule_id
        WHERE (a.rule_id IS NULL OR r.account_id=%s) ORDER BY a.id DESC LIMIT 30
    """)}


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)
    keywords: list[str] = Field(min_length=1, max_length=30)
    media_id: str | None = Field(default=None, pattern=r"^[0-9]{1,30}$")
    public_reply: str | None = Field(default=None, max_length=1000)
    private_reply: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def valid_rule(self):
        self.keywords = list(dict.fromkeys(word.strip() for word in self.keywords))
        if any(not word or len(word)>100 or not word.isprintable() for word in self.keywords):
            raise ValueError("Invalid keyword")
        if not (self.public_reply or self.private_reply):
            raise ValueError("A reply template is required")
        return self


def _save_rule(auth, rule: Rule, rule_id: int | None):
    repo, account = auth
    try:
        if not repo.save_rule(account, rule.name, rule.keywords, rule.media_id, rule.public_reply or None,
                              rule.private_reply or None, dashboard=True, rule_id=rule_id):
            raise HTTPException(409, "Rule conflict or unsafe controls. Refresh and try again.")
    except psycopg.Error:
        raise HTTPException(503, "Database unavailable") from None
    return {"status": "saved_disabled"}


@app.post("/api/dashboard/rules", status_code=201)
def create_rule(rule: Rule, auth=Depends(dashboard_operator)):
    return _save_rule(auth, rule, None)


@app.patch("/api/dashboard/rules/{rule_id}")
def edit_rule(rule_id: int, rule: Rule, auth=Depends(dashboard_operator)):
    return _save_rule(auth, rule, rule_id)


@app.post("/api/dashboard/pause")
def pause(auth=Depends(dashboard_operator)):
    try:
        auth[0].set_controls(False, True, None)
    except psycopg.Error:
        raise HTTPException(503, "Database unavailable") from None
    return {"automation_enabled": False, "dry_run": True}


@app.get("/api/dashboard/conversations/{conversation_id}/reviews")
def reviews(conversation_id: int, auth=Depends(dashboard_operator)):
    return [review_digest(row) for row in _query(auth, """
        SELECT r.id,r.inbound_event_id,r.source,r.body,r.created_at,r.approved_at,a.status AS delivery_status
        FROM dashboard_reply_reviews r JOIN conversations c ON c.id=r.conversation_id
        LEFT JOIN manual_dm_attempts a ON a.review_id=r.id
        WHERE c.account_id=%s AND c.id=%s ORDER BY r.id DESC LIMIT 25
    """, (conversation_id,))]


@app.get("/api/dashboard/conversations/{conversation_id}")
def conversation(conversation_id: int, auth=Depends(dashboard_operator)):
    row = _query(auth, """
        SELECT c.id,c.status,c.last_inbound_at,c.automation_paused,c.human_takeover,
        l.conversation_id AS lead_id,l.name AS lead_name FROM conversations c
        LEFT JOIN conversation_leads l ON l.conversation_id=c.id AND c.consent_event_id IS NOT NULL
        WHERE c.account_id=%s AND c.id=%s
    """, (conversation_id,), one=True)
    if row is None:
        raise HTTPException(404, "Conversation not found")
    return row


class ReviewDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    body: str | None = Field(default=None, min_length=1, max_length=1000)
    ai_event_id: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def one_source(self):
        if (self.body is None) == (self.ai_event_id is None):
            raise ValueError("Choose a single draft source")
        return self


def _review_target(db, account, conversation_id):
    row = db.execute("SELECT id,contact_id FROM conversations WHERE account_id=%s AND id=%s FOR UPDATE",
                     (account, conversation_id)).fetchone()
    if row is None:
        raise HTTPException(404, "Conversation not found")
    latest = db.execute("""
        SELECT id FROM webhook_events WHERE account_id=%s AND actor_id=%s AND kind='message'
        ORDER BY occurred_at DESC NULLS LAST,id DESC LIMIT 1
    """, (account, row["contact_id"])).fetchone()
    if latest is None or not db.execute("SELECT 1 FROM messages WHERE event_id=%s AND conversation_id=%s",
                                       (latest["id"], conversation_id)).fetchone():
        raise HTTPException(409, "Wait for the latest incoming message to be processed")
    return latest["id"]


@app.post("/api/dashboard/conversations/{conversation_id}/reviews", status_code=201)
def save_review(conversation_id: int, draft: ReviewDraft, auth=Depends(dashboard_operator)):
    repo, account = auth
    try:
        with repo.connect() as db:
            latest = _review_target(db, account, conversation_id)
            body, source = draft.body, "manual"
            if draft.ai_event_id is not None:
                reply = db.execute("SELECT reply FROM conversation_turns WHERE event_id=%s AND status IN ('draft','dry_run')",
                                   (latest,)).fetchone()
                if latest != draft.ai_event_id or not reply or not reply["reply"]:
                    raise HTTPException(409, "The selected AI draft is no longer current")
                body, source = reply["reply"], "ai"
            return db.execute("""
                INSERT INTO dashboard_reply_reviews (conversation_id,inbound_event_id,source,body)
                VALUES (%s,%s,%s,%s) RETURNING id
            """, (conversation_id,latest,source,body)).fetchone()
    except psycopg.Error:
        raise HTTPException(503, "Database unavailable") from None


@app.post("/api/dashboard/conversations/{conversation_id}/reviews/{review_id}/approve")
def approve_review(conversation_id: int, review_id: int, auth=Depends(dashboard_operator)):
    repo, account = auth
    try:
        with repo.connect() as db:
            flags=repo.settings(db,lock=True)
            latest = _review_target(db, account, conversation_id)
            result = db.execute("""
                UPDATE dashboard_reply_reviews SET approved_at=clock_timestamp(),approved_by='dashboard_operator',approved_controls_revision=%s
                WHERE id=%s AND conversation_id=%s AND inbound_event_id=%s AND approved_at IS NULL
                RETURNING id,approved_at
            """, (flags["updated_at"],review_id,conversation_id,latest)).fetchone()
            if not result:
                raise HTTPException(409, "This review is stale, missing or already approved")
            return result
    except psycopg.Error:
        raise HTTPException(503, "Database unavailable") from None


app.mount("/assets", StaticFiles(directory=DIST / "assets", check_dir=False))


@app.get("/{client_path:path}")
def index(client_path: str):
    if client_path not in {"", "inbox", "leads", "automation", "publisher", "settings","campaigns","campaign-analytics","knowledge"}:
        raise HTTPException(404)
    if not (DIST / "index.html").is_file():
        raise HTTPException(503, "Build the dashboard before launching it")
    return FileResponse(DIST / "index.html")

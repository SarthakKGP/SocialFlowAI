"""Local, authenticated inbox and lead API. The tunnel app does not mount this router."""

import hmac

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict

from backend.config import ConfigError, database_url, env_reader
from backend.events import numeric_id
from backend.repository import Repository

router = APIRouter(prefix="/api")
bearer = HTTPBearer(auto_error=False)


def operator(request: Request, response: Response, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    response.headers["Cache-Control"] = "no-store"
    if request.client is None or request.client.host not in {"127.0.0.1","::1"}:
        raise HTTPException(403,"Local operator access required")
    try:
        read=env_reader()
        secret=read("OPERATOR_API_TOKEN")
        account=numeric_id(read("INSTAGRAM_ACCOUNT_ID"))
        if not account or len(secret)<32:
            raise ConfigError("Operator configuration unavailable")
        if not credentials or not hmac.compare_digest(credentials.credentials.encode(),secret.encode()):
            raise HTTPException(401,"Operator authorization required",headers={"WWW-Authenticate":"Bearer"})
        return Repository(database_url()),account
    except ConfigError:
        raise HTTPException(503,"Operator configuration unavailable") from None


def _query(auth, statement, params=(), *, one=False):
    repo,account=auth
    try:
        with repo.connect() as db:
            db.execute("SET TRANSACTION READ ONLY")
            rows=db.execute(statement,(account,*params))
            return rows.fetchone() if one else rows.fetchall()
    except psycopg.Error:
        raise HTTPException(503,"Database unavailable") from None


@router.get("/conversations")
def conversations(limit: int=25, offset: int=0, q: str=Query(default="",max_length=100), auth=Depends(operator)):
    return _query(auth,"""
        SELECT c.id,c.status,c.last_inbound_at,c.automation_paused,c.human_takeover,
               c.created_at,c.updated_at,l.conversation_id AS lead_id,l.name AS lead_name
        FROM conversations c LEFT JOIN conversation_leads l ON l.conversation_id=c.id AND c.consent_event_id IS NOT NULL
        WHERE c.account_id=%s AND strpos(lower(concat_ws(' ',c.id::text,l.name,l.email)),lower(%s))>0
        ORDER BY c.last_inbound_at DESC,c.id DESC LIMIT %s OFFSET %s
    """,(q.strip(),max(1,min(limit,100)),max(offset,0)))


def _require_conversation(auth, conversation_id):
    record=_query(auth,"SELECT id FROM conversations WHERE account_id=%s AND id=%s",(conversation_id,),one=True)
    if record is None:
        raise HTTPException(404,"Conversation not found")


@router.get("/conversations/{conversation_id}/history")
def history(conversation_id: int, limit: int=25, offset: int=0, auth=Depends(operator)):
    _require_conversation(auth,conversation_id)
    return _query(auth,"""
        WITH scoped AS (SELECT id FROM conversations WHERE account_id=%s AND id=%s)
        SELECT h.* FROM (
          SELECT m.event_id,'inbound' AS direction,e.body AS text,m.occurred_at AS recorded_at,
                 'received' AS status,NULL::integer AS http_status,'customer' AS source,'[]'::jsonb AS knowledge_sources
          FROM messages m JOIN webhook_events e ON e.id=m.event_id
          WHERE m.conversation_id IN (SELECT id FROM scoped)
          UNION ALL
          SELECT t.event_id,'outbound',t.reply,t.updated_at,t.status,t.http_status,'ai',t.knowledge_sources
          FROM conversation_turns t JOIN messages m USING(event_id)
          WHERE m.conversation_id IN (SELECT id FROM scoped)
          UNION ALL
          SELECT a.inbound_event_id,'outbound',r.body,coalesce(a.finished_at,a.started_at),a.status,a.http_status,'manual','[]'::jsonb
          FROM manual_dm_attempts a JOIN dashboard_reply_reviews r ON r.id=a.review_id
          WHERE r.conversation_id IN (SELECT id FROM scoped)
        ) h ORDER BY h.recorded_at DESC,h.event_id DESC,h.direction,h.source LIMIT %s OFFSET %s
    """,(conversation_id,max(1,min(limit,100)),max(offset,0)))


LEAD_QUERY = """
    SELECT l.* FROM conversation_leads l JOIN conversations c ON c.id=l.conversation_id
    WHERE c.account_id=%s AND c.consent_event_id IS NOT NULL
"""


@router.get("/leads")
def leads(status: str | None=None, limit: int=25, offset: int=0,
          q: str=Query(default="",max_length=100), auth=Depends(operator)):
    if status is not None and status not in {"new","qualified","closed"}:
        raise HTTPException(422,"Invalid lead status")
    return _query(auth,LEAD_QUERY+""" AND (%s::text IS NULL OR l.status=%s)
             AND strpos(lower(concat_ws(' ',l.name,l.email,l.phone,l.interest,l.experience,l.requirements)),lower(%s))>0
             ORDER BY l.updated_at DESC,l.conversation_id DESC LIMIT %s OFFSET %s""",
                  (status,status,q.strip(),max(1,min(limit,100)),max(offset,0)))


@router.get("/leads/{lead_id}")
def lead(lead_id:int, auth=Depends(operator)):
    result=_query(auth,LEAD_QUERY+" AND l.conversation_id=%s",(lead_id,),one=True)
    if result is None:
        raise HTTPException(404,"Lead not found")
    return result


class ConversationControls(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    paused: bool | None=None
    human_takeover: bool | None=None


@router.patch("/conversations/{conversation_id}/controls")
def controls(conversation_id:int, change:ConversationControls, auth=Depends(operator)):
    if change.paused is None and change.human_takeover is None:
        raise HTTPException(422,"Provide at least one control")
    repo,account=auth
    try:
        with repo.connect() as db:
            row=db.execute("""
                UPDATE conversations SET automation_paused=coalesce(%s,automation_paused),
                    human_takeover=coalesce(%s,human_takeover),updated_at=now()
                WHERE account_id=%s AND id=%s RETURNING id,automation_paused,human_takeover
            """,(change.paused,change.human_takeover,account,conversation_id)).fetchone()
            if row is None:
                raise HTTPException(404,"Conversation not found")
            db.execute("""INSERT INTO conversation_control_audit
                (conversation_id,automation_paused,human_takeover,actor)
                VALUES (%(id)s,%(automation_paused)s,%(human_takeover)s,'local_operator')""",row)
        return row
    except psycopg.Error:
        raise HTTPException(503,"Database unavailable") from None

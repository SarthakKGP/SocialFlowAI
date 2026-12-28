"""Persistent AI turns. The worker never delivers outbound messages."""

import re
from datetime import UTC, datetime, timedelta

from pydantic import ValidationError
from psycopg.types.json import Jsonb

from backend.conversation_ai import (
    CONSENT, EMAIL, FALLBACK, GENERAL_GUIDANCE, REVOKE, ProviderFailure, ReplyDecision, customer_knowledge,
    render, supported_lead,
)
from backend.diagnostics import emit
from backend.knowledge import KnowledgeError,retrieve


def in_window(stamp, now=None):
    now = now or datetime.now(UTC)
    return stamp is not None and stamp.utcoffset() is not None and timedelta(0) <= now-stamp < timedelta(hours=24)


def _latest(db, conversation):
    return db.execute("""
        SELECT event_id FROM messages WHERE conversation_id=%s
        ORDER BY occurred_at DESC,event_id DESC LIMIT 1
    """,(conversation,)).fetchone()["event_id"]


def _blocked(row):
    return row["automation_paused"] or row["human_takeover"] or row["status"] == "closed"


def _context(db, row, settings, consent):
    history = db.execute("""
        SELECT role, text FROM (
            SELECT 'customer' AS role,e.body AS text,m.occurred_at AS stamp,m.event_id
            FROM messages m JOIN webhook_events e ON e.id=m.event_id
            WHERE m.conversation_id=%s AND (m.occurred_at,m.event_id)<(%s,%s)
            UNION ALL
            SELECT CASE WHEN t.status='sent' THEN 'assistant' ELSE 'simulated_assistant' END,
                   t.reply, t.updated_at, m.event_id
            FROM conversation_turns t JOIN messages m USING(event_id)
            WHERE m.conversation_id=%s AND (m.occurred_at,m.event_id)<(%s,%s)
              AND t.status IN ('sent','dry_run') AND t.reply IS NOT NULL
            UNION ALL
            SELECT 'assistant',r.body,a.finished_at,m.event_id FROM manual_dm_attempts a
            JOIN dashboard_reply_reviews r ON r.id=a.review_id JOIN messages m ON m.event_id=a.inbound_event_id
            WHERE m.conversation_id=%s AND (m.occurred_at,m.event_id)<(%s,%s) AND a.status='sent'
        ) history ORDER BY stamp DESC,event_id DESC LIMIT %s
    """,(*( (row["id"],row["occurred_at"],row["event_id"])*3 ),settings.history_turns)).fetchall()
    def hide_details(text):
        return re.sub(r"(?<!\w)\+?[0-9][0-9 ().-]{6,30}[0-9]", "[phone]", EMAIL.sub("[email]",text))

    latest = row["body"] if consent else hide_details(row["body"])
    latest = latest[:settings.context_chars]
    remaining = settings.context_chars-len(latest)
    selected = []
    for item in history:
        if remaining <= 0:
            break
        text = hide_details(item["text"])[:remaining]
        selected.append({"role":item["role"],"text":text})
        remaining -= len(text)
    campaign=db.execute("""SELECT left(g.plan->>'objective',300) AS objective,g.plan->'questions' AS questions
        FROM growth_conversations gc JOIN growth_campaigns g ON g.id=gc.campaign_id
        WHERE gc.conversation_id=%s AND g.account_id=%s AND g.state='active'""",(row["id"],row["account_id"])).fetchone()
    previous=next((item["text"] for item in selected if item["role"]=="customer"),None)
    try:
        retrieval=retrieve(db,row["account_id"],hide_details(latest),previous=previous)
    except KnowledgeError:
        retrieval={"sources":[],"conflicting":False,"profile":{"unavailable":True},"mode":"lexical"}
    return {"history":list(reversed(selected)),"latest_customer_message":latest,"consent":consent,
            "knowledge":{} if retrieval["profile"] else customer_knowledge(settings.knowledge.model_dump(exclude_none=True)),
            "educational_guidance":GENERAL_GUIDANCE,"campaign_context":campaign,"knowledge_hub":retrieval}


def _claim(repo, account, settings, customer, event_id=None):
    with repo.connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(367142804)")
        db.execute("""UPDATE conversation_turns SET status='failed',reason='generation_interrupted',updated_at=now()
                      WHERE status='generating' AND scheduled_at<now()-interval '2 minutes'""")
        row = db.execute("""
            SELECT c.*, m.event_id,m.occurred_at,e.body
            FROM messages m JOIN conversations c ON c.id=m.conversation_id
            JOIN webhook_events e ON e.id=m.event_id
            LEFT JOIN conversation_turns t ON t.event_id=m.event_id
            WHERE c.account_id=%s AND (%s::text IS NULL OR c.contact_id=%s) AND t.event_id IS NULL
              AND (%s::bigint IS NULL OR m.event_id=%s)
              AND NOT EXISTS (SELECT 1 FROM conversation_turns running JOIN messages prior USING(event_id)
                              WHERE prior.conversation_id=c.id AND running.status='generating')
            ORDER BY m.occurred_at DESC,m.event_id DESC LIMIT 1 FOR UPDATE OF c
        """,(account,customer,customer,event_id,event_id)).fetchone()
        if not row:
            return None
        event, conversation = row["event_id"], row["id"]
        controls = repo.settings(db)
        consent = row["consent_event_id"] is not None
        command = row["body"].strip().casefold()
        reason = None
        reply = None
        if command == REVOKE.casefold():
            db.execute("UPDATE conversations SET consent_event_id=NULL,updated_at=now() WHERE id=%s",(conversation,))
            reason = "consent_revoked"
        elif event != _latest(db,conversation):
            reason = "superseded"
        elif not in_window(row["occurred_at"]) or not row["body"].strip():
            reason = "ineligible_message"
        elif command == CONSENT.casefold():
            db.execute("UPDATE conversations SET consent_event_id=%s,updated_at=now() WHERE id=%s",(event,conversation))
            reason = "consent_recorded"
        elif _blocked(row):
            reason = "conversation_paused"
        elif not (controls["automation_enabled"] or controls["dry_run"]):
            reason = "global_disabled"
        if reason:
            db.execute("INSERT INTO conversation_turns (event_id,status,reason) VALUES (%s,'skipped',%s)",(event,reason))
            return event,reason,None

        usage=db.execute("""
            SELECT count(*) FILTER (WHERE scheduled_at>=now()-interval '1 minute') AS minute,
                   count(*) AS daily, coalesce(bool_or(reason='provider_quota'),false) AS quota_reached
            FROM inference_budget_entries WHERE scheduled_at>=now()-interval '24 hours'
        """).fetchone()
        if usage["quota_reached"] or usage["minute"]>=settings.minute_budget or usage["daily"]>=settings.daily_budget:
            reply=FALLBACK
            reason="local_quota"
        db.execute("""
            INSERT INTO conversation_turns (event_id,status,reason,reply,needs_human,provider_requested)
            VALUES (%s,%s,%s,%s,%s,%s)
        """,(event,("dry_run" if controls["dry_run"] else "draft") if reason else "generating",
             reason,reply,bool(reason),not reason))
        context = None if reason else _context(db,row,settings,consent)
        return event,reason,context


def _save_lead(db, conversation, fields):
    db.execute("""
        INSERT INTO conversation_leads (conversation_id,name,email,phone,interest,experience,requirements)
        VALUES (%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (conversation_id) DO UPDATE SET
            name=coalesce(conversation_leads.name,excluded.name),
            email=coalesce(conversation_leads.email,excluded.email),
            phone=coalesce(conversation_leads.phone,excluded.phone),
            interest=coalesce(conversation_leads.interest,excluded.interest),
            experience=coalesce(conversation_leads.experience,excluded.experience),
            requirements=coalesce(conversation_leads.requirements,excluded.requirements),updated_at=now()
    """,(conversation, *(fields.get(key) for key in ("name","email","phone","interest","experience","requirements"))))


def process_turn(repo, account, settings, provider, *, customer=None,event_id=None):
    claim=_claim(repo,account,settings,customer,event_id)
    if not claim:
        return False
    event,reason,context=claim
    if context is None:
        emit("conversation_turn",event_id=event,outcome=reason)
        return True
    fields={}
    intent=None
    provider_http_status=None
    provenance=[]
    try:
        decision=ReplyDecision.model_validate_json(provider.generate(context))
        retrieval=context["knowledge_hub"]
        reply,human=render(decision,context["knowledge"],consent=context["consent"],retrieval=retrieval,
                           prior_customer=any(item["role"]=="customer" for item in context["history"]))
        provenance=[{**{key:value for key,value in source.items() if key!="text"},
                     "selected":decision.evidence_ref==source["ref"] and not human}
                    for source in retrieval["sources"]]
        intent=decision.intent
        if context["consent"]:
            fields=supported_lead(decision.lead,context["latest_customer_message"])
    except ValidationError:
        reply,human,reason=FALLBACK,True,"invalid_model_output"
    except ProviderFailure as error:
        reply,human=FALLBACK,True
        reason=str(error) if str(error) in {
            "timeout","provider_quota","provider_auth","provider_transport","provider_api_failure","local_inference_guard",
        } else "provider_error"
        provider_http_status=error.http_status
    with repo.connect() as db:
        conversation=db.execute("""
            SELECT c.*,m.occurred_at FROM conversations c JOIN messages m ON m.conversation_id=c.id
            WHERE m.event_id=%s AND c.account_id=%s FOR UPDATE OF c
        """,(event,account)).fetchone()
        controls=repo.settings(db)
        status="dry_run" if controls["dry_run"] else "draft"
        if (_blocked(conversation) or _latest(db,conversation["id"])!=event or
                not in_window(conversation["occurred_at"]) or
                not (controls["automation_enabled"] or controls["dry_run"]) or
                db.execute("SELECT status FROM conversation_turns WHERE event_id=%s FOR UPDATE",(event,)).fetchone()["status"]!="generating"):
            status,reason,reply,human="skipped","state_changed",None,False
        elif fields and conversation["consent_event_id"] is not None:
            _save_lead(db,conversation["id"],fields)
        if human:
            db.execute("UPDATE conversations SET status='needs_attention',updated_at=now() WHERE id=%s",
                       (conversation["id"],))
        db.execute("""UPDATE conversation_turns SET status=%s,reason=%s,reply=%s,intent=%s,
                    needs_human=%s,provider_http_status=%s,knowledge_sources=%s,updated_at=now()
                    WHERE event_id=%s AND status='generating'""",
                   (status,reason,reply,intent,human,provider_http_status,Jsonb(provenance),event))
    emit("conversation_turn",event_id=event,outcome=status,reason=reason,provider_http_status=provider_http_status)
    return True

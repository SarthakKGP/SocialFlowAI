"""Separately gated, fresh-event-only demonstration worker."""

from datetime import timedelta

from backend.automation import matches_keywords
from backend.conversation_ai import CONSENT, REVOKE, ProviderFailure
from backend.conversation_dispatch import _candidate
from backend.conversations import process_turn
from backend.meta import MetaError
from backend.phase4_controls import blocked, now, safe_controls


def _stop(db,window,reason):
    db.execute("UPDATE autonomous_windows SET stopped_at=clock_timestamp(),reason=%s WHERE id=%s AND stopped_at IS NULL",
               (reason,window["id"]))


def _window(repo,db,account,*,last_inference=False):
    flags=safe_controls(repo,db)
    window=db.execute("SELECT * FROM autonomous_windows WHERE account_id=%s AND stopped_at IS NULL FOR UPDATE",(account,)).fetchone()
    if not window:
        return None,None
    if (not flags or blocked(flags) or window["controls_revision"]!=flags["updated_at"] or window["expires_at"]<=now()
            or window["outbound_used"]>=window["outbound_budget"]
            or (not last_inference and window["inference_used"]>=window["inference_budget"])):
        _stop(db,window,"expired_revoked_or_budget")
        return None,None
    return window,flags


def arm(repo,account,customers,media_ids,minutes,outbound_budget,inference_budget):
    with repo.connect() as db:
        _window(repo,db,account)
        flags=safe_controls(repo,db)
        if not flags or blocked(flags) or db.execute("SELECT 1 FROM autonomous_windows WHERE stopped_at IS NULL").fetchone():
            return None
        return db.execute("""INSERT INTO autonomous_windows(account_id,customers,media_ids,controls_revision,cutoff_at,
                        expires_at,outbound_budget,inference_budget)
                        VALUES (%s,%s,%s,%s,statement_timestamp(),statement_timestamp()+make_interval(mins=>%s),%s,%s)
                        RETURNING id,cutoff_at,expires_at""",
                          (account,customers,media_ids,flags["updated_at"],minutes,outbound_budget,inference_budget)).fetchone()


def cancel(repo,account):
    with repo.connect() as db:
        repo.settings(db,lock=True)
        return bool(db.execute("UPDATE autonomous_windows SET stopped_at=clock_timestamp(),reason='operator_cancelled' WHERE account_id=%s AND stopped_at IS NULL",(account,)).rowcount)


def _fresh(stamp,window):
    return stamp is not None and window["cutoff_at"]<=stamp<=now() and now()-stamp<=timedelta(minutes=15)


class _ScopedInference:
    def __init__(self, repo, account, window_id, event, provider):
        self.repo,self.account,self.window_id,self.event,self.provider=repo,account,window_id,event,provider

    def generate(self,context):
        with self.repo.connect() as db:
            window,_=_window(self.repo,db,self.account,last_inference=True)
            current=db.execute("""SELECT 1 FROM conversations c JOIN messages m ON m.conversation_id=c.id
                              WHERE m.event_id=%s AND c.account_id=%s AND NOT c.human_takeover AND NOT c.automation_paused
                              AND c.status<>'closed' AND NOT EXISTS (SELECT 1 FROM webhook_events newer
                                WHERE newer.kind='message' AND newer.account_id=c.account_id AND newer.actor_id=c.contact_id
                                AND (newer.occurred_at,newer.id)>(m.occurred_at,m.event_id))""",
                               (self.event["id"],self.account)).fetchone()
            if not window or window["id"]!=self.window_id or not current or not _fresh(self.event["received_at"],window):
                raise ProviderFailure("local_inference_guard")
        return self.provider.generate(context)


def _reserve(repo,db,account,event,window_id,action,created,rule):
    window,flags=_window(repo,db,account,last_inference=True)
    if not window or window["id"]!=window_id or not _fresh(event["received_at"],window) or not _fresh(created,window):
        return None
    if repo.recent_attempts(db)>=flags["writes_per_minute"]:
        _stop(db,window,"reply_rate_limit")
        return None
    if action=="dm":
        row=_candidate(db,account,event["actor_id"],event["id"])
        if not row or row["dispatch_at"]:
            return None
        text=row["reply"]
        db.execute("UPDATE conversation_turns SET status='in_flight',dispatch_at=clock_timestamp() WHERE event_id=%s",(event["id"],))
    else:
        if db.execute("SELECT 1 FROM conversations WHERE account_id=%s AND contact_id=%s AND (automation_paused OR human_takeover OR status='closed') FOR UPDATE",(account,event["actor_id"])).fetchone():
            return None
        current=db.execute("SELECT * FROM automation_rules WHERE id=%s AND account_id=%s AND enabled FOR UPDATE",(rule["id"],account)).fetchone()
        if not current or current["updated_at"]!=rule["updated_at"] or repo.has_attempt(db,event["id"],action):
            return None
        text=current["public_reply" if action=="public" else "private_reply"]
        if not text:
            return None
        repo.reserve(db,event["id"],action)
    db.execute("UPDATE autonomous_windows SET outbound_used=outbound_used+1 WHERE id=%s",(window_id,))
    return text


def _deliver(repo,client,account,event,window,action,created,rule=None):
    with repo.connect() as db:
        text=_reserve(repo,db,account,event,window["id"],action,created,rule)
    if not text:
        return "skipped"
    status,identifier,code,subcode,error_kind=None,None,None,None,None
    try:
        with repo.connect() as db:
            flags=safe_controls(repo,db)
            active=db.execute("SELECT 1 FROM autonomous_windows WHERE id=%s AND stopped_at IS NULL",(window["id"],)).fetchone()
            paused=db.execute("SELECT 1 FROM conversations WHERE account_id=%s AND contact_id=%s AND (automation_paused OR human_takeover OR status='closed')",
                              (account,event["actor_id"])).fetchone()
        if (not flags or flags["updated_at"]!=window["controls_revision"] or not active or paused
                or now()>=window["expires_at"] or not _fresh(created,window)):
            raise MetaError("expired")
        if action=="dm":
            identifier,status=client.conversation_reply(event["actor_id"],text)
        elif action=="public":
            identifier=client.public_reply(event["external_id"],text)
        else:
            identifier=client.private_reply(event["external_id"],text)
        outcome="sent"
    except MetaError as error:
        error_kind=error.outcome
        outcome="unknown" if error_kind=="unknown" else "failed"
        status,code,subcode=error.status,error.code,error.subcode
    with repo.connect() as db:
        repo.settings(db,lock=True)
        if action=="dm":
            db.execute("""UPDATE conversation_turns SET status=%s,reason=%s,provider_id=%s,http_status=%s,
                          meta_code=%s,meta_subcode=%s,updated_at=clock_timestamp() WHERE event_id=%s""",
                       (outcome,outcome,identifier,status,code,subcode,event["id"]))
        else:
            db.execute("""UPDATE outbound_message_attempts SET outcome=%s,provider_id=%s,http_status=%s,
                          meta_code=%s,meta_subcode=%s,finished_at=clock_timestamp() WHERE event_id=%s AND action=%s""",
                       (outcome,identifier,status,code,subcode,event["id"],action))
        if error_kind:
            repo.apply_meta_outcome(db,error_kind)
            _stop(db,window,"dispatch_failure")
    return outcome


def cycle(repo,client,settings,provider):
    with repo.connect() as lock:
        if not lock.execute("SELECT pg_try_advisory_lock(367142806) AS acquired").fetchone()["acquired"]:
            return None
        try:
            return _cycle(repo,client,client.settings.account_id,settings,provider)
        except Exception:
            with repo.connect() as db:
                repo.settings(db,lock=True)
                db.execute("""UPDATE autonomous_windows SET stopped_at=clock_timestamp(),reason='unexpected_failure'
                            WHERE account_id=%s AND stopped_at IS NULL""",(client.settings.account_id,))
            raise


def _cycle(repo,client,account,settings,provider):
    with repo.connect() as db:
        window,_=_window(repo,db,account)
        if not window:
            return None
        if db.execute("SELECT 1 FROM autonomous_events WHERE window_id=%s AND outcome='claimed'",(window["id"],)).fetchone():
            _stop(db,window,"interrupted")
            return "interrupted"
        event=db.execute("""SELECT e.* FROM webhook_events e
                         WHERE e.account_id=%s AND e.actor_id=ANY(%s) AND e.received_at>=%s AND e.received_at<=clock_timestamp()
                         AND e.received_at>=clock_timestamp()-interval '15 minutes' AND e.processed_at IS NOT NULL
                         AND NOT EXISTS (SELECT 1 FROM autonomous_events a WHERE a.event_id=e.id)
                         AND ((e.kind='comment' AND e.media_id=ANY(%s) AND e.excluded_reason IS NULL)
                           OR (e.kind='message' AND NOT EXISTS (SELECT 1 FROM conversation_turns t WHERE t.event_id=e.id)
                               AND NOT EXISTS (SELECT 1 FROM manual_dm_attempts t WHERE t.inbound_event_id=e.id)))
                         ORDER BY e.id LIMIT 1""",(account,window["customers"],window["cutoff_at"],window["media_ids"])).fetchone()
        if not event:
            return None
        db.execute("INSERT INTO autonomous_events VALUES (%s,%s,'claimed')",(event["id"],window["id"]))
        rule=None
        if event["kind"]=="message" and _fresh(event["occurred_at"],window):
            if event["body"].strip().casefold() not in {CONSENT.casefold(),REVOKE.casefold()}:
                db.execute("UPDATE autonomous_windows SET inference_used=inference_used+1 WHERE id=%s",(window["id"],))
        elif event["kind"]=="comment":
            rule=next((r for r in repo.rules(db,account,event["media_id"]) if r["enabled"] and matches_keywords(event["body"],r["keywords"])),None)
    outcome="skipped"
    if event["kind"]=="message" and _fresh(event["occurred_at"],window) and now()<window["expires_at"]:
        scoped=_ScopedInference(repo,account,window["id"],event,provider)
        process_turn(repo,account,settings,scoped,customer=event["actor_id"],event_id=event["id"])
        with repo.connect() as db:
            turn=db.execute("SELECT status,reason FROM conversation_turns WHERE event_id=%s",(event["id"],)).fetchone()
        if turn and turn["status"] in {"dry_run","draft"}:
            outcome="failure" if turn["reason"] else _deliver(repo,client,account,event,window,"dm",event["occurred_at"])
    elif rule and now()<window["expires_at"]:
        try:
            created=client.comment_created_at(event["external_id"])
        except MetaError:
            outcome="failure"
        else:
            for action in ("public","private"):
                if rule["public_reply" if action=="public" else "private_reply"]:
                    outcome=_deliver(repo,client,account,event,window,action,created,rule)
                    if outcome!="sent":
                        break
    with repo.connect() as db:
        db.execute("UPDATE autonomous_events SET outcome=%s WHERE event_id=%s",(outcome,event["id"]))
        if outcome=="failure":
            _stop(db,window,"provider_failure")
        _window(repo,db,account)
    return outcome

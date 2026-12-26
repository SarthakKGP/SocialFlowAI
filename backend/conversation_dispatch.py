"""One-shot, operator-approved delivery for a reviewed conversation draft."""

from datetime import UTC, datetime

from backend.conversations import _blocked, in_window
from backend.meta import MetaError


def _candidate(db, account, customer, event):
    if not customer or customer == account:
        return None
    row=db.execute("""
        SELECT t.*,c.contact_id,c.last_inbound_at,c.status AS conversation_status,
               c.automation_paused,c.human_takeover,m.occurred_at
        FROM conversation_turns t JOIN messages m USING(event_id)
        JOIN conversations c ON c.id=m.conversation_id JOIN webhook_events e ON e.id=m.event_id
        WHERE c.account_id=%s AND c.contact_id=%s AND t.event_id=%s
          AND e.account_id=c.account_id AND e.actor_id=c.contact_id AND e.kind='message'
          AND NOT EXISTS (SELECT 1 FROM manual_dm_attempts a WHERE a.inbound_event_id=m.event_id)
          AND NOT EXISTS (SELECT 1 FROM webhook_events newer WHERE newer.kind='message'
            AND newer.account_id=c.account_id AND newer.actor_id=c.contact_id
            AND (newer.occurred_at,newer.id)>(m.occurred_at,m.event_id))
        FOR UPDATE OF c,t
    """,(account,customer,event)).fetchone()
    if not row or row["status"] not in {"dry_run","draft"} or not row["reply"] or row["needs_human"]:
        return None
    if _blocked({"status":row["conversation_status"],"automation_paused":row["automation_paused"],
                 "human_takeover":row["human_takeover"]}) or not in_window(row["occurred_at"]):
        return None
    return row


def arm_dm(repo, account, customer, event):
    with repo.connect() as db:
        flags=repo.settings(db,lock=True)
        if flags["automation_enabled"] or not flags["dry_run"] or repo.active_test(db):
            return "safe_controls_required"
        if db.execute("""SELECT 1 FROM conversation_approvals WHERE stopped_at IS NULL
                         UNION ALL SELECT 1 FROM conversation_turns WHERE status='in_flight' LIMIT 1""").fetchone():
            return "approval_or_attempt_active"
        if not _candidate(db,account,customer,event):
            return "draft_not_eligible"
        inserted=db.execute("""INSERT INTO conversation_approvals (event_id,expires_at)
              VALUES (%s,clock_timestamp()+interval '5 minutes') ON CONFLICT DO NOTHING""",(event,)).rowcount
        if not inserted:
            return "already_approved"
        repo._test_controls(db,True,"conversation_test_armed","local_operator")
    return "armed"


def _close(repo,db,event):
    if db.execute("UPDATE conversation_approvals SET stopped_at=now() WHERE event_id=%s AND stopped_at IS NULL",
                  (event,)).rowcount:
        repo._test_controls(db,False,"conversation_test_disarmed","conversation_dispatch")


def send_dm(repo,client,account,customer,event):
    if account!=client.settings.account_id:
        return "invalid_account"
    with repo.connect() as db:
        flags=repo.settings(db,lock=True)
        repo.expire_dm(db)
        approval=db.execute("""SELECT expires_at FROM conversation_approvals
            WHERE stopped_at IS NULL AND event_id=%s AND expires_at>clock_timestamp()""",(event,)).fetchone()
        if not approval or not flags["automation_enabled"] or flags["dry_run"] or repo.active_test(db):
            return "approval_required"
        candidate=_candidate(db,account,customer,event)
        if not candidate or repo.recent_attempts(db)>=flags["writes_per_minute"] or (
            flags["blocked_until"] and flags["blocked_until"]>datetime.now(UTC)
        ):
            _close(repo,db,event)
            return "dispatch_blocked"
        db.execute("""UPDATE conversation_turns SET status='in_flight',dispatch_at=clock_timestamp(),
                      updated_at=now() WHERE event_id=%s""",(event,))
    outcome,status,provider_id,code,subcode="failed",None,None,None,None
    if datetime.now(UTC)<approval["expires_at"] and in_window(candidate["occurred_at"]):
        try:
            provider_id,status=client.conversation_reply(customer,candidate["reply"])
            outcome="sent"
        except MetaError as error:
            outcome="unknown" if error.outcome=="unknown" else error.outcome
            status,code,subcode=error.status,error.code,error.subcode
    with repo.connect() as db:
        repo.settings(db,lock=True)
        repo.apply_meta_outcome(db,outcome)
        db.execute("""UPDATE conversation_turns SET status=%s,reason=%s,provider_id=%s,http_status=%s,
                meta_code=%s,meta_subcode=%s,updated_at=now() WHERE event_id=%s AND status='in_flight'""",
            (outcome if outcome in {"sent","unknown"} else "failed",outcome,provider_id,status,code,subcode,event))
        _close(repo,db,event)
    return outcome

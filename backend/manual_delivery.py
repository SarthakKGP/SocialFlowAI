"""One operator-confirmed DM per inbound event."""

import hashlib
from datetime import timedelta

from backend.conversations import in_window
from backend.meta import MetaError
from backend.phase4_controls import blocked, now, safe_controls


def fingerprint(body):
    return hashlib.sha256(body.encode()).hexdigest()


def send_review(repo, client, account, customer, conversation_id, review_id, digest):
    if client.settings.account_id != account or not customer or customer == account:
        return "blocked"
    with repo.connect() as db:
        flags = safe_controls(repo, db)
        if not flags or blocked(flags) or repo.recent_attempts(db) >= flags["writes_per_minute"]:
            return "blocked"
        row = db.execute("""
            SELECT r.*,m.occurred_at FROM dashboard_reply_reviews r JOIN conversations c ON c.id=r.conversation_id
            JOIN messages m ON m.event_id=r.inbound_event_id AND m.conversation_id=c.id
            JOIN webhook_events e ON e.id=m.event_id
            WHERE r.id=%s AND c.id=%s AND c.account_id=%s AND c.contact_id=%s
            AND e.kind='message' AND e.account_id=c.account_id AND e.actor_id=c.contact_id
            AND c.human_takeover AND NOT c.automation_paused AND c.status<>'closed'
            AND NOT EXISTS (SELECT 1 FROM webhook_events newer WHERE newer.account_id=c.account_id
               AND newer.actor_id=c.contact_id AND newer.kind='message'
               AND (newer.occurred_at,newer.id)>(m.occurred_at,m.event_id))
            FOR UPDATE OF c,r
        """, (review_id,conversation_id,account,customer)).fetchone()
        if (not row or row["source"]!="manual" or not row["approved_at"] or not in_window(row["occurred_at"])
                or row["approved_controls_revision"]!=flags["updated_at"]
                or not 0 <= (now()-row["approved_at"]).total_seconds() < 300 or fingerprint(row["body"])!=digest):
            return "ineligible"
        if db.execute("""SELECT 1 FROM conversation_turns WHERE event_id=%s AND
                      (dispatch_at IS NOT NULL OR status='generating')""", (row["inbound_event_id"],)).fetchone():
            return "already_attempted_or_generating"
        if not db.execute("""INSERT INTO manual_dm_attempts (review_id,inbound_event_id,status)
                          VALUES (%s,%s,'in_flight') ON CONFLICT DO NOTHING RETURNING review_id""",
                          (review_id,row["inbound_event_id"])).fetchone():
            return "already_attempted"
    outcome, provider_id, status, code, subcode = "failed", None, None, None, None
    with repo.connect() as db:
        current=safe_controls(repo,db)
        eligible=db.execute("""SELECT 1 FROM conversations c JOIN messages m ON m.conversation_id=c.id
                            WHERE c.id=%s AND c.human_takeover AND NOT c.automation_paused AND c.status<>'closed'
                            AND m.event_id=%s AND NOT EXISTS (SELECT 1 FROM webhook_events newer
                            WHERE newer.account_id=c.account_id AND newer.actor_id=c.contact_id AND newer.kind='message'
                            AND (newer.occurred_at,newer.id)>(m.occurred_at,m.event_id))""",
                            (conversation_id,row["inbound_event_id"])).fetchone()
    if (current and current["updated_at"]==row["approved_controls_revision"] and not blocked(current) and eligible
            and now()<row["approved_at"]+timedelta(minutes=5) and in_window(row["occurred_at"])):
        try:
            provider_id,status = client.conversation_reply(customer,row["body"])
            outcome = "sent"
        except MetaError as error:
            outcome = "unknown" if error.outcome=="unknown" else "failed"
            status,code,subcode = error.status,error.code,error.subcode
            with repo.connect() as db:
                repo.settings(db,lock=True)
                repo.apply_meta_outcome(db,error.outcome)
    with repo.connect() as db:
        db.execute("""UPDATE manual_dm_attempts SET status=%s,provider_id=%s,http_status=%s,meta_code=%s,meta_subcode=%s,
                      finished_at=clock_timestamp() WHERE review_id=%s AND status='in_flight'""",
                   (outcome,provider_id,status,code,subcode,review_id))
    return outcome

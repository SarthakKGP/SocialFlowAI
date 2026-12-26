"""PostgreSQL persistence for the webhook inbox and automation."""

from datetime import UTC
from getpass import getuser
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from backend.events import Event

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"
SAMPLE_RULE = "Python course"
SAMPLE_PUBLIC = "Thanks for your interest! Check your DM."
SAMPLE_PRIVATE = "Hey! Thanks for your interest in our Python course. Reply to this message to learn more."


class Repository:
    def __init__(self, dsn: str):
        self._dsn = dsn

    def connect(self):
        return psycopg.connect(self._dsn, connect_timeout=3, row_factory=dict_row)

    def initialize(self, account: str) -> None:
        with self.connect() as db:
            db.execute("SELECT pg_advisory_xact_lock(367142802)")
            db.execute("""
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now()
                )
            """)
            applied = {row["name"] for row in db.execute("SELECT name FROM schema_migrations")}
            for file in sorted(MIGRATIONS.glob("*.sql")):
                if file.name not in applied:
                    db.execute(file.read_text(encoding="utf-8"))
                    db.execute("INSERT INTO schema_migrations VALUES (%s, DEFAULT)", (file.name,))
            db.execute("INSERT INTO instagram_accounts (id) VALUES (%s) ON CONFLICT DO NOTHING", (account,))
            db.execute("""
                INSERT INTO automation_rules (account_id, name, keywords, public_reply, private_reply)
                VALUES (%s, %s, ARRAY['PYTHON'], %s, %s) ON CONFLICT (account_id, name) DO NOTHING
            """, (account, SAMPLE_RULE, SAMPLE_PUBLIC, SAMPLE_PRIVATE))

    def record_events(self, events: list[Event]) -> int:
        if not events:
            return 0
        with self.connect() as db, db.cursor() as cursor:
            db.execute("SET LOCAL statement_timeout = '3s'")
            cursor.executemany("""
                INSERT INTO webhook_events
                    (account_id, kind, external_id, actor_id, occurred_at, body, media_id, excluded_reason, received_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, coalesce(%s, now()))
                ON CONFLICT (account_id, kind, external_id) DO NOTHING
            """, [
                (event.account_id, event.kind, event.external_id, event.actor_id, event.occurred_at,
                 event.text, event.media_id, event.excluded_reason, event.received_at)
                for event in sorted(events, key=lambda event: (event.account_id, event.kind, event.external_id))
            ])
            return cursor.rowcount

    @staticmethod
    def next_event(db, account: str) -> dict | None:
        return db.execute("""
            SELECT * FROM webhook_events WHERE account_id = %s AND processed_at IS NULL
            ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED
        """, (account,)).fetchone()

    @staticmethod
    def settings(db, *, lock: bool = False) -> dict:
        suffix = " FOR UPDATE" if lock else ""
        return db.execute("SELECT * FROM application_settings WHERE singleton" + suffix).fetchone()

    @staticmethod
    def rules(db, account: str, media_id: str) -> list[dict]:
        return db.execute("""
            SELECT * FROM automation_rules
            WHERE account_id = %s AND (media_id IS NULL OR media_id = %s) ORDER BY id
        """, (account, media_id)).fetchall()

    @staticmethod
    def complete_event(db, event_id: int, outcome: str, rule_id: int | None = None) -> None:
        db.execute("""
            INSERT INTO automation_executions (event_id, rule_id, outcome) VALUES (%s, %s, %s)
        """, (event_id, rule_id, outcome))
        db.execute("UPDATE webhook_events SET processed_at = now() WHERE id = %s", (event_id,))

    @staticmethod
    def record_message(db, event: dict) -> None:
        conversation = db.execute("""
            INSERT INTO conversations (account_id, contact_id, last_inbound_at)
            VALUES (%(account_id)s, %(actor_id)s, %(occurred_at)s)
            ON CONFLICT (account_id, contact_id) DO UPDATE
            SET last_inbound_at = greatest(conversations.last_inbound_at, excluded.last_inbound_at),
                updated_at = now()
            RETURNING id
        """, event).fetchone()
        db.execute("""
            INSERT INTO messages (event_id, conversation_id, provider_id, occurred_at)
            VALUES (%s, %s, %s, %s)
        """, (event["id"], conversation["id"], event["external_id"], event["occurred_at"]))

    def set_controls(self, enabled: bool | None, dry_run: bool | None, rate: int | None) -> None:
        with self.connect() as db:
            self.settings(db, lock=True)
            if enabled is False or dry_run is True:
                approval = self.active_test(db)
                if approval:
                    self.close_test(db, approval["id"], "controls_changed", getuser())
                    enabled, dry_run = False, True
                if db.execute("UPDATE conversation_approvals SET stopped_at=now() WHERE stopped_at IS NULL").rowcount:
                    enabled, dry_run = False, True
            db.execute("""
                WITH updated AS (
                    UPDATE application_settings
                    SET automation_enabled = coalesce(%s, automation_enabled),
                        dry_run = coalesce(%s, dry_run),
                        writes_per_minute = coalesce(%s, writes_per_minute), updated_at = now()
                    WHERE singleton
                    RETURNING automation_enabled, dry_run, writes_per_minute
                )
                INSERT INTO automation_control_audit
                    (actor, operation, automation_enabled, dry_run, writes_per_minute)
                SELECT %s, 'settings_changed', automation_enabled, dry_run, writes_per_minute FROM updated
            """, (enabled, dry_run, rate, getuser()))

    def set_rule_enabled(self, account: str, name: str, enabled: bool) -> bool:
        with self.connect() as db:
            return bool(db.execute("""
                WITH updated AS (
                    UPDATE automation_rules SET enabled = %s, updated_at = now()
                    WHERE account_id = %s AND name = %s RETURNING id, enabled
                )
                INSERT INTO automation_control_audit (actor, operation, rule_id, rule_enabled)
                SELECT %s, 'rule_state_changed', id, enabled FROM updated
            """, (enabled, account, name, getuser())).rowcount)

    def save_rule(self, account: str, name: str, keywords: list[str], media: str | None,
                  public: str | None, private: str | None, *, dashboard: bool = False,
                  rule_id: int | None = None) -> bool:
        with self.connect() as db:
            if dashboard:
                flags = self.settings(db, lock=True)
                if flags["automation_enabled"] or not flags["dry_run"]:
                    return False
                if rule_id is not None and not db.execute(
                    "SELECT 1 FROM automation_rules WHERE account_id=%s AND id=%s AND name=%s FOR UPDATE",
                    (account, rule_id, name),
                ).fetchone():
                    return False
            saved = db.execute("""
                INSERT INTO automation_rules (account_id, name, keywords, media_id, public_reply, private_reply)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (account_id, name) DO UPDATE SET
                    keywords = excluded.keywords, media_id = excluded.media_id,
                    public_reply = excluded.public_reply, private_reply = excluded.private_reply,
                    enabled = false, updated_at = now()
                WHERE NOT %s OR automation_rules.id = %s
                RETURNING id
            """, (account, name, keywords, media, public, private, dashboard, rule_id)).fetchone()
            if saved is None:
                return False
            db.execute("""
                INSERT INTO automation_control_audit (actor, operation, rule_id, rule_enabled)
                VALUES (%s, 'rule_saved_disabled', %s, false)
            """, (getuser(), saved["id"]))
            return True

    @staticmethod
    def active_test(db) -> dict | None:
        return db.execute("""
            SELECT *, expires_at <= clock_timestamp() AS expired
            FROM controlled_live_tests WHERE stopped_at IS NULL
        """).fetchone()

    def arm_test(self, account: str, customer: str, media: str, marker: str,
                 max_age_minutes: int, ttl_minutes: int) -> str:
        with self.connect() as db:
            self.settings(db, lock=True)
            self.expire_test(db)
            if self.active_test(db):
                return "already_armed"
            settings = self.settings(db)
            if settings["automation_enabled"] or not settings["dry_run"]:
                return "safe_controls_required"
            if db.execute("SELECT 1 FROM outbound_message_attempts WHERE outcome = 'in_flight' LIMIT 1").fetchone():
                return "action_in_flight"
            rule = db.execute("""
                SELECT id, updated_at FROM automation_rules
                WHERE account_id = %s AND name = %s AND enabled
                    AND (media_id IS NULL OR media_id = %s)
                    AND public_reply IS NOT NULL AND private_reply IS NOT NULL
                FOR UPDATE
            """, (account, SAMPLE_RULE, media)).fetchone()
            if not rule:
                return "test_rule_unavailable"
            db.execute("""
                INSERT INTO controlled_live_tests (
                    account_id, rule_id, rule_updated_at, media_id, customer_id, marker,
                    cutoff_at, expires_at, max_age_minutes
                )
                VALUES (%s, %s, %s, %s, %s, %s, statement_timestamp(),
                        statement_timestamp() + make_interval(mins => %s), %s)
            """, (account, rule["id"], rule["updated_at"], media, customer, marker,
                  ttl_minutes, max_age_minutes))
            self._test_controls(db, True, "live_test_armed", getuser())
        return "armed"

    def revoke_test(self, account: str) -> bool:
        with self.connect() as db:
            self.settings(db, lock=True)
            approval = self.active_test(db)
            if approval and approval["account_id"] == account:
                self.close_test(db, approval["id"], "revoked", getuser())
                return True
        return False

    def expire_test(self, db) -> None:
        approval = self.active_test(db)
        if approval and approval["expired"]:
            self.settings(db, lock=True)
            self.close_test(db, approval["id"], "expired")

    def expire_dm(self, db) -> None:
        if db.execute("""SELECT 1 FROM conversation_approvals
                        WHERE stopped_at IS NULL AND expires_at<=clock_timestamp()""").fetchone():
            self.settings(db,lock=True)
            if db.execute("""UPDATE conversation_approvals SET stopped_at=now()
                WHERE stopped_at IS NULL AND expires_at<=clock_timestamp()""").rowcount:
                self._test_controls(db,False,"conversation_test_expired","worker")

    def close_test(self, db, test_id: int, reason: str, actor: str = "controlled_dispatch") -> None:
        if db.execute("""
            UPDATE controlled_live_tests SET stopped_at = clock_timestamp(), stop_reason = %s
            WHERE id = %s AND stopped_at IS NULL
        """, (reason, test_id)).rowcount:
            self._test_controls(db, False, "live_test_disarmed", actor)

    @staticmethod
    def _test_controls(db, armed: bool, operation: str, actor: str) -> None:
        db.execute("""
            WITH updated AS (
                UPDATE application_settings
                SET automation_enabled = %s, dry_run = %s, updated_at = clock_timestamp()
                WHERE singleton RETURNING automation_enabled, dry_run, writes_per_minute
            )
            INSERT INTO automation_control_audit (actor, operation, automation_enabled, dry_run, writes_per_minute)
            SELECT %s, %s, automation_enabled, dry_run, writes_per_minute FROM updated
        """, (armed, not armed, actor, operation))

    @staticmethod
    def bind_test(db, test_id: int, event_id: int) -> None:
        db.execute("""
            UPDATE controlled_live_tests SET event_id = %s WHERE id = %s AND event_id IS NULL
        """, (event_id, test_id))

    @staticmethod
    def live_event(db, account: str, event_id: int, *, lock: bool = False) -> dict | None:
        suffix = " FOR UPDATE OF r" if lock else ""
        return db.execute("""
            SELECT e.account_id, e.external_id, e.actor_id, e.media_id, e.body, e.received_at,
                   r.id AS rule_id, r.updated_at AS rule_updated_at, r.enabled, r.keywords,
                   r.media_id AS rule_media_id, r.public_reply, r.private_reply
            FROM webhook_events e JOIN automation_executions x ON x.event_id = e.id
            JOIN automation_rules r ON r.id = x.rule_id AND r.account_id = e.account_id
            WHERE e.id = %s AND e.account_id = %s AND e.kind = 'comment'
              AND e.excluded_reason IS NULL AND x.outcome = 'awaiting_approval'
        """ + suffix, (event_id, account)).fetchone()

    @staticmethod
    def has_attempt(db, event_id: int, action: str) -> bool:
        return db.execute("""
            SELECT 1 FROM outbound_message_attempts WHERE event_id = %s AND action = %s
        """, (event_id, action)).fetchone() is not None

    @staticmethod
    def has_in_flight_attempt(db, event_id: int) -> bool:
        return db.execute("""
            SELECT 1 FROM outbound_message_attempts WHERE event_id = %s AND outcome = 'in_flight'
        """, (event_id,)).fetchone() is not None

    @staticmethod
    def recent_attempts(db) -> int:
        return db.execute("""
            SELECT (SELECT count(*) FROM outbound_message_attempts
                    WHERE started_at >= clock_timestamp() - interval '1 minute')
                 + (SELECT count(*) FROM conversation_turns
                    WHERE dispatch_at >= clock_timestamp() - interval '1 minute')
                 + (SELECT count(*) FROM manual_dm_attempts
                    WHERE started_at >= clock_timestamp() - interval '1 minute') AS total
        """).fetchone()["total"]

    @staticmethod
    def reserve(db, event_id: int, action: str) -> None:
        db.execute("""
            INSERT INTO outbound_message_attempts (event_id, action, outcome) VALUES (%s, %s, 'in_flight')
        """, (event_id, action))

    @staticmethod
    def apply_meta_outcome(db, outcome: str) -> None:
        if outcome == "rate_limited":
            db.execute("""
                UPDATE application_settings
                SET blocked_until = greatest(blocked_until, now() + interval '5 minutes'), updated_at = now()
                WHERE singleton
            """)

    def finish(self, test_id: int, event_id: int, action: str, outcome: str, *, provider_id: str | None = None,
               status: int | None = None, code: int | None = None, subcode: int | None = None) -> None:
        with self.connect() as db:
            self.settings(db, lock=True)
            self.apply_meta_outcome(db, outcome)
            db.execute("""
                UPDATE outbound_message_attempts SET outcome = %s, http_status = %s, meta_code = %s,
                    meta_subcode = %s, provider_id = %s, finished_at = now()
                WHERE event_id = %s AND action = %s AND outcome = 'in_flight'
            """, (outcome, status, code, subcode, provider_id, event_id, action))
            if outcome != "sent":
                self.close_test(db, test_id, outcome)
            elif db.execute("""
                SELECT count(*) AS total FROM outbound_message_attempts
                WHERE event_id = %s AND outcome = 'sent'
            """, (event_id,)).fetchone()["total"] == 2:
                self.close_test(db, test_id, "completed")

    def activity(self, account: str) -> dict:
        with self.connect() as db:
            controls = db.execute("""
                SELECT automation_enabled, dry_run, writes_per_minute,
                       coalesce(blocked_until > now(), false) AS provider_cooldown
                FROM application_settings WHERE singleton
            """).fetchone()
            events = db.execute("""
                SELECT e.id, e.kind, (e.processed_at IS NOT NULL) AS processed, x.outcome
                FROM webhook_events e LEFT JOIN automation_executions x ON x.event_id = e.id
                WHERE e.account_id = %s ORDER BY e.id DESC LIMIT 20
            """, (account,)).fetchall()
            attempts = db.execute("""
                SELECT a.event_id, a.action, a.outcome, a.http_status, a.meta_code, a.meta_subcode
                FROM outbound_message_attempts a JOIN webhook_events e ON e.id = a.event_id
                WHERE e.account_id = %s ORDER BY a.started_at DESC LIMIT 20
            """, (account,)).fetchall()
            live_test = db.execute("""
                SELECT event_id, cutoff_at, expires_at, max_age_minutes,
                    CASE WHEN stopped_at IS NOT NULL THEN stop_reason
                         WHEN expires_at <= clock_timestamp() THEN 'expired'
                         ELSE 'armed' END AS state
                FROM controlled_live_tests WHERE account_id = %s ORDER BY id DESC LIMIT 1
            """, (account,)).fetchone()
            if live_test:
                for key in ("cutoff_at", "expires_at"):
                    live_test[key] = live_test[key].astimezone(UTC).isoformat()
            return {"controls": controls, "events": events, "attempts": attempts, "live_test": live_test}

    def stored_comment(self, account: str, event_id: int) -> dict | None:
        with self.connect() as db:
            return db.execute("""
                SELECT external_id, actor_id, media_id, body FROM webhook_events
                WHERE id = %s AND account_id = %s AND kind = 'comment'
            """, (event_id, account)).fetchone()

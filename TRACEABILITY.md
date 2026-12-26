# Requirements traceability

| Requirement | Implementation or planned location | Verification |
| --- | --- | --- |
| F00 | `backend/main.py`, `backend/config.py`, `scripts/check_meta.py` | `tests/test_health.py`, `tests/test_config.py`, local Uvicorn smoke check. |
| F01 | `backend/meta.py`, `scripts/check_meta.py` | `tests/test_meta.py` mocks success, failures, response validation, and scope inspection. A separate live run verified account identity and media-edge access. |
| F10 | `backend/webhooks.py`, `backend/events.py`, `backend/repository.py`, migration 001 | Automated signature, account filtering, persistence, replay and ordering checks. Meta verified the callback, and signed real comment event 5 was persisted. |
| F11 | `backend/automation.py` and `scripts/phase1.py` | Automated keyword, rule state and dry-run checks. Event 5 selected `Python course`, and the worker suppressed a self-comment. |
| F12 | `backend/meta.py`, `backend/automation.py`, `backend/webhooks.py`, migrations 001 and 003 | Automated freshness, scope, deduplication, rate limit and ambiguous-outcome checks. Event 5 recorded one successful public reply and one private DM without retries. The owner confirmed DM receipt. |
| F20 | `backend/conversations.py`, `backend/conversation_ai.py`, migration 004 | PostgreSQL tests cover multi-turn history, model validation, grounded rendering, timeout and quota fallback. |
| F21 | Phase 2 server-side course knowledge in `COURSE_KNOWLEDGE_JSON`. Versioned storage and editing are planned. | Unit and PostgreSQL tests cover approved-fact rendering and missing-fact fallback. |
| F22 | Phase 2 consent and incremental extraction in `backend/conversations.py`. Scoring is planned. | PostgreSQL tests cover opt-in, evidence checks, formatting and preservation of accumulated fields. |
| F23 | Phase 2 `backend/operator_api.py`. Dashboard is planned. | Authenticated, account-scoped conversation and lead queries, ordered history and pagination. |
| F24 | `backend/operator_api.py`, `backend/conversation_dispatch.py` | Local tests cover takeover, revoked eligibility, reserved attempts and safe defaults. |
| F25 | Phase 1 database-backed switch and local CLI, migrations 002 and 003 | Automated control and dispatch checks. The event 5 test completed and automatically restored automation off and dry-run on. Scheduler integration is planned. |
| F30 | Phase 4 media publisher | API contract validation, failed container and approved live feed post, Reel and Story checks. |
| F31 | Phase 4 PostgreSQL scheduler | Timezone and DST cases, cancel and reschedule, concurrent workers and ambiguous publish recovery. |
| F40 | Phase 5 activity and analytics | Fixture counts, date range filters, replay invariance and log privacy tests. |
| F41 | Phases 1–5 authorization, privacy and provider policy | Invalid signature rejection, access isolation, retention and deletion, expired window and limit tests. |

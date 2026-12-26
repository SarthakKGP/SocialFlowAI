# Requirements traceability

| Requirement | Implementation or planned location | Verification |
| --- | --- | --- |
| F00 | `backend/main.py`, `backend/config.py`, `scripts/check_meta.py` | `tests/test_health.py`, `tests/test_config.py`, local Uvicorn smoke check. |
| F01 | `backend/meta.py`, `scripts/check_meta.py` | `tests/test_meta.py` mocks success, failures, response validation, and scope inspection. A separate live run verified account identity and media-edge access. |
| F10 | `backend/webhooks.py`, `backend/events.py`, `backend/repository.py`, migration 001 | `tests/test_webhooks.py`, `tests/test_postgres.py` cover signature and challenge checks, unknown accounts, commit before acknowledgment, replays and out-of-order messages. Live callback pending. |
| F11 | `backend/automation.py` and `scripts/phase1.py` | `tests/test_automation.py`, `tests/test_postgres.py` cover keyword boundaries, nonmatches, self/nested comments, rule state and dry-run. Live test comment pending. |
| F12 | `backend/meta.py`, `backend/automation.py`, `backend/webhooks.py`, migrations 001 and 003 | Tests cover request construction, webhook receipt time, freshness and scope gates, explicit event binding, duplicate handling, rate limits, partial success, and unknown outcomes. Live sends await explicit approval. |
| F20 | Phase 3 conversation worker and Gemini adapter | Multi-turn history, grounding, validation, timeout, and quota fallback tests. |
| F21 | Phase 3 knowledge store and editor | Active revision selection and cross-account authorization tests. |
| F22 | Phase 3 consent, extraction and scoring | Consent and revocation tests, schema failures, repeated input, score bounds and deterministic reasons. |
| F23 | Phase 3 inbox and lead dashboard | Restart persistence, list pagination, filtering, history order, status updates and role isolation tests. |
| F24 | Phase 2 dispatch controls, Phase 3 operator UI | Simultaneous pause and dispatch, manual window enforcement, claim and resume tests. |
| F25 | Phase 1 database-backed switch and local CLI, migrations 002 and 003 | `tests/test_postgres.py` covers default-off controls, dry-run, completion, expiry, revocation, provider failures, and concurrent dispatch prevention. Scheduler integration is planned. |
| F30 | Phase 4 media publisher | API contract validation, failed container and approved live feed post, Reel and Story checks. |
| F31 | Phase 4 PostgreSQL scheduler | Timezone and DST cases, cancel and reschedule, concurrent workers and ambiguous publish recovery. |
| F40 | Phase 5 activity and analytics | Fixture counts, date range filters, replay invariance and log privacy tests. |
| F41 | Phases 1–5 authorization, privacy and provider policy | Invalid signature rejection, access isolation, retention and deletion, expired window and limit tests. |

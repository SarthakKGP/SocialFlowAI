# Requirements traceability

| Requirement | Implementation or planned location | Verification |
| --- | --- | --- |
| F00 | `backend/main.py`, `backend/config.py`, `scripts/check_meta.py` | `tests/test_health.py`, `tests/test_config.py`, local Uvicorn smoke check. |
| F01 | `backend/meta.py`, `scripts/check_meta.py` | `tests/test_meta.py` mocks success, failures, response validation, and scope inspection. A separate live run verified account identity and media-edge access. |
| F10 | `backend/webhooks.py`, `backend/events.py`, `backend/repository.py`, migration 001 | Automated signature, account filtering, persistence, replay and ordering checks. Meta verified the callback, and signed real comment event 5 was persisted. |
| F11 | `backend/automation.py` and `scripts/phase1.py` | Automated keyword, rule state and dry-run checks. Event 5 selected `Python course`, and the worker suppressed a self-comment. |
| F12 | `backend/meta.py`, `backend/automation.py`, `backend/webhooks.py`, migrations 001 and 003 | Automated freshness, scope, deduplication, rate limit and ambiguous-outcome checks. Event 5 recorded one successful public reply and one private DM without retries. The owner confirmed DM receipt. |
| F20 | `backend/conversations.py`, `backend/conversation_ai.py`, migration 004 | Verified in the controlled scope. Signed DMs persisted, Gemini validated structured output, and event 9 used prior beginner context with general educational guidance. Automated tests cover invalid output, timeouts and quota fallback. Some live drafts escalated unnecessarily. |
| F21 | Server-side verified course facts in `COURSE_KNOWLEDGE_JSON` and curated educational guidance | Partial. Tests verify factual grounding and fallback. The fictional course profile is for synthetic exercises. The operator create, edit, publish and retire workflow and versioned revisions remain planned. |
| F22 | `backend/conversations.py`, migration 004 | Partial. Event 12 recorded exact-phrase consent. Event 13 stored one evidence-backed lead. The learning goal was missed, unsupported phone data stayed empty, and no duplicate lead was created. Automated tests cover revocation and field evidence. Scoring and deletion administration remain pending. |
| F23 | `backend/operator_api.py`, migration 004 | Partial. Live operator lead list and detail returned HTTP 200 with authorization and detail returned HTTP 401 without it. Automated tests cover account scoping, ordered history and pagination. Consent evidence remains database-only. Dashboard and lead status editing remain planned. |
| F24 | `backend/operator_api.py`, `backend/conversation_dispatch.py` | Partial. Event 9 was sent once with Meta HTTP 200, appeared as sent in history, and automatically disarmed. Automated tests cover pause, takeover, eligibility and reservations. Unrestricted autonomous sends and delivery to non-tester accounts were not exercised. |
| F25 | Database-backed controls, local CLI, migrations 002–004 | Partial across the full product scope. Controlled events 5 and 9 restored automation off and dry-run on with audit records. Automated checks cover expiry and ambiguous outcomes. Scheduled publishing integration remains planned. |
| F30 | Phase 4 media publisher | API contract validation, failed container and approved live feed post, Reel and Story checks. |
| F31 | Phase 4 PostgreSQL scheduler | Timezone and DST cases, cancel and reschedule, concurrent workers and ambiguous publish recovery. |
| F40 | Phase 5 activity and analytics | Fixture counts, date range filters, replay invariance and log privacy tests. |
| F41 | Phases 1–5 authorization, privacy and provider policy | Invalid signature rejection, access isolation, retention and deletion, expired window and limit tests. |

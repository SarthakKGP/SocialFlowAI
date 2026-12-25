# Requirements traceability

| Requirement | Implementation or planned location | Verification |
| --- | --- | --- |
| F00 | `backend/main.py`, `backend/config.py`, `scripts/check_meta.py` | `tests/test_health.py`, `tests/test_config.py`, local Uvicorn smoke check. |
| F01 | `backend/meta.py`, `scripts/check_meta.py` | `tests/test_meta.py` mocks success, failures, response validation, and scope inspection. A separate live run verified account identity and media-edge access. |
| F10 | Phase 1 webhook ingress and PostgreSQL event inbox | Challenge, valid and invalid signatures, unknown accounts, durable deduplication and restart tests. |
| F11 | Phase 2 comment rules | Post and Reel fixtures, keyword boundaries, disabled rules, and duplicate or self-authored comment tests. |
| F12 | Phase 2 outbound policy and comment replies | Provider contract tests, time-bound checks, duplicate replay, and approved live test account checks. |
| F20 | Phase 3 conversation worker and Gemini adapter | Multi-turn history, grounding, validation, timeout, and quota fallback tests. |
| F21 | Phase 3 knowledge store and editor | Active revision selection and cross-account authorization tests. |
| F22 | Phase 3 consent, extraction and scoring | Consent and revocation tests, schema failures, repeated input, score bounds and deterministic reasons. |
| F23 | Phase 3 inbox and lead dashboard | Restart persistence, list pagination, filtering, history order, status updates and role isolation tests. |
| F24 | Phase 2 dispatch controls, Phase 3 operator UI | Simultaneous pause and dispatch, manual window enforcement, claim and resume tests. |
| F25 | Phase 2 global switch, reused by Phase 4 scheduler | Queue suppression after restart, audit evidence and concurrent dispatch boundary tests. |
| F30 | Phase 4 media publisher | API contract validation, failed container and approved live feed post, Reel and Story checks. |
| F31 | Phase 4 PostgreSQL scheduler | Timezone and DST cases, cancel and reschedule, concurrent workers and ambiguous publish recovery. |
| F40 | Phase 5 activity and analytics | Fixture counts, date range filters, replay invariance and log privacy tests. |
| F41 | Phases 1–5 authorization, privacy and provider policy | Invalid signature rejection, access isolation, retention and deletion, expired window and limit tests. |

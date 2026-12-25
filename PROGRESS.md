# Development progress

| Phase | Status | Scope |
| --- | --- | --- |
| 0 | Foundation delivered | Local FastAPI health, credential handling, read-only Graph diagnostic, tests and documentation. |
| 1 | Local implementation delivered, live verification pending | Signed webhook ingress, PostgreSQL persistence, keyword and dispatch controls, disabled sample rule, and a manual Meta and tunnel runbook. |
| 2 | Planned | Additional operator and handover controls, after approval. |
| 3 | Planned | Conversation history, Gemini, knowledge, consent, leads and inbox. |
| 4 | Planned | Post, Reel and Story publishing and durable scheduling. |
| 5 | Planned | Activity, analytics, resilience and assignment demonstration. |

## Phase 0 results

- Local Uvicorn health check returned HTTP 200. All 21 automated tests passed.
- Live Graph API v27.0 accepted the Unified Login token. Assigned account ID and independently supplied username both matched.
- The media edge succeeded with an empty list. Record-level metadata is pending an existing media item on the authorized account.
- Profile and media read capability was demonstrated. The exact grants for `instagram_basic`, `instagram_manage_messages`, `instagram_manage_comments`, and `instagram_content_publish` remain unverified. The run had no same-app token for `/debug_token`.
- Development mode remains in use. App Review and business verification are pending per the project owner's setup.
- The Phase 0 foundation remains available.

## Phase 1 live gates

- All 71 tests passed, including 20 PostgreSQL integration cases. Local HTTP smoke checks passed for the health route and the webhook-only origin using a synthetic signed request.
- Both migrations were applied to the local PostgreSQL 18.7 application database. The application database has no events or outbound attempts, and safe defaults are active.
- Local webhook verification token generated directly into the ignored environment file.
- Manual App Secret setup, cloudflared installation, Meta callback configuration, and explicit approval for the account subscription and any reply remain before live verification.
- The authorized business account was empty at the Phase 0 check. Testing comment delivery requires existing test media or separate approval for a fixture.
- Meta comment/message tokens and app-level delivery remain unverified. The development app stays unpublished.

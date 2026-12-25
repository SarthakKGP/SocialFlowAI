# Development progress

| Phase | Status | Scope |
| --- | --- | --- |
| 0 | Foundation delivered | Local FastAPI health, credential handling, read-only Graph diagnostic, tests and documentation. |
| 1 | Awaiting explicit approval | Verified webhook ingress through Cloudflare Tunnel, PostgreSQL event storage and replay deduplication for the test account. |
| 2 | Planned | Comment rules, eligible public and private replies, dispatch policy and operator controls. |
| 3 | Planned | Conversation history, Gemini, knowledge, consent, leads and inbox. |
| 4 | Planned | Post, Reel and Story publishing and durable scheduling. |
| 5 | Planned | Activity, analytics, resilience and assignment demonstration. |

## Phase 0 results

- Local Uvicorn health check returned HTTP 200. All 21 automated tests passed.
- Live Graph API v27.0 accepted the Unified Login token. Assigned account ID and independently supplied username both matched.
- The media edge succeeded with an empty list. Record-level metadata is pending an existing media item on the authorized account.
- Profile and media read capability was demonstrated. The exact grants for `instagram_basic`, `instagram_manage_messages`, `instagram_manage_comments`, and `instagram_content_publish` remain unverified. The run had no same-app token for `/debug_token`.
- Development mode remains in use. App Review and business verification are pending per the project owner's setup.
- The next phase begins after owner approval.

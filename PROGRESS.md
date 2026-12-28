# Development progress

| Phase | Status | Scope |
| --- | --- | --- |
| 0 | Foundation delivered | Local FastAPI health, credential handling, read-only Graph diagnostic, tests and documentation. |
| 1 | Complete for the authorized test account | Event 5 verified signed comment delivery, scoped processing, and one successful public reply and private DM. |
| 2 | Core complete for the authorized test account | Signed DM ingestion, stored history, Gemini drafts, one controlled live DM, consent, lead persistence and protected operator APIs. Broader acceptance items remain open. |
| 3 | Local implementation ready for review | Responsive dashboard, smart inbox, lead browsing and export, automation studio, system settings and local reply review. |
| 4 | Controlled live verification complete | Manual DM, autonomous messaging, JPEG, Reel and scheduled Story verified on the authorized test account. |
| 5 | Planned | Activity, analytics, resilience and assignment demonstration. |
| 6 | Local implementation ready for review | Campaign Builder, lead intelligence and explicit-attribution Campaign Analytics. |

## Phase 6 AI Growth Studio

- Knowledge Hub adds configurable business profiles, local file extraction and indexing, a retrieval playground, and evidence-linked chatbot drafts. The feature is ready for local review. Live grounded inference remains separately gated.

- Campaigns support mock generation, editable revisions, independent review and attribution activation. Reviewed plans can create disabled rules or prefill a local publishing draft. Gemini generation remains a separate approved CLI action.
- Lead scores use consented evidence and configurable weights. Operators can filter and sort priorities, inspect explanations and update lead status with an audit record.
- Analytics counts explicitly attributed trigger participants and their linked conversion events. Unattributed activity is shown separately. Existing application records were preserved by migration 009.

## Phase 2 completion

- Live tests verified signed Instagram DM ingestion, persistent multi-turn history, real Gemini inference, structured output validation, and a context-aware educational draft. Event `9` was delivered once with Meta HTTP 200 and no retry. The owner confirmed receipt, and dispatch automatically disarmed.
- Event `12` recorded consent from the exact standalone phrase. Event `13` created one lead for the existing conversation with the supplied fictional name, email, course interest and supported beginner experience. The learning goal was missed, the unsupported phone field stayed empty, and no duplicate lead was created. Authorized operator lead list and detail returned HTTP 200. An unauthenticated detail request returned HTTP 401.
- Request accounting was verified in the live one-shot tests. Local quota enforcement and provider-quota handling were verified with mocks. Live provider quota exhaustion was not exercised.
- The remaining limitations include unnecessary human escalation in some drafts, exact-phrase consent, and consent evidence available in PostgreSQL without exposure on the lead endpoint. Unrestricted autonomous dispatch and non-tester accounts remain unverified.
- Final verification passed all 121 tests with the dedicated PostgreSQL test database and mock providers. Read-only application snapshots matched before and after the run. Gemini is off, global automation is disabled, dry-run is enabled, and no live approval is active.
- The [Phase 2 runbook](PHASE2_RUNBOOK.md) and [acceptance traceability](TRACEABILITY.md) describe the controlled scope and remaining limitations.

## Phase 3 local dashboard

- The overview and settings read PostgreSQL and configuration through authenticated local APIs. The inbox shows ordered history, outgoing delivery status, AI drafts, pause and takeover. Leads can be searched, filtered, opened and exported. The automation studio saves rules as disabled and can pause automation globally.
- Manual reply composition and approval are local review records. Live delivery still requires the Phase 2 CLI and separate owner approvals. Lead status editing, knowledge revision management, scoring, live connection polling, and unrestricted dispatch remain outside this implementation.
- Migration 005 added a local reply review table. All existing conversations, leads, webhook events, outbound attempts and audit rows were preserved. Gemini is off, automation is disabled, dry-run is enabled, and live dispatch is disarmed.
- [Launch instructions](README.md#start-locally-on-windows) cover local sign-in and startup.

## Phase 4 local implementation

- DM-only autonomous window `5` passed live verification. Events `20` and `21` both produced validated Gemini replies and Meta HTTP 200 dispatches without individual approvals. The second turn included the first exchange in context. Both replies were confirmed received, and the window disarmed on budget exhaustion.

- The first controlled manual DM from Smart Inbox succeeded for event `15` through review `1`. Meta returned HTTP 200, the operator history shows `sent`, and the owner confirmed receipt. Human takeover was released and audited before the proposed autonomous test. The demo remains disarmed and requires separate approval.

- Smart Inbox can prepare and review an exact manual DM for the designated tester. The guarded sender stores one attempt and records its outcome in history. The demo worker separately gates fresh comment and DM events by authorized scope, budgets and expiry.
- Content Publisher validates uploads, previews stored media, requests publishing approval, displays scheduled content and history, and supports cancellation. The worker persists container processing and ambiguous outcomes. The isolated temporary media origin exposes approved bytes only.
- The dashboard now shows a seven-day inbound series with computed zeroes, separates public and private replies, selects the most recent inbox conversation, and uses bounded polling.
- Migration 006 preserved existing records. Gemini remained off, global automation disabled, dry-run enabled and live dispatch disarmed. The [Phase 4 runbook](PHASE4_RUNBOOK.md) defines separate live approval requirements. Phase 5 has not started.
- Local verification passed 137 backend tests, 9 frontend tests, TypeScript, lint, production build, and desktop and mobile Chrome checks. Mocked video metadata covered the validation rules. Real video uploads require local `ffprobe` and account-level publishing eligibility.

## Phase 0 results

- Local Uvicorn health check returned HTTP 200. All 21 automated tests passed.
- Live Graph API v27.0 accepted the Unified Login token. Assigned account ID and independently supplied username both matched.
- The media edge succeeded with an empty list. Record-level metadata is pending an existing media item on the authorized account.
- Profile and media read capability was demonstrated. The exact grants for `instagram_basic`, `instagram_manage_messages`, `instagram_manage_comments`, and `instagram_content_publish` remain unverified. The run had no same-app token for `/debug_token`.
- Development mode remains in use. App Review and business verification are pending per the project owner's setup.
- The Phase 0 foundation remains available.

## Phase 1 handoff for December 25, 2026

- All 71 tests passed, including 20 PostgreSQL integration cases. Local HTTP smoke checks passed for the health route and the webhook-only origin using a synthetic signed request.
- The Cloudflare Quick Tunnel was established, the public webhook endpoint was reachable, and Meta verified the callback in the dashboard.
- The dashboard sent the v27.0 `comments` sample, “This is an example.” Receipt by the webhook server and signature validation remain inconclusive. At the 22:26 IST inspection, PostgreSQL `webhook_events` was empty, and there were no worker executions or outbound attempts.
- Investigate whether the dashboard sample used a synthetic account ID that the webhook filtered out. Account-level subscription, actual commenting and messaging token grants, and delivery of a real comment remain unverified. Real-comment testing needs existing test media or separate approval for a fixture.
- Dry-run remains enabled, global automation remains disabled, and the sample rule remains disabled. The development app stays unpublished.

### Restart the four services

From `C:\Coding\SocialFlowAI`, run the commands in order. Start PostgreSQL if it is stopped, then keep the webhook server, worker, and tunnel running in separate PowerShell terminals.

```powershell
.\.venv\postgres-local\compact\bin\pg_ctl.exe start -D .\.venv\postgres-local\data -l .\.venv\postgres-local\postgres.log -o "-h 127.0.0.1 -p 55432" -w
.\.venv\Scripts\python.exe -m uvicorn backend.webhooks:app --host 127.0.0.1 --port 8001 --no-access-log
.\.venv\Scripts\python.exe -m scripts.phase1 worker
cloudflared tunnel --url http://127.0.0.1:8001
```

Copy the new HTTPS hostname printed by `cloudflared`. In the Meta App Dashboard, go to **Use cases → Manage messaging & content on Instagram → Customize → API setup with Unified login → Configure webhooks**. Set the callback to `https://<new-tunnel-host>/api/webhooks/instagram`, enter the existing `META_WEBHOOK_VERIFY_TOKEN` value directly from the local `.env`, and click **Verify and save**. A restarted Quick Tunnel can have a different hostname. Keep access logging disabled so the verification token stays out of request logs.

Run `.\.venv\Scripts\python.exe -m scripts.phase1 status` to confirm `dry_run=true` and `automation_enabled=false` before testing. The [Phase 1 runbook](PHASE1_RUNBOOK.md) covers the remaining approval steps.

### December 26 diagnostic follow-up

- All 76 tests passed, including 21 PostgreSQL integration cases.
- The owner confirmed a fresh Meta dashboard `comments` sample reached the webhook. Its signature was valid. The parser found one comment and one account mismatch, reported `account_id_mismatch`, skipped persistence, and returned HTTP 200.
- Live read-only Meta Graph API v27.0 checks matched the configured Instagram account ID and independently supplied test username. Before the approved write, the account subscription list was empty. The owner confirmed the dashboard fields and approved one account subscription request. Meta accepted it, and a subsequent read returned one subscription with both `comments` and `messages`.
- The assigned-account read demonstrated basic access. Exact token grants remain unverified because a same-app debugger credential is unavailable.
- The webhook-only server responded on port 8001, the tunnel and worker were running, and PostgreSQL status showed dry-run on, automation off, and zero events or outbound attempts. The running webhook server was launched without `--no-access-log`. Use the documented restart command before another callback verification so the verify token stays out of access logs.
- The owner confirmed signed real comment delivery. PostgreSQL held one authorized comment, local event `1`, received at 11:37:13 IST and processed at 11:37:14 IST. The stored text matched the `PYTHON` keyword. The worker recorded `global_disabled` with no rule selected. The queue had zero pending comments and zero outbound attempts.
- The approved fresh comment matched `PYTHON` on the same media and was persisted as local event `2` at 11:42:48 IST. The application worker recorded `global_disabled`. One isolated worker cycle in `socialflow_test` selected `Python course`, confirmed both templates, and recorded `dry_run` with zero outbound attempts and zero HTTP calls. The temporary schema was removed.
- The application snapshot was unchanged by the isolated run. The UTC freshness cutoff and bounded approval are now implemented. The [first controlled live test](PHASE1_RUNBOOK.md#first-controlled-live-reply-test) requires separate operator approval to arm and to send each reply. Dry-run remains on, automation and the sample rule remain off, and outbound attempts remain at zero.
- All 95 tests passed, including PostgreSQL integration tests. Migration 003 was applied locally and preserved the two existing webhook events, their audits, and the safe controls. No controlled live approval was created.

## Phase 1 completion

- Event 5 passed the account, customer, media, marker and freshness checks. The worker selected `Python course`. Both separately approved outbound actions were recorded as `sent` without retries. The owner confirmed private DM receipt.
- The approval completed and automatically disarmed. Global automation is disabled, dry-run is enabled, and no approval is active.
- The verified scope is the authorized development-mode test account. Exact token grants and delivery for non-role accounts remain unverified. Successful HTTP status codes are absent from the outbound audit, and the worker audit retains `awaiting_approval` after dispatch. Use the outbound records for delivery outcomes.

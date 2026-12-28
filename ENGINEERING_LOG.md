# Engineering log

## Phase 6 AI Growth Studio

- Migration 010 introduces scoped Knowledge Hub profiles, documents, chunks and reply provenance. File processing and retrieval stay local. Gemini selects bounded source references, and the server renders evidence without embedding internal source labels in the customer reply.

- Migration 009 added campaign revisions, shared Gemini request accounting, exclusive explicit attribution and lead status audit records. Before-and-after checks matched the existing publishing, inbox, conversation, lead, outbound and audit rows.
- The local campaign builder generates a synthetic plan, separates review from attribution activation, and supports disabled rule creation and publisher prefill. The owner-approved Gemini command shares the conversation budget and preserves zero retries. It was not run in live mode during development.
- Lead priorities use consent-scoped current evidence and configurable weights. Campaign charts count distinct attributed participants and preserve unattributed activity separately. Desktop and mobile Chrome smoke checks verified the new navigation, protected APIs, campaign empty states and scored lead rendering.
- The complete backend suite passed 149 tests against the dedicated PostgreSQL test database. All 12 frontend tests, TypeScript checks, lint and the production build passed. Provider clients were mocked during testing, and the local application remained disarmed.

## Phase 0

### API contract

Meta's Unified Login uses `graph.facebook.com` and a Business Integration System User Access Token. The verified setup uses `GET /me/assigned_instagram_accounts` with fields `id,username` for the authorized account profile and `GET /{instagram-account-id}/media` for a sample. The account and media requests use Bearer authorization. The version is configurable and defaults to `v27.0`, used by Meta's current Unified Login guide and accepted in the live run. [Unified Login setup](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/get-started), [authentication](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/authentication), [IG User Media](https://developers.facebook.com/docs/instagram-api/reference/ig-user/media/).

The dashboard permission list describes requested permissions. For grants, `GET /debug_token` requires a separate same-app authorization credential and takes the inspected token as `input_token`. The diagnostic is opt-in for that request, removes HTTP library logging, and only reports known Instagram scope names. Scope listing does not validate granular asset targets. [Debug Token reference](https://developers.facebook.com/docs/graph-api/reference/debug_token), [Unified Login permission reference](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/permissions).

### Environment and fixes

- Verified Python 3.15.2, Node.js 26.13.0, npm 11.20.0, and Git 2.54.0.windows.1. Created `.venv` and initialized local Git on `main`. The frontend toolchain was checked for availability.
- The sandbox could not launch the Windows PowerShell executable. Local commands used reviewed escalation. The first diagnostic invocation ran while packages were still installing and exited before networking because HTTPX was unavailable. The diagnostic ran after the install finished.
- The first health test run emitted a Starlette TestClient adapter deprecation warning. The test now uses HTTPX's ASGI transport directly.
- Existing local credentials were used through the ignored `.env`. The expected handle was provided via the diagnostic process environment.
- Meta's standalone webhook setup reference was unreachable during the documentation check. The Unified Login getting-started guide documents webhook setup at a high level. Verify the exact field and access requirements before Phase 1 live testing.

### Automated and local verification

- `.venv\Scripts\python.exe -m pytest -q` passed 21 tests with mock Meta transport and no live API calls.
- `.venv\Scripts\python.exe -m pip check` reported no broken requirements.
- A loopback request to the running Uvicorn process returned HTTP 200 and `{"status":"ok"}`.
- Direct dependencies installed in `.venv` were FastAPI 0.168.5, Uvicorn 0.58.0, HTTPX 0.29.0, python-dotenv 1.2.4 and pytest 9.2.0.

### Live evidence

| Check | Real result |
| --- | --- |
| Assigned-account read | Succeeded, token accepted. |
| Configured account ID and expected username | Both matched. |
| Media edge | Succeeded, empty collection. No media fields observed. |
| Exact scope inspection | Skipped because no same-app debugger credential was configured. All four requested Instagram scope grants remain unverified. |

The live diagnostic issued two read-only Graph requests.

## Phase 1

- Confirmed the v27.0 account subscription, comment reply and private reply contracts against Meta's official documentation. The webhook setup guide became accessible with its trailing slash. Its field matrix and payload examples were unavailable during review. The official Graph v27.0 field reference and comment moderation examples supplied the supported payload fields. The comment-node timestamp format was checked against Meta's IG Comment reference. The current token's write and webhook grants still require live verification. [Webhook setup](https://developers.facebook.com/documentation/instagram-platform/webhooks/setup/), [Graph webhook reference](https://developers.facebook.com/docs/graph-api/webhooks/reference/instagram/?locale=pt_BR), [Comment moderation](https://developers.facebook.com/documentation/instagram-platform/comment-moderation), [Private Replies](https://developers.facebook.com/documentation/instagram-platform/private-replies).
- Installed `psycopg[binary]` 3.3.11. There was no preconfigured database or installed native PostgreSQL service, Docker, or WSL distribution. The standard EDB archive download timed out. The compact PostgreSQL distribution from Maven Central passed its published checksum and reported PostgreSQL 18.7. The cluster is password-protected and bound to loopback in the ignored workspace.
- Created the verification token in the ignored `.env` without outputting its value. The sample rule and global automation remain off, and dry-run remains on.
- Applied `001_phase1.sql` and `002_control_audit.sql` to the local application database. Ran the complete suite against a separate local database with per-test schemas. All 71 tests passed, including 20 PostgreSQL integration cases, and `pip check` reported no broken requirements. The test suite mocked every outbound Graph request.
- Loopback Uvicorn smoke checks returned HTTP 200 for the main health route. The webhook-only origin returned the test challenge, verified a signed fixture, and returned 404 for health and docs. The smoke harness initially timed out waiting for Uvicorn to listen. A startup retry covering connection timeouts passed.
- At the implementation checkpoint, `cloudflared` was unavailable on PATH. Live configuration was deferred to the manual test.

### Manual webhook verification on December 25, 2026

| Check | Result |
| --- | --- |
| Cloudflare and callback | The tunnel was established and the public webhook endpoint was reachable. The project owner confirmed that Meta verified the callback. |
| Dashboard sample | The project owner selected **Send to server** for the v27.0 `comments` field. The sample text was “This is an example.” Receipt by the webhook server and signature validation remain inconclusive. |
| Local server and tunnel evidence | The webhook origin was listening on loopback port 8001 with access logging disabled. Cloudflare counters showed four requests, two HTTP 200 responses, and two tunnel request errors in aggregate. The counters could not identify the sample or its response. |
| PostgreSQL and worker | A read-only check at 22:26 IST found zero rows in `webhook_events`, `automation_executions`, and `outbound_message_attempts`. The worker process was present. PostgreSQL logged no `ERROR`, `FATAL`, or `PANIC` entries since worker startup. |
| Remaining verification | The handler can acknowledge a valid signed envelope with zero accepted events if the envelope's account ID is outside the configured business account. A synthetic account ID is one possible explanation that still needs investigation. Account-level subscription and actual comment delivery remain unverified. |
| Controls | Dry-run was enabled and global automation was disabled. The inspection performed no external writes. |

The [restart instructions](PROGRESS.md#restart-the-four-services) cover PostgreSQL, the webhook-only server, the worker, and Cloudflare, including updating and reverifying the callback when the tunnel hostname changes.

### Webhook diagnostics on December 26, 2026

- Added structured console events for receipt, signature verification, payload classification, account matching, ignored reasons, and persistence results. The receipt identifier is generated locally. Classification runs after signature validation and reports only fixed categories and aggregate counts. Duplicate counts come from the database insert result.
- Worker diagnostics report the local database event number and the audited outcome after commit. Database failures produce a sanitized outcome. Signature checks, authorized account filtering, and delivery behavior retain their existing rules.
- A read-only PostgreSQL check confirmed both migrations and the registered test business, with an empty queue, no execution or outbound rows, dry-run enabled, and global automation and the sample rule disabled. Webhook and Meta configuration validated locally.
- `scripts.phase1 worker --once` completed successfully and found no pending work. `python -m pytest -q` passed all 76 tests with `TEST_DATABASE_URL` pointed at the dedicated local test database, including 21 PostgreSQL integration cases. `python -m pip check` found no broken dependencies.
- The [diagnostic runbook](PHASE1_RUNBOOK.md#repeat-the-meta-dashboard-comment-sample) records how to repeat the dashboard test.

### Synthetic delivery and subscription readiness on December 26, 2026

| Check | Result |
| --- | --- |
| Meta dashboard sample | The owner confirmed `webhook_received` and `webhook_signature` with outcome `valid`. Classification counted one comment and one account mismatch, with `account_id_mismatch` as the ignore reason. Persistence was `not_attempted` and the response was HTTP 200. |
| Unified Login identity | Live `GET /v27.0/me/assigned_instagram_accounts` on `graph.facebook.com` matched both the configured account ID and the previously supplied expected username. |
| Account subscription | Live `GET /v27.0/{instagram-account-id}/subscribed_apps` on the same host returned an empty list without a next page. Neither `comments` nor `messages` was subscribed at the account level. [IG User Subscribed Apps reference](https://developers.facebook.com/docs/graph-api/reference/shadow-ig-user/subscribed_apps/) |
| Token permissions | The identity read demonstrated the access needed to list assigned accounts. Exact token grants, including `instagram_manage_comments` and `instagram_manage_messages`, remain unverified. Meta's `/debug_token` requires a same-app access token or app developer user token, which is unavailable locally. [Token inspection reference](https://developers.facebook.com/docs/graph-api/reference/debug_token) |
| Local controls | `scripts.phase1 status` reported dry-run enabled, automation disabled, and no events or outbound attempts. |

The readiness check made only GET requests. The documented account subscription request is `POST https://graph.facebook.com/v27.0/{instagram-account-id}/subscribed_apps` with the Unified Login Bearer token and form field `subscribed_fields=comments,messages`. [Unified Login account subscription setup](https://developers.facebook.com/documentation/instagram-platform/webhooks/setup/#unified-login)

### Approved account subscription on December 26, 2026

- The owner confirmed both dashboard fields and approved a single subscription write. The account ID and test username matched again in a read-only preflight. The existing `scripts.phase1 subscribe --approved` command ran once with retries disabled and returned the sanitized result `{"event":"account_subscription_accepted"}`.
- The subsequent read-only Graph API v27.0 account subscription check returned one row with both `comments` and `messages`, and no next page.
- The webhook-only server listened on loopback port 8001. The callback route returned the expected HTTP 400 for a local GET without challenge parameters, while health and docs returned HTTP 404 on that port. Cloudflare and the worker were running. PostgreSQL status showed dry-run enabled, global automation disabled, and no stored events or outbound attempts.
- The running webhook command lacked `--no-access-log`. Restart the webhook with the flag in the [restart instructions](PROGRESS.md#restart-the-four-services) before another callback verification. The readiness probe did not include credentials or challenge parameters.
- Meta returned no permission or access-level error for this subscription. Exact token grants are still unverified because the same-app debugger credential is unavailable. [Meta webhook access requirements](https://developers.facebook.com/documentation/instagram-platform/webhooks/setup/#requirements)

### Real comment verification on December 26, 2026

- The owner reported a valid signature, one comment classified for the authorized account, one candidate, one committed insert, and zero duplicates.
- A read-only PostgreSQL inspection found exactly one stored comment for the configured account, local event `1`. It was received at 11:37:13 IST and processed at 11:37:14 IST. The webhook request ID is logged at ingress and is absent from the database event row. The single row matches the reported delivery by account, event type, timing, and insert count.
- The production keyword matcher confirmed both `PYTHON` and the configured keyword list matched the stored text. The audit recorded `global_disabled` with no selected rule, which is the result of the global check before keyword rule evaluation. No comment was pending, and the outbound-attempt table had zero rows.
- Rule `Python course` is disabled, has keyword `PYTHON`, and has no media restriction. Its public reply is “Thanks for your interest! Check your DM.” Its private reply is “Hey! Thanks for your interest in our Python course. Reply to this message to learn more.”
- The database still reports dry-run enabled and automation disabled. This inspection left the application database, settings, and external API state untouched.

### Controlled dry-run plan

1. Wait for approval for one designated tester to post one new top-level comment on one existing post or Reel owned by the authorized test business. Agree on the text `PYTHON <unique-test-marker>` and record the UTC start time immediately before the comment. Run `.\.venv\Scripts\python.exe -m scripts.phase1 status` to verify that the application is in dry-run with automation off and that outbound attempts are empty.
2. Watch the webhook for a valid signature, an account match, and one insert. In PostgreSQL, select by the new local event ID and configured business account. Confirm the exact marker, the selected media, an eligible top-level comment, and a receipt time after the test start. Stop if the target is ambiguous. The live worker can record `global_disabled` on this event while the application remains off.
3. Run a single worker cycle in an isolated schema in the local `socialflow_test` database. Initialize it for the same configured account and stage a single synthetic fixture derived from the confirmed test event. Retain the agreed keyword text and media restriction, and use synthetic source identifiers. Enable only `Python course` and automation within the isolated schema, with dry-run on. Run `process_one` once against that schema. Leave the application database controls and inbox untouched.
4. Confirm the isolated audit selected `Python course` and recorded `dry_run` for exactly one comment, with zero outbound attempts. Confirm the application status still shows automation off, dry-run on, and zero outbound attempts. Remove the temporary test schema after recording the sanitized result. This procedure needs no Meta dispatch or webhook replay.

The worker marks processed events and selects only pending rows. It cannot send replies on its own. Live replies require a separate explicit send against one local event and action, with a matching test customer and a committed duplicate guard. Before enabling any approved automation in the application, inspect pending rows and process any pre-test backlog with automation off. Refuse to dispatch against an event received before the approved test cutoff or on different media. Keep existing processed and deduplication records intact. The current send path does not enforce a general fresh-event cutoff. Add a fail-closed cutoff before unattended live automation, and keep the existing private-reply check against the comment's actual creation time.

### Approved isolated dry-run on December 26, 2026

- A read-only application query found exactly one comment with the agreed marker, local event `2`, received at 11:42:48.689 IST. Its account matched the configured business and its media ID matched the earlier verified comment. The stored record followed the webhook's signature and account checks, which run before persistence. Its ingress request ID is absent from the database row. The application worker recorded `global_disabled` at 11:42:49.167 IST with no rule selected.
- An isolated schema in the loopback `socialflow_test` database held one synthetic fixture based on that event, using synthetic actor, comment, and media identifiers. Only `Python course` was enabled. One worker cycle matched `PYTHON`, selected the rule, and recorded `dry_run`. The selected rule's public and private templates exactly matched the application rule documented above.
- The isolated audit contained one execution, with zero outbound attempts and zero HTTP calls. The temporary schema was removed. Before and after snapshots of the application settings, rule, event records, executions, control audit, and outbound attempts matched. The application retained both events and their `global_disabled` audits, with automation off, dry-run on, and zero attempts.

### Controlled live-dispatch safeguards

- Migration `003_controlled_live_test.sql` adds a single active approval with an audited UTC cutoff, configurable age limit and expiry, exact account, customer, media and comment text, the approved rule revision, and a single bound event. The existing event and attempt uniqueness constraints stay in place. The worker evaluates potential matches and never sends replies.
- The webhook stores the timestamp captured at handler entry. Each explicit action reads the comment's creation timestamp from Meta and checks both timestamps against the cutoff. It also enforces the configured age limit and rejects missing, invalid or future timestamps. The private-reply window remains in force.
- A PostgreSQL session lock serializes actions across processes. The dispatcher rechecks approval and safety controls and commits the reservation before the POST. An ambiguous response is stored as `unknown`; a crashed sender leaves `in_flight`. The worker disarms expired tests on its poll, and dispatch rejects expiry even if the worker is stopped. Completion, eligible dispatch failure, and revocation restore safe controls. A request already past the dispatch boundary may finish, and its attempt remains auditable.
- The first live reply test still needs explicit approval. No live dispatch was armed and no external writes were made during implementation.
- `python -m pytest -q` with the dedicated local PostgreSQL test database passed all 95 tests. All Meta requests in the tests used mock transports. `python -m pip check` reported no broken requirements. Applying migration 003 to the application database preserved its settings, rules, event and audit records. The database still held two events and zero outbound attempts or live test approvals.

### Phase 1 live completion on December 26, 2026

- Authorized comment event `5` passed signature validation, persistence, the exact keyword match, and the controlled scope and freshness checks. The separately approved public and private sends each produced one outbound attempt with outcome `sent`. Neither was retried. Meta returned provider identifiers for both actions, and the owner confirmed receipt of the private DM.
- The approval bound to event `5`, completed, and recorded `live_test_disarmed`. The final database state has automation disabled, dry-run enabled, no active approval, and exactly two outbound attempts, both successful.
- Successful responses do not retain their exact HTTP status. The worker audit remains `awaiting_approval` because it records rule evaluation, while the separate outbound rows record dispatch results. No provider identifiers or customer details are included in this log.
- The test confirms account-level subscriptions, real comment delivery, and the two reply actions for the authorized development-mode account. Exact token grants remain unverified because same-app debugger authorization was unavailable. Production or non-role delivery and access were outside this test. [Meta webhook access requirements](https://developers.facebook.com/documentation/instagram-platform/webhooks/setup/#requirements)
- The final `python -m pytest -q` run against the dedicated PostgreSQL test database passed all 95 tests.

## Phase 2 conversation workflow

- Migration 004 added conversation controls and timestamps, consent references, lead records, AI turns, and one-event DM approvals. The local migration preserved existing inbox, rule, settings, and audit records. Global automation stayed disabled, dry-run stayed enabled, and no DM approval or AI turn was created in the application database during migration verification.
- The draft worker uses reserved request budgets, bounded history, schema validation, and deterministic rendering. General educational guidance and verified business facts have separate sources. Explicit consent and source-text evidence gate lead updates. The local operator API is bearer-protected and account-scoped.
- The optional controlled DM sender checks the customer's 24-hour window, latest signed inbound message, takeover and global controls, designated customer, and shared rate limit. It reserves before sending and retains the actual successful HTTP status on the conversation turn. Earlier Phase 1 audit rows remain unchanged.
- During initial implementation, the official Google SDK configuration was validated locally. The PostgreSQL-backed suite passed 110 tests and the signed-DM ingress regression passed separately. Dependency consistency checks passed. Production retention administration and dashboard work remain outside Phase 2.

### Phase 2 live completion on December 26, 2026

- Signed Instagram DMs reached PostgreSQL and the conversation history. The approved one-shot Gemini runs for events `7`, `8`, `9` and `13` returned schema-valid output. The local budget recorded four requests. Automated tests covered the local budget limit and the provider-quota fallback. Live quota exhaustion was not exercised.
- Event `9` used earlier beginner context and gave general Python and data science guidance. The separately approved DM was sent once without retries. PostgreSQL retained Meta HTTP 200 and the provider message reference. The owner confirmed receipt, the operator history displayed the reply as `sent`, and the control audit recorded disarming.
- Event `12` recorded explicit consent against the existing conversation. Earlier nonmatching consent messages remained in history with `superseded` worker outcomes. Event `13` created one lead with supported name, email, course interest and beginner experience. The learning goal remained empty despite evidence in the message. The phone remained empty, and no duplicate was created.
- The authorized operator lead list and detail returned HTTP 200. The unauthenticated detail returned HTTP 401. The consent event is associated in PostgreSQL through the conversation and is absent from the lead API response. The exact standalone opt-in phrase is required. Some replies escalated unnecessarily to human assistance. Unrestricted autonomous dispatch and non-tester access remain unverified.
- Closeout ran `python -m pytest -q` with `TEST_DATABASE_URL` targeting the dedicated PostgreSQL test database and `CONVERSATION_AI_PROVIDER=mock`. All 121 tests passed. Read-only snapshots confirmed the application conversations, leads, consent, outbound attempts and audit rows were preserved. Gemini was off, automation was disabled, dry-run was enabled, and no live approval was active. Closeout made no external requests.

## Phase 3 local operator dashboard

- Audited the Phase 2 APIs, rules, approval machinery and database schema. The dashboard uses its own loopback FastAPI process and same-origin cookie session. It does not mount the webhook, send commands, provider adapters or publishing routes. The existing backend and tunnel processes did not need to restart.
- Migration 005 added durable local reply reviews. Account-scoped draft creation copies AI text from the current stored turn or accepts manual text. Approval binds to the exact stored local review and is refused after a newer inbound message. Local review approval does not write a Phase 2 dispatch approval. Rule changes reuse the existing repository audit flow and save rules disabled.
- The production React bundle uses TanStack Query for session-scoped API data, React Router for dashboard pages, Tailwind and Lucide for the interface, and a lazy Recharts module for recorded inbound activity. The CSV escapes formula-leading values. Lead fields absent in PostgreSQL are shown as missing.
- `python -m pytest -q` with the dedicated test database and mock providers passed all 124 backend tests. `npm run typecheck`, `npm run lint`, `npm test` (8 tests), and `npm run build` passed. Local Chrome covered sign-in, data and chart loading, all six routes, mobile navigation, sign-out and HTTP 401 after sign-out.
- Applied migration 005 on the local application database. Before-and-after snapshots matched across the original tables. Gemini stayed off, automation stayed disabled, dry-run stayed enabled, and no live approval or outbound attempt was created. Staged files and production bundles passed the sensitive-value scan. No Meta or Gemini requests occurred. Phase 4 implementation has not started.

## Phase 4 controlled delivery and publishing

- Release audit confirmed the JPEG, Reel and Story records are published with HTTP 200, a retained provider reference and one publish request each. The first request for each job was reserved at or after its scheduled time. The audit used a read-only database connection.

- On December 28, the owner confirmed the authorized test account is an Instagram Business account. The account-type menu offered switches to Creator and Personal. This satisfies the documented Story account-type requirement for the controlled test. Meta's read-only account-type field did not establish this independently. Story job `3` missed its approval deadline and remained unapproved with zero publishing requests. [Meta Story account-type requirement](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-facebook-login#limitations)

### DM-only autonomous verification on December 28, 2026

- Window `5` processed signed inbound DM events `20` and `21` for the designated customer in conversation `1`. Both Gemini turns returned validated output and both autonomous delivery records show `sent`, with Meta HTTP 200 and a retained provider message reference. The owner confirmed receipt of both messages.
- The second turn's context reconstructed from PostgreSQL includes the first inbound message and its sent reply. No individual delivery approval or manual attempt exists for either event. The autonomous event and conversation turn records provide the dispatch audit.
- The window automatically disarmed at 10:21:43 IST after using both approved outbound attempts and both inference slots. Verification found no active approval, with automation disabled, dry-run enabled, and the default Gemini provider off. No provider calls were made during verification.

### Smart Inbox manual delivery on December 27, 2026

- Manual review `1` for inbound event `15` in conversation `1` was approved locally. One outbound attempt returned Meta HTTP 200 and was recorded as `sent` at 21:39:16 IST. PostgreSQL retained the provider message reference. The owner confirmed receipt. The protected history shows the inbound event as `received` and the manual reply as `sent` with HTTP 200.
- Conversation audit record `1` records human takeover for the send. Record `2` records its release for the proposed autonomous demonstration. The manual gate is disabled, global automation is off, dry-run is on, Gemini is off, and the demo remains disarmed.
- Readiness checks found the current Quick Tunnel connector ready and the public callback returning the expected HTTP 400 without a challenge. PostgreSQL had no pending ingestion, and the enabled keyword rule had both templates. Local Gemini reservations were zero in both rolling budget windows. No live demonstration ran during these checks.

- Verified the Unified Login host, permissions, container creation and status contracts against the official Meta guide and v27.0 media reference. The URL-based flow uses a separate origin for short-lived access to the approved bytes. The actual account's grants, media hosting with Meta, and Story eligibility await authorized live verification. [Meta publishing guide](https://developers.facebook.com/documentation/instagram-platform/content-publishing) · [Meta media reference](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media)
- Migration 006 added manual DM attempts, autonomous windows and event claims, publishing jobs and publishing request reservations. Before-and-after fingerprints matched for all pre-existing application records. No live approval, attempt or publishing job was created on the application database during implementation.
- Exact-message manual authorization, shared reply rate checks, human takeover, freshness, tester scope, publishing approval and worker interruption use PostgreSQL controls. Unexpected/ambiguous outcomes retain their durable reservation. The separate media origin rejects unrelated routes and revoked capabilities.
- All 137 backend tests passed against the dedicated PostgreSQL test database with mocked providers. Frontend TypeScript, lint, 9 tests and the production build passed. Local Chrome verified the desktop and mobile layout, the seven-day chart, automatic inbox selection, publisher empty states, and authorization. No existing service was stopped. The [Phase 4 runbook](PHASE4_RUNBOOK.md) records live approval requirements and unverified account capabilities.
- Video stream checks used mocked `ffprobe` metadata because the local executable was unavailable. Before a live video test, install a trusted build of FFmpeg and validate the exact upload. No provider request, autonomous activation or external publication occurred during Phase 4 development.

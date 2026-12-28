# Phase 4 local verification and live approval gates

Keep global automation disabled, dry-run enabled and Gemini off for local development. The Phase 4 scopes operate against a specific revision of those safe controls. **Pause all automation** revokes that revision. A request already reserved or in progress may finish. Never retry an ambiguous external write without reconciliation.

## Start locally

Start PostgreSQL as documented in [Phase 1](PHASE1_RUNBOOK.md). From the repository root, apply migration 006 and start the loopback dashboard in its own terminal. Replace any older dashboard process to load the updated frontend. The existing webhook callback and tunnel can stay in place.

```powershell
.\.venv\Scripts\python.exe -m scripts.phase1 init
.\scripts\Start-Dashboard.ps1
```

Open `http://127.0.0.1:8010` and enter the password from the ignored `.env.dashboard`. For video uploads, install a trusted FFmpeg build with `ffprobe` on `PATH`. The dashboard accepts JPEG images and a validated subset of fast-start MP4/MOV media up to 32 MB. Frame, format, codec, audio, dimensions and duration checks happen locally. Meta still determines final encoding and account eligibility.

## One manual DM

Obtain explicit owner approval for the exact text, authorized account, designated test recipient and latest signed inbound event. Check the 24-hour window and prior delivery state. Restart only the dashboard in the terminal below for the approved test. In Smart Inbox, take over the conversation, leave pause off, save the manual reply and approve the local review. Within five minutes, open **Review live send**, compare the text and use **Send once**. Verify HTTP status and outcome through the stored attempt and history. Stop the dashboard and clear the process environment setting after testing.

```powershell
$env:PHASE4_MANUAL_LIVE = 'on'
.\scripts\Start-Dashboard.ps1 -SkipBuild
# After stopping the test dashboard
Remove-Item Env:PHASE4_MANUAL_LIVE
```

## Restricted chatbot demonstration

Obtain separate approval naming the account, tester IDs, authorized owned media IDs, activation window and maximum outbound and Gemini inference totals. Confirm the rule and templates if testing comments. Keep billing disabled and verify the free request quota. Pause any independent AI worker. Omit `--media` to scope the demo to DMs. Send messages after the recorded cutoff, one at a time. To verify lead extraction, use the standalone consent flow and a subsequent synthetic details message. Human takeover blocks the automated reply path. The dashboard pause control or `cancel-demo` stops further scoped work.

```powershell
.\.venv\Scripts\python.exe -m scripts.phase4 arm-demo --customer '<tester-scoped-id>' --media '<owned-media-id>' --minutes 10 --outbound-budget 2 --inference-budget 2 --approved
$env:CONVERSATION_AI_PROVIDER = 'gemini'
.\.venv\Scripts\python.exe -m scripts.phase4 demo-worker --allow-meta --allow-gemini
# In another terminal when stopping
.\.venv\Scripts\python.exe -m scripts.phase4 cancel-demo
# In the worker terminal, after stopping it
$env:CONVERSATION_AI_PROVIDER = 'off'
```

## Image post, Reel, Story, and scheduled job

Unified Login uses `graph.facebook.com` and the assigned Business Integration System User token. Verify `instagram_basic` and `instagram_content_publish`, the professional account and assigned asset, Standard or Advanced Access as appropriate, and any applicable Page authorization. The v27.0 media reference lists `STORIES`. The actual test account's Story eligibility and publishing grants require independent confirmation before approval. [Unified Login](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/) · [Publishing guidance](https://developers.facebook.com/documentation/instagram-platform/content-publishing) · [v27.0 media reference](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media)

Obtain permission to expose the exact test asset temporarily. In the ignored `.env`, set `PUBLISH_MEDIA_SECRET` to a random value of at least 32 characters and set `PUBLISH_MEDIA_ORIGIN` to the HTTPS origin of a **new media-only tunnel**. Keep both processes below running in separate terminals. The route serves one approved database asset via an expiring capability. Keep access logs off and never use the dashboard port or the existing webhook tunnel for this purpose.

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.media_origin:app --host 127.0.0.1 --port 8011 --no-access-log --no-proxy-headers
cloudflared tunnel --url http://127.0.0.1:8011
```

1. Choose **Image post** with a JPEG, **Reel** with a compatible video, or **Story** with a JPEG or short compatible video. Save the draft and review the media and caption. Story captions are unavailable. Choose **Request publish now** for an immediate test or **Request schedule** for a future local time. The job stores that instant in UTC.
2. Obtain approval covering the exact job ID, account, media, caption and scheduled time. Use the fingerprint from the dashboard. Add `--story-eligible` only after the Story access check. Immediate requests must be approved within five minutes of scheduling.

```powershell
.\.venv\Scripts\python.exe -m scripts.phase4 approve-publish --job <JOB_ID> --digest '<EXACT_FINGERPRINT>' --approved
.\.venv\Scripts\python.exe -m scripts.phase4 publisher-worker --allow-meta
```

3. Keep the machine, media origin, tunnel and worker online through completion. The worker creates a container, polls `status_code` and publishes only after `FINISHED`. The default status interval is one minute. The request ledger limits each job to seven requests and the account to five requests per minute and twenty publish attempts in 24 hours. The eight-minute approval deadline prevents late catch-up. Cancellation is available between calls. Confirm a real success from the `published` record with HTTP status and a provider ID. Inspect and reconcile ambiguous records without resubmitting them. Stop the worker and temporary tunnel after the authorized test.

## API contract

To move an unapproved scheduled job that has never made a provider request, use **Reschedule** in Scheduled Content. Review the existing media and choose a new future local time. **Save new time** retains the job and creates a new fingerprint. Obtain fresh explicit approval for that time. The previous fingerprint cannot authorize the new schedule.

| Endpoint | Contract |
| --- | --- |
| `GET /api/dashboard/manual-status` | Process-level browser send availability. |
| `POST /api/dashboard/conversations/{id}/reviews/{review_id}/send` | Exact approved reply `digest` and `confirmed: true`. Requires a protected session, allowed recipient, human takeover and a fresh eligible reviewed reply. |
| `GET /api/publisher/jobs` | Account-scoped schedule and history. |
| `POST /api/publisher/jobs` | Validate and store `kind`, `caption` and base64 `media`. |
| `GET /api/publisher/jobs/{id}/media` | Protected stored media preview. |
| `POST /api/publisher/jobs/{id}/schedule` | ISO 8601 `scheduled_at` with an offset, or `null` to request immediate publishing. |
| `POST /api/publisher/jobs/{id}/reschedule` | A different future ISO 8601 `scheduled_at` for an unapproved, unattempted scheduled job. Returns a new fingerprint and records the schedule change. |
| `GET /api/publisher/jobs/{id}/approval` | Exact approval digest for a scheduled unapproved job. |
| `POST /api/publisher/jobs/{id}/cancel` | Cancel an outstanding job between provider operations. |
| `GET or HEAD /media/{job}/{expiry}/{signature}` | Separate media-only server, unavailable outside an approved processing job. |

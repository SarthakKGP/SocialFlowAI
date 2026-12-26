# Phase 1 local setup and live verification

## Official Meta contracts

Use Graph API v27.0 at `graph.facebook.com` with the Unified Login Business Integration System User token. API authentication uses Bearer headers.

| Operation | Contract and access |
| --- | --- |
| Challenge | Meta sends `hub.mode=subscribe`, `hub.verify_token`, and `hub.challenge` to the callback. The app compares the token and returns the challenge verbatim. [Meta Webhooks](https://developers.facebook.com/docs/graph-api/webhooks/getting-started/) |
| Event | Meta sends an Instagram envelope signed with the Meta app secret. Validate the raw bytes with HMAC-SHA256 against `X-Hub-Signature-256` before parsing. [Instagram webhook setup](https://developers.facebook.com/documentation/instagram-platform/webhooks/setup/) |
| Comments | Subscribe to `comments`. Match the professional account in `entry.id`. In `entry.changes`, read the comment identity, author, text and media. The Facebook Login for Business example uses `comment_id` and the Graph reference lists `id`. The parser accepts either and rejects conflicting IDs. Unified Login uses `instagram_basic` and `instagram_manage_comments`. [Comment moderation](https://developers.facebook.com/documentation/instagram-platform/comment-moderation), [v27.0 Instagram event reference](https://developers.facebook.com/docs/graph-api/webhooks/reference/instagram/?locale=pt_BR) |
| Messages | Subscribe to `messages`. Record inbound sender, recipient, timestamp and `message.mid` from Instagram messaging deliveries. Support documented field notifications and the messaging envelope. Skip echoes, self messages and deleted-message indicators. Unified Login messaging requires `instagram_basic` and `instagram_manage_messages`. [v27.0 event reference](https://developers.facebook.com/docs/graph-api/webhooks/reference/instagram/?locale=pt_BR), [Unified Login permissions](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/permissions) |
| Account subscription | After app-level setup, `POST /v27.0/{instagram-account-id}/subscribed_apps` with `subscribed_fields=comments,messages`. Select the same fields in the app. A successful call returns `success: true`. [Unified Login webhook setup](https://developers.facebook.com/documentation/instagram-platform/webhooks/setup/#unified-login) |
| Public reply | `POST /v27.0/{comment-id}/replies` with JSON `message`. Requires `instagram_basic` and `instagram_manage_comments` for Unified Login. [Comment moderation](https://developers.facebook.com/documentation/instagram-platform/comment-moderation) |
| Private reply | `POST /v27.0/{instagram-account-id}/messages` with `recipient.comment_id` and `message.text`. Unified Login also requires `instagram_manage_messages`. The app allows one private reply per comment on an eligible post or Reel, within seven days of creation. Phase 1 reads `id,timestamp` from the comment for a fresh eligibility check. A later message requires the recipient to respond first and must fall within 24 hours of that response. Phase 1 only records incoming messages. [Private Replies](https://developers.facebook.com/documentation/instagram-platform/private-replies), [IG Comment read](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-comment/v21.0/) |

Meta's webhook setup guide currently lists Live mode for app-user notifications and Advanced Access for `comments` and `live_comments`. The Unified Login setup guide permits Standard Access testing with app-role holders. A callback challenge or dashboard sample can pass while delivery of real role-account events remains unavailable. Keep the app unpublished unless the owner explicitly authorizes a change. Confirm the field access available in this app's dashboard. Exact grants, delivery to this unpublished app, and write behavior with this token are pending live verification. Meta lists production business verification and reviewed Advanced Access for customers outside app roles. [Webhook setup](https://developers.facebook.com/documentation/instagram-platform/webhooks/setup/), [Unified Login setup](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/get-started)

## PostgreSQL and secrets

Install Python requirements, then use an available free PostgreSQL instance. This Windows workspace uses loopback PostgreSQL on port 55432 with the app database `socialflow` and a separate `socialflow_test` database. For a fresh machine, use the [PostgreSQL Windows installer](https://www.postgresql.org/download/windows/), choose a local port, and create an empty database owned by the application role. If you already have a Supabase free project, use its direct or session-mode PostgreSQL connection with TLS and a dedicated database/schema and owner role. Keep database credentials server-side. The migration enables row-level security to keep database API roles without policies from reading application data.

Place `DATABASE_URL` in the existing ignored `.env`. Copy the Meta **App settings → Basic → App Secret** locally into `META_APP_SECRET`. Keep the existing Unified Login token and professional account ID. Set `INSTAGRAM_EXPECTED_USERNAME` to the test business handle, which provides an additional self-comment check.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m scripts.phase1 init-token
.\.venv\Scripts\python.exe -m scripts.phase1 init
.\.venv\Scripts\python.exe -m scripts.phase1 status
```

`init-token` saves a randomly generated token locally and preserves an existing value. Copy the value into Meta from your editor. Keep it out of terminal output, chat and shared screenshots. `init` applies [001_phase1.sql](migrations/001_phase1.sql), [002_control_audit.sql](migrations/002_control_audit.sql), and [003_controlled_live_test.sql](migrations/003_controlled_live_test.sql) once and seeds the disabled **Python course** rule on a new database. The controls start with automation off, dry-run on and a limit of two attempts per minute. Process environment variables take precedence over `.env`.

For PostgreSQL tests, set `TEST_DATABASE_URL` in the test process to a dedicated test database. The test role needs permission to create and drop its own temporary schemas. Then run `.\.venv\Scripts\python.exe -m pytest -q`. With no test DSN, pytest reports database tests as skipped.

## Start the local services and tunnel

Run these commands in separate PowerShell terminals from the project root.

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
.\.venv\Scripts\python.exe -m uvicorn backend.webhooks:app --host 127.0.0.1 --port 8001 --no-access-log
.\.venv\Scripts\python.exe -m scripts.phase1 worker
```

The compact database binary and cluster in this workspace live under `.venv\postgres-local`. If the stopped cluster needs to be restarted, run:

```powershell
.\.venv\postgres-local\compact\bin\pg_ctl.exe start -D .\.venv\postgres-local\data -l .\.venv\postgres-local\postgres.log -o "-h 127.0.0.1 -p 55432" -w
```

Install Cloudflare's Windows CLI if `Get-Command cloudflared` cannot find it. Then start the free Quick Tunnel after approval to configure the callback. Point it at port **8001**, the app that serves only the callback.

```powershell
winget install --id Cloudflare.cloudflared --exact
cloudflared tunnel --url http://127.0.0.1:8001
```

Use the HTTPS URL printed by Cloudflare. Temporary tunnel URLs can change every restart. Update and reverify the Meta callback if it changes. Keep cloudflared and Uvicorn at their normal log levels and keep access logs off for callback request URLs. [Cloudflare Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)

## Repeat the Meta dashboard comment sample

1. Restart PostgreSQL if needed, then start the webhook-only Uvicorn app, worker, and Quick Tunnel using the [four-service restart commands](PROGRESS.md#restart-the-four-services). Keep their terminals open.
2. Set the Meta callback to `https://<new-tunnel-host>/api/webhooks/instagram` under **Use cases → Manage messaging & content on Instagram → Customize → API setup with Unified login → Configure webhooks**. Use the existing local verification token and click **Verify and save**.
3. Run `.\.venv\Scripts\python.exe -m scripts.phase1 status` and confirm `dry_run=true` and `automation_enabled=false`. Leave the sample rule disabled.
4. In the dashboard, open **Test** for the `comments` field, select **v27.0**, and click **Send to server** once. Match the console lines by their internally generated `request_id` and UTC timestamps. Inspect the worker terminal and run `status` again for committed database outcomes.

| Diagnostic | How to read it |
| --- | --- |
| `webhook_received` | The POST reached the webhook handler. |
| `webhook_signature` | `valid` means the raw-body signature matched. `invalid` identifies a missing or invalid header or a digest mismatch. `not_checked` gives the pre-validation failure reason. |
| `webhook_rejected` | A signature-valid request had invalid JSON or an invalid envelope. |
| `webhook_classified` | Counts event types and matching or mismatching account entries. The `ignored` counts explain why records were skipped. `account_id_mismatch` with zero candidates confirms that the sample was filtered before persistence. Counts with no observations are omitted. |
| `webhook_persistence` | `committed` shows inserted rows and how many candidates were duplicates. `duplicates_only` means all candidates already existed. `not_attempted` means there were no candidates. `failed` means storage did not confirm a commit. |
| `webhook_worker` | Reports a local database event number, event type, and outcome after commit. For a stored, otherwise eligible comment with automation off, expect `global_disabled`. Filtered samples produce no worker outcome. A failed worker transaction reports a sanitized database error category. |

Diagnostics are JSON lines in the webhook and worker consoles. If no receipt line appears, check the tunnel and Meta delivery status first. The dashboard sample does not establish account-level subscription or real comment delivery. Verify those separately before testing writes.

## Controlled live reply test

The initial real test is complete. Local event `5` recorded one public reply and one private DM, both `sent` without retries. The owner confirmed DM receipt. The approval completed and disarmed. Any new test requires a new scoped approval and a fresh comment.

Use the outbound audit to confirm the send result. A successful response's exact HTTP status is currently absent, and the worker audit retains `awaiting_approval` after dispatch. Live results apply to the authorized development-mode account. Exact token grants and non-role delivery remain unverified.

1. Leave automation off and dry-run on while restarting. Stop the existing webhook Uvicorn process and worker with Ctrl+C in their own terminals. Start PostgreSQL if needed using the [restart commands](PROGRESS.md#restart-the-four-services), then apply the migration and check status from the repository root:

   ```powershell
   .\.venv\Scripts\python.exe -m scripts.phase1 init
   .\.venv\Scripts\python.exe -m scripts.phase1 status
   ```

   Restart the following commands in separate terminals. If the tunnel already points to port 8001, it can stay running while the local origin restarts.

   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn backend.webhooks:app --host 127.0.0.1 --port 8001 --no-access-log
   .\.venv\Scripts\python.exe -m scripts.phase1 worker
   cloudflared tunnel --url http://127.0.0.1:8001
   ```

   If the tunnel hostname changes, reverify the callback in Meta with the new HTTPS address and the existing local verify token. Restart the optional port 8000 application separately if it is running.

2. After explicit approval to arm one test, confirm the authorized business, designated customer, one existing post or Reel, and the exact new top-level comment. Privately set `INSTAGRAM_TEST_CUSTOMER_ID` in `.env` to the designated customer's scoped sender ID from a prior authorized event. Replace the placeholder below with the selected media ID. Agree on the exact unique comment, including `PYTHON`, before arming. Check the two sample templates before enabling the rule.

   ```powershell
   .\.venv\Scripts\python.exe -m scripts.phase1 enable-rule 'Python course' on
   .\.venv\Scripts\python.exe -m scripts.phase1 arm-live-test --media-id '<APPROVED_MEDIA_ID>' --marker 'PYTHON <UNIQUE_TEST_MARKER>' --ttl-minutes 15 --max-age-minutes 15 --approved
   .\.venv\Scripts\python.exe -m scripts.phase1 status
   ```

   Arming records a UTC cutoff and enables dispatch for that scope and duration. Only the designated customer should post the agreed comment, after arming. Wait for `awaiting_approval` in status. Identify the new local event number and confirm its account, customer, media, exact text, and receipt time privately. Previously processed comments are ineligible. The worker does not send replies.

3. Request explicit approval for each action on that exact event. Substitute the new event number in the command below. Send the private action first so the public template refers to a DM that was actually sent. Check status after each approved command and stop on a failure.

   ```powershell
   .\.venv\Scripts\python.exe -m scripts.phase1 send --event <LOCAL_EVENT_ID> --action private --approved
   .\.venv\Scripts\python.exe -m scripts.phase1 status
   .\.venv\Scripts\python.exe -m scripts.phase1 send --event <LOCAL_EVENT_ID> --action public --approved
   .\.venv\Scripts\python.exe -m scripts.phase1 status
   ```

   Each action checks Meta creation time again. An ambiguous write is recorded as `unknown`. A process interruption can leave `in_flight`. Stop and reconcile either outcome in Instagram before any further test. The dispatcher blocks further attempts for the same action and blocks arming while an in-flight reservation remains unresolved.

4. Successful completion of both actions, an eligible dispatch failure, revocation, or expiry restores automation off and dry-run on. Revoke after a private-only or public-only test, or to stop early. Disable the sample rule when finished.

   ```powershell
   .\.venv\Scripts\python.exe -m scripts.phase1 revoke-live-test
   .\.venv\Scripts\python.exe -m scripts.phase1 enable-rule 'Python course' off
   .\.venv\Scripts\python.exe -m scripts.phase1 status
   ```

To configure another rule, run `scripts.phase1 rule --name <name> --keyword <phrase>` with optional additional `--keyword` and `--media-id` values, and at least one of `--public` or `--private`. A create or edit leaves the rule disabled until explicitly enabled. The earliest enabled matching rule wins. Review its approved templates and target event before running a manual send.

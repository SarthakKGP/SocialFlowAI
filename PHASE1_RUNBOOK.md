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

`init-token` saves a randomly generated token locally and preserves an existing value. Copy the value into Meta from your editor. Keep it out of terminal output, chat and shared screenshots. `init` applies [001_phase1.sql](migrations/001_phase1.sql) and [002_control_audit.sql](migrations/002_control_audit.sql) once and seeds the disabled **Python course** rule. The controls start with automation off, dry-run on and a limit of two attempts per minute. Process environment variables take precedence over `.env`.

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

## Live verification procedure

1. Use the authorized public professional test account and the designated, consenting test customer account. Give both accounts the necessary Meta role and accept relevant invitations where the dashboard requires them. Use a pre-existing test post or Reel on the professional account. If it has no media, pause for an approved test fixture.
2. In the Meta app open **Use cases → Manage messaging & content on Instagram → Customize → API setup with Unified login → Configure webhooks**. Set the callback to `https://<quick-tunnel-host>/api/webhooks/instagram`. Paste the local verification token into the dashboard and click **Verify and save**. Record whether the dashboard accepts the callback.
3. Select `comments` and `messages` on the Instagram webhook object. Confirm the dashboard fields match. Account subscription changes Meta state. With explicit approval, run `.\.venv\Scripts\python.exe -m scripts.phase1 subscribe --approved` once. A positive response establishes account subscription only. If Meta rejects a permission, record its numeric codes and check the account's grants and access level before continuing.
4. With operator approval to enable the sample for the test, run the commands below and leave dry-run on. The designated customer comments `PYTHON` on the existing test media. Confirm `status` shows a processed local comment event with outcome `dry_run` and zero attempts. The dashboard's synthetic Test delivery can help troubleshoot, but only a comment from the designated account verifies real delivery.

   ```powershell
   .\.venv\Scripts\python.exe -m scripts.phase1 enable-rule 'Python course' on
   .\.venv\Scripts\python.exe -m scripts.phase1 controls --automation on --dry-run on
   .\.venv\Scripts\python.exe -m scripts.phase1 status
   ```

5. Identify the local event number from `status`. Privately read the event's `actor_id` in the local PostgreSQL client (query: `SELECT actor_id FROM webhook_events WHERE id = <LOCAL_EVENT_ID>;`). Confirm that this event came from the customer performing the test and set `INSTAGRAM_TEST_CUSTOMER_ID` to that scoped ID in `.env`.
6. After explicit approval for the named event and its public reply, set dry-run off, run the single public action, and verify the reply in Instagram and the `sent` audit state. After separate approval for the private reply, run the single private action. Confirm delivery in the designated customer's Inbox or Requests, and verify the attempt state. Stop if the outcome is `unknown` or `in_flight`. An operator must reconcile it in Instagram before deciding how to proceed.

   ```powershell
   .\.venv\Scripts\python.exe -m scripts.phase1 controls --dry-run off
   .\.venv\Scripts\python.exe -m scripts.phase1 send --event <LOCAL_EVENT_ID> --action public --approved
   .\.venv\Scripts\python.exe -m scripts.phase1 send --event <LOCAL_EVENT_ID> --action private --approved
   .\.venv\Scripts\python.exe -m scripts.phase1 status
   ```

7. Replay the same comment identity with `.\.venv\Scripts\python.exe -m scripts.phase1 replay-check --event <LOCAL_EVENT_ID>`. It sends a freshly signed copy of the stored event fields only to the loopback callback. Verify `duplicate_ignored=true` and unchanged attempt rows in `status`. Actual Meta retries are subject to the same uniqueness key.
8. Restore safe defaults with `.\.venv\Scripts\python.exe -m scripts.phase1 controls --automation off --dry-run on` and `.\.venv\Scripts\python.exe -m scripts.phase1 enable-rule 'Python course' off`. Stop the tunnel when finished.

To configure another rule, run `scripts.phase1 rule --name <name> --keyword <phrase>` with optional additional `--keyword` and `--media-id` values, and at least one of `--public` or `--private`. A create or edit leaves the rule disabled until explicitly enabled. The earliest enabled matching rule wins. Review its approved templates and target event before running a manual send.

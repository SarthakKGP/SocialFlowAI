# SocialFlow AI

SocialFlow AI is an internship project for Instagram comment automation, customer engagement, and publishing through Meta's official APIs. The backend provides a health route, a read-only Unified Login diagnostic, signed webhook intake and a PostgreSQL-backed keyword worker. The roadmap and acceptance criteria are in [SPEC.md](SPEC.md).

## Start locally on Windows

From the repository root in PowerShell, create the virtual environment if it does not exist and install the dependencies.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

The verified interpreter is Python 3.15.2. In a second terminal, run the health probe and tests.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
.\.venv\Scripts\python.exe -m pytest -q
```

The health endpoint returns HTTP 200 with `{"status":"ok"}`. It checks process liveness and runs without Meta credentials.

## Phase 1 webhook and worker setup

Phase 1 is complete for the authorized Instagram test account. A signed real comment reached the PostgreSQL inbox, and separately approved public and private replies both succeeded. The owner confirmed DM receipt. The completed test restored automation off and dry-run on. Development-mode access and exact token grants remain separate from the verified test capability.

Phase 2 adds a local conversation and lead API, bounded Gemini draft generation, consent-gated extraction, and operator takeover. The [Phase 2 runbook](PHASE2_RUNBOOK.md) covers local setup and approval gates for future external tests.

Follow the [Phase 1 runbook](PHASE1_RUNBOOK.md) to initialize PostgreSQL, start the webhook-only server, and configure a tunnel and Meta callback when approved. Automation starts off, dry-run starts on, and the sample rule starts disabled. The worker records outcomes in PostgreSQL. A live send requires explicit approval for the specific stored test event and action.

## Verify Meta connectivity

Use your existing `.env`. On a new checkout, copy [.env.example](.env.example) to `.env` and populate it locally. The diagnostic reads the project-root file and gives process environment variables precedence.

```powershell
$env:INSTAGRAM_EXPECTED_USERNAME = '<your-authorized-test-account-username>'
.\.venv\Scripts\python.exe -m scripts.check_meta
```

Use the Instagram professional account's numeric ID and its Unified Login token. Enter the expected handle independently from the account's Instagram profile. The diagnostic checks the first page of assigned accounts, compares the ID and handle, and samples up to one media record. An empty list confirms access to the edge and leaves record-level metadata untested. To verify record fields later, use an authorized test account that already has a post or Reel.

Scope inspection is optional. Meta's [Access Token Debugger](https://developers.facebook.com/tools/debug/accesstoken/) can show the grants when accessible to your developer account. For programmatic inspection, set `META_DEBUGGER_ACCESS_TOKEN` locally to a same-app app access token or developer user token. The endpoint requires the inspected token in its query string. The diagnostic suppresses HTTP wire logs and never outputs request URLs or raw provider responses. Scope membership is distinct from account-level authorization and endpoint access.

Exit code `0` means the account ID and username matched and the media edge was readable. Permission inspection can still be unavailable. Code `1` means a read or identity check failed or the expected username was missing. Code `2` indicates invalid or missing configuration.

- Meta code `190` or `102`: check expiration, revocation, and token type in Meta's debugger. Generate a replacement via the Unified Login configuration if needed.
- A missing account or a permission error: check the tester invitation, professional account, business portfolio, and asset and scope grants.
- A timeout or transport failure: check DNS, HTTPS, and TLS trust for `graph.facebook.com`. The diagnostic uses direct HTTPS with certificate verification.

See [PROGRESS.md](PROGRESS.md) for observed results and [ENGINEERING_LOG.md](ENGINEERING_LOG.md) for source references and verification evidence.

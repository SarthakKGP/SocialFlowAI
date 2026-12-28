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

Follow the [Phase 1 runbook](PHASE1_RUNBOOK.md) to initialize PostgreSQL, start the webhook-only server, and configure a tunnel and Meta callback when approved. Automation starts off, dry-run starts on, and the sample rule starts disabled. The worker records outcomes in PostgreSQL. A live send requires explicit approval for the specific stored test event and action.

## Phase 2 conversation and lead workflow

Phase 2 core functionality is complete for the authorized development-mode test account. Signed Instagram DMs produced persistent conversation history and schema-validated Gemini drafts. An approved reply for local event `9` returned Meta HTTP 200, and the owner confirmed receipt. Event `12` recorded explicit consent. Event `13` created one PostgreSQL lead, and the protected operator lead endpoints returned HTTP 200 with authorization and HTTP 401 without it.

The live lead test missed the learning goal. Consent requires an exact standalone phrase, and its evidence is stored in PostgreSQL without a corresponding field in the lead response. Some drafts still escalate unnecessarily. Unrestricted autonomous dispatch and delivery to non-tester accounts remain unverified. See the [Phase 2 runbook](PHASE2_RUNBOOK.md) and [acceptance traceability](TRACEABILITY.md) for scope and operating controls.

## Phase 3 operator dashboard

The local dashboard provides an overview, smart inbox, lead management, automation studio, settings and a Phase 4 publishing foundation. It uses the existing PostgreSQL records. Draft reviews are stored locally and live delivery remains subject to the separately approved Phase 2 procedure.

Install Node.js 22.12 or newer, start PostgreSQL, and run these commands from the repository root. The first command applies additive migrations. The second installs the locked frontend dependencies, builds the bundle and starts a separate dashboard process.

```powershell
.\.venv\Scripts\python.exe -m scripts.phase1 init
.\scripts\Start-Dashboard.ps1
```

Open `http://127.0.0.1:8010`. Copy `DASHBOARD_PASSWORD` directly from the ignored `.env.dashboard` file into the sign-in form. Use `-SkipBuild` when the frontend is already built. The dashboard needs its own terminal and the existing PostgreSQL service. Keep the ingestion worker, dedicated webhook server and Cloudflare tunnel running in their own terminals for new incoming events. The dashboard reads PostgreSQL directly through its own FastAPI process, so the existing main backend does not require a restart.

Use the exact loopback URL if the server rejects the origin. If port 8010 is occupied, stop only the previous dashboard instance. For missing review tables, run the migration command above. For stale assets, restart the dashboard without `-SkipBuild`. For a PowerShell policy that blocks local scripts, run `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Start-Dashboard.ps1` from the project directory. This applies to the launch process only.

See the [Phase 3 plan](PHASE3_PLAN.md) for the dashboard foundation.

## Phase 4 controlled dispatch and publishing

Smart Inbox supports operator-reviewed manual delivery for the designated test customer. A separate, opt-in worker supports bounded comment replies and message inference for explicitly approved testers. Content Publisher validates and stores uploads, prepares publishing approvals, and tracks scheduled jobs and delivery outcomes. The existing PowerShell launch commands apply the additive migration and build the dashboard. See the [Phase 4 runbook](PHASE4_RUNBOOK.md) for launch, account and media checks, and approval gates for every live test. Phase 4 provider operations are covered locally with mocks. Live Phase 4 delivery and publishing remain unverified.

## Phase 6 AI Growth Studio

The local **AI Growth Studio** adds editable campaigns, consent-scoped lead priorities and campaign funnel analytics. Follow the [Phase 6 runbook](PHASE6_RUNBOOK.md) for an offline mock demonstration and the separately approved one-shot Gemini procedure.

**Knowledge Hub** adds account-scoped business profiles, document indexing and a local retrieval playground. See the [Knowledge Hub runbook](KNOWLEDGE_RUNBOOK.md) for setup, indexing modes and the separately approved grounded inference procedure.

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

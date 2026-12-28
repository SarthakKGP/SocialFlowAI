# SocialFlow AI

SocialFlow AI is a local operator dashboard for Instagram engagement, publishing, and lead management. It connects an authorized Instagram professional account through Meta's official Unified Login API and keeps approvals, conversation history, and delivery records in PostgreSQL.

The separate [public demo build](DEPLOYMENT.md) runs in the browser with fictional records and simulated Instagram and Gemini activity.

## Features

- Signed Instagram webhook ingestion, durable deduplication, keyword rules, public comment replies, and private DMs.
- Smart Inbox with conversation history, draft review, manual delivery, pause, and human takeover.
- Gemini conversation drafts with multi-turn memory, structured output, consent-gated lead extraction, and shared request quotas.
- Separately approved autonomous windows with strict account, customer, media, freshness, and budget limits.
- JPEG image, Reel, and Story publishing with previews, approval fingerprints, persistent scheduling, rescheduling, and an attempt ledger.
- Campaign Builder with mock generation, editable plans, disabled rule drafts, and publisher prefills.
- Lead Intelligence with evidence-based priorities, filters, audited status changes, and CSV export.
- Campaign Analytics with explicit attribution, distinct-participant conversion counts, and CSV export.
- Knowledge Hub with scoped business profiles, PDF/TXT/Markdown/CSV indexing, offline MiniLM retrieval, labelled lexical fallback, and source provenance.

## Technology stack

| Layer | Technology |
| --- | --- |
| Dashboard | React, TypeScript, Vite, Tailwind CSS, TanStack Query, React Router, Lucide, Recharts |
| Application | Python, FastAPI, Uvicorn, Pydantic, psycopg |
| Storage | PostgreSQL with additive SQL migrations |
| Integrations | Meta Graph API v27.0, Google Gemini, optional Cloudflare Quick Tunnels |
| Local media and retrieval | FFmpeg/ffprobe, pypdf, optional FastEmbed/ONNX MiniLM |
| Tests | pytest, Vitest, Testing Library, Chrome smoke checks |

## Architecture

```mermaid
flowchart LR
    IG[Instagram] -->|Signed events| WH[Webhook-only origin]
    WH --> DB[(PostgreSQL)]
    UI[Loopback dashboard] --> API[Protected operator API]
    API --> DB
    IW[Ingestion worker] --> DB
    AI[Scoped conversation worker] --> DB
    AI <-->|Approved inference| GEM[Gemini]
    DOC[Local MiniLM and lexical retrieval] <--> DB
    AI --> DOC
    PW[Approved publisher worker] --> DB
    PW -->|Approved publish| META[Meta Graph API]
    DB --> MEDIA[Separate media-only origin]
    MEDIA -->|Temporary approved asset| META
```

The operator dashboard and the public webhook and media origins run separately. Workers reserve attempts before outbound writes. Ambiguous writes are recorded for reconciliation. See [architecture](ARCHITECTURE.md) and [traceability](TRACEABILITY.md).

## Screenshots

The Campaign Builder screenshot uses mocked dashboard data. See the [demo script](DEMO_SCRIPT.md) for a walkthrough.

![SocialFlow AI dashboard showing the Campaign Builder and workspace navigation](docs/screenshots/campaign-builder.png)

## Start locally on Windows

Prerequisites are **Python 3.15**, **Node.js 22.12+**, and a supported PostgreSQL server reachable locally. PostgreSQL 18 was used for verification. FFmpeg and ffprobe are optional for video uploads. Cloudflare and provider credentials are needed only for separately approved live tests. Add the PostgreSQL client tools to PATH before running the database commands.

Install PostgreSQL using a trusted distribution and start its service. In a local PostgreSQL administration shell, create a development role and two empty databases. Set a local password privately.

```powershell
createuser -h 127.0.0.1 -U postgres -P socialflow_dev
createdb -h 127.0.0.1 -U postgres -O socialflow_dev socialflow
createdb -h 127.0.0.1 -U postgres -O socialflow_dev socialflow_test
```

From a fresh checkout, run:

```powershell
py -3.15 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Edit the ignored `.env` before initializing the application. For a local demonstration, use a synthetic numeric account ID such as `100`. Keep remote provider credentials unset.

| Variable | Local value or placeholder |
| --- | --- |
| `DATABASE_URL` | `<local PostgreSQL connection string for socialflow>` |
| `INSTAGRAM_ACCOUNT_ID` | `100` for local demonstration, authorized asset ID for live verification |
| `CONVERSATION_AI_PROVIDER` | `off` by default, `mock` for local conversation verification |
| `META_APP_SECRET`, `META_WEBHOOK_VERIFY_TOKEN`, `INSTAGRAM_ACCESS_TOKEN` | Private credentials for authorized live ingress and Graph tests |
| `INSTAGRAM_TEST_CUSTOMER_ID`, `GEMINI_API_KEY` | Private values for explicitly approved scoped tests |
| `PUBLISH_MEDIA_ORIGIN`, `PUBLISH_MEDIA_SECRET` | Private configuration for the isolated temporary media origin |

Then apply migrations and start the dashboard:

```powershell
.\.venv\Scripts\python.exe -m scripts.phase1 init
.\scripts\Start-Dashboard.ps1
```

Open `http://127.0.0.1:8010`. Copy the generated `DASHBOARD_PASSWORD` from the ignored `.env.dashboard` into the login form. Use `-SkipBuild` on later starts when assets are already built. The launcher also recognizes a workspace-local FFmpeg installation under `.venv\ffmpeg-tools`.

To try the app offline, generate a mock campaign and upload the fictional [Knowledge Hub samples](examples/knowledge_hub). Original [publishing demo assets](examples/demo_media) are available for local draft validation. For optional semantic retrieval, follow the [Knowledge Hub setup](KNOWLEDGE_RUNBOOK.md). For webhook and worker terminals, see the [Phase 1 runbook](PHASE1_RUNBOOK.md). The [Phase 4](PHASE4_RUNBOOK.md) and [Phase 6](PHASE6_RUNBOOK.md) runbooks describe provider-specific approvals.

## Automated verification

Use a separate local PostgreSQL test database. Give the test role permission to create schemas there. The suite creates disposable schemas and mocks external providers.

```powershell
$env:TEST_DATABASE_URL = '<local PostgreSQL connection string for socialflow_test>'
$env:CONVERSATION_AI_PROVIDER = 'mock'
.\.venv\Scripts\python.exe -m pytest -q

Push-Location frontend
npm.cmd ci
npm.cmd run typecheck
npm.cmd run lint
npm.cmd test
npm.cmd run build
Pop-Location
```

The complete suite passed **159 backend tests and 13 frontend tests**. TypeScript, lint, and the production build also passed.

## Live verification

Controlled tests on the authorized development-mode account confirmed signed ingress, keyword public and private replies, multi-turn Gemini replies, consented lead persistence, Smart Inbox manual delivery, and scoped autonomous delivery. Meta returned HTTP 200 for the verified manual and autonomous DMs. A JPEG post, a Reel, and a scheduled Story reached the persisted `published` state with HTTP 200. The Story worker started before the scheduled time and made its first provider request after the job became due. [Verification notes](ENGINEERING_LOG.md)

## Known limitations

- Live evidence applies to one authorized test account. Non-tester production access and unrestricted autonomous dispatch remain unverified. The exact token grants were unavailable through the local debugger credential.
- Publishing depends on machine, worker, and tunnel availability. Media access is temporary and separately approved.
- Lead scoring is heuristic. Live extraction missed a supplied learning goal, and consent currently requires the exact standalone phrase.
- Campaign Gemini generation and Knowledge Hub grounded Gemini inference still await separate live verification. Scanned PDFs need OCR before upload. Lexical retrieval is available when the optional local encoder is unavailable.

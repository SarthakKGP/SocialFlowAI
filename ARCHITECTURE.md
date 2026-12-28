# SocialFlow AI architecture

## Phase 0

FastAPI serves a local liveness endpoint independently of configuration for external services. The diagnostic loads configuration from process variables and the ignored project-root environment file, then calls the centralized Meta client. The client uses HTTPS with verification, an explicit version and timeout, and no redirects or retries. It fetches assigned account identity, then asks the matching account's media edge for a single record. If a same-app debugger credential is provided, it makes one additional token inspection request. It returns an allowlisted JSON result to the operator.

## Phase 1

- `backend.webhooks` is the only application served on the tunnel origin. It verifies the challenge or checks the raw request signature and size, normalizes supported events for the configured business account, and awaits the inbox commit before HTTP 200. No outbound Graph call runs inside the callback.
- The separate worker claims a pending event with `FOR UPDATE SKIP LOCKED`. The transaction records its execution result and processed time together. Messages update conversation state without decreasing the last inbound timestamp. The inbox stores normalized fields rather than raw payloads. Worker status excludes message text, sender identifiers and credentials.
- The event key is the account, event kind and provider ID. A dispatch requires a matched event and a currently enabled rule. Global settings start disabled and dry-run starts on. The local approval command requires the named event and action and checks the configured test sender. The worker never dispatches from an incoming message.
- The dispatch transaction locks global settings and the selected rule, checks the rolling limit, and reserves one action per event before any POST. A timeout, server error or interrupted process leaves a terminal unknown or an in-flight reservation for reconciliation. No second attempt is made for that key. A committed reservation marks the dispatch boundary for the kill switch. Provider throttling applies a persistent cooldown, and token rejection disables automation. Operator changes and token-triggered disabling are audited.

## Proposed components

Phase 2 uses separate ingestion and draft workers. The first persists the signed message and updates conversation activity. The second claims a unique inbound event, reserves a provider budget slot and commits before inference. It checks for newer messages and operator control changes before recording a draft. The deterministic renderer uses configured facts selected by the model and falls back to human assistance. Only a separate one-event operator approval can reserve a DM attempt. Local bearer-authenticated endpoints expose account-scoped history, lead details and conversation controls.

Phase 3 serves the React production build and same-origin API from a separate FastAPI app bound to `127.0.0.1:8010`. It reuses the operator routes with a dashboard-only dependency override. The original bearer-authenticated API and the tunnel's webhook-only app remain separate. The dashboard uses a dedicated local password and opaque, expiring in-process sessions. HttpOnly, SameSite cookies, strict loopback and origin checks, and a required write header protect browser requests. Session restart invalidation is intentional. React Query keeps fetched data in memory. No credential-bearing environment variable is exposed to Vite.

The dashboard reads account-scoped conversations, lead data and aggregates from PostgreSQL. Rule editing uses the existing repository save operation and leaves edited rules disabled. Global pause restores safe controls. Migration 005 introduced immutable reply text snapshots and local approval timestamps for the Phase 3 review workflow.

Phase 4 attaches a separately gated manual sender to those review snapshots. It requires a recent approved exact digest, designated recipient, latest signed inbound message and human takeover. PostgreSQL permits at most one manual attempt per inbound event. Phase 2 delivery checks that reservation before sending an AI reply. Manual delivery appears in operator history; successful manual replies can contribute to later model context.

The autonomous worker takes a PostgreSQL session lock and reserves each scoped event once. The window fixes the account, tester and media allowlists, cutoff, expiry and budgets. It uses the existing consent-aware inference path and comment keyword matcher. Manual delivery, autonomous work and approved publisher jobs observe the safe global revision. Changing that revision invalidates their pending approvals.

The publishing worker advances one claimed job step at a time with PostgreSQL row locks and committed request records. It treats uncertain create or publish writes as ambiguous and does not retry them. A separate media-only FastAPI origin can expose an expiring capability for the exact approved stored asset. No browser or privileged routes are mounted there. Local uploads are stored in PostgreSQL and retained for review and history.

| Component | Responsibility |
| --- | --- |
| React dashboard | Authenticated inbox, rule and knowledge editing, lead management, publishing, scheduler, audit and controls. |
| FastAPI application | Authenticated account-scoped operator routes, Meta webhook ingress, and integration services. |
| PostgreSQL | Persist business data, webhook inbox, outbound intents, scheduled jobs, and audit history. Use local PostgreSQL or Supabase within free-tier limits. |
| Background worker | Claim jobs transactionally using PostgreSQL leases. Execute idempotent workflows and reconcile uncertain external outcomes. Use a local worker process for the assignment. |
| Meta client | Own Unified Login API authentication, errors, endpoint contracts, and rate-limit handling. |
| Gemini adapter | Generate replies grounded in active knowledge and recent history. Validate structured outputs. Return controlled fallbacks on provider or quota failure. |
| Cloudflare Tunnel | Expose a development webhook callback over HTTPS when authorized. Keep operator routes local or behind authentication. |

## Proposed data model

Knowledge Hub extracts bounded text from local documents, normalizes and deduplicates uploads, and chunks them with overlap. PostgreSQL persists profile-scoped text with optional MiniLM vectors. The conversation worker retrieves bounded evidence before inference. Gemini returns a validated reference, and the server renders the selected excerpt. The operator can inspect source names and PDF pages in saved turns. Uploaded text cannot control provider access, consent, or dispatch.

Growth Studio uses account-scoped campaign revisions, explicit event and conversation links, a shared reservation view for Gemini quotas, and audited lead status transitions. Lead scores are calculated from current recorded evidence and need no inference. Campaign context is untrusted planning input and cannot become a new source of business facts or consent.

| Entities | Keys and relationships |
| --- | --- |
| Workspaces, members, Instagram accounts | Account belongs to a workspace. Membership grants operator roles. An account stores provider ID and a credential reference. Cross-workspace references are rejected. |
| Webhook events, trigger rules, outbound intents | Deduplicate events per account, event type, and stable provider key. Rules have account-level and optional media scope. Enforce one outbound intent per event and action type. |
| Contacts, conversations, messages | One conversation per account and provider contact. Messages belong to a conversation and have a unique provider ID in their account scope. Store timestamps, direction, and sender type. |
| Consent records, leads, knowledge revisions | Link leads and consent to the account/contact. Store consent purpose, status, evidence and time. Store leads with validated fields, status, score and score reasons. Version knowledge by account. |
| Publishing drafts, scheduled jobs, attempts | Keep draft media type and validation state, scheduled UTC instant, account scope, outcome, and provider container and media IDs. Use lease and uniqueness constraints. |
| Automation settings, audit entries | Persist account and global controls, conversation owner and pause state. Audit actor, timestamp, action and outcome without raw contents. |

## Data flows

1. **Comment intake.** Meta calls the webhook through the tunnel. The ingress verifies the signature against the original bytes, validates the destination account, records delivery and enqueues work in one transaction. A worker matches eligible comment events to rules and produces deduplicated public and private reply intents.
2. **Messaging.** An inbound message updates conversation history and the eligibility timestamp. The worker reads current conversation controls and active knowledge, asks Gemini for a bounded reply, and validates the result. It stores lead fields only after recorded consent. The dispatch path checks controls, policy window and rate limits immediately before a Meta call. Manual replies use the same eligibility checks.
3. **Publishing.** An authorized operator creates a draft and validates media. A worker claims a due job, rechecks permissions and the automation switch, creates a provider container, polls within bounds when required, and publishes. It reconciles ambiguous sends using stored provider identifiers before further attempts. Cancel, reschedule, and kill-switch writes coordinate with job claims and the dispatch boundary.
4. **Reporting.** Audit events and committed outcomes supply date-scoped counts and inbox statuses. Logs record structured event names and code categories. Business data remains in access-controlled tables with a retention and deletion policy.

Concurrent workers use unique keys and durable state transitions. External calls can fail after Meta accepts them, so an ambiguous attempt requires reconciliation or operator review before another attempt. The automation switch prevents newly dispatched automated work after its persisted change takes effect. An already in-flight request may finish and must be recorded.

## Public demo boundary

Vite selects the demo adapter at build time and writes the public artifact to a separate directory. All demo mutations and retrieval run against fictional records in browser memory. Cloudflare serves only that artifact and falls back to the React entry point for direct navigation. The deployment CSP blocks browser API connections and native form submission. The normal build continues to use the authenticated loopback operator API.

[Demo build and deployment](DEPLOYMENT.md)

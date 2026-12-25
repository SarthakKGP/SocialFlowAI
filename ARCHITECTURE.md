# SocialFlow AI architecture

## Phase 0

FastAPI serves a local liveness endpoint independently of configuration for external services. The diagnostic loads configuration from process variables and the ignored project-root environment file, then calls the centralized Meta client. The client uses HTTPS with verification, an explicit version and timeout, and no redirects or retries. It fetches assigned account identity, then asks the matching account's media edge for a single record. If a same-app debugger credential is provided, it makes one additional token inspection request. It returns an allowlisted JSON result to the operator.

## Proposed components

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

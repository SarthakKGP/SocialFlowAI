# SocialFlow AI specification

## Scope

Build a zero-spend Instagram engagement tool for an authorized Instagram professional account. Use only Meta's official Unified Login Graph API for Instagram. Use Python and FastAPI, React with TypeScript and Tailwind, PostgreSQL with a free Supabase project where available, Gemini within available free quota, and Cloudflare Tunnel for controlled local webhook tests. Exclude third-party automation platforms, unofficial APIs, scraping, paid services, WhatsApp, and Threads from the assignment.

Phase 0 delivers health, validation, safe diagnostic output, tests, and design documentation. Phase 1 covers signed Instagram webhook intake, persistent keyword evaluation, and one-event test dispatch subject to explicit approval. Each subsequent phase requires owner approval before work starts. The acceptance criteria below define the intended product.

Phase 2 covers account-scoped conversation history, approved-knowledge replies, consent-based lead fields, local operator controls, and one reviewed DM dispatch within 24 hours of the customer’s last eligible inbound message. Phase 2 verification is local. Live inference and message delivery each require explicit approval.

Phase 3 adds a loopback-only operator dashboard for database-derived activity, message history, consent-gated lead browsing and CSV export, disabled keyword rule editing, control audits and local reply review. Its approvals record internal review. The existing separately approved live dispatch procedure remains outside the dashboard. The publisher interface marks scheduling and publishing as Phase 4 work.

Phase 4 adds exact-message, one-attempt browser replies for the designated test customer, a separately armed autonomous test worker, and account-scoped publishing for image posts, Reels and Stories. Publishing approvals bind the media digest, caption, account and UTC schedule. Scheduled jobs record container processing, bounded polling, results and ambiguous writes. The public media origin is separate from both ingress and dashboard processes. Provider contracts and safety gates require mock verification and separate owner approval for live verification.

## Acceptance criteria

Knowledge Hub acceptance covers account-scoped profiles, safe local PDF and text extraction, persistent indexing, replacement and delete, local retrieval diagnostics, and grounded replies with operator-visible provenance. A missing or cancelled embedding runtime may fall back to explicitly labelled lexical retrieval.

Phase 6 adds structured campaign planning with separate generation, review and attribution activation. Lead priorities use consented local evidence and configurable weights. Campaign conversion uses a single explicitly attributed cohort. Campaign actions do not grant permissions to publish or dispatch.

| ID | Feature | Acceptance criteria |
| --- | --- | --- |
| F00 | Foundation | A local launch and GET /api/health return 200 with status ok without Meta credentials. Missing or malformed diagnostic settings cause an actionable exit before any network call. |
| F01 | Unified Login connectivity | Using a real authorized token, the assigned-account edge succeeds and returns an ID and username matching local configuration. A one-item media read reports a valid sample, an empty collection, or a sanitized failure. Scope inspection reports only evidence returned by the debugger. |
| F10 | Webhook intake | A valid subscription challenge passes. Invalid or missing signatures and unknown accounts enqueue zero events. Delivering the same comment or message twice produces one durable event across worker restarts. |
| F11 | Comment keyword triggers | Configured words or phrases match case-insensitively on an owned post and Reel. Nonmatching, duplicated, self-authored, or ineligible comments create zero automation actions. |
| F12 | Public and private replies | One armed test binds to one explicitly selected stored comment on the approved account and media, from the designated customer, with the exact marker. Each separately approved action can reserve at most one attempt. Both the webhook receipt and Meta creation timestamps must be at or after the UTC activation cutoff, with creation age at most the configured limit of 15 minutes by default. Missing, invalid, future or stale timestamps block sends. Replayed events and expired private-reply windows create no duplicate or late sends. |
| F20 | Conversation AI | Two successive eligible inbound messages use previous turns. Answers use published knowledge. Unsupported questions, invalid model output, and quota exhaustion follow a configured fallback without sending fabricated business information. |
| F21 | Knowledge base | An authorized operator can create, edit, publish, and retire entries. The next answer uses the active revision, and another account cannot access it. |
| F22 | Lead extraction and scoring | A validated schema captures configured fields only after affirmative consent. Duplicate messages produce one logical lead. The same inputs produce the same bounded score and reasons. Revocation stops collection and follows the deletion policy. |
| F23 | History and lead dashboard | After restart, an authorized operator can browse paginated conversations and messages in order, filter leads, and update lead status. Cross-account access fails. |
| F24 | Pause and human takeover | Pausing or claiming a conversation blocks automated sends, including queued ones. Manual replies are auditable and subject to Meta eligibility. An authorized resume enables subsequent eligible automation. |
| F25 | Global automation kill switch | With the switch off, new and queued automated replies and scheduled publishing attempts create zero Meta writes. The setting survives restart. A control change creates an actor-and-time audit entry. Controlled reply tests restore disabled automation and enabled dry-run at completion, failure, revocation or expiry. Ambiguous writes keep their durable attempt and require reconciliation. |
| F30 | Publishing | A permitted operator validates and publishes one test feed post, one Reel, and one Story for the business account, individually gated by user approval for any live tests. The dashboard shows the resulting provider ID or actionable failure. |
| F31 | Scheduling | Jobs accept an explicit timezone and persist in UTC. Pending jobs can be canceled or rescheduled. Restart and overlapping workers do not repeat a successful publish. Ambiguous outcomes are surfaced for reconciliation. |
| F40 | Activity and analytics | A date-filtered view shows matched triggers, attempted and successful sends, failures, handoffs, leads, and publishing outcomes. Replaying events leaves counts unchanged. Activity entries exclude credentials and message text. |
| F41 | Privacy and rate limits | Unauthorized users cannot read or mutate other account data. Tests exercise retention and deletion, window boundaries, rate limiting, and invalid-token stop behavior. No outbound action is created without a permitted trigger or operator action. |

## Development and rollout

| Capability | Development mode | Client rollout |
| --- | --- | --- |
| Account and media reads | Standard Access for authorized app-role testers, subject to actual token and asset grants. The dedicated professional test account is used for live reads. | Live mode and Advanced Access to required permissions via App Review. |
| Webhooks, replies and publishing | Local simulation is available with fixtures. Comment and messaging grants remain unverified. The webhook setup guide lists Live mode for app-user notifications and Advanced Access for comment notifications. A real event from each approved role account is required to demonstrate delivery. | Live mode, relevant reviewed scopes, and any field-specific Advanced Access requirements. |
| Knowledge, inbox and analytics | Local development can use synthetic data. | Require authenticated operators, account isolation, consent and data controls before using customer data. |

Business verification is a separate Meta approval prerequisite where required for the requested access or business use case. Confirm the exact dashboard requirements before rollout. Role-based testing is available while the app is unpublished, subject to the documented feature requirements. See [Unified Login permissions](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/permissions) and [Instagram App Review](https://developers.facebook.com/documentation/instagram-platform/app-review).

# Phase 3 local dashboard plan

| Milestone | Work | Acceptance checks |
| --- | --- | --- |
| Repository and API audit | Reuse Phase 2 conversation, message history, lead and control endpoints. Reuse disabled rule saving, safe global pause and PostgreSQL audit records. | Existing API contracts and the dedicated public webhook app pass regression tests. |
| Local dashboard backend | Serve the built app and protected APIs on a separate loopback process. Add account-scoped aggregates, audit, disabled rule editing and a durable local reply review queue. | Reject remote clients, cross-origin requests and unauthorized reads or writes. Compare metrics with PostgreSQL fixtures. A local approval cannot arm or send a reply. |
| React dashboard | Build overview, inbox, leads, automation, publisher foundation and settings. Use real API data, accessible responsive layouts and explicit empty and error states. | Check keyboard navigation, filtering, chronological inbox, rule validation, consent display, safe CSV export, draft review and error recovery. |
| Launch and verification | Add PowerShell setup, build and launch instructions. Run the isolated PostgreSQL and frontend suites, check built assets for secrets, and smoke-test the local UI. | Phase 1 and 2 records are preserved and all live controls stay safe. No provider calls, external dispatch or scheduling. |

Phase 2 already provides protected conversation and lead queries, history, pagination, and per-conversation pause and takeover. It has no dashboard metrics, editable reply review queue, browser session, rule listing or browser rule editor. The Phase 2 CLI retains sole responsibility for any future separately approved live delivery. Phase 4 publishing remains a navigation foundation.

## Review checkpoint

All four local milestones are ready for review. The complete backend suite passed 124 tests, the frontend suite passed 8 tests, and lint, type checking, the production build and local Chrome smoke checks passed. See the [launch instructions](README.md#phase-3-operator-dashboard).

Pending product scope includes lead status editing and scoring, knowledge revision editing, live Meta health probes, and publishing and scheduling. The dashboard reports local integration evidence and exposes no browser control for enabling live dispatch. Rule names are fixed after creation so existing rule references stay stable. Lead information and CSV exports reflect active consent as enforced by the operator API.

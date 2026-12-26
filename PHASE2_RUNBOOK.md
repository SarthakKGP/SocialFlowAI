# Phase 2 conversation testing

## Verified scope

Phase 2 core functionality is complete for the authorized development-mode test account. Live verification covered signed DM ingestion, persistent history, Gemini structured output, and contextual educational guidance. Event `9` was sent once with Meta HTTP 200 and the owner confirmed receipt. The one-event approval disarmed after the send. Event `12` recorded consent and event `13` produced one lead. The protected lead list and detail returned HTTP 200. The unauthenticated detail request returned HTTP 401.

The live lead omitted the supported learning goal and left the unsupported phone field empty. Some drafts unnecessarily escalate to human assistance. Consent evidence is stored through the conversation in PostgreSQL. Lead detail does not include the consent event ID. Request accounting was verified live and quota rejection paths were verified with mocks. Unrestricted autonomous live dispatch and non-tester delivery remain unverified. See [acceptance traceability](TRACEABILITY.md).

## Local setup

Run from the project root in PowerShell. Migration 004 is additive. Restart the existing Phase 1 ingestion worker after applying it. The webhook-only app remains the tunnel origin. Serve the operator API on loopback with access logging and proxy headers disabled.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m scripts.phase1 init
.\.venv\Scripts\python.exe -m scripts.phase1 status
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers
```

Use separate terminals for the Phase 1 inbox worker and the optional AI worker. Keep global automation off and dry-run on. For synthetic verification use the dedicated PostgreSQL test database and `CONVERSATION_AI_PROVIDER=mock`. Do not inject fixtures into the application inbox.

```powershell
.\.venv\Scripts\python.exe -m scripts.phase1 worker
.\.venv\Scripts\python.exe -m scripts.phase2 worker --once
.\.venv\Scripts\python.exe -m pytest -q
```

Set `TEST_DATABASE_URL` in the test process to the separate PostgreSQL test database to run integration cases. Pytest creates and removes its own schemas. Tests mock Meta and Gemini.

## Operator access and business information

Set a securely generated `OPERATOR_API_TOKEN` of at least 32 characters in the ignored environment file. Send it in the Bearer header over loopback. The main app exposes:

| Method | Path |
| --- | --- |
| GET | `/api/conversations?limit=25&offset=0` |
| GET | `/api/conversations/{conversation_id}/history?limit=25&offset=0` |
| GET | `/api/leads?status=new&limit=25&offset=0` |
| GET | `/api/leads/{lead_id}` |
| PATCH | `/api/conversations/{conversation_id}/controls` with `paused` and/or `human_takeover` booleans |

Lead IDs are conversation IDs. History distinguishes incoming, simulated, drafted and sent messages. Store only verified business facts in `COURSE_KNOWLEDGE_JSON`. Supported fields are `description`, `pricing`, `duration`, `eligibility`, `faq`, `contact`, `curriculum`, `learning_objectives`, `projects`, `schedule` and `certification`. Leave unknown fields unset. The worker can independently answer general learning questions from its curated educational guidance. Drafts may combine that guidance with verified facts or offer human help for requested business details that are unavailable.

Edit [the fictional course profile](examples/python_course_demo.json) for synthetic exercises. It supplies illustrative objectives, projects, common questions and a lead qualification workflow. It stays outside runtime model context and `COURSE_KNOWLEDGE_JSON`.

When a customer expresses interest in a next step after discussing their needs, the draft can offer optional contact sharing. The customer can send `I agree to share my lead details` to opt in and `I withdraw my lead consent` to stop extraction and suppress access to the retained lead. The operator must explain the purpose up front. Data erasure and retention administration remain outside this phase.

For a controlled lead test, send the exact opt-in phrase as its own message. Verify signed persistence, that it is the latest message, and the expected queue contents. With the worker set to `mock` in a dedicated PowerShell process, run `worker --once` to record the consent turn. If older entries remain, verify they are superseded and run one local cycle per entry to mark them `skipped`. These skipped turns do not request a provider or produce a draft. Restore the process provider setting afterward. Verify the consent link and empty queue before sending a fresh synthetic details message. Include each expected value explicitly in that message and compare both PostgreSQL and the authenticated lead detail after a separately approved inference.

## Controlled external tests after approval

1. Confirm the dedicated account, designated test customer, active `messages` subscription, required Meta access and synthetic conversation content. Let the customer initiate the DM. Check that webhook intake persisted it and the worker recorded its inbound message. Keep both global controls safe during draft generation. [Unified Login](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/), [Meta messaging window](https://developers.facebook.com/docs/messenger-platform/send-messages/#limits)
2. Use a Google AI Studio project on an available free tier and keep billing disabled. Confirm the selected model is supported in that project. Keep the key in the ignored environment file. Use synthetic text only for the approved test, since Google lists free-tier data use in its pricing terms. Set `CONVERSATION_AI_PROVIDER=gemini` locally and run the command below only after explicit approval for one external inference. The worker scope is the designated customer. Application request budgets and timeouts apply, and a provider quota response pauses inference for the rolling budget window. [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing), [Structured output](https://ai.google.dev/gemini-api/docs/structured-output)

   ```powershell
   .\.venv\Scripts\python.exe -m scripts.phase2 worker --once --approve-gemini
   ```

3. Review the draft and event ID through the local operator API. For a wording regression, use a fresh inbound test message and leave existing turns intact. Check that the draft acknowledges relevant customer context, asks at most one useful question, and uses only approved facts. The model selects reply components through a validated schema. The server renders the final text, filters internal descriptions, and offers human help when facts are missing. A consent invitation does not grant consent. Lead fields still require the customer's explicit opt-in and evidence in the latest message. A paused conversation, human takeover, draft requiring assistance, superseded message, or expired customer window blocks delivery. Only with separate explicit approvals for arming and sending one reviewed DM to the designated customer:

   ```powershell
   $eventId = <REVIEWED_LOCAL_EVENT_ID>
   .\.venv\Scripts\python.exe -m scripts.phase2 arm-dm --event $eventId --approved
   .\.venv\Scripts\python.exe -m scripts.phase2 send-dm --event $eventId --approved
   .\.venv\Scripts\python.exe -m scripts.phase1 status
   ```

   The one-event approval expires after five minutes. The existing ingress worker disarms it on expiry. To stop early, run `scripts.phase1 controls --automation off --dry-run on`. The send command checks the 24-hour inbound DM window, latest signed incoming message, authorized recipient, controls and the local rate limit. It reserves before sending. A success records the provider message ID and actual HTTP status in PostgreSQL. Reconcile `unknown` and `in_flight` outcomes before another test. Follow-up after a private comment reply requires a customer response. [Meta private reply requirements](https://developers.facebook.com/documentation/instagram-platform/private-replies)

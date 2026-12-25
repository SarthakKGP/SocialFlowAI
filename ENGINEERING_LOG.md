# Engineering log

## Phase 0

### API contract

Meta's Unified Login uses `graph.facebook.com` and a Business Integration System User Access Token. The verified setup uses `GET /me/assigned_instagram_accounts` with fields `id,username` for the authorized account profile and `GET /{instagram-account-id}/media` for a sample. The account and media requests use Bearer authorization. The version is configurable and defaults to `v27.0`, used by Meta's current Unified Login guide and accepted in the live run. [Unified Login setup](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/get-started), [authentication](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/authentication), [IG User Media](https://developers.facebook.com/docs/instagram-api/reference/ig-user/media/).

The dashboard permission list describes requested permissions. For grants, `GET /debug_token` requires a separate same-app authorization credential and takes the inspected token as `input_token`. The diagnostic is opt-in for that request, removes HTTP library logging, and only reports known Instagram scope names. Scope listing does not validate granular asset targets. [Debug Token reference](https://developers.facebook.com/docs/graph-api/reference/debug_token), [Unified Login permission reference](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/permissions).

### Environment and fixes

- Verified Python 3.15.2, Node.js 26.13.0, npm 11.20.0, and Git 2.54.0.windows.1. Created `.venv` and initialized local Git on `main`. The frontend toolchain was checked for availability.
- The sandbox could not launch the Windows PowerShell executable. Local commands used reviewed escalation. The first diagnostic invocation ran while packages were still installing and exited before networking because HTTPX was unavailable. The diagnostic ran after the install finished.
- The first health test run emitted a Starlette TestClient adapter deprecation warning. The test now uses HTTPX's ASGI transport directly.
- Existing local credentials were used through the ignored `.env`. The expected handle was provided via the diagnostic process environment.
- Meta's standalone webhook setup reference was unreachable during the documentation check. The Unified Login getting-started guide documents webhook setup at a high level. Verify the exact field and access requirements before Phase 1 live testing.

### Automated and local verification

- `.venv\Scripts\python.exe -m pytest -q` passed 21 tests with mock Meta transport and no live API calls.
- `.venv\Scripts\python.exe -m pip check` reported no broken requirements.
- A loopback request to the running Uvicorn process returned HTTP 200 and `{"status":"ok"}`.
- Direct dependencies installed in `.venv` were FastAPI 0.168.5, Uvicorn 0.58.0, HTTPX 0.29.0, python-dotenv 1.2.4 and pytest 9.2.0.

### Live evidence

| Check | Real result |
| --- | --- |
| Assigned-account read | Succeeded, token accepted. |
| Configured account ID and expected username | Both matched. |
| Media edge | Succeeded, empty collection. No media fields observed. |
| Exact scope inspection | Skipped because no same-app debugger credential was configured. All four requested Instagram scope grants remain unverified. |

The live diagnostic issued two read-only Graph requests.

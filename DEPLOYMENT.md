# Deploy the public SocialFlow AI demo

The public demo is a static React application for Cloudflare Workers Static Assets on the Workers Free plan. It uses fictional fixtures and an in-browser mock API. It needs no operator password, environment file, PostgreSQL instance, API key, or backend. Use a separate Workers project on its own `workers.dev` hostname. [Cloudflare Workers pricing](https://developers.cloudflare.com/workers/platform/pricing/) · [Static SPA routing](https://developers.cloudflare.com/workers/static-assets/routing/single-page-application/)

## Build and preview locally

Use Node.js 22.12 or newer. Run from the repository root in PowerShell.

```powershell
Set-Location frontend
npm.cmd ci --no-audit --no-fund
npm.cmd run typecheck
npm.cmd run lint
npm.cmd test
npm.cmd run test:demo
npm.cmd run build
npm.cmd run build:demo
npm.cmd run check:demo-bundle
npm.cmd run preview:demo
```

Open `http://127.0.0.1:4173`. The normal build is in `frontend/dist`. The demo goes to `frontend/dist-demo`. The deployment configuration points exclusively at the demo directory. The bundle check rejects unexpected files, private transport markers, credential patterns, and media that differs from the original fictional samples.

## Try the demo

- **Overview and Settings** show sample activity and the browser-only integration status.
- **Smart Inbox** lets you read a fictional conversation, review its AI draft, and toggle pause or human takeover. Take over, compose a fictional manual reply, approve the review, then simulate delivery.
- **Lead Management** shows fictional consented leads. Open Maya Fern to see score factors and change the status. Filter by priority or export the fictional lead list.
- **Automation Studio** lets you save disabled rules and simulate a global pause with an audit record.
- **Campaign Builder** generates a deterministic mock plan from the brief. Review it, create a disabled rule or use a content idea in the publisher. **Campaign Analytics** has a sample funnel for Harbor Code School and supports date filters and CSV export.
- **Knowledge Hub** lets you preview the fictional Harbor Code School documents. Ask “What could I build with a small weather dataset?” to see a local lexical match and its source. Use the sample profile for retrieval.
- **Content Publisher** lets you review a fictional JPEG, Reel, or Story. Choose **Simulate publish now** or a future time, then **Approve simulation**. Due jobs move to publishing history when the tab checks them. The three media files are bundled static assets.
- **Reset demo data** restores the initial fictional records in the current tab. Reloading also resets all demo edits.

Use only fictional input. Changes live in tab memory. Campaign drafting and retrieval are deterministic simulations and do not use Gemini or MiniLM. Sample lead scores and analytics illustrate the UI. There are no real uploads, delivery receipts, background workers, scheduled jobs outside the open tab, or provider calls.

## Deploy after explicit approval

1. Confirm Workers Free is selected in the Cloudflare account, and use the dedicated `socialflow-ai-demo` project. Keep the private repository private. Run the upload from the local checkout.
2. Rebuild and scan the bundle immediately before deploying. Use the configuration below for all Wrangler commands.

```powershell
# Run from the repository root in a fresh PowerShell terminal.
Set-Location frontend
npm.cmd ci --no-audit --no-fund
npm.cmd run build:demo
if ($LASTEXITCODE -ne 0) { throw 'Demo build failed' }
npm.cmd run check:demo-bundle
if ($LASTEXITCODE -ne 0) { throw 'Demo bundle scan failed' }

npx.cmd --yes wrangler@4 login
if ($LASTEXITCODE -ne 0) { throw 'Wrangler login failed' }
npx.cmd --yes wrangler@4 deploy --config wrangler.demo.jsonc
```

3. Use the `workers.dev` URL printed by Wrangler. Open it in a private browser window, then directly open and reload `/inbox?id=1`, `/knowledge`, and `/publisher`. Confirm the Demo Mode banner and inspect the network panel for same-origin static assets only. Check the deployed HTML response for `Content-Security-Policy` with `connect-src 'none'`. Leave existing tunnels and private dashboard configuration as they are. [Cloudflare static asset headers](https://developers.cloudflare.com/workers/static-assets/headers/)

The Wrangler configuration has no Worker script, secrets, database bindings, or backend routes. The public browser bundle replaces the local operator API transport at build time. Cloudflare response headers add a second barrier against browser API connections and form submission.

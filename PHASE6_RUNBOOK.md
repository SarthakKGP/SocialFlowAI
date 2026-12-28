# AI Growth Studio

Start the existing PostgreSQL cluster and open PowerShell at the repository root. Apply migration 009 and restart only the dashboard. Stop any old conversation or demo worker before a new authorized inference test so that worker starts on the updated code. Existing webhook and tunnel processes can remain running.

```powershell
.\.venv\Scripts\python.exe -m scripts.phase1 init
.\scripts\Start-Dashboard.ps1
```

Open `http://127.0.0.1:8010`. Sign in with the existing password from `.env.dashboard`.

1. Open **Campaign Builder** and enter a fictional brief. **Generate mock campaign** creates a local editable draft and spends no quota. Edit the plan and save it, then select **Mark reviewed**. Saving a new plan revision returns it to draft.
2. Create a disabled keyword rule or open a reviewed idea in Content Publisher. Apply the suggestion and upload media only if you intend to create a local publishing draft. Existing publishing approval is still required. **Activate attribution** allows explicit evidence links and provides campaign context to eligible conversations. It has no external dispatch action.
3. Link eligible local event IDs and conversation IDs to an active campaign. An event and a conversation can each have one campaign assignment. A trigger comment is an explicitly linked, accepted top-level media comment with a durable attempt record. Link the corresponding customer response and, where relevant, the consent event. Unlinked history appears separately as unattributed account activity.
4. Open **Campaign Analytics** and select a campaign and dates. The funnel counts distinct scoped customer IDs who had qualifying trigger comments in that range. Private replies, responses, consented leads and qualified leads must follow the relevant recorded trigger and reply. Public reply recipients are reported separately. Attempt and inference counters count records rather than people. Date fields use local dates translated into an inclusive start and exclusive end.
5. Open **Lead Management** for evidence-backed scores, priority filters, and independent status editing. A visible lead requires recorded consent. Scores recalculate from saved evidence on read. Cold is 0–39, warm 40–69 and hot 70–100. These are heuristic priorities. Optionally set `LEAD_SCORE_WEIGHTS_JSON` locally with integer weights from 0 to 100 for `intent`, `product`, `pricing`, `engagement`, `contact`, and `consent`.

## One separately approved Gemini request

Confirm free-tier quota and disabled billing, stop other AI workers, and keep automation disabled and dry-run enabled. Review the fictional brief in its saved mock campaign. Obtain explicit owner approval for one inference on that brief. The CLI reserves from the same rolling budget as conversation inference and creates a new draft only after structured validation. It never activates the campaign.

```powershell
$briefCampaignId = 1 # Replace with the reviewed local mock campaign ID
$env:CONVERSATION_AI_PROVIDER = 'gemini'
try {
    .\.venv\Scripts\python.exe -m scripts.phase6 --brief-campaign $briefCampaignId --approved
} finally {
    $env:CONVERSATION_AI_PROVIDER = 'off'
}
```

Record the local campaign ID and inspect the draft in Campaign Builder. A failed or interrupted attempt still uses its reserved slot. Do not rerun without fresh approval. The worker uses no automatic retries.

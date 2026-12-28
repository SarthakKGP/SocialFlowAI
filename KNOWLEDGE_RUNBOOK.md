# AI Knowledge Hub

## Start locally

From the repository root, install the PDF dependency, ensure PostgreSQL is running, and restart the dashboard after applying the additive migration. Restart separate conversation workers when they are next needed so they use the updated context code. Neither Cloudflare tunnel needs to change.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m scripts.phase1 init
.\scripts\Start-Dashboard.ps1
```

Open `http://127.0.0.1:8010`, sign in locally, and open **Knowledge Hub**. Create a profile and enter only business information approved for customer-facing replies. Upload the fictional documents in [examples/knowledge_hub](examples/knowledge_hub) to try it locally. Search by filename or extracted text. Use **Preview**, **Replace**, or **Delete** to manage an indexed document. Retain source files locally if needed later. The application stores extracted chunks and provenance, rather than the original file.

Use **Ask locally** to review the retrieved evidence and a deterministic excerpt. It never calls Gemini, even if the configured provider is Gemini. Short follow-ups can use the previous playground question. **Activate knowledge** selects this profile for the authorized Instagram account and has no effect on dispatch controls. Only one profile can be active. Leaving all profiles inactive restores legacy verified course facts.

## Local semantic retrieval

The default compatible sidecar location is `.venv\knowledge-embed\Scripts\python.exe`. Provision the free MiniLM model once. This downloads software and model weights, not business documents.

```powershell
py -3.13 -m venv .\.venv\knowledge-embed
.\.venv\knowledge-embed\Scripts\python.exe -m pip install fastembed==0.10.0
.\.venv\knowledge-embed\Scripts\python.exe -m scripts.knowledge_embed --cache .\.venv\knowledge-model --prepare
```

The sidecar uses the compact `sentence-transformers/all-MiniLM-L6-v2` encoder offline. Override its paths locally with `KNOWLEDGE_EMBED_PYTHON` and `KNOWLEDGE_MODEL_CACHE`. Use `KNOWLEDGE_EMBEDDINGS=off` for deliberate lexical-only operation. If dependencies, model weights, or embeddings are unavailable, lexical retrieval remains available and is labelled in the interface. Documents indexed in lexical-only mode retain their chunks. To populate vectors later, remove and re-upload those documents, or upload revised content through **Replace**.

PostgreSQL stores vectors and extracted chunks with profile, file, ordinal and PDF page metadata. Retrieval combines local cosine similarity with term overlap for exact terms and codes. It uses only the selected profile. Defaults are 550 characters per chunk, 65 characters of overlap, top 4, semantic threshold 0.50, and lexical threshold 0.38. Set `KNOWLEDGE_CHUNK_CHARS`, `KNOWLEDGE_OVERLAP_CHARS`, `KNOWLEDGE_TOP_K`, `KNOWLEDGE_SEMANTIC_THRESHOLD`, and `KNOWLEDGE_LEXICAL_THRESHOLD` locally if needed.

Files are capped at 2 MB and PDFs at 40 pages. Encrypted, invalid, scanned-only and oversize documents are rejected. Run OCR locally before uploading a scanned PDF. Lexical fallback cannot match paraphrases reliably. Conflict detection compares recognizable labelled facts and does not resolve contradictions. The operator should review source accuracy and remove outdated or contradictory information.

## One separately approved grounded Gemini inference

Use only a fictional profile for this test. Activate it locally and verify the expected evidence in the playground. Confirm free quota and disabled billing. Keep global automation disabled, dry-run enabled, and live dispatch disarmed. Leave all other AI workers stopped.

Have the designated tester send one fresh synthetic question. Verify signed persistence and that the fresh message is the only eligible unprocessed message for that customer. Obtain explicit approval for one inference and run:

```powershell
$env:CONVERSATION_AI_PROVIDER = 'gemini'
try {
    .\.venv\Scripts\python.exe -m scripts.phase2 worker --once --approve-gemini
} finally {
    $env:CONVERSATION_AI_PROVIDER = 'off'
}
```

Inspect the saved dry-run response and **Knowledge sources** in Smart Inbox. Check the excerpt against the source and verify that no dispatch or live approval occurred. Do not rerun or replay the message. Conversation consent, quota enforcement, and existing dispatch checks are independent of retrieval.

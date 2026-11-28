---
name: test-agent-locally
description: Run and test the AlphaSignal agent locally without Docker. Use when verifying a code change, debugging agent behavior, triggering a one-shot run, or inspecting LangSmith traces.
disable-model-invocation: true
---

# Test Agent Locally

## Prerequisites

```bash
# 1. Create and activate virtualenv (once)
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # macOS/Linux

# 2. Install dependencies
pip install -r backend/requirements.txt

# 3. Create local data directory for SQLite
mkdir data

# 4. Copy and fill .env
cp .env.example .env
# Set OPENAI_API_KEY, RESEND_API_KEY, EMAIL_FROM, EMAIL_TO
# Set DATABASE_URL=sqlite:///./data/ai_watch.db   (local path, not /data)
```

## One-shot run

```bash
python -m backend.app.jobs.run_daily_alphasignal
# Optional LangSmith trigger label:
python -m backend.app.jobs.run_daily_alphasignal --trigger cronjob
```

Expected output:
- `status=processed` → email sent, publication stored in memory
- `status=skipped` → already seen, no email
- `status=error` → check logs for parse/network failure

Exit codes: `0` for skipped/processed, `1` for error.

## Docker one-shot

```bash
docker compose run --rm ai-watch
```

The container exits when the job finishes (no long-running server).

## Run tests (no network, all mocked)

```bash
pytest -q
```

All tests mock AlphaSignal client, OpenAI, LangSmith, and Resend.

## Inspect SQLite memory

```bash
sqlite3 data/ai_watch.db "SELECT * FROM seen_publications ORDER BY seen_at DESC LIMIT 5;"
```

## Reset memory (force reprocess)

```bash
sqlite3 data/ai_watch.db "DELETE FROM seen_publications;"
```

## LangSmith traces

Set `LANGCHAIN_API_KEY` and `LANGCHAIN_TRACING_V2=true` in `.env`.
Traces appear in [smith.langchain.com](https://smith.langchain.com) under project `ai-watch-alphasignal`.

## Common issues

| Symptom | Likely cause |
|---------|-------------|
| No archive entries parsed | Archive HTML layout changed — inspect `alphasignal.ai/archive` |
| `status=error` on archive fetch | Network/HTTP failure talking to `alphasignal.ai/archive` or `/email/<id>` |
| Flood of emails after deploy | Dedup URLs changed to `/email/<id>`; set `ALPHASIGNAL_START_DATE` to deploy date |
| Resend API error 401/403 | Wrong `RESEND_API_KEY` or unverified `EMAIL_FROM` domain |
| SQLite path error in Docker | Mount `./data:/data` and use `DATABASE_URL=sqlite:////data/ai_watch.db` |

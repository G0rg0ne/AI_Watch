# AI Watch - AlphaSignal News Agent

Daily AI/ML news agent that monitors the [AlphaSignal homepage](https://alphasignal.ai/), detects new article publications, extracts headlines and summaries, generates an OpenAI digest, and emails it via Resend only when a new publication is found.

## Technology Stack

| Component | Technology |
|-----------|------------|
| Runtime | Python 3.11 |
| API / Health | FastAPI + Uvicorn |
| Scheduler | APScheduler (internal daily cron) |
| Web retrieval | httpx (official news API listing + detail API on `api.alphasignal.ai`) |
| Summarization | OpenAI |
| Observability | LangSmith |
| Memory | SQLite (persistent dedup) |
| Email | Resend (HTTPS API) |
| Packaging | Docker |

## Project Structure

```
AI_Watch/
├── backend/
│   ├── app/
│   │   ├── core/config.py          # Environment settings
│   │   ├── db/database.py            # SQLite engine
│   │   ├── models/seen_publication.py
│   │   ├── services/alphasignal/   # Agent services
│   │   ├── jobs/                   # Scheduler + daily job
│   │   └── main.py                 # Health API
│   └── requirements.txt
├── shared/schemas/alphasignal.py   # Shared Pydantic models
├── tests/backend/                  # Unit tests
├── .github/workflows/              # CI image publishing
├── Dockerfile
├── docker-compose.yml
├── .env.example
├── README.md
└── DEVELOPMENT.md
```

## How It Works

1. **Daily scheduler** triggers the agent at the configured UTC time.
2. **AlphaSignal client** POSTs to the official news API (`https://api.alphasignal.ai/api/news`) via `httpx` (paginated when `ALPHASIGNAL_START_DATE` is set for backfill).
3. **Archive parser** extracts publication title, official `slug` (for `/news/...` URL), and `publish_time` from each API row (falls back to a title-derived slug only when `slug` is missing).
4. **Memory (SQLite)** finds every unseen publication on or after the optional start date.
5. For each eligible article (oldest first), the client fetches article HTML from the official news detail API (`GET /api/news/detail?slug=...` on `api.alphasignal.ai`).
6. **Newsletter parser** extracts highlight titles, detailed summaries/resumes, and detail links.
7. **LangSmith** supplies the summarization chat prompt; **OpenAI** generates an email-ready digest.
8. **Resend** sends one email per edition (HTTPS API) and each publication is stored in memory only after its email succeeds.

If multiple new articles appeared since the last run, one run sends **one separate email per edition**. Editions before `ALPHASIGNAL_START_DATE` are ignored entirely (no fetch, no email, not marked seen).

## Setup

### 1. Clone and configure environment

```bash
cp .env.example .env
# Edit .env with your API keys and Resend credentials
```

`.env.example` is the production Docker template (persistent `DATABASE_URL` under `/data`, `RUN_ON_STARTUP=false`, Prompt Hub `:prod` tag). Replace every `CHANGE_ME` value; never commit a filled `.env`.

### 2. Local development (without Docker)

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r backend/requirements.txt
```

Create a local data directory for SQLite:

```bash
mkdir data
```

Set `DATABASE_URL=sqlite:///./data/ai_watch.db` in `.env` for local runs (Docker uses `/data`).

Run once manually:

```bash
python -m backend.app.jobs.run_daily_alphasignal
```

Run with scheduler + health API:

```bash
python -m backend.app.jobs.scheduler
```

### 3. Docker (recommended)

```bash
docker compose up --build
```

Health check: [http://localhost:8000/health](http://localhost:8000/health)

Manual trigger (testing):

```bash
curl -X POST http://localhost:8000/run-now
```

### 4. Publish to Docker Hub

This repository includes a GitHub Actions workflow that builds the self-contained Docker image from `Dockerfile` and pushes it to Docker Hub.

Configure these GitHub repository secrets:

| Secret | Description |
|--------|-------------|
| `DOCKERHUB_USERNAME` | Docker Hub username or namespace owner |
| `DOCKERHUB_TOKEN` | Docker Hub access token with permission to push images |

Optional GitHub repository variable:

| Variable | Default | Description |
|----------|---------|-------------|
| `DOCKERHUB_REPOSITORY` | `ai-watch` | Docker Hub repository name under `DOCKERHUB_USERNAME` |

The workflow publishes only when a Git tag is pushed. The Docker image uses the same tag name, so pushing `v1.0.0` publishes `YOUR_DOCKERHUB_USER/ai-watch:v1.0.0`.

Third-party Actions in `.github/workflows/publish-docker-image.yml` are pinned to immutable commit SHAs (with version comments). Dependabot opens weekly PRs to bump those pins via `.github/dependabot.yml`.

```bash
git tag v1.0.0
git push origin v1.0.0
```

Use Docker-compatible tag names for releases.

Manual local push remains available:

```bash
docker build -t YOUR_DOCKERHUB_USER/ai-watch:latest .
docker push YOUR_DOCKERHUB_USER/ai-watch:latest
```

Deploy the image with `.env` secrets injected at runtime and a persistent volume mounted at `/data`.

## LangSmith summarizer prompt

The newsletter summarization **system + user prompt** is stored in [LangSmith Prompt Hub](https://smith.langchain.com/), not in code. Set `LANGSMITH_SUMMARIZER_PROMPT` to the prompt name or `name:tag` (for example `alphasignal-newsletter-summarizer:prod`).

### Create the prompt (UI or SDK)

1. In LangSmith, open **Prompts** → **New prompt**.
2. Use a **chat** prompt named `alphasignal-newsletter-summarizer` with:
   - **System**: analyst instructions (executive summary, highlights, detailed section, plain-text email tone).
   - **User**: `Summarize this AlphaSignal newsletter for email delivery.\n\n{newsletter_payload}`
3. Tag a stable version as `prod` if you want pinned production behavior.

One-time push via Python:

```python
from langchain_core.prompts import ChatPromptTemplate
from langsmith import Client

client = Client()
prompt = ChatPromptTemplate.from_messages([
    ("system", """You are an AI/ML news analyst. Summarize AlphaSignal newsletter content clearly and concisely.
Produce:
1. A short executive summary (3-5 sentences)
2. Highlight section with bullet points for top headlines
3. Detailed section with bullet points including each item's resume/summary and its detail link when available
Keep the tone professional and informative. Use plain text suitable for email."""),
    ("user", "Summarize this AlphaSignal newsletter for email delivery.\n\n{newsletter_payload}"),
])
client.push_prompt("alphasignal-newsletter-summarizer", object=prompt)
```

`LANGCHAIN_API_KEY` must be set so the agent can `pull_prompt` at runtime.

## LangSmith tracing

The top-level `alphasignal_agent_run` trace includes a `trigger` input so runs are easier to identify:

| Trigger | Source |
|---------|--------|
| `cli` | `python -m backend.app.jobs.run_daily_alphasignal` |
| `scheduler` | Daily APScheduler cron job |
| `startup` | Immediate run when `RUN_ON_STARTUP=true` |
| `manual_api` | `POST /run-now` |
| `direct` | Direct `AlphaSignalAgent.run()` or `run_alphasignal_agent()` call without an explicit trigger |

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `OPENAI_API_KEY` | Yes | OpenAI API key |
| `OPENAI_MODEL` | No | Model name (default: `gpt-4o-mini`) |
| `LANGCHAIN_TRACING_V2` | No | Enable LangSmith tracing (default: `true`) |
| `LANGCHAIN_API_KEY` | No | LangSmith API key |
| `LANGCHAIN_PROJECT` | No | LangSmith project name |
| `LANGCHAIN_ENDPOINT` | No | LangSmith endpoint |
| `LANGSMITH_SUMMARIZER_PROMPT` | No | LangSmith Prompt Hub id for summarizer (default: `alphasignal-newsletter-summarizer:prod`) |
| `ALPHASIGNAL_BASE_URL` | No | AlphaSignal site origin (default: `https://alphasignal.ai`) |
| `ALPHASIGNAL_NEWS_API_URL` | No | Official news listing API URL; the client POSTs JSON here (default: `https://api.alphasignal.ai/api/news`) |
| `ALPHASIGNAL_NEWS_DETAIL_API_URL` | No | Official news detail API base URL; the client GETs `?slug=...` here for article HTML (default: `https://api.alphasignal.ai/api/news/detail`) |
| `ALPHASIGNAL_ARCHIVE_LIMIT` | No | Page size for official news API pagination (default: `10`) |
| `ALPHASIGNAL_START_DATE` | No | Only process editions with `published_at` on/after this date (`YYYY-MM-DD`, UTC date-only). Unset = no cutoff; all unseen editions are eligible |
| `DATABASE_URL` | No | SQLite URL (default: `/data/ai_watch.db` in Docker) |
| `RESEND_API_KEY` | Yes | Resend API key (Bearer token for `https://api.resend.com`) |
| `EMAIL_FROM` | Yes | Verified Resend sender (e.g. `AI Watch <digest@yourdomain.com>` or `onboarding@resend.dev` for smoke tests) |
| `EMAIL_TO` | Yes | Recipient email address |
| `RUN_HOUR_UTC` | No | Daily run hour UTC (default: `8`) |
| `RUN_MINUTE_UTC` | No | Daily run minute UTC (default: `0`) |
| `RUN_ON_STARTUP` | No | Run immediately on container start (default: `false`) |
| `APP_HOST` | No | Health API host (default: `0.0.0.0`) |
| `APP_PORT` | No | Health API port (default: `8000`) |

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/health` | Health check and next scheduled run |
| `POST` | `/run-now` | Manually trigger one agent run |

Interactive docs: [http://localhost:8000/docs](http://localhost:8000/docs)

## Testing

```bash
pip install -r backend/requirements.txt
pytest
```

Tests cover official news API parsing (including API `slug` preference over title truncation), news slug generation, article page HTML extraction, newsletter parsing, summarizer OpenAI calls, memory deduplication, batch multi-edition agent runs, start-date filtering, AlphaSignal client helpers, Resend HTTP send, and agent skip/process flows (mocked AlphaSignal client, OpenAI, Resend).

## Deployment Notes

- Email uses **Resend HTTPS** (`POST https://api.resend.com/emails`) so delivery shares the same egress path as OpenAI (port 443). Remove obsolete `SMTP_*` secrets from deploy env.
- Verify a sending domain in Resend (or use `onboarding@resend.dev` for smoke tests) before setting `EMAIL_FROM`.
- Mount a persistent volume at `/data` so publication memory survives restarts.
- The official news API requires `POST` for listings and `GET /api/news/detail?slug=...` for article HTML (both on `api.alphasignal.ai`).
- Public `https://alphasignal.ai/news/...` pages may return `403` from datacenter IPs; the agent uses the detail API instead.
- After redeploying on Hetzner/Dokploy, run `POST /run-now` and confirm logs show the news API POST and news detail API GET calls.
- Remove obsolete env vars if still set: `SMTP_*`, `ALPHASIGNAL_FETCH_MODE`, `BROWSERBASE_*`, `ALPHASIGNAL_ARCHIVE_URL`, `ALPHASIGNAL_ARCHIVE_API_URL`.
- Inject secrets via environment variables or a secrets manager; never bake them into the image.
- LangSmith traces are available when `LANGCHAIN_API_KEY` is set.
- Summarization prompts are pulled from LangSmith at runtime; create the prompt in Prompt Hub before the first successful digest run.
- OpenAI calls use LangSmith's `wrap_openai` client wrapper so Monitoring shows **model name** and **token usage** (prompt/completion/total) on LLM runs. Pipeline steps still use `@traceable_step`; only runs that call OpenAI (non-skipped) appear in usage charts.
- Set `RUN_ON_STARTUP=true` if you want an immediate run when the container starts.

## Recent Changes

See [DEVELOPMENT.md](DEVELOPMENT.md) for the development log and changelog.

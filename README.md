# AI Watch - AlphaSignal News Agent

One-shot AI/ML news agent that monitors [AlphaSignal](https://alphasignal.ai/), detects new article publications against a SQLite dedup store, extracts headlines and summaries, generates an OpenAI digest, and emails it via Resend only when unseen publications are found. Designed to run under an **external scheduler** (Kubernetes CronJob or system cron).

## Technology Stack

| Component | Technology |
|-----------|------------|
| Runtime | Python 3.11 |
| Web retrieval | httpx (official news API listing + detail API on `api.alphasignal.ai`) |
| Summarization | OpenAI |
| Observability | LangSmith |
| Memory | SQLite (persistent dedup) |
| Email | Resend (HTTPS API) |
| Packaging | Docker |
| Production schedule | External (Kubernetes CronJob / system cron) |

## Project Structure

```
AI_Watch/
├── backend/
│   ├── app/
│   │   ├── core/config.py          # Environment settings
│   │   ├── db/database.py            # SQLite engine
│   │   ├── models/seen_publication.py
│   │   ├── services/alphasignal/   # Agent services
│   │   └── jobs/                   # One-shot daily job
│   └── requirements.txt
├── shared/schemas/alphasignal.py   # Shared Pydantic models
├── tests/backend/                  # Unit tests
├── .github/workflows/              # CI image publishing
├── Dockerfile
├── docker-compose.yml
├── DEPLOYMENT.md                   # Kubernetes CronJob + ArgoCD guide
├── .env.example
├── README.md
└── DEVELOPMENT.md
```

## How It Works

1. An **external scheduler** (Kubernetes CronJob, system cron, or a manual CLI run) invokes the one-shot job.
2. **AlphaSignal client** POSTs to the official news API (`https://api.alphasignal.ai/api/news`) via `httpx` (paginated when `ALPHASIGNAL_START_DATE` is set for backfill).
3. **Archive parser** extracts publication title, official `slug` (for `/news/...` URL), and `publish_time` from each API row (falls back to a title-derived slug only when `slug` is missing).
4. **Memory (SQLite)** finds every unseen publication on or after the optional start date.
5. For each eligible article (oldest first), the client fetches article HTML from the official news detail API (`GET /api/news/detail?slug=...` on `api.alphasignal.ai`).
6. **Newsletter parser** extracts highlight titles, detailed summaries/resumes, and detail links.
7. **LangSmith** supplies the summarization chat prompt; **OpenAI** generates an email-ready digest.
8. **Resend** sends one email per edition (HTTPS API) and each publication is stored in memory only after its email succeeds.
9. The process **exits** (`0` for skipped/processed, `1` for error).

If multiple new articles appeared since the last run, one run sends **one separate email per edition**. Editions before `ALPHASIGNAL_START_DATE` are ignored entirely (no fetch, no email, not marked seen).

## Setup

### 1. Clone and configure environment

```bash
cp .env.example .env
# Edit .env with your API keys and Resend credentials
```

`.env.example` is the production Docker template (persistent `DATABASE_URL` under `/data`, Prompt Hub `:prod` tag). Replace every `CHANGE_ME` value; never commit a filled `.env`.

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

Run once:

```bash
python -m backend.app.jobs.run_daily_alphasignal
# Optional: set LangSmith trigger label
python -m backend.app.jobs.run_daily_alphasignal --trigger cronjob
```

### 3. Docker (one-shot)

```bash
docker compose run --rm ai-watch
```

The container runs the job and exits. Mount `./data:/data` keeps SQLite across runs.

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

Deploy the image with secrets injected at runtime and a persistent volume mounted at `/data`. For Kubernetes CronJob + ArgoCD, see **[DEPLOYMENT.md](DEPLOYMENT.md)**.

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
| `cli` | `python -m backend.app.jobs.run_daily_alphasignal` (default) |
| `cronjob` | Kubernetes CronJob / CLI with `--trigger cronjob` |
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

Removed (no longer used): `RUN_HOUR_UTC`, `RUN_MINUTE_UTC`, `RUN_ON_STARTUP`, `APP_HOST`, `APP_PORT`, and the FastAPI `/health` + `/run-now` endpoints.

## Testing

```bash
pip install -r backend/requirements.txt
pytest
```

Tests cover official news API parsing (including API `slug` preference over title truncation), news slug generation, article page HTML extraction, newsletter parsing, summarizer OpenAI calls, memory deduplication, batch multi-edition agent runs, start-date filtering, AlphaSignal client helpers, Resend HTTP send, and agent skip/process flows (mocked AlphaSignal client, OpenAI, Resend).

## Deployment Notes

- See **[DEPLOYMENT.md](DEPLOYMENT.md)** for Kubernetes CronJob, PVC-backed SQLite, Sealed Secrets, and ArgoCD Application examples.
- Email uses **Resend HTTPS** (`POST https://api.resend.com/emails`) so delivery shares the same egress path as OpenAI (port 443).
- Verify a sending domain in Resend (or use `onboarding@resend.dev` for smoke tests) before setting `EMAIL_FROM`.
- Mount a persistent volume at `/data` so publication memory survives restarts / Job pods.
- The official news API requires `POST` for listings and `GET /api/news/detail?slug=...` for article HTML (both on `api.alphasignal.ai`).
- Public `https://alphasignal.ai/news/...` pages may return `403` from datacenter IPs; the agent uses the detail API instead.
- Inject secrets via environment variables, Sealed Secrets, or a secrets manager; never bake them into the image.
- LangSmith traces are available when `LANGCHAIN_API_KEY` is set.
- Summarization prompts are pulled from LangSmith at runtime; create the prompt in Prompt Hub before the first successful digest run.
- OpenAI calls use LangSmith's `wrap_openai` client wrapper so Monitoring shows **model name** and **token usage** (prompt/completion/total) on LLM runs. Pipeline steps still use `@traceable_step`; only runs that call OpenAI (non-skipped) appear in usage charts.
- Pin CronJob images to immutable tags (not `latest`) for deterministic ArgoCD syncs.

## Recent Changes

See [DEVELOPMENT.md](DEVELOPMENT.md) for the development log and changelog.

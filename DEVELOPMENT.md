# Development Log

## [2026-11-29 14:14] - BUGFIX

### Changes
- Made OpenAI summarizer temperature configurable via `OPENAI_TEMPERATURE` and optional in settings (`openai_temperature`).
- Removed hardcoded `temperature=0.3` from summarization calls; now temperature is only sent when explicitly configured.
- Added summarizer tests to verify:
  - no temperature is sent by default,
  - configured temperature is passed through.
- Updated `.env.example` and README environment variable docs for `OPENAI_TEMPERATURE`.

### Files Modified
- `backend/app/core/config.py`
- `backend/app/services/alphasignal/summarizer.py`
- `tests/backend/test_summarizer.py`
- `.env.example`
- `README.md`
- `DEVELOPMENT.md`

### Rationale
Some OpenAI models (including the one in your run) reject non-default temperatures. Making temperature optional prevents 400 failures while preserving flexibility for models that support tuning.

### Breaking Changes
None

### Next Steps
- If you keep using `gpt-6-luna`, leave `OPENAI_TEMPERATURE` unset in `.env`.

## [2026-11-29 13:43] - FEATURE

### Changes
- Added `APP_ENV` runtime setting (`dev`/`prod`, default `prod`) to central configuration.
- Updated Resend email sending to always include tags (`env`, `app`) and to prefix non-prod subjects with `[ENV]` (for example `[DEV]`).
- Added LangSmith run context helper so each run carries environment tags/metadata (`env:<value>`, `env`, and `trigger`) across nested traced steps.
- Wrapped job execution with the new LangSmith context in the one-shot runner.
- Extended tests for email payload tags, dev subject prefix behavior, and tracing context metadata/tags.
- Updated docs and environment template for `APP_ENV`.

### Files Modified
- `backend/app/core/config.py`
- `backend/app/services/alphasignal/email_sender.py`
- `backend/app/services/tracing.py`
- `backend/app/jobs/run_daily_alphasignal.py`
- `tests/backend/test_email_sender.py`
- `tests/backend/test_tracing.py`
- `.env.example`
- `README.md`
- `DEPLOYMENT.md`
- `DEVELOPMENT.md`

### Rationale
Differentiate local/dev runs from production in both outbound emails and LangSmith observability, while keeping production defaults unchanged.

### Breaking Changes
None

### Next Steps
- Set `APP_ENV=dev` in local `.env` and validate one local run appears in LangSmith with `env:dev` tags.

## [2026-11-28 12:52] - BUGFIX

### Changes
- Migrated AlphaSignal retrieval off the removed `api.alphasignal.ai` news/detail APIs onto the public archive HTML (`/archive?year=&month=`) and edition pages (`/email/<id>`)
- Added HTML archive parsing (`parse_archive_html`), `issue-mail` extraction (void-tag-safe depth tracking for `<br>`/`<img>`), and `/email/<id>` URL helpers
- Extended newsletter parser to read `td[data-type=title|subtitle|body|label]` email-table markup and skip PRO upsell blocks
- Replaced `ALPHASIGNAL_NEWS_API_URL` / `ALPHASIGNAL_NEWS_DETAIL_API_URL` with `ALPHASIGNAL_ARCHIVE_URL`
- Cap unseen editions per run to `ALPHASIGNAL_ARCHIVE_LIMIT` (newest N) to avoid email floods after migration
- Wrapped AlphaSignal HTTP failures in clear `RuntimeError` messages (URL + status)
- Rewrote parser/client/agent tests against HTML fixtures under `tests/backend/fixtures/`

### Files Modified
- `backend/app/core/config.py`
- `backend/app/services/alphasignal/alphasignal_client.py`
- `backend/app/services/alphasignal/archive_parser.py`
- `backend/app/services/alphasignal/newsletter_parser.py`
- `backend/app/services/alphasignal/agent.py`
- `tests/backend/fixtures/archive_month.html`
- `tests/backend/fixtures/email_issue.html`
- `tests/backend/test_archive_parser.py`
- `tests/backend/test_alphasignal_client.py`
- `tests/backend/test_alphasignal_memory.py`
- `tests/backend/test_newsletter_parser.py`
- `README.md`
- `.env.example`
- `DEPLOYMENT.md`
- `.cursor/rules/project-context.mdc`
- `.cursor/rules/backend-services.mdc`
- `.cursor/skills/test-agent-locally/SKILL.md`
- `DEVELOPMENT.md`

### Rationale
`POST https://api.alphasignal.ai/api/news` now returns 404, so the CronJob crashed on every run. AlphaSignal rebuilt the site around a public newsletter archive at `/archive` with edition pages at `/email/<id>`, which restores one-digest-per-edition behaviour without the dead API.

### Breaking Changes
- `ALPHASIGNAL_NEWS_API_URL` and `ALPHASIGNAL_NEWS_DETAIL_API_URL` removed (ignored if still set)
- Edition URLs changed from `/news/...` to `/email/<id>`, so existing SQLite dedup rows will not match; set `ALPHASIGNAL_START_DATE` to the deploy date to avoid re-emailing older editions

### Next Steps
- Redeploy the CronJob image and set `ALPHASIGNAL_START_DATE` in the ConfigMap to the cutover date
- Confirm the first post-deploy run logs archive HTML fetches and exits 0

## [2026-09-17 21:14] - BUGFIX

### Changes
- Fixed `sanitize_json_payload()` so it only strips invalid markdown-style `\_` escapes and preserves valid JSON `\\_` (escaped backslash + underscore), which previously caused `JSONDecodeError: Invalid \escape` on detail API responses
- Updated `extract_article_html_from_detail_api()` to read the current detail API shape (`data.content.summary_html` + `data.content.html`) while keeping legacy `data.articleDetails` support
- Added regression tests for both sanitizer cases and the new content shape

### Files Modified
- `backend/app/services/alphasignal/archive_parser.py`
- `tests/backend/test_archive_parser.py`
- `tests/backend/test_alphasignal_client.py`
- `DEVELOPMENT.md`

### Rationale
AlphaSignal's detail API responses include valid `\\_` sequences inside article HTML and now nest HTML under `data.content` instead of `data.articleDetails`. The naive sanitizer and legacy extractor caused every eligible newsletter fetch to fail.

### Breaking Changes
None

### Next Steps
None

## [2026-08-06 20:20] - DOCS

### Changes
- Clarified in `DEPLOYMENT.md` that the CronJob runs the CI-built Docker image; Python is inside the container, not on cluster nodes

### Files Modified
- `DEPLOYMENT.md`

### Rationale
The architecture diagram showed only the `python -m ...` command, which could be read as requiring host Python instead of the published image.

### Breaking Changes
None

### Next Steps
None

## [2026-08-06 20:10] - REFACTOR

### Changes
- Converted the app from an always-on APScheduler + FastAPI process to a pure one-shot worker suitable for Kubernetes CronJob
- Deleted `backend/app/jobs/scheduler.py` and `backend/app/main.py` (`/health`, `/run-now`)
- Removed settings: `RUN_HOUR_UTC`, `RUN_MINUTE_UTC`, `RUN_ON_STARTUP`, `APP_HOST`, `APP_PORT`
- Hardened `run_daily_alphasignal.py` with `--trigger` argparse and richer summary logging (`processed` / `failed` counts)
- Dockerfile now runs the one-shot job as non-root user `app` (uid 1000) via `ENTRYPOINT` (so CronJob/Compose can append `--trigger`); dropped `EXPOSE 8000`
- Removed `fastapi`, `uvicorn`, and `apscheduler` from requirements
- `docker compose` is a one-shot runner (`docker compose run --rm ai-watch`)
- Added `DEPLOYMENT.md` with PVC, Sealed Secrets, CronJob, and ArgoCD Application guidance (manifests not committed)
- Recreated `.env.example`; updated README, project-context rule, and test-agent-locally skill

### Files Modified
- `backend/app/jobs/scheduler.py` (deleted)
- `backend/app/main.py` (deleted)
- `backend/app/core/config.py`
- `backend/app/jobs/run_daily_alphasignal.py`
- `backend/requirements.txt`
- `Dockerfile`
- `docker-compose.yml`
- `tests/backend/test_alphasignal_memory.py`
- `DEPLOYMENT.md` (new)
- `.env.example` (new)
- `README.md`
- `DEVELOPMENT.md`
- `.cursor/rules/project-context.mdc`
- `.cursor/skills/test-agent-locally/SKILL.md`

### Rationale
Scheduling belongs to the cluster (CronJob + ArgoCD). Keeping an internal APScheduler and HTTP API forced a long-lived Deployment, PVC concurrency complexity, and unused deps. Dedup against SQLite already existed; each launch now fetches news, compares to `seen_publications`, emails only unseen editions, and exits.

### Breaking Changes
- Docker `CMD` no longer starts a health API on port 8000
- `POST /run-now` and `GET /health` are gone; use `kubectl create job --from=cronjob/...` or the CLI
- Env vars `RUN_HOUR_UTC`, `RUN_MINUTE_UTC`, `RUN_ON_STARTUP`, `APP_HOST`, `APP_PORT` are ignored
- `fastapi` / `uvicorn` / `apscheduler` are no longer installed

### Next Steps
- Tag and publish a new image, then follow `DEPLOYMENT.md` to wire CronJob + ArgoCD + Sealed Secrets
- Trigger a manual Job and confirm LangSmith traces show `trigger=cronjob`

## [2026-08-02 21:40] - REFACTOR

### Changes
- Replaced SMTP email delivery with Resend HTTPS API (`POST https://api.resend.com/emails` via httpx)
- Removed `SMTP_*` settings and the `IPv4SMTP` workaround; added required `RESEND_API_KEY`
- Renamed `SmtpEmailSender` → `ResendEmailSender` (`@traceable_step("resend_send_email")`)
- Updated tests, README, `.env.example`, and cursor rules/skills

### Files Modified
- `backend/app/core/config.py`
- `backend/app/services/alphasignal/email_sender.py`
- `backend/app/services/alphasignal/agent.py`
- `tests/backend/test_email_sender.py`
- `tests/backend/test_alphasignal_memory.py`
- `tests/backend/test_alphasignal_client.py`
- `tests/backend/test_summarizer.py`
- `tests/conftest.py`
- `.env.example`
- `README.md`
- `DEVELOPMENT.md`
- `.cursor/rules/project-context.mdc`
- `.cursor/rules/python-agent-standards.mdc`
- `.cursor/skills/test-agent-locally/SKILL.md`

### Rationale
TCP 587 times out on Hetzner while HTTPS works. Resend uses port 443 (same egress path as OpenAI), avoiding fragile SMTP/firewall workarounds for a single digest agent.

### Breaking Changes
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, and `SMTP_USE_TLS` are no longer read
- `RESEND_API_KEY` is now required; `EMAIL_FROM` must be a Resend-verified sender

### Next Steps
- Set `RESEND_API_KEY` / verified `EMAIL_FROM` / `EMAIL_TO` in deploy secrets and remove obsolete `SMTP_*` vars
- Build/push a new image and confirm `POST /run-now` delivers via Resend

## [2026-08-02 21:20] - BUGFIX

### Changes
- SMTP client now connects over IPv4 only via `IPv4SMTP` (`socket.AF_INET` in `getaddrinfo` / `_get_socket`)
- Avoids `OSError: [Errno 101] Network is unreachable` when the resolver prefers AAAA for `smtp.gmail.com` but the pod/node has no IPv6 route
- Added unit tests for IPv4 socket selection and `SmtpEmailSender` wiring

### Files Modified
- `backend/app/services/alphasignal/email_sender.py`
- `tests/backend/test_email_sender.py`
- `README.md`
- `DEVELOPMENT.md`

### Rationale
k3s pods were failing at `smtplib.SMTP(smtp.gmail.com, 587)` because `socket.create_connection` tried IPv6 first. Auth/password was never reached. Forcing A-record/IPv4 connect keeps STARTTLS hostname verification intact via the SMTP host string.

### Breaking Changes
None

### Next Steps
- Build/push a new image tag and bump it in the deploy repo `overlays/prod/kustomization.yaml` (not in this repo)
- Rotate the Gmail app password (no spaces in the secret) and confirm IPv4 SMTP connect before `/run-now`

## [2026-08-02 20:50] - BUGFIX

### Changes
- Prefer the official news API `slug` field when building `/news/...` article URLs and detail API queries
- Fall back to title-derived slug generation only when `slug` is missing from an API row
- Added unit tests covering API slug preference (including long titles that previously mid-word truncated at 70 chars) and title-slug fallback

### Files Modified
- `backend/app/services/alphasignal/archive_parser.py`
- `tests/backend/test_archive_parser.py`
- `README.md`
- `DEVELOPMENT.md`

### Rationale
Title-based 70-character truncation produced wrong slugs (e.g. mid-word cuts, or shorter than AlphaSignal's real slug), causing `GET /api/news/detail?slug=...` to 404 for longer article titles. The listing API already returns the canonical `slug`.

### Breaking Changes
None for already-seen rows; newly processed articles use the API slug in `publication_url` / dedup keys. Failed editions that were never marked seen will retry with the correct slug on the next run.

### Next Steps
- Rebuild/restart Docker and trigger a run (`POST /run-now` or `RUN_ON_STARTUP=true`) to process the previously failed Google/NVIDIA editions

## [2026-06-01 16:00] - CONFIG

### Changes
- Pinned GitHub Actions in the publish workflow to immutable commit SHAs (`actions/checkout` v4.3.1, `docker/setup-buildx-action` v3.12.0, `docker/login-action` v3.7.0, `docker/build-push-action` v6.19.2) with trailing version comments
- Added Dependabot `github-actions` updates (weekly) to propose SHA bumps safely

### Files Modified
- `.github/workflows/publish-docker-image.yml`
- `.github/dependabot.yml`
- `README.md`
- `DEVELOPMENT.md`

### Rationale
Supply-chain hardening: floating `@v4`/`@v3`/`@v6` tags can resolve to new action code without a repo change; SHA pinning fixes what runs in CI until an intentional update.

### Breaking Changes
None

### Next Steps
- Push a test tag and confirm the publish workflow still succeeds on GitHub Actions

## [2026-06-01 14:00] - CONFIG

### Changes
- Set `persist-credentials: false` on the publish workflow checkout step so `GITHUB_TOKEN` is not written into the workspace for later steps or artifacts

### Files Modified
- `.github/workflows/publish-docker-image.yml`
- `DEVELOPMENT.md`

### Rationale
Prevents accidental credential leakage when the job only needs a read-only clone and uses Docker Hub secrets separately for push.

### Breaking Changes
None

### Next Steps
None

## [2026-06-01 12:00] - BUGFIX

### Changes
- Fixed `test_agent_processes_only_unseen_entries_when_mixed` to resolve seen/unseen archive entries by exact URL equality instead of substring matching (`"seen" in entry.url` also matched `/newsletter/unseen`)

### Files Modified
- `tests/backend/test_alphasignal_memory.py`

### Rationale
Substring lookup could pre-mark the wrong publication and make the mixed seen/unseen agent test flaky or incorrect.

### Breaking Changes
None

### Next Steps
None

## [2026-05-31 23:45] - CONFIG

### Changes
- Added a GitHub Actions workflow to build the self-contained Docker image from the root `Dockerfile`
- Configured Docker Hub login with repository secrets and tag-only publishing, using the Git tag as the Docker image tag
- Documented the required Docker Hub secrets and optional repository variable in the README

### Files Modified
- `.github/workflows/publish-docker-image.yml`
- `README.md`
- `DEVELOPMENT.md`

### Rationale
Automating Docker Hub publishing removes the manual image build/push step and makes production deployments reproducible from GitHub Actions.

### Breaking Changes
None

### Next Steps
- Add `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN` in GitHub repository secrets before pushing a release tag
- Optionally set `DOCKERHUB_REPOSITORY` if the Docker Hub repository should not be named `ai-watch`

## [2026-05-30 23:40] - FEATURE

### Changes
- Added a `trigger` input to `AlphaSignalAgent.run()` so the top-level LangSmith trace shows why a run started
- Propagated explicit trigger labels from CLI (`cli`), APScheduler (`scheduler`), startup runs (`startup`), and the manual API endpoint (`manual_api`)
- Added a focused test for trigger propagation through `run_alphasignal_agent()`
- Documented LangSmith trace trigger labels in the README

### Files Modified
- `backend/app/services/alphasignal/agent.py`
- `backend/app/jobs/run_daily_alphasignal.py`
- `backend/app/jobs/scheduler.py`
- `backend/app/main.py`
- `tests/backend/test_alphasignal_memory.py`
- `README.md`
- `DEVELOPMENT.md`

### Rationale
LangSmith showed an empty input section for `alphasignal_agent_run` because the traced method had no business arguments. Passing a small trigger label makes traces clearer without exposing secrets or large newsletter payloads.

### Breaking Changes
None

### Next Steps
- Trigger one run from each entrypoint and confirm the LangSmith `Input` panel shows the expected `trigger` value

## [2026-05-30 23:15] - FEATURE

### Changes
- Moved AlphaSignal summarizer system/user prompts from hardcoded `SYSTEM_PROMPT` to LangSmith Prompt Hub
- Added `langsmith_summarizer_prompt` setting (`LANGSMITH_SUMMARIZER_PROMPT`, default `alphasignal-newsletter-summarizer:prod`)
- `NewsletterSummarizer` pulls a `ChatPromptTemplate` via `langsmith.Client.pull_prompt`, formats `{newsletter_payload}`, and converts messages for OpenAI
- Added `langchain-core` dependency for LangSmith prompt deserialization
- Restored `.env.example` with placeholder secrets and new LangSmith prompt variable
- Extended summarizer tests to mock LangSmith client and verify prompt id + message formatting

### Files Modified
- `backend/app/core/config.py`
- `backend/app/services/alphasignal/summarizer.py`
- `backend/requirements.txt`
- `tests/backend/test_summarizer.py`
- `.env.example`
- `README.md`
- `DEVELOPMENT.md`

### Rationale
User requested managing the summarization prompt in LangSmith and loading it at runtime so prompt edits do not require code deploys.

### Breaking Changes
- Requires `LANGCHAIN_API_KEY` and an existing LangSmith prompt matching `LANGSMITH_SUMMARIZER_PROMPT` before summarization succeeds (no in-code fallback).

### Next Steps
- Push `alphasignal-newsletter-summarizer` to LangSmith and tag `prod` (or adjust env to match your prompt name)
- Run agent once to verify `pull_prompt` and OpenAI summary in LangSmith traces

## [2026-05-30 22:30] - CONFIG

### Changes
- Added four Cursor rules for persistent AI guidance across sessions
- Added two project-level Cursor skills for common development workflows

### Files Modified
- `.cursor/rules/project-context.mdc` — always-on project overview and architecture
- `.cursor/rules/python-agent-standards.mdc` — Python coding standards (applies to `**/*.py`)
- `.cursor/rules/backend-services.mdc` — service layer patterns (applies to `backend/app/services/**/*.py`)
- `.cursor/rules/documentation-workflow.mdc` — mandatory doc update checklist (always-on)
- `.cursor/skills/add-agent-service/SKILL.md` — how to extend the agent with a new service
- `.cursor/skills/test-agent-locally/SKILL.md` — how to run and debug the agent locally

### Rationale
Keeps every future AI session aware of the project architecture, coding conventions, and documentation obligations without requiring the user to re-explain context. Skills codify the two most common developer workflows.

### Breaking Changes
None

### Next Steps
- Validate parsers against live AlphaSignal content once API keys are configured
- Push image to Docker Hub

## [2026-05-30 22:15] - FEATURE

### Changes
- Implemented greenfield AlphaSignal news agent with daily internal scheduler
- Added Tavily-based archive and newsletter retrieval
- Added archive parser for publication title, URL, and datetime deduplication
- Added newsletter parser for highlight titles, detailed summaries/resumes, and detail links
- Added SQLite persistent memory to skip already-processed publications
- Added OpenAI summarization and SMTP email delivery
- Added LangSmith tracing hooks for observability
- Added Docker image, docker-compose, health API, and environment configuration
- Added unit tests for parsers, memory, and agent workflow

### Files Modified
- `backend/app/core/config.py`
- `backend/app/main.py`
- `backend/app/db/database.py`
- `backend/app/models/seen_publication.py`
- `backend/app/jobs/scheduler.py`
- `backend/app/jobs/run_daily_alphasignal.py`
- `backend/app/services/tracing.py`
- `backend/app/services/alphasignal/tavily_client.py`
- `backend/app/services/alphasignal/archive_parser.py`
- `backend/app/services/alphasignal/newsletter_parser.py`
- `backend/app/services/alphasignal/memory.py`
- `backend/app/services/alphasignal/summarizer.py`
- `backend/app/services/alphasignal/email_sender.py`
- `backend/app/services/alphasignal/agent.py`
- `shared/schemas/alphasignal.py`
- `backend/requirements.txt`
- `Dockerfile`
- `docker-compose.yml`
- `.dockerignore`
- `.env.example`
- `.gitignore`
- `pytest.ini`
- `tests/conftest.py`
- `tests/backend/test_archive_parser.py`
- `tests/backend/test_newsletter_parser.py`
- `tests/backend/test_alphasignal_memory.py`
- `README.md`
- `DEVELOPMENT.md`

### Rationale
User requested a self-contained Docker-deployable agent that scans AlphaSignal daily, uses Tavily for web retrieval, OpenAI for summaries, LangSmith for tracing, SMTP for email alerts, and persistent memory to email only on new publications.

### Breaking Changes
None (initial implementation)

### Next Steps
- Validate parsers against live AlphaSignal HTML if Tavily output differs from fixtures
- Add optional Streamlit dashboard for run history
- Add retry/backoff for transient Tavily or SMTP failures
- Push image to Docker Hub and configure production secrets/volume

## [2026-05-30 20:35] - BUGFIX

### Changes
- Switched archive retrieval from the client-rendered `/archive` page to AlphaSignal's JSON API (`/api/archive`)
- Added JSON archive parsing with `/email/{campaign_id}` canonical publication URLs
- Resolved newsletter fetches to `/api/archive/{campaign_id}` and unwrap embedded newsletter HTML from API JSON
- Added `ALPHASIGNAL_BASE_URL` and `ALPHASIGNAL_ARCHIVE_API_URL` settings plus `.env.example`

### Files Modified
- `backend/app/services/alphasignal/archive_parser.py`
- `backend/app/services/alphasignal/tavily_client.py`
- `backend/app/services/alphasignal/agent.py`
- `backend/app/core/config.py`
- `tests/backend/test_archive_parser.py`
- `tests/backend/test_alphasignal_memory.py`
- `.env.example`
- `README.md`

### Rationale
Tavily extract returned zero results for the AlphaSignal archive HTML page because it is a JavaScript SPA shell. The public JSON API returns structured publication metadata that Tavily can extract reliably.

### Breaking Changes
None for existing SQLite memory; publication URLs now use `/email/{campaign_id}` instead of legacy `/newsletter/{slug}` paths for newly parsed entries.

### Next Steps
- Rebuild and restart Docker (`docker compose up --build`) to pick up the fix

## [2026-05-30 20:45] - BUGFIX

### Changes
- Fetch AlphaSignal archive and newsletter JSON via direct `httpx` calls instead of Tavily extract
- Added `sanitize_tavily_json()` to undo Tavily markdown escaping (`\_`) when JSON payloads are parsed
- Updated agent tests to mock `fetch_archive_listing()` and `fetch_newsletter_content()`
- Promoted `httpx` from test-only to runtime dependency

### Files Modified
- `backend/app/services/alphasignal/tavily_client.py`
- `backend/app/services/alphasignal/agent.py`
- `backend/app/services/alphasignal/archive_parser.py`
- `backend/requirements.txt`
- `tests/backend/test_alphasignal_memory.py`
- `README.md`

### Rationale
Tavily extract returned JSON with invalid markdown escapes (e.g. `total\_records`), causing `json.loads` to fail and the archive parser to report zero entries even after switching to the API URL.

### Breaking Changes
None

### Next Steps
- Rebuild Docker and confirm `Parsed 10 archive entries from API JSON` in logs

## [2026-05-30 22:55] - BUGFIX

### Changes
- Wrapped the OpenAI SDK client with LangSmith `wrap_openai` in `NewsletterSummarizer` so LLM runs record model and token usage in LangSmith Monitoring
- Added unit tests for client wrapping, configured model passthrough, and empty-response handling

### Files Modified
- `backend/app/services/alphasignal/summarizer.py`
- `tests/backend/test_summarizer.py`
- `README.md`

### Rationale
Generic `@traceable` steps logged pipeline activity but not LLM usage metadata; LangSmith Monitoring requires provider-instrumented OpenAI calls to populate token and model metrics.

### Breaking Changes
None

### Next Steps
- Trigger a non-skipped agent run and confirm the LangSmith trace shows an LLM child run with `usage_metadata` and `OPENAI_MODEL`

## [2026-05-30 23:15] - REFACTOR

### Changes
- Removed Tavily dependency and `TAVILY_API_KEY` configuration
- Replaced `AlphaSignalTavilyClient` / `tavily_client.py` with `AlphaSignalClient` / `alphasignal_client.py` (direct `httpx` only)
- Renamed `sanitize_tavily_json()` to `sanitize_json_payload()` in archive parser
- Updated agent constructor injection from `tavily_client` to `alphasignal_client`
- Newsletter fetch now requires a resolvable `/email/{campaign_id}` URL; raises `ValueError` otherwise
- Updated tests, README, `.env.example`, and cursor rules to reflect direct API retrieval

### Files Modified
- `backend/app/services/alphasignal/alphasignal_client.py` (new)
- `backend/app/services/alphasignal/tavily_client.py` (removed)
- `backend/app/services/alphasignal/agent.py`
- `backend/app/services/alphasignal/archive_parser.py`
- `backend/app/services/alphasignal/newsletter_parser.py`
- `backend/app/core/config.py`
- `backend/requirements.txt`
- `tests/conftest.py`
- `tests/backend/test_summarizer.py`
- `tests/backend/test_alphasignal_memory.py`
- `.env.example`
- `README.md`
- `.cursor/rules/project-context.mdc`
- `.cursor/rules/backend-services.mdc`
- `.cursor/rules/python-agent-standards.mdc`

### Rationale
The daily agent path already used AlphaSignal JSON APIs via `httpx`; Tavily was unused fallback code, an extra paid dependency, and misleading naming/documentation.

### Breaking Changes
- `TAVILY_API_KEY` is no longer read; remove it from `.env` and deployment secrets.
- Code injecting `tavily_client=` must use `alphasignal_client=` instead.

### Next Steps
- Remove `TAVILY_API_KEY` from local `.env` and any deployment secret stores
- Rebuild Docker image after `pip install` without `tavily-python`

## [2026-05-31 23:45] - FEATURE

### Changes
- Added `ALPHASIGNAL_START_DATE` and `ALPHASIGNAL_ARCHIVE_LIMIT` settings for optional backfill cutoff and archive pagination page size
- Extended `AlphaSignalClient.fetch_archive_listing()` to paginate archive API pages when a start date is configured
- Added `PublicationMemory.find_unseen_since()` to return all eligible unseen editions oldest-first
- Refactored `AlphaSignalAgent.run()` to process every eligible unseen newsletter per run with partial-failure tolerance
- Extended `RunResult` with batch fields (`processed_count`, `publication_urls`, `email_sent_count`, failure counts/URLs) while keeping existing single-edition fields
- Added/updated unit tests for memory filtering, multi-edition runs, start-date cutoff, mixed seen/unseen, and partial failure
- Updated README and created `.env.example` with the new environment variables

### Files Modified
- `backend/app/core/config.py`
- `backend/app/services/alphasignal/alphasignal_client.py`
- `backend/app/services/alphasignal/memory.py`
- `backend/app/services/alphasignal/agent.py`
- `shared/schemas/alphasignal.py`
- `tests/backend/test_alphasignal_memory.py`
- `.env.example`
- `README.md`

### Rationale
The agent previously processed only the newest unseen newsletter per run. Batch processing with an optional start date supports daily catch-up (multiple emails per run) and controlled backfills without touching the existing dedup key format.

### Breaking Changes
None

### Next Steps
- Set `ALPHASIGNAL_START_DATE` in `.env` for initial backfill, then leave unset or adjust as needed
- Rebuild Docker and verify multi-edition runs in logs and LangSmith traces

## [2026-05-31 12:00] - BUGFIX

### Changes
- Fixed archive API pagination to build all page URLs from `ALPHASIGNAL_ARCHIVE_API_URL` instead of reconstructing from `ALPHASIGNAL_BASE_URL`
- Page 1 and subsequent backfill pages now share the same host, path, `limit`, and any other query parameters
- Added unit tests for `_build_archive_api_url`

### Files Modified
- `backend/app/services/alphasignal/alphasignal_client.py`
- `tests/backend/test_alphasignal_client.py`
- `README.md`

### Rationale
Page 1 used the configured archive API URL while page 2+ ignored it and rebuilt URLs from base URL and `ALPHASIGNAL_ARCHIVE_LIMIT`, causing mismatched pagination when env vars were customized.

### Breaking Changes
None

### Next Steps
None

## [2026-06-05 22:05] - FEATURE

### Changes
- Added optional Browserbase-backed AlphaSignal retrieval for production VPS deployments (Hetzner/Dokploy)
- Introduced `ALPHASIGNAL_FETCH_MODE` with `direct`, `browserbase`, and `auto` modes
- Added Browserbase configuration settings (`BROWSERBASE_API_KEY`, `BROWSERBASE_PROJECT_ID`, region, proxy, session timeout)
- Created `BrowserbaseFetcher` using Browserbase SDK + Playwright CDP to fetch AlphaSignal API URLs inside hosted Chromium sessions
- Routed archive and newsletter fetches through a shared `_fetch_url` helper with browser-like direct HTTP headers
- Added unit tests for fetch mode routing, auto 403 fallback, and Browserbase configuration errors
- Documented Browserbase env vars and Dokploy deployment guidance in README and `.env.example`

### Files Modified
- `backend/app/core/config.py`
- `backend/requirements.txt`
- `backend/app/services/alphasignal/browserbase_fetcher.py`
- `backend/app/services/alphasignal/alphasignal_client.py`
- `tests/backend/test_alphasignal_fetch_modes.py`
- `.env.example`
- `README.md`

### Rationale
AlphaSignal returns `403 Forbidden` when called directly from Hetzner datacenter IPs. Browserbase-hosted browser sessions avoid that block while keeping the existing parser, dedup, summarizer, and email pipeline unchanged.

### Breaking Changes
None

### Next Steps
- Publish a new Docker image tag and set `ALPHASIGNAL_FETCH_MODE=browserbase` in Dokploy
- Verify a manual `POST /run-now` succeeds and LangSmith traces show Browserbase fetch steps

## [2026-06-05 22:30] - BUGFIX

### Changes
- Added AlphaSignal 404 fallbacks from private JSON API calls to public rendered HTML pages
- Added Browserbase page-content retrieval for archive/newsletter fallback paths
- Preserved existing behavior for 403 and non-404 errors so real access/configuration failures still surface
- Added tests for Browserbase archive and newsletter API 404 fallbacks
- Updated README deployment notes and test coverage description

### Files Modified
- `backend/app/services/alphasignal/browserbase_fetcher.py`
- `backend/app/services/alphasignal/alphasignal_client.py`
- `tests/backend/test_alphasignal_fetch_modes.py`
- `README.md`
- `DEVELOPMENT.md`

### Rationale
AlphaSignal returned `404 Not Found` for the configured private archive API path in production on Hetzner. Falling back to public page HTML lets the existing parsers continue processing newsletters when AlphaSignal changes or hides JSON API routes.

### Breaking Changes
None

### Next Steps
- Rebuild and redeploy the Docker image, then trigger `POST /run-now` to verify the fallback in production logs

## [2026-06-05 22:50] - BUGFIX

### Changes
- Migrated archive listing to AlphaSignal's official news API (`POST https://api.alphasignal.ai/api/news`) with `sort=latest` and `timeframe=latest`
- Added `ALPHASIGNAL_NEWS_API_URL` and changed default `ALPHASIGNAL_ARCHIVE_URL` to `https://alphasignal.ai/`
- Generate official article URLs as `/news/{slug}` (70-character title slug) and parse `publish_time` from API rows
- Fetch article content from public `/news/...` pages by extracting serialized `articleDetails.html_text` and `summary_html`
- Added Browserbase POST support for the official news API; legacy `/api/archive` GET and homepage HTML remain as fallbacks
- Extended archive parser with slug helpers, official news row parsing, and Next.js article HTML extraction
- Updated unit tests for official API listing, slug generation, article page parsing, and fetch mode routing

### Files Modified
- `backend/app/core/config.py`
- `backend/app/services/alphasignal/archive_parser.py`
- `backend/app/services/alphasignal/alphasignal_client.py`
- `backend/app/services/alphasignal/browserbase_fetcher.py`
- `tests/backend/test_alphasignal_fetch_modes.py`
- `tests/backend/test_alphasignal_client.py`
- `tests/backend/test_archive_parser.py`
- `.env.example`
- `README.md`
- `DEVELOPMENT.md`

### Rationale
AlphaSignal removed the old `/api/archive` and `/archive` newsletter paths and replaced them with a news grid on `https://alphasignal.ai/` backed by `POST /api/news`. The Hetzner deployment failed with Browserbase 404 on the legacy archive URL; adapting to the official API restores reliable listing and article retrieval on production VPS hosts.

### Breaking Changes
None (legacy archive/email URLs still work as fallbacks for existing SQLite entries)

### Next Steps
- Rebuild and redeploy the Docker image on Hetzner/Dokploy
- Keep `ALPHASIGNAL_FETCH_MODE=browserbase` (or `auto`) and verify `POST /run-now` logs show official news API + `/news/...` fetches

## [2026-06-05 23:30] - REFACTOR

### Changes
- Removed Browserbase integration (`browserbase_fetcher.py`, Playwright dependency, fetch-mode routing)
- Removed legacy AlphaSignal paths: `/api/archive` listing, `/api/archive/{id}` newsletter API, `/email/{id}` URLs, and homepage HTML archive scraping
- Simplified `AlphaSignalClient` to direct `httpx` only: POST official news API for listings, GET `/news/...` for article HTML
- Simplified `archive_parser` to official news API JSON and article page extraction only
- Removed env vars: `ALPHASIGNAL_FETCH_MODE`, `ALPHASIGNAL_ARCHIVE_URL`, `ALPHASIGNAL_ARCHIVE_API_URL`, all `BROWSERBASE_*`
- Deleted `tests/backend/test_alphasignal_fetch_modes.py`; updated client, parser, and agent tests for official API fixtures

### Files Modified
- `backend/app/core/config.py`
- `backend/requirements.txt`
- `backend/app/services/alphasignal/alphasignal_client.py`
- `backend/app/services/alphasignal/archive_parser.py`
- `tests/backend/test_alphasignal_client.py`
- `tests/backend/test_archive_parser.py`
- `tests/backend/test_alphasignal_memory.py`
- `tests/backend/test_summarizer.py`
- `.env.example`
- `README.md`
- `.cursor/rules/project-context.mdc`

### Files Deleted
- `backend/app/services/alphasignal/browserbase_fetcher.py`
- `tests/backend/test_alphasignal_fetch_modes.py`

### Rationale
AlphaSignal's official news API and `/news/...` pages are the only supported production path. Legacy fallbacks and Browserbase added complexity without fixing the Hetzner 404 (which was caused by a removed endpoint). A single direct httpx path is simpler to deploy and debug on Hetzner.

### Breaking Changes
- Removed env vars: `ALPHASIGNAL_FETCH_MODE`, `ALPHASIGNAL_ARCHIVE_URL`, `ALPHASIGNAL_ARCHIVE_API_URL`, `BROWSERBASE_*`
- Non-`/news/` article URLs raise `ValueError` instead of attempting legacy fetches

### Next Steps
- Rebuild and redeploy Docker image on Hetzner/Dokploy
- Remove obsolete Browserbase and legacy env vars from server configuration
- Verify `POST /run-now` logs show news API POST and `/news/...` fetches only

## [2026-08-02 20:23] - CONFIG

### Changes
- Added production-oriented `.env.example` aligned with `backend/app/core/config.py`
- Documented Docker defaults: `/data` SQLite path, `RUN_ON_STARTUP=false`, Prompt Hub `:prod` tag
- Included `ALPHASIGNAL_NEWS_DETAIL_API_URL` and placeholder guidance for required secrets

### Files Modified
- `.env.example`
- `README.md`
- `DEVELOPMENT.md`

### Rationale
Production deploys need a complete, secret-free template matching current settings (official news + detail APIs, LangSmith summarizer prompt, SMTP, scheduler).

### Breaking Changes
None

### Next Steps
- Copy `.env.example` to server secrets / Dokploy env and fill `CHANGE_ME` values
- Confirm persistent volume is mounted at `/data`

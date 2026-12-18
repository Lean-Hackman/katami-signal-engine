# Katami Signal

A small public-record research engine: SEC Form 4 XML and Federal Register JSON → deterministic filters → optional Codex context → Postgres → cached public pages.

## Run locally

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python worker.py --init
.venv/bin/python worker.py --source federal_register --limit 40
.venv/bin/python server.py
```

Open http://localhost:8000. No database account is needed locally: SQLite is used when `DATABASE_URL` is absent. Set environment variables in your shell (the worker does not automatically load `.env`). Never commit credentials.

## Modules

- `engine/ingest.py`: SEC current ownership feed, ownership XML parser, Federal Register API. Throttles SEC requests and retries transient failures.
- `engine/models.py`: deterministic gates, strict output schema, verbatim quote validation.
- `engine/db.py` + `sql/schema.sql`: Postgres storage and local SQLite adapter; idempotent inserts and processing ledger.
- `engine/enrich.py`: account-authenticated `codex exec` adapter, isolated temporary working directory, ignored user configuration, read-only sandbox, schema output, timeout.
- `worker.py`: ingestion orchestration, Postgres advisory lock, durable daily/monthly attempt quotas.
- `api/index.py`: read-only archive search, source statistics, directories, and document endpoints with five-minute edge caching.
- `assets/home.js`: small overview linking into two independent research desks.
- `pages/filings.html`, `pages/policy.html`, `assets/research.js`: separate page groups, source-scoped navigation, database search, directory browsing, cursor pagination, and standalone document pages.
- `backfill.py`: resumable historical acquisition by publication day, without inference calls.

## Postgres and cron

Set `DATABASE_URL` and `EDGAR_IDENTITY="Your Name contact@example.com"`. Run `worker.py --init`, then `worker.py --limit 100`. Schema initialization is idempotent. Production uses Neon with TLS. For stronger credential isolation, give the frontend a separate Postgres role with SELECT-only access; the API also opens read-only transactions.

Add GitHub repository secrets `DATABASE_URL` and `EDGAR_IDENTITY`. For workers, use Neon's **direct/unpooled** connection so session advisory locks remain attached to one server session. Local workers prefer `DATABASE_URL_UNPOOLED` when present; frontend reads use the pooled `DATABASE_URL` in read-only transactions.

`.github/workflows/ingest.yml` runs on standard Ubuntu runners through the weekday US filing window. It requests up to 1,000 new records per source, scans up to 1,000 current SEC feed entries, and bounds each source to 240 seconds. Scheduled workflows can be delayed. Source-specific pages show the latest run status and earliest stored date. No inference is exposed to website visitors.

`.github/workflows/backfill.yml` runs nightly with separate budgets of 300 new SEC filings and 1,000 policy documents. It starts with a 30-day lookback and saves a next-day checkpoint per source. Mid-day interruption repeats that day on the next run; unique source identifiers prevent duplicates. Use manual workflow input `days` or repository variable `ARCHIVE_LOOKBACK_DAYS` to extend history (up to 3,650 days), within available storage and compute allowances. SEC uses daily master indexes plus original ownership XML from submissions. Policy follows source-provided pagination URLs within a publication day. This grows coverage over multiple runs; it does not claim a complete historical archive. A policy day is bounded to 10,000 records; unusually larger days need a deeper import before claiming completeness.

```sh
.venv/bin/python backfill.py --source sec --days 30 --limit 300
.venv/bin/python backfill.py --source federal_register --days 30 --limit 1000
```

The former single combined scroll feed is replaced by:

- `/filings`, `/filings/purchases`, `/filings/sales`, `/filings/archive`
- `/filings/companies`, `/filings/company/{ticker}`, `/filings/documents/{accession}`
- `/policy`, `/policy/rules`, `/policy/proposals`, `/policy/notices`, `/policy/archive`
- `/policy/agencies`, `/policy/agency/{slug}`, `/policy/documents/{document_number}`

Older `/filings/{ticker}` and `/policy/{agency}` links still open the corresponding scoped histories. There are no source-switching tabs or shared infinite feed on the new desks.

## Codex enrichment

Install the official Codex CLI and sign in normally on a trusted machine. Confirm `codex login status`. Then:

```sh
.venv/bin/python scripts/codex_health.py
ENRICHMENT_ENABLED=true MAX_ENRICHMENTS_PER_RUN=3 .venv/bin/python worker.py --enrich-only
```

The worker starts a fresh ephemeral session in a temporary working directory, ignores the user config file, disables shell, web search and subagent tools, and supplies the public document and a narrow extraction instruction. It does not resume or copy conversation history. A fresh thread and `--ignore-user-config` alone are not a complete profile-isolation boundary: hosted automation should use a dedicated `CODEX_HOME` and login, without personal global instruction files or skills. The subprocess environment excludes database, GitHub, AWS, and deployment credentials. `CODEX_BIN` optionally selects an installed CLI executable. Authentication failures, account limits, timeouts, and validation failures produce safe error categories without writing raw Codex diagnostics to public logs. A failed batch exits nonzero; authentication and usage-limit errors stop further invocations in the batch. No Codex credentials are provisioned to GitHub; authentication stays in the dedicated local profile.

Defaults: 20 attempts/day, 300/month, 3/run, 16k source characters, 120 seconds per invocation. Attempts are recorded before invoking the CLI. Failed outputs remain `failed` for inspection; no automatic retry loop. Quotas bound invocations rather than exact tokens. Shared account limits can pause enrichment while the public site continues serving stored records.

Do not treat OAuth tokens as API keys or commit/copy login files into the repo. The public repository has no Mac runner. Automatic enrichment is scheduled from the private `Lean-Hackman/katami-signal-worker` repository, with no checkout or external actions. It invokes a fixed local worker that verifies its installed source manifest; public source changes never automatically execute on the Mac. Anyone with write access to the private scheduler can change jobs running on the Mac, so keep that repository owner-only.

The worker and dedicated Codex profile live under `~/Library/Application Support/Katami Signal`; the GitHub runner lives at `~/Library/katami-signal-runner` to avoid spaces in generated shell-script paths. The LaunchAgent starts at user login. The Mac must be awake, signed in, and online; `caffeinate` inhibits idle sleep only during a batch. Scheduled jobs run every 30 minutes through the weekday filing window, subject to GitHub scheduling delays and the local attempt caps above. Ingestion continues on GitHub-hosted runners even when the Mac is unavailable.

Pause enrichment by setting `ENRICHMENT_ENABLED=false` in the private scheduler's repository variables, or run `./svc.sh stop` from `~/Library/katami-signal-runner`. Use `./svc.sh start` to resume the service. After reviewing and committing a worker change, run `python3 scripts/install_mac_worker.py` locally to install that committed snapshot; this preserves the dedicated login. `scripts/install_mac_runner.py` installs the private runner service without starting it. Keep credentials and runner registration files out of source control.

OpenAI's account-auth CI guidance: https://learn.chatgpt.com/docs/auth/ci-cd-auth.

## Cross-filing connections

Company pages include a cross-filing research section. The Mac worker computes candidates before inference: cluster buying means at least two distinct reporting-owner CIKs purchasing within seven calendar days across at least two filings; repeated buying means one owner buying on at least two dates across at least two filings within the last 30 calendar days. Issuer CIKs group records, rather than assuming tickers are permanent identities.

Version 1 uses direct, non-derivative P/A purchases with positive reported prices and a single reporting owner. It excludes disclosed plans, future transaction dates, and issuers with a stored amendment in the 90-day filing scan. Matching owner/date/security/shares/price rows are conservatively deduplicated. Ambiguous multi-owner and indirect ownership records remain browsable as filings. Each evidence packet is limited to eight filings; larger candidates are omitted, not partially summarized. The scan fails explicitly above 10,000 filings rather than silently reporting incomplete results. These rules favor precision over coverage and can miss legitimate activity.

Computed facts are available without AI. At most one connection analysis per worker run shares the existing 3/run, 20/day, 300/month attempt budget with individual-document enrichment. Identical evidence packets are not re-enriched; failures require review. AI receives bounded original source excerpts and computed facts, and published quotes must occur verbatim in a specific linked filing. Text matching verifies quotation presence, not the correctness of an interpretation. Old patterns are retired as the rolling window changes. No inference runs on page load.

## API

- `GET /api/feed?limit=40&offset=0`
- `GET /api/filings?q=owner&kind=purchases&after=2026-01-01&before=2026-12-31`
- `GET /api/filings/company/EXM`
- `GET /api/filings/documents/{accession}`
- `GET /api/filings/directory?q=company`
- `GET /api/filings/stats`
- `GET /api/policy?kind=Proposed%20Rule`
- `GET /api/policy/agency/energy-department`
- `GET /api/policy/documents/{document_number}`
- `GET /api/policy/directory`, `/api/policy/stats`
- `GET /api/metrics`

Search covers **all stored records** in the selected source or entity, including title, issuer, ticker, owners, footnotes, agency names, and policy abstract. Literal substring search is parameterized. It does not search the full original source XML or remote records not yet ingested. Limits are clamped to 100 rows; `next_cursor` enables stable date/ID or value/ID pagination without the old 10,000-row offset ceiling. Legacy offsets remain bounded. Directory cursors are entity identifiers. Invalid cursors, dates, types, and oversized queries return 400. Unconfigured production APIs return 503; new pages show an honest unavailable state rather than fictional fallback records.

Static allowlisting, caching, bounded queries, and worker quotas are implemented. The optional Vercel WAF rate-limit draft remains inactive; application request throttling is not enabled. Per-process counters would not reliably rate-limit serverless instances.

## Verify and deploy

```sh
.venv/bin/python -m unittest discover -s tests -v
npm run build
vercel deploy --project katami-industries-site --scope sosaas-projects
```

Static output is allowlisted in `scripts/build.mjs`; Python sources and credentials are not publicly served. `api/index.py` is a Vercel Python Function. Configure the server-side `DATABASE_URL` in Vercel before production deployment. The previous homepage is preserved in `legacy/` and excluded from deployment.

## Research limitations

Purchase values aggregate P/A non-derivative transactions per filing; reported sales use S/D. The SEC section currently covers Form 4/4-A, not all SEC form types. No price or return predictions, purchase-cluster inference, or company exposure mapping. Amendments and multiple reporting-owner filings may overlap. Policy directories group records by the primary mapped agency; all reported agency names remain visible on document pages. Federal Register notes are grounded only in retrieved abstracts. Exact quote matching checks evidence presence, not entailment. Model materiality scores are subjective and not trade recommendations. Historical coverage expands incrementally and must stay within the database storage allowance.

## Historical catch-up

The archive workflow now resumes toward a fixed `1994-01-01` publication-date floor, rather than adding only 300 SEC rows nightly. Manual dispatch starts collection immediately; nightly runs continue unfinished history for up to five hours each. Each batch handles up to 2,000 new records with a five-minute budget per source, alternating SEC and Federal Register. No inference runs during catch-up. The SEC fetcher remains throttled; full history takes multiple runs and older source formats or retrieval failures can require review.

Historical acquisition has its own concurrency group and database advisory lock, so it does not queue the regular weekday new-filing workflow behind a five-hour job. Inserts remain deduplicated. Source checkpoints record completed days; partial days are retried. Publication-date coverage is distinct from transaction dates, and an earliest stored date does not prove there are no gaps.

The default historical safety budget is **400 MiB of total database size**, checked before fetching days and every 25 new rows. This is a conservative operational cutoff, not a guarantee about all Neon project resources or billing. The importer pauses with saved checkpoints when reached; it does not upgrade storage. Set `ARCHIVE_MAX_DB_MIB` in repository variables only after checking available storage. To resume a storage-paused source after deliberately increasing the budget, run `backfill.py` once for that source with the new budget; the successful scan clears its pause marker. All-history collection will likely require storage beyond the free database allowance. The Mac is not used to store a second historical archive.

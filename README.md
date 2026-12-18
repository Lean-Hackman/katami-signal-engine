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
- `api/index.py`: read-only feed, ticker, agency, and metrics endpoints with five-minute edge cache headers.
- `assets/signal.js`: plain fetch frontend; source filters, local search, pagination, company/agency routes, evidence inspection.

## Postgres and cron

Set `DATABASE_URL` and `EDGAR_IDENTITY="Your Name contact@example.com"`. Run `worker.py --init`, then `worker.py --limit 100`. Schema initialization is idempotent. Production uses Neon with TLS. For stronger credential isolation, give the frontend a separate Postgres role with SELECT-only access; the API also opens read-only transactions.

Add GitHub repository secrets `DATABASE_URL` and `EDGAR_IDENTITY`. `.github/workflows/ingest.yml` runs on standard Ubuntu runners, weekdays through the US filing window. Scheduled workflows can be delayed; inspect `/architecture` for source run outcomes. A busy feed can exceed the bounded 300-filing window, so this MVP is not a complete historical archive. Failed XML retrieval marks the source run failed; rerun ingestion to recover within the source window. No inference is exposed to website visitors.

## Codex enrichment

Install the official Codex CLI and sign in normally on a trusted machine. Confirm `codex login status`. Then:

```sh
ENRICHMENT_ENABLED=true MAX_ENRICHMENTS_PER_RUN=3 .venv/bin/python worker.py --enrich-only
```

Defaults: 20 attempts/day, 300/month, 3/run, 16k source characters, 120 seconds per invocation. Attempts are recorded before invoking the CLI. Failed outputs remain `failed` for inspection; no automatic retry loop. Quotas bound invocations rather than exact tokens. Shared account limits can pause enrichment while the public site continues serving stored records.

Do not treat OAuth tokens as API keys or commit/copy login files into the repo. The optional manually triggered `enrich.yml` can run only in a private repository with `ENABLE_CODEX_RUNNER=true` and a trusted runner labeled `signal-enrichment`. It cannot execute in this public repository. Never expose a personal self-hosted runner to untrusted PR workflows. Configure its Python environment before use. Hosted GitHub ingestion works independently of this runner. Account-authenticated enrichment is verified locally but is not yet automatically scheduled. OpenAI's account-auth CI guide requires trusted private automation, a persistent refreshed auth cache, and a separate serialized credential stream: https://learn.chatgpt.com/docs/auth/ci-cd-auth.

## API

- `GET /api/feed?limit=40&offset=0`
- `GET /api/filings/EXM`
- `GET /api/policy/energy-department`
- `GET /api/metrics`

Limits are clamped to 100 rows, offsets to 10,000, and filter values are validated. SQL uses parameters. Unconfigured production APIs return 503; the frontend labels illustrative fallback records. Caching and bounded queries are implemented. Global request rate limiting must be configured at the hosting layer; per-process counters would not reliably rate-limit serverless instances.

## Verify and deploy

```sh
.venv/bin/python -m unittest discover -s tests -v
npm run build
vercel deploy --project katami-industries-site --scope sosaas-projects
```

Static output is allowlisted in `scripts/build.mjs`; Python sources and credentials are not publicly served. `api/index.py` is a Vercel Python Function. Configure the server-side `DATABASE_URL` in Vercel before production deployment. The previous homepage is preserved in `legacy/` and excluded from deployment.

## Research limitations

Purchase values aggregate P/A non-derivative transactions per filing. No price or return predictions. No purchase-cluster detection or inferred company exposure to policy in this release. Amendments and multiple reporting-owner filings may overlap. Federal Register notes are grounded only in retrieved abstracts. Exact quote matching checks evidence presence, not entailment. Model materiality scores are subjective and not trade recommendations. Sample company records are fictional and explicitly labeled.

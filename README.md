# CloudSentinel AI

CloudSentinel AI is a portfolio platform for event ingestion, streaming data quality, cloud operations, and human-approved recovery. The target workload is a simulated commerce and distribution business; documented capacity figures are test scenarios, not performance claims.

## Project Status

Milestones 1-3 established the architecture, validated Terraform foundations, and the FastAPI ingestion/outbox service. Phase 4 now includes a Beam 2.76 streaming package with versioned schemas, validation, normalization, event-time windows, deduplication, quarantine, and dead-letter output. BigQuery remains canonical. No GCP or Snowflake resources have been applied, and no application services are deployed. See [the architecture and milestone plan](docs/architecture.md), [GCP Terraform setup](infrastructure/terraform/README.md), and [Snowflake integration setup](infrastructure/terraform/snowflake/README.md).

## Runtime Baseline

- Python 3.12+ is the API baseline; API dependencies are pinned in `pyproject.toml` and resolved in `uv.lock`. Beam 2.76 is pinned in the separate `data-pipeline` project, which requires Python 3.12-3.14 to match Google's documented Dataflow runtime matrix. The workspace only has Python 3.15, so the DirectRunner suite has not been executed here.
- Node.js 22 LTS is the planned frontend baseline. The local Node.js 24 installation has not been validated against the eventual frontend dependency lockfile.
- Terraform and GCP CLI are needed for infrastructure deployment. Terraform is not installed system-wide in the inspected development environment; the first Terraform roots were validated with a temporary portable CLI.
- Local development is intended to avoid always-on paid GCP services. Emulator and container-based workflows will be selected and tested in the milestones that implement them.

## Current Verification

Terraform `fmt` and `validate` passed for the bootstrap, dev, staging, and optional Snowflake roots. The API has 18 passing unit/integration tests using SQLite and a fake publisher; the Alembic schema is at `0002_source_rate_limits`. The Dataflow schema/normalization tests pass (2); Beam DirectRunner tests are present but unrun because only Python 3.15 is installed and Beam's native dependency build failed on this machine. No live Pub/Sub, Dataflow, GCP, or Snowflake integration, plan, or apply was performed. No cloud performance, security, cost, or disaster-recovery results are claimed.

## Local API

Create the environment and install the locked dependencies from the repository root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
uv sync --extra dev
$env:CLOUDSENTINEL_DATABASE_URL = "sqlite:///./cloudsentinel.db"
$env:CLOUDSENTINEL_SOURCE_API_KEYS = '{"payments-gateway-a":"replace-with-a-local-secret"}'
uv run alembic upgrade head
uv run uvicorn cloudsentinel_api.main:app --reload
```

Submit version 1 event envelopes to `POST /v1/events` with `X-Source-Id` and `X-API-Key` headers. The source must match the authenticated source. The API responds only after the idempotency record and outbox event commit together. Identical retries return `duplicate: true`; key reuse with a different body or event ID returns `409`. Per-source limits default to 1,000 requests per 60 seconds and can be changed with `CLOUDSENTINEL_INGESTION_RATE_LIMIT_PER_WINDOW` and `CLOUDSENTINEL_RATE_LIMIT_WINDOW_SECONDS`.

The publisher is a separate process. Set `CLOUDSENTINEL_PUBSUB_PROJECT_ID`, configure Google Application Default Credentials, and run `uv run cloudsentinel-publisher`. For production, inject source keys and database credentials through Secret Manager rather than shell configuration. Local tests do not contact GCP: run `uv run pytest`.

## Dataflow Pipeline

Use Python 3.12, 3.13, or 3.14 for the Beam 2.76 project. From the repository root:

```powershell
py -3.12 -m venv data-pipeline/.venv
uv sync --project data-pipeline --extra dev
uv run --project data-pipeline python -m pytest data-pipeline/tests
```

The streaming entry point reads a Pub/Sub subscription, writes accepted events to the partitioned BigQuery Bronze table, writes restricted quarantine JSONL files to GCS, and publishes malformed or over-horizon event references to a dead-letter topic. Events more than 24 hours late are quarantined for controlled replay/backfill.

Launch against Dataflow by supplying the required project, region, staging/temp locations, and pipeline resources:

```powershell
uv run --project data-pipeline python -m cloudsentinel_pipeline.pipeline `
	--runner DataflowRunner `
	--project YOUR_PROJECT_ID `
	--region YOUR_REGION `
	--temp_location gs://YOUR_BUCKET/dataflow/temp `
	--staging_location gs://YOUR_BUCKET/dataflow/staging `
	--input-subscription projects/YOUR_PROJECT_ID/subscriptions/commerce-events `
	--bigquery-table YOUR_PROJECT_ID:bronze.raw_events `
	--quarantine-prefix gs://YOUR_BUCKET/quarantine/invalid `
	--dead-letter-topic projects/YOUR_PROJECT_ID/topics/events-dlq
```

The DirectRunner tests do not need GCP credentials. A Dataflow smoke test still requires an authorized project and has not been run from this workspace.
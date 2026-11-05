# CloudSentinel AI

CloudSentinel AI is a portfolio platform for event ingestion, streaming data quality, cloud operations, and human-approved recovery. The target workload is a simulated commerce and distribution business; documented capacity figures are test scenarios, not performance claims.

## Project Status

Milestones 1-2 established the architecture and validated Terraform foundations for dev/staging and optional Snowflake. Milestone 3 now includes a FastAPI source-ingestion endpoint, PostgreSQL/SQLite transactional outbox, source-scoped idempotency and rate limits, and a retrying Pub/Sub publisher. BigQuery remains canonical. No GCP or Snowflake resources have been applied, and no application services are deployed. See [the architecture and milestone plan](docs/architecture.md), [GCP Terraform setup](infrastructure/terraform/README.md), and [Snowflake integration setup](infrastructure/terraform/snowflake/README.md).

## Runtime Baseline

- Python 3.12+ is the API baseline; API dependencies are exactly pinned in `pyproject.toml` and resolved in `uv.lock`. This workspace's tests ran on Python 3.15; Python 3.12 runtime execution has not yet been verified. Dataflow compatibility remains a separate milestone.
- Node.js 22 LTS is the planned frontend baseline. The local Node.js 24 installation has not been validated against the eventual frontend dependency lockfile.
- Terraform and GCP CLI are needed for infrastructure deployment. Terraform is not installed system-wide in the inspected development environment; the first Terraform roots were validated with a temporary portable CLI.
- Local development is intended to avoid always-on paid GCP services. Emulator and container-based workflows will be selected and tested in the milestones that implement them.

## Current Verification

Terraform `fmt` and `validate` passed for the bootstrap, dev, staging, and optional Snowflake roots. The API has 18 passing unit/integration tests using SQLite and a fake publisher; the initial Alembic migrations were applied locally. No live Pub/Sub, GCP, or Snowflake integration, plan, or apply was performed because cloud authentication is not configured. No cloud performance, security, cost, or disaster-recovery results are claimed.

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
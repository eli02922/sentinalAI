# CloudSentinel AI

CloudSentinel AI is a portfolio platform for event ingestion, streaming data quality, cloud operations, and human-approved recovery. The target workload is a simulated commerce and distribution business; documented capacity figures are test scenarios, not performance claims.

## Project Status

Milestones 1-2 established the architecture and Terraform foundations. Phases 3-4 add the FastAPI ingestion/outbox service and Beam streaming package. Phase 5 adds Dataform Bronze declarations, incremental Silver tables, Gold business aggregates, and environment-scoped assertions. Phase 6 has local incident, structured-investigation, and approval-gated recovery APIs with operator roles, bounded allowlisted actions, redacted evidence, and audit records. Phase 7 adds backend operations views and a local responsive dashboard. Phase 8 adds CI gates, an immutable Cloud Run deployment template, bounded load tooling, and operational/DR evidence templates. The previous GCP dev project and Cloud Run deployment were deleted on 2026-11-21. No live GCP resources remain from this setup. BigQuery remains the intended analytical source of truth. See [the architecture and milestone plan](docs/architecture.md), [GCP Terraform setup](infrastructure/terraform/README.md), [Snowflake integration setup](infrastructure/terraform/snowflake/README.md), and [operational proof procedures](docs/operational-proof.md).

## Runtime Baseline

- Python 3.12+ is the API baseline; API dependencies are pinned in `pyproject.toml` and resolved in `uv.lock`. Beam 2.76 is pinned in the separate `data-pipeline` project, which requires Python 3.12-3.14 to match Google's documented Dataflow runtime matrix. Python 3.14 is available in this workspace; the Beam project dependencies are not installed and its DirectRunner suite has not been executed here.
- Node.js 22 LTS is the planned frontend baseline. The local Node.js 24 installation has not been validated against the eventual frontend dependency lockfile.
- Terraform and GCP CLI are needed for infrastructure deployment. Terraform is not installed system-wide in the inspected development environment; the first Terraform roots were validated with a temporary portable CLI.
- Local development is intended to avoid always-on paid GCP services. Emulator and container-based workflows will be selected and tested in the milestones that implement them.

## Current Verification

Terraform `fmt` and `validate` passed for the bootstrap, dev, staging, and optional Snowflake roots. The API has 21 passing tests using SQLite and a fake publisher, and Alembic migration `0003_incident_recovery` applies to a fresh SQLite database. Beam DirectRunner tests remain unrun because its project dependencies are not installed in this workspace. Dataform compiles 13 actions for both dev and staging; BigQuery assertions, unit-test execution, and SQL runs have not been performed. No live Pub/Sub, Dataflow, GCP, or Snowflake integration, plan, or apply was performed. No cloud performance, security, cost, or disaster-recovery results are claimed.

## Local API

Create the environment and install the locked dependencies from the repository root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
uv sync --extra dev
$env:CLOUDSENTINEL_DATABASE_URL = "sqlite:///./cloudsentinel.db"
$env:CLOUDSENTINEL_SOURCE_API_KEYS = '{"payments-gateway-a":"replace-with-a-local-secret"}'
$env:CLOUDSENTINEL_OPERATOR_API_KEYS = '{"incident-bot":"local-incident-secret","investigator":"local-investigator-secret","requester":"local-requester-secret","approver":"local-approver-secret"}'
$env:CLOUDSENTINEL_OPERATOR_ROLES = '{"incident-bot":["incident-manager"],"investigator":["investigator"],"requester":["incident-manager"],"approver":["recovery-approver"]}'
uv run alembic upgrade head
uv run uvicorn cloudsentinel_api.main:app --reload
```

Submit version 1 event envelopes to `POST /v1/events` with `X-Source-Id` and `X-API-Key` headers. The source must match the authenticated source. The API responds only after the idempotency record and outbox event commit together. Identical retries return `duplicate: true`; key reuse with a different body or event ID returns `409`. Per-source limits default to 1,000 requests per 60 seconds and can be changed with `CLOUDSENTINEL_INGESTION_RATE_LIMIT_PER_WINDOW` and `CLOUDSENTINEL_RATE_LIMIT_WINDOW_SECONDS`.

The publisher is a separate process. Set `CLOUDSENTINEL_PUBSUB_PROJECT_ID`, configure Google Application Default Credentials, and run `uv run cloudsentinel-publisher`. For production, inject source keys and database credentials through Secret Manager rather than shell configuration. Local tests do not contact GCP: run `uv run pytest`.

Operator keys and role mappings above are local development credentials only. Do not deploy static operator API keys as production user authentication; production must use an approved identity provider and authorization integration. Incidents are created by an `incident-manager`, investigation reports by an `investigator`, and recovery decisions by a separate `recovery-approver`.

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

## Operations Dashboard

Start the local API and dashboard from separate terminals:

```powershell
uv run uvicorn cloudsentinel_api.main:app --reload
cd application/dashboard
npm.cmd start
npm.cmd test
```

Open `http://127.0.0.1:4173`. In **Ingest an event**, enter source ID `payments-gateway-a` and the API key configured in `CLOUDSENTINEL_SOURCE_API_KEYS` (for the local example, `local-dev-secret`), choose an event type, and edit the JSON payload. Click **Submit event**. A success response means authentication, validation, rate limiting, and the database/outbox transaction succeeded. A repeated event returns `duplicate: true`. The dashboard uses the backend `/v1/events` contract and does not persist source credentials. Local CORS is restricted to the dashboard's loopback origin.

The outbox publisher is separate from ingestion. Without a configured publisher and reachable Pub/Sub destination, accepted events remain in the local database outbox; ingestion alone does not run Dataflow or populate BigQuery.

## BigQuery and Dataform

The Dataform project is in `data-pipeline/dataform`. Replace `defaultProject` in `workflow_settings.yaml` with the target GCP project ID and keep `defaultLocation` aligned with the Terraform BigQuery datasets. Compile locally without accessing BigQuery:

```powershell
cd data-pipeline/dataform
npm.cmd install
npm.cmd run compile
npm.cmd run compile -- --vars=environment=staging,incrementalLookbackDays=14
```

The workflow declares `${environment}_bronze.raw_events`, builds deduplicated incremental Silver domain tables, and materializes Gold revenue, payment success, inventory adjustment, and shipment-status aggregates. The default 14-day incremental lookback covers the Beam 24-hour lateness horizon; older replay/backfills require increasing `incrementalLookbackDays` or a reviewed full refresh. Manual assertions follow the selected environment. Compilation validates the Dataform graph only; running assertions or models requires the Dataform service account and BigQuery permissions.
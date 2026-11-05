# CloudSentinel AI

CloudSentinel AI is a portfolio platform for event ingestion, streaming data quality, cloud operations, and human-approved recovery. The target workload is a simulated commerce and distribution business; documented capacity figures are test scenarios, not performance claims.

## Project Status

Milestones 1-2 established the architecture and a validated Terraform foundation for dev/staging, Pub/Sub, storage, BigQuery datasets, Artifact Registry, optional Cloud SQL, and a separate optional Snowflake Snowpipe sink. BigQuery remains canonical. No GCP or Snowflake resources have been applied and no application services are implemented yet. See [the architecture and milestone plan](docs/architecture.md), [GCP Terraform setup](infrastructure/terraform/README.md), and [Snowflake integration setup](infrastructure/terraform/snowflake/README.md).

## Runtime Baseline

- Python 3.12 is the initial backend and Dataflow SDK baseline. Additional Python versions will be enabled only after compatibility is verified across FastAPI, Apache Beam, and Google Cloud libraries.
- Node.js 22 LTS is the planned frontend baseline. The local Node.js 24 installation has not been validated against the eventual frontend dependency lockfile.
- Terraform and GCP CLI are needed for infrastructure deployment. Terraform is not installed system-wide in the inspected development environment; the first Terraform roots were validated with a temporary portable CLI.
- Local development is intended to avoid always-on paid GCP services. Emulator and container-based workflows will be selected and tested in the milestones that implement them.

## Current Verification

Terraform `fmt` and `validate` passed for the bootstrap, dev, staging, and optional Snowflake roots. No GCP or Snowflake plan/apply was performed because account IDs and cloud authentication are not configured here. Application tests do not exist yet; no cloud performance, security, cost, or disaster-recovery results are claimed.
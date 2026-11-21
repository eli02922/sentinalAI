# Operational Proof and Disaster Recovery

This document records planned exercises and the evidence required before claims of production readiness. No cloud result is claimed until a run is completed against an authorized project.

## Recorded dev infrastructure evidence

On 2026-11-21, the GCP dev foundation was applied to project `gen-lang-client-0457232667` in `us-central1`:

- Terraform bootstrap created the versioned, public-access-prevented state bucket `gen-lang-client-0457232667-cloudsentinel-tfstate` with one user object-administrator grant.
- The dev plan created 64 resources and 0 resources changed or were destroyed.
- A subsequent Terraform refresh reported no infrastructure drift.
- Live smoke checks confirmed:
  - Three BigQuery datasets: `dev_bronze`, `dev_silver`, and `dev_gold`
  - The `cloudsentinel-dev` Artifact Registry Docker repository
  - Pub/Sub publish to `cs-dev-pipeline-monitoring-events`
  - GCS write/list/delete for a temporary quarantine-prefix object
- No Cloud Run service or Dataflow job was deployed by this infrastructure-only phase.
- Cloud SQL remains disabled.

This evidence is limited to foundation provisioning and basic service reachability. It does not establish API availability, streaming processing, end-to-end event delivery, disaster recovery, or workload performance.

## CI gates

Pull requests and pushes to `main` run API lint and tests, dashboard unit tests, and Terraform formatting checks. The deployment workflow is manual, uses GitHub Actions Workload Identity Federation, publishes an immutable SHA-tagged image, and deploys a no-CPU-throttling Cloud Run revision with scale-to-zero behavior.

Required GitHub environment values:

- Secrets: `GCP_PROJECT_ID`, `GCP_WORKLOAD_IDENTITY_PROVIDER`, `GCP_DEPLOY_SERVICE_ACCOUNT`, `CLOUDSENTINEL_DATABASE_URL`
- Variables: `GCP_REGION`, `GCP_ARTIFACT_REPOSITORY`, `CLOUD_RUN_SERVICE`

Do not store service-account JSON keys or database credentials in the repository.

## Bounded load test

Run only against an explicitly authorized environment:

```powershell
py -3.14 scripts/load_test.py `
  --url https://YOUR_SERVICE_URL `
  --source-id payments-gateway-a `
  --api-key YOUR_LOCAL_TEST_KEY `
  --requests 100 `
  --concurrency 10
```

Record request count, concurrency, status distribution, p50/p95 latency, elapsed time, billing-period cost, and worker/runtime observations. Stop immediately if the test exceeds the approved budget or creates unexpected backlog.

## Failure exercises

Use a dated evidence record for each exercise. Required fields are operator, scope, start/end time, observed RPO/RTO, rollback/restoration command, validation query, data-integrity result, and known limitations.

| Exercise | Required evidence |
| --- | --- |
| Failed Cloud Run rollout and rollback | Prior revision ID, failed revision ID, traffic switch times, smoke result |
| Dataflow job failure and restart | Job ID, backlog growth/drain, late/quarantine result, replay result |
| Pub/Sub backlog drain | Subscription backlog at start/end, oldest unacked age, dead-letter count |
| Malformed replay | Quarantined count, corrected record ID, deduplicated warehouse result |
| Warehouse deletion recovery | Backup/export timestamp, restore method, reconciliation counts |
| Cloud SQL restore/PITR | Target timestamp, restore timestamp, row-integrity checksum |
| Regional failover | Regional outage scope, DNS/traffic result, RTO measurement |

## Cost record

No monthly cost is claimed. Before a sustained test, capture official calculator inputs and a budget-period estimate:

- Region and availability design
- Cloud Run requests and memory
- Dataflow worker type, duration, and maximum workers
- Pub/Sub retained volume and throughput
- BigQuery storage and queried bytes
- Cloud SQL size, backups, and availability
- Cloud Storage, logging, Artifact Registry, Vertex AI, and Snowflake usage

The official calculator and billing export are the authoritative evidence. Set budget alerts for notification only; they do not cap spending.

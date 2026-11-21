# Operational Proof and Disaster Recovery

This document records planned exercises and the evidence required before claims of production readiness. No cloud result is claimed until a run is completed against an authorized project.

## Cleanup record

On 2026-11-21, project `gen-lang-client-0457232667` was deleted through Google Cloud Resource Manager. The Cloud Run service, Secret Manager secret, state bucket, BigQuery datasets, Pub/Sub topics/subscriptions, storage buckets, Artifact Registry repository, service accounts, and networking resources were removed with the project. Local gcloud account and application-default credentials were revoked, and private `.tfvars`, Terraform plans, temporary smoke files, and source-key data were removed.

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

## Recorded dev Cloud Run evidence

On 2026-11-21, the API image was built, pushed to Artifact Registry, and deployed as Cloud Run service `cloudsentinel-api`:

- Project: `gen-lang-client-0457232667`
- Region: `us-central1`
- Revision: `cloudsentinel-api-00001-dcg`
- Runtime service account: `cs-dev-ingestion@gen-lang-client-0457232667.iam.gserviceaccount.com`
- Database: `sqlite:////tmp/cloudsentinel.db`
- Ingress: private; no `allUsers` Cloud Run invoker binding exists
- Revision status: Ready and ContainerHealthy
- Image digest: `sha256:a5a3241b242bb6f6268cfad52c5938d595eb8d0737247d3d21f3980ff567616d`

Unauthenticated and account-token smoke requests were denied by private ingress. This is intentional, but it means endpoint readiness could not be retrieved in this run. The SQLite database is ephemeral and not a durable operational database; Cloud SQL remains disabled.

The dev API was also exposed through an authenticated local Cloud Run proxy and accepted a payment event through `POST /v1/events`. The first submission returned `duplicate: false`; an identical retry returned `duplicate: true`. Readiness returned `{"status":"ready"}` through the proxy. This proves private authenticated access and API idempotency behavior, but not Pub/Sub publication or end-to-end Dataflow processing.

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

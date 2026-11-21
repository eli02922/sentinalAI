# Terraform Infrastructure

## Status

The initial foundation defines project API activation, dedicated workload service accounts, a custom VPC/subnet and private-service-access range, Pub/Sub topics/subscriptions and dead-letter routing, quarantine and Dataflow staging buckets, medallion datasets, Artifact Registry, a protected GCS state-bucket bootstrap, and an optional private Cloud SQL instance. The isolated [Snowflake root](snowflake/README.md) provisions an optional GCS/Pub/Sub/Snowpipe sink and Snowflake landing objects. On 2026-11-21, the GCP dev foundation was applied to project `gen-lang-client-0457232667`; live smoke checks covered Pub/Sub, GCS, Artifact Registry, and BigQuery datasets, and Terraform reported no drift. No Snowflake account was changed. Cloud Run services, Dataflow jobs, Workflows, application secrets, budget alerts, and monitoring alerts are intentionally not deployed by this foundation.

Cloud SQL is disabled by default in both environments. When explicitly enabled it creates a private PostgreSQL 17 Zonal instance with backups, point-in-time recovery, disk limits, and deletion protection. It creates the database but no database users or credentials; those will be added with the API's identity and migration design. The `db-f1-micro` configuration is for low-cost preproduction tests, not a production sizing recommendation.

## Requirements

- Terraform CLI `>= 1.9.0, < 2.0.0`; this initial configuration was checked with Terraform `1.17.1`.
- Google provider `8.10.0`, pinned in root configurations and lockfiles.
- An existing GCP project per environment is recommended. Project creation and billing attachment are out of scope; APIs are enabled by Terraform.
- A deployment principal authorized to enable APIs, manage the listed resources, create service accounts and IAM bindings, and reserve private service networking. Do not use Owner or Editor for application service identities.
- Local Terraform authentication through Application Default Credentials or another supported short-lived identity mechanism. GitHub Actions Workload Identity Federation is a later milestone. Do not create or commit service-account JSON keys.
- Non-overlapping subnet and private-service-access CIDRs. Confirm them against VPC peers, VPNs, and on-premises networks before planning.

Terraform is not installed system-wide in the inspected environment. A portable Terraform `1.17.1` binary was used from the system temporary directory for formatting and validation; it is not part of this repository.

## Bootstrap State Bucket

The bootstrap root starts with local state because the remote bucket does not exist yet. Keep its local state and plan files private. After creating the bucket, migrate the bootstrap state to a dedicated prefix; dev and staging use separate prefixes in the same versioned bucket.

In PowerShell, from `infrastructure/terraform/bootstrap`:

```powershell
Copy-Item terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars with the project, globally unique bucket name, and named operator principals.
terraform init -backend=false
terraform fmt -check
terraform validate
terraform plan -var-file=terraform.tfvars -out=bootstrap.tfplan
terraform show bootstrap.tfplan
# Apply only after reviewing the plan and confirming the project and bucket name.
terraform apply bootstrap.tfplan
```

After the bucket exists, migrate the bootstrap root's local state:

```powershell
terraform init -migrate-state `
  -backend-config="bucket=YOUR_STATE_BUCKET" `
  -backend-config="prefix=cloudsentinel/bootstrap"
```

The bucket enforces uniform bucket-level access and public-access prevention, enables object versioning, expires archived state objects after one year, and prevents Terraform deletion by default. Its IAM members are explicit object administrators. Do not use `allow_state_bucket_destroy=true` for routine teardown.

## Environment Plan

From each environment directory, configure its project and non-overlapping CIDRs in `terraform.tfvars`, initialize the unique backend prefix, then inspect the plan:

```powershell
Copy-Item terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars and confirm the project, region, and CIDRs.
terraform init `
  -backend-config="bucket=YOUR_STATE_BUCKET" `
  -backend-config="prefix=cloudsentinel/dev"
terraform fmt -check -recursive ..\..\
terraform validate
terraform plan -var-file=terraform.tfvars -out=dev.tfplan
terraform show dev.tfplan
```

Use `prefix=cloudsentinel/staging` and `staging.tfplan` from the staging directory. Review each plan before applying it. Terraform plans can contain sensitive resource metadata; keep generated plans out of source control. No apply was run during this milestone.

The dev and staging roots default BigQuery table expiration to 90 and 180 days respectively, quarantine object retention to 30 days, Dataflow staging object retention to 14 days, domain Pub/Sub message retention to 7 days, and dead-letter retention to 14 days. Artifact cleanup starts in dry-run mode. Adjust retention only after validating replay and audit requirements.

To opt into Cloud SQL, set `enable_cloud_sql = true` in the environment's private `terraform.tfvars`, review the Cloud SQL addition and ongoing hourly/storage cost in the plan and official pricing calculator, and only then consider apply. For an approved teardown, first create/verify a backup, set `cloud_sql_deletion_protection_enabled = false` while keeping `enable_cloud_sql = true`, inspect and apply that protection-only plan, then set `enable_cloud_sql = false` and inspect the deletion plan. Do not combine disabling protection and deleting the instance in one change.

## Cost and Remaining Work

The foundation creates no Cloud Run instances or Dataflow jobs; Cloud SQL is off. Empty datasets, repositories, buckets, topics, and the VPC avoid always-on processing compute, but storage, Pub/Sub traffic/retention, network transfer, image storage, and future logging can still incur charges as data is added. No numeric monthly estimate is claimed because region-specific traffic, stored volume, billing account, and retention requirements have not been supplied. Billing budget alerts require a billing account ID and an agreed threshold; budgets notify and do not cap spend. They will be added before sustained load testing.

Not yet implemented: runtime IAM for Cloud Run/Vertex AI/Workflows, Cloud SQL IAM database users, application services, Dataflow templates/jobs and Snowflake export transforms, Workflows definitions, BigQuery tables/Dataform, Snowflake-to-BigQuery reconciliation, monitoring dashboards/alerts, budget notifications, and WIF CI/CD. The Snowflake notification integration, Snowpipe pipe, and target table use Preview resources in provider `2.22.1`; inspect the upgrade notes before changing provider versions. Live account plans and apply require user-provided GCP/Snowflake identities and a cost review.
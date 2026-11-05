# Optional Snowflake Sink

## Design

This root provisions an optional GCS-to-Snowpipe path for normalized event files:

1. Dataflow writes JSON event envelopes to `gs://<landing_bucket>/events/`.
2. Cloud Storage publishes only `OBJECT_FINALIZE` notifications to a dedicated Pub/Sub topic.
3. A dedicated pull subscription is consumed only by Snowflake.
4. Snowpipe loads each JSON row into a Snowflake `VARIANT` landing table.

BigQuery Bronze/Silver/Gold remains the canonical warehouse. The Snowflake table is a secondary mirror; reconciliation by `event_id` and dashboard status are future application work. The root creates no virtual warehouse. Snowpipe is serverless, but Snowflake storage and downstream query compute can incur charges.

## Provider and Preview Features

This root pins Google provider `8.10.0` and Snowflake provider `2.22.1` (current Registry release checked 2026-11-05). The GCS storage integration and external stage are stable provider resources. `snowflake_notification_integration`, `snowflake_pipe`, and `snowflake_table` are Preview features in provider `2.22.1`; breaking changes may occur in minor releases. They are explicitly enabled in the provider configuration and should be treated as a portfolio/integration feature, not a production support guarantee.

Snowflake currently documents GCS Snowpipe auto-ingest as unavailable in the People's Republic of China. Confirm that the Snowflake account edition, region, and GCP bucket location support the integration before planning.

## Prerequisites

- An existing GCP project with Storage, Pub/Sub, IAM, and Cloud Monitoring APIs enabled. The main dev/staging Terraform roots enable these APIs.
- An existing Snowflake account with GCS Snowpipe support.
- A dedicated Snowflake Terraform role, not `ACCOUNTADMIN`, with the required database/schema/table/stage/file-format/pipe privileges and `CREATE INTEGRATION` granted by an account administrator. Snowflake grants `CREATE INTEGRATION` to `ACCOUNTADMIN` by default; bootstrap this privilege out of band according to your security process.
- A dedicated Snowflake user assigned to that role, using key-pair authentication. Supply organization, account, user, and role names through the ignored `terraform.tfvars` file. Inject `SNOWFLAKE_PRIVATE_KEY` through an approved secret manager or CI secret mechanism; never put key material in HCL, `.tfvars`, terminal output, or Terraform plans.
- A Dataflow worker service-account email from the GCP environment outputs.
- A globally unique GCS bucket name.

The GCS reader identity for object access and the Pub/Sub subscriber identity are distinct Snowflake-generated service accounts. This root grants a custom read-only GCS role on the landing bucket to the storage integration account, and Pub/Sub Subscriber plus project Monitoring Viewer to the notification integration account. The Cloud Storage service agent receives Pub/Sub Publisher on the notification topic. Dataflow receives only Storage Object Creator on the export bucket.

## Configure and Plan

From `infrastructure/terraform/snowflake`:

```powershell
Copy-Item terraform.tfvars.example terraform.tfvars
# Edit project, bucket, environment, Dataflow identity, Snowflake account, user, and dedicated role values.
terraform init `
  -backend-config="bucket=YOUR_STATE_BUCKET" `
  -backend-config="prefix=cloudsentinel/snowflake/dev"
terraform fmt -check
terraform validate
terraform plan -var-file=terraform.tfvars -out=snowflake.tfplan
terraform show snowflake.tfplan
```

Use a separate prefix such as `cloudsentinel/snowflake/staging` and a separate Snowflake database/account for staging. Review the GCP and Snowflake objects in the plan before applying. This root has not been planned against or applied to live accounts in this environment.

## Verify Ingestion

After approved apply and once Dataflow writes a test JSON file under the `events/` prefix:

```sql
SELECT SYSTEM$PIPE_STATUS('CLOUDSENTINEL_DEV.EVENTS.GCS_EVENTS_PIPE');

SELECT RECORD:event_id::STRING AS event_id, METADATA$FILENAME
FROM CLOUDSENTINEL_DEV.EVENTS.RAW_EVENTS
ORDER BY METADATA$FILENAME DESC
LIMIT 20;
```

Confirm the pipe is running and reconcile loaded `event_id` values with BigQuery. Snowpipe loads files finalized after notification setup; existing files require an explicit pipe refresh/backfill. Do not claim end-to-end recovery or data parity until those tests are run.

## Cost and Teardown

The GCS landing bucket has object versioning and 30-day live/noncurrent lifecycle cleanup. The Pub/Sub subscription has a bounded 14-day message retention and no inactivity expiration. Snowpipe does not require a virtual warehouse, but queries against the Snowflake table do. No monthly price estimate is included; estimate Snowflake credits, GCS storage/operations, Pub/Sub traffic, and query activity for the chosen regions and workload before apply. A Snowflake budget/credit monitor is not provisioned by this root.

The database and raw landing table have Terraform `prevent_destroy`. Before teardown, reconcile and export required data, remove the lifecycle guard in a reviewed change, and only then plan deletion. GCS bucket `force_destroy` is false, so non-empty objects must be handled under an approved retention policy rather than silently deleted.

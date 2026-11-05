output "landing_bucket" {
  description = "GCS bucket for Dataflow Snowflake-export files."
  value       = google_storage_bucket.landing.name
}

output "landing_prefix" {
  description = "GCS prefix watched by Snowpipe."
  value       = local.prefix
}

output "pubsub_topic" {
  description = "Pub/Sub topic receiving GCS object-finalize notifications."
  value       = google_pubsub_topic.snowpipe_events.id
}

output "pubsub_subscription" {
  description = "Dedicated pull subscription consumed only by Snowflake."
  value       = google_pubsub_subscription.snowpipe_events.id
}

output "snowflake_table" {
  description = "Snowflake VARIANT landing table for normalized event envelopes."
  value       = snowflake_table.raw_events.fully_qualified_name
}

output "snowflake_pipe" {
  description = "Snowpipe auto-ingest pipe."
  value       = snowflake_pipe.events.fully_qualified_name
}

output "snowflake_storage_service_account" {
  description = "Snowflake-generated GCS reader service account."
  value       = snowflake_storage_integration_gcs.landing.describe_output[0].service_account
}

output "snowflake_pubsub_service_account" {
  description = "Snowflake-generated Pub/Sub subscriber service account."
  value       = snowflake_notification_integration.gcs.gcp_pubsub_service_account
}
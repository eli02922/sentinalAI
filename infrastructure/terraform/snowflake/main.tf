locals {
  database_name = "CLOUDSENTINEL_${upper(var.environment)}"
  schema_name   = "EVENTS"
  stage_name    = "GCS_EVENTS"
  table_name    = "RAW_EVENTS"
  prefix        = "events/"

  labels = {
    project     = "cloudsentinel-ai"
    environment = var.environment
    managed_by  = "terraform"
    purpose     = "snowflake-ingestion"
  }
}

data "google_storage_project_service_account" "gcs" {
  project = var.gcp_project_id
}

resource "google_storage_bucket" "landing" {
  project                     = var.gcp_project_id
  name                        = var.landing_bucket_name
  location                    = var.gcp_region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false
  labels                      = local.labels

  versioning {
    enabled = true
  }

  lifecycle_rule {
    action {
      type = "Delete"
    }

    condition {
      age        = 30
      with_state = "LIVE"
    }
  }

  lifecycle_rule {
    action {
      type = "Delete"
    }

    condition {
      days_since_noncurrent_time = 30
      with_state                 = "ARCHIVED"
    }
  }
}

resource "google_storage_bucket_iam_member" "dataflow_writer" {
  bucket = google_storage_bucket.landing.name
  role   = "roles/storage.objectCreator"
  member = "serviceAccount:${var.dataflow_service_account}"
}

resource "google_pubsub_topic" "snowpipe_events" {
  project                    = var.gcp_project_id
  name                       = "${var.resource_prefix}-snowpipe-events"
  message_retention_duration = "604800s"
  labels                     = local.labels
}

resource "google_pubsub_topic_iam_member" "gcs_publisher" {
  project = var.gcp_project_id
  topic   = google_pubsub_topic.snowpipe_events.name
  role    = "roles/pubsub.publisher"
  member  = data.google_storage_project_service_account.gcs.member
}

resource "google_pubsub_subscription" "snowpipe_events" {
  project                    = var.gcp_project_id
  name                       = "${var.resource_prefix}-snowpipe-events"
  topic                      = google_pubsub_topic.snowpipe_events.id
  ack_deadline_seconds       = 60
  message_retention_duration = "1209600s"
  retain_acked_messages      = false
  labels                     = local.labels

  expiration_policy {
    ttl = ""
  }
}

resource "google_storage_notification" "snowpipe_events" {
  bucket             = google_storage_bucket.landing.name
  payload_format     = "JSON_API_V1"
  topic              = google_pubsub_topic.snowpipe_events.id
  event_types        = ["OBJECT_FINALIZE"]
  object_name_prefix = local.prefix

  depends_on = [google_pubsub_topic_iam_member.gcs_publisher]
}

resource "google_project_iam_custom_role" "snowflake_gcs_reader" {
  project     = var.gcp_project_id
  role_id     = "snowflakeGcsIngestReader${title(var.environment)}"
  title       = "Snowflake GCS ingest reader (${var.environment})"
  description = "Read-only access for the Snowflake storage integration on its dedicated landing bucket."
  stage       = "GA"
  permissions = [
    "storage.buckets.get",
    "storage.objects.get",
    "storage.objects.list",
  ]
}

resource "snowflake_database" "ingestion" {
  name                        = local.database_name
  comment                     = "Optional CloudSentinel event-ingestion mirror for ${var.environment}."
  data_retention_time_in_days = 1

  lifecycle {
    prevent_destroy = true
  }
}

resource "snowflake_schema" "events" {
  database = snowflake_database.ingestion.name
  name     = local.schema_name
  comment  = "Snowpipe landing schema; BigQuery remains the canonical warehouse."
}

resource "snowflake_storage_integration_gcs" "landing" {
  name                      = "CLOUDSENTINEL_${upper(var.environment)}_GCS"
  enabled                   = true
  storage_allowed_locations = ["gcs://${google_storage_bucket.landing.name}/${local.prefix}"]
  comment                   = "Read-only Snowflake access to the CloudSentinel ${var.environment} event prefix."
}

resource "google_storage_bucket_iam_member" "snowflake_reader" {
  bucket = google_storage_bucket.landing.name
  role   = google_project_iam_custom_role.snowflake_gcs_reader.name
  member = "serviceAccount:${snowflake_storage_integration_gcs.landing.describe_output[0].service_account}"
}

resource "snowflake_notification_integration" "gcs" {
  name                         = "CLOUDSENTINEL_${upper(var.environment)}_PUBSUB"
  enabled                      = true
  notification_provider        = "GCP_PUBSUB"
  gcp_pubsub_subscription_name = google_pubsub_subscription.snowpipe_events.id
  comment                      = "Snowpipe GCS object-finalize notifications for ${var.environment}."
}

resource "google_pubsub_subscription_iam_member" "snowflake_subscriber" {
  project      = var.gcp_project_id
  subscription = google_pubsub_subscription.snowpipe_events.name
  role         = "roles/pubsub.subscriber"
  member       = "serviceAccount:${snowflake_notification_integration.gcs.gcp_pubsub_service_account}"
}

resource "google_project_iam_member" "snowflake_monitoring_viewer" {
  project = var.gcp_project_id
  role    = "roles/monitoring.viewer"
  member  = "serviceAccount:${snowflake_notification_integration.gcs.gcp_pubsub_service_account}"
}

resource "snowflake_file_format_json" "events" {
  database          = snowflake_database.ingestion.name
  schema            = snowflake_schema.events.name
  name              = "EVENT_JSON"
  strip_outer_array = "false"
  strip_null_values = "false"
  comment           = "One normalized CloudSentinel event envelope per JSON file/row."
}

resource "snowflake_stage_external_gcs" "events" {
  database            = snowflake_database.ingestion.name
  schema              = snowflake_schema.events.name
  name                = local.stage_name
  url                 = "gcs://${google_storage_bucket.landing.name}/${local.prefix}"
  storage_integration = snowflake_storage_integration_gcs.landing.name

  file_format {
    format_name = snowflake_file_format_json.events.fully_qualified_name
  }

  depends_on = [google_storage_bucket_iam_member.snowflake_reader]
}

resource "snowflake_table" "raw_events" {
  database = snowflake_database.ingestion.name
  schema   = snowflake_schema.events.name
  name     = local.table_name
  comment  = "Optional Snowflake copy of normalized events; not the canonical record store."

  column {
    name     = "RECORD"
    type     = "VARIANT"
    nullable = false
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "snowflake_pipe" "events" {
  database       = snowflake_database.ingestion.name
  schema         = snowflake_schema.events.name
  name           = "GCS_EVENTS_PIPE"
  auto_ingest    = true
  integration    = snowflake_notification_integration.gcs.name
  copy_statement = "COPY INTO ${snowflake_table.raw_events.fully_qualified_name} (RECORD) FROM (SELECT $1 FROM @${snowflake_stage_external_gcs.events.fully_qualified_name}) FILE_FORMAT = (FORMAT_NAME = ${snowflake_file_format_json.events.fully_qualified_name})"
  comment        = "Auto-ingest finalized JSON objects from the dedicated GCS landing prefix."

  depends_on = [
    google_pubsub_subscription_iam_member.snowflake_subscriber,
    google_project_iam_member.snowflake_monitoring_viewer,
  ]
}
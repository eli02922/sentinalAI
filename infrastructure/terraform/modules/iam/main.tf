locals {
  service_accounts = {
    ingestion         = "Accepts and validates source events."
    outbox_publisher  = "Publishes committed outbox records to Pub/Sub."
    dataflow_worker   = "Processes event streams and writes approved outputs."
    ai_investigator   = "Requests Vertex AI incident analysis."
    recovery_workflow = "Runs explicitly approved recovery workflows."
  }
}

resource "google_service_account" "workload" {
  for_each = local.service_accounts

  project      = var.project_id
  account_id   = replace("${var.name_prefix}-${each.key}", "_", "-")
  display_name = "CloudSentinel ${each.key}"
  description  = each.value
}

resource "google_project_iam_member" "dataflow_worker" {
  project = var.project_id
  role    = "roles/dataflow.worker"
  member  = google_service_account.workload["dataflow_worker"].member
}
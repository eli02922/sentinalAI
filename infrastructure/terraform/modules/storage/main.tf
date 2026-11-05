locals {
  labels = {
    project     = "cloudsentinel-ai"
    environment = var.environment
    managed_by  = "terraform"
  }
}

resource "google_storage_bucket" "quarantine" {
  project                     = var.project_id
  name                        = "${var.name_prefix}-${var.project_id}-quarantine"
  location                    = var.region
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
      age        = var.quarantine_retention_days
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

resource "google_storage_bucket" "dataflow_staging" {
  project                     = var.project_id
  name                        = "${var.name_prefix}-${var.project_id}-dataflow"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false
  labels                      = local.labels

  lifecycle_rule {
    action {
      type = "Delete"
    }

    condition {
      age        = 14
      with_state = "LIVE"
    }
  }
}

resource "google_storage_bucket_iam_member" "dataflow_staging_admin" {
  bucket = google_storage_bucket.dataflow_staging.name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${var.dataflow_service_account}"
}

resource "google_storage_bucket_iam_member" "dataflow_quarantine_writer" {
  bucket = google_storage_bucket.quarantine.name
  role   = "roles/storage.objectCreator"
  member = "serviceAccount:${var.dataflow_service_account}"
}
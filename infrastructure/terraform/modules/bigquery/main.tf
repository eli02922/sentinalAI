locals {
  datasets = {
    bronze = "Restricted raw event landing data."
    silver = "Normalized and deduplicated domain records."
    gold   = "Aggregated business and pipeline health metrics."
  }

  labels = {
    project     = "cloudsentinel-ai"
    environment = var.environment
    managed_by  = "terraform"
  }
}

resource "google_bigquery_dataset" "medallion" {
  for_each = local.datasets

  project                     = var.project_id
  dataset_id                  = "${var.environment}_${each.key}"
  friendly_name               = "CloudSentinel ${title(each.key)}"
  description                 = each.value
  location                    = var.region
  default_table_expiration_ms = var.dataset_table_expiration_days * 86400000
  delete_contents_on_destroy  = false
  labels                      = local.labels
}
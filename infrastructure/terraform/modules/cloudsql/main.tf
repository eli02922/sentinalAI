locals {
  labels = {
    project     = "cloudsentinel-ai"
    environment = var.environment
    managed_by  = "terraform"
  }
}

resource "google_sql_database_instance" "postgres" {
  count = var.enabled ? 1 : 0

  project             = var.project_id
  name                = "cs-${var.environment}-postgres"
  region              = var.region
  database_version    = "POSTGRES_17"
  deletion_protection = var.deletion_protection_enabled

  settings {
    edition                     = "ENTERPRISE"
    tier                        = "db-f1-micro"
    availability_type           = "ZONAL"
    disk_type                   = "PD_SSD"
    disk_size                   = 10
    disk_autoresize             = true
    disk_autoresize_limit       = 20
    deletion_protection_enabled = var.deletion_protection_enabled
    user_labels                 = local.labels

    backup_configuration {
      enabled                        = true
      start_time                     = "03:00"
      point_in_time_recovery_enabled = true
      transaction_log_retention_days = 7

      backup_retention_settings {
        retained_backups = 7
        retention_unit   = "COUNT"
      }
    }

    ip_configuration {
      ipv4_enabled                                  = false
      private_network                               = var.network_self_link
      enable_private_path_for_google_cloud_services = true
      ssl_mode                                      = "ENCRYPTED_ONLY"
    }
  }
}

resource "google_sql_database" "operational" {
  count = var.enabled ? 1 : 0

  project  = var.project_id
  name     = "cloudsentinel"
  instance = google_sql_database_instance.postgres[0].name
}
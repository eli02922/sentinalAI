terraform {
  required_version = ">= 1.9.0, < 2.0.0"

  backend "gcs" {}

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "= 8.10.0"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region

  default_labels = {
    project     = "cloudsentinel-ai"
    environment = "staging"
    managed_by  = "terraform"
  }
}

module "platform" {
  source                                = "../../modules/platform"
  project_id                            = var.project_id
  region                                = var.region
  environment                           = "staging"
  name_prefix                           = "cs-stg"
  network_cidr                          = var.network_cidr
  psa_cidr                              = var.psa_cidr
  dataset_table_expiration_days         = 180
  enable_cloud_sql                      = var.enable_cloud_sql
  cloud_sql_deletion_protection_enabled = var.cloud_sql_deletion_protection_enabled
}
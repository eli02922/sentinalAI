terraform {
  required_version = ">= 1.9.0, < 2.0.0"

  backend "gcs" {}

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "= 8.10.0"
    }
    snowflake = {
      source  = "snowflakedb/snowflake"
      version = "= 2.22.1"
    }
  }
}

provider "google" {
  project = var.gcp_project_id
  region  = var.gcp_region
}

provider "snowflake" {
  organization_name = var.snowflake_organization_name
  account_name      = var.snowflake_account_name
  user              = var.snowflake_user
  role              = var.snowflake_terraform_role
  authenticator     = "SNOWFLAKE_JWT"

  preview_features_enabled = [
    "snowflake_notification_integration_resource",
    "snowflake_pipe_resource",
    "snowflake_table_resource",
  ]
}
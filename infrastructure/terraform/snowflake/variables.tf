variable "gcp_project_id" {
  description = "GCP project where the Snowflake landing bucket and Pub/Sub resources are created."
  type        = string
}

variable "gcp_region" {
  description = "GCP region for the Snowflake landing bucket."
  type        = string
  default     = "us-central1"
}

variable "environment" {
  description = "Environment label and Snowflake database suffix."
  type        = string

  validation {
    condition     = contains(["dev", "staging"], var.environment)
    error_message = "environment must be dev or staging."
  }
}

variable "resource_prefix" {
  description = "Short lowercase prefix for GCP resource names."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,14}$", var.resource_prefix))
    error_message = "resource_prefix must be 2-15 lowercase letters, digits, or hyphens and start with a letter."
  }
}

variable "landing_bucket_name" {
  description = "Globally unique GCS bucket name for Snowflake-bound normalized JSON files."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9._-]{1,61}[a-z0-9]$", var.landing_bucket_name))
    error_message = "landing_bucket_name must be a valid 3-63 character GCS bucket name."
  }
}

variable "dataflow_service_account" {
  description = "Dataflow worker service-account email allowed to write landing files."
  type        = string
}

variable "snowflake_organization_name" {
  description = "Snowflake organization name; not a secret."
  type        = string
}

variable "snowflake_account_name" {
  description = "Snowflake account name; not a secret."
  type        = string
}

variable "snowflake_user" {
  description = "Dedicated Snowflake Terraform user; authentication material is supplied through environment variables."
  type        = string
}

variable "snowflake_terraform_role" {
  description = "Snowflake role with only the required database, schema, table, stage, file-format, pipe, and integration privileges."
  type        = string
}
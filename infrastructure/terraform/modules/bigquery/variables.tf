variable "project_id" {
  description = "GCP project ID."
  type        = string
}

variable "environment" {
  description = "Environment and dataset name prefix."
  type        = string
}

variable "region" {
  description = "BigQuery dataset location; must match query/job locations."
  type        = string
}

variable "dataset_table_expiration_days" {
  description = "Default expiration for newly created tables."
  type        = number

  validation {
    condition     = var.dataset_table_expiration_days >= 30 && var.dataset_table_expiration_days <= 730
    error_message = "dataset_table_expiration_days must be between 30 and 730."
  }
}
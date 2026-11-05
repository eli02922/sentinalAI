variable "project_id" {
  description = "GCP project ID."
  type        = string
}

variable "region" {
  description = "Primary GCP region."
  type        = string
}

variable "environment" {
  description = "Environment label and naming scope."
  type        = string
}

variable "name_prefix" {
  description = "Short resource name prefix."
  type        = string
}

variable "network_cidr" {
  description = "Primary subnet CIDR."
  type        = string
}

variable "psa_cidr" {
  description = "Private service access reserved CIDR."
  type        = string
}

variable "dataset_table_expiration_days" {
  description = "Default expiration for newly created BigQuery tables in this environment."
  type        = number

  validation {
    condition     = var.dataset_table_expiration_days >= 30 && var.dataset_table_expiration_days <= 730
    error_message = "dataset_table_expiration_days must be between 30 and 730."
  }
}

variable "enable_cloud_sql" {
  description = "Whether to create the paid Cloud SQL instance."
  type        = bool
  default     = false
}

variable "cloud_sql_deletion_protection_enabled" {
  description = "Whether the optional Cloud SQL instance has deletion protection."
  type        = bool
  default     = true
}
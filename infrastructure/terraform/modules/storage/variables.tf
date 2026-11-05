variable "project_id" {
  description = "GCP project ID."
  type        = string
}

variable "environment" {
  description = "Environment label."
  type        = string
}

variable "name_prefix" {
  description = "Short globally unique bucket name prefix."
  type        = string
}

variable "region" {
  description = "Bucket location for regional processing artifacts."
  type        = string
}

variable "dataflow_service_account" {
  description = "Service account used by Dataflow workers."
  type        = string
}

variable "quarantine_retention_days" {
  description = "Retention period for quarantined records."
  type        = number
  default     = 30

  validation {
    condition     = var.quarantine_retention_days >= 7 && var.quarantine_retention_days <= 365
    error_message = "quarantine_retention_days must be between 7 and 365."
  }
}
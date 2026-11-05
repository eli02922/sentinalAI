variable "project_id" {
  description = "Existing GCP project ID for the development environment."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{4,28}[a-z0-9]$", var.project_id))
    error_message = "project_id must be a valid 6-30 character GCP project ID."
  }
}

variable "region" {
  description = "Primary GCP region for regional resources."
  type        = string
  default     = "us-central1"
}

variable "network_cidr" {
  description = "Primary subnet CIDR; reserve non-overlapping ranges for connected networks."
  type        = string
  default     = "10.20.0.0/20"
}

variable "psa_cidr" {
  description = "Reserved range for Google-managed private service access."
  type        = string
  default     = "10.30.0.0/16"
}

variable "enable_cloud_sql" {
  description = "Create the paid, private Cloud SQL instance; keep false until costs and application database integration are reviewed."
  type        = bool
  default     = false
}

variable "cloud_sql_deletion_protection_enabled" {
  description = "Deletion protection for the optional Cloud SQL instance; disable only as the first step of an approved teardown."
  type        = bool
  default     = true
}
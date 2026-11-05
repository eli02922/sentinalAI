variable "enabled" {
  description = "Whether to create Cloud SQL resources."
  type        = bool
  default     = false
}

variable "project_id" {
  description = "GCP project ID."
  type        = string
}

variable "environment" {
  description = "Environment and resource name suffix."
  type        = string
}

variable "region" {
  description = "Cloud SQL instance region."
  type        = string
}

variable "network_self_link" {
  description = "VPC self link used for private IP connectivity."
  type        = string
}

variable "deletion_protection_enabled" {
  description = "Whether Cloud SQL deletion protection is enabled."
  type        = bool
  default     = true
}
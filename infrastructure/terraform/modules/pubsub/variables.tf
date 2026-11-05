variable "project_id" {
  description = "GCP project ID."
  type        = string
}

variable "environment" {
  description = "Environment label."
  type        = string
}

variable "name_prefix" {
  description = "Short resource name prefix."
  type        = string
}

variable "publisher_service_account" {
  description = "Service account allowed to publish accepted event messages."
  type        = string
}

variable "dataflow_service_account" {
  description = "Service account used by Dataflow to consume and route events."
  type        = string
}
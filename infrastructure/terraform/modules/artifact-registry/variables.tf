variable "project_id" {
  description = "GCP project ID."
  type        = string
}

variable "environment" {
  description = "Environment suffix for the repository."
  type        = string
}

variable "region" {
  description = "Artifact Registry region."
  type        = string
}
variable "project_id" {
  description = "GCP project ID."
  type        = string
}

variable "region" {
  description = "Region for the primary subnet."
  type        = string
}

variable "name_prefix" {
  description = "Short prefix for network resource names."
  type        = string
}

variable "network_cidr" {
  description = "Primary subnet IPv4 CIDR."
  type        = string
}

variable "psa_cidr" {
  description = "Reserved IPv4 CIDR for private service access."
  type        = string
}
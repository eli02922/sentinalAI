variable "project_id" {
  description = "Existing GCP project that owns the remote state bucket."
  type        = string
}

variable "state_bucket_name" {
  description = "Globally unique bucket name reserved exclusively for Terraform state."
  type        = string
}

variable "location" {
  description = "Location for the remote state bucket."
  type        = string
  default     = "US"
}

variable "state_operator_members" {
  description = "Explicit principals that need object-level state access, for example user:name@example.com or group:platform@example.com."
  type        = set(string)

  validation {
    condition     = length(var.state_operator_members) > 0
    error_message = "At least one explicit state operator principal is required."
  }
}

variable "allow_state_bucket_destroy" {
  description = "Must be deliberately enabled to remove Terraform protection from the state bucket."
  type        = bool
  default     = false
}
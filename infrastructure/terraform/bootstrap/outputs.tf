output "state_bucket_name" {
  description = "Bucket name to pass to GCS backend initialization."
  value       = google_storage_bucket.terraform_state.name
}

output "state_bucket_url" {
  description = "GCS URL for the Terraform state bucket."
  value       = google_storage_bucket.terraform_state.url
}
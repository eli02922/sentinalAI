output "bucket_names" {
  description = "Bucket names keyed by purpose."
  value = {
    quarantine       = google_storage_bucket.quarantine.name
    dataflow_staging = google_storage_bucket.dataflow_staging.name
  }
}
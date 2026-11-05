output "dataset_ids" {
  description = "Medallion dataset IDs keyed by layer."
  value       = { for layer, dataset in google_bigquery_dataset.medallion : layer => dataset.dataset_id }
}
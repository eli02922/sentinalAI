output "service_accounts" {
  description = "Dedicated workload service-account email addresses."
  value       = module.platform.service_accounts
}

output "network_id" {
  description = "VPC network ID for private workloads."
  value       = module.platform.network_id
}

output "subnetwork_self_link" {
  description = "Regional subnet self link."
  value       = module.platform.subnetwork_self_link
}

output "pubsub_topics" {
  description = "Pub/Sub topics for ingestion, monitoring, and dead letters."
  value       = module.platform.pubsub_topics
}

output "pubsub_subscriptions" {
  description = "Dataflow and dead-letter inspection subscriptions."
  value       = module.platform.pubsub_subscriptions
}

output "storage_buckets" {
  description = "Quarantine and Dataflow staging buckets."
  value       = module.platform.storage_buckets
}

output "bigquery_datasets" {
  description = "Medallion dataset IDs."
  value       = module.platform.bigquery_datasets
}

output "artifact_registry_repository" {
  description = "Container image repository URL."
  value       = module.platform.artifact_registry_repository
}

output "cloudsql_connection_name" {
  description = "Cloud SQL connection name; null when the instance is disabled."
  value       = module.platform.cloudsql_connection_name
}

output "cloudsql_database_name" {
  description = "Operational database name; null when Cloud SQL is disabled."
  value       = module.platform.cloudsql_database_name
}
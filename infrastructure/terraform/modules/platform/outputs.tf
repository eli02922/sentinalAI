output "service_accounts" {
  description = "Dedicated workload service-account email addresses."
  value       = module.iam.service_account_emails
}

output "network_id" {
  description = "VPC network ID."
  value       = module.networking.network_id
}

output "subnetwork_self_link" {
  description = "Regional subnet self link."
  value       = module.networking.subnetwork_self_link
}

output "pubsub_topics" {
  description = "Pub/Sub topic IDs keyed by event domain."
  value       = module.pubsub.topic_ids
}

output "pubsub_subscriptions" {
  description = "Dataflow input and dead-letter inspection subscription IDs."
  value       = module.pubsub.subscription_ids
}

output "storage_buckets" {
  description = "Quarantine and Dataflow staging bucket names."
  value       = module.storage.bucket_names
}

output "bigquery_datasets" {
  description = "Bronze, Silver, and Gold dataset IDs."
  value       = module.bigquery.dataset_ids
}

output "artifact_registry_repository" {
  description = "Docker repository URL for application and pipeline images."
  value       = module.artifact_registry.repository_url
}

output "cloudsql_connection_name" {
  description = "Cloud SQL connection name when the optional instance is enabled."
  value       = module.cloudsql.connection_name
}

output "cloudsql_database_name" {
  description = "Operational database name when Cloud SQL is enabled."
  value       = module.cloudsql.database_name
}
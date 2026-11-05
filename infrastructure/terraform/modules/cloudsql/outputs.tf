output "connection_name" {
  description = "Cloud SQL connection name, or null when disabled."
  value       = var.enabled ? google_sql_database_instance.postgres[0].connection_name : null
}

output "database_name" {
  description = "Operational database name, or null when disabled."
  value       = var.enabled ? google_sql_database.operational[0].name : null
}
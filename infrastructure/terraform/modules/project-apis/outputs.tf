output "enabled_services" {
  description = "Project APIs managed by this module."
  value       = sort(keys(google_project_service.enabled))
}
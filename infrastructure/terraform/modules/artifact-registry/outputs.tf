output "repository_url" {
  description = "Artifact Registry Docker repository endpoint."
  value       = google_artifact_registry_repository.containers.registry_uri
}
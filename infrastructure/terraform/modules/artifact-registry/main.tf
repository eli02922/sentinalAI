resource "google_artifact_registry_repository" "containers" {
  project       = var.project_id
  location      = var.region
  repository_id = "cloudsentinel-${var.environment}"
  description   = "CloudSentinel ${var.environment} application and pipeline images"
  format        = "DOCKER"
  labels = {
    project     = "cloudsentinel-ai"
    environment = var.environment
    managed_by  = "terraform"
  }

  docker_config {
    immutable_tags = true
  }

  cleanup_policy_dry_run = true

  cleanup_policies {
    id     = "delete-old-untagged"
    action = "DELETE"

    condition {
      tag_state  = "UNTAGGED"
      older_than = "7d"
    }
  }

  cleanup_policies {
    id     = "keep-release-tags"
    action = "KEEP"

    condition {
      tag_state    = "TAGGED"
      tag_prefixes = ["release-"]
    }
  }
}
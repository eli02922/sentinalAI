locals {
  event_topics = toset(["orders", "payments", "inventory", "shipping"])
  topics       = setunion(local.event_topics, toset(["dead-letter", "pipeline-monitoring"]))

  pubsub_service_agent = "serviceAccount:service-${data.google_project.current.number}@gcp-sa-pubsub.iam.gserviceaccount.com"

  labels = {
    project     = "cloudsentinel-ai"
    environment = var.environment
    managed_by  = "terraform"
  }
}

data "google_project" "current" {
  project_id = var.project_id
}

resource "google_pubsub_topic" "events" {
  for_each = local.topics

  project = var.project_id
  name    = "${var.name_prefix}-${each.value}-events"

  message_retention_duration = each.value == "dead-letter" ? "1209600s" : "604800s"
  labels                     = local.labels
}

resource "google_pubsub_subscription" "dataflow" {
  for_each = local.event_topics

  project                    = var.project_id
  name                       = "${var.name_prefix}-${each.value}-dataflow"
  topic                      = google_pubsub_topic.events[each.value].id
  ack_deadline_seconds       = 60
  message_retention_duration = "604800s"
  retain_acked_messages      = false
  labels                     = local.labels

  expiration_policy {
    ttl = ""
  }

  dead_letter_policy {
    dead_letter_topic     = google_pubsub_topic.events["dead-letter"].id
    max_delivery_attempts = 10
  }

  retry_policy {
    minimum_backoff = "10s"
    maximum_backoff = "600s"
  }
}

resource "google_pubsub_subscription" "dead_letter_inspection" {
  project                    = var.project_id
  name                       = "${var.name_prefix}-dead-letter-inspection"
  topic                      = google_pubsub_topic.events["dead-letter"].id
  ack_deadline_seconds       = 60
  message_retention_duration = "1209600s"
  retain_acked_messages      = true
  labels                     = local.labels

  expiration_policy {
    ttl = ""
  }
}

resource "google_pubsub_topic_iam_member" "outbox_publisher" {
  for_each = local.event_topics

  project = var.project_id
  topic   = google_pubsub_topic.events[each.value].name
  role    = "roles/pubsub.publisher"
  member  = "serviceAccount:${var.publisher_service_account}"
}

resource "google_pubsub_subscription_iam_member" "dataflow_subscriber" {
  for_each = local.event_topics

  project      = var.project_id
  subscription = google_pubsub_subscription.dataflow[each.value].name
  role         = "roles/pubsub.subscriber"
  member       = "serviceAccount:${var.dataflow_service_account}"
}

resource "google_pubsub_topic_iam_member" "dataflow_dead_letter_publisher" {
  project = var.project_id
  topic   = google_pubsub_topic.events["dead-letter"].name
  role    = "roles/pubsub.publisher"
  member  = "serviceAccount:${var.dataflow_service_account}"
}

resource "google_pubsub_topic_iam_member" "service_agent_dead_letter_publisher" {
  project = var.project_id
  topic   = google_pubsub_topic.events["dead-letter"].name
  role    = "roles/pubsub.publisher"
  member  = local.pubsub_service_agent
}

resource "google_pubsub_subscription_iam_member" "service_agent_dead_letter_subscriber" {
  for_each = local.event_topics

  project      = var.project_id
  subscription = google_pubsub_subscription.dataflow[each.value].name
  role         = "roles/pubsub.subscriber"
  member       = local.pubsub_service_agent
}

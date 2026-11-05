output "topic_ids" {
  description = "Fully qualified Pub/Sub topic IDs keyed by topic purpose."
  value       = { for name, topic in google_pubsub_topic.events : name => topic.id }
}

output "subscription_ids" {
  description = "Fully qualified subscriptions keyed by domain and dead-letter inspection."
  value = merge(
    { for name, subscription in google_pubsub_subscription.dataflow : name => subscription.id },
    { dead_letter_inspection = google_pubsub_subscription.dead_letter_inspection.id },
  )
}
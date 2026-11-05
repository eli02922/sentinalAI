output "network_id" {
  description = "VPC network ID."
  value       = google_compute_network.main.id
}

output "network_self_link" {
  description = "VPC network self link."
  value       = google_compute_network.main.self_link
}

output "subnetwork_self_link" {
  description = "Regional subnet self link."
  value       = google_compute_subnetwork.main.self_link
}

output "private_service_access_connection_id" {
  description = "Private service networking connection ID."
  value       = google_service_networking_connection.private_service_access.id
}
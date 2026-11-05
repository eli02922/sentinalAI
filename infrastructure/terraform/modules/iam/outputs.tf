output "service_account_emails" {
  description = "Workload identity emails keyed by platform role."
  value       = { for name, account in google_service_account.workload : name => account.email }
}
output "instance_name" {
  description = "Compute Engine instance name."
  value       = google_compute_instance.oracle.name
}

output "zone" {
  description = "Zone of the Oracle demo VM."
  value       = google_compute_instance.oracle.zone
}

output "external_ip" {
  description = "Public IP to put in Streamlit ORACLE_HOST."
  value       = google_compute_instance.oracle.network_interface[0].access_config[0].nat_ip
}

output "oracle_service" {
  description = "Oracle service name for Streamlit secrets."
  value       = "FREEPDB1"
}

output "demo_user" {
  description = "Demo Oracle username for Streamlit secrets."
  value       = var.demo_user
}

output "firewall_name" {
  description = "Firewall rule name."
  value       = google_compute_firewall.oracle_demo.name
}

output "allowed_source_ranges" {
  description = "CIDR ranges currently allowed on tcp:1521."
  value       = var.allowed_source_ranges
}

output "admin_secret_id" {
  description = "Secret Manager id for the Oracle admin password."
  value       = google_secret_manager_secret.oracle_admin.secret_id
}

output "demo_secret_id" {
  description = "Secret Manager id for the demo user password."
  value       = google_secret_manager_secret.oracle_demo.secret_id
}

output "streamlit_secrets_hint" {
  description = "Reminder of the Streamlit secret keys to set after deploy."
  value       = <<-EOT
    In Streamlit Settings > Secrets, set:
      ORACLE_HOST = "${google_compute_instance.oracle.network_interface[0].access_config[0].nat_ip}"
      ORACLE_PORT = "1521"
      ORACLE_USER = "${var.demo_user}"
      ORACLE_PASSWORD = "<same value as GitHub secret ORACLE_DEMO_PASSWORD>"
      ORACLE_SERVICE = "FREEPDB1"
  EOT
}

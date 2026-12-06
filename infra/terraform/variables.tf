variable "project_id" {
  description = "GCP project that hosts the demo Oracle VM."
  type        = string
}

variable "region" {
  description = "GCP region for regional resources."
  type        = string
  default     = "asia-south1"
}

variable "zone" {
  description = "GCP zone for the compute instance."
  type        = string
  default     = "asia-south1-a"
}

variable "machine_type" {
  description = "Compute Engine machine type."
  type        = string
  default     = "e2-medium"
}

variable "instance_name" {
  description = "Name of the Oracle demo VM."
  type        = string
  default     = "lakeshift-oracle"
}

variable "network_tag" {
  description = "Network tag applied to the VM and targeted by the firewall rule."
  type        = string
  default     = "oracle-demo"
}

variable "firewall_name" {
  description = "Name of the firewall rule that opens Oracle listener traffic."
  type        = string
  default     = "allow-oracle-demo"
}

variable "boot_disk_gb" {
  description = "Boot disk size in GB."
  type        = number
  default     = 30
}

variable "allowed_source_ranges" {
  description = <<-EOT
    CIDR ranges allowed to reach tcp:1521 on the demo VM.
    Streamlit Community Cloud has no fixed egress IP, so the demo often needs
    0.0.0.0/0. Prefer tightening this to your own IP or a known range when you can.
  EOT
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

variable "oracle_image" {
  description = "Docker image for the Oracle Free container."
  type        = string
  default     = "gvenzl/oracle-free:23-slim"
}

variable "demo_user" {
  description = "Non-admin Oracle user created for the Streamlit demo."
  type        = string
  default     = "lakeshift_demo"
}

variable "oracle_admin_password" {
  description = "Password for Oracle SYSTEM / SYS. Pass via TF_VAR_oracle_admin_password or a GitHub secret. Never commit."
  type        = string
  sensitive   = true

  validation {
    condition     = length(var.oracle_admin_password) >= 8
    error_message = "oracle_admin_password must be at least 8 characters."
  }
}

variable "oracle_demo_password" {
  description = "Password for the lakeshift_demo user. Pass via TF_VAR_oracle_demo_password or a GitHub secret. Never commit."
  type        = string
  sensitive   = true

  validation {
    condition     = length(var.oracle_demo_password) >= 8
    error_message = "oracle_demo_password must be at least 8 characters."
  }
}

variable "labels" {
  description = "Labels applied to billable resources."
  type        = map(string)
  default = {
    app     = "lakeshift"
    purpose = "oracle-demo"
  }
}

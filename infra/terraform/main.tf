locals {
  admin_secret_id = "lakeshift-oracle-admin-password"
  demo_secret_id  = "lakeshift-oracle-demo-password"
}

resource "google_project_service" "required" {
  for_each = toset([
    "compute.googleapis.com",
    "iam.googleapis.com",
    "secretmanager.googleapis.com",
  ])

  project            = var.project_id
  service            = each.key
  disable_on_destroy = false
}

resource "google_service_account" "oracle_vm" {
  account_id   = "lakeshift-oracle-vm"
  display_name = "LakeShift Oracle demo VM"
  project      = var.project_id

  depends_on = [google_project_service.required]
}

resource "google_secret_manager_secret" "oracle_admin" {
  secret_id = local.admin_secret_id
  project   = var.project_id

  replication {
    auto {}
  }

  labels = var.labels

  depends_on = [google_project_service.required]
}

resource "google_secret_manager_secret_version" "oracle_admin" {
  secret      = google_secret_manager_secret.oracle_admin.id
  secret_data = var.oracle_admin_password
}

resource "google_secret_manager_secret" "oracle_demo" {
  secret_id = local.demo_secret_id
  project   = var.project_id

  replication {
    auto {}
  }

  labels = var.labels

  depends_on = [google_project_service.required]
}

resource "google_secret_manager_secret_version" "oracle_demo" {
  secret      = google_secret_manager_secret.oracle_demo.id
  secret_data = var.oracle_demo_password
}

resource "google_secret_manager_secret_iam_member" "vm_admin_accessor" {
  project   = var.project_id
  secret_id = google_secret_manager_secret.oracle_admin.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.oracle_vm.email}"
}

resource "google_secret_manager_secret_iam_member" "vm_demo_accessor" {
  project   = var.project_id
  secret_id = google_secret_manager_secret.oracle_demo.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.oracle_vm.email}"
}

resource "google_compute_firewall" "oracle_demo" {
  name    = var.firewall_name
  project = var.project_id
  network = "default"

  description = "Allow Oracle listener traffic to the LakeShift demo VM."

  allow {
    protocol = "tcp"
    ports    = ["1521"]
  }

  source_ranges = var.allowed_source_ranges
  target_tags   = [var.network_tag]

  depends_on = [google_project_service.required]
}

resource "google_compute_instance" "oracle" {
  name         = var.instance_name
  project      = var.project_id
  zone         = var.zone
  machine_type = var.machine_type
  tags         = [var.network_tag]
  labels       = var.labels

  boot_disk {
    initialize_params {
      image = "ubuntu-os-cloud/ubuntu-2204-lts"
      size  = var.boot_disk_gb
      type  = "pd-balanced"
    }
  }

  network_interface {
    network = "default"
    access_config {
      // Ephemeral public IP
    }
  }

  service_account {
    email  = google_service_account.oracle_vm.email
    scopes = ["cloud-platform"]
  }

  metadata = {
    enable-oslogin = "TRUE"
  }

  metadata_startup_script = templatefile("${path.module}/startup.sh.tftpl", {
    project_id      = var.project_id
    admin_secret_id = local.admin_secret_id
    demo_secret_id  = local.demo_secret_id
    demo_user       = var.demo_user
    oracle_image    = var.oracle_image
  })

  allow_stopping_for_update = true

  depends_on = [
    google_project_service.required,
    google_secret_manager_secret_version.oracle_admin,
    google_secret_manager_secret_version.oracle_demo,
    google_secret_manager_secret_iam_member.vm_admin_accessor,
    google_secret_manager_secret_iam_member.vm_demo_accessor,
    google_compute_firewall.oracle_demo,
  ]
}

locals {
  state_bucket_name = "iot-observability-platform-tfstate-${var.aws_account_id}"

  state_bucket_tags = {
    Project   = "iot-observability-platform"
    ManagedBy = "Terraform"
    Component = "terraform-state"
  }
}

terraform {
  backend "s3" {
    bucket       = "iot-observability-platform-tfstate-795776474230"
    key          = "environments/dev/terraform.tfstate"
    region       = "eu-west-1"
    encrypt      = true
    use_lockfile = true
  }
}

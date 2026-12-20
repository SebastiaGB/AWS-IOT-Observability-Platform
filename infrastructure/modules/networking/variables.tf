variable "name" { type = string }
variable "region" { type = string }
variable "vpc_cidr" { type = string }
variable "availability_zones" {
  type    = list(string)
  default = ["eu-west-1a", "eu-west-1b"]
  validation {
    condition     = length(var.availability_zones) == 2
    error_message = "Exactly two availability zones are required."
  }
}
variable "tags" { type = map(string) }

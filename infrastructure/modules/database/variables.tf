variable "name" { type = string }
variable "database_name" { type = string }
variable "master_username" { type = string }
variable "engine_version" {
  type    = string
  default = "16.6"
}
variable "instance_class" {
  type    = string
  default = "db.t4g.micro"
}
variable "allocated_storage_gb" {
  type    = number
  default = 20
}
variable "max_allocated_storage_gb" {
  type    = number
  default = 100
}
variable "deletion_protection" {
  type    = bool
  default = true
}
variable "subnet_ids" { type = list(string) }
variable "security_group_id" { type = string }
variable "tags" { type = map(string) }

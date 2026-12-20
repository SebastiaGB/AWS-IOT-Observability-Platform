variable "name" { type = string }
variable "region" { type = string }
variable "vpc_id" { type = string }
variable "application_subnet_ids" { type = list(string) }
variable "alb_security_group_id" { type = string }
variable "backend_security_group_id" { type = string }
variable "simulator_security_group_id" { type = string }
variable "grafana_security_group_id" { type = string }
variable "database_address" { type = string }
variable "database_port" { type = number }
variable "database_name" { type = string }
variable "database_secret_arn" { type = string }
variable "cognito_user_pool_id" { type = string }
variable "cognito_client_id" { type = string }
variable "simulator_image" { type = string }
variable "beanstalk_solution_stack" {
  type        = string
  description = "Solution stack ARN/name supplied for the supported Python 3.12 Elastic Beanstalk platform in eu-west-1."
}
variable "beanstalk_instance_type" {
  type    = string
  default = "t3.micro"
}
variable "simulator_cpu" {
  type    = number
  default = 256
}
variable "simulator_memory" {
  type    = number
  default = 512
}
variable "grafana_cpu" {
  type    = number
  default = 512
}
variable "grafana_memory" {
  type    = number
  default = 1024
}
variable "grafana_root_url" {
  type        = string
  description = "URL externa exacta de Grafana bajo CloudFront, terminada en /grafana/."
}
variable "grafana_image" {
  type    = string
  default = "grafana/grafana:11.5.2"
}
variable "tags" { type = map(string) }

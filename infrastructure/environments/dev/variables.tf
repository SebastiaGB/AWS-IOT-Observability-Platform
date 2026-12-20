variable "project_name" {
  type    = string
  default = "iot-observability-platform"
}
variable "environment" {
  type    = string
  default = "dev"
}
variable "aws_region" {
  type    = string
  default = "eu-west-1"
}
variable "account_id" {
  type        = string
  default     = "795776474230"
  description = "Cuenta personal aprobada en la definición de esta fase."
  validation {
    condition     = can(regex("^[0-9]{12}$", var.account_id))
    error_message = "account_id debe contener 12 dígitos."
  }
}
variable "vpc_cidr" {
  type    = string
  default = "10.0.0.0/16"
}
variable "frontend_bucket_name" {
  type        = string
  default     = "iot-observability-platform-dev-frontend-795776474230"
  description = "Nombre globalmente único para el bucket privado del frontend."
}
variable "cloudfront_price_class" {
  type    = string
  default = "PriceClass_100"
}
variable "database_name" {
  type    = string
  default = "iot_platform"
}
variable "database_master_username" {
  type    = string
  default = "iot_platform_admin"
}
variable "postgres_engine_version" {
  type    = string
  default = "16.6"
}
variable "database_instance_class" {
  type    = string
  default = "db.t4g.micro"
}
variable "database_deletion_protection" {
  type    = bool
  default = true
}
variable "beanstalk_solution_stack" {
  type        = string
  description = "ARN o nombre exacto de la plataforma Python 3.12 compatible de Elastic Beanstalk en eu-west-1. Confirmarlo manualmente antes de un futuro plan/apply."
}
variable "beanstalk_instance_type" {
  type    = string
  default = "t3.micro"
}
variable "simulator_image_tag" {
  type        = string
  description = "Tag inmutable ya publicado en el ECR del simulador antes de desplegar ECS."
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
  description = "URL pública exacta de Grafana: https://<dominio-cloudfront>/grafana/. Se obtiene tras crear la distribución."
}
variable "notification_email" {
  type        = string
  default     = ""
  description = "Email opcional; AWS SNS/Budgets requerirán confirmar la suscripción después de crearla."
}
variable "monthly_budget_amount" {
  type    = number
  default = 20
}
variable "budget_alert_percentages" {
  type    = list(number)
  default = [50, 80, 100]
}
variable "alarm_thresholds" {
  type = object({
    simulator_cpu               = number
    grafana_cpu                 = number
    database_cpu                = number
    database_free_storage_bytes = number
    alb_5xx                     = number
    alb_target_latency_seconds  = number
  })
  default = {
    simulator_cpu               = 80
    grafana_cpu                 = 80
    database_cpu                = 80
    database_free_storage_bytes = 2147483648
    alb_5xx                     = 5
    alb_target_latency_seconds  = 2
  }
  description = "Umbrales iniciales propuestos para infraestructura, configurables por entorno."
}

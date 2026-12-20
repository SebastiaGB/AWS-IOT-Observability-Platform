variable "name" { type = string }
variable "region" { type = string }
variable "notification_email" {
  type    = string
  default = ""
}
variable "ecs_cluster_name" { type = string }
variable "simulator_service_name" { type = string }
variable "grafana_service_name" { type = string }
variable "db_instance_identifier" { type = string }
variable "alb_arn_suffix" { type = string }
variable "grafana_task_role_name" { type = string }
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
  description = "Umbrales iniciales propuestos para CloudWatch; validar con carga real antes del despliegue."
}
variable "tags" { type = map(string) }

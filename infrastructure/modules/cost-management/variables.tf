variable "project_name" { type = string }
variable "environment" { type = string }
variable "monthly_budget_amount" {
  type        = number
  default     = 20
  description = "Presupuesto inicial configurable en USD; no es un límite duro de gasto."
  validation {
    condition     = var.monthly_budget_amount > 0
    error_message = "El presupuesto mensual debe ser mayor que cero."
  }
}
variable "alert_percentages" {
  type    = list(number)
  default = [50, 80, 100]
}
variable "notification_email" {
  type    = string
  default = ""
}

output "cloudfront_domain_name" { value = module.storage.distribution_domain_name }
output "cloudfront_distribution_id" { value = module.storage.distribution_id }
output "frontend_bucket_name" { value = module.storage.frontend_bucket_name }
output "database_endpoint" { value = "${module.database.address}:${module.database.port}" }
output "database_master_secret_arn" {
  value     = module.database.master_secret_arn
  sensitive = true
}
output "backend_ecr_repository_url" { value = module.storage.backend_repository_url }
output "simulator_ecr_repository_url" { value = module.storage.simulator_repository_url }
output "grafana_admin_secret_arn" { value = module.compute.grafana_admin_secret_arn }
output "alerts_topic_arn" { value = module.monitoring.alerts_topic_arn }
output "cloudwatch_dashboard_name" { value = module.monitoring.dashboard_name }
output "cognito_user_pool_id" { value = module.cognito.user_pool_id }
output "cognito_client_id" { value = module.cognito.client_id }
output "cognito_domain_prefix" { value = module.cognito.domain_prefix }

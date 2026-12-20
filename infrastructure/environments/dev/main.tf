locals {
  name = "${var.project_name}-${var.environment}"
  tags = {
    Project     = var.project_name
    Environment = var.environment
    ManagedBy   = "Terraform"
  }
  simulator_image = "${var.account_id}.dkr.ecr.${var.aws_region}.amazonaws.com/${var.project_name}/simulator:${var.simulator_image_tag}"
}

module "networking" {
  source   = "../../modules/networking"
  name     = local.name
  region   = var.aws_region
  vpc_cidr = var.vpc_cidr
  tags     = local.tags
}

module "security" {
  source = "../../modules/security"
  name   = local.name
  vpc_id = module.networking.vpc_id
  tags   = local.tags
}

module "database" {
  source              = "../../modules/database"
  name                = local.name
  database_name       = var.database_name
  master_username     = var.database_master_username
  engine_version      = var.postgres_engine_version
  instance_class      = var.database_instance_class
  deletion_protection = var.database_deletion_protection
  subnet_ids          = module.networking.data_subnet_ids
  security_group_id   = module.security.rds_security_group_id
  tags                = local.tags
}

module "cognito" {
  source        = "../../modules/cognito"
  name          = local.name
  domain_prefix = "iot-observability-platform-dev-${var.account_id}"
  tags          = local.tags
}

module "compute" {
  source                      = "../../modules/compute"
  name                        = local.name
  region                      = var.aws_region
  vpc_id                      = module.networking.vpc_id
  application_subnet_ids      = module.networking.application_subnet_ids
  alb_security_group_id       = module.security.alb_security_group_id
  backend_security_group_id   = module.security.backend_security_group_id
  simulator_security_group_id = module.security.simulator_security_group_id
  grafana_security_group_id   = module.security.grafana_security_group_id
  database_address            = module.database.address
  database_port               = module.database.port
  database_name               = module.database.database_name
  database_secret_arn         = module.database.application_secret_arn
  cognito_user_pool_id        = module.cognito.user_pool_id
  cognito_client_id           = module.cognito.client_id
  simulator_image             = local.simulator_image
  beanstalk_solution_stack    = var.beanstalk_solution_stack
  beanstalk_instance_type     = var.beanstalk_instance_type
  simulator_cpu               = var.simulator_cpu
  simulator_memory            = var.simulator_memory
  grafana_cpu                 = var.grafana_cpu
  grafana_memory              = var.grafana_memory
  grafana_root_url            = var.grafana_root_url
  tags                        = local.tags
}

module "storage" {
  source                 = "../../modules/storage"
  name                   = local.name
  account_id             = var.account_id
  frontend_bucket_name   = var.frontend_bucket_name
  alb_arn                = module.compute.alb_arn
  alb_dns_name           = module.compute.alb_dns_name
  cloudfront_price_class = var.cloudfront_price_class
  tags                   = local.tags
}

module "monitoring" {
  source                 = "../../modules/monitoring"
  name                   = local.name
  region                 = var.aws_region
  notification_email     = var.notification_email
  ecs_cluster_name       = module.compute.ecs_cluster_name
  simulator_service_name = module.compute.simulator_service_name
  grafana_service_name   = module.compute.grafana_service_name
  db_instance_identifier = module.database.instance_identifier
  alb_arn_suffix         = module.compute.alb_arn_suffix
  grafana_task_role_name = module.compute.grafana_task_role_name
  alarm_thresholds       = var.alarm_thresholds
  tags                   = local.tags
}

module "cost_management" {
  source                = "../../modules/cost-management"
  project_name          = var.project_name
  environment           = var.environment
  monthly_budget_amount = var.monthly_budget_amount
  alert_percentages     = var.budget_alert_percentages
  notification_email    = var.notification_email
}

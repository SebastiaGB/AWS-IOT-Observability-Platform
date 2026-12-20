resource "aws_sns_topic" "alerts" {
  name = "${var.name}-alerts"
  tags = var.tags
}

resource "aws_sns_topic_subscription" "email" {
  count     = var.notification_email == "" ? 0 : 1
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.notification_email
}

locals {
  alarms = {
    simulator_cpu = {
      namespace  = "AWS/ECS", metric = "CPUUtilization", statistic = "Average", period = 300
      dimensions = { ClusterName = var.ecs_cluster_name, ServiceName = var.simulator_service_name }
      threshold  = var.alarm_thresholds.simulator_cpu
      comparison = "GreaterThanOrEqualToThreshold", unit = "Percent"
    }
    grafana_cpu = {
      namespace  = "AWS/ECS", metric = "CPUUtilization", statistic = "Average", period = 300
      dimensions = { ClusterName = var.ecs_cluster_name, ServiceName = var.grafana_service_name }
      threshold  = var.alarm_thresholds.grafana_cpu
      comparison = "GreaterThanOrEqualToThreshold", unit = "Percent"
    }
    database_cpu = {
      namespace  = "AWS/RDS", metric = "CPUUtilization", statistic = "Average", period = 300
      dimensions = { DBInstanceIdentifier = var.db_instance_identifier }
      threshold  = var.alarm_thresholds.database_cpu
      comparison = "GreaterThanOrEqualToThreshold", unit = "Percent"
    }
    database_free_storage = {
      namespace  = "AWS/RDS", metric = "FreeStorageSpace", statistic = "Minimum", period = 300
      dimensions = { DBInstanceIdentifier = var.db_instance_identifier }
      threshold  = var.alarm_thresholds.database_free_storage_bytes
      comparison = "LessThanOrEqualToThreshold", unit = "Bytes"
    }
    alb_5xx = {
      namespace  = "AWS/ApplicationELB", metric = "HTTPCode_ELB_5XX_Count", statistic = "Sum", period = 300
      dimensions = { LoadBalancer = var.alb_arn_suffix }
      threshold  = var.alarm_thresholds.alb_5xx
      comparison = "GreaterThanOrEqualToThreshold", unit = "Count"
    }
    alb_target_latency = {
      namespace  = "AWS/ApplicationELB", metric = "TargetResponseTime", statistic = "Average", period = 300
      dimensions = { LoadBalancer = var.alb_arn_suffix }
      threshold  = var.alarm_thresholds.alb_target_latency_seconds
      comparison = "GreaterThanOrEqualToThreshold", unit = "Seconds"
    }
  }
}

resource "aws_cloudwatch_metric_alarm" "this" {
  for_each            = local.alarms
  alarm_name          = "${var.name}-${replace(each.key, "_", "-")}"
  alarm_description   = "Umbral inicial propuesto y configurable para ${each.key}."
  namespace           = each.value.namespace
  metric_name         = each.value.metric
  statistic           = each.value.statistic
  period              = each.value.period
  evaluation_periods  = 2
  datapoints_to_alarm = 2
  threshold           = each.value.threshold
  comparison_operator = each.value.comparison
  unit                = each.value.unit
  treat_missing_data  = "notBreaching"
  dimensions          = each.value.dimensions
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
  tags                = var.tags
}

resource "aws_iam_role_policy" "grafana_sns_publish" {
  name = "publish-observability-alerts"
  role = var.grafana_task_role_name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["sns:Publish"]
      Resource = aws_sns_topic.alerts.arn
    }]
  })
}

resource "aws_cloudwatch_dashboard" "this" {
  dashboard_name = "${var.name}-operations"
  dashboard_body = jsonencode({
    widgets = [
      {
        type = "metric", x = 0, y = 0, width = 12, height = 6,
        properties = {
          title = "ECS CPU: simulator y Grafana", view = "timeSeries", region = var.region, stat = "Average", period = 300,
          metrics = [
            ["AWS/ECS", "CPUUtilization", "ClusterName", var.ecs_cluster_name, "ServiceName", var.simulator_service_name],
            [".", ".", ".", ".", ".", var.grafana_service_name]
          ]
        }
      },
      {
        type = "metric", x = 12, y = 0, width = 12, height = 6,
        properties = {
          title = "RDS PostgreSQL", view = "timeSeries", region = var.region, stat = "Average", period = 300,
          metrics = [
            ["AWS/RDS", "CPUUtilization", "DBInstanceIdentifier", var.db_instance_identifier],
            [".", "DatabaseConnections", ".", "."]
          ]
        }
      },
      {
        type = "metric", x = 0, y = 6, width = 12, height = 6,
        properties = {
          title = "Application Load Balancer", view = "timeSeries", region = var.region, stat = "Sum", period = 300,
          metrics = [
            ["AWS/ApplicationELB", "HTTPCode_ELB_5XX_Count", "LoadBalancer", var.alb_arn_suffix],
            [".", "RequestCount", ".", "."]
          ]
        }
      },
      {
        type       = "text", x = 12, y = 6, width = 12, height = 4,
        properties = { markdown = "Alarmas de infraestructura: consultar la lista de alarmas del topic ${aws_sns_topic.alerts.name}. Umbrales iniciales son propuestas configurables; validar antes de despliegue." }
      }
    ]
  })
}

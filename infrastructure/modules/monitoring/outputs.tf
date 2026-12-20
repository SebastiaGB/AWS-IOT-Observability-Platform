output "alerts_topic_arn" { value = aws_sns_topic.alerts.arn }
output "dashboard_name" { value = aws_cloudwatch_dashboard.this.dashboard_name }
output "alarm_names" { value = [for alarm in aws_cloudwatch_metric_alarm.this : alarm.alarm_name] }

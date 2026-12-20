output "alb_security_group_id" { value = aws_security_group.alb.id }
output "backend_security_group_id" { value = aws_security_group.backend.id }
output "simulator_security_group_id" { value = aws_security_group.simulator.id }
output "grafana_security_group_id" { value = aws_security_group.grafana.id }
output "rds_security_group_id" { value = aws_security_group.rds.id }

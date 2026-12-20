output "vpc_id" { value = aws_vpc.this.id }
output "public_subnet_ids" { value = [aws_subnet.this["public_a"].id, aws_subnet.this["public_b"].id] }
output "application_subnet_ids" { value = [aws_subnet.this["app_a"].id, aws_subnet.this["app_b"].id] }
output "data_subnet_ids" { value = [aws_subnet.this["data_a"].id, aws_subnet.this["data_b"].id] }
output "application_subnet_cidrs" { value = [local.subnets.app_a.cidr, local.subnets.app_b.cidr] }
output "endpoint_security_group_id" { value = aws_security_group.endpoints.id }

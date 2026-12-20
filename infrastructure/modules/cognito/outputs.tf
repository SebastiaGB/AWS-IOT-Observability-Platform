output "user_pool_id" { value = aws_cognito_user_pool.this.id }
output "user_pool_arn" { value = aws_cognito_user_pool.this.arn }
output "client_id" { value = aws_cognito_user_pool_client.web.id }
output "admin_group_name" { value = aws_cognito_user_group.admin.name }
output "viewer_group_name" { value = aws_cognito_user_group.viewer.name }
output "domain_prefix" { value = aws_cognito_user_pool_domain.this.domain }

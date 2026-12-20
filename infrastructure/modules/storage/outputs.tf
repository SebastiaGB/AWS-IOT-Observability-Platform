output "frontend_bucket_name" { value = aws_s3_bucket.frontend.id }
output "frontend_bucket_arn" { value = aws_s3_bucket.frontend.arn }
output "distribution_id" { value = aws_cloudfront_distribution.web.id }
output "distribution_domain_name" { value = aws_cloudfront_distribution.web.domain_name }
output "backend_repository_url" { value = aws_ecr_repository.backend.repository_url }
output "simulator_repository_url" { value = aws_ecr_repository.simulator.repository_url }
output "backend_repository_arn" { value = aws_ecr_repository.backend.arn }
output "simulator_repository_arn" { value = aws_ecr_repository.simulator.arn }

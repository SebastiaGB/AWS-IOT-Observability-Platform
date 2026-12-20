output "state_bucket_name" {
  description = "Name of the Terraform state bucket."
  value       = aws_s3_bucket.terraform_state.bucket
}

output "state_bucket_arn" {
  description = "ARN of the Terraform state bucket."
  value       = aws_s3_bucket.terraform_state.arn
}

output "state_bucket_region" {
  description = "AWS region containing the Terraform state bucket."
  value       = aws_s3_bucket.terraform_state.region
}

output "dev_state_key" {
  description = "S3 object key reserved for the DEV Terraform state."
  value       = "environments/dev/terraform.tfstate"
}

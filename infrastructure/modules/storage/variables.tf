variable "name" { type = string }
variable "account_id" { type = string }
variable "frontend_bucket_name" { type = string }
variable "alb_arn" { type = string }
variable "alb_dns_name" { type = string }
variable "cloudfront_price_class" {
  type    = string
  default = "PriceClass_100"
}
variable "tags" { type = map(string) }

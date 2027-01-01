output "certificate_arn" {
  description = "Issued ACM certificate ARN for the ALB HTTPS listener."
  value       = aws_acm_certificate_validation.ticketflow.certificate_arn
}

output "route53_hosted_zone_id" {
  description = "Public Route 53 hosted zone used for validation and alias records."
  value       = var.hosted_zone_id
}

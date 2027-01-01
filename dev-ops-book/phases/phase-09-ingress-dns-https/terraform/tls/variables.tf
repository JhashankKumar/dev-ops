variable "aws_region" {
  description = "AWS region containing the ALB and ACM certificate."
  type        = string
  default     = "us-east-1"
}

variable "domain_name" {
  description = "Exact public hostname for the TicketFlow frontend."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$", var.domain_name))
    error_message = "domain_name must be a lowercase public DNS hostname."
  }
}

variable "hosted_zone_id" {
  description = "Existing Route 53 public hosted zone ID that owns domain_name."
  type        = string

  validation {
    condition     = can(regex("^Z[A-Z0-9]+$", var.hosted_zone_id))
    error_message = "hosted_zone_id must be an existing Route 53 zone ID."
  }
}

variable "alb_alias" {
  description = "Optional ALB DNS name and canonical zone ID, set after Ingress creates the ALB."
  type = object({
    dns_name = string
    zone_id  = string
  })
  default = null

  validation {
    condition = var.alb_alias == null ? true : (
      can(regex("^[a-z0-9.-]+\\.elb\\.amazonaws\\.com$", var.alb_alias.dns_name))
      && can(regex("^Z[A-Z0-9]+$", var.alb_alias.zone_id))
    )
    error_message = "alb_alias must contain the ALB DNS name and its canonical hosted zone ID."
  }
}

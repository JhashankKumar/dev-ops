provider "aws" {
  region = var.aws_region
}

data "aws_route53_zone" "public" {
  zone_id      = var.hosted_zone_id
  private_zone = false
}

resource "aws_acm_certificate" "ticketflow" {
  domain_name       = var.domain_name
  validation_method = "DNS"

  lifecycle {
    create_before_destroy = true

    precondition {
      condition = (
        trimsuffix(data.aws_route53_zone.public.name, ".") == var.domain_name
        || endswith(
          var.domain_name,
          ".${trimsuffix(data.aws_route53_zone.public.name, ".")}"
        )
      )
      error_message = "domain_name must be the hosted zone name or one of its subdomains."
    }
  }

  tags = {
    Name    = "ticketflow-frontend"
    Project = "TicketFlow"
  }
}

locals {
  validation_records = {
    for option in aws_acm_certificate.ticketflow.domain_validation_options :
    option.domain_name => {
      name   = option.resource_record_name
      record = option.resource_record_value
      type   = option.resource_record_type
    }
  }
}

resource "aws_route53_record" "certificate_validation" {
  for_each = local.validation_records

  zone_id         = var.hosted_zone_id
  name            = each.value.name
  type            = each.value.type
  ttl             = 60
  records         = [each.value.record]
  allow_overwrite = true
}

resource "aws_acm_certificate_validation" "ticketflow" {
  certificate_arn = aws_acm_certificate.ticketflow.arn
  validation_record_fqdns = [
    for record in aws_route53_record.certificate_validation : record.fqdn
  ]
}

resource "aws_route53_record" "frontend_alias" {
  count = var.alb_alias == null ? 0 : 1

  zone_id = var.hosted_zone_id
  name    = var.domain_name
  type    = "A"

  alias {
    name                   = var.alb_alias.dns_name
    zone_id                = var.alb_alias.zone_id
    evaluate_target_health = true
  }
}

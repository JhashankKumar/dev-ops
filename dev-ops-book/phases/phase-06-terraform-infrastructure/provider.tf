provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "TicketFlow"
      Environment = var.project_name
      ManagedBy   = "Terraform"
    }
  }
}

data "aws_availability_zones" "available" {
  state = "available"
}

data "aws_caller_identity" "current" {}

locals {
  network_plan = jsondecode(file("${path.module}/../phase-05-aws-foundations/network/network-plan.json"))
  service_catalog = jsondecode(
    file("${path.module}/../phase-01-foundations/architecture/service-catalog.json")
  )
  availability_zones = slice(
    data.aws_availability_zones.available.names,
    0,
    local.network_plan.availabilityZones
  )

  subnets = {
    for subnet in local.network_plan.subnets :
    subnet.name => merge(subnet, {
      availability_zone_name = local.availability_zones[subnet.availabilityZone - 1]
    })
  }

  public_subnets = {
    for name, subnet in local.subnets : name => subnet
    if subnet.tier == "public"
  }

  application_subnets = {
    for name, subnet in local.subnets : name => subnet
    if subnet.tier == "application"
  }

  data_subnets = {
    for name, subnet in local.subnets : name => subnet
    if subnet.tier == "data"
  }

  nat_gateway_by_az = {
    for name, subnet in local.public_subnets :
    tostring(subnet.availabilityZone) => name
  }

  cluster_name = "${var.project_name}-eks"
}

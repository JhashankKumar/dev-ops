resource "aws_vpc" "ticketflow" {
  cidr_block           = local.network_plan.vpcCidr
  enable_dns_support   = true
  enable_dns_hostnames = true

  lifecycle {
    precondition {
      condition     = local.network_plan.region == var.aws_region
      error_message = "The Phase 5 network plan region must match aws_region."
    }

    precondition {
      condition     = length(data.aws_availability_zones.available.names) >= local.network_plan.availabilityZones
      error_message = "The selected region must have the number of AZs required by the network plan."
    }
  }

  tags = {
    Name = "${var.project_name}-vpc"
  }
}

resource "aws_internet_gateway" "ticketflow" {
  vpc_id = aws_vpc.ticketflow.id

  tags = {
    Name = "${var.project_name}-igw"
  }
}

resource "aws_subnet" "public" {
  for_each = local.public_subnets

  vpc_id                  = aws_vpc.ticketflow.id
  cidr_block              = each.value.cidr
  availability_zone       = each.value.availability_zone_name
  map_public_ip_on_launch = false

  tags = {
    Name                                          = "${var.project_name}-${each.key}"
    "kubernetes.io/cluster/${local.cluster_name}" = "shared"
    "kubernetes.io/role/elb"                      = "1"
    Tier                                          = "public"
  }
}

resource "aws_subnet" "application" {
  for_each = local.application_subnets

  vpc_id                  = aws_vpc.ticketflow.id
  cidr_block              = each.value.cidr
  availability_zone       = each.value.availability_zone_name
  map_public_ip_on_launch = false

  tags = {
    Name                                          = "${var.project_name}-${each.key}"
    "kubernetes.io/cluster/${local.cluster_name}" = "shared"
    "kubernetes.io/role/internal-elb"             = "1"
    Tier                                          = "application"
  }
}

resource "aws_subnet" "data" {
  for_each = local.data_subnets

  vpc_id                  = aws_vpc.ticketflow.id
  cidr_block              = each.value.cidr
  availability_zone       = each.value.availability_zone_name
  map_public_ip_on_launch = false

  tags = {
    Name = "${var.project_name}-${each.key}"
    Tier = "data"
  }
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.ticketflow.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.ticketflow.id
  }

  tags = {
    Name = "${var.project_name}-public"
  }
}

resource "aws_route_table_association" "public" {
  for_each = aws_subnet.public

  subnet_id      = each.value.id
  route_table_id = aws_route_table.public.id
}

resource "aws_eip" "nat" {
  for_each = aws_subnet.public

  domain = "vpc"

  depends_on = [aws_internet_gateway.ticketflow]

  tags = {
    Name = "${var.project_name}-${each.key}-nat"
  }
}

resource "aws_nat_gateway" "ticketflow" {
  for_each = aws_subnet.public

  allocation_id = aws_eip.nat[each.key].id
  subnet_id     = each.value.id

  depends_on = [aws_internet_gateway.ticketflow]

  tags = {
    Name = "${var.project_name}-${each.key}-nat"
  }
}

resource "aws_route_table" "application" {
  for_each = aws_subnet.application

  vpc_id = aws_vpc.ticketflow.id

  tags = {
    Name = "${var.project_name}-${each.key}"
  }
}

resource "aws_route" "application_egress" {
  for_each = aws_subnet.application

  route_table_id         = aws_route_table.application[each.key].id
  destination_cidr_block = "0.0.0.0/0"
  nat_gateway_id = aws_nat_gateway.ticketflow[
    local.nat_gateway_by_az[tostring(local.application_subnets[each.key].availabilityZone)]
  ].id
}

resource "aws_route_table_association" "application" {
  for_each = aws_subnet.application

  subnet_id      = each.value.id
  route_table_id = aws_route_table.application[each.key].id
}

resource "aws_route_table" "data" {
  for_each = aws_subnet.data

  vpc_id = aws_vpc.ticketflow.id

  tags = {
    Name = "${var.project_name}-${each.key}"
  }
}

resource "aws_route_table_association" "data" {
  for_each = aws_subnet.data

  subnet_id      = each.value.id
  route_table_id = aws_route_table.data[each.key].id
}

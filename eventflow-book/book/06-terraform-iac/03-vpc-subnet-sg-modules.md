# Phase 06 • Page 6.3 — VPC, Subnet & Security Group Modules

> **Goal:** Codify EventFlow's three-tier VPC (`us-east-1a/b`), NAT routing, S3 Gateway Endpoint, and identity-chained Security Groups (`:3000`, `:4000`, `:5432`, `:6379`) as reusable Terraform HCL modules.

A **VPC** is an isolated network in AWS. **Subnets** divide it into address ranges, and route tables decide where traffic from those subnets can go. **Security Groups** are stateful network rules attached to resources; referencing another group's identity limits traffic to members of that group instead of a broad IP range.

---

## Mental Model / Visual Diagram

```text
module.vpc (outputs: vpc_id, public_subnet_ids, app_subnet_ids, data_subnet_ids)
     │
     ▼ (passes vpc_id)
module.security_groups
  ├── alb_sg_id        (in: :80/:443 from 0.0.0.0/0   │ out: :3000/:4000 to eks_nodes)
  ├── eks_nodes_sg_id  (in: :3000/:4000 from alb_sg   │ self: pod-to-pod / :5000 worker)
  ├── rds_sg_id        (in: :5432 from eks_nodes_sg   │ NO internet CIDR!)
  └── redis_sg_id      (in: :6379 from eks_nodes_sg   │ NO internet CIDR!)
```

The VPC module exports identifiers for the network tiers. The security-groups module uses the VPC ID to create a traffic chain: public ingress reaches the application ports through the ALB group, and database and Redis ingress is limited to the EKS node group. The data subnets have no internet route.

---

## Hands-On Implementation

The HCL below describes network resources; it does not create them on its own. Before applying a plan, review the proposed subnet, route, and access-rule changes, especially because changing a live subnet CIDR can force replacement (see the gotchas below).

### 1. VPC Module (`infra/terraform/modules/vpc/`)

The VPC resources below create public, private application, and isolated data subnets across the configured availability zones. NAT gateways provide outbound routing for app subnets, while the data route table has no internet route. The S3 Gateway Endpoint gives app route tables a path to S3 without sending that traffic through NAT.

**`variables.tf`:**

```hcl
variable "name" { type = string }
variable "vpc_cidr" { type = string }
variable "azs" { type = list(string) }
variable "single_nat_gateway" { type = bool }
variable "cluster_name" { type = string }
```

**`main.tf`:**

```hcl
resource "aws_vpc" "this" {
  cidr_block           = var.vpc_cidr
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = { Name = "${var.name}-vpc" }
}

resource "aws_internet_gateway" "this" {
  vpc_id = aws_vpc.this.id
  tags   = { Name = "${var.name}-igw" }
}

# Public subnets (ALB + NAT GW)
resource "aws_subnet" "public" {
  count                   = length(var.azs)
  vpc_id                  = aws_vpc.this.id
  availability_zone       = var.azs[count.index]
  cidr_block              = cidrsubnet(var.vpc_cidr, 8, count.index + 1)
  map_public_ip_on_launch = false

  tags = {
    Name                                        = "${var.name}-pub-${var.azs[count.index]}"
    "kubernetes.io/role/elb"                    = "1"
    "kubernetes.io/cluster/${var.cluster_name}" = "shared"
  }
}

# Private App subnets (EKS nodes: web :3000, booking-api :4000, ticket-worker :5000)
resource "aws_subnet" "app" {
  count             = length(var.azs)
  vpc_id            = aws_vpc.this.id
  availability_zone = var.azs[count.index]
  cidr_block        = cidrsubnet(var.vpc_cidr, 8, count.index + 10)

  tags = {
    Name                                        = "${var.name}-app-${var.azs[count.index]}"
    "kubernetes.io/role/internal-elb"           = "1"
    "kubernetes.io/cluster/${var.cluster_name}" = "shared"
  }
}

# Isolated Data subnets (RDS :5432 + Redis :6379 — zero internet route)
resource "aws_subnet" "data" {
  count             = length(var.azs)
  vpc_id            = aws_vpc.this.id
  availability_zone = var.azs[count.index]
  cidr_block        = cidrsubnet(var.vpc_cidr, 8, count.index + 20)

  tags = {
    Name = "${var.name}-data-${var.azs[count.index]}"
  }
}

locals {
  nat_count = var.single_nat_gateway ? 1 : length(var.azs)
}

resource "aws_eip" "nat" {
  count  = local.nat_count
  domain = "vpc"
  tags   = { Name = "${var.name}-nat-eip-${count.index}" }
}

resource "aws_nat_gateway" "this" {
  count         = local.nat_count
  allocation_id = aws_eip.nat[count.index].id
  subnet_id     = aws_subnet.public[count.index].id
  depends_on    = [aws_internet_gateway.this]
  tags          = { Name = "${var.name}-nat-${count.index}" }
}

# Route tables
resource "aws_route_table" "public" {
  vpc_id = aws_vpc.this.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.this.id
  }
  tags = { Name = "${var.name}-rt-public" }
}

resource "aws_route_table_association" "public" {
  count          = length(aws_subnet.public)
  subnet_id      = aws_subnet.public[count.index].id
  route_table_id = aws_route_table.public.id
}

resource "aws_route_table" "app" {
  count  = local.nat_count
  vpc_id = aws_vpc.this.id
  route {
    cidr_block     = "0.0.0.0/0"
    nat_gateway_id = aws_nat_gateway.this[count.index].id
  }
  tags = { Name = "${var.name}-rt-app-${count.index}" }
}

resource "aws_route_table_association" "app" {
  count          = length(aws_subnet.app)
  subnet_id      = aws_subnet.app[count.index].id
  route_table_id = aws_route_table.app[var.single_nat_gateway ? 0 : count.index].id
}

resource "aws_route_table" "data" {
  vpc_id = aws_vpc.this.id
  tags   = { Name = "${var.name}-rt-data-isolated" }
}

resource "aws_route_table_association" "data" {
  count          = length(aws_subnet.data)
  subnet_id      = aws_subnet.data[count.index].id
  route_table_id = aws_route_table.data.id
}

# Free S3 Gateway Endpoint cuts NAT fees for ECR image layers
resource "aws_vpc_endpoint" "s3" {
  vpc_id            = aws_vpc.this.id
  service_name      = "com.amazonaws.us-east-1.s3"
  vpc_endpoint_type = "Gateway"
  route_table_ids   = aws_route_table.app[*].id
  tags              = { Name = "${var.name}-vpce-s3" }
}
```

**`outputs.tf`:**

These outputs let environment roots and other modules refer to the network and subnet IDs without reaching into this module's resources directly.

```hcl
output "vpc_id" { value = aws_vpc.this.id }
output "public_subnet_ids" { value = aws_subnet.public[*].id }
output "app_subnet_ids" { value = aws_subnet.app[*].id }
output "data_subnet_ids" { value = aws_subnet.data[*].id }
```

### 2. Security Groups Module (`infra/terraform/modules/security-groups/`)

The standalone ingress and egress rule resources express the intended relationships between groups without placing cross-references inside inline rules. In the rules below, public HTTP/HTTPS reaches the ALB, only the web and API ports are allowed from the ALB to EKS nodes, and RDS/Redis accept traffic from EKS nodes on their service ports.

**`variables.tf`:**

```hcl
variable "name" { type = string }
variable "vpc_id" { type = string }
```

**`main.tf`:**

```hcl
resource "aws_security_group" "alb" {
  name        = "${var.name}-sg-alb"
  description = "Public ALB for EventFlow HTTPS traffic"
  vpc_id      = var.vpc_id
  tags        = { Name = "${var.name}-sg-alb" }
}

resource "aws_vpc_security_group_ingress_rule" "alb_https" {
  security_group_id = aws_security_group.alb.id
  cidr_ipv4         = "0.0.0.0/0"
  from_port         = 443
  to_port           = 443
  ip_protocol       = "tcp"
}

resource "aws_vpc_security_group_ingress_rule" "alb_http" {
  security_group_id = aws_security_group.alb.id
  cidr_ipv4         = "0.0.0.0/0"
  from_port         = 80
  to_port           = 80
  ip_protocol       = "tcp"
}

resource "aws_security_group" "eks_nodes" {
  name        = "${var.name}-sg-eks-nodes"
  description = "EKS worker nodes running web, booking-api, ticket-worker"
  vpc_id      = var.vpc_id
  tags        = { Name = "${var.name}-sg-eks-nodes" }
}

# Only web (:3000) and booking-api (:4000) reachable from ALB; worker (:5000) stays private
resource "aws_vpc_security_group_ingress_rule" "eks_from_alb_web" {
  security_group_id            = aws_security_group.eks_nodes.id
  referenced_security_group_id = aws_security_group.alb.id
  from_port                    = 3000
  to_port                      = 3000
  ip_protocol                  = "tcp"
}

resource "aws_vpc_security_group_ingress_rule" "eks_from_alb_api" {
  security_group_id            = aws_security_group.eks_nodes.id
  referenced_security_group_id = aws_security_group.alb.id
  from_port                    = 4000
  to_port                      = 4000
  ip_protocol                  = "tcp"
}

resource "aws_vpc_security_group_ingress_rule" "eks_self" {
  security_group_id            = aws_security_group.eks_nodes.id
  referenced_security_group_id = aws_security_group.eks_nodes.id
  ip_protocol                  = "-1"
}

resource "aws_vpc_security_group_egress_rule" "eks_all_out" {
  security_group_id = aws_security_group.eks_nodes.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
}

resource "aws_vpc_security_group_egress_rule" "alb_to_eks_web" {
  security_group_id            = aws_security_group.alb.id
  referenced_security_group_id = aws_security_group.eks_nodes.id
  from_port                    = 3000
  to_port                      = 3000
  ip_protocol                  = "tcp"
}

resource "aws_vpc_security_group_egress_rule" "alb_to_eks_api" {
  security_group_id            = aws_security_group.alb.id
  referenced_security_group_id = aws_security_group.eks_nodes.id
  from_port                    = 4000
  to_port                      = 4000
  ip_protocol                  = "tcp"
}

resource "aws_security_group" "rds" {
  name        = "${var.name}-sg-rds"
  description = "RDS PostgreSQL 16 private database"
  vpc_id      = var.vpc_id
  tags        = { Name = "${var.name}-sg-rds" }
}

resource "aws_vpc_security_group_ingress_rule" "rds_from_eks" {
  security_group_id            = aws_security_group.rds.id
  referenced_security_group_id = aws_security_group.eks_nodes.id
  from_port                    = 5432
  to_port                      = 5432
  ip_protocol                  = "tcp"
}

resource "aws_security_group" "redis" {
  name        = "${var.name}-sg-redis"
  description = "ElastiCache Redis 7 seat locks and queue"
  vpc_id      = var.vpc_id
  tags        = { Name = "${var.name}-sg-redis" }
}

resource "aws_vpc_security_group_ingress_rule" "redis_from_eks" {
  security_group_id            = aws_security_group.redis.id
  referenced_security_group_id = aws_security_group.eks_nodes.id
  from_port                    = 6379
  to_port                      = 6379
  ip_protocol                  = "tcp"
}
```

**`outputs.tf`:**

```hcl
output "alb_sg_id" { value = aws_security_group.alb.id }
output "eks_nodes_sg_id" { value = aws_security_group.eks_nodes.id }
output "rds_sg_id" { value = aws_security_group.rds.id }
output "redis_sg_id" { value = aws_security_group.redis.id }
```

---

## Verification Checklist

Run formatting and validation from the dev root. Formatting checks HCL layout; `terraform validate` checks whether the Terraform configuration is structurally valid. Neither command applies the network changes or proves that AWS accepts them at runtime. Although the checklist also mentions checking for zero inline `ingress {}`/`egress {}` blocks, the commands shown do not perform that search; verify that requirement by reviewing the HCL.

```bash
cd infra/terraform/envs/dev
terraform fmt -check -recursive ../..
terraform validate
```

`Success! The configuration is valid.` means Terraform accepted the configuration syntax and structure. It is not a success message for creating a VPC or testing network reachability; those outcomes require an approved apply and separate runtime checks.

**Expected output:**

```text
Success! The configuration is valid.
```

---

## Production Gotchas

1. **Circular dependency errors when defining inline SG rules.**
   - *Symptom:* Terraform throws `Error: Cycle: module.security_groups.aws_security_group.alb, ...eks_nodes` when `alb` egress references `eks_nodes` and `eks_nodes` ingress references `alb`.
   - *Fix:* Always use standalone `aws_vpc_security_group_ingress_rule` and `aws_vpc_security_group_egress_rule` resources (as written above).
2. **Using `cidrsubnet(var.vpc_cidr, 8, ...)` with overlapping indices.**
   - *Symptom:* AWS rejects subnet creation with `InvalidSubnet.Conflict`.
   - *Fix:* Reserve non-overlapping offset bands: `+1..9` for public, `+10..19` for private app, `+20..29` for isolated data.
3. **Destroying and recreating subnets when changing tags only? No — changing `cidr_block` forces replacement.**
   - *Symptom:* Modifying subnet CIDR offsets after EKS/RDS exist triggers catastrophic `Forces replacement`.
   - *Fix:* Freeze CIDR bands before Phase 08; never renumber subnets with live stateful workloads attached.

## Takeaways

- Subnet placement and route tables define which network tiers can reach the internet; security-group references constrain service-to-service access.
- Treat subnet CIDR changes as potentially destructive and inspect the plan before applying.
- Next: [add the ECR, RDS, and EKS modules](04-rds-ecr-eks-modules.md).

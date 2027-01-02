# Phase 06 • Page 6.2 — Modular Repository Layout (`modules/` & `envs/`)

> **Goal:** Organize EventFlow's Terraform codebase into reusable modules under `infra/terraform/modules/` and isolated environment roots (`dev`, `staging`, `prod`) with pinned provider versions and consistent AWS tags.

Terraform **modules** are reusable groups of resource definitions. An environment **root** is the top-level configuration that selects and connects those modules for `dev`, `staging`, or `prod`. Keeping the reusable definitions separate from environment-specific values reduces duplication while making each environment's choices visible for review.

---

## Mental Model / Visual Diagram

```text
infra/terraform/
├── modules/                 (Reusable blueprints — ZERO hardcoded env values)
│   ├── vpc/                 (CIDR, public/app/data subnets, IGW, NAT, route tables)
│   ├── security-groups/     (sg-alb -> sg-eks-nodes -> sg-rds :5432, sg-redis :6379)
│   ├── ecr/                 (web, booking-api, ticket-worker immutable repos)
│   ├── rds/                 (PostgreSQL 16 in data subnets, Multi-AZ toggle)
│   └── eks/                 (EKS cluster + managed node group in private app subnets)
└── envs/                    (Isolated state files — compose modules per environment)
    ├── dev/                 (1 NAT, db.t4g.micro, 2x t3.medium, single-AZ)
    ├── staging/             (1 NAT, db.t4g.small, 2x t3.medium, single-AZ)
    └── prod/                (2 NATs, db.r6g.large Multi-AZ, 3x m6i.large)
```

The `modules/` entries describe reusable building blocks; the `envs/` entries choose settings and keep state separate. The sample sizes illustrate the configured environment differences, not a recommendation to deploy them without reviewing cost and a Terraform plan.

![Terraform Module Dependency Graph for EventFlow](../../assets/diagrams/phase-06/terraform-module-graph.svg)

---

## Hands-On Implementation

The examples below lay out the Terraform source. They do not create AWS resources until a reviewed plan is applied.

### 1. Scaffold the Directory Structure

Create the module and environment directories first. This command only creates local directories.

```bash
mkdir -p infra/terraform/modules/{vpc,security-groups,ecr,rds,eks}
mkdir -p infra/terraform/envs/{dev,staging,prod}
```

### 2. Pin Terraform & AWS Provider (`versions.tf` and `providers.tf`)

Place identical `versions.tf` and `providers.tf` inside each environment root (`envs/dev/`, `envs/staging/`, `envs/prod/`). The version constraints limit which Terraform and AWS provider versions can run this configuration; the provider's default tags keep project, environment, management, and region metadata consistent.

```hcl
# infra/terraform/envs/dev/versions.tf
terraform {
  required_version = ">= 1.10.0, < 2.0.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.80"
    }
  }
}
```

```hcl
# infra/terraform/envs/dev/providers.tf
provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "eventflow"
      Environment = var.env
      ManagedBy   = "terraform"
      Region      = var.aws_region
    }
  }
}
```

### 3. Environment Variables (`variables.tf` & `terraform.tfvars`)

Variables define the inputs that can differ between environments. The validation rules reject unsupported region or environment names; `terraform.tfvars` supplies the selected values for a particular root.

```hcl
# infra/terraform/envs/dev/variables.tf
variable "aws_region" {
  type        = string
  default     = "us-east-1"
  description = "Locked EventFlow AWS region."

  validation {
    condition     = var.aws_region == "us-east-1"
    error_message = "EventFlow mandates us-east-1 across all environments."
  }
}

variable "env" {
  type        = string
  description = "Environment name: dev, staging, or prod."

  validation {
    condition     = contains(["dev", "staging", "prod"], var.env)
    error_message = "env must be one of: dev, staging, prod."
  }
}

variable "vpc_cidr" {
  type    = string
  default = "10.0.0.0/16"
}

variable "single_nat_gateway" {
  type    = bool
  default = true
}

variable "rds_instance_class" {
  type    = string
  default = "db.t4g.micro"
}

variable "rds_multi_az" {
  type    = bool
  default = false
}

variable "eks_node_instance_types" {
  type    = list(string)
  default = ["t3.medium"]
}

variable "eks_desired_size" {
  type    = number
  default = 2
}
```

```hcl
# infra/terraform/envs/dev/terraform.tfvars
aws_region              = "us-east-1"
env                     = "dev"
vpc_cidr                = "10.0.0.0/16"
single_nat_gateway      = true
rds_instance_class      = "db.t4g.micro"
rds_multi_az            = false
eks_node_instance_types = ["t3.medium"]
eks_desired_size        = 2
```

For `infra/terraform/envs/prod/terraform.tfvars`, override sizing and resilience without modifying a single module line:

```hcl
# infra/terraform/envs/prod/terraform.tfvars
aws_region              = "us-east-1"
env                     = "prod"
vpc_cidr                = "10.2.0.0/16"
single_nat_gateway      = false
rds_instance_class      = "db.r6g.large"
rds_multi_az            = true
eks_node_instance_types = ["m6i.large"]
eks_desired_size        = 3
```

### 4. Wire Modules in `envs/dev/main.tf`

The root passes each module the values it needs and passes outputs between dependent modules. For example, the security-groups module receives the VPC ID, and the RDS/EKS modules receive the corresponding subnet IDs and security-group IDs. This is the composition layer; the resource details remain in their modules.

```hcl
# infra/terraform/envs/dev/main.tf
module "vpc" {
  source = "../../modules/vpc"

  name               = "eventflow-${var.env}"
  vpc_cidr           = var.vpc_cidr
  azs                = ["us-east-1a", "us-east-1b"]
  single_nat_gateway = var.single_nat_gateway
  cluster_name       = "eventflow-${var.env}-eks"
}

module "security_groups" {
  source = "../../modules/security-groups"

  name   = "eventflow-${var.env}"
  vpc_id = module.vpc.vpc_id
}

module "ecr" {
  source = "../../modules/ecr"

  repositories = [
    "eventflow/web",
    "eventflow/booking-api",
    "eventflow/ticket-worker",
  ]
}

module "rds" {
  source = "../../modules/rds"

  name               = "eventflow-${var.env}-pg"
  instance_class     = var.rds_instance_class
  multi_az           = var.rds_multi_az
  deletion_protection = var.env == "prod"
  subnet_ids         = module.vpc.data_subnet_ids
  security_group_ids = [module.security_groups.rds_sg_id]
}

module "eks" {
  source = "../../modules/eks"

  cluster_name       = "eventflow-${var.env}-eks"
  subnet_ids         = module.vpc.app_subnet_ids
  node_sg_id         = module.security_groups.eks_nodes_sg_id
  instance_types     = var.eks_node_instance_types
  desired_size       = var.eks_desired_size
  min_size           = 2
  max_size           = var.env == "prod" ? 6 : 3
}
```

### 5. Why Directory-Per-Env Beats Terraform Workspaces

An environment directory makes the backend and variable files for each environment explicit. Workspaces can still suit short-lived preview environments, but the comparison below explains why this playbook uses separate roots for its long-lived environments.

| Criterion | Separate `envs/{dev,staging,prod}` Directories | Terraform Workspaces |
| --- | --- | --- |
| Blast radius | Isolated backend keys, explicit `cd`/flag | Easy to run `apply` in wrong workspace |
| Diff visibility | Clear side-by-side `tfvars` in PR review | Hidden conditional logic (`terraform.workspace == "prod"`) |
| IAM isolation | Separate AWS account or state prefix per env | Shared backend credentials |
| Best fit | EventFlow `dev`/`staging`/`prod` | Ephemeral PR preview stacks |

---

## Verification Checklist

Formatting checks catch inconsistent HCL before review. A successful `fmt -check` exits with code 0 and prints no changes; the two `ls` commands should list the expected module names and environment roots. These checks confirm local layout and formatting, not that AWS resources have been created.

```bash
# 1. Check formatting recursively (must exit 0 with no diff)
terraform fmt -check -recursive infra/terraform

# 2. Verify all 5 modules and 3 environment roots exist
ls -1 infra/terraform/modules
ls -1 infra/terraform/envs
```

The two listings show the five module directories and the three environment roots. Compare the names with the expected output; the commands check directory presence, not whether each directory contains a complete Terraform module.

**Expected output:**

```text
ecr
eks
rds
security-groups
vpc
dev
prod
staging
```

---

## Production Gotchas

1. **Unpinned provider versions causing sudden breaking diffs.**
   - *Symptom:* Running `terraform init -upgrade` pulls AWS provider v6.x and renames arguments across every module unexpectedly.
   - *Fix:* Commit `.terraform.lock.hcl` to Git for every environment root and constrain `version = "~> 5.80"` in `versions.tf`.
2. **Hardcoding `us-east-1` or `env = "dev"` inside a shared module.**
   - *Symptom:* Reusing `modules/rds` for `prod` creates duplicate DB names (`eventflow-dev-pg`) or collides on subnet group names.
   - *Fix:* Parameterize every resource name with `var.name` / `var.env` and enforce `us-east-1` via a `validation` block in the root `variables.tf`.
3. **Leaving `provider "aws"` blocks inside child modules.**
   - *Symptom:* Terraform refuses to allow `for_each`, `count`, or `depends_on` on module calls.
   - *Fix:* Declare `provider "aws"` **only** in root `envs/<env>/providers.tf` — modules inherit it automatically.

## Takeaways

- Keep shared resource logic in modules and environment choices in separate roots and variable files.
- Review the environment values and plan before provisioning; distinct roots and backend keys limit accidental cross-environment changes.
- Next: [define the VPC, subnet, and Security Group modules](03-vpc-subnet-sg-modules.md).

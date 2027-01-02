# Phase 06 • Page 6.4 — ECR, RDS PostgreSQL 16 & EKS Modules

> **Goal:** Complete EventFlow's Terraform module library with immutable Amazon ECR repositories, private RDS PostgreSQL 16 (`:5432`) with Secrets Manager passwords, and an Amazon EKS cluster running worker nodes inside private app subnets in `us-east-1`.

Amazon **ECR** stores container images, **RDS** provides the managed PostgreSQL database, and **EKS** runs the managed Kubernetes control plane and worker nodes. The environment root wires these services to the network created in the preceding note. The code here describes resources; an apply can create billable AWS infrastructure.

---

## Mental Model / Visual Diagram

```text
envs/{dev,staging,prod}/main.tf
  ├── module.ecr  ──▶ eventflow/web · booking-api · ticket-worker (IMMUTABLE + scanOnPush)
  ├── module.rds  ──▶ RDS PostgreSQL 16 (:5432, data subnets, Secrets Manager master password)
  └── module.eks  ──▶ EKS Control Plane (AWS managed)
                        └── Managed Node Group (private app subnets, IAM least-privilege roles)
```

The root composes three modules: image repositories for the EventFlow services, a private database in the data subnets, and an EKS cluster whose worker nodes use the private app subnets.

---

## Hands-On Implementation

Before provisioning, review the saved plan for replacements, deletion, sizing, and access changes. Use the plan, apply, and cost review gates in [Page 6.5](05-plan-apply-drift-cost.md); do not treat a successful validation as approval to create these resources.

### 1. ECR Module (`infra/terraform/modules/ecr/`)

The ECR module creates one repository per supplied name. Immutable tags prevent an existing image tag from being overwritten; scan-on-push and the lifecycle policy provide the configured image checks and retention behavior.

**`variables.tf`:**

```hcl
variable "repositories" {
  type        = list(string)
  description = "List of EventFlow ECR repository names."
}
```

**`main.tf`:**

```hcl
resource "aws_ecr_repository" "this" {
  for_each             = toset(var.repositories)
  name                 = each.value
  image_tag_mutability = "IMMUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }

  encryption_configuration {
    encryption_type = "AES256"
  }
}

resource "aws_ecr_lifecycle_policy" "this" {
  for_each   = aws_ecr_repository.this
  repository = each.value.name

  policy = jsonencode({
    rules = [
      {
        rulePriority = 1
        description  = "Expire untagged images older than 7 days"
        selection = {
          tagStatus   = "untagged"
          countType   = "sinceImagePushed"
          countUnit   = "days"
          countNumber = 7
        }
        action = { type = "expire" }
      },
      {
        rulePriority = 2
        description  = "Retain last 20 tagged images"
        selection = {
          tagStatus     = "tagged"
          tagPrefixList = ["sha-", "v", "release-"]
          countType     = "imageCountMoreThan"
          countNumber   = 20
        }
        action = { type = "expire" }
      }
    ]
  })
}
```

**`outputs.tf`:**

The output map exposes each repository URL for consumers such as deployment configuration.

```hcl
output "repository_urls" {
  value = { for k, v in aws_ecr_repository.this : k => v.repository_url }
}
```

### 2. RDS PostgreSQL 16 Module (`infra/terraform/modules/rds/`)

The RDS module places the database in the supplied subnet group, makes it private, and enables AWS-managed master-password storage in Secrets Manager. The `multi_az` input also selects the backup-retention period shown in the configuration.

**`variables.tf`:**

```hcl
variable "name" { type = string }
variable "instance_class" { type = string }
variable "multi_az" { type = bool }
variable "deletion_protection" { type = bool }
variable "subnet_ids" { type = list(string) }
variable "security_group_ids" { type = list(string) }
```

**`main.tf`:**

```hcl
resource "aws_db_subnet_group" "this" {
  name       = "${var.name}-subnets"
  subnet_ids = var.subnet_ids
  tags       = { Name = "${var.name}-subnets" }
}

resource "aws_db_instance" "this" {
  identifier                  = var.name
  engine                      = "postgres"
  engine_version              = "16.4"
  instance_class              = var.instance_class
  allocated_storage           = 20
  max_allocated_storage       = 100
  storage_type                = "gp3"
  storage_encrypted           = true
  db_name                     = "eventflow"
  username                    = "eventflow_admin"
  manage_master_user_password = true
  port                        = 5432

  db_subnet_group_name   = aws_db_subnet_group.this.name
  vpc_security_group_ids = var.security_group_ids
  publicly_accessible    = false
  multi_az               = var.multi_az

  backup_retention_period   = var.multi_az ? 30 : 7
  skip_final_snapshot       = !var.deletion_protection
  final_snapshot_identifier = var.deletion_protection ? "${var.name}-final" : null
  deletion_protection       = var.deletion_protection
  copy_tags_to_snapshot     = true
  auto_minor_version_upgrade = true
}
```

**`outputs.tf`:**

These outputs expose connection metadata and the ARN of the generated master-user secret. The secret value itself is not included in these outputs.

```hcl
output "endpoint" { value = aws_db_instance.this.endpoint }
output "address" { value = aws_db_instance.this.address }
output "port" { value = aws_db_instance.this.port }
output "master_user_secret_arn" { value = aws_db_instance.this.master_user_secret[0].secret_arn }
```

### 3. EKS Cluster Module (`infra/terraform/modules/eks/`)

The cluster role is for the EKS control plane; the node role is for EC2 worker nodes. The attached policies grant the listed cluster, worker, CNI, and ECR-read permissions. The launch template requires IMDSv2, and the node group is configured in the supplied private app subnets.

**`variables.tf`:**

```hcl
variable "cluster_name" { type = string }
variable "kubernetes_version" {
  type    = string
  default = "1.31"
}
variable "subnet_ids" { type = list(string) }
variable "node_sg_id" { type = string }
variable "instance_types" { type = list(string) }
variable "desired_size" { type = number }
variable "min_size" { type = number }
variable "max_size" { type = number }
```

**`main.tf`:**

```hcl
data "aws_iam_policy_document" "eks_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["eks.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "cluster" {
  name               = "${var.cluster_name}-cluster-role"
  assume_role_policy = data.aws_iam_policy_document.eks_assume.json
}

resource "aws_iam_role_policy_attachment" "cluster_policy" {
  role       = aws_iam_role.cluster.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonEKSClusterPolicy"
}

resource "aws_eks_cluster" "this" {
  name     = var.cluster_name
  version  = var.kubernetes_version
  role_arn = aws_iam_role.cluster.arn

  vpc_config {
    subnet_ids              = var.subnet_ids
    endpoint_private_access = true
    endpoint_public_access  = true
  }

  access_config {
    authentication_mode                         = "API_AND_CONFIG_MAP"
    bootstrap_cluster_creator_admin_permissions = true
  }

  enabled_cluster_log_types = ["api", "audit", "authenticator"]

  depends_on = [aws_iam_role_policy_attachment.cluster_policy]
}

data "aws_iam_policy_document" "node_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "nodes" {
  name               = "${var.cluster_name}-node-role"
  assume_role_policy = data.aws_iam_policy_document.node_assume.json
}

resource "aws_iam_role_policy_attachment" "node_worker" {
  role       = aws_iam_role.nodes.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonEKSWorkerNodePolicy"
}

resource "aws_iam_role_policy_attachment" "node_cni" {
  role       = aws_iam_role.nodes.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonEKS_CNI_Policy"
}

resource "aws_iam_role_policy_attachment" "node_ecr" {
  role       = aws_iam_role.nodes.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly"
}

resource "aws_launch_template" "nodes" {
  name_prefix = "${var.cluster_name}-nodes-"
  vpc_security_group_ids = [var.node_sg_id]

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required" # Enforce IMDSv2
    http_put_response_hop_limit = 2
  }
}

resource "aws_eks_node_group" "default" {
  cluster_name    = aws_eks_cluster.this.name
  node_group_name = "${var.cluster_name}-ng-default"
  node_role_arn   = aws_iam_role.nodes.arn
  subnet_ids      = var.subnet_ids
  instance_types  = var.instance_types

  scaling_config {
    desired_size = var.desired_size
    min_size     = var.min_size
    max_size     = var.max_size
  }

  launch_template {
    id      = aws_launch_template.nodes.id
    version = "$Latest"
  }

  update_config {
    max_unavailable = 1
  }

  depends_on = [
    aws_iam_role_policy_attachment.node_worker,
    aws_iam_role_policy_attachment.node_cni,
    aws_iam_role_policy_attachment.node_ecr,
  ]
}
```

**`outputs.tf`:**

```hcl
output "cluster_name" { value = aws_eks_cluster.this.name }
output "cluster_endpoint" { value = aws_eks_cluster.this.endpoint }
output "cluster_ca_data" { value = aws_eks_cluster.this.certificate_authority[0].data }
```

---

## Verification Checklist

First validate the Terraform configuration. The `kubectl` checks are a separate, post-apply runtime check: `update-kubeconfig` writes the named cluster context to the local kubeconfig, and `get nodes` asks that cluster for its worker nodes. Reaching that step requires the cluster to exist and the current AWS/Kubernetes identity to have access.

```bash
cd infra/terraform/envs/dev
terraform init
terraform validate

# After apply, verify kubeconfig update works
aws eks update-kubeconfig --region us-east-1 --name eventflow-dev-eks
kubectl get nodes -o wide
```

`Success! The configuration is valid.` confirms configuration validation only. The `Updated context ...` line confirms the local kubeconfig context was updated; it does not by itself prove that nodes are Ready. Review the output of `kubectl get nodes -o wide` for that runtime result.

**Expected output:**

```text
Success! The configuration is valid.
Updated context arn:aws:eks:us-east-1:123456789012:cluster/eventflow-dev-eks in ~/.kube/config
```

---

## Production Gotchas

1. **Pods unable to reach IMDSv2 when `http_put_response_hop_limit = 1`.**
   - *Symptom:* AWS SDK calls inside pods fail with credential timeout errors even when IMDSv2 works from the EC2 host.
   - *Fix:* Set `http_put_response_hop_limit = 2` on the EKS node launch template (included above) so packets traverse the pod veth bridge, and adopt IRSA / EKS Pod Identity for pod-level permissions.
2. **EKS cluster deletion blocked because ALB/ENIs created by Kubernetes still exist.**
   - *Symptom:* `terraform destroy` hangs for 30+ minutes deleting `aws_subnet` or `aws_security_group`.
   - *Fix:* Delete Kubernetes `Ingress` and `LoadBalancer` `Service` resources **first** so AWS Load Balancer Controller cleans up ALBs/target groups before running `terraform destroy`.
3. **Leaving `manage_master_user_password = false` with a plaintext `password` variable.**
   - *Symptom:* Database master password lands in plaintext inside `terraform.tfstate` and plan outputs.
   - *Fix:* Keep `manage_master_user_password = true` so AWS generates and stores the credential directly in Secrets Manager.

## Takeaways

- The modules separate image storage, managed database, and Kubernetes infrastructure while taking network inputs from the earlier modules.
- Validation checks configuration; the post-apply commands check that the cluster context and worker nodes are reachable.
- Next: [review saved plans, detect drift, and apply cost guardrails](05-plan-apply-drift-cost.md).

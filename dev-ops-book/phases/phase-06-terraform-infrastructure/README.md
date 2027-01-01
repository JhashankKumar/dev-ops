# Phase 06: Infrastructure as Code with Terraform

## Outcome

Define a repeatable, two-AZ AWS foundation for TicketFlow: VPC/subnets, EKS control
plane and private managed node group, encrypted Multi-AZ RDS PostgreSQL, a
Secrets Manager-managed database password, and immutable ECR repositories for the
seven services. The code is plan/apply capable, but this guide intentionally does not
apply it or create billable resources.

## Prerequisites

- Terraform 1.10.x
- AWS CLI v2 and the `ticketflow-dev` IAM Identity Center profile from Phase 5
- An approved AWS region with at least two available AZs
- A pre-existing, encrypted, versioned S3 bucket dedicated to Terraform state before
  any shared or production plan/apply

The AWS account must permit EKS, EC2, RDS, KMS, IAM, CloudWatch Logs, and Secrets
Manager resources. Review service quotas and estimated NAT Gateway, EKS, and RDS cost
before applying. Two NAT Gateways and Multi-AZ RDS are intentionally resilient but
not free.

## Architecture and state safety

The subnet CIDRs are loaded directly from the reviewed
[Phase 5 network plan](../phase-05-aws-foundations/network/network-plan.json). The
plan's `region` field must match `aws_region`; update both only after checking CIDR
overlap and region availability. The
cluster API endpoint is private-only; run `kubectl` from an approved network path
(such as a VPN-connected runner or SSM-managed host), not from an arbitrary public
runner. RDS accepts PostgreSQL only from the EKS cluster security group.

Terraform creates a KMS key for RDS and EKS secret encryption. RDS generates its
master password in Secrets Manager; the password is not emitted as a Terraform
output. Terraform state can still contain sensitive metadata and must be kept in the
encrypted, versioned remote backend. Never commit state, plans, credentials, or
`backend.hcl`.

The `s3` backend block is intentionally empty so account-specific bucket names are
not embedded in source. Create `backend.hcl` locally with your approved bucket:

```hcl
bucket       = "your-approved-unique-state-bucket"
key          = "ticketflow/dev/terraform.tfstate"
region       = "us-east-1"
encrypt      = true
use_lockfile = true
```

Replace the example bucket and region; do not use this sample as-is. The bucket must
already have versioning, encryption, public-access blocking, and a restrictive bucket
policy enabled. Terraform 1.10 uses S3 native lock files through `use_lockfile`.

## Select supported versions

The Kubernetes and PostgreSQL versions are required inputs, not stale defaults. Choose
versions currently supported in the target region:

```sh
aws eks describe-cluster-versions --profile ticketflow-dev --region us-east-1
aws rds describe-db-engine-versions \
  --profile ticketflow-dev \
  --region us-east-1 \
  --engine postgres \
  --query 'DBEngineVersions[].EngineVersion' \
  --output table
export TF_VAR_cluster_version="REPLACE_WITH_APPROVED_EKS_VERSION"
export TF_VAR_postgres_engine_version="REPLACE_WITH_APPROVED_POSTGRES_VERSION"
```

The `REPLACE_WITH...` values are shell instructions only; never commit them as values
or use an unverified version. Keep both versions consistent with the region's support
window and any application compatibility tests. Set
`TF_VAR_cluster_admin_role_arn` to the exact IAM role ARN approved for cluster
administration; do not grant the deploying identity implicit cluster-admin access.

## Format and validate without creating resources

From this directory:

```sh
terraform fmt -check -recursive
terraform init -backend=false -input=false
terraform validate
```

`init -backend=false` downloads the pinned provider for local validation without
accessing remote state. It writes the provider lock file; commit
`.terraform.lock.hcl`. No `plan`, `apply`, or AWS resource creation is performed by
these validation commands.

## Shared/production workflow

After review, use an approved, private runner with the SSO role and initialized remote
backend:

```sh
terraform init -input=false -backend-config=backend.hcl
terraform plan -input=false -out=ticketflow.tfplan
terraform show -no-color ticketflow.tfplan
# Apply only after an authorized reviewer approves this exact plan.
terraform apply -input=false ticketflow.tfplan
```

Protect and securely delete the plan file; it may contain sensitive values. Never run
`apply -auto-approve` in a human-reviewed workflow. For teardown, disable RDS deletion
protection only through a reviewed change, preserve the final snapshot, and follow the
organization's data-retention policy.

## Verification

Run formatting and validation exactly as above. Expected: formatter reports no changes
and `terraform validate` prints `Success! The configuration is valid.` Validation
requires provider registry access but does not require AWS credentials with
`-backend=false`. AWS identity/version queries require a valid SSO session.

## Deliberate scope boundary

ALB, Route 53, Redis, RabbitMQ, workload Deployments, and service-specific IAM
identities are added in later phases. ECR repositories use immutable tags, push-time
scanning, and lifecycle cleanup for old untagged images. The `AmazonEKS_CNI_Policy`
is attached to the node role here to make the base node group functional; Phase 8
migrates CNI permissions to a dedicated workload identity. Do not treat the sample
role as the final application permission model.

# Phase 05: AWS Core Foundations

## Outcome

Prepare an AWS account and region safely, establish a non-overlapping two-AZ network
plan, and define the minimum network-inspection permissions. This phase does not
create billable cloud resources; Phase 6 translates the reviewed design into
Terraform.

## Prerequisites

- AWS CLI v2
- An AWS account with billing visibility and IAM Identity Center access
- Python 3.10+ (standard library only)
- A region selected for the later deployment

Do not use the account root user for daily work. Ask the account administrator for a
role through IAM Identity Center; do not create static access keys.

## Set up an AWS CLI profile

Configure SSO interactively (replace the SSO start URL and account values with those
provided by your administrator):

```sh
aws configure sso --profile ticketflow-dev
aws sso login --profile ticketflow-dev
export AWS_PROFILE=ticketflow-dev
aws sts get-caller-identity
aws configure get region
```

Confirm the returned account and role are the intended non-production values and the
region matches the approved deployment region. Never paste the output, SSO cache, or
credentials into Git or support tickets.

## Network plan

[`network/network-plan.json`](network/network-plan.json) reserves a VPC CIDR and
distributes public, application, and data subnets across two AZs. These are planning
values; check for overlap with corporate networks, peered VPCs, and VPN routes before
provisioning. The Phase 6 Terraform plan consumes the same address boundaries.

Security-group design:

| Source | Destination | Port | Purpose |
| --- | --- | ---: | --- |
| Internet | ALB security group | TCP 443 | Public HTTPS entry |
| ALB security group | `frontend` workload | TCP 3000 | Forward web requests |
| Application identity | `gateway` / domain service | Service port | Private service calls |
| Application identity | RDS security group | TCP 5432 | PostgreSQL |
| Application identity | Redis security group | TCP 6379 | Cache |
| Application identity | RabbitMQ security group | TCP 5672 | AMQP messaging |

Never open database, cache, or broker ports to `0.0.0.0/0`. Prefer security-group
references over broad subnet CIDRs. Do not expose SSH; use SSM Session Manager for
approved host administration.

## Least-privilege read-only policy

[`iam/network-inventory-readonly.json`](iam/network-inventory-readonly.json) grants
only the EC2 describe actions needed to inspect the proposed VPC/subnet/security-group
layout. These APIs require `"Resource": "*"`, so this policy is read-only but account
wide. It cannot create or modify resources. Do not attach it yourself; have an
administrator assign a reviewed permission set through Identity Center. Workload
permissions belong to separate EKS pod identities and are defined in later phases.

## Verification

Run from this directory:

```sh
python3 -m unittest discover -s tests -v
python3 scripts/validate_network_plan.py --plan network/network-plan.json
python3 -m json.tool iam/network-inventory-readonly.json
aws sts get-caller-identity --profile ticketflow-dev
aws ec2 describe-availability-zones \
  --profile ticketflow-dev \
  --query 'AvailabilityZones[?State==`available`].ZoneName' \
  --output table
```

Expected: unit tests pass; the plan validator reports two AZs, six non-overlapping
subnets, and the planned VPC CIDR; policy JSON is valid; STS identifies the configured
role; and the AZ query returns at least two available zones. The final two commands
require an explicitly configured AWS account/profile and incur no resource charges.

## Cost and security guardrails

- Review account budgets and alerts before creating resources.
- Keep data-tier subnets private and route only the required application traffic.
- Use SSO short-lived role sessions and MFA; do not store long-lived access keys.
- Restrict IAM deployment roles by environment and action; separate plan/read roles
  from apply roles.
- Save no state or account identifiers in this phase.

## Cleanup

This phase is a design and read-only identity check; it creates no AWS resources.
Sign out when finished with `aws sso logout --profile ticketflow-dev` if the local
session should be closed.

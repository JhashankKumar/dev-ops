# Phase 05 • Page 5.3 — Security Groups & Stateless NACLs

> **Goal:** Chain stateful Security Groups by identity (not broad CIDRs) for ALB, EKS nodes, RDS PostgreSQL 16 (`:5432`), and ElastiCache Redis 7 (`:6379`), backed by subnet-level stateless Network ACLs as defense in depth.

## Before You Begin

Use an AWS account you control, confirm the active identity and `us-east-1` region, and complete the VPC/subnet setup in Page 5.2. These commands do not specify `--profile`, so make sure the AWS CLI's default profile is the intended account; setting `AWS_DEFAULT_REGION` selects a region, not an account. The commands require the VPC and subnet IDs (`VPC_ID`, `DATA_A`, and `DATA_B`) from that setup, plus permission to create and modify Security Groups and NACLs. They change live network access and can interrupt connectivity if applied to the wrong VPC or subnet. Review the target IDs before running them. Security Groups and NACLs do not have the NAT Gateway's hourly cost, but network resources and traffic can still contribute to AWS charges.

## Key Terms

- **Security Group (SG):** A virtual firewall attached to a resource or network interface. Its rules are stateful: response traffic for an allowed connection is permitted automatically.
- **Network ACL (NACL):** A subnet-level network filter. It is stateless, so the return direction must be allowed by a separate rule.
- **ALB:** Application Load Balancer, the public HTTP/HTTPS entry point in the diagram.
- **EKS:** Amazon Elastic Kubernetes Service, AWS's managed Kubernetes service; its worker nodes run the application workloads.
- **Ephemeral port:** A temporary client-side port used for a connection's return traffic. The NACL example explicitly allows `1024-65535`.
- **Ingress / egress:** Traffic entering / leaving the resource or subnet governed by the rule.

---

## Mental Model / Visual Diagram

```text
Internet ──[:443]──▶ [sg-alb] ──[:3000, :4000]──▶ [sg-eks-nodes]
                                                     ├──[:5432]──▶ [sg-rds-postgres]
                                                     └──[:6379]──▶ [sg-elasticache-redis]
         (ticket-worker :5000 has ZERO ingress from sg-alb!)

Subnet Boundary Guard: Stateless NACL (must allow BOTH inbound port AND outbound ephemeral 1024-65535!)
```

![EventFlow Security Group Chaining and Stateless NACL Matrix](../../assets/diagrams/phase-05/aws-sg-nacl-traffic-matrix.svg)

---

## Hands-On Implementation

### 1. Chained Security Group Rules (Zero Broad `0.0.0.0/0` Inside VPC)

The intended path is from the public ALB to the web and API ports, then from EKS nodes to the database and cache. The worker's `:5000` port is not exposed through the ALB. The table describes the desired rule relationships; the commands below create them.

| Security Group | Inbound Source | Port / Proto | Target Service | Outbound |
| --- | --- | :---: | --- | --- |
| `sg-alb` | `0.0.0.0/0` | `80`, `443` TCP | Redirect + HTTPS TLS edge | `sg-eks-nodes` `:3000`, `:4000` |
| `sg-eks-nodes` | `sg-alb` | `3000`, `4000` TCP | `web`, `booking-api` | `0.0.0.0/0` `:443` + data SGs |
| `sg-eks-nodes` | `sg-eks-nodes` (self) | All | Pod-to-pod / `ticket-worker :5000` | Self |
| `sg-rds-postgres` | `sg-eks-nodes` | `5432` TCP | RDS PostgreSQL 16 | None required (stateful return) |
| `sg-elasticache-redis` | `sg-eks-nodes` | `6379` TCP | ElastiCache Redis 7 | None required (stateful return) |

### 2. Create and Chain the Four Security Groups via AWS CLI

The first block creates one Security Group per tier. The next blocks allow public web traffic only at the ALB, reference the ALB Security Group as the source for application ingress, and reference the EKS Security Group for data-tier ingress. The final commands replace the ALB's default broad egress rule with the two application ports.

```bash
export AWS_DEFAULT_REGION="us-east-1"

# 1. Create Security Groups
SG_ALB=$(aws ec2 create-security-group --vpc-id "$VPC_ID" \
  --group-name eventflow-sg-alb --description "Public ALB for EventFlow HTTPS edge" \
  --query 'GroupId' --output text)

SG_EKS=$(aws ec2 create-security-group --vpc-id "$VPC_ID" \
  --group-name eventflow-sg-eks-nodes --description "EKS worker nodes running web, booking-api, ticket-worker" \
  --query 'GroupId' --output text)

SG_RDS=$(aws ec2 create-security-group --vpc-id "$VPC_ID" \
  --group-name eventflow-sg-rds-postgres --description "RDS PostgreSQL 16 private database" \
  --query 'GroupId' --output text)

SG_REDIS=$(aws ec2 create-security-group --vpc-id "$VPC_ID" \
  --group-name eventflow-sg-elasticache-redis --description "ElastiCache Redis 7 seat locks and queue" \
  --query 'GroupId' --output text)

# 2. ALB ingress (public HTTPS + HTTP redirect only)
aws ec2 authorize-security-group-ingress --group-id "$SG_ALB" --protocol tcp --port 443 --cidr 0.0.0.0/0
aws ec2 authorize-security-group-ingress --group-id "$SG_ALB" --protocol tcp --port 80 --cidr 0.0.0.0/0

# 3. EKS nodes accept ONLY web (:3000) and booking-api (:4000) from ALB, NOT ticket-worker (:5000)
aws ec2 authorize-security-group-ingress --group-id "$SG_EKS" --protocol tcp --port 3000 --source-group "$SG_ALB"
aws ec2 authorize-security-group-ingress --group-id "$SG_EKS" --protocol tcp --port 4000 --source-group "$SG_ALB"
aws ec2 authorize-security-group-ingress --group-id "$SG_EKS" --protocol all --source-group "$SG_EKS"

# 4. Data tier accepts ONLY from EKS worker nodes (identity-based chaining)
aws ec2 authorize-security-group-ingress --group-id "$SG_RDS" --protocol tcp --port 5432 --source-group "$SG_EKS"
aws ec2 authorize-security-group-ingress --group-id "$SG_REDIS" --protocol tcp --port 6379 --source-group "$SG_EKS"

# 5. Tighten ALB egress strictly to web (:3000) and booking-api (:4000) on EKS nodes
aws ec2 revoke-security-group-egress --group-id "$SG_ALB" --protocol -1 --cidr 0.0.0.0/0
aws ec2 authorize-security-group-egress --group-id "$SG_ALB" --protocol tcp --port 3000 --source-group "$SG_EKS"
aws ec2 authorize-security-group-egress --group-id "$SG_ALB" --protocol tcp --port 4000 --source-group "$SG_EKS"
```

### 3. Add Stateless NACL on Data Subnets (`10.0.20.0/24`, `10.0.21.0/24`)

NACLs are **stateless**: return traffic to `booking-api` (`:4000`) and `ticket-worker` (`:5000`) uses Linux ephemeral ports `1024-65535`, so both inbound database ports and outbound ephemeral ports must be explicitly allowed. The rules allow the two app-subnet CIDRs to reach PostgreSQL and Redis, then allow return traffic to those CIDRs. The loop associates the custom NACL with each data subnet.

```bash
NACL_DATA=$(aws ec2 create-network-acl --vpc-id "$VPC_ID" \
  --tag-specifications 'ResourceType=network-acl,Tags=[{Key=Name,Value=eventflow-nacl-data}]' \
  --query 'NetworkAcl.NetworkAclId' --output text)

# Inbound: allow PostgreSQL :5432 and Redis :6379 ONLY from Private App CIDRs (10.0.10.0/24, 10.0.11.0/24)
aws ec2 create-network-acl-entry --network-acl-id "$NACL_DATA" --rule-number 100 --ingress --protocol tcp --rule-action allow --cidr-block 10.0.10.0/24 --port-range From=5432,To=5432
aws ec2 create-network-acl-entry --network-acl-id "$NACL_DATA" --rule-number 110 --ingress --protocol tcp --rule-action allow --cidr-block 10.0.11.0/24 --port-range From=5432,To=5432
aws ec2 create-network-acl-entry --network-acl-id "$NACL_DATA" --rule-number 120 --ingress --protocol tcp --rule-action allow --cidr-block 10.0.10.0/24 --port-range From=6379,To=6379
aws ec2 create-network-acl-entry --network-acl-id "$NACL_DATA" --rule-number 130 --ingress --protocol tcp --rule-action allow --cidr-block 10.0.11.0/24 --port-range From=6379,To=6379

# Outbound: allow ephemeral return ports back to Private App CIDRs
aws ec2 create-network-acl-entry --network-acl-id "$NACL_DATA" --rule-number 100 --egress --protocol tcp --rule-action allow --cidr-block 10.0.10.0/24 --port-range From=1024,To=65535
aws ec2 create-network-acl-entry --network-acl-id "$NACL_DATA" --rule-number 110 --egress --protocol tcp --rule-action allow --cidr-block 10.0.11.0/24 --port-range From=1024,To=65535

# Associate data subnets with eventflow-nacl-data
for SUB_ID in "$DATA_A" "$DATA_B"; do
  ASSOC_ID=$(aws ec2 describe-network-acls \
    --filters "Name=association.subnet-id,Values=${SUB_ID}" \
    --query "NetworkAcls[0].Associations[?SubnetId=='${SUB_ID}'].NetworkAclAssociationId|[0]" \
    --output text)
  aws ec2 replace-network-acl-association --association-id "$ASSOC_ID" --network-acl-id "$NACL_DATA"
done
```

---

## Verification Checklist

The first command displays the configured ingress relationships. The second checks the EKS, RDS, and Redis groups for a broad public ingress CIDR. The last reports the NACL entry count; the expected count includes the explicit allows plus the default deny entries.

```bash
# 1. Inspect ingress rules across all EventFlow SGs
aws ec2 describe-security-groups --group-ids "$SG_ALB" "$SG_EKS" "$SG_RDS" "$SG_REDIS" \
  --query 'SecurityGroups[].{Name:GroupName,Ingress:IpPermissions[].{From:FromPort,To:ToPort,CIDRs:IpRanges[].CidrIp,SGs:UserIdGroupPairs[].GroupId}}' \
  --output json | python3 -m json.tool

# 2. Assert zero 0.0.0.0/0 ingress on EKS, RDS, and Redis SGs
aws ec2 describe-security-groups --group-ids "$SG_EKS" "$SG_RDS" "$SG_REDIS" \
  --query 'SecurityGroups[].IpPermissions[].IpRanges[?CidrIp==`0.0.0.0/0`]' \
  --output text | grep -q '.' && echo "FAIL: Open CIDR detected" || echo "PASS: Zero 0.0.0.0/0 rules on private SGs"

# 3. Verify NACL entries count (4 explicit allows inbound + 2 outbound + 2 default denies = 8)
aws ec2 describe-network-acls --network-acl-ids "$NACL_DATA" \
  --query 'length(NetworkAcls[0].Entries)' --output text
```

**Expected output:**

```text
PASS: Zero 0.0.0.0/0 rules on private SGs
8
```

The `PASS` line means the queried private Security Groups have no `0.0.0.0/0` ingress rule. The count `8` means this NACL has six explicit allow entries and two default deny entries. Neither check proves end-to-end application connectivity; use the reachability debugging tools in the gotchas if a connection still fails.

---

## Production Gotchas

1. **Connections hang silently when adding a custom NACL to data subnets.**
   - *Symptom:* `psql` to RDS (`:5432`) hangs until timeout even though `sg-rds-postgres` explicitly allows `sg-eks-nodes`.
   - *Fix:* Because NACLs are stateless, verify **outbound** ephemeral ports `1024-65535` are allowed back to `10.0.10.0/24` and `10.0.11.0/24`. Debug with **VPC Reachability Analyzer** or VPC Flow Logs (`REJECT` entries).
2. **Exposing `ticket-worker` (`:5000`) through `sg-alb`.**
   - *Symptom:* External scanners can hit the Python worker's internal `/healthz` endpoint directly if a misconfigured Ingress rule is added.
   - *Fix:* Keep `:5000` absent from `sg-alb` egress and `sg-eks-nodes` ALB-sourced ingress — defense at both Layer 4 and Layer 7.
3. **Rule number collisions in NACLs.**
   - *Symptom:* Someone adds an explicit `DENY` at rule `50` and accidentally blocks rule `100` (`ALLOW`), because AWS evaluates NACL rules in **lowest-number-first** order.
   - *Fix:* Space rule numbers by `10` (or `100`), reserve `1–99` strictly for emergency IP blocklists, and manage all rules in Terraform (Phase 06).

## Takeaways

- Security Groups are stateful and can reference other groups; NACLs are stateless and require explicit return-path rules.
- Keep public ingress at the ALB and keep the worker and data services behind internal rules.
- Continue with the image registry in [Page 5.4](04-amazon-ecr-registry.md).


# Phase 05 • Page 5.2 — VPC, Subnets, NAT & Route Tables (`us-east-1`)

> **Goal:** Design and provision a three-tier, dual-AZ VPC (`10.0.0.0/16`) across `us-east-1a` and `us-east-1b` that isolates `ticket-worker`, RDS PostgreSQL 16, and ElastiCache Redis 7 from the public internet.

## Before You Begin

Run these steps only in an AWS account you control and have confirmed with your signed-in AWS CLI identity. These commands do not specify `--profile`, so make sure the AWS CLI's default profile is the intended account; setting `AWS_DEFAULT_REGION` selects a region, not an account. You need the AWS CLI, permission to create and configure VPC networking resources, and the IAM access established in Page 5.1. The commands create billable networking resources: the NAT Gateway is estimated here at about `$32/month` plus data processing, and its public Elastic IP may also incur charges under AWS pricing. The one-NAT development layout trades cost for availability; production guidance is different. Check current pricing, use a sandbox, and remove resources when the exercise is finished.

## Key Terms

- **VPC (Virtual Private Cloud):** A logically isolated network in AWS, addressed here by the CIDR block `10.0.0.0/16`.
- **CIDR block:** A compact notation for an IP address range. A `/24` subnet is a smaller range carved from the VPC range.
- **Availability Zone (AZ):** A separate location within an AWS Region. Spreading subnets across AZs helps separate workloads by location.
- **Subnet:** A range of VPC addresses placed in one AZ. Public, app, and data subnets separate different workload tiers.
- **Internet Gateway (IGW):** The VPC attachment that enables routes to and from the internet when routing and other controls permit it.
- **Route table:** A set of destination-to-target rules that determines where traffic leaving a subnet goes.
- **NAT Gateway:** A managed network translation service that lets resources in private subnets initiate outbound internet connections without accepting unsolicited inbound internet connections.
- **Elastic IP:** A static public IPv4 address that can be associated with an AWS resource; the example allocates one for the NAT Gateway.
- **ALB:** Application Load Balancer, a managed entry point that distributes incoming application traffic to targets.
- **Bastion:** A controlled host used as a secure access point into a private network.
- **EKS node:** A worker machine in Amazon Elastic Kubernetes Service (EKS), AWS's managed Kubernetes service. The nodes run EventFlow's containerized workloads.

---

## Mental Model / Visual Diagram

```text
Internet ──▶ [IGW] ──▶ Public Subnets (10.0.1.0/24, 10.0.2.0/24)  ── ALB · NAT GW
                            │
                            ▼ (outbound only via NAT)
                       Private App Subnets (10.0.10.0/24, 10.0.11.0/24) ── EKS Nodes (web :3000, booking-api :4000, ticket-worker :5000)
                            │
                            ▼ (local VPC route only — NO internet route)
                       Data Subnets (10.0.20.0/24, 10.0.21.0/24)        ── RDS PostgreSQL (:5432) · ElastiCache Redis (:6379)
```

![EventFlow AWS VPC Three-Tier Topology in us-east-1](../../assets/diagrams/phase-05/aws-vpc-us-east-1-topology.svg)

---

## Hands-On Implementation

### 1. EventFlow CIDR Allocation Table (`10.0.0.0/16`)

The table reserves distinct address ranges for public entry points, application nodes, and data services in two AZs. A route to `0.0.0.0/0` is the default route for destinations outside the VPC; the data tier intentionally has no such route.

| Tier | AZ | CIDR | Hosts | Route to `0.0.0.0/0` | Workloads |
| --- | :---: | :---: | :---: | --- | --- |
| Public A | `us-east-1a` | `10.0.1.0/24` | 251 | Internet Gateway (`igw`) | ALB, NAT Gateway, Bastion |
| Public B | `us-east-1b` | `10.0.2.0/24` | 251 | Internet Gateway (`igw`) | ALB, NAT Gateway (prod HA) |
| Private App A | `us-east-1a` | `10.0.10.0/24` | 251 | NAT Gateway | EKS nodes (`web`, `booking-api`, `ticket-worker`) |
| Private App B | `us-east-1b` | `10.0.11.0/24` | 251 | NAT Gateway | EKS nodes (`web`, `booking-api`, `ticket-worker`) |
| Data A | `us-east-1a` | `10.0.20.0/24` | 251 | **None (local only)** | RDS PostgreSQL 16 (`:5432`), Redis 7 (`:6379`) |
| Data B | `us-east-1b` | `10.0.21.0/24` | 251 | **None (local only)** | RDS Standby (Multi-AZ), Redis Replica |

### 2. Provision VPC, Subnets, and Internet Gateway via AWS CLI

The commands create the VPC, enable its DNS attributes, attach an IGW, and create the six subnets. Tags identify the resources and help later AWS tooling discover public and internal load-balancer subnets. The `--query` options extract resource IDs so subsequent commands can use them.

```bash
export AWS_DEFAULT_REGION="us-east-1"

# Create VPC with DNS support & hostnames enabled (required for EKS + private RDS DNS)
VPC_ID=$(aws ec2 create-vpc \
  --cidr-block 10.0.0.0/16 \
  --tag-specifications 'ResourceType=vpc,Tags=[{Key=Name,Value=eventflow-vpc},{Key=Project,Value=eventflow}]' \
  --query 'Vpc.VpcId' --output text)

aws ec2 modify-vpc-attribute --vpc-id "$VPC_ID" --enable-dns-support
aws ec2 modify-vpc-attribute --vpc-id "$VPC_ID" --enable-dns-hostnames

# Create & attach Internet Gateway
IGW_ID=$(aws ec2 create-internet-gateway \
  --tag-specifications 'ResourceType=internet-gateway,Tags=[{Key=Name,Value=eventflow-igw}]' \
  --query 'InternetGateway.InternetGatewayId' --output text)
aws ec2 attach-internet-gateway --vpc-id "$VPC_ID" --internet-gateway-id "$IGW_ID"

# Create 6 subnets (3 tiers × 2 AZs in us-east-1)
PUB_A=$(aws ec2 create-subnet --vpc-id "$VPC_ID" --cidr-block 10.0.1.0/24 --availability-zone us-east-1a \
  --tag-specifications 'ResourceType=subnet,Tags=[{Key=Name,Value=eventflow-pub-a},{Key=kubernetes.io/role/elb,Value=1}]' \
  --query 'Subnet.SubnetId' --output text)
PUB_B=$(aws ec2 create-subnet --vpc-id "$VPC_ID" --cidr-block 10.0.2.0/24 --availability-zone us-east-1b \
  --tag-specifications 'ResourceType=subnet,Tags=[{Key=Name,Value=eventflow-pub-b},{Key=kubernetes.io/role/elb,Value=1}]' \
  --query 'Subnet.SubnetId' --output text)

APP_A=$(aws ec2 create-subnet --vpc-id "$VPC_ID" --cidr-block 10.0.10.0/24 --availability-zone us-east-1a \
  --tag-specifications 'ResourceType=subnet,Tags=[{Key=Name,Value=eventflow-app-a},{Key=kubernetes.io/role/internal-elb,Value=1}]' \
  --query 'Subnet.SubnetId' --output text)
APP_B=$(aws ec2 create-subnet --vpc-id "$VPC_ID" --cidr-block 10.0.11.0/24 --availability-zone us-east-1b \
  --tag-specifications 'ResourceType=subnet,Tags=[{Key=Name,Value=eventflow-app-b},{Key=kubernetes.io/role/internal-elb,Value=1}]' \
  --query 'Subnet.SubnetId' --output text)

DATA_A=$(aws ec2 create-subnet --vpc-id "$VPC_ID" --cidr-block 10.0.20.0/24 --availability-zone us-east-1a \
  --tag-specifications 'ResourceType=subnet,Tags=[{Key=Name,Value=eventflow-data-a}]' \
  --query 'Subnet.SubnetId' --output text)
DATA_B=$(aws ec2 create-subnet --vpc-id "$VPC_ID" --cidr-block 10.0.21.0/24 --availability-zone us-east-1b \
  --tag-specifications 'ResourceType=subnet,Tags=[{Key=Name,Value=eventflow-data-b}]' \
  --query 'Subnet.SubnetId' --output text)

# Only public subnets auto-assign public IPs? Keep false even on public subnets for EC2 hygiene
aws ec2 modify-subnet-attribute --subnet-id "$PUB_A" --no-map-public-ip-on-launch
aws ec2 modify-subnet-attribute --subnet-id "$PUB_B" --no-map-public-ip-on-launch
```

### 3. Provision NAT Gateway & Tier-Specific Route Tables

Use a single NAT Gateway in `us-east-1a` for `dev` cost control (~$32/month + data processing), and one NAT per AZ in `prod` for zonal fault tolerance:

An Elastic IP gives the NAT Gateway a stable public address. The public route table sends default traffic to the IGW; the app route table sends default traffic through NAT; and the data route table retains only the VPC's automatically created local route. The NAT Gateway must become `available` before the app route is created.

```bash
# Elastic IP + NAT Gateway in Public Subnet A
EIP_ALLOC=$(aws ec2 allocate-address --domain vpc \
  --tag-specifications 'ResourceType=elastic-ip,Tags=[{Key=Name,Value=eventflow-nat-eip-a}]' \
  --query 'AllocationId' --output text)

NAT_ID=$(aws ec2 create-nat-gateway \
  --subnet-id "$PUB_A" \
  --allocation-id "$EIP_ALLOC" \
  --tag-specifications 'ResourceType=natgateway,Tags=[{Key=Name,Value=eventflow-nat-a}]' \
  --query 'NatGateway.NatGatewayId' --output text)

aws ec2 wait nat-gateway-available --nat-gateway-ids "$NAT_ID"

# Public Route Table -> IGW
RT_PUB=$(aws ec2 create-route-table --vpc-id "$VPC_ID" \
  --tag-specifications 'ResourceType=route-table,Tags=[{Key=Name,Value=eventflow-rt-public}]' \
  --query 'RouteTable.RouteTableId' --output text)
aws ec2 create-route --route-table-id "$RT_PUB" --destination-cidr-block 0.0.0.0/0 --gateway-id "$IGW_ID"
aws ec2 associate-route-table --route-table-id "$RT_PUB" --subnet-id "$PUB_A"
aws ec2 associate-route-table --route-table-id "$RT_PUB" --subnet-id "$PUB_B"

# Private App Route Table -> NAT Gateway (outbound only for ECR pulls, OS updates, APIs)
RT_APP=$(aws ec2 create-route-table --vpc-id "$VPC_ID" \
  --tag-specifications 'ResourceType=route-table,Tags=[{Key=Name,Value=eventflow-rt-private-app}]' \
  --query 'RouteTable.RouteTableId' --output text)
aws ec2 create-route --route-table-id "$RT_APP" --destination-cidr-block 0.0.0.0/0 --nat-gateway-id "$NAT_ID"
aws ec2 associate-route-table --route-table-id "$RT_APP" --subnet-id "$APP_A"
aws ec2 associate-route-table --route-table-id "$RT_APP" --subnet-id "$APP_B"

# Isolated Data Route Table -> Local 10.0.0.0/16 route ONLY (zero internet egress)
RT_DATA=$(aws ec2 create-route-table --vpc-id "$VPC_ID" \
  --tag-specifications 'ResourceType=route-table,Tags=[{Key=Name,Value=eventflow-rt-data-isolated}]' \
  --query 'RouteTable.RouteTableId' --output text)
aws ec2 associate-route-table --route-table-id "$RT_DATA" --subnet-id "$DATA_A"
aws ec2 associate-route-table --route-table-id "$RT_DATA" --subnet-id "$DATA_B"
```

---

## Verification Checklist

These read-only commands check one VPC DNS setting, list the six subnets with their AZs, and show each route table's default route. Together they distinguish internet-facing, outbound-only, and isolated tiers.

```bash
# 1. Verify DNS attributes on the VPC
aws ec2 describe-vpc-attribute --vpc-id "$VPC_ID" --attribute enableDnsHostnames --query 'EnableDnsHostnames.Value' --output text

# 2. List subnets sorted by CIDR with AZ
aws ec2 describe-subnets --filters "Name=vpc-id,Values=${VPC_ID}" \
  --query 'sort_by(Subnets, &CidrBlock)[].[Tags[?Key==`Name`].Value|[0],CidrBlock,AvailabilityZone]' \
  --output table

# 3. Verify route table targets (data RT must NOT have 0.0.0.0/0)
aws ec2 describe-route-tables --filters "Name=vpc-id,Values=${VPC_ID}" \
  --query 'RouteTables[].{Name:Tags[?Key==`Name`].Value|[0],DefaultRoute:Routes[?DestinationCidrBlock==`0.0.0.0/0`].{GW:GatewayId,NAT:NatGatewayId}|[0]}' \
  --output table
```

**Expected output:**

```text
True
-----------------------------------------------------
|                  DescribeSubnets                  |
+-------------------+----------------+--------------+
|  eventflow-pub-a  |  10.0.1.0/24   |  us-east-1a  |
|  eventflow-app-a  |  10.0.10.0/24  |  us-east-1a  |
|  eventflow-app-b  |  10.0.11.0/24  |  us-east-1b  |
|  eventflow-pub-b  |  10.0.2.0/24   |  us-east-1b  |
|  eventflow-data-a |  10.0.20.0/24  |  us-east-1a  |
|  eventflow-data-b |  10.0.21.0/24  |  us-east-1b  |
+-------------------+----------------+--------------+
```

`eventflow-rt-public` shows `GW: igw-...`, `eventflow-rt-private-app` shows `NAT: nat-...`, and `eventflow-rt-data-isolated` shows `DefaultRoute: None`.

`True` confirms the queried DNS-hostname setting is enabled. The subnet table should contain each named subnet in its assigned AZ. The route summary should show the IGW and NAT targets for the public and app route tables, while `None` confirms that the isolated data route table has no `0.0.0.0/0` route. This verifies route configuration, not reachability through security controls.

---

## Production Gotchas

1. **Missing `kubernetes.io/role/elb=1` tag on public subnets.**
   - *Symptom:* AWS Load Balancer Controller fails silently or throws `couldn't auto-discover subnets` when creating the Ingress ALB for `web` (`:3000`) and `booking-api` (`:4000`).
   - *Fix:* Tag public subnets with `kubernetes.io/role/elb=1` and private app subnets with `kubernetes.io/role/internal-elb=1` (as done above and codified in Terraform in Phase 06).
2. **Paying massive NAT Gateway data-processing fees for ECR image pulls.**
   - *Symptom:* Pulling large Docker layers and S3 artifacts through NAT adds $0.045/GB on top of hourly NAT charges.
   - *Fix:* Add a free **S3 Gateway VPC Endpoint** to `eventflow-rt-private-app` (ECR stores image layers in S3) and optionally interface endpoints for `ecr.api` / `ecr.dkr` in high-throughput production.
3. **Leaving `enableDnsHostnames` disabled.**
   - *Symptom:* EKS nodes fail to join the cluster and RDS endpoints fail private hostname resolution.
   - *Fix:* Always enable both `enableDnsSupport` and `enableDnsHostnames` on the VPC immediately after creation.

## Takeaways

- Subnets and routes establish the network boundaries; they do not replace Security Groups or NACLs.
- NAT enables outbound connectivity for app subnets and has ongoing cost; the isolated data tier has no default internet route.
- Continue with the traffic controls in [Page 5.3](03-security-groups-nacls.md).


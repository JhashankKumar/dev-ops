# Phase 05 — Ruled-Notebook Visual Card Prompts

Ready-to-paste prompts for generating optional hand-drawn, top-down ruled-notebook study cards matching the EventFlow Visual Playbook style.

**Shared Style Suffix (append to any prompt below):**
> Top-down flat-lay photo of a clean ruled notebook page on warm cream paper (`#fffdf7`), subtle pale-blue horizontal lines and thin pink left margin line, neat dark-navy (`#1e3a8a`) technical pen handwriting and crisp rounded boxes, minimal pastel highlight accents (sky blue, mint green, soft amber), small pill badge in the top-left reading `PHASE 05 • AWS FOUNDATIONS`, zero clutter, crisp legibility, A4 vertical composition.

---

## Card 5.1 — IAM Least-Privilege & Account Hygiene
Draw a hierarchy diagram starting with a locked padlock labeled `Root Account (MFA Only)` branching to `SSO Admin Role`, which feeds three scoped role boxes: `eventflow-infra-role`, `eventflow-ci-ecr-role (OIDC)`, and `eventflow-readonly-role`. Show a red-stamped `X` over static long-lived access keys and an amber stamp in the top-right reading `DENY OUTSIDE us-east-1`. Bottom banner: `Key Takeaway: Use short-lived roles and lock workloads to us-east-1.`

## Card 5.2 — VPC Three-Tier Topology (`us-east-1a / 1b`)
Draw a neat two-column dual-AZ VPC rectangle (`10.0.0.0/16`) across `us-east-1a` and `us-east-1b` with three color-coded horizontal subnet strips: **Public** (`10.0.1.0/24`, `10.0.2.0/24` with ALB + NAT GW + Bastion), **Private App** (`10.0.10.0/24`, `10.0.11.0/24` with EKS nodes), and **Isolated Data** (`10.0.20.0/24`, `10.0.21.0/24` with RDS `:5432` and Redis `:6379`). Show route arrows (`Public -> IGW`, `App -> NAT`, `Data -> Local Only`). Bottom banner: `Key Takeaway: Route tables enforce blast radius — data subnets hold zero route to the internet.`

## Card 5.3 — Security Groups & Stateless NACLs
Draw a two-layer firewall sheet. Top half: stateful Security Group chain `Internet (:443) -> sg-alb -> sg-eks-nodes (:3000, :4000) -> sg-rds-postgres (:5432)` and `sg-elasticache-redis (:6379)`, with a tiny callout badge `ticket-worker :5000 = NO ALB`. Bottom half: a crisp 3-row NACL rule table highlighting inbound `5432/6379` AND outbound ephemeral return ports `1024-65535`. Bottom banner: `Key Takeaway: Chain SGs by ID and always allow ephemeral return ports on NACLs.`

## Card 5.4 — Amazon ECR Immutable Registry
Draw a CI push pipeline feeding three crisp container repository boxes in `us-east-1`: `eventflow/web`, `eventflow/booking-api`, and `eventflow/ticket-worker`, each stamped with badges `IMMUTABLE`, `AES256`, and `scanOnPush`. Next to them, draw a small trash-can lifecycle rule note reading `Untagged > 7d · Keep last 20 sha- tags`. Bottom banner: `Key Takeaway: Tag every image with its Git SHA and forbid overwrites.`

## Card 5.5 — Managed RDS PostgreSQL 16 & ElastiCache Redis 7
Draw a private data-tier card showing `booking-api (:4000)` and `ticket-worker (:5000)` opening TLS arrows into **RDS PostgreSQL 16** (`:5432`, `Public=False`, Multi-AZ standby, Secrets Manager password) and **ElastiCache Redis 7** (`:6379`, `rediss://`, `seat_lock:*` + `ticket:jobs`). Include a small warning sticky note: `noeviction for ticket:jobs!`. Bottom banner: `Key Takeaway: Managed databases stay private, encrypted, and TLS-only.`

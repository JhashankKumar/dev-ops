# Phase 06 — Ruled-Notebook Visual Card Prompts

Ready-to-paste prompts for generating optional hand-drawn, top-down ruled-notebook study cards matching the EventFlow Visual Playbook style.

**Shared Style Suffix (append to any prompt below):**
> Top-down flat-lay photo of a clean ruled notebook page on warm cream paper (`#fffdf7`), subtle pale-blue horizontal lines and thin pink left margin line, neat dark-navy (`#1e3a8a`) technical pen handwriting and crisp rounded boxes, minimal pastel highlight accents (sky blue, mint green, soft amber), small pill badge in the top-left reading `PHASE 06 • TERRAFORM IAC`, zero clutter, crisp legibility, A4 vertical composition.

---

## Card 6.1 — Remote S3 State & Locking
Draw a concurrent-safety diagram showing two callers on the left: `CI Pipeline (main)` stamped `WINNER` acquiring the lock, and `Developer Laptop` stamped `BLOCKED`. Center box displays `use_lockfile = true (.tflock)` with a dashed secondary note `OR DynamoDB eventflow-tf-locks`. Right box displays the S3 bucket in `us-east-1` holding separate state keys (`envs/dev`, `envs/staging`, `envs/prod`) with badges `AES256`, `VERSIONED`, and `TLS ONLY`. Bottom banner: `Key Takeaway: One isolated state key per environment with locking enabled from Day 1.`

## Card 6.2 — Modular Repo Layout (`modules/` & `envs/`)
Draw a directed module dependency graph. Top strip shows three isolated environment root boxes: `envs/dev`, `envs/staging`, and `envs/prod`. Arrows flow down to Layer 1 (`module.vpc`, `module.security_groups`, `module.ecr`), then Layer 2 (`module.eks` in green and `module.rds` in coral), with tiny edge labels naming passed outputs (`vpc_id`, `app_subnet_ids`, `rds_sg_id`). Bottom banner: `Key Takeaway: Write modules once, vary only tfvars across dev, staging, and prod.`

## Card 6.3 — VPC & Security Group Modules
Draw a split notebook card. Left half: `cidrsubnet(10.0.0.0/16, 8, idx)` generating three neat offset bands (`+1 Public`, `+10 App`, `+20 Data`) plus a green badge `S3 Gateway Endpoint (free)`. Right half: standalone `aws_vpc_security_group_*_rule` cards chaining `sg-alb -> sg-eks (:3000/:4000) -> sg-rds (:5432) / sg-redis (:6379)` with a note `No inline rules = zero cycle errors`. Bottom banner: `Key Takeaway: Standalone SG rules break dependency cycles cleanly.`

## Card 6.4 — ECR, RDS & EKS Modules
Draw three vertical pillar cards side by side: **ECR** (`IMMUTABLE`, `scanOnPush`, 20-tag lifecycle), **RDS PostgreSQL 16** (`:5432`, `publicly_accessible=false`, `manage_master_user_password=true`), and **EKS 1.31** (private app subnets, IMDSv2 `hop_limit=2`, 3 IAM node policies). Bottom banner: `Key Takeaway: Let AWS Secrets Manager generate DB passwords — keep state secret-free.`

## Card 6.5 — Saved Plans, Drift & Cost Guardrails
Draw a horizontal pipeline card: `PR Opened -> plan -out=tfplan -> Infracost Diff + Review -> apply tfplan`. Beneath it, draw a nightly clock feeding `check-drift.sh (-detailed-exitcode)` branching to three outcome badges: `0 = CLEAN`, `2 = DRIFT ALERT`, `1 = ERROR`. Add a small corner piggy-bank badge: `AWS Budget 80% Forecast Alarm`. Bottom banner: `Key Takeaway: Apply only the exact plan you reviewed and catch drift nightly.`

# DevOps 2027: Beginner-to-Advanced Curriculum & Visual Whiteboard Blueprint

This unified roadmap merges the **DevOps 2027 Curriculum** (including the 3–4 month study pacing, the 50% Fundamentals Rule, specific tool choices, portfolio projects, and AgentOps workflows) with a **Beginner -> Intermediate -> Advanced** engineering progression and **Hand-Drawn Whiteboard Diagram Prompts** (`SKETCH-DIAGRAM-ENGINE`) ready to run in VS Code.

---

## Study Pacing, Strategy & VS Code Workflow

### Study Pacing & Execution Rules
* **Total Timeline:** **3 to 4 months** at **2–3 hours per day**.
* **The 50% Fundamentals Rule:** Dedicate **50% of your total timeline** (45 days out of 90, or 60 days out of 120) strictly to **Module 01 (DevOps Fundamentals)** before touching cloud consoles.
* **Tool Discipline:** Master core open-source and cloud-native standards first rather than getting distracted by every niche vendor tool.

### How to Run This in VS Code (3-Step Workflow)
1. Use the repository-level `skills/SKETCH-DIAGRAM-SKILL.md` as the visual reference in your `devops-2027-roadmap/` workspace.
2. Open any module folder (e.g., `01-devops-fundamentals/08-docker/`).
3. Paste the **VS Code Agent Prompt** (at the bottom of this file) into VS Code Chat (Agent Mode) to auto-generate:
   * `NOTES.md` (Plain-English analogies, Beginner-to-Advanced concepts, architectural trade-offs, and interview questions)
   * `lab/` (Runnable Dockerfiles, Terraform scripts, Kubernetes YAML, or Python automation)
   * `diagram_prompt.txt` & `architecture.png` (Hand-drawn whiteboard diagram matching our sketch style)

---

## Module 01: DevOps Fundamentals (`01-devops-fundamentals/`)
> **Pacing Target:** 50% of total study time (45–60 days). Build unshakeable muscle memory here.

### `01-what-why-scope/`
* **Beginner:** What DevOps engineering actually is, why organizations adopt it, and the exact scope/boundary between Developers, QA, and DevOps Engineers (answering *"why don't developers just do this themselves?"*); CALMS framework.
* **Intermediate:** Breaking the "Dev throws code over the wall to Ops" silo; DORA Metrics (Deployment Frequency, Lead Time for Changes, Change Failure Rate, MTTR); DevSecOps shift-left philosophy.
* **Advanced:** Platform Engineering vs. Traditional DevOps; Internal Developer Platforms (IDPs), Golden Paths, and reducing developer cognitive load.
* **Whiteboard Diagram Concept:** *3 Panels:* (1) Siloed Dev vs. QA vs. Ops Wall -> (2) Infinite DevOps Collaboration Loop -> (3) Self-Service Internal Developer Platform (IDP).

### `02-sdlc/`
* **Beginner:** How an application moves from an idea to production (Plan, Code, Build, Test, Release, Deploy, Operate, Monitor); how DevOps collaborates with developers and QA across stages; environments (`dev`, `qa`, `staging`, `prod`).
* **Intermediate:** Trunk-Based Development vs. GitFlow; Semantic Versioning (`MAJOR.MINOR.PATCH`); Artifact promotion (build once, deploy everywhere).
* **Advanced:** Progressive Delivery strategies (Blue/Green, Canary rollouts, Feature Flags, Shadow traffic) and automated rollback gates.
* **Whiteboard Diagram Concept:** *3 Panels:* (1) Idea -> Code -> Build Artifact Once -> (2) QA/Staging Automated Gates -> (3) Canary Rollout (5% -> 50% -> 100% traffic split).

### `03-linux-and-vms/`
* **Beginner:** Operating headless Linux servers (~90% of production apps run on Linux without a GUI); spinning up cloud Virtual Machines (VMs) as practice sandboxes; default Linux directory structure (`/etc`, `/var`, `/opt`, `/proc`), file/folder operations, package installation, permissions (`chmod`, `chown`), SSH keys, and checking CPU and memory usage (`free`, `df`, `top`).
* **Intermediate:** Process management (`ps`, `htop`, `kill` signals `SIGTERM` vs. `SIGKILL`), `systemd` unit files, basic networking (`ip`, `ss`, `curl`, `dig`), disk partitioning/LVM, and `journalctl` logs.
* **Advanced:** Linux Kernel internals for containers: Namespaces (PID, NET, MNT), Control Groups (`cgroups` v2), `iptables`/`nftables` packet flow, and kernel tuning (`sysctl`).
* **Whiteboard Diagram Concept:** *3 Panels:* (1) Headless Cloud VM + SSH & Directory Tree -> (2) CPU/Memory Monitoring & `systemd` Services -> (3) Kernel Isolation (Namespaces + `cgroups`).

### `04-git-and-github/`
* **Beginner:** Daily version control workflows (`init`, `clone`, `add`, `commit`, `push`, `pull`), branching, merging, resolving merge conflicts, and GitHub collaboration (free account setup, repositories, issues).
* **Intermediate:** Interactive `rebase` vs. `merge`, `cherry-pick`, `stash`, `reflog` (disaster recovery), Pull Request templates, and Branch Protection rules.
* **Advanced:** Git internals (`.git/objects`: blobs, trees, commits), signed commits (GPG/SSH), GitOps repo structuring, and monorepo vs. polyrepo strategies.
* **Whiteboard Diagram Concept:** *3 Panels:* (1) Working Dir -> Staging -> Local Repo -> GitHub Remote -> (2) Merge vs. Rebase History -> (3) PR Review + Branch Protection Gate.

### `05-shell-and-scripting/`
* **Beginner:** Top 50 most-used Bash/shell commands across networking, compute, system monitoring, and storage/volumes; pipes (`|`), redirection (`>`, `2>&1`), and text tools (`grep`, `sed`, `awk`, `cut`, `jq`).
* **Intermediate:** Combining 10–15 commands with `if-else` conditionals, `for`/`while` loops, functions, exit codes (`$?`), cron jobs, and defensive flags (`set -euo pipefail`).
* **Advanced:** Parsing live production logs for incident triage, process substitution, trap handlers (`trap cleanup EXIT`), and idempotent automation scripts.
* **Whiteboard Diagram Concept:** *3 Panels:* (1) Top 50 Commands & Pipe Chain (`grep | awk | jq`) -> (2) Automated Bash Script (`if-else` + `for` loops + `set -euo pipefail`) -> (3) Cron Health & Log Triage Runner.

### `06-ansible-basics/`
* **Beginner:** Fundamentals of configuration management: why we need it to patch and upgrade packages across 10–15 mixed Linux/Windows VMs simultaneously; push-based agentless architecture over SSH; installing Ansible, Inventory files (`hosts`), and writing a basic playbook.
* **Intermediate:** Modules (`apt`, `yum`, `copy`, `template`, `service`), Idempotency principles, Variables, Handlers, and Jinja2 templates.
* **Advanced:** Reusable Roles, Ansible Vault for secrets encryption, Dynamic Cloud Inventories, and zero-downtime rolling updates (`serial: 2`).
* **Whiteboard Diagram Concept:** *3 Panels:* (1) Control Node + Inventory -> (2) SSH Push Playbook Across 15 Mixed VMs -> (3) Target Servers Converging to Desired State.

### `07-terraform-basics/`
* **Beginner:** Core Infrastructure as Code (IaC) concepts; imperative vs. declarative approaches; reading and writing a minimal `.tf` configuration file (`resource`, `variable`, `output`, `init`, `plan`, `apply`, `destroy`) without getting bogged down in deep cloud internals yet.
* **Intermediate:** Data sources, `count` vs. `for_each`, conditional expressions, locals, and understanding the `.tfstate` dependency graph.
* **Advanced:** Writing composable custom Terraform Modules, input validation blocks, and separating environments cleanly.
* **Whiteboard Diagram Concept:** *3 Panels:* (1) Minimal `.tf` Desired State -> (2) `terraform plan` Diff Engine -> (3) Cloud APIs + `.tfstate` Snapshot.

### `08-docker/`
* **Beginner:** *(Spend 2–7 days here)* Containerization vs. VMs; full container lifecycle; essential Docker CLI commands (`build`, `run`, `ps`, `logs`, `exec`, `stop`, `rm`); writing a `Dockerfile` (`FROM`, `RUN`, `COPY`, `CMD`, `ENTRYPOINT`); building images, pushing to a registry, and pulling/running images from Docker Hub.
* **Intermediate:** Layer caching optimization, `.dockerignore`, Volumes & Bind Mounts, Bridge/Host networking, and `docker-compose` multi-service stacks.
* **Advanced:** Multi-stage builds, Distroless/Alpine minimal images, running as non-root user (`USER 1001`), BuildKit secrets, and image vulnerability scanning (`Trivy`).
* **Whiteboard Diagram Concept:** *3 Panels:* (1) `Dockerfile` -> `docker build` -> Push/Pull Docker Hub -> (2) Multi-Stage Build (Builder -> Slim Runtime Image) -> (3) Container Isolation, Volumes & Bridge Network.

### `09-kubernetes-basics/`
* **Beginner:** *(Critical for ~95% of interviews)* Why Docker alone isn't enough for production; Kubernetes Control Plane (API Server, `etcd`, Scheduler, Controller Manager) vs. Worker Nodes (`kubelet`, `kube-proxy`); core workloads: Pods, ReplicaSets, and Deployments.
* **Intermediate:** Kubernetes networking & configuration: Services (`ClusterIP`, `NodePort`, `LoadBalancer`), Ingress, **Gateway API**, ConfigMaps, Secrets, Namespaces, and Liveness/Readiness/Startup Probes.
* **Advanced:** Extensibility via **Custom Resource Definitions (CRDs)** and **Kubernetes Controllers** (e.g., Argo CD, Prometheus, Grafana), Horizontal Pod Autoscaler (HPA), Resource Requests/Limits (QoS classes), RBAC, and Helm charts.
* **Whiteboard Diagram Concept:** *3 Panels:* (1) Control Plane Brain (`API Server` + `etcd`) -> (2) Traffic Routing (`Gateway API` / `Ingress` -> `Service` -> `Pods`) -> (3) CRDs & Controllers Loop (Argo CD / Prometheus).

### `10-cicd-github-actions/`
* **Beginner:** Why **GitHub Actions** is the primary 2027 pick (declarative YAML syntax, GitHub Enterprise adoption, massive open-source action ecosystem) alongside Jenkins and GitLab CI as alternatives; Workflows, Events (`push`, `pull_request`), Jobs, Steps, and Runners.
* **Intermediate:** End-to-end pipeline stages: Unit Testing -> Build -> Static Code Analysis -> Container Push -> Deployment directly onto Kubernetes (EKS, AKS, GKE, or OpenShift); build matrices, caching, and Secrets.
* **Advanced:** Reusable Workflows, Composite Actions, OIDC keyless authentication to cloud providers, Environment approval gates, and automated rollback checks.
* **Whiteboard Diagram Concept:** *3 Panels:* (1) Git Push Trigger -> (2) Unit Test + Static Analysis + Docker Build -> (3) OIDC Auth -> Deploy to Kubernetes (EKS/AKS/GKE).

### `11-observability-concepts/`
* **Beginner:** Conceptual foundations (before learning specific tools): Monitoring ("is it up?") vs. Observability ("why is it behaving weirdly?"); The Three Pillars: **Metrics**, **Logs**, and **Traces**, and how they trigger alerts and incident responses.
* **Intermediate:** Four Golden Signals (Latency, Traffic, Errors, Saturation); RED method (Rate, Errors, Duration) and USE method (Utilization, Saturation, Errors).
* **Advanced:** SLIs, SLOs, SLAs, Error Budgets, alert fatigue prevention (alerting on symptoms, not causes), and incident post-mortems.
* **Whiteboard Diagram Concept:** *3 Panels:* (1) App Emitting Metrics, Logs & Traces -> (2) Golden Signals & SLO Error Budget Meter -> (3) Actionable Alert -> On-Call Incident Response.

---

## Module 02: Cloud Platform (`02-cloud-platform/`)
> **Strategy:** Pick **one** major cloud (**AWS** or **Azure**; AWS is recommended for maximum interview coverage) and map every fundamental concept to managed cloud services.

### `01-cloud-basics-and-iam/`
* **Beginner:** Evolution from physical servers -> VMs -> Public, Private, and Hybrid cloud; Regions and Availability Zones (AZs); Shared Responsibility Model; Identity and Access Management (IAM) Users, Groups, Roles, and Policies.
* **Intermediate:** Organizing team access, authorization boundaries, blocking unauthorized resource access, Principle of Least Privilege, JSON IAM policy evaluation logic (Explicit Deny > Allow), and Cross-account role assumption (`STS AssumeRole`).
* **Advanced:** Attribute-Based Access Control (ABAC), Service Control Policies (SCPs), Permission Boundaries, and Federated Identity (SSO/OIDC).
* **Whiteboard Diagram Concept:** *3 Panels:* (1) Physical -> VM -> Public/Private/Hybrid Cloud -> (2) IAM Policy Evaluation & Access Boundaries -> (3) Short-Lived STS Tokens via Role Assumption.

### `02-compute-network-storage/`
* **Beginner:** Virtual Machines (EC2 / Compute Engine), Block Storage Volumes (EBS), Object Storage (AWS S3 / Azure Blob Storage), managed file systems (FSx), and basic IP addressing / CIDR blocks.
* **Intermediate:** VPC architecture (Public vs. Private Subnets), Internet Gateway, NAT Gateway, Route Tables, Security Groups (stateful) vs. NACLs (stateless), Elastic Load Balancers (ELB), and API Gateway.
* **Advanced:** Auto Scaling Groups, L7 ALB vs. L4 NLB routing, VPC Peering / Transit Gateway, and S3 lifecycle/replication policies.
* **Whiteboard Diagram Concept:** *3 Panels:* (1) VPC Public Subnet (ELB + API Gateway + NAT) vs. Private Subnet (EC2 + DB) -> (2) Auto-Scaling Compute Pool -> (3) EBS Block vs. S3 Object vs. FSx Storage.

### `03-containers-and-cicd/`
* **Beginner:** Managed Container Registries (ECR / GAR / ACR) and running containers without managing servers (**ECS Fargate** / Cloud Run).
* **Intermediate:** Managed Kubernetes (**EKS** / GKE / AKS), IAM Roles for Service Accounts (IRSA / Workload Identity), and cloud-native CI/CD pipelines (**AWS CodePipeline** and **CodeDeploy**).
* **Advanced:** Multi-cluster GitOps deployment (Argo CD / Flux), automated canary rollouts with ingress/service mesh, and container image signing (Cosign).
* **Whiteboard Diagram Concept:** *3 Panels:* (1) CodePipeline -> ECR Registry -> (2) Managed EKS / Serverless Fargate Pull -> (3) CodeDeploy / GitOps Syncing Cluster State.

### `04-serverless/`
* **Beginner:** Event-driven FaaS (**AWS Lambda** / Azure Functions) and serverless container execution (**AWS Fargate**); triggers, execution roles, and memory/timeout tuning.
* **Intermediate:** API Gateway integration, asynchronous queues (SQS / PubSub), Dead Letter Queues (DLQs), and event fan-out (SNS / EventBridge).
* **Advanced:** Cold start mitigation (Provisioned Concurrency, SnapStart), idempotent event consumers, Step Functions orchestration, and concurrency throttling.
* **Whiteboard Diagram Concept:** *3 Panels:* (1) API Gateway -> AWS Lambda / Fargate -> (2) Async SQS Queue + Retry + Dead Letter Queue -> (3) EventBridge Fan-Out to Workers.

### `05-security-compliance-cost-observability/`
* **Beginner:** Cloud security fundamentals, encryption at rest (KMS) and in transit (TLS/ACM), Secrets Manager vs. Parameter Store, and Billing alerts / Budgets.
* **Intermediate:** Governance & compliance with **AWS Config**, policy generators, policy regulators, cloud audit trails (CloudTrail), WAF rules, and **AWS CloudWatch** + **CloudWatch Omni** (unified logging, monitoring, and observability).
* **Advanced:** Kubernetes node autoscaling and FinOps cost control using **Karpenter**, Spot instances, automated compliance drift remediation, and zero-trust private endpoints.
* **Whiteboard Diagram Concept:** *3 Panels:* (1) AWS Config + Policy Regulators & KMS Shield -> (2) Karpenter Dynamic Node Scaling for Cost Control -> (3) CloudWatch & CloudWatch Omni Unified Telemetry.

---

## Module 03: Terraform Deep Dive (`03-terraform/`)
> **Pacing Target:** 4 to 7 days of focused, hands-on infrastructure provisioning against your chosen cloud.

### `01-providers-and-lifecycle/`
* **Beginner:** Why IaC / "API as Code" is essential; configuring cloud providers (matching Module 02), version constraints (`~>`), and mastering the core workflow: write `.tf` -> `terraform plan` -> `terraform apply`.
* **Intermediate:** `lifecycle` meta-arguments (`create_before_destroy`, `prevent_destroy`, `ignore_changes`), `depends_on`, and `terraform taint` / `-replace`.
* **Advanced:** Multi-provider configurations (multi-region/multi-account aliases), provider authentication via OIDC, and provider debugging (`TF_LOG`).
* **Whiteboard Diagram Concept:** *3 Panels:* (1) Terraform Core <-> Cloud Provider Plugin RPC -> (2) Core Workflow (`write` -> `plan` -> `apply`) -> (3) Lifecycle Guardrails (`create_before_destroy`).

### `02-state-management/`
* **Beginner:** *(Heavy interview focus)* Why `terraform.tfstate` exists, mapping real-world cloud resources to config, and local state risks (plaintext secrets, team overwrites).
* **Intermediate:** Remote storage backends (S3 + DynamoDB / GCS / Terraform Cloud), State Locking, team state sharing, and cross-stack outputs via `terraform_remote_state`.
* **Advanced:** Disaster recovery & state surgery (`terraform state mv`, `rm`, `pull`), recovering from lost, corrupted, drifted, or manually altered state files, and Workspace vs. Directory isolation.
* **Whiteboard Diagram Concept:** *3 Panels:* (1) Engineer A Acquires Remote State Lock -> (2) Engineer B Safely Blocked -> (3) State Drift Detection & Disaster Recovery Flow.

### `03-provisioners-and-imports/`
* **Beginner:** Terraform provisioners (`local-exec`, `remote-exec`, `file`) and why they are a "last resort" compared to `cloud-init`, user-data, or Packer golden images.
* **Intermediate:** Bringing manually created ("click-ops") cloud infrastructure under Terraform control using `terraform import` CLI and declarative `import {}` blocks (Terraform 1.5+); migrating legacy IaC templates (like AWS CloudFormation) into Terraform.
* **Advanced:** `moved {}` blocks for zero-downtime module refactoring without destroying production resources, and `check {}` blocks for continuous infrastructure assertions.
* **Whiteboard Diagram Concept:** *3 Panels:* (1) Click-Ops Cloud Resource / Legacy CloudFormation -> (2) Declarative `import {}` Block Adoption -> (3) Zero-Downtime Refactor with `moved {}` Block.

---

## Module 04: Observability Stack (`04-observability/`)
> **Pacing Target:** 4 to 5 days; focus on open-source observability standards used across production clusters.

### `01-metrics-prometheus/`
* **Beginner:** Monitoring vs. Observability (monitoring is a subset, not a replacement); pull-based scraping model (`/metrics` endpoint), metric types (Counter, Gauge, Histogram, Summary), and `prometheus.yml` scrape configs.
* **Intermediate:** PromQL essentials (`rate()`, `irate()`, `sum by()`, `histogram_quantile()` for p95/p99 latency), Alertmanager routing/grouping, and **Grafana** dashboards.
* **Advanced:** High-cardinality label pitfalls, Recording Rules for fast dashboards, **eBPF** fundamentals for kernel-level observability, and long-term remote write storage (Thanos / Mimir / VictoriaMetrics).
* **Whiteboard Diagram Concept:** *3 Panels:* (1) Prometheus Scraping `/metrics` + eBPF Probes -> (2) PromQL Engine & Alertmanager -> (3) Grafana Dashboards + Long-Term Remote Storage.

### `02-logs-elk-efk/`
* **Beginner:** Unstructured text logs vs. Structured JSON logs; centralized log aggregation vs. SSHing into servers.
* **Intermediate:** **ELK Stack** (Elasticsearch, Logstash, Kibana) and lightweight **EFK Stack** (replacing heavy Logstash with **Fluent Bit** for Kubernetes/container log shipping).
* **Advanced:** Index Lifecycle Management (Hot -> Warm -> Cold -> Delete), PII log scrubbing/masking, trace correlation IDs, and lightweight alternatives (Grafana Loki).
* **Whiteboard Diagram Concept:** *3 Panels:* (1) App Containers Emitting JSON Logs -> (2) Fluent Bit (EFK) / Logstash (ELK) Parser Pipe -> (3) Elasticsearch Index + Kibana Explorer.

### `03-traces-jaeger/`
* **Beginner:** Why metrics/logs alone fail in microservices; Traces, Spans, Parent-Child span relationships, and Trace Context Propagation (`traceparent` HTTP header).
* **Intermediate:** Instrumenting microservices to export spans to **Jaeger** (or Grafana Tempo); diagnosing latency waterfalls and N+1 database bottlenecks.
* **Advanced:** Head-based vs. Tail-based sampling (keeping 100% of error/slow traces while sampling 1% of healthy traffic) to control storage cost.
* **Whiteboard Diagram Concept:** *3 Panels:* (1) Request Entering Gateway with `Trace-ID` -> (2) Multi-Service Span Waterfall -> (3) Tail Sampler Sending Error Traces to Jaeger.

### `04-otel-collector/`
* **Beginner:** Vendor neutrality with **OpenTelemetry (OTel)**; unified telemetry standard for Metrics, Logs, and Traces without vendor lock-in.
* **Intermediate:** Separation of duties: Developers instrument applications using **OTel SDKs**, while DevOps deploys and configures the **OTel Collector** (**Receivers** -> **Processors** -> **Exporters**) to route data to Prometheus, EFK, and Jaeger.
* **Advanced:** Collector deployment patterns (Agent DaemonSet sidecar vs. Central Gateway pool), PII redaction processors, and auto-instrumentation operators in Kubernetes.
* **Whiteboard Diagram Concept:** *3 Panels:* (1) Apps with OTel SDKs Sending OTLP -> (2) OTel Collector (`Receivers` -> `Processors` -> `Exporters`) -> (3) Fan-Out to Prometheus, EFK & Jaeger.

---

## Module 05: Python for DevOps (`05-python-for-devops/`)
> **Goal:** Move beyond brittle Bash scripts into clean, testable Python automation and cloud SDKs.

### `01-basics-files-loops/`
* **Beginner:** When to choose Python over Bash shell scripts; virtual environments (`venv`/`uv`), variables, data types (`dict`, `list`, `set`), conditionals (`if-else`), loops, file handling (`pathlib`), and basic memory management.
* **Intermediate:** Key DevOps Python modules (`os`, `sys`, `shutil`, `subprocess.run`, `json`, `yaml`, `requests`/`httpx`), exception handling, structured `logging`, and CLI tools (`argparse` / `typer`).
* **Advanced:** Cloud automation with **`boto3`** (AWS SDK) and **`kubernetes`** Python client, async I/O (`asyncio`) for concurrent health checks, and `pytest` + `moto` mocking.
* **Whiteboard Diagram Concept:** *3 Panels:* (1) Bash vs. Python Decision Boundary -> (2) File/JSON/YAML Parser & `subprocess` Runner -> (3) `boto3` & `kubernetes` Client Automation Loop.

### `02-projects-and-ai-assisted/`
* **Beginner — Portfolio Project 1 (VM Health Check Reporter):** Collect CPU, memory, and disk metrics from a server and export a structured report to a PDF, Excel sheet, or log file.
* **Intermediate — Portfolio Project 2 & 3:**
  * **Automated File Operations Utility:** Scripted file parsing, archival, or log rotation workflows.
  * **Cloud Provisioning via Python SDK (`boto3`):** Programmatically spin up an AWS EC2 instance or EKS cluster without Terraform.
* **Advanced — Vibe Coding & Human-in-the-Loop:** Using Claude or GitHub Copilot to generate Python automation from your architectural specs, then reviewing, testing in lower environments, and promoting safely to production.
* **Whiteboard Diagram Concept:** *3 Panels:* (1) Project 1: VM Metrics -> PDF/Excel Health Report -> (2) Project 2 & 3: File Ops + `boto3` EC2/EKS Provisioner -> (3) AI-Assisted Code Gen -> Lower Env Test -> Prod Gate.

---

## Module 06: GenAI for DevOps (`06-genai-for-devops/`)
> **Focus:** Mastering AI-assisted DevOps workflows and **AgentOps / LLMOps** for production AI systems.

### `01-ai-assisted-devops/`
* **Beginner:** Using AI coding tools (**Claude**, **Codex**, **OpenCode**, **OpenRouter**) with structured prompt engineering to generate Dockerfiles, Kubernetes manifests, GitHub Actions, Terraform, and Ansible playbooks.
* **Intermediate:** Using LLMs for log root-cause summarization, IaC pull-request reviews, and translating incident timelines into post-mortem drafts.
* **Advanced:** Acting as a strict **Human-in-the-Loop Moderator** (since LLMs frequently hallucinate deprecated DevOps APIs); automated verification loops (`tflint`, `checkov`, `kubeconform`), preventing secret leakage into prompts, and local/private LLM setups.
* **Whiteboard Diagram Concept:** *3 Panels:* (1) Engineer Spec + Context -> (2) LLM (Claude/Codex/OpenRouter) Drafts IaC -> (3) Policy & Lint Gate (`Checkov`/`TFLint`) + Human Review Before Apply.

### `02-ai-agents-ops/`
* **Beginner:** Chatbots vs. Autonomous Ops Agents; deploying production AI agents on managed cloud platforms (**AWS Bedrock**, **Azure AI Foundry**, or **Google Cloud Gemini Enterprise Agent Platform**).
* **Intermediate:** Connecting agents to external infrastructure tools via **MCP (Model Context Protocol)** servers and wiring up **RAG (Retrieval-Augmented Generation)** pipelines over internal runbooks and docs.
* **Advanced — Production Governance & Day-2 AgentOps:**
  * **Agent Evaluations (Evals):** Automated testing pipelines to detect and prevent hallucinations.
  * **IAM & Security:** Treating agents as non-human identities with strict least-privilege IAM roles.
  * **Governance & Guardrails:** Input/output safety filters and Human-in-the-Loop (HITL) approval gates before mutating infrastructure.
  * **Cost Optimization:** Token quotas, model routing, and alerts to prevent runaway token bills.
  * **Private Networking:** Isolating agents inside private VPC endpoints without public internet exposure.
* **Whiteboard Diagram Concept:** *3 Panels:* (1) Agent Deployment & Tooling (`Bedrock`/`Foundry`/`Gemini Enterprise` -> `MCP Tools` & `RAG`) -> (2) Security, Networking & IAM (Private VPC + Least-Privilege Agent IAM) -> (3) Day-2 Evals & Cost Guardrails (Hallucination Eval Pipeline + Token Budget Alerts).

---

## Ready-to-Use VS Code Agent Prompt (Generate Notes, Labs & Diagram)

Open **VS Code Chat (Agent Mode)** inside `devops-2027-roadmap/` and paste this prompt whenever you want to populate a module folder:

```text
Let's build the complete learning package for `[FOLDER_PATH]` (for example: `06-genai-for-devops/02-ai-agents-ops/`).

1. Read the topics for `[FOLDER_PATH]` from `DEVOPS_2027_MASTER_PLAN.md`.
2. Create `NOTES.md` inside `[FOLDER_PATH]/` structured into:
   - **Plain-English Analogy & Why It Matters**
   - **Beginner -> Intermediate -> Advanced Progression** (covering every topic listed in the master plan with real commands and mental models)
   - **Architectural Decisions & Trade-offs** (What we choose, Alternatives considered, Why rejected)
   - **Production Pitfalls & Interview Questions**
3. Create a hands-on runnable example inside `[FOLDER_PATH]/lab/` (e.g., runnable YAML, Terraform, Dockerfile, or Python script).
4. Using `skills/SKETCH-DIAGRAM-SKILL.md`, create `[FOLDER_PATH]/diagram_prompt.txt` containing the complete 3-panel hand-drawn whiteboard diagram prompt from the master plan, and generate `architecture.png` if image generation tools are available.
```
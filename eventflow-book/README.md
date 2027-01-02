# EventFlow DevOps Engineering Visual Playbook

A 150-page-grade, hands-on **DevOps Engineering Visual Playbook** that takes one connected microservices platform — **EventFlow** (Online Event & Ticket Booking Platform) — from local architecture and Linux fundamentals all the way to Amazon EKS, GitOps, observability, DevSecOps, and production reliability.

> This is the primary 13-phase playbook and PDF pipeline. Archived standalone TicketFlow lab/code files remain under `../dev-ops-book/phases/`.

---

## Consistency Lock (Single Source of Truth)

Every phase, diagram, script, Dockerfile, Terraform module, Ansible role, Kubernetes manifest, Helm chart, CI/CD workflow, and alert rule reuses these locked contracts:

| Contract | Locked Value |
| --- | --- |
| Project | `EventFlow` (Online Event & Ticket Booking Platform) |
| AWS Region | `us-east-1` (N. Virginia) |
| Kubernetes Namespaces | `eventflow-dev`, `eventflow-staging`, `eventflow-prod` |
| `web` | React + Vite + NGINX SPA · `:3000` · public · `/healthz` |
| `booking-api` | Node.js 20 REST API · `:4000` · public via `/api/*` · `/api/healthz`, `/api/readyz` |
| `ticket-worker` | Python 3.12 async QR/ticket generator · `:5000` · private · `/healthz` |
| `postgres` | PostgreSQL 16 transactional DB · `:5432` · private |
| `redis` | Redis 7 distributed seat locks + async job queue · `:6379` · private |

---

## Repository Layout

```text
eventflow-book/
├── book/
│   ├── 00-front-matter.md              # Cover, EventFlow overview, Master 13-Phase TOC
│   ├── 01-foundations/                 # 01-*.md through 05-*.md
│   ├── 02-linux-networking/
│   ├── 03-git-github-local/
│   ├── 04-docker-containers/
│   ├── 05-aws-cloud-foundations/
│   ├── 06-terraform-iac/
│   ├── 07-ansible-config/
│   ├── 08-kubernetes-eks/
│   ├── 09-ingress-domain-https/
│   ├── 10-cicd-helm-gitops/
│   ├── 11-monitoring-observability/
│   ├── 12-devsecops-reliability/
│   └── 13-portfolio-interview/
├── assets/
│   ├── diagrams/                       # Vector SVG playbook sheets (phase-01/..phase-13/)
│   └── visual-prompts/                 # Hand-drawn ruled-notebook AI card prompts
├── styles/
│   ├── book.css                        # Clean A4 field-manual print CSS (WeasyPrint)
│   └── notebook.css                    # Warm cream ruled-notebook CSS theme
├── scripts/
│   ├── build_pdf.sh                    # Compiles book/**/*.md -> dist/devops-playbook*.pdf
│   └── verify_book.sh                  # Validates headings, SVG links, scripts, fences, secrets
├── dist/                               # Compiled PDF outputs (gitignored; built in CI)
├── README.md
└── .gitignore
```

Automated PDF CI runs from the repository root workflow [`.github/workflows/build-pdf.yml`](../.github/workflows/build-pdf.yml) whenever files under `eventflow-book/**` change on `main`.

---

## Build & Verify Commands

Requires `bash`, `python3` (for verification), and `pandoc` + `weasyprint` (for PDF compilation).

```bash
# Validate headings, SVG links, bash syntax, fenced code blocks, and secret hygiene
./scripts/verify_book.sh

# Build full standard A4 field-manual PDF -> dist/devops-playbook.pdf
./scripts/build_pdf.sh

# Build a single phase PDF -> dist/devops-playbook-phase-01.pdf
./scripts/build_pdf.sh --phase 01

# Build full ruled-notebook PDF -> dist/devops-playbook-notebook.pdf
./scripts/build_pdf.sh --theme notebook
```

---

## 13-Phase Roadmap Tracker

| Phase | Directory | Core Focus | Pages | SVGs | Prompts | Status |
| --- | --- | --- | :---: | :---: | :---: | --- |
| 01 | `book/01-foundations/` | DevOps + Project Foundations | 5 / 5 | 3 | Yes | Complete |
| 02 | `book/02-linux-networking/` | Linux, Networking + Scripting | 5 / 5 | 2 | Yes | Complete |
| 03 | `book/03-git-github-local/` | Git, GitHub + Local Setup | 5 / 5 | 2 | Yes | Complete |
| 04 | `book/04-docker-containers/` | Docker + Containers | 5 / 5 | 2 | Yes | Complete |
| 05 | `book/05-aws-cloud-foundations/` | AWS Cloud Foundations | 5 / 5 | 2 | Yes | Complete |
| 06 | `book/06-terraform-iac/` | Terraform IaC | 5 / 5 | 2 | Yes | Complete |
| 07 | `book/07-ansible-config/` | Ansible Configuration | 5 / 5 | 2 | Yes | Complete |
| 08 | `book/08-kubernetes-eks/` | Kubernetes + Amazon EKS | 5 / 5 | 2 | Yes | Complete |
| 09 | `book/09-ingress-domain-https/` | Ingress, Domain + HTTPS | 5 / 5 | 2 | Yes | Complete |
| 10 | `book/10-cicd-helm-gitops/` | CI/CD, Helm + GitOps | 5 / 5 | 2 | Yes | Complete |
| 11 | `book/11-monitoring-observability/` | Monitoring + Observability | 5 / 5 | 2 | Yes | Complete |
| 12 | `book/12-devsecops-reliability/` | DevSecOps + Reliability | 5 / 5 | 2 | Yes | Complete |
| 13 | `book/13-portfolio-interview/` | Portfolio + Interview Prep | 5 / 5 | 2 | Yes | Complete |

**Overall progress:** `65 / 65` visual note pages · `27` vector SVGs · `13` prompt sheets (`13 / 13` phases complete).

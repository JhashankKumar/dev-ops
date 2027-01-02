---
title: "EventFlow DevOps Engineering Visual Playbook"
subtitle: "From Local Architecture to Automated, Observable Amazon EKS Production"
author: "EventFlow Engineering"
date: "2026"
lang: "en-US"
---

<div class="cover-page">
  <span class="cover-badge">FIELD MANUAL · 13 PHASES · 65 VISUAL PAGES</span>
  <h1>EventFlow DevOps Engineering Visual Playbook</h1>
  <p class="cover-subtitle">Build, containerize, provision, secure, observe, and operate one connected microservices platform — from first commit to production Amazon EKS.</p>
  <div class="cover-meta">
    <div><strong>Project:</strong> EventFlow (Online Event &amp; Ticket Booking)</div>
    <div><strong>AWS Region:</strong> <code>us-east-1</code> (N. Virginia)</div>
    <div><strong>Namespaces:</strong> <code>eventflow-dev</code> · <code>eventflow-staging</code> · <code>eventflow-prod</code></div>
    <div><strong>Progression:</strong> Local → Docker → AWS → EKS → Automated &amp; Observable Prod</div>
  </div>
</div>

## About This Playbook

Every DevOps tool in this book is taught in service of **one continuous production-shaped project**: **EventFlow**, an online event discovery and ticket booking platform where seat inventory correctness, low-latency checkout, and asynchronous ticket generation matter.

Rather than switching toy apps every chapter, each phase extends the exact same repository, service names, port contract, environment variables, AWS region (`us-east-1`), Terraform modules, and Kubernetes namespaces.

## Strict Service & Port Contract

| Service | Runtime / Tech | Port | Exposure | Health Endpoints | Responsibility |
| --- | --- | :---: | --- | --- | --- |
| `web` | React + Vite + NGINX SPA | `:3000` | Public (`/`) | `/healthz` | Event catalog, seat selection UI, checkout status |
| `booking-api` | Node.js 20 REST API | `:4000` | Public (`/api/*`) | `/api/healthz`, `/api/readyz` | Seat holds, idempotent orders, Redis queue producer |
| `ticket-worker` | Python 3.12 async worker | `:5000` | Private | `/healthz` | Consumes booking jobs, generates QR ticket artifacts |
| `postgres` | PostgreSQL 16 | `:5432` | Private | `pg_isready` | Durable events, seats, bookings, idempotency keys |
| `redis` | Redis 7 | `:6379` | Private | `PING` → `PONG` | Distributed seat locks (`SET NX PX`) + async job queue |

## Progression Path

```text
Ph 01           Ph 02–03         Ph 04        Ph 05–07       Ph 08–09       Ph 10–13
Start    ──▶   Run Locally  ──▶  Docker  ──▶  AWS Cloud  ──▶ Amazon EKS ──▶ Automated &
(Design)       (Linux & Git)    (Compose)    (IAM/VPC/TF)    (Ingress/TLS)  Observable Prod
```

## Locked Architectural Constants

- **AWS Region:** `us-east-1` (locked in Phase 01, reused identically across Phases 05–13).
- **Kubernetes Namespaces:** `eventflow-dev`, `eventflow-staging`, `eventflow-prod`.
- **Config Style:** 12-Factor environment variables; zero secrets committed to Git.
- **Image Tagging:** Immutable Git SHA tags (`eventflow/<service>:<git-sha>`), never `:latest` in production.
- **Safety:** Always run cloud steps in an account you control, inspect Terraform plans before applying, and destroy sandbox resources when finished.

## Master 13-Phase Table of Contents

| Phase | Title | Key Deliverables |
| :---: | --- | --- |
| 01 | **DevOps + Project Foundations** | SDLC & DORA metrics, EventFlow architecture & port matrix, 12-Factor config, monorepo stubs, ADR-001 |
| 02 | **Linux, Networking + Scripting** | Processes/`systemd`, `ss`/`tcpdump`, DNS/HTTP/TLS debugging, strict Bash automation, log parser |
| 03 | **Git, GitHub + Local Setup** | Trunk branching & PR rules, `gitleaks` pre-commit hooks, local Postgres/Redis, full-stack smoke test |
| 04 | **Docker + Containers** | Namespaces/cgroups/layers, multi-stage non-root Dockerfiles, Compose healthchecks, distroless/alpine tuning |
| 05 | **AWS Cloud Foundations** | IAM least privilege, VPC/subnets/NAT/routes, Security Groups & NACLs, ECR, RDS & ElastiCache |
| 06 | **Terraform IaC** | Remote S3 state + locking, modular `modules/` + `envs/`, VPC/SG/RDS/ECR/EKS modules, drift & cost checks |
| 07 | **Ansible Configuration** | Inventories & SSH hardening, idempotent roles/templates, bastion tooling, Ansible Vault, check-mode verification |
| 08 | **Kubernetes + Amazon EKS** | EKS setup, Deployments/Services/Probes, ConfigMaps/External Secrets/IRSA, HPA/PDB, StatefulSets & debugging |
| 09 | **Ingress, Domain + HTTPS** | AWS LBC vs. NGINX Ingress, `/` & `/api` routing, Route 53, `cert-manager` TLS, security headers |
| 10 | **CI/CD, Helm + GitOps** | GitHub Actions CI, EventFlow umbrella Helm chart, ArgoCD App-of-Apps, promotion & canary/rollback |
| 11 | **Monitoring + Observability** | `kube-prometheus-stack`, RED/USE Grafana dashboards, Loki JSON logs, OpenTelemetry traces, Alertmanager |
| 12 | **DevSecOps + Reliability** | Trivy/SBOM/SonarQube, RBAC & default-deny NetworkPolicies, RDS PITR, `k6` load & chaos drills, SLOs |
| 13 | **Portfolio + Interview Prep** | Storytelling, production README, Day-2 runbooks, top 20 troubleshooting scenarios, final PDF release |

## How to Read Each Visual Note Page

Each page (`book/XX-phase/YY-topic.md`) is organized to help you understand a
concept, apply it, and confirm the result. Sections vary by topic, but most pages
include:

1. **Goal and context** — What you will learn, when it matters, and any prerequisites
   or safety concerns.
2. **Concept and mental model** — Plain-language explanations of key terms, followed
   by a diagram or short flow where useful.
3. **Guided implementation** — Numbered steps that explain why you are doing each
   task, with commands and configuration close to the relevant explanation.
4. **Verification** — Commands, expected results, and what those results demonstrate.
5. **Troubleshooting and production notes** — Common symptoms, likely causes, and
   practical next steps.
6. **Takeaways and next steps** — A short recap or pointer to a related topic.

Not every section applies to every topic. Read commands and cloud-resource changes
carefully before running them, especially where a page calls out account, cost, or
production-safety requirements. Phase completion is summarized in the roadmap above;
individual pages do not repeat a progress tracker.

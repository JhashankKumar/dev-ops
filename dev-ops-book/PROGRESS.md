# Playbook Progress

Complete phases in order. A phase is complete only after its implementation and visual
note are present, documented verification has been run, and the review checklist has
no outstanding critical issues.

## Foundation

- [x] Playbook README and architecture overview
- [x] Phase and visual-note base directories

## Phases

- [x] Phase 01 — TicketFlow foundations and architecture
- [x] Phase 02 — Linux, networking, and Bash automation
- [x] Phase 03 — Git workflows and local development
- [x] Phase 04 — Docker and multi-stage containerization
- [x] Phase 05 — AWS core foundations
- [x] Phase 06 — Terraform infrastructure as code
- [x] Phase 07 — Ansible configuration management
- [x] Phase 08 — Kubernetes and Amazon EKS
- [x] Phase 09 — Ingress, Route 53, ALB, and HTTPS
- [x] Phase 10 — GitHub Actions CI/CD
- [x] Phase 11 — Argo CD and Helm GitOps
- [x] Phase 12 — Observability and monitoring
- [x] Phase 13 — Security, reliability, disaster recovery, and interview prep

## Operational guardrails

- Use short-lived, least-privilege credentials; do not commit secrets or Terraform
  state.
- Pin tool, provider, action, and container versions in executable configurations.
- Run cloud examples only in an account and region you control, and review estimated
  cost before applying changes.
- Keep each phase's verification results and cleanup steps with that phase.

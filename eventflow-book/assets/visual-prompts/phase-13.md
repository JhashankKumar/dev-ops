# Phase 13 — Ruled-Notebook Visual Card Prompts

Ready-to-paste prompts for generating optional hand-drawn, top-down ruled-notebook study cards matching the EventFlow Visual Playbook style.

**Shared Style Suffix (append to any prompt below):**
> Top-down flat-lay photo of a clean ruled notebook page on warm cream paper (`#fffdf7`), subtle pale-blue horizontal lines and thin pink left margin line, neat dark-navy (`#1e3a8a`) technical pen handwriting and crisp rounded boxes, minimal pastel highlight accents (sky blue, mint green, soft amber), small pill badge in the top-left reading `PHASE 13 • PORTFOLIO & INTERVIEW`, zero clutter, crisp legibility, A4 vertical composition.

---

## Card 13.1 — Architecture Storytelling (60s / 3m / 10m Pitch)
Draw a 3-tier pyramid of interview pitch cards: top tip `60s Elevator` (problem + 5-service stack + headline result), middle `3m Deep Dive` (Redis seat lock + GitOps + observability), base `10m Whiteboard` (trade-offs, bottlenecks, AWS cost levers, failure modes). Add a small side box labeled `STAR Format`. Bottom amber banner: `Key Takeaway: Lead with business impact and trade-offs, not a list of tool logos.`

## Card 13.2 — Portfolio GitHub README Showcase
Draw a clean wireframe mockup of an exemplary GitHub `README.md` page showing a badge strip (`CI`, `Trivy`, `EKS`, `Terraform`, `SLO 99.9%`), an embedded architecture diagram box, a `Quick Start` command block, a `Production Proof` metrics table (`p95`, `RPO`, `RTO`, `0 double-bookings`), and links to runbooks & postmortems. Bottom amber banner: `Key Takeaway: Recruiters scan for 20 seconds — prove it runs, scales, and recovers.`

## Card 13.3 — Day-2 Operational Runbooks Triage Tree
Draw a clean branching flowchart from `Alert Fires` into three color-coded runbook cards: `1. Bad Deploy Rollback` (ArgoCD/kubectl undo), `2. High Checkout Latency p95` (Tempo → scale worker/API), and `3. RDS Failover / Read-Only` (AWS events + `pg_is_in_recovery()`), converging into a green footer: `Alert Clear → Postmortem → Regression Test`. Bottom amber banner: `Key Takeaway: Restore customers first; investigate root cause after MTTR stops.`

## Card 13.4 — Top 20 Production Troubleshooting Playbook
Draw a neat 4-column index sheet grid representing the 4-step debugging habit: `Symptom` → `First Command` → `Root Cause` → `Fix`, with mini icons for `CrashLoopBackOff`, `ImagePullBackOff`, `502 Bad Gateway`, `DNS Failure`, and `OOMKilled`. Bottom amber banner: `Key Takeaway: Interviewers score how calmly you isolate layers — network, pod, config, or DB.`

## Card 13.5 — Final v1.0.0 Release & PDF Build
Draw a celebratory graduation checklist sheet showing all 13 phases ticked `[■]`, `verify_book.sh PASS`, two PDF output icons (`eventflow-playbook.pdf` standard + `eventflow-notebook.pdf` ruled-paper edition), and a Git tag stamp `v1.0.0`. Bottom amber banner: `Key Takeaway: Ship a verified, reproducible artifact — your portfolio is now production-ready.`

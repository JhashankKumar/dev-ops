# Phase 13 • Page 13.2 — Portfolio README Showcase

> **Goal:** Ship a crisp, recruiter-ready GitHub `README.md` for EventFlow featuring status badges, clear architecture visuals, reproducible quick-start steps, and verifiable reliability metrics.

This page helps you shape the repository landing page for two readers: someone scanning for a few seconds and someone who wants to verify or run the project. Put the architecture and evidence near the top, then make deeper instructions easy to find.

---

## Mental Model / Visual Diagram

```text
First 5s: Title + Badge Strip ──▶ Next 10s: Architecture SVG + Proof Table ──▶ Deep Dive: Quick Start + Runbooks
```

| README Section | Reader Goal | Keep Under |
| --- | --- | --- |
| Header + Badges | Immediately see tech stack & passing CI gates | 8 lines |
| Architecture Diagram | Understand public vs. private boundaries at a glance | 1 SVG + 2-line caption |
| Production Proof Table | Verify measurable SRE outcomes (not vague claims) | 6 rows |
| Quick Start | Run locally or inspect manifests without guesswork | 10 commands |
| Runbooks & Postmortems | Show Day-2 operational maturity | 4 links |

The table is a space budget, not a requirement to remove useful information. Keep each section focused on the reader's next question: what is this, how is it built, what evidence supports the claims, and where can I learn more?

---

## Hands-On Implementation

### 1. Copy-Pasteable Portfolio `README.md` Template

Start in the root of the public EventFlow repository where this README will live. Copy the template there, replace `your-org` with the intended GitHub username, and confirm the referenced diagram, runbooks, postmortem template, workflow, and scripts exist at those paths before publishing. The template's commands and claims are examples to validate against the project; do not present a proof result unless you have the corresponding evidence.

Save this as the root `README.md` in your public `eventflow` GitHub repository (replace `your-org` with your GitHub username):

````markdown
# EventFlow — Production-Grade Event & Ticket Booking Platform

![CI Security Gate](https://img.shields.io/github/actions/workflow/status/your-org/eventflow/security-gate.yml?label=CI%20%2B%20Trivy%20%2B%20SBOM)
![AWS Region](https://img.shields.io/badge/AWS-us--east--1-FF9900?logo=amazonaws&logoColor=white)
![Kubernetes](https://img.shields.io/badge/EKS-Kubernetes%201.30-326CE5?logo=kubernetes&logoColor=white)
![Terraform](https://img.shields.io/badge/IaC-Terraform-7B42BC?logo=terraform&logoColor=white)
![SLO](https://img.shields.io/badge/SLO-99.9%25%20Availability-16A34A)
![Release](https://img.shields.io/badge/version-v1.0.0-1E3A8A)

EventFlow is an end-to-end cloud-native ticket booking platform engineered to prevent double-booked seats under flash traffic while demonstrating modern DevOps, GitOps, DevSecOps, and SRE practices.

## Architecture

![EventFlow Production Architecture on AWS EKS](https://raw.githubusercontent.com/your-org/eventflow/main/docs/diagrams/eventflow-final-prod-architecture.svg)
*Figure 1: Route 53 + ALB TLS terminate at the public edge, forwarding `/` to `web:3000` and `/api/*` to `booking-api:4000`. Worker, PostgreSQL 16, and Redis 7 remain strictly private under default-deny Kubernetes NetworkPolicies. (Replace with your relative path `docs/diagrams/eventflow-final-prod-architecture.svg` once copied into your repo.)*

## Service & Port Matrix

| Service | Runtime | Port | Exposure | Health Endpoint |
| --- | --- | --- | --- | --- |
| `web` | React + Vite + NGINX | `:3000` | Public (`/`) | `/healthz` |
| `booking-api` | Node.js 20 | `:4000` | Public (`/api/*`) | `/api/healthz`, `/api/readyz` |
| `ticket-worker` | Python 3.12 | `:5000` | Private | `/healthz` |
| `postgres` | PostgreSQL 16 (RDS Multi-AZ) | `:5432` | Private | TCP readiness |
| `redis` | Redis 7 | `:6379` | Private | `PING` |

## Verifiable Engineering Proof

| Capability | Evidence | Measured Result |
| --- | --- | --- |
| Concurrency safety | `tests/load/eventflow-booking.js` (`k6` hot-seat test) | `1` created, `49` `409 Conflict`, `0` double-bookings |
| Checkout latency | Grafana RED dashboard + `k6` ramp | `p95 = 214 ms` (SLO `< 500 ms`) |
| Disaster recovery | `scripts/rds-pitr-drill.sh` (`us-east-1`) | `RPO ≤ 5 min`, measured `RTO = 11 min` |
| Supply-chain security | GitHub Actions SonarQube + Trivy + Syft | `0` unignored `HIGH/CRITICAL` CVEs, CycloneDX SBOM per SHA |
| Zero-trust K8s | `k8s/security/networkpolicies-prod.yaml` | `web` → `postgres:5432` verified blocked |
| Distributed tracing | OTel Collector → Grafana Tempo | Single trace spans HTTP, Redis, PG, and async QR job |

## Local Quick Start

```bash
git clone https://github.com/your-org/eventflow.git
cd eventflow
cp .env.example .env
docker compose up --build -d
curl -s http://localhost:4000/api/readyz
```

## Day-2 Operations & Documentation

- [Runbook: Bad Deploy Rollback](docs/runbooks/bad-deploy-rollback.md)
- [Runbook: High Checkout Latency (p95 Spike)](docs/runbooks/high-checkout-latency.md)
- [Runbook: RDS Failover / Read-Only State](docs/runbooks/rds-failover-readonly.md)
- [Blameless Postmortem Template](docs/postmortems/TEMPLATE.md)

## Security Note

No real AWS keys, TLS private keys, or production secrets exist in this repository. Runtime secrets are injected via AWS Secrets Manager / IRSA.
````

### 2. Two-Minute Demo Walkthrough Checklist

Use the checklist as a recording plan: show the evidence in a sequence a viewer can follow, and keep the sensitive-data check as a final pre-publication gate.

Before recording a Loom/YouTube portfolio demo (keep it **under 3 minutes**):

- [ ] Show the GitHub Actions Security Gate passing (SonarQube + Trivy + SBOM artifact)
- [ ] Show ArgoCD showing `eventflow-prod` as `Synced` and `Healthy`
- [ ] Show Grafana RED/USE dashboard live with non-zero traffic
- [ ] Click a `trace_id` from Loki directly into the Tempo waterfall showing `booking-api` → `ticket-worker`
- [ ] Run the negative NetworkPolicy test (`web` blocked from `postgres:5432`)
- [ ] Confirm zero secrets or real account IDs appear in the browser tab or terminal output

---

## Verification Checklist

Run this check from the root of the repository that contains the README template. It checks local, relative Markdown link targets; `NONE` means the checked relative targets were found, not that external links or claims have been independently verified.

```bash
# Confirm README renders locally with zero broken relative links
python3 - <<'PY'
from pathlib import Path
import re
readme = Path("README.md").read_text(encoding="utf-8")
missing = []
for target in re.findall(r"\[[^\]]+\]\((?!https?://)([^)#]+)", readme):
    if not Path(target).exists():
        missing.append(target)
print("Missing links:", missing if missing else "NONE")
PY
```

**Expected output:**

```text
Missing links: NONE
```

---

## Production Gotchas

Before publishing, review the page as a first-time visitor: links should resolve in the repository, evidence should have context, and screenshots should not expose real account or credential data.

1. **Screenshot walls with zero context.**
   - *Symptom:* README embeds 12 giant screenshots with no captions or proof metrics.
   - *Fix:* Use 1 crisp architecture diagram + 1 concise proof table + 1 3-minute demo GIF/video link.
2. **Broken relative image links on GitHub.**
   - *Symptom:* Diagram renders locally in VS Code but shows a broken icon on `github.com`.
   - *Fix:* Commit SVGs inside the same repository with exact case-sensitive relative paths (`docs/diagrams/...`).
3. **Leaving personal AWS Account IDs or real webhook URLs in terminal screenshots.**
   - *Symptom:* Public portfolio accidentally leaks infrastructure metadata.
   - *Fix:* Blur or mask sensitive identifiers before uploading demo videos or PNGs.

## Takeaways

- Put the platform, architecture, and verifiable proof where a reader can find them quickly.
- Check every local link and replace placeholders before publishing.
- Treat screenshots and demo output as public: remove sensitive identifiers and secrets.

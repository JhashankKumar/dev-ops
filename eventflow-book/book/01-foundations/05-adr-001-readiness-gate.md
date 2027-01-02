# Phase 01 • Page 1.5 — ADR-001 & Phase 01 Readiness Gate

> **Goal:** Document *why* EventFlow chose its baseline architecture in an immutable ADR and run an objective readiness check before moving to Linux, networking, and local execution in Phase 02.

An **Architecture Decision Record (ADR)** captures the context, chosen approach, alternatives, and consequences of an important design choice. The readiness gate is a separate, repeatable check of Phase 01 files and basic syntax; it is not a deployment or infrastructure-provisioning step.

First record the choices so a future reader can understand their rationale. Then run the gate to catch missing files or invalid stubs before continuing.

---

## Mental Model / Visual Diagram

The ADR explains the decision; the gate checks that the listed Phase 01 artifacts exist and pass its basic checks. A passing result is the handoff to Phase 02.

```text
Context (Problem) ──▶ Decision (Locked Choice) ──▶ Alternatives Rejected ──▶ Consequences
                                  │
                                  ▼
                   [Phase 01 Readiness Gate Script]
                     ├── Contract YAML present
                     ├── .env.example passes (us-east-1)
                     ├── All 3 service stubs valid
                     └── ADR-001 committed
                                  │
                                  ▼
                          READY FOR PHASE 02
```

---

## Hands-On Implementation

### 1. Write `eventflow/docs/adr/001-eventflow-architecture-baseline.md`

Save the accepted baseline with its context, locked contracts, rejected alternatives, and trade-offs. This gives later changes a decision to refer back to instead of treating the architecture as unexplained convention.

```bash
cat <<'EOF' > eventflow/docs/adr/001-eventflow-architecture-baseline.md
# ADR-001: EventFlow Five-Service Architecture and AWS Region Baseline

- **Status:** Accepted
- **Date:** 2026-12-29
- **Deciders:** EventFlow Platform Engineering

## Context
EventFlow sells time-sensitive event tickets where concurrent users frequently race
for the same seat. We need a production-shaped microservices baseline that teaches
real DevOps workflows (Docker, Terraform, Ansible, EKS, GitOps, Observability,
DevSecOps) without drowning engineers in excessive service sprawl.

## Decision
1. **Five components with a strict port contract:**
   - `web` — React + Vite + NGINX SPA (`:3000`, public `/`, `/healthz`)
   - `booking-api` — Node.js 20 REST API (`:4000`, public `/api/*`, `/api/healthz`, `/api/readyz`)
   - `ticket-worker` — Python 3.12 async QR/ticket generator (`:5000`, private, `/healthz`)
   - `postgres` — PostgreSQL 16 transactional database (`:5432`, private)
   - `redis` — Redis 7 distributed seat locks + async job queue (`:6379`, private)
2. **Single AWS region:** Lock `us-east-1` (N. Virginia) across all IaC, ECR, RDS,
   ElastiCache, EKS, and monitoring resources.
3. **Kubernetes namespaces:** `eventflow-dev`, `eventflow-staging`, `eventflow-prod`.
4. **Monorepo layout:** `apps/`, `infra/`, `k8s/`, `docs/`, `scripts/` with
   per-service build boundaries.
5. **12-Factor config:** Inject environment variables and secrets at runtime; build
   one immutable Git-SHA-tagged image per service.

## Alternatives Considered
- **Single monolith:** Simpler initially, but hides inter-service networking, async
  queue scaling, separate runtime Dockerfiles, and distributed tracing needed for
  production DevOps practice.
- **8+ microservices + Kafka:** Realistic for massive orgs, but multiplies Terraform,
  CI, and debugging overhead before fundamentals are mastered.
- **Multi-region active-active on Day 1:** Unnecessary cost and complexity prior to
  achieving single-region HA and tested RDS PITR recovery.

## Consequences
- **Positive:** Clear public/private blast radius, polyglot CI/CD practice (JS/Node/Python),
  non-blocking QR generation, and consistent names across all 13 phases.
- **Trade-off:** Requires managing two datastores (`postgres` + `redis`), readiness
  probes that separate process health from dependency health, and eventual consistency
  while QR tickets are generated asynchronously.
EOF
```

### 2. Create the Phase 01 Readiness Gate (`eventflow/scripts/phase-01-gate.sh`)

The gate checks the Phase 01 artifacts and runs the environment, Python, and—when available—Node.js checks. It reports missing files or failed checks, and exits nonzero if any required check fails.

```bash
cat <<'EOF' > eventflow/scripts/phase-01-gate.sh
#!/usr/bin/env bash
set -Eeuo pipefail

fail=0
check_file() {
  local path="$1"
  if [[ -f "$path" ]]; then
    printf '[PASS] file exists: %s\n' "$path"
  else
    printf '[FAIL] missing file: %s\n' "$path" >&2
    fail=1
  fi
}

check_file "docs/dora-baseline.md"
check_file "docs/architecture-contract.yaml"
check_file "docs/adr/001-eventflow-architecture-baseline.md"
check_file ".env.example"
check_file ".gitignore"
check_file "apps/web/public/healthz"
check_file "apps/booking-api/src/server.js"
check_file "apps/ticket-worker/src/worker.py"

./scripts/check-env-contract.sh .env.example || fail=1
python3 -m py_compile apps/ticket-worker/src/worker.py || fail=1

if command -v node >/dev/null 2>&1; then
  node --check apps/booking-api/src/server.js || fail=1
else
  printf '[WARN] node not installed locally — skipping JS syntax check\n'
fi

if grep -Eq 'region: us-east-1' docs/architecture-contract.yaml; then
  printf '[PASS] AWS region locked to us-east-1\n'
else
  printf '[FAIL] AWS region not locked to us-east-1\n' >&2
  fail=1
fi

if ((fail != 0)); then
  printf '\nPHASE 01 GATE: FAILED\n' >&2
  exit 1
fi
printf '\nPHASE 01 GATE: PASSED — ready for Phase 02 (Linux, Networking + Scripting)\n'
EOF
chmod +x eventflow/scripts/phase-01-gate.sh
```

---

## Verification Checklist

Run from `eventflow/`. The shell syntax check validates the gate script itself; running it then checks the files and stubs. A `PHASE 01 GATE: PASSED` line means the checks in this script succeeded, not that cloud infrastructure has been provisioned. If Node.js is unavailable, the script warns and skips its JavaScript syntax check.

```bash
cd eventflow
bash -n scripts/phase-01-gate.sh
./scripts/phase-01-gate.sh
```

**Expected output:**

```text
[PASS] file exists: docs/dora-baseline.md
[PASS] file exists: docs/architecture-contract.yaml
[PASS] file exists: docs/adr/001-eventflow-architecture-baseline.md
[PASS] file exists: .env.example
[PASS] file exists: .gitignore
[PASS] file exists: apps/web/public/healthz
[PASS] file exists: apps/booking-api/src/server.js
[PASS] file exists: apps/ticket-worker/src/worker.py
PASS: .env.example satisfies all 10 required EventFlow config keys (region=us-east-1)
[PASS] AWS region locked to us-east-1

PHASE 01 GATE: PASSED — ready for Phase 02 (Linux, Networking + Scripting)
```

---

## Production Gotchas

1. **Editing an accepted ADR silently after implementation changes.**
   - *Symptom:* Future engineers trust ADR-001 and misdiagnose production architecture because reality diverged undocumented.
   - *Fix:* Treat ADRs as append-only. When reversing a decision, mark ADR-001 `Superseded by ADR-00X` and write a new ADR explaining the migration trigger.
2. **Skipping readiness gates because "it's just setup".**
   - *Symptom:* Missing `.gitignore` entries or wrong port numbers linger until Phase 04 (Docker) or Phase 08 (EKS), compounding debugging time across three layers.
   - *Fix:* Never start the next phase until the previous gate script exits `0`.
3. **Mixing region names inside later configs.**
   - *Symptom:* ECR lives in `us-east-1` while Terraform deploys EKS in `us-west-2`, adding cross-region egress fees and latency.
   - *Fix:* Gate on `AWS_REGION=us-east-1` in CI using `check-env-contract.sh`.

## Takeaways

- Use an ADR to preserve the reasoning behind a decision, including its trade-offs.
- Run the readiness gate before moving on; keep ADRs append-only and supersede decisions with a new record.

**Previous:** [1.4 — Monorepo Scaffolding & Service Stubs](04-monorepo-scaffolding-stubs.md) · **Next:** [Phase 02 — Processes, Signals & `systemd`](../02-linux-networking/01-processes-signals-systemd.md)

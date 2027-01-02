# Phase 01 • Page 1.1 — SDLC & DORA Metrics

> **Goal:** Establish a shared delivery loop and measurable throughput/stability baseline so every automation step you add to EventFlow improves real production outcomes instead of adding ceremony.

This page connects the software delivery life cycle (SDLC)—the path from planning a change to learning from its release—to four DORA metrics. Two describe **throughput** (how quickly and often changes reach users); two describe **stability** (how often releases fail and how quickly service recovers). Looking at both groups helps distinguish useful delivery improvements from simply shipping faster.

Start with the loop and metric definitions below, then record a simple baseline. Later phases can compare their automation and operational data with that starting point.

---

## Mental Model / Visual Diagram

The loop shows that deployment is not the end of delivery: observing the service and recovering from problems feed learning back into the next plan.

```text
Plan & Code ──▶ Build & Test ──▶ Release (ECR) ──▶ Deploy (EKS) ──▶ Observe ──▶ Recover
     ▲                                                                            │
     └──────────────────── Blameless Feedback & Postmortems ──────────────────────┘
```

![EventFlow Delivery Loop and Four DORA Metrics](../../assets/diagrams/phase-01/sdlc-dora-loop.svg)

| DORA Metric | Category | EventFlow Definition | Elite Target |
| --- | --- | --- | --- |
| Deployment Frequency (DF) | Throughput | How often `web`, `booking-api`, or `ticket-worker` ships to `eventflow-prod` | On-demand / daily |
| Lead Time for Changes (LT) | Throughput | Elapsed time from merged commit on `main` to healthy pod in `eventflow-prod` | `< 1 hour` |
| Change Failure Rate (CFR) | Stability | % of production deploys causing an incident, rollback, or hotfix | `< 5%` |
| Failed Deployment Recovery Time (MTTR) | Stability | Time from alert firing to service restored in `eventflow-prod` | `< 15 minutes` |

---

## Hands-On Implementation

The scorecard is a manual starting point, not automated measurement. It records what is known today alongside the later targets and the sources that can support them. The helper appends individual deployment events to a local CSV so the team can begin building a history.

### 1. Create the DORA Baseline File (`eventflow/docs/dora-baseline.md`)

Create the documentation folder and save the measurement window, current baseline, intended targets, and future data sources together. Keeping these values in one file makes later comparisons easier.

```bash
mkdir -p eventflow/docs
cat <<'EOF' > eventflow/docs/dora-baseline.md
# EventFlow DORA Metrics Baseline

- **Project:** EventFlow (Online Event & Ticket Booking Platform)
- **AWS Region:** `us-east-1`
- **Production Namespace:** `eventflow-prod`
- **Measurement Window:** Trailing 30 days

| Metric | Phase 01 Baseline (Manual) | Phase 10+ Target (Automated) | Data Source |
| --- | --- | --- | --- |
| Deployment Frequency | Manual / weekly | Daily or on-demand | GitHub Actions + ArgoCD sync history |
| Lead Time for Changes | 2-3 days | < 60 minutes | Git commit timestamp -> EKS rollout event |
| Change Failure Rate | Unknown (untracked) | < 5% | Rollback/revert PRs / total prod deploys |
| Failed Deploy Recovery | > 60 minutes | < 15 minutes | Alertmanager resolved - firing timestamp |

## Instrumentation Rules
1. Tag every container image with the immutable Git SHA (`<service>:<git-sha>`).
2. Never deploy straight from a laptop to `eventflow-prod` after Phase 10.
3. Log every production rollback with a short tag (`rollback: true`) on the PR.
EOF
```

### 2. Add a Lightweight Local Deployment-Log Helper (`eventflow/scripts/record-dora.sh`)

This helper records one event when you invoke it; it does not collect deployment data automatically. The arguments identify the service, environment, Git SHA, outcome, and lead time, while the CSV accumulates the entries for later review.

```bash
mkdir -p eventflow/scripts
cat <<'EOF' > eventflow/scripts/record-dora.sh
#!/usr/bin/env bash
set -Eeuo pipefail

service="${1:?usage: record-dora.sh <service> <env> <git-sha> <outcome:ok|rollback> <lead_minutes>}"
env_name="${2:?environment required (dev|staging|prod)}"
git_sha="${3:?git sha required}"
outcome="${4:?outcome required (ok|rollback)}"
lead_minutes="${5:?lead time in minutes required}"

case "$service" in
  web|booking-api|ticket-worker) ;;
  *) printf 'ERROR: unknown EventFlow service: %s\n' "$service" >&2; exit 2 ;;
esac
case "$outcome" in
  ok|rollback) ;;
  *) printf 'ERROR: outcome must be ok or rollback (got %s)\n' "$outcome" >&2; exit 2 ;;
esac

mkdir -p docs
csv="docs/dora-events.csv"
if [[ ! -f "$csv" ]]; then
  printf 'timestamp_utc,service,environment,git_sha,outcome,lead_minutes\n' > "$csv"
fi

printf '%s,%s,%s,%s,%s,%s\n' \
  "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$service" "$env_name" "$git_sha" "$outcome" "$lead_minutes" >> "$csv"
printf 'Recorded DORA event for %s (%s) -> %s\n' "$service" "$env_name" "$csv"
EOF
chmod +x eventflow/scripts/record-dora.sh
```

---

## Verification Checklist

Run these commands inside `eventflow/`. The syntax check catches shell errors before execution; the sample invocation should append one row to `docs/dora-events.csv`.

```bash
cd eventflow
bash -n scripts/record-dora.sh
./scripts/record-dora.sh booking-api dev a1b2c3d ok 42
cat docs/dora-events.csv
```

**Expected output:**

```text
Recorded DORA event for booking-api (dev) -> docs/dora-events.csv
timestamp_utc,service,environment,git_sha,outcome,lead_minutes
2026-12-29T10:00:00Z,booking-api,dev,a1b2c3d,ok,42
```

*(Your UTC timestamp will reflect the current clock.)*

The recorded row confirms that the helper accepted the sample arguments and wrote an event. It is a local log entry, not proof that a production rollout succeeded.

---

## Production Gotchas

1. **Optimizing speed without stability ("deploy fast, break prod").**
   - *Symptom:* Deployment Frequency rises, but Change Failure Rate spikes above 15% and customers lose seat reservations mid-checkout.
   - *Fix:* Always pair Throughput metrics (DF, LT) with Stability metrics (CFR, MTTR). Gate merges on automated tests and keep instant rollback ready.
2. **Measuring lead time from Jira ticket creation instead of commit.**
   - *Symptom:* Engineering lead time looks noisy and unactionable because product backlog wait time dominates.
   - *Fix:* Track DORA Lead Time from **first commit (or PR merge)** to **healthy `eventflow-prod` rollout** using CI timestamps (`git log -1 --format=%cI`).
3. **Vanity metrics hiding silent failures.**
   - *Symptom:* Counting `argocd app sync` as a successful deploy even when pods crash into `CrashLoopBackOff`.
   - *Fix:* Only record `ok` after Kubernetes `kubectl rollout status deploy/<service> -n eventflow-prod --timeout=120s` exits `0`.

## Takeaways

- Pair delivery-speed metrics with stability metrics; neither group tells the whole story alone.
- Keep the baseline and event log as a starting point for later automated measurement.

**Next:** [1.2 — EventFlow Architecture & Port Matrix](02-eventflow-architecture-ports.md)

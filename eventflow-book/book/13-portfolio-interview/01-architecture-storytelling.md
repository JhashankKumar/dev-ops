# Phase 13 • Page 13.1 — Architecture Storytelling & Interview Pitch

> **Goal:** Frame EventFlow into crisp 60-second, 3-minute, and 10-minute interview narratives highlighting engineering trade-offs, bottlenecks solved, and AWS cost controls.

Use this page to turn the platform design into an answer that fits the time and audience. Lead with the customer problem, then connect each design choice to evidence you can explain and defend. The timings are practice targets, not a reason to rush through unfamiliar details.

---

## Mental Model / Visual Diagram

```text
60s Elevator Pitch ──▶ 3m System Walkthrough ──▶ 10m Whiteboard Deep Dive
 (problem + outcome)    (data flow + GitOps)      (trade-offs + bottlenecks + cost)
         │                       │                           │
         └─────────────── STAR + Metrics Anchors ────────────┘
```

![EventFlow Final Production Architecture on AWS EKS](../../assets/diagrams/phase-13/eventflow-final-prod-architecture.svg)

The three time slots add depth rather than introduce three different stories: start with the problem and result, then explain the path through the system, and finally discuss why the design was chosen. **STAR** means Situation, Task, Action, Result; it keeps the 3-minute answer grounded in a problem and a demonstrable outcome. In this page, p95 means the latency below which 95% of measured requests finish.

| Time Slot | Audience | What You Must Cover | Trap to Avoid |
| --- | --- | --- | --- |
| 60 seconds | Recruiter / Hiring Manager | Ticket-drop double-booking problem, 5-service EKS architecture, headline reliability metrics | Listing 20 tool names with zero "why" |
| 3 minutes | Senior DevOps / SRE | Booking lock flow, CI/CD security gate, ArgoCD GitOps, 3-pillar observability | Spending 2 minutes reading YAML syntax |
| 10 minutes | Principal / Panel Loop | Trade-offs (EKS vs ECS, single-region vs multi-region), bottlenecks, AWS cost levers, failure drills | Claiming "zero trade-offs" or "100% uptime" |

---

## Hands-On Implementation

Practice the sections in order. Keep the core problem and evidence consistent across all three versions; add implementation detail only when the longer time slot and audience call for it.

### 1. The 60-Second Elevator Pitch (Memorize & Personalize)

Use the sample as a structure, not a script to repeat mechanically. Be ready to explain any metric or tool you name, and personalize claims only with results you can verify from the EventFlow exercises.

> "I built **EventFlow**, a production-style online event and ticket booking platform running on AWS EKS in `us-east-1`. The core engineering problem is preventing double-booked seats during flash ticket drops while keeping checkout fast. I separated the platform into a React SPA (`web:3000`), a Node.js API (`booking-api:4000`), and an async Python QR generator (`ticket-worker:5000`) backed by PostgreSQL 16 and Redis 7. Redis handles short-lived seat locks with a PostgreSQL unique constraint as the hard source of truth, and QR generation runs asynchronously over `ticket:jobs`. Infrastructure is Terraform IaC, deploys flow through GitHub Actions with Trivy/SBOM/SonarQube gates into ArgoCD GitOps, and reliability is backed by Prometheus, Loki, OpenTelemetry/Tempo, `99.9%` SLO burn-rate alerts, default-deny NetworkPolicies, and tested RDS PITR restores."

### 2. The 3-Minute STAR Walkthrough

Use one short statement for each STAR element. The numbered actions are evidence for the result, not a list of technologies to recite.

- **Situation:** During high-concurrency ticket drops, synchronous PDF/QR generation blocks API threads and naive database reads let two buyers reserve the same seat.
- **Task:** Architect, automate, secure, and observe a cloud-native platform that guarantees zero double-bookings, `< 500ms` checkout p95 latency, and repeatable deployments across `dev`, `staging`, and `prod`.
- **Action:**
  1. Provisioned VPC, EKS, RDS PostgreSQL 16 (Multi-AZ, 14-day backups), and ECR in `us-east-1` with modular Terraform.
  2. Built immutable SHA-tagged images gated by SonarQube, Trivy IaC/image CVE scans, and Syft CycloneDX SBOMs, promoted via ArgoCD.
  3. Enforced zero-trust Kubernetes with least-privilege RBAC and default-deny `NetworkPolicy` manifests (`web` cannot reach Postgres/Redis).
  4. Instrumented metrics, structured JSON logs (`trace_id`/`booking_id`), and W3C distributed tracing stitched through Redis `ticket:jobs`.
- **Result:** Proved `0` double-bookings under `k6` hot-seat contention + mid-flight pod-kill chaos, `11-minute` measured PITR RTO (`≤ 5m` RPO), and `< 15m` MTTR rollback playbooks.

### 3. The 10-Minute Trade-Off, Bottleneck & Cost Matrix

For each row, explain the pressure behind the decision, what the alternative would change, and the cost or operational consequence. The matrix is a prompt for discussion; it does not replace evidence from the matching project exercise.

| Design Decision | Chosen Option | Alternative Rejected | Trade-Off / Reasoning |
| --- | --- | --- | --- |
| Orchestrator | Amazon EKS | ECS Fargate / EC2 Docker | Higher control-plane cost (~$73/mo), chosen for GitOps, CRDs, NetworkPolicies, and portable K8s skills |
| Region topology | Single region (`us-east-1`), Multi-AZ | Active-active multi-region | Matches realistic `99.9%` SLO (`43.8m/mo` budget) while avoiding 2× DB replication cost & split-brain complexity |
| Seat locking | Redis `SET NX` + PG `UNIQUE` constraint | PG `SERIALIZABLE` only | Redis absorbs burst contention quickly; PG constraint guarantees correctness even if Redis restarts |
| Ticket QR work | Async `ticket-worker` via `ticket:jobs` | Sync inside `POST /api/bookings` | Keeps HTTP checkout p95 `< 250ms` even if QR image generation slows or restarts |
| Cost optimization | `gp3` storage, `t4g` RDS, right-sized requests, spot non-prod nodes | `gp2` + oversized `m5.2xlarge` | Cuts monthly lab/staging spend 40–60% without sacrificing production isolation |

---

## Verification Checklist

Record one attempt at each length. Afterward, check the recording against the criteria below: it should fit the time, follow the intended sequence, and use only metrics you can trace to project evidence.

Record yourself once delivering all three versions with a stopwatch:

```text
[ ] 60s pitch finishes between 50–65 seconds without mentioning YAML details
[ ] 3m walkthrough covers: booking lock -> CI/CD + GitOps -> observability -> reliability proof
[ ] 10m whiteboard covers at least 3 explicit trade-offs and 2 AWS cost levers
[ ] Every metric cited matches EventFlow docs (99.9% SLO, RPO <= 5m, RTO <= 20m, 0 double-bookings)
```

---

## Production Gotchas

Use these checks when rehearsing: a concise answer should explain the reason for a tool, distinguish measured results from targets, and make cost part of the design discussion.

1. **Tool-soup storytelling.**
   - *Symptom:* Interviewers interrupt with *"okay, but why did you pick that?"* because you only rattled off logos.
   - *Fix:* Attach a **problem + trade-off + result** to every tool you mention (e.g., *"Promtail + Loki with low-cardinality labels so we avoided Elasticsearch memory costs"*).
2. **Fabricating metrics you cannot defend.**
   - *Symptom:* Saying *"we handled 1M RPS"* without explaining connection pooling, NAT limits, or ALB scaling.
   - *Fix:* Quote **exact, reproducible lab numbers** from your `k6` and PITR drill outputs in Phase 12.
3. **Ignoring cost when asked about architecture.**
   - *Symptom:* Strong technical answer loses points in senior loops because it never mentions AWS bill impact.
   - *Fix:* Always state one concrete cost lever (`NAT Gateway` consolidation, `gp3`, `t4g` Graviton, spot instances for `dev`/`staging`).

## Takeaways

- Keep one consistent story: customer problem, design choice, and defensible result.
- Match the depth to the audience; use the longer answer to explain trade-offs, operations, and cost.
- Rehearse against the checklist and verify every quoted metric before an interview.

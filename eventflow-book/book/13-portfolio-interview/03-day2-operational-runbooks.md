# Phase 13 • Page 13.3 — Day-2 Operational Runbooks

> **Goal:** Maintain three battle-tested Day-2 runbooks enabling any on-call engineer to stabilize RDS failover, checkout p95 latency spikes, and bad production deployments in under 15 minutes.

These runbooks are intended to guide an on-call engineer from an alert to a bounded mitigation and a check that service recovered. A runbook is not a substitute for incident coordination: before running any command, confirm that you are authorized to act and that your AWS account, region, and Kubernetes context target the intended production environment. Several steps below change production resources.

---

## Mental Model / Visual Diagram

```text
Alert Fires ──▶ Identify Failing Layer (2m) ──▶ Execute Stabilizing Runbook ──▶ Verify Recovery ──▶ Postmortem (48h)
                 ├─ DB down/read-only  ──▶ Runbook 1 (RDS Failover)
                 ├─ p95 > 500ms/queue  ──▶ Runbook 2 (Latency Spike)
                 └─ Deploy < 30m ago   ──▶ Runbook 3 (Bad Deploy Rollback)
```

![EventFlow Day-2 Incident Triage Decision Tree](../../assets/diagrams/phase-13/day2-incident-triage-tree.svg)

---

## Hands-On Implementation

Start with the runbook whose trigger matches the alert. Read the symptom and severity first, gather the listed evidence, and use the recovery criteria to decide whether the incident is stabilized. Keep the exact commands and their targets unchanged when adapting these examples.

### Runbook 1 — RDS Failover or Read-Only State (`docs/runbooks/rds-failover-readonly.md`)

- **Trigger:** `booking-api` returns HTTP `500` with `cannot execute INSERT in a read-only transaction` or `ECONNREFUSED :5432`; `/api/readyz` returns `503`.
- **Severity:** **P1 (Critical)** — customer ticket purchases halted.

The two RDS commands report instance status, availability zone, Multi-AZ configuration, endpoint, and recent events. The next query checks whether the API's connection is to a server in recovery and reports its IP address; together, these observations help distinguish a failover/DNS issue from an unavailable database.

1. **Confirm AWS RDS state in `us-east-1`:**
   ```bash
   aws rds describe-db-instances --region us-east-1 --db-instance-identifier eventflow-prod-pg \
     --query 'DBInstances[0].{Status:DBInstanceStatus,AZ:AvailabilityZone,MultiAZ:MultiAZ,Endpoint:Endpoint.Address}'
   aws rds describe-events --region us-east-1 --source-type db-instance \
     --source-identifier eventflow-prod-pg --duration 60
   ```
2. **Verify whether `booking-api` is stuck on a stale DNS IP pointing at the old primary:**
   ```bash
   kubectl exec -n eventflow-prod deploy/booking-api -- node -e \
     "const {Client}=require('pg'); const c=new Client({connectionString:process.env.DATABASE_URL}); c.connect().then(()=>c.query('SELECT pg_is_in_recovery() AS ro, inet_server_addr() AS ip')).then(r=>{console.log(r.rows); process.exit(0);});"
   ```
3. **Mitigate:**
   Choose only the action supported by the findings. Restarting workloads and forcing an RDS failover are production changes; use the failover command only for the stated condition, and reconcile any emergency storage change with Terraform afterward.
   - If `ro == true` or connection pool holds dead sockets after a Multi-AZ failover, recycle pods immediately so Node.js reconnects to the promoted writer endpoint:
     ```bash
     kubectl rollout restart deploy/booking-api deploy/ticket-worker -n eventflow-prod
     kubectl rollout status deploy/booking-api -n eventflow-prod --timeout=120s
     ```
   - If the primary is genuinely unreachable and Multi-AZ did not promote automatically, force failover:
     ```bash
     aws rds reboot-db-instance --region us-east-1 --db-instance-identifier eventflow-prod-pg --force-failover
     ```
   - If storage is full (`storage-full`), scale `allocated_storage` up by 25% via Terraform or console emergency override and reconcile IaC afterward.
4. **Recovery Criteria:** `pg_is_in_recovery()` returns `false`, `/api/readyz` returns `200`, and `EventFlowHigh5xxRate` clears for 5 consecutive minutes. Treat all three as required evidence: a healthy endpoint alone does not show that the error rate has settled.

---

### Runbook 2 — High Checkout Latency (`p95 > 500ms`) (`docs/runbooks/high-checkout-latency.md`)

- **Trigger:** `EventFlowCheckoutLatencyP95` or `EventFlowQueueBacklog` fires.
- **Severity:** **P2 (Warning)** — escalate to P1 if 5xx exceeds `2%`.

Use the dashboards and read-only queries to identify the constrained layer before scaling or cancelling work. The mitigations change production replica counts or database query execution, so apply only the action that matches the observed bottleneck and then check the stated recovery signals.

1. **Pinpoint the slow layer in Tempo + Grafana:**
   - Open Grafana → **EventFlow RED & USE** → inspect whether delay is inside `booking-api` CPU, `postgres INSERT`, `redis`, or `ticket:jobs` queue depth.
2. **Check live pod saturation & HPA ceilings:**
   ```bash
   kubectl top pods -n eventflow-prod
   kubectl get hpa -n eventflow-prod
   ```
3. **Check Redis `ticket:jobs` backlog & active PostgreSQL locks:**
   ```bash
   kubectl exec -n eventflow-prod sts/redis -- redis-cli LLEN ticket:jobs
   kubectl exec -n eventflow-prod deploy/booking-api -- node -e \
     "const {Client}=require('pg'); const c=new Client({connectionString:process.env.DATABASE_URL}); c.connect().then(()=>c.query(\"SELECT state, wait_event_type, count(*) FROM pg_stat_activity WHERE datname='eventflow' GROUP BY 1,2\")).then(r=>{console.table(r.rows); process.exit(0);});"
   ```
4. **Mitigate based on finding:**
   - *CPU-throttled API:* temporarily bump `booking-api` replicas (`kubectl scale deploy/booking-api -n eventflow-prod --replicas=6`) and update HPA `maxReplicas` in Git.
   - *QR queue backlog (`> 500`):* scale `ticket-worker` (`kubectl scale deploy/ticket-worker -n eventflow-prod --replicas=6`).
   - *DB lock contention:* inspect slow queries via `pg_stat_activity` (`now() - query_start > interval '5 seconds'`) and cancel runaway read queries safely with `SELECT pg_cancel_backend(<pid>);`.
5. **Recovery Criteria:** Checkout `p95 < 500ms` for 10 minutes and `ticket:jobs` depth trending downward `< 100`. Verify both latency and queue trend; improvement in one does not prove the other has recovered.

---

### Runbook 3 — Bad Deploy Rollback (`docs/runbooks/bad-deploy-rollback.md`)

- **Trigger:** `EventFlowHigh5xxRate` or `EventFlowPodCrashLoop` fires within 30 minutes of a rollout.
- **Severity:** **P1 (Critical)** — mitigate first, debug later.

First identify the deployed image SHA so the rollback target is clear. When ArgoCD auto-sync is enabled, changing only the live Kubernetes object can be undone; the Git change and cluster state must converge on the known-good revision.

1. **Identify the bad revision and Git SHA:**
   ```bash
   kubectl rollout history deploy/booking-api -n eventflow-prod
   kubectl get deploy booking-api -n eventflow-prod -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'
   ```
2. **Rollback immediately (GitOps-safe order):**
   - If ArgoCD auto-sync is **enabled**, revert the image tag commit on `main` (preferred) OR temporarily disable auto-sync before `rollout undo`:
     ```bash
     # Fast emergency brake (prevents ArgoCD self-heal from re-applying broken SHA)
     argocd app set eventflow-prod --sync-policy none
     kubectl rollout undo deploy/booking-api -n eventflow-prod
     kubectl rollout status deploy/booking-api -n eventflow-prod --timeout=120s
     ```
3. **Verify health and smoke-test checkout:**
   ```bash
   curl -fsS https://api.eventflow.example.com/api/readyz
   curl -fsS https://api.eventflow.example.com/api/events | jq '. | length'
   ```
4. **Reconcile GitOps & record DORA rollback:**
   - Open a revert PR on `main` with label `rollback: true` restoring the previous known-good image SHA.
   - Re-enable ArgoCD automated sync once `main` matches production.
   - Start a blameless postmortem within 48 hours using `docs/postmortems/TEMPLATE.md`.

---

## Verification Checklist

Run these checks after reviewing the runbook references and before calling the documentation ready. The file listing confirms the expected local runbook files exist; the `runbook_url` search shows references in the observability rules.

```bash
# Confirm all three runbooks exist and are referenced in Alertmanager PrometheusRules
grep -rn "runbook_url:" k8s/observability/
ls -lh docs/runbooks/
```

**Expected output:**

```text
k8s/observability/eventflow-alert-rules.yaml:29:            runbook_url: "https://github.com/your-org/eventflow/blob/main/docs/runbooks/bad-deploy-rollback.md"
k8s/observability/eventflow-alert-rules.yaml:47:            runbook_url: "https://github.com/your-org/eventflow/blob/main/docs/runbooks/high-checkout-latency.md"
bad-deploy-rollback.md
high-checkout-latency.md
rds-failover-readonly.md
```

---

## Production Gotchas

Use these symptoms to recognize when the initial mitigation or documentation needs another look. Preserve diagnostic evidence before restarting workloads, and keep the GitOps source of truth aligned with production after an emergency change.

1. **`kubectl rollout undo` immediately overwritten by ArgoCD self-heal.**
   - *Symptom:* Rollback restores healthy pods for 15 seconds, then ArgoCD re-syncs the broken image SHA from Git.
   - *Fix:* Always run `argocd app set eventflow-prod --sync-policy none` before emergency imperative rollback, then revert Git and re-enable auto-sync.
2. **Stale DNS cache in Node.js after RDS failover.**
   - *Symptom:* RDS promotes the standby cleanly, yet `booking-api` keeps throwing read-only errors for 10+ minutes.
   - *Fix:* Restart pods to flush pooled TCP sockets and verify `pg` connection pool sets `idleTimeoutMillis` low enough (`30000`) to churn stale sockets.
3. **Runbooks rotting out of sync with real namespace names.**
   - *Symptom:* During a P1 outage, commands fail because the doc still references old namespace `prod`.
   - *Fix:* Review all runbooks quarterly during chaos/PITR game days and validate commands against `eventflow-prod`.

## Takeaways

- Confirm the production target and incident authority before running operational commands.
- Match the mitigation to observed evidence, then verify every stated recovery signal.
- After emergency changes, restore GitOps and IaC alignment and record the incident follow-up.

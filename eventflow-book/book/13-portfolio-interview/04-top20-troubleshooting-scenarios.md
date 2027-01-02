# Phase 13 • Page 13.4 — Top 20 Production Troubleshooting Scenarios

> **Goal:** Master 20 real-world EventFlow production troubleshooting interview scenarios using a repeatable four-step framework: **Symptom → First Command → Root Cause → Fix**.

Use each scenario to practice moving from an observable symptom to evidence, then to a likely cause and a targeted fix. The listed root cause is a hypothesis to test, not a conclusion to assume from the symptom alone.

---

## Mental Model / Visual Diagram

```text
Symptom Observed ──▶ First Diagnostic Command ──▶ Narrow Layer (Net / Pod / App / DB) ──▶ Targeted Fix + Prevention
```

| Layer | Scenarios Covered | Core Debug Tool |
| --- | --- | --- |
| Kubernetes Pods & Scheduling | #1–#5 | `kubectl describe`, `kubectl logs --previous`, `kubectl get events` |
| Networking, DNS & Ingress | #6–#10 | `nslookup`, `nc -z`, `kubectl get endpoints`, ALB target health |
| CI/CD, GitOps & Secrets | #11–#14 | `argocd app diff`, `trivy`, IRSA trust policy |
| Database, Redis & Concurrency | #15–#17 | `pg_stat_activity`, `redis-cli LLEN`, unique constraints |
| Observability & Reliability | #18–#20 | PromQL targets, Loki labels, Tempo `traceparent` |

When practicing, run the **First Command** mentally and name the part of its output you would inspect. Do not jump to the **Fix** until the evidence supports the listed cause; in a live incident, preserve useful logs and stabilize customer impact before deeper investigation.

---

## Hands-On Implementation

For each case, explain four things in order: what the user or operator sees, what you inspect first, what result would support the likely cause, and how the fix prevents recurrence. The notes below give a compact answer key; use the production gotchas after the scenarios to practice safe triage.

### 1. `booking-api` stuck in `CrashLoopBackOff` after deploy
- **Symptom:** Pod restarts repeatedly (`RESTARTS 7`, `CrashLoopBackOff`), 5xx climbing.
- **First Command:** `kubectl logs -n eventflow-prod deploy/booking-api --previous --tail=100`
- **Root Cause:** Missing required 12-Factor env var (`DATABASE_URL`) or syntax/migration error crashing process on boot.
- **Fix:** Restore missing Secret/ConfigMap key or roll back deploy SHA; add startup config validation test in CI.

### 2. Pod stuck in `ImagePullBackOff`
- **Symptom:** New replica fails to start with `ErrImagePull` / `ImagePullBackOff`.
- **First Command:** `kubectl describe pod -n eventflow-prod <pod-name> | grep -A10 Events`
- **Root Cause:** Wrong image tag (`:sha` not pushed to ECR) or EKS node IAM role missing `ecr:BatchGetImage` permission.
- **Fix:** Confirm tag exists with `aws ecr describe-images --region us-east-1` and fix ECR pull policy or pipeline tag typo.

### 3. `ticket-worker` killed with `OOMKilled` (exit code `137`)
- **Symptom:** Large QR batch causes worker pods to restart with `Last State: Terminated (Reason: OOMKilled)`.
- **First Command:** `kubectl describe pod -n eventflow-prod <worker-pod> | grep -E "Reason|Exit Code|Limits"`
- **Root Cause:** In-memory image buffer leak or memory limit (`256Mi`) too tight under concurrent jobs.
- **Fix:** Right-size memory limit after profiling, release image buffers per job, and alert at `> 85%` memory working set.

### 4. Pods stuck in `Pending` during ticket-drop autoscaling
- **Symptom:** HPA raised replicas from `2` to `6`, yet 4 pods sit `Pending` forever.
- **First Command:** `kubectl describe pod -n eventflow-prod <pending-pod> | grep -A6 Events`
- **Root Cause:** Insufficient CPU/memory on EKS nodes, AZ-locked PVC mismatch, or Cluster Autoscaler / Karpenter max node cap reached.
- **Fix:** Check `FailedScheduling` message; raise node-group max size or lower overly inflated CPU requests.

### 5. Liveness probe kills healthy slow pod repeatedly
- **Symptom:** Pod shows `Running` for 40s then `Killing: Liveness probe failed`, creating a restart loop under load.
- **First Command:** `kubectl get events -n eventflow-prod --sort-by=.lastTimestamp | grep Unhealthy`
- **Root Cause:** Liveness probe hits `/api/readyz` (which depends on Postgres) or has a `1s` timeout too tight during GC pauses.
- **Fix:** Keep liveness lightweight (`/api/healthz`, process alive only); reserve DB checks for **readiness** (`/api/readyz`).

### 6. `502 Bad Gateway` right after rolling update
- **Symptom:** Zero pod crashes, yet users see brief `502` spikes during every deploy.
- **First Command:** `kubectl logs -n ingress-nginx deploy/ingress-nginx-controller --tail=50 | grep "502"`
- **Root Cause:** Node.js closes the socket on `SIGTERM` before ALB/NGINX removes the terminating pod IP from endpoints.
- **Fix:** Add `preStop: sleep 5` hook and graceful HTTP server close (`server.close()`) with `terminationGracePeriodSeconds: 30`.

### 7. `503 Service Unavailable` with healthy pods running
- **Symptom:** Pods are `1/1 Running`, yet ingress returns `503` for `/api/*`.
- **First Command:** `kubectl get endpoints booking-api -n eventflow-prod`
- **Root Cause:** Service `selector` labels do not match Deployment pod template labels, or `targetPort` mismatches `:4000` (leaving `Endpoints: <none>`).
- **Fix:** Align `selector.app.kubernetes.io/name: booking-api` and verify named port `http -> 4000`.

### 8. `EAI_AGAIN postgres` DNS failures after applying security policies
- **Symptom:** All EventFlow pods simultaneously fail to resolve internal service names and external AWS APIs.
- **First Command:** `kubectl exec -n eventflow-prod deploy/booking-api -- nslookup postgres.eventflow-prod.svc.cluster.local`
- **Root Cause:** `default-deny-all` `NetworkPolicy` blocked egress UDP/TCP port `53` to `kube-dns`.
- **Fix:** Apply `allow-dns-egress` allowing UDP/TCP `:53` to namespace `kube-system` (`k8s-app=kube-dns`).

### 9. TLS certificate expired or browser shows `NET::ERR_CERT_INVALID`
- **Symptom:** HTTPS fails on `eventflow.example.com` after renewal window.
- **First Command:** `kubectl describe certificate -n eventflow-prod && kubectl get orders -n eventflow-prod`
- **Root Cause:** cert-manager HTTP-01/DNS-01 challenge blocked by ingress rule or missing Route 53 IAM permission.
- **Fix:** Check cert-manager logs, fix IAM/challenge path, and add an alert firing 21 days before cert expiry.

### 10. `web` SPA returns `404` on browser refresh of `/events/42`
- **Symptom:** Navigating from `/` works, yet pressing F5 on `/events/42` returns NGINX `404`.
- **First Command:** `kubectl exec -n eventflow-prod deploy/web -- cat /etc/nginx/conf.d/default.conf`
- **Root Cause:** Missing SPA fallback rule in NGINX config.
- **Fix:** Add `try_files $uri $uri/ /index.html;` inside `location /` while preserving explicit `/healthz` return `200`.

### 11. ArgoCD stuck `OutOfSync` despite manual `kubectl apply`
- **Symptom:** Cluster state reverts minutes after hotfixing a Deployment directly with `kubectl`.
- **First Command:** `argocd app diff eventflow-prod`
- **Root Cause:** GitOps drift — ArgoCD self-heal enforces Git as the single source of truth.
- **Fix:** Commit the fix to Git (or pause auto-sync explicitly during P1 mitigation) and let ArgoCD reconcile cleanly.

### 12. GitHub Actions ECR push fails with `AccessDenied` (OIDC/IRSA)
- **Symptom:** CI builds image cleanly but fails calling `ecr:InitiateLayerUpload`.
- **First Command:** `aws sts get-caller-identity` (in CI step) & inspect IAM trust policy `sub` condition.
- **Root Cause:** OIDC trust policy restricts `repo:org/repo:ref:refs/heads/main` while workflow runs on a PR or environment branch.
- **Fix:** Scope trust policy accurately to the intended repo/environment claim—never fall back to long-lived static AWS keys.

### 13. Trivy blocks hotfix deploy on an unrelated `CRITICAL` CVE
- **Symptom:** Urgent P1 hotfix PR fails CI container scan.
- **First Command:** `trivy image --severity CRITICAL --ignore-unfixed eventflow/booking-api:<sha>`
- **Root Cause:** Upstream base image (`node:20-alpine`) gained a newly published OS package CVE.
- **Fix:** Rebuild with updated pinned base digest + `apk upgrade --no-cache`; only add `.trivyignore` if proven unreachable with an expiry date.

### 14. Pod gets `AccessDenied` reading AWS Secrets Manager
- **Symptom:** `booking-api` starts then throws `User is not authorized to perform: secretsmanager:GetSecretValue`.
- **First Command:** `kubectl describe sa booking-api-sa -n eventflow-prod`
- **Root Cause:** Missing `eks.amazonaws.com/role-arn` annotation on the ServiceAccount or wrong OIDC provider thumbprint/sub in IAM trust policy.
- **Fix:** Bind the exact IRSA role ARN to `eventflow-prod:booking-api-sa` and test inside pod with `aws secretsmanager get-secret-value`.

### 15. `remaining connection slots are reserved` on RDS PostgreSQL 16
- **Symptom:** Checkout errors spike during HPA scale-out to 8 `booking-api` replicas.
- **First Command:** `SELECT count(*), state FROM pg_stat_activity GROUP BY state;`
- **Root Cause:** Each Node.js pod opens `pool.max=20` connections (`8 × 20 = 160` + worker), exhausting `db.t4g.medium` `max_connections`.
- **Fix:** Cap per-pod pool (`max: 8`), add PgBouncer/RDS Proxy for pooling, and alert at `> 75%` DB connections.

### 16. Double-booked seat reported during flash ticket drop
- **Symptom:** Two customers receive confirmation for seat `A-01`.
- **First Command:** `SELECT event_id, seat_id, count(*) FROM bookings WHERE status IN ('confirmed','ready') GROUP BY 1,2 HAVING count(*) > 1;`
- **Root Cause:** Code checked `SELECT status` then `INSERT` without a Redis lock *and* lacked a PostgreSQL `UNIQUE (event_id, seat_id)` constraint.
- **Fix:** Enforce a partial `UNIQUE` index in PostgreSQL as the final invariant + Redis `SET seat_lock:<evt>:<seat> NX PX 30000` to shed contention.

### 17. Redis `ticket:jobs` queue grows unbounded; QR tickets never arrive
- **Symptom:** Bookings succeed (`202`), yet `EventFlowQueueBacklog` fires and queue length hits `5,000+`.
- **First Command:** `kubectl logs -n eventflow-prod deploy/ticket-worker --tail=50` and `redis-cli LLEN ticket:jobs`
- **Root Cause:** Poison message crashing worker before ack, downstream S3/SMTP timeout, or HPA scaled only on CPU instead of queue depth.
- **Fix:** Add retry + dead-letter queue (`ticket:dlq`), fix failing job payload, and scale `ticket-worker` on queue depth metric (KEDA/Prometheus Adapter).

### 18. Prometheus shows zero metrics for `booking-api`
- **Symptom:** Grafana dashboards show `No data` even though `curl :4000/metrics` works inside the pod.
- **First Command:** `kubectl get servicemonitors -n monitoring -o yaml | grep -A3 labels`
- **Root Cause:** `ServiceMonitor` missing `release: kube-prometheus-stack` label or `Service` port `name` not matching `http`.
- **Fix:** Add matching selector label and confirm target status `up` on Prometheus `/api/v1/targets`.

### 19. Loki returns `maximum active stream limit exceeded`
- **Symptom:** Recent logs disappear in Grafana Explore during high traffic.
- **First Command:** `kubectl logs -n monitoring loki-0 --tail=100 | grep -i stream`
- **Root Cause:** High-cardinality field (`trace_id`, `booking_id`, or `user_id`) promoted into indexed Loki labels in Promtail.
- **Fix:** Keep labels strictly bounded (`namespace`, `service`, `level`) and filter high-cardinality fields dynamically via `| json | booking_id="..."`.

### 20. OpenTelemetry traces break between `booking-api` and `ticket-worker`
- **Symptom:** Tempo shows HTTP checkout span and Python QR span as two disconnected traces.
- **First Command:** Inspect a sample message in `ticket:jobs` via `redis-cli LINDEX ticket:jobs 0`
- **Root Cause:** W3C `traceparent` header was not serialized into the Redis JSON payload on `LPUSH` (or not extracted on `BRPOP`).
- **Fix:** Call `propagation.inject(context.active(), carrier)` before enqueue and `propagate.extract(msg["trace_headers"])` in the worker.

---

## Verification Checklist

Use this as a timed self-check. A strong answer names an observable clue from the command output, separates diagnosis from mitigation, and ends with a prevention measure rather than claiming the first hypothesis is certain.

Practice mock triage aloud:

```text
[ ] Can answer any 5 random scenarios in < 90 seconds each using Symptom -> Command -> Cause -> Fix
[ ] Can quote exact EventFlow ports (:3000, :4000, :5000, :5432, :6379) without hesitating
[ ] Always distinguish liveness (/api/healthz) from readiness (/api/readyz)
[ ] Always stabilize customer traffic before deep-diving root cause
```

---

## Production Gotchas

These habits keep a fast interview answer useful during a real incident too: preserve evidence, use precise commands, and explain how you would prevent a repeat.

1. **Jumping straight to a random restart without reading logs.**
   - *Symptom:* Restarting a crashing pod destroys the evidence if you skip `--previous` logs.
   - *Fix:* Capture `kubectl logs --previous` and `kubectl describe` first so root cause survives recovery.
2. **Answering interview troubleshooting with "I would check the console."**
   - *Symptom:* Weakens technical signal in senior DevOps interviews.
   - *Fix:* Name the exact CLI command or PromQL/LogQL query you would run first and *what output confirms your hypothesis*.
3. **Forgetting to mention prevention.**
   - *Symptom:* Fixing the immediate outage but leaving the cluster vulnerable to the exact same failure next week.
   - *Fix:* Close every answer with one concrete guardrail (alert, NetworkPolicy, UNIQUE constraint, CI gate, or runbook update).

## Takeaways

- Treat each listed root cause as a hypothesis and use the first command to gather evidence.
- Stabilize customer impact without discarding diagnostic evidence.
- Close each diagnosis with a targeted fix and one concrete prevention guardrail.

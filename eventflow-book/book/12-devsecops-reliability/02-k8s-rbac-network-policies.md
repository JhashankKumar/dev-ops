# Phase 12 • Page 12.2 — Kubernetes RBAC & Default-Deny NetworkPolicies

> **Goal:** Enforce least-privilege RBAC and default-deny `NetworkPolicy` manifests inside `eventflow-prod` so compromised workloads cannot read cluster secrets or reach unauthorized ports.

## At a glance

**RBAC** (role-based access control) answers who may use which Kubernetes API operations. A **ServiceAccount** is an identity for a workload; a **Role** grants namespaced permissions and a **RoleBinding** assigns those permissions to a user or group. **NetworkPolicy** controls which pod network connections are allowed, but only when the cluster network plugin enforces the policy.

These are production-impacting controls. A default-deny policy can interrupt application traffic, DNS, monitoring, or external dependencies if an allow rule is missing or selectors do not match. First confirm the EKS account, cluster, and namespace; check CNI policy enforcement and actual pod labels; apply and test the complete policy set in staging; then plan a monitored production rollout with an available rollback path. Do not apply default-deny to production as an unreviewed one-step change.

RBAC checks prove the Kubernetes API's authorization decision for the tested identity and verb/resource. They do not prove a user's real identity mapping is configured as expected. Listing NetworkPolicies proves objects exist, not that the CNI enforces them or that the rules allow the intended traffic.

---

## Mental Model / Visual Diagram

```text
default-deny-all (ingress + egress dropped unless explicitly allowed)

ingress-nginx ──:3000──▶ web            (NO route to postgres or redis)
ingress-nginx ──:4000──▶ booking-api ──┬──:5432──▶ postgres
                                       └──:6379──▶ redis
monitoring    ──:4000/:5000 (scrape)   ▲
ticket-worker (no ingress) ────────────┴──:5432──▶ postgres & :6379──▶ redis
```

![EventFlow Zero-Trust Kubernetes NetworkPolicy Allow Matrix](../../assets/diagrams/phase-12/devsecops-networkpolicy-matrix.svg)

| Subject | ServiceAccount / Role | Allowed Ingress | Allowed Egress |
| --- | --- | --- | --- |
| `web :3000` | `web-sa` (no k8s API token) | `ingress-nginx` `:3000` | DNS `:53` only |
| `booking-api :4000` | `booking-api-sa` (read own ConfigMap) | `ingress-nginx`, `monitoring` `:4000` | DNS `:53`, `postgres:5432`, `redis:6379`, `otel-collector:4317` |
| `ticket-worker :5000` | `ticket-worker-sa` (no k8s API token) | `monitoring` `:5000` | DNS `:53`, `postgres:5432`, `redis:6379`, `otel-collector:4317` |
| `postgres :5432` | `postgres-sa` | `booking-api`, `ticket-worker` `:5432` | None |
| `redis :6379` | `redis-sa` | `booking-api`, `ticket-worker` `:6379` | None |

---

## Hands-On Implementation

### 1. Least-Privilege RBAC (`k8s/security/rbac-eventflow-prod.yaml`)

The workload ServiceAccounts disable automatic API-token mounting; this reduces credentials available inside the pods, but does not remove other credentials such as application secrets. The read-only Role intentionally grants no Secret access. The `eventflow-developers` group binding applies only in `eventflow-prod`.

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: web-sa
  namespace: eventflow-prod
automountServiceAccountToken: false
---
apiVersion: v1
kind: ServiceAccount
metadata:
  name: booking-api-sa
  namespace: eventflow-prod
automountServiceAccountToken: false
---
apiVersion: v1
kind: ServiceAccount
metadata:
  name: ticket-worker-sa
  namespace: eventflow-prod
automountServiceAccountToken: false
---
# Read-only developer / on-call troubleshooting role (no Secret reads!)
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: eventflow-readonly
  namespace: eventflow-prod
rules:
  - apiGroups: [""]
    resources: ["pods", "pods/log", "services", "events", "configmaps"]
    verbs: ["get", "list", "watch"]
  - apiGroups: ["apps"]
    resources: ["deployments", "replicasets", "statefulsets"]
    verbs: ["get", "list", "watch"]
  - apiGroups: ["autoscaling"]
    resources: ["horizontalpodautoscalers"]
    verbs: ["get", "list", "watch"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: eventflow-readonly-binding
  namespace: eventflow-prod
subjects:
  - kind: Group
    name: eventflow-developers
    apiGroup: rbac.authorization.k8s.io
roleRef:
  kind: Role
  name: eventflow-readonly
  apiGroup: rbac.authorization.k8s.io
```

### 2. Default-Deny + Explicit Allow `NetworkPolicy` Set (`k8s/security/networkpolicies-prod.yaml`)

> Note: Ensure your EKS CNI supports NetworkPolicies (Calico, Cilium, or AWS VPC CNI Network Policy Agent enabled).

The first policy selects every pod in the namespace and blocks ingress and egress unless another applicable policy permits it. The remaining policies are the intended exceptions. A selector typo, a missing workload label, or a missing dependency rule can therefore cause an outage. Confirm the YAML and selectors against live workloads, and apply the default deny and required allows as one reviewed change. In production, coordinate the rollout and observe service health immediately.

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: default-deny-all
  namespace: eventflow-prod
spec:
  podSelector: {}
  policyTypes:
    - Ingress
    - Egress
---
# Allow DNS lookup inside kube-system for every EventFlow pod
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-dns-egress
  namespace: eventflow-prod
spec:
  podSelector: {}
  policyTypes:
    - Egress
  egress:
    - to:
        - namespaceSelector:
            matchLabels:
              kubernetes.io/metadata.name: kube-system
          podSelector:
            matchLabels:
              k8s-app: kube-dns
      ports:
        - protocol: UDP
          port: 53
        - protocol: TCP
          port: 53
---
# web:3000 — ingress only from ingress-nginx; no database egress
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-web
  namespace: eventflow-prod
spec:
  podSelector:
    matchLabels:
      app.kubernetes.io/name: web
  policyTypes:
    - Ingress
  ingress:
    - from:
        - namespaceSelector:
            matchLabels:
              kubernetes.io/metadata.name: ingress-nginx
      ports:
        - protocol: TCP
          port: 3000
---
# booking-api:4000 — ingress from ingress-nginx + Prometheus; egress to PG, Redis, OTel
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-booking-api
  namespace: eventflow-prod
spec:
  podSelector:
    matchLabels:
      app.kubernetes.io/name: booking-api
  policyTypes:
    - Ingress
    - Egress
  ingress:
    - from:
        - namespaceSelector:
            matchLabels:
              kubernetes.io/metadata.name: ingress-nginx
        - namespaceSelector:
            matchLabels:
              kubernetes.io/metadata.name: monitoring
      ports:
        - protocol: TCP
          port: 4000
  egress:
    - to:
        - podSelector:
            matchLabels:
              app.kubernetes.io/name: postgres
      ports:
        - protocol: TCP
          port: 5432
    - to:
        - podSelector:
            matchLabels:
              app.kubernetes.io/name: redis
      ports:
        - protocol: TCP
          port: 6379
    - to:
        - namespaceSelector:
            matchLabels:
              kubernetes.io/metadata.name: monitoring
          podSelector:
            matchLabels:
              app: otel-collector
      ports:
        - protocol: TCP
          port: 4317
---
# ticket-worker:5000 — private only (Prometheus scrape ingress); egress to PG, Redis, OTel
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-ticket-worker
  namespace: eventflow-prod
spec:
  podSelector:
    matchLabels:
      app.kubernetes.io/name: ticket-worker
  policyTypes:
    - Ingress
    - Egress
  ingress:
    - from:
        - namespaceSelector:
            matchLabels:
              kubernetes.io/metadata.name: monitoring
      ports:
        - protocol: TCP
          port: 5000
  egress:
    - to:
        - podSelector:
            matchLabels:
              app.kubernetes.io/name: postgres
      ports:
        - protocol: TCP
          port: 5432
    - to:
        - podSelector:
            matchLabels:
              app.kubernetes.io/name: redis
      ports:
        - protocol: TCP
          port: 6379
    - to:
        - namespaceSelector:
            matchLabels:
              kubernetes.io/metadata.name: monitoring
          podSelector:
            matchLabels:
              app: otel-collector
      ports:
        - protocol: TCP
          port: 4317
---
# postgres:5432 — strictly allow booking-api and ticket-worker only
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-postgres-ingress
  namespace: eventflow-prod
spec:
  podSelector:
    matchLabels:
      app.kubernetes.io/name: postgres
  policyTypes:
    - Ingress
  ingress:
    - from:
        - podSelector:
            matchLabels:
              app.kubernetes.io/name: booking-api
        - podSelector:
            matchLabels:
              app.kubernetes.io/name: ticket-worker
      ports:
        - protocol: TCP
          port: 5432
---
# redis:6379 — strictly allow booking-api and ticket-worker only
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-redis-ingress
  namespace: eventflow-prod
spec:
  podSelector:
    matchLabels:
      app.kubernetes.io/name: redis
  policyTypes:
    - Ingress
  ingress:
    - from:
        - podSelector:
            matchLabels:
              app.kubernetes.io/name: booking-api
        - podSelector:
            matchLabels:
              app.kubernetes.io/name: ticket-worker
      ports:
        - protocol: TCP
          port: 6379
```

After staging verification and production change approval, apply both manifests to the cluster context and namespace intended. These commands change production RBAC and network access; verify `kubectl config current-context` before running them.

```bash
kubectl apply -f k8s/security/rbac-eventflow-prod.yaml
kubectl apply -f k8s/security/networkpolicies-prod.yaml
```

---

## Verification Checklist

Run the authorization checks as an identity that is permitted to impersonate `alice`; otherwise the command may fail before testing the Role. The first `can-i` result should be `no` for Secret reads and the second `yes` for pod logs. These results test the requested group binding and API permission only.

The policy listing confirms policies are stored. The negative and positive `nc` checks exercise two specific paths from the selected pods: they do not test every service, port, DNS lookup, or external dependency. Run them in staging first and watch application health; do not treat a blocked path as success unless it is intentionally forbidden.

```bash
# 1. Verify least-privilege RBAC denies Secret reads and allows pod logs
kubectl auth can-i get secrets -n eventflow-prod --as=alice --as-group=eventflow-developers
kubectl auth can-i get pods/log -n eventflow-prod --as=alice --as-group=eventflow-developers

# 2. Verify NetworkPolicies are listed
kubectl get networkpolicies -n eventflow-prod

# 3. Negative connectivity test: web pod MUST NOT reach postgres:5432
kubectl exec -n eventflow-prod deploy/web -- sh -c 'nc -z -w 3 postgres 5432 && echo BREACH || echo BLOCKED_OK'

# 4. Positive connectivity test: booking-api MUST reach redis:6379
kubectl exec -n eventflow-prod deploy/booking-api -- sh -c 'nc -z -w 3 redis 6379 && echo ALLOWED_OK || echo FAIL'
```

**Expected output:**

```text
no
yes
NAME                     POD-SELECTOR                         AGE
allow-booking-api        app.kubernetes.io/name=booking-api   20s
allow-dns-egress         <none>                               20s
allow-postgres-ingress   app.kubernetes.io/name=postgres      20s
allow-redis-ingress      app.kubernetes.io/name=redis         20s
allow-ticket-worker      app.kubernetes.io/name=ticket-worker 20s
allow-web                app.kubernetes.io/name=web           20s
default-deny-all         <none>                               20s
BLOCKED_OK
ALLOWED_OK
```

If policies are listed but traffic still passes through a path meant to be blocked, check that the CNI enforces NetworkPolicy and that the source/destination pod labels and namespace selectors match. If an expected connection fails, check DNS, the target Service and endpoints, the target port, and whether an allow rule covers that exact path. A missing `nc` binary is a test-tool limitation, not evidence that the policy passed.

---

## Production Gotchas

1. **Forgetting `allow-dns-egress` after `default-deny-all`.**
   - *Symptom:* Every service suddenly crashes with `EAI_AGAIN postgres` or `Temporary failure in name resolution`.
   - *Fix:* Always apply `allow-dns-egress` (UDP + TCP port `53` to `kube-system` `k8s-app=kube-dns`) in the same commit as `default-deny-all`.
2. **NetworkPolicy manifests applied on a cluster with no policy enforcement.**
   - *Symptom:* `kubectl get networkpolicies` looks healthy, yet `web` can still connect directly to `postgres:5432`.
   - *Fix:* Always run the negative `nc -z` connectivity test above; on EKS enable `enableNetworkPolicy: true` in the `vpc-cni` add-on or install Cilium/Calico.
3. **Granting `secrets` read access inside `eventflow-readonly`.**
   - *Symptom:* Developers running `kubectl get secrets -o yaml` expose database passwords locally on laptops.
   - *Fix:* Exclude `secrets` from read-only Roles; manage production secrets via AWS Secrets Manager + IRSA / External Secrets Operator.

## Takeaways

- Least privilege limits what an identity can do; default-deny limits which network paths are available.
- Policy objects alone do not prove enforcement. Validate both a deliberately blocked path and a required allowed path.
- Roll out network restrictions safely: test the complete rule set in staging and monitor production during application.

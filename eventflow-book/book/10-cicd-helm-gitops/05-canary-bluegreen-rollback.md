# Phase 10 • Page 10.5 — Argo Rollouts Canary, `AnalysisTemplate` & Instant Rollback

> **Goal:** Replace risky all-at-once `RollingUpdate` deployments on `booking-api` with metric-gated progressive canary shifts (`10% → 25% → 50% → 100%`) driven by Argo Rollouts and Prometheus `AnalysisTemplate` checks, with sub-30-second rollback commands.

An all-at-once rollout replaces instances as a single deployment operation. A canary instead exposes a new revision to a growing portion of traffic while the existing stable revision remains available. Argo Rollouts manages the rollout steps; an `AnalysisTemplate` asks Prometheus for health signals and can stop progression when those signals fail.

**Production and rollback safety:** The manifests target `eventflow-prod` and reference the `eventflow-secrets` Secret; do not put secret values in these files. Treat `abort` as an emergency action during a bad active canary and `undo` as a cluster action that must be followed promptly by the documented Git revert. Git remains the source of desired state, so an uncorrected bad image tag can be applied again by ArgoCD. Before changing production, confirm the rollout and traffic-routing resources actually installed for this service.

## Mental Model / Visual Diagram

The percentages are traffic weights, not health scores. At each stage the analysis checks the configured 5xx error-rate and p95 latency conditions. The configured `failureLimit` allows up to two failed measurements before analysis fails; an abort returns traffic to the stable revision as described in the diagram.

![Argo Rollouts Progressive Canary and Automated Rollback Flow](../../assets/diagrams/phase-10/canary-rollback-flow.svg)

```text
Canary 10% (2m) ──▶ Canary 25% (3m) ──▶ Canary 50% (5m) ──▶ 100% Promoted (Healthy Prod)
       │                   │                   │
       └───────────────────┴───────────────────┴──▶ Prometheus AnalysisTemplate
                                                     error_rate < 1% AND p95 < 400ms
                                                          │ (FAIL x2)
                                                          ▼
                                               AUTO-ABORT (< 30s) ──▶ 100% Stable ReplicaSet + git revert
```

| Strategy | Best EventFlow Fit | Blast Radius | Extra Compute |
| --- | --- | :---: | :---: |
| **Canary (Argo Rollouts)** | `booking-api` (critical checkout & seat locks) | Starts at 10% | Low (~10–50% surge) |
| **Blue-Green (Argo Rollouts)** | `web` (instant UI asset cutover) | All-or-nothing flip | 2x during cutover |
| **Recreate** | `eventflow-dev` StatefulSets only | Full brief downtime | None |

## Hands-On Implementation

### 1. Install Argo Rollouts Controller & `kubectl` Plugin

The controller watches Rollout resources and performs their progressive steps; the kubectl plugin provides rollout-specific inspection and actions. The install command uses the upstream `latest` manifest URL, while the plugin command installs the matching platform download path shown here. In production, understand and control the version being installed.

```bash
kubectl create namespace argo-rollouts
kubectl apply -n argo-rollouts \
  -f https://github.com/argoproj/argo-rollouts/releases/latest/download/install.yaml

# Install kubectl-argo-rollouts CLI plugin (Linux amd64)
curl -fsSL -o /usr/local/bin/kubectl-argo-rollouts \
  https://github.com/argoproj/argo-rollouts/releases/latest/download/kubectl-argo-rollouts-linux-amd64
chmod +x /usr/local/bin/kubectl-argo-rollouts
kubectl argo rollouts version
```

### 2. Prometheus `AnalysisTemplate` (`k8s/rollouts/booking-api-analysis.yaml`)

This reusable template defines two Prometheus measurements: the 5xx request ratio must stay below `1%`, and p95 request duration must stay below `0.4` seconds (`400ms`). Each measurement is sampled every 30 seconds for up to four measurements, with a failure limit of two. The query's `clamp_min` protects the error-rate denominator from a zero denominator. The template defines the checks; the Rollout below attaches it to the canary strategy.

```yaml
apiVersion: argoproj.io/v1alpha1
kind: AnalysisTemplate
metadata:
  name: booking-api-slo-gate
  namespace: eventflow-prod
spec:
  args:
    - name: service-name
      value: booking-api
  metrics:
    - name: error-rate
      interval: 30s
      count: 4
      failureLimit: 2
      successCondition: result[0] < 0.01
      provider:
        prometheus:
          address: http://kube-prometheus-stack-prometheus.monitoring.svc.cluster.local:9090
          query: |
            sum(rate(http_requests_total{service="{{args.service-name}}",status=~"5.."}[2m]))
            /
            clamp_min(sum(rate(http_requests_total{service="{{args.service-name}}"}[2m])), 1)
    - name: p95-latency-seconds
      interval: 30s
      count: 4
      failureLimit: 2
      successCondition: result[0] < 0.4
      provider:
        prometheus:
          address: http://kube-prometheus-stack-prometheus.monitoring.svc.cluster.local:9090
          query: |
            histogram_quantile(0.95,
              sum(rate(http_request_duration_seconds_bucket{service="{{args.service-name}}"}[2m])) by (le)
            )
```

### 3. `booking-api` Canary Rollout (`k8s/rollouts/booking-api-rollout.yaml`)

The Rollout describes the pod template and staged weights. The canary and stable Services provide endpoints for the two revisions, and the ALB traffic-routing configuration connects the rollout to ingress traffic. The pod settings retain the non-root, restricted filesystem, resource, and health-probe choices used elsewhere in the playbook. The manifest also references `eventflow-config` and `eventflow-secrets`; those resources must exist in `eventflow-prod`.

```yaml
apiVersion: v1
kind: Service
metadata:
  name: booking-api-canary
  namespace: eventflow-prod
spec:
  type: ClusterIP
  selector:
    app.kubernetes.io/name: booking-api
  ports:
    - name: http
      port: 4000
      targetPort: http
---
apiVersion: argoproj.io/v1alpha1
kind: Rollout
metadata:
  name: booking-api
  namespace: eventflow-prod
  labels:
    app.kubernetes.io/name: booking-api
    app.kubernetes.io/part-of: eventflow
spec:
  replicas: 4
  revisionHistoryLimit: 5
  selector:
    matchLabels:
      app.kubernetes.io/name: booking-api
  strategy:
    canary:
      canaryService: booking-api-canary
      stableService: booking-api
      trafficRouting:
        alb:
          ingress: eventflow-prod
          servicePort: 4000
      analysis:
        templates:
          - templateName: booking-api-slo-gate
        startingStep: 1
        args:
          - name: service-name
            value: booking-api
      steps:
        - setWeight: 10
        - pause: { duration: 2m }
        - setWeight: 25
        - pause: { duration: 3m }
        - setWeight: 50
        - pause: { duration: 5m }
        - setWeight: 100
  template:
    metadata:
      labels:
        app.kubernetes.io/name: booking-api
        app.kubernetes.io/part-of: eventflow
    spec:
      automountServiceAccountToken: false
      terminationGracePeriodSeconds: 30
      securityContext:
        runAsNonRoot: true
        runAsUser: 1000
        runAsGroup: 1000
        fsGroup: 1000
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: booking-api
          image: 123456789012.dkr.ecr.us-east-1.amazonaws.com/eventflow/booking-api:sha-a1b2c3d
          ports:
            - name: http
              containerPort: 4000
              protocol: TCP
          envFrom:
            - configMapRef:
                name: eventflow-config
            - secretRef:
                name: eventflow-secrets
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities:
              drop: ["ALL"]
          resources:
            requests:
              cpu: 250m
              memory: 256Mi
            limits:
              cpu: 1000m
              memory: 512Mi
          readinessProbe:
            httpGet:
              path: /api/readyz
              port: http
            periodSeconds: 5
          livenessProbe:
            httpGet:
              path: /api/healthz
              port: http
            periodSeconds: 15
```

Apply the analysis definition before the Rollout so that the named analysis template is present when the rollout uses it:

```bash
kubectl apply -f k8s/rollouts/booking-api-analysis.yaml
kubectl apply -f k8s/rollouts/booking-api-rollout.yaml
```

### 4. Day-2 Rollout & Instant Rollback Commands

Use the watch command to observe each step and the analysis state before deciding whether to promote or abort. Manual promotion bypasses a pause; use it only when the rollout's evidence supports proceeding. An abort or undo changes live cluster state, not Git, so pair incident rollback with the Git revert below to keep ArgoCD from restoring the rejected image.

```bash
# Watch live canary progression
kubectl argo rollouts get rollout booking-api -n eventflow-prod --watch

# Manually promote past a pause step (if needed)
kubectl argo rollouts promote booking-api -n eventflow-prod

# EMERGENCY: Abort active canary immediately (returns 100% traffic to stable in < 30s)
kubectl argo rollouts abort booking-api -n eventflow-prod

# Instant rollback to previous healthy revision (Rollout or standard Deployment)
kubectl argo rollouts undo booking-api -n eventflow-prod
# (Or if using standard Deployment:)
# kubectl rollout undo deployment/booking-api -n eventflow-prod

# Mandatory GitOps follow-up so ArgoCD does NOT re-apply the broken SHA
git revert <bad-promotion-commit-sha>
git push origin main
```

## Verification Checklist

The first result reports the Rollout's health, completed step, effective traffic weight, image, and replica counts. `Healthy` at step `7/7` with weight `100` means the rollout reached its final configured step and all four desired replicas are ready; it does not, by itself, prove long-term SLO health. The AnalysisRun result shows whether the Prometheus checks completed successfully for that rollout.

```bash
kubectl argo rollouts get rollout booking-api -n eventflow-prod
```
Expected output:
```text
Name:            booking-api
Namespace:       eventflow-prod
Status:          ✔ Healthy
Strategy:        Canary
  Step:          7/7
  SetWeight:     100
  ActualWeight:  100
Images:          123456789012.dkr.ecr.us-east-1.amazonaws.com/eventflow/booking-api:sha-a1b2c3d (stable)
Replicas:
  Desired:       4
  Current:       4
  Updated:       4
  Ready:         4
  Available:     4
```

```bash
kubectl get analysisrun -n eventflow-prod
```
Expected output:
```text
NAME                                  STATUS       AGE
booking-api-7f8d9c6b5-1               Successful   10m
```

## Production Gotchas

Canary safety also depends on trustworthy metrics and backward-compatible changes: a metric query can be inconclusive at low traffic, and old and new application versions coexist during the rollout.

1. **Prometheus query returns `NaN` during low-traffic windows and aborts healthy canaries**
   - **Cause:** Division by zero (`0 / 0`) when zero requests arrive during a 2-minute window produces `NaN`, failing `result[0] < 0.01`.
   - **Fix/Debug:** Wrap the denominator in `clamp_min(..., 1)` (included above!) and run a synthetic smoke probe against `/api/readyz` during off-peak hours.
2. **ArgoCD re-deploys the broken image right after `kubectl argo rollouts undo`**
   - **Cause:** Git still declares the broken `sha-*` tag in `values-prod.yaml`, so ArgoCD self-heal overwrites your manual cluster undo.
   - **Fix/Debug:** Always pair emergency `abort`/`undo` with an immediate `git revert` on `values-prod.yaml`.
3. **Database schema migrations break stable vs. canary coexistence**
   - **Cause:** Dropping or renaming a Postgres column during a canary breaks the `90%` stable pods still running old code.
   - **Fix/Debug:** Follow the **expand-and-contract** pattern: (1) add new column nullable, (2) deploy code writing both, (3) backfill, (4) switch reads, (5) drop old column in a *later* release.

## Takeaways and unresolved configuration question

Progressive delivery limits exposure to an unproven revision, while analysis, stable capacity, and a Git revert provide distinct layers of rollback safety. Database changes must remain compatible with both revisions until the transition is complete.

**Technical question to resolve before applying these examples together:** Page 10.2's Helm deployment template renders a Kubernetes `Deployment` named `booking-api`, while this page defines an Argo Rollout also named `booking-api` with the same application selector. The goal says to replace the Deployment, but this page does not show how Helm stops managing that Deployment or how the stable Service is reconciled with the chart-generated Service. Confirm the intended resource ownership and migration before installing both configurations; neither manifest is changed here.

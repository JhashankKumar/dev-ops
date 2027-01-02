# Phase 11 • Page 11.1 — Prometheus Stack & ServiceMonitor Scraping

> **Goal:** Install `kube-prometheus-stack` in EKS (`us-east-1`) and configure `ServiceMonitor` CRDs to scrape custom application metrics from `booking-api:4000` and `ticket-worker:5000` every 15 seconds.

## At a Glance

Monitoring records known signals over time; observability uses metrics, logs, and
traces together to investigate behavior that was not anticipated in advance. This
page starts with metrics. Prometheus periodically requests a service's `/metrics`
endpoint and stores the returned measurements as time series.

An **exporter** exposes metrics about a system that does not provide Prometheus
metrics directly. A **CRD** (custom resource definition) extends Kubernetes with
an additional resource type; the Prometheus Operator watches the `ServiceMonitor`
resources below and turns their selections into scrape configuration. The
application metrics are useful only if the Kubernetes Service, its labels, and
its named port all let Prometheus reach the endpoint.

The stack uses persistent storage and retains Prometheus data for 15 days, so
check that the cluster has capacity for the configured `gp3` volumes. Grafana's
admin password is generated into a Kubernetes Secret rather than committed to
Git; use an account and cluster you control.

---

## Mental Model / Visual Diagram

```text
eventflow-prod pods                      monitoring namespace
────────────────────────────             ────────────────────────────────────
booking-api   (:4000/metrics) ◀──15s───  Prometheus Server (ServiceMonitor)
ticket-worker (:5000/metrics) ◀──15s───  Prometheus Operator (CRD watcher)
postgres      (:5432 via exp) ◀──30s───  postgres_exporter
redis         (:6379 via exp) ◀──15s───  redis_exporter
                                               │
                                               ▼
                                         Grafana + Alertmanager
```

![EventFlow Three Pillars of Observability](../../assets/diagrams/phase-11/observability-three-pillars.svg)

| Scrape Target | Namespace | Endpoint | Interval | Key Metrics |
| --- | --- | --- | --- | --- |
| `booking-api` | `eventflow-prod` | `:4000/metrics` | `15s` | `http_request_duration_seconds_bucket`, `eventflow_bookings_total` |
| `ticket-worker` | `eventflow-prod` | `:5000/metrics` | `15s` | `eventflow_qr_jobs_processed_total`, `eventflow_ticket_queue_depth` |
| `redis-exporter` | `eventflow-prod` | `:9121/metrics` | `15s` | `redis_list_length{key="ticket:jobs"}`, `redis_memory_used_bytes` |
| `kube-state-metrics` | `monitoring` | `:8080/metrics` | `30s` | `kube_pod_container_status_waiting_reason`, `kube_hpa_status_current_replicas` |

Read the arrows as a collection path: Prometheus asks the selected service
endpoints for measurements on each interval. The Operator watches Kubernetes
resources and configures those requests; exporters translate Redis and
PostgreSQL state into metrics. Grafana displays the stored measurements, while
Alertmanager handles alerts. A successful scrape means Prometheus reached and
parsed an endpoint, not that every metric is correct or that an alert is routed.

---

## Hands-On Implementation

### 1. Helm Values for `kube-prometheus-stack` (`k8s/observability/kube-prometheus-values.yaml`)

These values configure the stack installed in `monitoring`: Prometheus retention,
collection/evaluation cadence, resource requests and limits, and persistent
storage; Grafana and Alertmanager each have their own persistence and settings.
The `release` label selectors restrict which `ServiceMonitor`, `PodMonitor`, and
rule resources this release selects. The disabled control-plane rules avoid
checking EKS-managed components that are not exposed as ordinary in-cluster
targets.

```yaml
# k8s/observability/kube-prometheus-values.yaml
fullnameOverride: kube-prometheus

defaultRules:
  create: true
  rules:
    etcd: false
    kubeControllerManager: false
    kubeSchedulerAlerting: false

prometheus:
  prometheusSpec:
    retention: 15d
    retentionSize: 40GB
    scrapeInterval: 15s
    evaluationInterval: 15s
    enableFeatures:
      - exemplar-storage
    # Match ServiceMonitors across all namespaces carrying the release label
    serviceMonitorSelectorNilUsesHelmValues: false
    serviceMonitorSelector:
      matchLabels:
        release: kube-prometheus-stack
    podMonitorSelectorNilUsesHelmValues: false
    ruleSelector:
      matchLabels:
        release: kube-prometheus-stack
    resources:
      requests:
        cpu: 300m
        memory: 1Gi
      limits:
        cpu: "1"
        memory: 2Gi
    storageSpec:
      volumeClaimTemplate:
        spec:
          storageClassName: gp3
          accessModes: ["ReadWriteOnce"]
          resources:
            requests:
              storage: 50Gi

grafana:
  enabled: true
  defaultDashboardsTimezone: UTC
  admin:
    existingSecret: grafana-admin-credentials
    userKey: admin-user
    passwordKey: admin-password
  persistence:
    enabled: true
    storageClassName: gp3
    size: 10Gi
  sidecar:
    dashboards:
      enabled: true
      label: grafana_dashboard
      searchNamespace: ALL
    datasources:
      enabled: true
      label: grafana_datasource

alertmanager:
  enabled: true
  alertmanagerSpec:
    retention: 120h
    replicas: 2
    storage:
      volumeClaimTemplate:
        spec:
          storageClassName: gp3
          accessModes: ["ReadWriteOnce"]
          resources:
            requests:
              storage: 5Gi

kubeStateMetrics:
  enabled: true

nodeExporter:
  enabled: true
```

### 2. Install the Stack with Helm

The first commands add and refresh the chart repository. The namespace and
credential commands then prepare the installation. The password is generated
locally and stored in Kubernetes; keep it out of shell transcripts and shared
logs. Finally, Helm installs the pinned chart version and waits up to ten
minutes for its resources to become ready.

```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update

kubectl create namespace monitoring --dry-run=client -o yaml | kubectl apply -f -

# Create Grafana credentials outside Git
kubectl create secret generic grafana-admin-credentials \
  --namespace monitoring \
  --from-literal=admin-user=eventflow-admin \
  --from-literal=admin-password="$(openssl rand -base64 24)" \
  --dry-run=client -o yaml | kubectl apply -f -

helm upgrade --install kube-prometheus-stack prometheus-community/kube-prometheus-stack \
  --namespace monitoring \
  --version 65.1.1 \
  --values k8s/observability/kube-prometheus-values.yaml \
  --wait --timeout 10m
```

### 3. `ServiceMonitor` for `booking-api:4000` and `ticket-worker:5000` (`k8s/observability/servicemonitors.yaml`)

Each `ServiceMonitor` selects Services by label in the listed application
namespaces, then asks their named `http` port for `/metrics` every 15 seconds.
The `release` label is what makes these resources eligible for the Prometheus
selector configured above. The booking API rule drops two matching metric name
patterns to avoid collecting those series; the worker monitor has no such drop
rule.

```yaml
apiVersion: monitoring.coreos.com/v1
kind: ServiceMonitor
metadata:
  name: booking-api-monitor
  namespace: monitoring
  labels:
    app.kubernetes.io/part-of: eventflow
    release: kube-prometheus-stack
spec:
  namespaceSelector:
    matchNames:
      - eventflow-prod
      - eventflow-staging
  selector:
    matchLabels:
      app.kubernetes.io/name: booking-api
  endpoints:
    - port: http
      path: /metrics
      interval: 15s
      scrapeTimeout: 10s
      scheme: http
      metricRelabelings:
        - sourceLabels: [__name__]
          regex: "go_.*|nodejs_external_memory_bytes"
          action: drop
---
apiVersion: monitoring.coreos.com/v1
kind: ServiceMonitor
metadata:
  name: ticket-worker-monitor
  namespace: monitoring
  labels:
    app.kubernetes.io/part-of: eventflow
    release: kube-prometheus-stack
spec:
  namespaceSelector:
    matchNames:
      - eventflow-prod
      - eventflow-staging
  selector:
    matchLabels:
      app.kubernetes.io/name: ticket-worker
  endpoints:
    - port: http
      path: /metrics
      interval: 15s
      scrapeTimeout: 10s
      scheme: http
```

Apply and verify both services expose a named `http` port matching `:4000` and `:5000`:

The Service query checks the names and labels Prometheus uses for selection.
After applying, a target marked `up` means Prometheus can scrape that target;
missing targets usually point to a selector/namespace mismatch, while a target
that exists but is down calls for checking endpoint reachability and the
application's metrics handler.

```bash
kubectl apply -f k8s/observability/servicemonitors.yaml
kubectl get svc booking-api ticket-worker -n eventflow-prod \
  -o custom-columns='NAME:.metadata.name,PORT:.spec.ports[0].port,PORT_NAME:.spec.ports[0].name,LABELS:.metadata.labels'
```

### 4. Minimal Metrics Endpoint Check Inside `booking-api` (`prom-client`)

The example creates a private registry, registers default process/runtime
measurements with the `eventflow_` prefix, and defines two application series.
The histogram records request durations in seconds across the listed bucket
boundaries, split by method, route template, and status; the counter totals
bookings by outcome. The snippet exports the registry and metric objects for
application code to use. The HTTP route that serves this registry is not shown
here.

```javascript
// apps/booking-api/src/metrics.js
const client = require('prom-client');
const register = new client.Registry();

client.collectDefaultMetrics({ register, prefix: 'eventflow_' });

const httpDuration = new client.Histogram({
  name: 'http_request_duration_seconds',
  help: 'HTTP request latency for booking-api',
  labelNames: ['method', 'route', 'status'],
  buckets: [0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5],
  registers: [register],
});

const bookingsTotal = new client.Counter({
  name: 'eventflow_bookings_total',
  help: 'Total EventFlow bookings partitioned by outcome',
  labelNames: ['status'],
  registers: [register],
});

module.exports = { register, httpDuration, bookingsTotal };
```

---

## Verification Checklist

Use these checks in order: Kubernetes reports whether the stack pods and
monitors exist; the Prometheus API then shows whether production targets are
being scraped. The target output's final `up` value is the scrape health. If
either application is absent, check the Service labels, ServiceMonitor release
label, namespace selection, and named `http` port. If it is present but not
`up`, inspect its target error and confirm the service's `/metrics` endpoint is
reachable.

```bash
kubectl get pods -n monitoring
kubectl get servicemonitors -n monitoring
kubectl port-forward -n monitoring svc/kube-prometheus-prometheus 9090:9090 >/tmp/pf-prom.log 2>&1 &
sleep 3
curl -s http://127.0.0.1:9090/api/v1/targets | jq -r '.data.activeTargets[] | select(.labels.namespace=="eventflow-prod") | "\(.labels.service) \(.scrapeUrl) \(.health)"'
kill %1 2>/dev/null || true
```

**Expected output:**

```text
NAME                                                     READY   STATUS    RESTARTS   AGE
alertmanager-kube-prometheus-alertmanager-0              2/2     Running   0          4m
alertmanager-kube-prometheus-alertmanager-1              2/2     Running   0          4m
kube-prometheus-grafana-7d8f9c6b4-x9q2k                  3/3     Running   0          4m
kube-prometheus-kube-state-metrics-6f4b8b9d5-l2p9m       1/1     Running   0          4m
kube-prometheus-operator-5b7d9f6c8-m4n7p                 1/1     Running   0          4m
prometheus-kube-prometheus-prometheus-0                  2/2     Running   0          4m
NAME                    AGE
booking-api-monitor     45s
ticket-worker-monitor   45s
booking-api http://10.0.14.22:4000/metrics up
ticket-worker http://10.0.15.81:5000/metrics up
```

---

## Production Gotchas

When troubleshooting, distinguish discovery from collection: a monitor can
exist without matching a Service, and a discovered target can still fail to
scrape. Use the symptoms below to choose which layer to inspect.

1. **`ServiceMonitor` silently ignored by Prometheus Operator.**
   - *Symptom:* `kubectl get servicemonitors -n monitoring` shows `booking-api-monitor`, yet Prometheus Targets page shows zero `eventflow-prod` targets.
   - *Fix:* Verify the `ServiceMonitor` has `labels.release: kube-prometheus-stack` (matching `serviceMonitorSelector`) and the `Service` port `name` matches `endpoints[0].port: http` (not a numeric port). Debug with: `kubectl get prometheus -n monitoring -o yaml | grep -A4 serviceMonitorSelector`.
2. **EKS control-plane alerts firing false positives.**
   - *Symptom:* `KubeControllerManagerDown`, `KubeSchedulerDown`, and `etcdInsufficientMembers` fire permanently in Alertmanager.
   - *Fix:* EKS manages those components outside your cluster network; keep `defaultRules.rules.etcd: false`, `kubeControllerManager: false`, and `kubeSchedulerAlerting: false` in Helm values.
3. **High-cardinality labels blowing up Prometheus memory.**
   - *Symptom:* `booking-api` uses raw URL path `/api/bookings/bk_9f8a12` as the `route` label instead of `/api/bookings/:id`, causing OOMKilled restarts on Prometheus.
   - *Fix:* Always label by the **route template**, never raw IDs or `user_id`. Check top cardinality metrics with: `topk(10, count by (__name__)({__name__=~".+"}))`.

## Takeaways

- Prometheus discovers scrape targets through the Operator and matching
  `ServiceMonitor` resources.
- Service labels, namespaces, and named ports must agree with the monitor.
- Keep metric labels bounded; route templates avoid turning individual booking
  IDs into many distinct time series.

# Phase 11 • Page 11.2 — Grafana RED & USE Dashboards

> **Goal:** Provision version-controlled Grafana dashboards tracking RED golden signals for EventFlow user-facing requests and USE saturation metrics for EKS compute, PostgreSQL, and Redis `ticket:jobs`.

## At a Glance

Use these dashboards to answer two different operational questions: are users
getting a healthy service, and does the infrastructure have enough capacity?
RED means **Rate, Errors, Duration**: request throughput, the share that fail,
and how long requests take. USE means **Utilization, Saturation, Errors**:
resource use, queued work or contention, and infrastructure failures.

The PromQL examples query the time series collected by Prometheus in the
previous note. Dashboard JSON is stored in a ConfigMap so it can be reviewed
and deployed like other configuration. UI edits are not the source of truth
when the sidecar provisions this ConfigMap.

---

## Mental Model / Visual Diagram

```text
RED (Service Experience)                   USE (Infrastructure Capacity)
─────────────────────────                  ──────────────────────────────
Rate     : req/sec on booking-api    ◀──▶  Utilization : CPU / Mem % used
Errors   : HTTP 5xx ratio (%)        ◀──▶  Saturation  : Redis ticket:jobs depth
Duration : p50 / p95 / p99 latency   ◀──▶  Errors      : OOMKills / PG conn errors
           │                                             │
           └──────────────▶  Grafana ConfigMap  ◀────────┘
                             (label: grafana_dashboard="1")
```

| Signal Group | Target Service | Metric / PromQL Purpose | EventFlow Target |
| --- | --- | --- | --- |
| RED — Rate | `booking-api :4000` | Booking API RPS across routes | Baseline + spike detection |
| RED — Errors | `booking-api :4000` | 5xx percentage over 5m window | `< 0.5%` |
| RED — Duration | `booking-api :4000` | Checkout `p95` latency histogram | `< 500 ms` |
| USE — Utilization | EKS pods (`web`, `booking-api`, `ticket-worker`) | CPU vs. request & memory working set vs. limit | `< 75%` steady state |
| USE — Saturation | `redis :6379` (`ticket:jobs`) | Pending QR generation queue length | `< 100` jobs |
| USE — Errors | `ticket-worker :5000` | Container restarts & failed QR jobs | `0` restarts / hour |

The arrows in the diagram group complementary views; they do not imply that
each RED signal has a direct one-to-one equivalent in USE. Rate and error
panels describe service behavior, while CPU, memory, queue depth, and restarts
help locate capacity constraints or failures behind that behavior.

---

## Hands-On Implementation

### 1. Canonical EventFlow PromQL Query Library

PromQL is Prometheus's query language. `rate(...[5m])` estimates a per-second
change over five minutes, making counters such as request counts comparable
over time. The error query divides 5xx response rate by total request rate;
`clamp_min` keeps the denominator from becoming zero during quiet periods.
`histogram_quantile` estimates the p95 (95th percentile) request duration from
the histogram buckets. The CPU and memory expressions compare pod usage with
requests and limits respectively; queue depth and worker throughput expose
backlog and processing behavior.

The `#` lines identify the intent of each separate query; enter the PromQL
expressions in Grafana panels. Keep the namespace and metric labels aligned
with the actual scraped series when adapting the queries.

Save these queries in `k8s/observability/promql-queries.md` and embed them directly in your Grafana dashboard JSON.

```promql
# 1. Throughput (RED — Rate): total requests/sec on booking-api
sum by (route) (
  rate(http_request_duration_seconds_count{namespace="eventflow-prod", job="booking-api"}[5m])
)

# 2. Error Rate (RED — Errors): percentage of HTTP 5xx responses
100 * (
  sum(rate(http_request_duration_seconds_count{namespace="eventflow-prod", job="booking-api", status=~"5.."}[5m]))
  /
  clamp_min(sum(rate(http_request_duration_seconds_count{namespace="eventflow-prod", job="booking-api"}[5m])), 0.001)
)

# 3. Latency p95 (RED — Duration): checkout endpoint
histogram_quantile(
  0.95,
  sum by (le) (
    rate(http_request_duration_seconds_bucket{namespace="eventflow-prod", job="booking-api", route="/api/bookings"}[5m])
  )
)

# 4. CPU Utilization (USE): actual CPU / requested CPU per deployment pod
sum by (pod) (rate(container_cpu_usage_seconds_total{namespace="eventflow-prod", container!="POD", container!=""}[5m]))
/
sum by (pod) (kube_pod_container_resource_requests{namespace="eventflow-prod", resource="cpu"})

# 5. Memory Saturation (USE): working set bytes / memory limit
sum by (pod) (container_memory_working_set_bytes{namespace="eventflow-prod", container!="POD", container!=""})
/
sum by (pod) (kube_pod_container_resource_limits{namespace="eventflow-prod", resource="memory"})

# 6. Queue Depth (USE — Saturation): Redis ticket:jobs backlog
sum(eventflow_ticket_queue_depth{namespace="eventflow-prod"})
or
sum(redis_list_length{namespace="eventflow-prod", key="ticket:jobs"})

# 7. QR Worker Throughput: jobs processed/sec by outcome
sum by (outcome) (
  rate(eventflow_qr_jobs_processed_total{namespace="eventflow-prod"}[5m])
)
```

### 2. Provisioned Grafana Dashboard ConfigMap (`k8s/observability/dashboard-eventflow-red-use.yaml`)

Grafana's dashboard sidecar watches ConfigMaps labeled
`grafana_dashboard: "1"` across all namespaces. This makes the dashboard
available again after a Grafana pod restart and keeps its definition tracked
in source control. The JSON declares the dashboard identity, default time
window, refresh interval, namespace variable, panels, and panel-specific query
and display units. Each panel query repeats the relevant PromQL from the
library while using `$namespace`, so the selected namespace controls the
series shown.

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: eventflow-red-use-dashboard
  namespace: monitoring
  labels:
    grafana_dashboard: "1"
    app.kubernetes.io/part-of: eventflow
data:
  eventflow-red-use.json: |
    {
      "uid": "eventflow-red-use",
      "title": "EventFlow — RED & USE Golden Signals (Prod)",
      "timezone": "utc",
      "schemaVersion": 39,
      "refresh": "15s",
      "time": { "from": "now-1h", "to": "now" },
      "templating": {
        "list": [
          {
            "name": "namespace",
            "type": "custom",
            "query": "eventflow-prod,eventflow-staging,eventflow-dev",
            "current": { "text": "eventflow-prod", "value": "eventflow-prod" }
          }
        ]
      },
      "panels": [
        {
          "id": 1,
          "title": "booking-api Throughput (RPS by Route)",
          "type": "timeseries",
          "gridPos": { "h": 8, "w": 8, "x": 0, "y": 0 },
          "targets": [
            {
              "expr": "sum by (route) (rate(http_request_duration_seconds_count{namespace=\"$namespace\", job=\"booking-api\"}[5m]))",
              "legendFormat": "{{route}}"
            }
          ]
        },
        {
          "id": 2,
          "title": "booking-api HTTP 5xx Error Rate (%)",
          "type": "stat",
          "gridPos": { "h": 8, "w": 8, "x": 8, "y": 0 },
          "fieldConfig": {
            "defaults": {
              "unit": "percent",
              "thresholds": {
                "mode": "absolute",
                "steps": [
                  { "color": "green", "value": null },
                  { "color": "orange", "value": 0.5 },
                  { "color": "red", "value": 2 }
                ]
              }
            }
          },
          "targets": [
            {
              "expr": "100 * (sum(rate(http_request_duration_seconds_count{namespace=\"$namespace\", job=\"booking-api\", status=~\"5..\"}[5m])) / clamp_min(sum(rate(http_request_duration_seconds_count{namespace=\"$namespace\", job=\"booking-api\"}[5m])), 0.001))"
            }
          ]
        },
        {
          "id": 3,
          "title": "POST /api/bookings Latency p95 (s)",
          "type": "timeseries",
          "gridPos": { "h": 8, "w": 8, "x": 16, "y": 0 },
          "fieldConfig": { "defaults": { "unit": "s" } },
          "targets": [
            {
              "expr": "histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{namespace=\"$namespace\", job=\"booking-api\", route=\"/api/bookings\"}[5m])))",
              "legendFormat": "p95 checkout"
            }
          ]
        },
        {
          "id": 4,
          "title": "Pod CPU Utilization (vs Request)",
          "type": "timeseries",
          "gridPos": { "h": 8, "w": 8, "x": 0, "y": 8 },
          "fieldConfig": { "defaults": { "unit": "percentunit" } },
          "targets": [
            {
              "expr": "sum by (pod) (rate(container_cpu_usage_seconds_total{namespace=\"$namespace\", container!=\"POD\", container!=\"\"}[5m])) / sum by (pod) (kube_pod_container_resource_requests{namespace=\"$namespace\", resource=\"cpu\"})",
              "legendFormat": "{{pod}}"
            }
          ]
        },
        {
          "id": 5,
          "title": "Pod Memory Working Set (vs Limit)",
          "type": "timeseries",
          "gridPos": { "h": 8, "w": 8, "x": 8, "y": 8 },
          "fieldConfig": { "defaults": { "unit": "percentunit" } },
          "targets": [
            {
              "expr": "sum by (pod) (container_memory_working_set_bytes{namespace=\"$namespace\", container!=\"POD\", container!=\"\"}) / sum by (pod) (kube_pod_container_resource_limits{namespace=\"$namespace\", resource=\"memory\"})",
              "legendFormat": "{{pod}}"
            }
          ]
        },
        {
          "id": 6,
          "title": "Redis ticket:jobs Queue Depth",
          "type": "timeseries",
          "gridPos": { "h": 8, "w": 8, "x": 16, "y": 8 },
          "targets": [
            {
              "expr": "sum(eventflow_ticket_queue_depth{namespace=\"$namespace\"})",
              "legendFormat": "pending QR jobs"
            }
          ]
        }
      ]
    }
```

```bash
kubectl apply -f k8s/observability/dashboard-eventflow-red-use.yaml
```

The ConfigMap label is the discovery signal for the sidecar. Applying it
updates the Kubernetes object; the verification below checks that Grafana has
loaded the dashboard too.

---

## Verification Checklist

First confirm that Kubernetes stored the ConfigMap with the discovery label.
Then query Grafana's dashboard API: a matching UID and title, plus six panels,
shows that provisioning reached Grafana. If the object exists but the API
returns no dashboard, check the label and sidecar logs; if the dashboard loads
but a panel is empty, inspect the panel's query in Grafana Explore and confirm
that matching Prometheus series exist for the selected namespace.

```bash
kubectl get configmap eventflow-red-use-dashboard -n monitoring --show-labels
kubectl port-forward -n monitoring svc/kube-prometheus-grafana 3001:80 >/tmp/pf-graf.log 2>&1 &
sleep 3
GRAF_PW="$(kubectl get secret grafana-admin-credentials -n monitoring -o jsonpath='{.data.admin-password}' | base64 -d)"
curl -s -u "eventflow-admin:${GRAF_PW}" http://127.0.0.1:3001/api/dashboards/uid/eventflow-red-use | jq -r '.dashboard | "\(.uid) | \(.title) | panels=\(.panels | length)"'
kill %1 2>/dev/null || true
```

**Expected output:**

```text
NAME                          DATA   AGE   LABELS
eventflow-red-use-dashboard   1      25s   app.kubernetes.io/part-of=eventflow,grafana_dashboard=1
eventflow-red-use | EventFlow — RED & USE Golden Signals (Prod) | panels=6
```

---

## Production Gotchas

Use the symptom to separate query behavior from application behavior: an empty
panel can mean no matching series, while a numeric zero means a query returned
a value. Check the time range and selected namespace before changing a
dashboard query.

1. **`NaN` on Error Rate panel during low traffic.**
   - *Symptom:* During quiet hours in `eventflow-staging`, the 5xx percentage panel renders `NaN` or `No data` because denominator `rate(...[5m])` is `0`.
   - *Fix:* Wrap the denominator in `clamp_min(..., 0.001)` (already included above) or append `or vector(0)` so dashboards never hide healthy zero-error windows.
2. **Averages hiding tail latency during ticket drops.**
   - *Symptom:* Mean checkout latency looks like `110 ms`, yet 5% of buyers time out at `4.2 s` waiting for Postgres row locks.
   - *Fix:* Always graph `histogram_quantile(0.95, ...)` and `p99` from histogram buckets; never plot `sum / count` alone for latency SLIs.
3. **Grafana ConfigMap edits wiped by hand-clicks.**
   - *Symptom:* An engineer edits a panel in the Grafana UI; the next pod restart reverts it to the ConfigMap JSON.
   - *Fix:* Treat dashboards as code: export JSON from Grafana (`Share → Export → View JSON`), commit to `k8s/observability/`, and deploy via ArgoCD.

## Takeaways

- RED shows request experience; USE helps explain infrastructure limits.
- Percentiles reveal slow outliers that averages can conceal.
- Keep the ConfigMap JSON as the deployed source of truth and verify both its
  discovery label and the provisioned dashboard in Grafana.

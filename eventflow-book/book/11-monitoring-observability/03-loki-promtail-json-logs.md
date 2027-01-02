# Phase 11 • Page 11.3 — Loki, Promtail & Structured JSON Logs

> **Goal:** Standardize single-line JSON logging carrying `trace_id` and `booking_id` across EventFlow services, ship logs with Promtail to Loki, and query production failures in milliseconds with LogQL.

## At a Glance

Logs are timestamped records of individual events; structured JSON makes fields
such as severity, service, and booking available to queries without guessing
from free-form text. Loki stores log streams and indexes their labels, while
LogQL filters those streams and can parse JSON fields for more specific
searches.

A **label** identifies a stream, so use only values from small, bounded sets.
Values such as `trace_id` and `booking_id` vary per request; indexing them would
create excessive distinct streams (high cardinality). They stay in each log
entry and are parsed only when a query needs them.

The supplied Loki settings use a single replica, filesystem storage, and a
seven-day retention period. This is a constrained operational setup rather
than a highly available, object-storage-backed deployment; check its durability
and capacity against the environment before relying on it for production
incident history. Do not log credentials, authorization headers, or payment
card data.

---

## Mental Model / Visual Diagram

```text
web (:3000)           ──stdout JSON──┐
booking-api (:4000)   ──stdout JSON──┼──▶  Promtail DaemonSet  ──▶  Loki (BoltDB + S3)
ticket-worker (:5000) ──stdout JSON──┘     (adds k8s labels:         │
                                            namespace, app, pod)     ▼
                                                               Grafana Explore (LogQL)
                                                               trace_id link ──▶ Tempo
```

| Field | Type | Required | Indexed as Loki Label? | Purpose |
| --- | --- | --- | --- | --- |
| `ts` | ISO-8601 UTC | Yes | No | Exact event timestamp |
| `level` | `debug\|info\|warn\|error` | Yes | **Yes** (4 values) | Severity filtering |
| `service` | `web\|booking-api\|ticket-worker` | Yes | **Yes** (3 values) | Service filter |
| `env` | `dev\|staging\|prod` | Yes | **Yes** (3 values) | Environment isolation |
| `trace_id` | 32-hex string | Yes | **No** (high cardinality!) | Correlate logs with Tempo |
| `booking_id` | string (`bk_...`) | When applicable | **No** (high cardinality!) | Debug single checkout |
| `event` | string (`booking.created`) | Yes | No | Structured action name |
| `latency_ms` | number | On requests/jobs | No | Slow-request LogQL filters |

The flow starts with each service writing JSON to standard output. Promtail
runs as a DaemonSet to read container logs and attach Kubernetes context such
as namespace and pod. Loki receives those records; Grafana Explore queries
them with LogQL. The `trace_id` link points from a matching log record toward
the trace in Tempo, without making trace IDs Loki labels.

---

## Hands-On Implementation

### 1. EventFlow Shared JSON Logger (`booking-api` Node.js 20 & `ticket-worker` Python 3.12)

The loggers use the same core field names so a query can span both services.
The Node.js logger sets its level and common service/environment fields, emits
an ISO timestamp, and redacts sensitive values. The Python formatter builds a
JSON object for each record and includes exception details inside that one
record. Add request-specific context such as `trace_id` and `booking_id` when
the application has it; the sample log shows the intended shape.

```javascript
// apps/booking-api/src/logger.js
const pino = require('pino');

const logger = pino({
  level: process.env.LOG_LEVEL || 'info',
  base: {
    service: 'booking-api',
    env: process.env.NODE_ENV || 'production',
  },
  timestamp: () => `,"ts":"${new Date().toISOString()}"`,
  formatters: {
    level: (label) => ({ level: label }),
  },
  // Never log secrets, auth headers, or payment card fields
  redact: ['req.headers.authorization', 'password', 'card_number', '*.token'],
});

module.exports = logger;
```

```python
# apps/ticket-worker/src/logger.py
import json
import logging
import os
from datetime import datetime, timezone

class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname.lower(),
            "service": "ticket-worker",
            "env": os.getenv("ENVIRONMENT", "prod"),
            "event": getattr(record, "event", record.getMessage()),
            "trace_id": getattr(record, "trace_id", ""),
            "booking_id": getattr(record, "booking_id", ""),
            "latency_ms": getattr(record, "latency_ms", None),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps({k: v for k, v in payload.items() if v is not None})

def get_logger() -> logging.Logger:
    log = logging.getLogger("ticket-worker")
    log.setLevel(os.getenv("LOG_LEVEL", "INFO"))
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    log.handlers = [handler]
    return log
```

Sample single-line log emitted on checkout:

```json
{"ts":"2026-12-29T10:15:22.418Z","level":"info","service":"booking-api","env":"prod","trace_id":"4bf92f3577b34da6a3ce929d0e0e4736","booking_id":"bk_01J9XYZ8","event":"booking.created","seat_id":"A-14","latency_ms":138}
```

### 2. Loki & Promtail Helm Configuration (`k8s/observability/loki-values.yaml` & `promtail-values.yaml`)

The Loki values select the single-binary deployment, TSDB schema, filesystem
object store, seven-day retention, ingestion limits, and a persistent `gp3`
volume. Promtail sends to Loki's in-cluster push endpoint. Its `cri` stage
unwraps the container runtime's log envelope, then the `json` stage extracts
the fields needed downstream. Only `level` and `service` are promoted to
stream labels here; other fields remain queryable in the JSON body.

```yaml
# k8s/observability/loki-values.yaml
deploymentMode: SingleBinary
loki:
  auth_enabled: false
  commonConfig:
    replication_factor: 1
  storage:
    type: filesystem
  schemaConfig:
    configs:
      - from: 2024-04-01
        store: tsdb
        object_store: filesystem
        schema: v13
        index:
          prefix: index_
          period: 24h
  limits_config:
    retention_period: 168h
    ingestion_rate_mb: 16
    ingestion_burst_size_mb: 32
    max_label_names_per_series: 15
singleBinary:
  replicas: 1
  persistence:
    enabled: true
    storageClass: gp3
    size: 30Gi
gateway:
  enabled: false
backend:
  replicas: 0
read:
  replicas: 0
write:
  replicas: 0
```

```yaml
# k8s/observability/promtail-values.yaml
config:
  clients:
    - url: http://loki.monitoring.svc.cluster.local:3100/loki/api/v1/push
  snippets:
    pipelineStages:
      - cri: {}
      - json:
          expressions:
            level: level
            service: service
            event: event
      # Promote ONLY low-cardinality fields to Loki stream labels
      - labels:
          level:
          service:
```

Install both charts and register Loki as a provisioned Grafana datasource with a `trace_id` derived field pointing to Tempo:

The pinned chart versions make the Helm installation repeatable. The datasource
ConfigMap label lets Grafana's datasource sidecar provision Loki. The derived
field recognizes the `trace_id` text in a log line and uses the Tempo datasource
UID as the trace destination.

```bash
helm repo add grafana https://grafana.github.io/helm-charts
helm repo update

helm upgrade --install loki grafana/loki \
  --namespace monitoring \
  --version 6.16.0 \
  --values k8s/observability/loki-values.yaml --wait

helm upgrade --install promtail grafana/promtail \
  --namespace monitoring \
  --version 6.16.6 \
  --values k8s/observability/promtail-values.yaml --wait
```

```yaml
# k8s/observability/datasource-loki.yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: grafana-datasource-loki
  namespace: monitoring
  labels:
    grafana_datasource: "1"
data:
  loki.yaml: |
    apiVersion: 1
    datasources:
      - name: Loki
        type: loki
        uid: loki
        access: proxy
        url: http://loki.monitoring.svc.cluster.local:3100
        jsonData:
          maxLines: 1000
          derivedFields:
            - name: TraceID
              matcherRegex: '"trace_id":"([a-f0-9]+)"'
              url: '$${__value.raw}'
              datasourceUid: tempo
```

### 3. Production LogQL Queries Cheat Sheet

Each query begins with a stream selector in braces. `| json` parses the
structured body into fields, after which the query can filter by booking,
trace, event, or latency. The last example is a metric query: it counts
matching error records over one-minute windows and groups the result by
service. Start with a narrow namespace/service selector, then add field filters
to reduce noise and make an incident search actionable.

```logql
# 1. All errors in booking-api over the last 15 minutes
{namespace="eventflow-prod", service="booking-api", level="error"} | json

# 2. Trace one exact customer booking across API and ticket-worker
{namespace="eventflow-prod"} | json | booking_id="bk_01J9XYZ8"

# 3. Follow a full distributed trace_id across services
{namespace="eventflow-prod"} | json | trace_id="4bf92f3577b34da6a3ce929d0e0e4736"

# 4. Find slow checkout requests > 500 ms
{namespace="eventflow-prod", service="booking-api"} | json | event="booking.created" | latency_ms > 500

# 5. Count errors per minute grouped by service (metric query inside Loki)
sum by (service) (
  count_over_time({namespace="eventflow-prod", level="error"}[1m])
)
```

---

## Verification Checklist

Apply the datasource, check that Loki and Promtail pods are running, and query
Loki's readiness endpoint. The labels API shows which stream labels Loki has
seen; it does not prove that a particular application's logs are arriving.
If the expected labels or records are absent, check the Promtail pods and
targets, confirm the `cri` and JSON stages, and compare the configured push
URL with Loki's service.

```bash
kubectl apply -f k8s/observability/datasource-loki.yaml
kubectl get pods -n monitoring -l 'app.kubernetes.io/name in (loki,promtail)'
kubectl port-forward -n monitoring svc/loki 3100:3100 >/tmp/pf-loki.log 2>&1 &
sleep 3
curl -s http://127.0.0.1:3100/ready
curl -sG http://127.0.0.1:3100/loki/api/v1/labels | jq -r '.data | join(", ")'
kill %1 2>/dev/null || true
```

**Expected output:**

```text
NAME                                READY   STATUS    RESTARTS   AGE
loki-0                              2/2     Running   0          2m
promtail-4kx9n                      1/1     Running   0          2m
promtail-7tq2m                      1/1     Running   0          2m
ready
app, container, filename, level, namespace, node_name, pod, service, stream
```

---

## Production Gotchas

For missing data, follow the pipeline in order: service output, node-level
Promtail collection, Loki ingestion, then LogQL filtering. This prevents
changing a query when the records were never shipped.

1. **Label cardinality explosion crashing Loki.**
   - *Symptom:* Adding `trace_id`, `booking_id`, or `pod_ip` to `labels:` in Promtail causes `maximum active stream limit exceeded` and drops production logs.
   - *Fix:* Only index bounded labels (`namespace`, `service`, `level`, `env`). Filter `trace_id` and `booking_id` dynamically at query time with `| json | booking_id="..."`.
2. **Multi-line Python tracebacks split into separate log entries.**
   - *Symptom:* `ticket-worker` crashes and a stack trace becomes 18 disconnected Loki lines lacking `trace_id`.
   - *Fix:* Always serialize exceptions inside `JsonFormatter` (`payload["exception"] = self.formatException(...)`) so every log event stays a single JSON line.
3. **Promtail missing logs from newly added namespaces or symlinked paths.**
   - *Symptom:* Containers run normally, yet Loki returns empty results for `eventflow-prod`.
   - *Fix:* Verify the `- cri: {}` stage is present for EKS containerd logs and inspect targets: `kubectl port-forward -n monitoring ds/promtail 3101:3101` then query `http://127.0.0.1:3101/targets`.

## Takeaways

- Emit one structured JSON record per event and retain trace/booking IDs as
  fields, not Loki labels.
- Promtail collects and labels; Loki stores; LogQL filters and aggregates.
- Treat the configured single-replica filesystem deployment and retention
  window as operational limits, not implicit high availability.

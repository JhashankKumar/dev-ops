# Phase 11 • Page 11.4 — OpenTelemetry Distributed Tracing

> **Goal:** Deploy an OpenTelemetry Collector exporting to Grafana Tempo and propagate W3C `traceparent` context from `booking-api` (Node.js 20) through Redis `ticket:jobs` into `ticket-worker` (Python 3.12).

## At a Glance

A distributed trace connects timed operations across services into one request
story. Each operation is a **span**; parent context links spans so a trace
waterfall can show where time was spent. **OpenTelemetry (OTel)** provides
libraries and a Collector for generating and moving telemetry. **OTLP** is the
OpenTelemetry Protocol used here to send spans to the Collector and onward to
Tempo.

The W3C `traceparent` value carries trace and parent identifiers between
processes. HTTP instrumentation can propagate it automatically across HTTP
requests, but Redis queue messages are application data: the producer must
inject the context into the job and the worker must extract it. Tempo retains
traces for the configured seven days; verify storage capacity and access
controls before relying on traces for production diagnosis.

---

## Mental Model / Visual Diagram

```text
Browser ──POST /api/bookings──▶ booking-api (:4000) ──LPUSH ticket:jobs (traceparent)──▶ Redis (:6379)
                                        │                                                     │
                                   OTLP :4317                                            BRPOP + extract
                                        │                                                     ▼
                                        ▼                                            ticket-worker (:5000)
                                 otel-collector ◀─────────────────OTLP :4317──────────────────┘
                                        │
                                  batch + filter
                                        ▼
                                 Grafana Tempo (:3200) ──▶ Grafana Trace Waterfall
```

![OpenTelemetry Distributed Trace Waterfall for EventFlow Booking Path](../../assets/diagrams/phase-11/otel-trace-booking-path.svg)

| Component | Port / Protocol | Role |
| --- | --- | --- |
| `otel-collector` | `:4317` (gRPC), `:4318` (HTTP) | Receives OTLP spans, batches, drops `/healthz`, exports to Tempo |
| `booking-api` SDK | `@opentelemetry/sdk-node` | Auto-instruments Express, `pg`, and `ioredis`; injects `traceparent` |
| `ticket-worker` SDK | `opentelemetry-sdk` | Extracts `traceparent` from job JSON; links async QR span |
| `tempo` | `:3200` (HTTP query), `:4317` (ingest) | Stores compressed trace blocks and feeds Grafana TraceView |

The end-to-end path is: the API creates spans, inserts trace context into the
Redis job, and exports spans to the Collector; the worker extracts that context
and creates its child span. The Collector limits memory, filters health-check
spans, batches the remaining data, then exports it to Tempo. Grafana queries
Tempo to display the linked spans.

---

## Hands-On Implementation

### 1. Deploy Grafana Tempo & OpenTelemetry Collector

Tempo's values configure retention, OTLP receivers, and a persistent volume.
The Collector receives both gRPC and HTTP OTLP traffic. Its memory limiter
caps the processor's memory use, `batch` groups spans before export, and the
health filter removes the listed routine endpoints before batching. Its
Deployment runs two Collector replicas and its Service gives applications a
stable in-cluster destination.

```yaml
# k8s/observability/tempo-values.yaml
tempo:
  retention: 168h
  receivers:
    otlp:
      protocols:
        grpc:
          endpoint: "0.0.0.0:4317"
        http:
          endpoint: "0.0.0.0:4318"
persistence:
  enabled: true
  storageClassName: gp3
  size: 20Gi
```

```yaml
# k8s/observability/otel-collector.yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: otel-collector-config
  namespace: monitoring
data:
  config.yaml: |
    receivers:
      otlp:
        protocols:
          grpc:
            endpoint: 0.0.0.0:4317
          http:
            endpoint: 0.0.0.0:4318

    processors:
      memory_limiter:
        check_interval: 1s
        limit_mib: 512
        spike_limit_mib: 128
      batch:
        timeout: 2s
        send_batch_size: 512
      filter/health:
        traces:
          span:
            - 'attributes["http.target"] == "/healthz"'
            - 'attributes["http.target"] == "/api/healthz"'
            - 'attributes["http.target"] == "/api/readyz"'
            - 'attributes["http.target"] == "/metrics"'

    exporters:
      otlp/tempo:
        endpoint: tempo.monitoring.svc.cluster.local:4317
        tls:
          insecure: true

    service:
      pipelines:
        traces:
          receivers: [otlp]
          processors: [memory_limiter, filter/health, batch]
          exporters: [otlp/tempo]
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: otel-collector
  namespace: monitoring
spec:
  replicas: 2
  selector:
    matchLabels:
      app: otel-collector
  template:
    metadata:
      labels:
        app: otel-collector
    spec:
      containers:
        - name: otel-collector
          image: otel/opentelemetry-collector-contrib:0.111.0
          args: ["--config=/etc/otel/config.yaml"]
          ports:
            - name: otlp-grpc
              containerPort: 4317
            - name: otlp-http
              containerPort: 4318
          resources:
            requests:
              cpu: 100m
              memory: 256Mi
            limits:
              cpu: 500m
              memory: 640Mi
          volumeMounts:
            - name: config
              mountPath: /etc/otel
      volumes:
        - name: config
          configMap:
            name: otel-collector-config
---
apiVersion: v1
kind: Service
metadata:
  name: otel-collector
  namespace: monitoring
spec:
  selector:
    app: otel-collector
  ports:
    - name: otlp-grpc
      port: 4317
      targetPort: 4317
    - name: otlp-http
      port: 4318
      targetPort: 4318
```

```bash
helm upgrade --install tempo grafana/tempo \
  --namespace monitoring \
  --version 1.10.3 \
  --values k8s/observability/tempo-values.yaml --wait
kubectl apply -f k8s/observability/otel-collector.yaml
```

### 2. Instrument `booking-api` (Node.js 20) & Inject Context into `ticket:jobs`

Load this SDK before importing instrumented libraries so their operations can
be observed. The resource identifies the service and environment; the OTLP
exporter sends its spans to the Collector; auto-instrumentation covers Express,
PostgreSQL (`pg`), and Redis (`ioredis`). Disabling filesystem instrumentation
avoids spans for those operations. The shutdown handler flushes the SDK when
the process receives `SIGTERM`.

```javascript
// apps/booking-api/src/tracing.js (loaded via: node -r ./src/tracing.js src/server.js)
const { NodeSDK } = require('@opentelemetry/sdk-node');
const { getNodeAutoInstrumentations } = require('@opentelemetry/auto-instrumentations-node');
const { OTLPTraceExporter } = require('@opentelemetry/exporter-trace-otlp-grpc');
const { Resource } = require('@opentelemetry/resources');

const sdk = new NodeSDK({
  resource: new Resource({
    'service.name': 'booking-api',
    'deployment.environment': process.env.NODE_ENV || 'production',
  }),
  traceExporter: new OTLPTraceExporter({
    url: process.env.OTEL_EXPORTER_OTLP_ENDPOINT || 'http://otel-collector.monitoring.svc.cluster.local:4317',
  }),
  instrumentations: [
    getNodeAutoInstrumentations({
      '@opentelemetry/instrumentation-fs': { enabled: false },
    }),
  ],
});

sdk.start();
process.on('SIGTERM', () => sdk.shutdown().finally(() => process.exit(0)));
```

Inject the active W3C `traceparent` header when pushing jobs to Redis:

The producer injects the active trace context into a carrier, then serializes
that carrier into the queue payload alongside booking data. This explicit
step is what allows a later worker process to continue the trace.

```javascript
const { propagation, context } = require('@opentelemetry/api');

async function enqueueTicketJob(redis, booking) {
  const carrier = {};
  propagation.inject(context.active(), carrier); // populates carrier.traceparent
  const payload = JSON.stringify({
    booking_id: booking.id,
    seat_id: booking.seat_id,
    trace_headers: carrier,
  });
  await redis.lpush('ticket:jobs', payload);
}
```

### 3. Extract Context in `ticket-worker` (Python 3.12)

The worker installs a tracer provider with service/environment identity and a
batch span processor that exports to the Collector. For each decoded message,
it extracts the carrier before starting the QR-generation span. The attributes
make the booking and queue destination searchable in Tempo. The `BRPOP` side
of the queue flow must pass the original serialized job to this function.

```python
# apps/ticket-worker/src/tracing.py
import json
import os
from opentelemetry import trace, propagate
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

resource = Resource.create({
    "service.name": "ticket-worker",
    "deployment.environment": os.getenv("ENVIRONMENT", "prod"),
})
provider = TracerProvider(resource=resource)
endpoint = os.getenv(
    "OTEL_EXPORTER_OTLP_ENDPOINT",
    "http://otel-collector.monitoring.svc.cluster.local:4317",
)
provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, insecure=True)))
trace.set_tracer_provider(provider)
tracer = trace.get_tracer("eventflow.ticket_worker")

def process_ticket_message(raw_json: str) -> None:
    msg = json.loads(raw_json)
    parent_ctx = propagate.extract(msg.get("trace_headers", {}))
    with tracer.start_as_current_span("ticket.generate_qr", context=parent_ctx) as span:
        span.set_attribute("eventflow.booking_id", msg["booking_id"])
        span.set_attribute("messaging.destination.name", "ticket:jobs")
        # generate QR code and update booking row status = 'ready'
```

### 4. Provision Tempo Datasource in Grafana (`k8s/observability/datasource-tempo.yaml`)

The datasource ConfigMap registers Tempo under UID `tempo`, which is the UID
referenced by the log-to-trace link on the previous page. Its traces-to-logs
settings allow Grafana to look up Loki records associated with the
`service.name` tag.

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: grafana-datasource-tempo
  namespace: monitoring
  labels:
    grafana_datasource: "1"
data:
  tempo.yaml: |
    apiVersion: 1
    datasources:
      - name: Tempo
        type: tempo
        uid: tempo
        access: proxy
        url: http://tempo.monitoring.svc.cluster.local:3200
        jsonData:
          tracesToLogsV2:
            datasourceUid: loki
            filterByTraceID: true
            tags:
              - key: service.name
                value: service
```

---

## Verification Checklist

Apply the datasource, confirm the Collector Deployment and Tempo StatefulSet
are ready, then check Tempo readiness and search for recent traces. The sample
trace row proves that Tempo can return an ingested trace; it does not by itself
prove that every queued job is linked to the API span. If readiness fails,
inspect the pods and service endpoints. If search is empty, verify the
application exporter endpoint, Collector receiver/exporter health, and that
the job payload carries `trace_headers`.

```bash
kubectl apply -f k8s/observability/datasource-tempo.yaml
kubectl get deploy otel-collector -n monitoring
kubectl get statefulset tempo -n monitoring
kubectl port-forward -n monitoring svc/tempo 3200:3200 >/tmp/pf-tempo.log 2>&1 &
sleep 3
curl -s http://127.0.0.1:3200/ready
curl -s "http://127.0.0.1:3200/api/search?limit=3" | jq -r '.traces[] | "\(.traceID) \(.rootServiceName) \(.durationMs)ms"'
kill %1 2>/dev/null || true
```

**Expected output:**

```text
NAME             READY   UP-TO-DATE   AVAILABLE   AGE
otel-collector   2/2     2            2           3m
NAME    READY   AGE
tempo   1/1     3m
ready
4bf92f3577b34da6a3ce929d0e0e4736 booking-api 330ms
```

---

## Production Gotchas

When a trace is incomplete, check context propagation separately from span
export: spans may reach Tempo but still appear as separate traces if the queue
context was not copied. A missing service-specific span can also point to SDK
initialization order or an unreachable Collector.

1. **Orphaned async spans in `ticket-worker`.**
   - *Symptom:* `booking-api` and `ticket-worker` each appear as unrelated root traces instead of one end-to-end checkout waterfall.
   - *Fix:* Auto-instrumentation handles HTTP headers automatically, **not** custom Redis JSON payloads. Always call `propagation.inject()` before `LPUSH ticket:jobs` and `propagate.extract()` after `BRPOP`.
2. **Health checks flooding Tempo storage.**
   - *Symptom:* 90% of stored traces are Kubernetes liveness probes to `/api/healthz` and `/healthz`.
   - *Fix:* Keep the `filter/health` processor enabled in `otel-collector` before the `batch` processor.
3. **Node.js `require('./tracing.js')` loaded too late.**
   - *Symptom:* Express routes appear as spans, but PostgreSQL and Redis child spans are missing.
   - *Fix:* Load OpenTelemetry *before* importing `express`, `pg`, or `ioredis` via `node -r ./src/tracing.js src/server.js`.

## Takeaways

- A trace is a set of related spans; propagated context ties work across
  services and asynchronous queues.
- Instrumentation, context injection/extraction, Collector processing, and
  Tempo ingestion are distinct steps to verify.
- Load instrumentation before the libraries it instruments and keep health
  checks out of stored traces when configured to do so.

# Phase 11 — Ruled-Notebook Visual Card Prompts

Ready-to-paste prompts for generating optional hand-drawn, top-down ruled-notebook study cards matching the EventFlow Visual Playbook style.

**Shared Style Suffix (append to any prompt below):**
> Top-down flat-lay photo of a clean ruled notebook page on warm cream paper (`#fffdf7`), subtle pale-blue horizontal lines and thin pink left margin line, neat dark-navy (`#1e3a8a`) technical pen handwriting and crisp rounded boxes, minimal pastel highlight accents (sky blue, mint green, soft amber), small pill badge in the top-left reading `PHASE 11 • OBSERVABILITY`, zero clutter, crisp legibility, A4 vertical composition.

---

## Card 11.1 — Prometheus Stack & ServiceMonitor Scraping
Draw a clean notebook architecture diagram showing `booking-api (:4000/metrics)` and `ticket-worker (:5000/metrics)` inside `eventflow-prod`, scraped every `15s` by `Prometheus` via two `ServiceMonitor` cards labeled `release: kube-prometheus-stack`. Show `postgres_exporter` and `redis_exporter` feeding side metrics into the same Prometheus box. Bottom amber banner: `Key Takeaway: Without the matching Helm release label, ServiceMonitors are silently ignored.`

## Card 11.2 — Grafana RED & USE Golden Signals
Split the notebook sheet into two neat columns: left **RED (Service UX)** with Rate, Errors, and Duration (`p95`) mini-sparkline sketches for `booking-api`; right **USE (Resources)** with Utilization, Saturation, and Errors for EKS nodes, Redis queue depth (`ticket:jobs`), and Postgres connections. Include a callout showing PromQL `histogram_quantile(0.95, ...)`. Bottom amber banner: `Key Takeaway: Alert on RED symptoms; diagnose root cause with USE saturation.`

## Card 11.3 — Loki, Promtail & Structured JSON Logs
Draw a pipeline from left to right: `booking-api / ticket-worker` writing single-line JSON (`ts`, `level`, `service`, `trace_id`, `booking_id`, `latency_ms`) to `stdout` → `Promtail DaemonSet` reading container logs → `Loki` indexing low-cardinality labels only (`namespace`, `app`, `level`) → `Grafana LogQL`. Show a crossed-out sticky note warning: `Never label trace_id or user_id`. Bottom amber banner: `Key Takeaway: Keep Loki labels low-cardinality; filter high-cardinality IDs in LogQL.`

## Card 11.4 — OpenTelemetry Distributed Tracing Waterfall
Sketch a crisp horizontal span waterfall for `POST /api/bookings` (`400 ms` scale): `booking-api` parent bar containing `redis SET seat_lock:*`, `postgres INSERT bookings`, and `redis LPUSH ticket:jobs`, followed by a dashed purple arrow labeled `traceparent` into an async `ticket-worker` span (`generate_qr_png`). Bottom amber banner: `Key Takeaway: Propagate traceparent inside queue messages to stitch sync and async spans.`

## Card 11.5 — Alertmanager Routing & Inhibition Rules
Draw a decision-tree diagram starting at `PrometheusRule` alerts (`EventFlowHigh5xxRate`, `EventFlowCheckoutLatencyP95`, `EventFlowQueueBacklog`, `EventFlowPodCrashLoop`) flowing into `Alertmanager`. Split into two colored lanes: `severity: critical` → PagerDuty (5m repeat) and `severity: warning` → Slack `#eventflow-alerts` (4h repeat). Add a dashed inhibition gate: `NodeDown suppresses PodCrashLoop`. Bottom amber banner: `Key Takeaway: Alert on actionable symptoms with inhibition rules to prevent alert storms.`

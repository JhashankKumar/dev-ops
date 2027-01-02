# Phase 11 • Page 11.5 — Alertmanager Routing & Alert Rules

> **Goal:** Define actionable `PrometheusRule` alerts for high 5xx rates, p95 latency, `ticket:jobs` queue backlog, and `CrashLoopBackOff`, routed by severity with inhibition rules inside Alertmanager.

## At a Glance

An alert rule evaluates a PromQL expression on a schedule. When its condition
stays true for the configured `for` duration, Prometheus marks the alert as
firing and sends it to Alertmanager. Alertmanager groups related alerts,
deduplicates repeats, routes them to receivers, and can inhibit lower-priority
alerts when a more important cause is already known.

`PrometheusRule` is the Kubernetes resource type used by the Prometheus
Operator to load these rules. The severity labels determine routing, and the
annotations carry the summary, detail, and runbook URL responders need. Treat
webhook and paging credentials as secrets: do not commit real values, and
verify that the mounted files are readable by Alertmanager. Alert routing and
receiver delivery should be tested before relying on paging in production.

---

## Mental Model / Visual Diagram

```text
PrometheusRule (15s eval)          Alertmanager (HA x2)                 Receivers
─────────────────────────          ────────────────────────             ────────────────────────────
EventFlowHigh5xxRate      ──┐
EventFlowCheckoutLatP95   ──┼──▶   Group + Deduplicate     ──critical─▶ PagerDuty (repeat: 15m)
EventFlowQueueBacklog     ──┤      (wait: 30s)             ──warning──▶ Slack #eventflow-alerts (4h)
EventFlowPodCrashLoop     ──┘      Inhibit: NodeNotReady   ──info─────▶ Null / digest
                                   suppresses pod noise
```

| Alert Name | Severity | Condition | For | First Action |
| --- | --- | --- | --- | --- |
| `EventFlowHigh5xxRate` | `critical` | 5xx ratio `> 2%` on `booking-api` | `5m` | Check rollout & logs |
| `EventFlowCheckoutLatencyP95` | `warning` | `POST /api/bookings` p95 `> 0.5s` | `10m` | Inspect Tempo waterfall |
| `EventFlowQueueBacklog` | `warning` | `ticket:jobs` depth `> 500` | `10m` | Scale `ticket-worker` |
| `EventFlowPodCrashLoop` | `critical` | Container waiting `CrashLoopBackOff` | `5m` | Run `kubectl describe pod` |

The arrows show two stages. Prometheus evaluates the rules and emits alert
labels/annotations; Alertmanager then groups alerts and applies routes and
inhibition before notifying a receiver. The `for` duration prevents a brief
condition from immediately firing. A warning is not the same as a healthy
system—it is a signal to investigate before it becomes an outage.

---

## Hands-On Implementation

### 1. EventFlow `PrometheusRule` (`k8s/observability/eventflow-alert-rules.yaml`)

The `release` label lets the configured rule selector discover this resource.
Within it, `groups` organize related rules and `interval` sets the evaluation
cadence for that group. Each expression defines the threshold; `for` requires
the condition to persist; labels supply routing dimensions; and annotations
provide responder context. The expressions use the metrics introduced in the
Prometheus and Grafana notes.

```yaml
apiVersion: monitoring.coreos.com/v1
kind: PrometheusRule
metadata:
  name: eventflow-prod-alerts
  namespace: monitoring
  labels:
    release: kube-prometheus-stack
    app.kubernetes.io/part-of: eventflow
spec:
  groups:
    - name: eventflow.availability
      interval: 30s
      rules:
        - alert: EventFlowHigh5xxRate
          expr: |
            (
              sum(rate(http_request_duration_seconds_count{namespace="eventflow-prod", job="booking-api", status=~"5.."}[5m]))
              /
              clamp_min(sum(rate(http_request_duration_seconds_count{namespace="eventflow-prod", job="booking-api"}[5m])), 0.001)
            ) > 0.02
          for: 5m
          labels:
            severity: critical
            service: booking-api
            team: platform
          annotations:
            summary: "EventFlow booking-api 5xx rate above 2% ({{ $value | humanizePercentage }})"
            description: "Production booking-api in eventflow-prod returned >2% HTTP 5xx for 5 minutes."
            runbook_url: "https://github.com/your-org/eventflow/blob/main/docs/runbooks/bad-deploy-rollback.md"

        - alert: EventFlowCheckoutLatencyP95
          expr: |
            histogram_quantile(
              0.95,
              sum by (le) (
                rate(http_request_duration_seconds_bucket{namespace="eventflow-prod", job="booking-api", route="/api/bookings"}[5m])
              )
            ) > 0.5
          for: 10m
          labels:
            severity: warning
            service: booking-api
            team: platform
          annotations:
            summary: "Checkout p95 latency above 500ms ({{ $value | humanizeDuration }})"
            description: "POST /api/bookings p95 latency breached 500ms for 10 consecutive minutes."
            runbook_url: "https://github.com/your-org/eventflow/blob/main/docs/runbooks/high-checkout-latency.md"

    - name: eventflow.workers
      interval: 30s
      rules:
        - alert: EventFlowQueueBacklog
          expr: sum(eventflow_ticket_queue_depth{namespace="eventflow-prod"}) > 500
          for: 10m
          labels:
            severity: warning
            service: ticket-worker
            team: platform
          annotations:
            summary: "Redis ticket:jobs backlog > 500 ({{ $value }} pending)"
            description: "QR ticket generation is lagging behind booking throughput. Check ticket-worker HPA and logs."
            runbook_url: "https://github.com/your-org/eventflow/blob/main/docs/runbooks/high-checkout-latency.md"

        - alert: EventFlowPodCrashLoop
          expr: |
            max_over_time(
              kube_pod_container_status_waiting_reason{namespace="eventflow-prod", reason="CrashLoopBackOff"}[5m]
            ) == 1
          for: 5m
          labels:
            severity: critical
            service: "{{ $labels.container }}"
            team: platform
          annotations:
            summary: "Pod {{ $labels.pod }} is in CrashLoopBackOff"
            description: "Container {{ $labels.container }} in eventflow-prod is repeatedly crashing."
            runbook_url: "https://github.com/your-org/eventflow/blob/main/docs/runbooks/bad-deploy-rollback.md"
```

### 2. Alertmanager Routing & Inhibition Config (`k8s/observability/alertmanager-config.yaml`)

The Secret holds the Alertmanager configuration and references receiver
credentials through mounted file paths. Create and manage webhook URLs through
External Secrets Operator or another approved secret workflow—never commit
real tokens to Git. The top-level route provides a default receiver and
grouping behavior; child routes select receivers by matchers. `continue: true`
allows a matching alert to proceed to the following route as well. Inhibition
suppresses matching target alerts when a source alert exists with the specified
equal labels.

```yaml
apiVersion: v1
kind: Secret
metadata:
  name: alertmanager-kube-prometheus-alertmanager
  namespace: monitoring
stringData:
  alertmanager.yaml: |
    global:
      resolve_timeout: 5m

    route:
      receiver: slack-warnings
      group_by: ["alertname", "namespace", "service"]
      group_wait: 30s
      group_interval: 5m
      repeat_interval: 4h
      routes:
        - matchers:
            - severity="critical"
            - namespace="eventflow-prod"
          receiver: pagerduty-critical
          repeat_interval: 15m
          continue: true
        - matchers:
            - severity=~"warning|critical"
          receiver: slack-warnings
          repeat_interval: 4h
        - matchers:
            - alertname="Watchdog"
          receiver: null-receiver

    inhibit_rules:
      # Suppress noisy pod CrashLoop alerts when the underlying node is down
      - source_matchers:
          - alertname="KubeNodeNotReady"
        target_matchers:
          - alertname="EventFlowPodCrashLoop"
        equal: ["cluster"]
      # Suppress latency warning when critical 5xx outage is already paging
      - source_matchers:
          - alertname="EventFlowHigh5xxRate"
          - severity="critical"
        target_matchers:
          - alertname="EventFlowCheckoutLatencyP95"
          - severity="warning"
        equal: ["namespace", "service"]

    receivers:
      - name: null-receiver
      - name: pagerduty-critical
        pagerduty_configs:
          - routing_key_file: /etc/alertmanager/secrets/alertmanager-receivers/pagerduty_key
            send_resolved: true
      - name: slack-warnings
        slack_configs:
          - api_url_file: /etc/alertmanager/secrets/alertmanager-receivers/slack_webhook_url
            channel: "#eventflow-alerts"
            send_resolved: true
            title: "[{{ .Status | toUpper }}] {{ .CommonLabels.alertname }} ({{ .CommonLabels.severity }})"
            text: "{{ range .Alerts }}*{{ .Annotations.summary }}*\n{{ .Annotations.description }}\nRunbook: {{ .Annotations.runbook_url }}\n{{ end }}"
```

Apply the rules and validate syntax with `promtool`:

Applying the resources asks Kubernetes to store them. The `promtool` command
checks the generated Prometheus configuration syntax; it does not confirm that
the rules are selected, that a condition is currently firing, or that
Alertmanager can deliver a notification. Verify each of those stages
separately.

```bash
kubectl apply -f k8s/observability/eventflow-alert-rules.yaml
kubectl apply -f k8s/observability/alertmanager-config.yaml
kubectl exec -n monitoring prometheus-kube-prometheus-prometheus-0 -c prometheus -- \
  promtool check config /etc/prometheus/config_out/prometheus.env.yaml
```

---

## Verification Checklist

The resource listing confirms Kubernetes accepted the rule object. The API
query then reports each matching rule's state and health: `inactive` with
`health=ok` means the rule loaded and its condition is not currently firing.
If the rule does not appear, check the selector label and Prometheus Operator
events/logs. If it appears but does not alert when expected, evaluate its
PromQL expression directly in Prometheus and inspect the labels on the result.
To validate notification delivery, use the approved receiver test procedure
and check Alertmanager's status/logs; an inactive rule cannot prove delivery.

```bash
kubectl get prometheusrules -n monitoring
kubectl port-forward -n monitoring svc/kube-prometheus-prometheus 9090:9090 >/tmp/pf-prom.log 2>&1 &
sleep 3
curl -s http://127.0.0.1:9090/api/v1/rules | jq -r '.data.groups[] | select(.name | startswith("eventflow.")) | .rules[] | "\(.name) | state=\(.state) | health=\(.health)"'
kill %1 2>/dev/null || true
```

**Expected output:**

```text
NAME                    AGE
eventflow-prod-alerts   40s
EventFlowHigh5xxRate | state=inactive | health=ok
EventFlowCheckoutLatencyP95 | state=inactive | health=ok
EventFlowQueueBacklog | state=inactive | health=ok
EventFlowPodCrashLoop | state=inactive | health=ok
```

---

## Production Gotchas

For routing problems, inspect the labels on the alert instance and compare
them with the route matchers. For rule-discovery problems, compare the
`PrometheusRule` labels with the Prometheus `ruleSelector`. These are separate
failure points and require different checks.

1. **Missing `for:` clause triggering flapping pages.**
   - *Symptom:* One 15-second restart spike triggers a 3 a.m. PagerDuty call that auto-resolves before the engineer opens a laptop.
   - *Fix:* Always add `for: 5m` (critical) or `for: 10m` (warning) so transient network blips do not burn out the on-call rotation.
2. **Hard-coded Slack/PagerDuty URLs in Git.**
   - *Symptom:* Secret scanners block PR merges or leak webhook endpoints in commit history.
   - *Fix:* Reference files via `api_url_file` and `routing_key_file` mounted from Kubernetes Secrets (`alertmanager-receivers`).
3. **Alert rule missing `release: kube-prometheus-stack` label.**
   - *Symptom:* `kubectl get prometheusrules` lists the rule, yet `/api/v1/rules` never shows it.
   - *Fix:* Ensure the `PrometheusRule` metadata carries `labels.release: kube-prometheus-stack` matching `ruleSelector` in `kube-prometheus-values.yaml`.

## Takeaways

- Prometheus detects conditions; Alertmanager decides how and where to notify.
- `for`, labels, annotations, grouping, and inhibition each affect a different
  part of that path.
- Confirm rule discovery, rule evaluation, route matching, and receiver
  delivery independently before depending on an alert.

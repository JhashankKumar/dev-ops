# Phase 12 • Page 12.5 — SLOs, Error Budgets & Blameless Postmortem

> **Goal:** Codify EventFlow SLIs/SLOs, deploy multi-window error-budget burn-rate alerts in Prometheus, and standardize a blameless postmortem template so every incident produces concrete engineering fixes.

## At a glance

An **SLI** (Service Level Indicator) is a measured signal, such as the fraction of requests without a server error. An **SLO** (Service Level Objective) is the target for that signal over a stated period. The **error budget** is the amount of unreliability allowed by the target: for a 99.9% availability SLO, it is 0.1% of eligible requests (about 43.8 minutes in a 30-day month when expressed as time). A **burn rate** compares the observed error rate with the SLO's allowed error rate.

The supplied Prometheus rules configure alerts for the `booking-api` 99.9% availability SLO only. The table also describes checkout latency, worker completion, and data-integrity objectives, but this YAML does not define alerts for those objectives. Verify that the metric names, labels, and scrape data in your cluster match the expressions before relying on an alert.

Applying a `PrometheusRule` changes monitoring behavior in the `monitoring` namespace. Validate the rules and metric availability in a non-production environment where possible, then coordinate production alert changes with on-call so a bad expression or threshold does not create silent gaps or noisy pages. `kubectl get` confirms the custom resource exists; it does not prove Prometheus selected, evaluated, or fired the rule.

---

## Mental Model / Visual Diagram

The SLI is the measured value; the SLO is the target; the error budget is the permitted gap from that target. When the observed error rate is several times the allowed rate, the budget is being consumed faster than planned. Multi-window alerts require both a longer and shorter range to cross the threshold, helping distinguish a sustained problem from a brief spike.

```text
SLI (Measured Signal) ──▶ SLO (Monthly Target) ──▶ Error Budget (1 - SLO) ──▶ Burn-Rate Alert
                                                       │
                          ┌────────────────────────────┴─────────────────────────────┐
                          ▼                                                          ▼
                 Budget > 25% remaining                                   Budget ≤ 0% (Exhausted)
                 Ship features normally                                   Freeze deploys; fix reliability
```

![EventFlow SLOs and Error Budget Burn-Rate Policy](../../assets/diagrams/phase-12/sre-slo-error-budget.svg)

| Service | SLI Definition | 30-Day SLO Target | Error Budget |
| --- | --- | --- | --- |
| `booking-api :4000` | Fraction of HTTP requests returning non-`5xx` | `99.9%` | `43.8 minutes / 30d` (or `0.1%` reqs) |
| `POST /api/bookings` | Fraction of checkout requests completing `≤ 500ms` | `99.0%` | `1.0%` slow checkouts allowed |
| `ticket-worker :5000` | Fraction of QR jobs marked `ready` within `≤ 10s` | `99.5%` | `0.5%` delayed tickets allowed |
| Data Integrity | Confirmed duplicate `(event_id, seat_id)` pairs | `100%` (invariant) | `0` tolerance |

---

## Hands-On Implementation

### 1. Multi-Window Error-Budget Burn-Rate Alerts (`k8s/observability/eventflow-slo-alerts.yaml`)

Using Google SRE multi-window burn rates eliminates flapping while catching real outages fast:
- **14.4× burn** over `1h` and `5m` burns **2% of the 30-day budget in 1 hour** → page immediately (`critical`).
- **3.0× burn** over `3d` and `6h` burns **10% of the 30-day budget in 24 hours** → create ticket / Slack (`warning`).

These are alert thresholds, not an automatic deployment freeze or rollback. The `critical` and `warning` labels need corresponding Alertmanager routing to page or create a ticket. A PrometheusRule can be accepted while its expressions still return no data if the metric labels do not match.

```yaml
apiVersion: monitoring.coreos.com/v1
kind: PrometheusRule
metadata:
  name: eventflow-slo-burn-rates
  namespace: monitoring
  labels:
    release: kube-prometheus-stack
    app.kubernetes.io/part-of: eventflow
spec:
  groups:
    - name: eventflow.slo.recordings
      interval: 30s
      rules:
        - record: eventflow:booking_api_error_ratio:rate5m
          expr: |
            sum(rate(http_request_duration_seconds_count{namespace="eventflow-prod", job="booking-api", status=~"5.."}[5m]))
            /
            clamp_min(sum(rate(http_request_duration_seconds_count{namespace="eventflow-prod", job="booking-api"}[5m])), 0.001)
        - record: eventflow:booking_api_error_ratio:rate1h
          expr: |
            sum(rate(http_request_duration_seconds_count{namespace="eventflow-prod", job="booking-api", status=~"5.."}[1h]))
            /
            clamp_min(sum(rate(http_request_duration_seconds_count{namespace="eventflow-prod", job="booking-api"}[1h])), 0.001)
        - record: eventflow:booking_api_error_ratio:rate6h
          expr: |
            sum(rate(http_request_duration_seconds_count{namespace="eventflow-prod", job="booking-api", status=~"5.."}[6h]))
            /
            clamp_min(sum(rate(http_request_duration_seconds_count{namespace="eventflow-prod", job="booking-api"}[6h])), 0.001)
        - record: eventflow:booking_api_error_ratio:rate3d
          expr: |
            sum(rate(http_request_duration_seconds_count{namespace="eventflow-prod", job="booking-api", status=~"5.."}[3d]))
            /
            clamp_min(sum(rate(http_request_duration_seconds_count{namespace="eventflow-prod", job="booking-api"}[3d])), 0.001)

    - name: eventflow.slo.alerts
      interval: 30s
      rules:
        - alert: EventFlowErrorBudgetFastBurn
          expr: |
            eventflow:booking_api_error_ratio:rate1h > (14.4 * 0.001)
            and
            eventflow:booking_api_error_ratio:rate5m > (14.4 * 0.001)
          for: 2m
          labels:
            severity: critical
            service: booking-api
            slo: availability-99.9
          annotations:
            summary: "Fast error-budget burn (14.4x) on EventFlow booking-api"
            description: "At current error rate, 2% of the 30-day error budget burns in 1 hour. Immediate rollback or triage required."
            runbook_url: "https://github.com/your-org/eventflow/blob/main/docs/runbooks/bad-deploy-rollback.md"

        - alert: EventFlowErrorBudgetSlowBurn
          expr: |
            eventflow:booking_api_error_ratio:rate3d > (3 * 0.001)
            and
            eventflow:booking_api_error_ratio:rate6h > (3 * 0.001)
          for: 15m
          labels:
            severity: warning
            service: booking-api
            slo: availability-99.9
          annotations:
            summary: "Slow error-budget burn (3x) on EventFlow booking-api"
            description: "Sustained 5xx leakage consuming the 30-day SLO budget. Schedule remediation in the current sprint."
```

### 2. Blameless Incident Postmortem Template (`docs/postmortems/TEMPLATE.md`)

An incident postmortem records customer impact, a timeline, system conditions, and specific follow-up work. “Blameless” means examining how the system and safeguards allowed the outcome rather than assigning personal fault; it does not mean avoiding accountability for completing corrective actions.

```markdown
# Postmortem: [INC-YYYY-MM-DD] <Short Impact Title>

- **Severity:** P1 / P2 / P3
- **Date (UTC):** YYYY-MM-DD
- **Duration:** HH:MM → HH:MM (Total: XX minutes)
- **SLO Impact:** X.X% of 30-day `99.9%` booking-api budget consumed
- **Services Affected:** `web` / `booking-api` / `ticket-worker` / `postgres` / `redis`
- **Incident Commander:** @handle | **Scribe:** @handle

## 1. Customer Summary
One concise paragraph describing what EventFlow users experienced (failed checkouts, delayed QR tickets, timeouts) without internal jargon.

## 2. Timeline (UTC)
| Time (UTC) | Event |
| --- | --- |
| 14:02 | ArgoCD synced `booking-api:a1b2c3d` to `eventflow-prod` |
| 14:07 | `EventFlowErrorBudgetFastBurn` paged on-call |
| 14:11 | Rollback executed via `kubectl rollout undo deploy/booking-api -n eventflow-prod` |
| 14:14 | 5xx rate returned to `0.02%`; incident resolved |

## 3. Root Cause & Contributing Factors
Explain **systems and guardrails**, never blame individuals.
- *Direct trigger:* What change or load pattern initiated the failure?
- *Why detection/prevention missed it:* What test, alert, or policy was absent?

## 4. What Went Well / What Got Lucky
- Fast alert firing (5m) and clean rollback (3m).

## 5. Preventive Action Items
| ID | Action | Owner | Due Date | Priority |
| --- | --- | --- | --- | --- |
| AI-1 | Add integration test covering DB connection pool exhaustion | @owner | YYYY-MM-DD | P1 |
| AI-2 | Enforce k6 smoke check in staging before prod promotion | @owner | YYYY-MM-DD | P2 |
```

---

## Verification Checklist

Applying the rule changes monitoring configuration. Confirm the current cluster context and that the manifest is the intended version before applying it. The resource lookup checks that Kubernetes stored the object. The Prometheus API query checks one calculated 30-day availability value only if the expected metrics are being scraped; it does not validate every SLO or prove that alert routing works.

```bash
kubectl apply -f k8s/observability/eventflow-slo-alerts.yaml
kubectl get prometheusrule eventflow-slo-burn-rates -n monitoring
# Verify remaining 30-day budget PromQL
kubectl port-forward -n monitoring svc/kube-prometheus-prometheus 9090:9090 >/tmp/pf-prom.log 2>&1 &
sleep 3
curl -sG http://127.0.0.1:9090/api/v1/query \
  --data-urlencode 'query=1 - (sum(increase(http_request_duration_seconds_count{namespace="eventflow-prod",job="booking-api",status=~"5.."}[30d])) / clamp_min(sum(increase(http_request_duration_seconds_count{namespace="eventflow-prod",job="booking-api"}[30d])), 1))' \
  | jq -r '.data.result[0].value[1]'
kill %1 2>/dev/null || true
```

**Expected output:**

```text
NAME                       AGE
eventflow-slo-burn-rates   15s
0.999642
```

*(Any value `>= 0.999` means EventFlow is meeting its `99.9%` availability SLO.)*

Interpret the query result as the observed fraction of non-5xx requests for the selected metric and 30-day window; compare it with `0.999` only when the query returns data and the metric represents the intended eligible requests. The sample `0.999642` is above that target, but does not establish checkout latency, worker timeliness, data integrity, or future availability. If the result is empty, inspect the metric name/labels, scrape target, PrometheusRule selection, and query response before drawing a conclusion. If the rule exists but does not alert, inspect the Prometheus rule page and Alertmanager routing.

---

## Production Gotchas

1. **Setting a `99.99%` SLO without multi-region architecture.**
   - *Symptom:* Single-region EKS (`us-east-1`) allows only `4.3 minutes/month` of downtime; one noisy node upgrade blows the entire budget.
   - *Fix:* Align SLOs to actual topology (`99.9%` = `43.8m/month` for single-region Multi-AZ) and revisit only when funding justifies multi-region failover.
2. **Turning postmortems into blame sessions.**
   - *Symptom:* Engineers stop admitting mistakes or hide near-misses, guaranteeing repeat outages.
   - *Fix:* Ask *"how did our tooling allow this?"*, never *"who ran the command?"*, and track action items to completion inside sprint planning.
3. **Alerting on instantaneous `rate5m` without the long confirmation window.**
   - *Symptom:* Every brief deployment blip triggers a false SLO burn page.
   - *Fix:* Pair both long (`1h`/`3d`) and short (`5m`/`6h`) windows so alerts fire quickly *and* auto-clear immediately after mitigation.

## Takeaways

- Define the measured signal and eligible events before choosing an SLO or alert threshold.
- A metric query, stored rule, and delivered page are separate verification steps.
- Use error-budget evidence to guide reliability work, and turn incidents into owned, trackable system improvements.

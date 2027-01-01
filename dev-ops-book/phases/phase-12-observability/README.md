# Phase 12: Observability with Prometheus, Grafana, Loki, and OpenTelemetry

## Outcome

Collect low-cardinality request metrics from the seven TicketFlow services, alert on
scrape failures and elevated 5xx rates, centralize `ticketflow-dev` container logs,
and route OpenTelemetry traces to Tempo. Grafana provides the Prometheus, Loki, and
Tempo data sources.

## Architecture and pinned charts

| Component | Helm chart | Pinned chart version | Purpose |
| --- | --- | --- | --- |
| Prometheus, Grafana, Alertmanager | `prometheus-community/kube-prometheus-stack` | `96.11.1` | Metrics, dashboards, alerting |
| Loki | `grafana/loki` | `7.8.0` | Log storage and query API |
| Grafana Alloy | `grafana/alloy` | `1.17.0` | Kubernetes pod log collection |
| Tempo | Kubernetes manifests (`grafana/tempo:2.9.0`) | `2.9.0` | Trace storage and search |
| OpenTelemetry Collector | `open-telemetry/opentelemetry-collector` | `0.185.0` | OTLP trace intake and export |

These are pinned chart versions, not floating `latest` tags. Recheck upstream chart
compatibility before changing them. The sample values target an EKS learning cluster;
production sizing, retention, multi-AZ placement, and recovery objectives must be
chosen from measured workload and service objectives.

## Prerequisites and storage

- Phase 8 EKS cluster and Phase 11 chart deployed in `ticketflow-dev`.
- Helm 3.17.1, `kubectl`, and permission to install the Prometheus Operator CRDs.
- A default EBS CSI StorageClass for Prometheus, Loki, and Tempo PVCs.
- Three S3 buckets for Loki (`chunks`, `ruler`, `admin`) and one for Tempo. Replace
  the `*-example` names in `values/loki.yaml` and `values/tempo.yaml` with buckets
  provisioned in the same AWS account and region.
- Two IAM roles trusted by the EKS cluster's OIDC provider. Grant Loki access only to
  its three buckets and Tempo access only to its trace bucket. Attach each role to
  its chart ServiceAccount through IRSA; do not put access keys in Helm values,
  Kubernetes Secrets, or Git.

Set the environment for the chart commands:

```sh
export LOKI_IRSA_ROLE_ARN="arn:aws:iam::111122223333:role/ticketflow-loki"
export TEMPO_IRSA_ROLE_ARN="arn:aws:iam::111122223333:role/ticketflow-tempo"
```

Replace the example account ID/role names with the approved role ARNs. Ensure the
trust policies restrict `system:serviceaccount:observability:loki` and
`system:serviceaccount:observability:tempo` respectively. The chart values intentionally
contain no static AWS credentials.

## Install

Add the pinned chart repositories and install into the private observability namespace:

```sh
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo add grafana https://grafana.github.io/helm-charts
helm repo add open-telemetry https://open-telemetry.github.io/opentelemetry-helm-charts
helm repo update

helm upgrade --install kube-prometheus-stack \
  prometheus-community/kube-prometheus-stack \
  --version 96.11.1 --namespace observability --create-namespace \
  --values values/kube-prometheus-stack.yaml

helm upgrade --install loki grafana/loki \
  --version 7.8.0 --namespace observability \
  --values values/loki.yaml \
  --set-string 'serviceAccount.annotations.eks\.amazonaws\.com/role-arn'="$LOKI_IRSA_ROLE_ARN"

helm upgrade --install alloy grafana/alloy \
  --version 1.17.0 --namespace observability \
  --values values/alloy.yaml

kubectl apply -f manifests/tempo-service-account.yaml
kubectl -n observability annotate serviceaccount tempo \
  eks.amazonaws.com/role-arn="$TEMPO_IRSA_ROLE_ARN" --overwrite
kubectl apply -f manifests/tempo.yaml

helm upgrade --install otel-collector open-telemetry/opentelemetry-collector \
  --version 0.185.0 --namespace observability \
  --values values/opentelemetry-collector.yaml
```

The S3 bucket names and IAM roles must exist before Loki and Tempo start. Verify all
pods and PVCs before applying application monitoring:

```sh
kubectl -n observability get pods,pvc
kubectl -n observability get deploy,daemonset,statefulset
kubectl -n observability wait --for=condition=Ready pod --all --timeout=10m
kubectl -n observability rollout status deployment/tempo --timeout=5m
```

The wait command verifies all observability pods, regardless of chart-generated names;
do not silently skip an unhealthy workload.

## Enable TicketFlow metrics and alerts

The Phase 4 service now exposes a Prometheus text-format `/metrics` endpoint. Each
service exports request counts by service, an allowlisted HTTP method, and status code;
unrecognized methods collapse to `OTHER`. Request paths are intentionally not labels
to prevent unbounded time-series cardinality.

Apply the Phase 12 ServiceMonitor and alert rules after the Prometheus Operator CRDs
are available:

```sh
kubectl apply -f manifests/ticketflow-monitoring.yaml
kubectl -n ticketflow-dev get servicemonitor,prometheusrule
kubectl -n ticketflow-dev get svc
```

The ServiceMonitor selects only the Phase 11 `ticketflow` services and scrapes their
named `http` port every 30 seconds. The Prometheus selector accepts only resources
labeled `monitoring: ticketflow`. Generate some requests, then query Prometheus for
`ticketflow_http_requests_total` and `up{namespace="ticketflow-dev"}`. Expected:
seven service targets appear as `UP`; each request counter increases; the alert rules
are listed in Prometheus without a parse error.

## Logs and traces

Alloy discovers pods but keeps only the `ticketflow-dev` namespace before forwarding
logs to Loki. Keep secrets out of application logs; redact personal/payment data at
the application boundary. Do not widen the Alloy namespace filter to all namespaces
without a data classification and retention review.

Instrumented workloads send OTLP gRPC to
`otel-collector-opentelemetry-collector.observability.svc.cluster.local:4317` or OTLP
HTTP to port `4318`. The collector applies memory limiting and batching, then exports
traces to Tempo on OTLP gRPC. Instrument each service with its official OpenTelemetry
SDK and set a stable `service.name` (`frontend`, `gateway`, `user`, `event`, `booking`,
`payment`, or `notification`); do not add customer IDs or raw URLs as span attributes.
The generic Phase 4 scaffold is deliberately not represented as fully instrumented.

Open Grafana through the approved private access path. Use the provisioned Loki and
Tempo data sources alongside Prometheus; never expose Grafana, Loki, Tempo, or the
collector receiver as a public LoadBalancer.

## Verification

Run the focused service tests and render each pinned chart without applying resources:

```sh
(cd ../phase-04-docker-containerization && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v)
helm template kube-prometheus-stack prometheus-community/kube-prometheus-stack --version 96.11.1 -n observability -f values/kube-prometheus-stack.yaml > /tmp/ticketflow-prometheus.yaml
helm template loki grafana/loki --version 7.8.0 -n observability -f values/loki.yaml > /tmp/ticketflow-loki.yaml
helm template alloy grafana/alloy --version 1.17.0 -n observability -f values/alloy.yaml > /tmp/ticketflow-alloy.yaml
helm template otel-collector open-telemetry/opentelemetry-collector --version 0.185.0 -n observability -f values/opentelemetry-collector.yaml > /tmp/ticketflow-otel.yaml
```

Expected: all eight Phase 4 tests pass; all four Helm commands exit `0`; the Tempo
manifest pins `grafana/tempo:2.9.0` and uses only workload identity (no AWS access
keys); Alloy's rendered configuration keeps only `ticketflow-dev`; and the Collector
exposes OTLP ports `4317` and `4318`. Remove the temporary renders after review.

After installation, verify an end-to-end trace using an instrumented service's
request, then search Grafana Tempo by its `service.name`. Verify logs using a
`{namespace="ticketflow-dev"}` Loki query and check the ServiceMonitor targets and
alerts in Prometheus. A successful Helm render is not proof of AWS IAM, S3, or runtime
connectivity; verify those against the approved EKS context.

## Operations and cleanup

- Page on service availability and sustained error budget burn; use the provided
  alerts as examples, then tune thresholds against measured baselines.
- Keep S3 lifecycle, Loki retention, Tempo retention, and Prometheus PVC sizing aligned
  with approved retention and recovery objectives.
- Test restore and IAM access separately; `helm uninstall` does not delete PVCs or S3
  buckets. Preserve production telemetry through approved backup policies.
- For a disposable lab, uninstall only after confirming the context and release names:

```sh
kubectl config current-context
helm uninstall otel-collector alloy loki kube-prometheus-stack -n observability
```

CRDs, PVCs, S3 buckets, and the standalone Tempo Deployment are intentionally not
deleted by this Helm cleanup command. Retain the Tempo PVC and its S3 bucket until
retention or recovery requirements permit deletion.

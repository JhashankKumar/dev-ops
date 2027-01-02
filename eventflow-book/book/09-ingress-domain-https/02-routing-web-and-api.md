# Phase 09 • Page 9.2 — Path-Based Ingress Routing for `web` and `booking-api`

> **Goal:** Route public HTTPS traffic through a single AWS Application Load Balancer so `/api` reaches `booking-api:4000` and `/` reaches `web:3000`, while keeping `ticket-worker`, `postgres`, and `redis` strictly unreachable from the internet.

## Before You Begin

This assumes the AWS Load Balancer Controller from Page 9.1 is running, the `eventflow-prod` namespace and Services already exist, and the certificate ARN refers to a certificate in `us-east-1` for this hostname. Replace example account and certificate identifiers with values you control.

An Ingress is a set of web-routing rules; a **Service** gives a stable network endpoint for a set of matching Pods. A `ClusterIP` Service is reachable inside the cluster, not directly from the public internet. The ALB's **target group** is the set of backend Pod addresses it sends traffic to. A health check is a repeated request used to decide whether a target should receive traffic.

**Cost and safety:** An internet-facing ALB is publicly reachable and incurs ongoing AWS charges (see Page 9.1). Before applying, inspect the hostname, certificate, namespace, and backend names. This example intentionally exposes only `web` and `booking-api`; do not add private database, cache, or worker Services.

## Mental Model / Visual Diagram

The ALB terminates public HTTPS and selects a backend by URL path. `/api` is the API route; `/` catches the remaining web paths. Its independent health checks test whether each backend is ready to receive requests.

![Route 53, AWS ALB Ingress, and EventFlow Service Routing](../../assets/diagrams/phase-09/eks-ingress-route53-flow.svg)

```text
https://eventflow.example.com
        │
        ▼
  AWS ALB (:443, HTTP :80 ──▶ 301 HTTPS)
   ├── Priority 1: /api (Prefix) ──▶ TargetGroup: booking-api:4000  (HC: /api/readyz)
   └── Priority 2: /    (Prefix) ──▶ TargetGroup: web:3000          (HC: /healthz)

  NOT in Ingress (private ClusterIP / VPC only):
   • ticket-worker (:5000)   • postgres (:5432)   • redis (:6379)
```

## Hands-On Implementation

### 1. Add Separate Health-Check Annotations per Service

Because `web` exposes `/healthz` and `booking-api` exposes `/api/readyz`, the ALB must check each backend at the correct endpoint. Annotations on each Kubernetes `Service` tell AWS LBC which path and port to check. These endpoints should return the configured success code (`200`) when that backend is healthy. Save as `k8s/ingress/service-healthchecks.yaml`:

```yaml
apiVersion: v1
kind: Service
metadata:
  name: web
  namespace: eventflow-prod
  labels:
    app.kubernetes.io/name: web
    app.kubernetes.io/part-of: eventflow
  annotations:
    alb.ingress.kubernetes.io/healthcheck-path: /healthz
    alb.ingress.kubernetes.io/healthcheck-port: "3000"
    alb.ingress.kubernetes.io/healthcheck-interval-seconds: "15"
    alb.ingress.kubernetes.io/healthcheck-timeout-seconds: "5"
    alb.ingress.kubernetes.io/healthy-threshold-count: "2"
    alb.ingress.kubernetes.io/unhealthy-threshold-count: "3"
    alb.ingress.kubernetes.io/success-codes: "200"
spec:
  type: ClusterIP
  selector:
    app.kubernetes.io/name: web
  ports:
    - name: http
      port: 3000
      targetPort: http
      protocol: TCP
---
apiVersion: v1
kind: Service
metadata:
  name: booking-api
  namespace: eventflow-prod
  labels:
    app.kubernetes.io/name: booking-api
    app.kubernetes.io/part-of: eventflow
  annotations:
    alb.ingress.kubernetes.io/healthcheck-path: /api/readyz
    alb.ingress.kubernetes.io/healthcheck-port: "4000"
    alb.ingress.kubernetes.io/healthcheck-interval-seconds: "15"
    alb.ingress.kubernetes.io/healthcheck-timeout-seconds: "5"
    alb.ingress.kubernetes.io/healthy-threshold-count: "2"
    alb.ingress.kubernetes.io/unhealthy-threshold-count: "2"
    alb.ingress.kubernetes.io/success-codes: "200"
spec:
  type: ClusterIP
  selector:
    app.kubernetes.io/name: booking-api
  ports:
    - name: http
      port: 4000
      targetPort: http
      protocol: TCP
```

### 2. EventFlow Production Ingress Resource

The listener annotations configure HTTP-to-HTTPS redirection and TLS. The `group.name` controls which Ingress resources share an ALB; keep it consistent with the intended environment boundary. `target-type: ip` sends requests directly from the ALB to Pod IPs in private subnets (no NodePort hop). Order `/api` **before** `/` so ALB listener rules match API traffic first. Save as `k8s/ingress/eventflow-prod-ingress.yaml`:

```yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: eventflow-prod
  namespace: eventflow-prod
  annotations:
    alb.ingress.kubernetes.io/scheme: internet-facing
    alb.ingress.kubernetes.io/target-type: ip
    alb.ingress.kubernetes.io/group.name: eventflow-prod
    alb.ingress.kubernetes.io/listen-ports: '[{"HTTP":80},{"HTTPS":443}]'
    alb.ingress.kubernetes.io/ssl-redirect: "443"
    alb.ingress.kubernetes.io/ssl-policy: ELBSecurityPolicy-TLS13-1-2-2021-06
    alb.ingress.kubernetes.io/certificate-arn: arn:aws:acm:us-east-1:123456789012:certificate/11112222-3333-4444-5555-666677778888
    alb.ingress.kubernetes.io/load-balancer-attributes: routing.http.drop_invalid_header_fields.enabled=true,idle_timeout.timeout_seconds=60
    external-dns.alpha.kubernetes.io/hostname: eventflow.example.com
spec:
  ingressClassName: alb
  rules:
    - host: eventflow.example.com
      http:
        paths:
          - path: /api
            pathType: Prefix
            backend:
              service:
                name: booking-api
                port:
                  number: 4000
          - path: /
            pathType: Prefix
            backend:
              service:
                name: web
                port:
                  number: 3000
```

> **Note:** If you terminate TLS with `cert-manager` on NGINX Ingress instead of ACM on ALB (see Page 9.4), replace the `certificate-arn` annotation with `spec.tls: [{ hosts: [eventflow.example.com], secretName: eventflow-tls }]`.

### 3. Apply and Inspect Generated ALB Rules

Applying these manifests can create or update billable AWS resources and publish the hostname through ExternalDNS. Review the diffs and confirm that the production namespace and public hostname are intended before applying. The `-w` option then watches Kubernetes until the Ingress reports its address.

```bash
kubectl apply -f k8s/ingress/service-healthchecks.yaml
kubectl apply -f k8s/ingress/eventflow-prod-ingress.yaml
kubectl get ingress eventflow-prod -n eventflow-prod -w
```

## Verification Checklist

The first command checks that Kubernetes has assigned an ALB address. The target-group query checks that AWS created separate backend groups with the intended ports and health-check paths. The final `curl` exercises the API through the ALB hostname while supplying the expected host header.

```bash
kubectl get ingress eventflow-prod -n eventflow-prod
```
Expected output:
```text
NAME             CLASS   HOSTS                   ADDRESS                                                                PORTS   AGE
eventflow-prod   alb     eventflow.example.com   k8s-eventflo-eventflo-8f2a9c1b23-123456789.us-east-1.elb.amazonaws.com 80      2m
```

```bash
aws elbv2 describe-target-groups \
  --region us-east-1 \
  --query "TargetGroups[?contains(TargetGroupName,'eventfl')].{Name:TargetGroupName,Port:Port,Path:HealthCheckPath}" \
  --output table
```
Expected output:
```text
-------------------------------------------------------------------
|                      DescribeTargetGroups                       |
+--------------------------------------+-------+------------------+
|                 Name                 | Port  |       Path       |
+--------------------------------------+-------+------------------+
|  k8s-eventflo-bookinga-7c1d9e2f10    |  4000 |  /api/readyz     |
|  k8s-eventflo-web-3a8b5c6d21         |  3000 |  /healthz        |
+--------------------------------------+-------+------------------+
```

```bash
ALB_HOST=$(kubectl get ingress eventflow-prod -n eventflow-prod -o jsonpath='{.status.loadBalancer.ingress[0].hostname}')
curl -fsS -H "Host: eventflow.example.com" "https://${ALB_HOST}/api/readyz" --insecure
```
Expected output:
```json
{"status":"ready","postgres":"ok","redis":"ok"}
```

The sample `curl` uses `--insecure`, which skips certificate validation. It can isolate a routing check before DNS/TLS is ready, but it does **not** prove that the certificate is trusted or valid; use the public hostname and normal certificate verification once DNS and TLS are configured.

## Production Gotchas

1. **ALB Target Group stuck in `unhealthy` (502 Bad Gateway)**
   - **Cause:** Security Group on EKS worker nodes does not allow inbound traffic from the ALB Security Group on ports `3000` and `4000`, or the wrong `healthcheck-path` annotation is set (default is `/`, which `booking-api` returns `404` on).
   - **Fix/Debug:** Run `aws elbv2 describe-target-health --region us-east-1 --target-group-arn <tg-arn>` and use its reason code to choose the next check (`Target.Timeout` points to connectivity/security-group rules; `Target.ResponseCodeMismatch` points to the health-check response). Confirm the selected path and port on the Service and test the endpoint from inside the cluster before changing network rules.
2. **`/api/events` returns React `index.html` instead of JSON**
   - **Cause:** Path `/` appeared ahead of `/api` or `pathType: Exact` was used on `/api` instead of `Prefix`.
   - **Fix/Debug:** Inspect the live Ingress (`kubectl get ingress eventflow-prod -n eventflow-prod -o yaml`) and confirm `/api` uses `pathType: Prefix`, appears before `/`, and routes to `booking-api:4000`. Compare the generated ALB listener rules before editing the manifest.
3. **Accidentally exposing `ticket-worker` (`:5000`) publicly**
   - **Cause:** Copy-pasting an Ingress rule for every Service in the namespace.
   - **Fix/Debug:** Audit all Ingress backends: `kubectl get ingress -A -o jsonpath='{range .items[*].spec.rules[*].http.paths[*]}{.backend.service.name}{"\n"}{end}'` — only `web` and `booking-api` should ever appear. If another backend appears, identify its owning Ingress and remove public routing only after confirming the intended access path.

## Takeaways

- Keep public backends limited to `web` and `booking-api`; keep stateful and worker Services private.
- Backend health checks must use each service's real health endpoint and port.
- The ALB address proves provisioning, not DNS resolution or trusted TLS; Page 9.3 connects the domain.

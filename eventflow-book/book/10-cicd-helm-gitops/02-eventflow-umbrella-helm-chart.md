# Phase 10 • Page 10.2 — EventFlow Umbrella Helm Chart & Environment Values

> **Goal:** Package `web`, `booking-api`, and `ticket-worker` into one reusable Helm v3 chart with environment override files (`values-dev.yaml`, `values-staging.yaml`, `values-prod.yaml`) so every environment renders from identical hardened templates.

Helm is a package manager and template renderer for Kubernetes. Here, one chart defines the shared workload shape while environment values select environment-specific settings such as hostnames, replica counts, and image tags. This keeps environments structurally consistent without requiring them to run identical quantities or configuration.

**Credential safety:** These files are configuration, not a place to store credentials. The chart names `eventflow-secrets` for workloads that need secrets; keep actual secret values out of Git and follow the External Secrets guidance referenced below. The registry account ID, hostnames, certificate ARNs, and sample image tag shown here are example configuration values.

## Mental Model / Visual Diagram

`values.yaml` supplies defaults, and the selected environment file overrides only the fields it specifies. Helm combines those values with templates to render Kubernetes manifests; rendering is a preview, not an application to a cluster.

```text
deploy/helm/eventflow/
├── Chart.yaml                  (chart metadata & version)
├── values.yaml                 (shared safe defaults: ports, probes, securityContext)
├── values-dev.yaml             (1 replica, dev host, small requests)
├── values-staging.yaml         (2 replicas, staging host, HPA off/light)
├── values-prod.yaml            (2+ replicas, prod host, HPA + PDB + AZ spread ON)
└── templates/
      ├── _helpers.tpl          (naming & standard k8s labels)
      ├── configmap.yaml        (eventflow-config)
      ├── deployments.yaml      (loops over .Values.services)
      ├── services.yaml         (ClusterIP + ALB healthcheck annotations)
      ├── hpa-pdb.yaml          (conditional HPA v2 + PDB)
      └── ingress.yaml          (/api -> booking-api:4000, / -> web:3000)

values.yaml + values-prod.yaml + templates/*.yaml ──▶ helm template ──▶ Rendered K8s YAML
```

## Hands-On Implementation

### 1. `deploy/helm/eventflow/Chart.yaml`

Chart metadata identifies the package and its version. `appVersion` describes the packaged application version; the service image tags below separately identify the container images being deployed.

```yaml
apiVersion: v2
name: eventflow
description: Helm chart for the EventFlow Online Event & Ticket Booking Platform
type: application
version: 1.0.0
appVersion: "1.0.0"
maintainers:
  - name: EventFlow Platform Team
```

### 2. Base Defaults (`deploy/helm/eventflow/values.yaml`)

These defaults establish the common contract used by all environments: service ports, image repositories, health paths, security settings, resource requests and limits, and optional scaling/disruption settings. `needsSecrets` controls whether a workload imports the named Kubernetes Secret; it does not define or populate that Secret.

```yaml
global:
  awsRegion: us-east-1
  ecrRegistry: 123456789012.dkr.ecr.us-east-1.amazonaws.com
  environment: dev

config:
  NODE_ENV: "production"
  AWS_REGION: "us-east-1"
  API_PORT: "4000"
  WORKER_PORT: "5000"
  QUEUE_NAME: "ticket:jobs"
  SEAT_LOCK_TTL_MS: "300000"
  LOG_FORMAT: "json"
  LOG_LEVEL: "info"

secretName: eventflow-secrets

ingress:
  enabled: true
  className: alb
  host: dev.eventflow.example.com
  certificateArn: ""
  groupName: eventflow-dev

services:
  web:
    enabled: true
    repository: eventflow/web
    tag: sha-a1b2c3d
    port: 3000
    runAsUser: 101
    replicas: 1
    exposeIngress: true
    ingressPath: /
    healthPath: /healthz
    readinessPath: /healthz
    needsSecrets: false
    readOnlyMounts:
      - name: nginx-cache
        mountPath: /var/cache/nginx
      - name: nginx-run
        mountPath: /var/run
      - name: tmp
        mountPath: /tmp
    resources:
      requests:
        cpu: 100m
        memory: 128Mi
      limits:
        cpu: 300m
        memory: 256Mi
    hpa:
      enabled: false
      minReplicas: 2
      maxReplicas: 6
      cpuUtilization: 70
      memoryUtilization: 80
    pdb:
      enabled: false
      minAvailable: 1

  booking-api:
    enabled: true
    repository: eventflow/booking-api
    tag: sha-a1b2c3d
    port: 4000
    runAsUser: 1000
    replicas: 1
    exposeIngress: true
    ingressPath: /api
    healthPath: /api/healthz
    readinessPath: /api/readyz
    needsSecrets: true
    readOnlyMounts:
      - name: tmp
        mountPath: /tmp
    resources:
      requests:
        cpu: 250m
        memory: 256Mi
      limits:
        cpu: 1000m
        memory: 512Mi
    hpa:
      enabled: false
      minReplicas: 2
      maxReplicas: 10
      cpuUtilization: 65
      memoryUtilization: 80
    pdb:
      enabled: false
      minAvailable: 1

  ticket-worker:
    enabled: true
    repository: eventflow/ticket-worker
    tag: sha-a1b2c3d
    port: 5000
    runAsUser: 1000
    replicas: 1
    exposeIngress: false
    healthPath: /healthz
    readinessPath: /healthz
    needsSecrets: true
    readOnlyMounts:
      - name: tmp
        mountPath: /tmp
    resources:
      requests:
        cpu: 200m
        memory: 256Mi
      limits:
        cpu: 1000m
        memory: 512Mi
    hpa:
      enabled: false
      minReplicas: 2
      maxReplicas: 8
      cpuUtilization: 70
      memoryUtilization: 80
    pdb:
      enabled: false
      minAvailable: 1
```

### 3. Environment Overrides (`values-dev.yaml`, `values-staging.yaml`, `values-prod.yaml`)

Each override file changes only the environment-specific values. Dev is configured for one replica and debug logging; staging raises replicas and enables a booking API disruption budget; production uses the production host and enables HPA and PDB settings for each service. An HPA (Horizontal Pod Autoscaler) can adjust replica count; a PDB (Pod Disruption Budget) limits voluntary disruption. The same immutable image tag across the files represents promoting the same build rather than rebuilding it.

`deploy/helm/eventflow/values-dev.yaml`:

```yaml
global:
  environment: dev

config:
  NODE_ENV: "development"
  LOG_LEVEL: "debug"

ingress:
  host: dev.eventflow.example.com
  groupName: eventflow-dev
  certificateArn: arn:aws:acm:us-east-1:123456789012:certificate/dev-cert-uuid

services:
  web:
    tag: sha-a1b2c3d
    replicas: 1
  booking-api:
    tag: sha-a1b2c3d
    replicas: 1
  ticket-worker:
    tag: sha-a1b2c3d
    replicas: 1
```

`deploy/helm/eventflow/values-staging.yaml`:

```yaml
global:
  environment: staging

config:
  NODE_ENV: "staging"
  LOG_LEVEL: "info"

ingress:
  host: staging.eventflow.example.com
  groupName: eventflow-staging
  certificateArn: arn:aws:acm:us-east-1:123456789012:certificate/staging-cert-uuid

services:
  web:
    tag: sha-a1b2c3d
    replicas: 2
  booking-api:
    tag: sha-a1b2c3d
    replicas: 2
    pdb:
      enabled: true
      minAvailable: 1
  ticket-worker:
    tag: sha-a1b2c3d
    replicas: 2
```

`deploy/helm/eventflow/values-prod.yaml`:

```yaml
global:
  environment: prod

config:
  NODE_ENV: "production"
  LOG_LEVEL: "info"

ingress:
  host: eventflow.example.com
  groupName: eventflow-prod
  certificateArn: arn:aws:acm:us-east-1:123456789012:certificate/11112222-3333-4444-5555-666677778888

services:
  web:
    tag: sha-a1b2c3d
    replicas: 2
    hpa:
      enabled: true
    pdb:
      enabled: true
  booking-api:
    tag: sha-a1b2c3d
    replicas: 2
    hpa:
      enabled: true
    pdb:
      enabled: true
  ticket-worker:
    tag: sha-a1b2c3d
    replicas: 2
    hpa:
      enabled: true
    pdb:
      enabled: true
```

### 4. Shared Helpers & Templates

The helper centralizes labels so generated resources identify the application and environment consistently. The deployment template iterates over enabled services and turns their values into Deployments; its security context, probes, resource settings, and optional secret references apply the shared runtime policy. The service template provides stable in-cluster endpoints, and adds ALB health-check annotations only to services exposed through ingress. These templates consume the values above rather than defining a separate manifest per service.

`deploy/helm/eventflow/templates/_helpers.tpl`:

```gotemplate
{{- define "eventflow.labels" -}}
app.kubernetes.io/part-of: eventflow
app.kubernetes.io/managed-by: {{ .Release.Service }}
environment: {{ .Values.global.environment }}
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version | replace "+" "_" }}
{{- end -}}
```

`deploy/helm/eventflow/templates/deployments.yaml`:

```yaml
{{- range $name, $svc := .Values.services }}
{{- if $svc.enabled }}
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: {{ $name }}
  namespace: {{ $.Release.Namespace }}
  labels:
    app.kubernetes.io/name: {{ $name }}
    {{- include "eventflow.labels" $ | nindent 4 }}
spec:
  {{- if not $svc.hpa.enabled }}
  replicas: {{ $svc.replicas }}
  {{- end }}
  revisionHistoryLimit: 5
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxUnavailable: 0
      maxSurge: 1
  selector:
    matchLabels:
      app.kubernetes.io/name: {{ $name }}
  template:
    metadata:
      labels:
        app.kubernetes.io/name: {{ $name }}
        {{- include "eventflow.labels" $ | nindent 8 }}
    spec:
      automountServiceAccountToken: false
      terminationGracePeriodSeconds: 30
      securityContext:
        runAsNonRoot: true
        runAsUser: {{ $svc.runAsUser }}
        runAsGroup: {{ $svc.runAsUser }}
        fsGroup: {{ $svc.runAsUser }}
        seccompProfile:
          type: RuntimeDefault
      topologySpreadConstraints:
        - maxSkew: 1
          topologyKey: topology.kubernetes.io/zone
          whenUnsatisfiable: ScheduleAnyway
          labelSelector:
            matchLabels:
              app.kubernetes.io/name: {{ $name }}
      containers:
        - name: {{ $name }}
          image: "{{ $.Values.global.ecrRegistry }}/{{ $svc.repository }}:{{ $svc.tag }}"
          imagePullPolicy: IfNotPresent
          ports:
            - name: http
              containerPort: {{ $svc.port }}
              protocol: TCP
          {{- if $svc.needsSecrets }}
          envFrom:
            - configMapRef:
                name: eventflow-config
            - secretRef:
                name: {{ $.Values.secretName }}
          {{- end }}
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities:
              drop: ["ALL"]
          resources:
            {{- toYaml $svc.resources | nindent 12 }}
          startupProbe:
            httpGet:
              path: {{ $svc.healthPath }}
              port: http
            periodSeconds: 3
            failureThreshold: 20
          readinessProbe:
            httpGet:
              path: {{ $svc.readinessPath }}
              port: http
            periodSeconds: 10
            timeoutSeconds: 3
            failureThreshold: 2
          livenessProbe:
            httpGet:
              path: {{ $svc.healthPath }}
              port: http
            periodSeconds: 15
            timeoutSeconds: 3
            failureThreshold: 3
          volumeMounts:
            {{- range $m := $svc.readOnlyMounts }}
            - name: {{ $m.name }}
              mountPath: {{ $m.mountPath }}
            {{- end }}
      volumes:
        {{- range $m := $svc.readOnlyMounts }}
        - name: {{ $m.name }}
          emptyDir: {}
        {{- end }}
{{- end }}
{{- end }}
```

`deploy/helm/eventflow/templates/services.yaml`:

```yaml
{{- range $name, $svc := .Values.services }}
{{- if $svc.enabled }}
---
apiVersion: v1
kind: Service
metadata:
  name: {{ $name }}
  namespace: {{ $.Release.Namespace }}
  labels:
    app.kubernetes.io/name: {{ $name }}
    {{- include "eventflow.labels" $ | nindent 4 }}
  {{- if $svc.exposeIngress }}
  annotations:
    alb.ingress.kubernetes.io/healthcheck-path: {{ $svc.readinessPath | quote }}
    alb.ingress.kubernetes.io/healthcheck-port: {{ $svc.port | quote }}
    alb.ingress.kubernetes.io/success-codes: "200"
  {{- end }}
spec:
  type: ClusterIP
  selector:
    app.kubernetes.io/name: {{ $name }}
  ports:
    - name: http
      port: {{ $svc.port }}
      targetPort: http
      protocol: TCP
{{- end }}
{{- end }}
```

## Verification Checklist

First, lint checks chart structure and template validity against production values. Next, `helm template` renders manifests locally, and `grep` selects the image fields so you can confirm that each service points at the expected registry, repository, and immutable tag. Neither command deploys anything.

```bash
helm lint deploy/helm/eventflow -f deploy/helm/eventflow/values-prod.yaml
```
Expected output:
```text
==> Linting deploy/helm/eventflow
[INFO] Chart.yaml: icon is recommended

1 chart(s) linted, 0 chart(s) failed
```

```bash
helm template eventflow deploy/helm/eventflow \
  -n eventflow-prod \
  -f deploy/helm/eventflow/values-prod.yaml | grep "image:"
```
Expected output:
```text
          image: "123456789012.dkr.ecr.us-east-1.amazonaws.com/eventflow/booking-api:sha-a1b2c3d"
          image: "123456789012.dkr.ecr.us-east-1.amazonaws.com/eventflow/ticket-worker:sha-a1b2c3d"
          image: "123456789012.dkr.ecr.us-east-1.amazonaws.com/eventflow/web:sha-a1b2c3d"
```

## Production Gotchas

Pay particular attention to replica ownership and secret handling: automated reconciliation and scaling can otherwise fight one another, and Git history is not a safe place for plaintext credentials.

1. **Helm resets HPA-scaled replicas on every sync**
   - **Cause:** Hardcoding `replicas: 2` inside the Deployment template while HPA scales `booking-api` to `6` causes Helm/ArgoCD to yank replicas back down to `2`.
   - **Fix/Debug:** Guard `replicas` with `{{- if not $svc.hpa.enabled }}` (implemented above!) so HPA owns replica counts in production.
2. **YAML type mismatch when Helm renders `healthcheck-port: 3000`**
   - **Cause:** Kubernetes annotations must be strings, never integers.
   - **Fix/Debug:** Always pipe numeric annotation values through `| quote` inside templates.
3. **Never put plaintext secrets inside `values-prod.yaml`**
   - **Cause:** `values-*.yaml` files live in Git forever and appear in Helm release Secrets across the cluster.
   - **Fix/Debug:** Reference only `secretName: eventflow-secrets` populated by External Secrets Operator (Page 8.3).

## Takeaways

One chart provides a repeatable deployment shape, while environment values make the intended differences reviewable. The next page connects these declarations to ArgoCD, which continuously compares Git with cluster state.
